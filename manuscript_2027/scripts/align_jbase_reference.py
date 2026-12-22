"""Rasterize the repaired UNOSAT geometry on a JBASE grid, locally."""
import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
import shapely
from shapely.geometry import box

p = argparse.ArgumentParser()
p.add_argument("--masks", type=Path, required=True)
p.add_argument("--geometry", type=Path, required=True, help="Repaired UNOSAT GeoPackage")
p.add_argument("--output", type=Path, required=True, help="New local raster path")
a = p.parse_args()
if a.output.exists():
    raise FileExistsError(a.output)

with rasterio.open(a.masks) as src:
    if src.crs.to_epsg() != 32642 or src.descriptions[1] != "valid_observation":
        raise ValueError("Unexpected JBASE grid or validity band")
    transform, shape, profile = src.transform, src.shape, src.profile.copy()
    valid = src.read(2) == 1


def burn(layer):
    frame = gpd.read_file(a.geometry, layer=layer)
    if frame.empty or frame.crs.to_epsg() != 32642 or not frame.is_valid.all():
        raise ValueError("Invalid repaired geometry")
    return rasterize(((geom, 1) for geom in frame.geometry), out_shape=shape,
                     transform=transform, fill=0, all_touched=False, dtype="uint8").astype(bool)


footprint = burn("comparison_footprint")
flood = burn("flood_water")
if np.any(flood & ~footprint):
    raise ValueError("Flood outside assessment footprint")
rectangle = shapely.segmentize(box(67.20, 26.40, 68.60, 28.10), 0.001)
projected = gpd.GeoSeries([rectangle], crs=4326).to_crs(32642).iloc[0]
aoi = rasterize([(projected, 1)], out_shape=shape, transform=transform, dtype="uint8").astype(bool)
assessed = aoi & footprint
shared = aoi & valid & footprint
bands = (np.where(assessed, flood, 255), np.where(aoi, assessed, 255), np.where(aoi, shared, 255))
profile.update(count=3, dtype="uint8", nodata=255, tiled=True, blockxsize=256, blockysize=256, compress="deflate")
with rasterio.open(a.output, "w", **profile) as dst:
    for i, (name, values) in enumerate(zip(("unosat_flood", "unosat_assessed", "shared_valid"), bands), 1):
        dst.write(values.astype("uint8"), i)
        dst.set_band_description(i, name)
with rasterio.open(a.output) as written:
    for i, values in enumerate(bands, 1):
        if not np.array_equal(written.read(i), values):
            raise ValueError("Written reference differs")
print("Reference written. Shared cells:", int(shared.sum()))

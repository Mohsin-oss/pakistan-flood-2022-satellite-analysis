"""Plot the 1 km display aggregation of the two attribution rasters."""
import argparse
from pathlib import Path
import numpy as np
import rasterio
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

parser = argparse.ArgumentParser()
source = parser.add_mutually_exclusive_group(required=True)
source.add_argument("--rasters", type=Path, help="Archived attribution raster directory")
source.add_argument("--aggregates", type=Path, help="Spatial workflow attribution_display.npz")
parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "reproduced")
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
fig, grid = plt.subplots(2, 2, figsize=(6.4, 7.0), layout="constrained")
axes = grid.ravel()
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
                     "xtick.labelsize": 8, "ytick.labelsize": 8})
colors = ["#f0eee8", "#c3dde4", "#76a9bd", "#377d98", "#104968"]
norm = BoundaryNorm([0, .0002, .01, .05, .20, 1.001], 5)
for j, name in enumerate(("removed_at_3_vs_5.tif", "added_at_7_vs_5.tif")):
    if args.aggregates:
        label = name.removesuffix(".tif")
        with np.load(args.aggregates) as data:
            unknown = ~data[label + "_valid"]
            counts = (data[label + "_direct"], data[label + "_patch"])
        left, top = 320440, 3109600
    else:
        with rasterio.open(args.rasters / name) as src:
            if src.crs.to_epsg() != 32642 or src.res != (20, 20):
                raise ValueError("Expected the frozen 20 m grid")
            arr = src.read(1)
            left, _, _, top = src.bounds
        arr = np.pad(arr, ((0, -arr.shape[0] % 50), (0, -arr.shape[1] % 50)), constant_values=255)
        blocks = arr.reshape(arr.shape[0] // 50, 50, arr.shape[1] // 50, 50)
        unknown = (blocks != 255).sum(axis=(1, 3)) == 0
        counts = ((blocks == 1).sum(axis=(1, 3)), ((blocks == 2) | (blocks == 3)).sum(axis=(1, 3)))
    for k, count in enumerate(counts):
        area = np.ma.masked_where(unknown, count * .0004)
        ax = axes[2*j+k]
        ax.imshow(area, cmap=ListedColormap(colors), norm=norm, interpolation="nearest",
                  extent=[left/1000, left/1000+area.shape[1], top/1000-area.shape[0], top/1000])
        ax.set_title(("Removed at 3°" if j == 0 else "Added at 7°") + "\n" + ("Direct" if k == 0 else "Patch size"))
        ax.set_xlabel("Easting (km)")
        ax.xaxis.set_major_locator(MaxNLocator(3))
        ax.yaxis.set_major_locator(MaxNLocator(4))
axes[0].set_ylabel("Northing (km)")
axes[2].set_ylabel("Northing (km)")
fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors,
           ["0", ">0–<0.01", "0.01–<0.05", "0.05–<0.20", "0.20–1.00"])],
           loc="outside lower center", ncol=3, fontsize=8, title="Changed area per 1 km square (km²)")
fig.savefig(args.output / "figure_4_attribution.png", dpi=300)

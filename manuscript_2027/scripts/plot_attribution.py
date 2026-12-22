"""Plot the 1 km display aggregation of the two attribution rasters."""
import argparse
from pathlib import Path
import numpy as np
import rasterio
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch

parser = argparse.ArgumentParser()
parser.add_argument("--rasters", type=Path, required=True,
                    help="J2 attribution run_01 directory")
parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "reproduced")
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
fig, axes = plt.subplots(1, 4, figsize=(9, 4.5), layout="constrained", sharey=True)
colors = ["#f0eee8", "#c3dde4", "#76a9bd", "#377d98", "#104968"]
norm = BoundaryNorm([0, .0002, .01, .05, .20, 1.001], 5)
for j, name in enumerate(("removed_at_3_vs_5.tif", "added_at_7_vs_5.tif")):
    with rasterio.open(args.rasters / name) as src:
        if src.crs.to_epsg() != 32642 or src.res != (20, 20):
            raise ValueError("Expected the frozen 20 m grid")
        arr = src.read(1)
        left, _, _, top = src.bounds
    arr = np.pad(arr, ((0, -arr.shape[0] % 50), (0, -arr.shape[1] % 50)), constant_values=255)
    blocks = arr.reshape(arr.shape[0] // 50, 50, arr.shape[1] // 50, 50)
    unknown = (blocks != 255).sum(axis=(1, 3)) == 0
    for k, mask in enumerate((blocks == 1, (blocks == 2) | (blocks == 3))):
        area = np.ma.masked_where(unknown, mask.sum(axis=(1, 3)) * .0004)
        ax = axes[2*j+k]
        ax.imshow(area, cmap=ListedColormap(colors), norm=norm, interpolation="nearest",
                  extent=[left/1000, left/1000+area.shape[1], top/1000-area.shape[0], top/1000])
        ax.set_title(("Removed at 3°" if j == 0 else "Added at 7°") + "\n" + ("Direct" if k == 0 else "Patch size"))
        ax.set_xlabel("Easting (km)")
axes[0].set_ylabel("Northing (km)")
fig.legend(handles=[Patch(color=c, label=l) for c, l in zip(colors,
           ["0", ">0–<0.01", "0.01–<0.05", "0.05–<0.20", "0.20–1.00"])],
           loc="outside lower center", ncol=5, title="Changed area per 1 km square (km²)")
fig.savefig(args.output / "figure_4_attribution.png", dpi=300)

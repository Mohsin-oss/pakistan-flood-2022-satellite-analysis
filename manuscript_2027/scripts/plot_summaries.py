"""Plot the manuscript's reference fractions and distance distribution."""
import csv
import argparse
from pathlib import Path
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, required=True)
output = parser.parse_args().output
output.mkdir(parents=True, exist_ok=False)

def read(name):
    with (root / "data" / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

rows = read("mechanisms.csv")
groups = []
for contrast in ("removed_at_3_vs_5", "added_at_7_vs_5"):
    for direct in (True, False):
        subset = [r for r in rows if r["contrast"] == contrast and (r["mechanism"] == "direct") == direct]
        n = sum(int(r["all_changed_mechanism_cells"]) for r in subset)
        a = sum(int(r["assessed_mechanism_cells"]) for r in subset)
        f = sum(int(r["reference_flood_cells"]) for r in subset)
        groups.append((("3° removal" if contrast.startswith("removed") else "7° addition") +
                       (" direct" if direct else " patch"), 100*a/n, 100*f/a))
fig, axes = plt.subplots(1, 2, figsize=(8, 3.5), layout="constrained", sharey=True)
for ax, col, title in zip(axes, (1, 2), ("Assessed among changed", "Flood labelled among assessed")):
    bars = ax.barh(range(4), [g[col] for g in groups], color="#236782")
    ax.bar_label(bars, fmt="%.2f%%", padding=3, fontsize=8)
    ax.set(yticks=range(4), yticklabels=[g[0] for g in groups], xlim=(0, 105),
           title=title, xlabel="Share (%)")
axes[0].invert_yaxis()
fig.savefig(output / "figure_5_summary.png", dpi=300)
plt.close(fig)
rows = read("distance.csv")
fig, ax = plt.subplots(figsize=(6, 3.5), layout="constrained")
ax.barh([r["distance_bin"] for r in rows], [100*float(r["fraction_of_assessed_Sentinel2_only"]) for r in rows])
ax.invert_yaxis()
ax.set(xlabel="Share of assessed Sentinel-2 only cells (%)", ylabel="Distance to nearest jointly labelled cell")
fig.savefig(output / "distance_summary.png", dpi=300)
plt.close(fig)

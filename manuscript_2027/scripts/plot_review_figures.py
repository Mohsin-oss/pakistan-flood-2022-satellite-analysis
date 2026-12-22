"""Draw the revised workflow schematic and historical sensitivity chart."""
import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--output", type=Path, required=True)
out = p.parse_args().output
out.mkdir(parents=True, exist_ok=False)
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
                     "xtick.labelsize": 8, "ytick.labelsize": 9})

fig, ax = plt.subplots(figsize=(6.4, 5.7))
ax.set(xlim=(0, 1), ylim=(0, 1))
ax.axis("off")


def box(x, y, w, h, title, body, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.008",
                                facecolor="#f7f9fa", edgecolor=color, linewidth=1.4))
    ax.text(x + .015, y + h - .025, title, color=color, weight="bold", va="top", fontsize=10)
    ax.text(x + .015, y + h - .070, body, va="top", fontsize=8.5, linespacing=1.4)


def arrow(x1, y1, x2, y2):
    ax.annotate("", (x2, y2), (x1, y1), arrowprops={"arrowstyle": "->", "color": "#485b66", "lw": 1.3})


blue, green, brown = "#225b80", "#27644e", "#805029"
box(.03, .76, .45, .20, "Optical observations", "Sentinel-2, May–June and August\nCloud Score+ ≥ 0.60", blue)
box(.52, .76, .45, .20, "Elevation and reference", "SRTM elevation for slope\nUNOSAT, 27 August", blue)
box(.03, .49, .45, .19, "Water candidates", "Fixed spectral thresholds\nPaired-valid area: 24,420.3 km²", green)
box(.52, .49, .45, .19, "Slope and patch rules", "3°, 5°, 7° or no slope limit\n8-connected patches ≥ 25 cells", green)
arrow(.25, .75, .25, .69)
arrow(.74, .75, .74, .69)
arrow(.48, .58, .52, .58)
box(.03, .22, .45, .19, "Location of change", "Direct slope or patch-mediated\nchanges relative to 5°", brown)
box(.52, .22, .45, .19, "Reference agreement", "Shared assessment: 16,496.0 km²\nCompare labels on the same cells", brown)
arrow(.68, .48, .30, .42)
arrow(.77, .48, .77, .42)
box(.03, .025, .94, .115, "Separate historical sensitivity screen",
    "Five settings varied individually using their own control.", blue)
fig.savefig(out / "figure_2.png", dpi=350, facecolor="white", bbox_inches="tight", pad_inches=.06)
plt.close(fig)

with (ROOT / "data/sensitivity.csv").open(encoding="utf-8-sig", newline="") as f:
    data = list(csv.DictReader(f))
order = [2, 1, 0, 3, 4]
labels = ["Maximum slope", "MNDWI change", "Event MNDWI", "Minimum patch size", "Cloud Score+ cutoff"]
fig, ax = plt.subplots(figsize=(6.4, 4.1), layout="constrained")
for j, (key, color, label) in enumerate([
    ("lower_relative_response", "#236782", "Lower setting"),
    ("upper_relative_response", "#b45336", "Upper setting")]):
    values = [float(data[i][key]) for i in order]
    bars = ax.barh([i + (j - .5)*.28 for i in range(5)], values, height=.25, color=color, label=label)
    ax.bar_label(bars, labels=[f"{v:+.3f}" for v in values], padding=3, fontsize=8)
ax.set(yticks=range(5), yticklabels=labels, xlabel="Relative area response / relative parameter change",
       xlim=(-.39, .39))
ax.invert_yaxis()
ax.axvline(0, color="#485b66", lw=1)
ax.grid(axis="x", alpha=.25)
ax.set_axisbelow(True)
ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2, frameon=False, fontsize=8)
fig.savefig(out / "figure_A1.png", dpi=350, facecolor="white")
plt.close(fig)

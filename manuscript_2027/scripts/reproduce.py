"""Recalculate the manuscript's August summary tables from included frozen CSVs."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def rows(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    terrain = rows("terrain.csv")
    agreement = rows("agreement.csv")
    mechanisms = rows("mechanisms.csv")
    no_slope = rows("no_slope.csv")[0]
    assert [int(r["degrees"]) for r in terrain] == [3, 5, 7]
    for r in terrain:
        assert int(r["raw_cells"]) == sum(int(r[k]) for k in
            ("direct_exclusion_cells", "patch_exclusion_cells", "final_cells"))
        assert abs(float(r["final_km2"]) - int(r["final_cells"]) * .0004) < 1e-8
    assert int(terrain[1]["final_cells"]) == 22129740
    scores = []
    for r in [*agreement, no_slope]:
        tp, fn, fp, tn = (int(r[k]) for k in ("TP", "FN", "FP", "TN"))
        assert tp + fn + fp + tn == 41240062
        precision = tp / (tp + fp)
        recall = tp / (tp + fn)
        f1 = 2 * tp / (2 * tp + fp + fn)
        iou = tp / (tp + fp + fn)
        for key, value in [("precision", precision), ("recall", recall), ("F1", f1), ("IoU", iou)]:
            assert abs(float(r[key]) - value) < 1e-12, (key, r)
        scores.append(dict(limit=r.get("cutoff_deg", "no slope"), TP=tp, FN=fn,
                           FP=fp, TN=tn, precision=precision, recall=recall, F1=f1, IoU=iou))
    groups = {}
    for r in mechanisms:
        key = r["contrast"]
        g = groups.setdefault(key, {"changed": 0, "assessed": 0, "flood": 0})
        n, a, f = (int(r[k]) for k in ("all_changed_mechanism_cells", "assessed_mechanism_cells", "reference_flood_cells"))
        assert 0 <= f <= a <= n
        g["changed"] += n
        g["assessed"] += a
        g["flood"] += f
    assert groups["removed_at_3_vs_5"]["changed"] == 2473118
    assert groups["added_at_7_vs_5"]["changed"] == 423058
    control = scores[1]
    ns = scores[-1]
    added_assessed = (ns["TP"] + ns["FP"]) - (control["TP"] + control["FP"])
    added_flood = ns["TP"] - control["TP"]
    assert (added_flood, added_assessed) == (301517, 481461)
    result = dict(agreement=scores, mechanisms=groups,
                  no_slope_added_assessed=added_assessed, no_slope_added_flood=added_flood,
                  no_slope_flood_share=added_flood / added_assessed)
    (args.output / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("PASS: included summary arithmetic; output:", args.output)


if __name__ == "__main__":
    main()

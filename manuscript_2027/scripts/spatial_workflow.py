"""Recompute frozen-grid spatial results locally. No cloud calls or raster writes."""
import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pyproj
import rasterio
import scipy
from scipy import ndimage
from affine import Affine

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "methods"))
from patch_rule import keep25

MASK = "JBASE01_R01_masks.tif"
DIAG = "JBASE01_R01_diagnostics.tif"
REF = "unosat3342_on_sentinel2_grid.tif"
NAMES = (
    ("flood", "valid_observation", "raw_candidate", "post_slope", "baseline_valid", "event_valid", "slope_valid"),
    ("baseline_mndwi", "event_mndwi", "delta_mndwi", "slope_degrees", "baseline_valid_dates", "event_valid_dates", "mndwi_20220829", "mndwi_20220831"),
    ("unosat_flood", "unosat_assessed", "shared_valid"),
)
GRID = Affine(20, 0, 320440, 0, -20, 3109600)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def frozen(name):
    with (ROOT / "data" / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check_fields(observed, expected, fields):
    for field in fields:
        require(int(observed[field]) == int(expected[field]), "Frozen count mismatch: " + field)


def report_domain(valid):
    inside = np.zeros_like(valid)
    transform = pyproj.Transformer.from_crs(32642, 4326, always_xy=True)
    xs = GRID.c + (np.arange(valid.shape[1]) + .5) * GRID.a
    for y in range(0, len(valid), 128):
        end = min(y + 128, len(valid))
        ys = GRID.f + (np.arange(y, end) + .5) * GRID.e
        lon, lat = transform.transform(*np.broadcast_arrays(xs[None, :], ys[:, None]))
        inside[y:end] = (lon >= 67.2) & (lon <= 68.6) & (lat >= 26.4) & (lat <= 28.1)
    return inside


def mechanism(loose, tight, lf, tf, domain):
    # Full-grid components precede clipping. Every tight component has one loose parent.
    require(not np.any(tight & ~loose) and not np.any(tf & ~lf), "Non-nested masks")
    parent, pn = ndimage.label(loose, structure=np.ones((3, 3), np.uint8))
    child, cn = ndimage.label(tight, structure=np.ones((3, 3), np.uint8))
    owner = np.zeros(cn + 1, dtype=np.int32)
    for y in range(0, len(tight), 128):
        sl = slice(y, y + 128)
        on = tight[sl]
        owner[child[sl][on]] = parent[sl][on]
    require(np.all(owner[1:] > 0), "Orphan component")
    children = np.bincount(owner[1:], minlength=pn + 1)
    sizes = np.bincount(child.ravel(), minlength=cn + 1)
    codes = np.zeros(tight.shape, dtype=np.uint8)
    for y in range(0, len(tight), 128):
        sl = slice(y, y + 128)
        on = tight[sl]
        require(np.array_equal(owner[child[sl][on]], parent[sl][on]), "Child spans parents")
        change = lf[sl] & ~tf[sl] & domain[sl]
        direct = change & ~on
        patch = change & on
        require(np.all(sizes[child[sl][patch]] < 25), "Patch not below 25")
        codes[sl][direct] = 1
        codes[sl][patch] = np.where(children[parent[sl][patch]] >= 2, 2, 3)
    return codes


def display_blocks(codes, domain):
    """Aggregate display only to 50 by 50 cells, on the full grid origin."""
    h, w = codes.shape
    padding = ((0, -h % 50), (0, -w % 50))
    def blocks(a):
        a = np.pad(a, padding, constant_values=0)
        return a.reshape(a.shape[0] // 50, 50, a.shape[1] // 50, 50).sum(axis=(1, 3))
    return blocks(domain) > 0, blocks(codes == 1), blocks((codes == 2) | (codes == 3))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True, help="Directory containing the three named input rasters")
    p.add_argument("--reference", type=Path, help="Aligned UNOSAT raster if stored separately")
    p.add_argument("--output", type=Path, required=True, help="New directory for tables and run record")
    p.add_argument("--strict-hash", action="store_true", help="Require original frozen input file bytes")
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    rec = dict(status="HOLD", python=sys.version, numpy=np.__version__, scipy=scipy.__version__,
               rasterio=rasterio.__version__, gdal=rasterio.__gdal_version__, pyproj=pyproj.__version__,
               platform=platform.system(), checks={}, inputs={})
    try:
        paths = [a.data / MASK, a.data / DIAG, a.reference or a.data / REF]
        for path in paths:
            rec["inputs"][path.name] = digest(path)
        if a.strict_hash:
            expected = json.loads((ROOT / "input_hashes.json").read_text(encoding="utf8"))
            require(rec["inputs"] == expected, "Frozen input hash mismatch")
        for path, names, dtype, nodata in zip(paths, NAMES, ("uint8", "float32", "uint8"), (255, -9999, 255)):
            with rasterio.open(path) as ds:
                require(ds.shape == (9478, 7014) and ds.crs.to_epsg() == 32642 and ds.transform == GRID, "Grid: " + path.name)
                require(ds.descriptions == names and ds.dtypes == (dtype,) * len(names) and ds.nodata == nodata, "Schema: " + path.name)
        with rasterio.open(paths[0]) as m:
            valid = m.read(2) == 1
            raw = m.read(3)
            slope_valid = m.read(7) == 1
            archived_p = m.read(4)
            archived_f = m.read(1)
        with rasterio.open(paths[1]) as d:
            slope = d.read(4)
        candidate = valid & (raw == 1)
        require(not np.any(candidate & ~(slope_valid & np.isfinite(slope) & (slope != -9999))), "Invalid candidate slope")
        del slope_valid
        post, final = {}, {}
        post[5] = candidate & (slope <= np.float32(5))
        final[5] = keep25(post[5])
        for name, observed, target in (("P5", post[5], archived_p), ("F5", final[5], archived_f)):
            mismatches = 0
            for y in range(0, len(valid), 128):
                sl = slice(y, y + 128)
                mismatches += int(np.count_nonzero(np.where(valid[sl], observed[sl], raw[sl]) != target[sl]))
            rec["checks"][name + "_full_array_mismatches"] = mismatches
            require(mismatches == 0, name + " control mismatch")
        del archived_p, archived_f
        inside = report_domain(valid)
        domain = inside & valid
        require(int(domain.sum()) == 61050824 and int((domain & candidate).sum()) == 23008251, "Reporting domain or candidates differ")
        rec["checks"]["reporting_cells"] = int(domain.sum())
        for k in (3, 7):
            post[k] = candidate & (slope <= np.float32(k))
            final[k] = keep25(post[k])
        for masks in (post, final):
            require(not np.any(masks[3] & ~masks[5]) and not np.any(masks[5] & ~masks[7]), "Nesting")
        final[0] = keep25(candidate)
        terrain = []
        for k, p_mask in ((3, post[3]), (5, post[5]), (7, post[7]), (0, candidate)):
            f_mask = final[k]
            require(not np.any(f_mask & ~p_mask), "Partition")
            counts = [int(np.count_nonzero(domain & z)) for z in (candidate, p_mask, f_mask)]
            raw_n, p_n, f_n = counts
            expected = {3: 19656622, 5: 22129740, 7: 22552798, 0: 22713380}[k]
            rec["checks"]["final_" + str(k)] = f_n
            require(f_n == expected, "Final count: " + str(k))
            terrain.append(dict(degrees=k if k else "no slope", raw_cells=raw_n, direct_exclusion_cells=raw_n-p_n,
                                post_slope_cells=p_n, patch_exclusion_cells=p_n-f_n, final_cells=f_n, final_km2=round(f_n*.0004, 4),
                                added_vs_5_cells=int(np.count_nonzero(domain & final[k] & ~final[5])),
                                removed_vs_5_cells=int(np.count_nonzero(domain & final[5] & ~final[k]))))
        write_csv(a.output / "terrain.csv", terrain)
        for observed, expected in zip(terrain[:3], frozen("terrain.csv")):
            check_fields(observed, expected, ("raw_cells", "post_slope_cells", "direct_exclusion_cells",
                         "patch_exclusion_cells", "final_cells", "added_vs_5_cells", "removed_vs_5_cells"))
        no_slope = frozen("no_slope.csv")[0]
        check_fields(terrain[3], {"final_cells": no_slope["final_cells"],
                                  "patch_exclusion_cells": no_slope["patch_excluded_cells"]},
            ("final_cells", "patch_exclusion_cells"))
        with rasterio.open(paths[2]) as r:
            assessed = r.read(2) == 1
            ref = r.read(1) == 1
            shared_target = r.read(3)
        shared = domain & assessed
        for y in range(0, len(valid), 128):
            sl = slice(y, y + 128)
            require(np.array_equal(np.where(inside[sl], shared[sl], 255).astype("uint8"), shared_target[sl]), "Shared footprint")
        require(int(shared.sum()) == 41240062, "Shared count")
        rec["checks"]["shared_cells"] = int(shared.sum())
        scores = []
        for k in (3, 5, 7, 0):
            tp = int(np.count_nonzero(shared & final[k] & ref))
            fn = int(np.count_nonzero(shared & ~final[k] & ref))
            fp = int(np.count_nonzero(shared & final[k] & ~ref))
            tn = int(np.count_nonzero(shared & ~final[k] & ~ref))
            scores.append(dict(degrees=k if k else "no slope", TP=tp, FN=fn, FP=fp, TN=tn,
                               precision=tp/(tp+fp), recall=tp/(tp+fn), F1=2*tp/(2*tp+fp+fn), IoU=tp/(tp+fp+fn)))
        require(tuple(scores[1][s] for s in ("TP", "FN", "FP", "TN")) == (13305161, 1381840, 5279646, 21273415), "Control agreement")
        for observed, expected in zip(scores, [*frozen("agreement.csv"), frozen("no_slope.csv")[0]]):
            check_fields(observed, expected, ("TP", "FN", "FP", "TN"))
            for metric in ("precision", "recall", "F1", "IoU"):
                require(abs(observed[metric] - float(expected[metric])) < 1e-12, "Frozen metric: " + metric)
        write_csv(a.output / "agreement.csv", scores)
        rows = []
        display = {}
        for lo, ti, label, expected in ((5, 3, "removed_at_3_vs_5", (2341033, 121361, 10724)),
                                        (7, 5, "added_at_7_vs_5", (403530, 17179, 2349))):
            codes = mechanism(post[lo], post[ti], final[lo], final[ti], domain)
            counts = tuple(int(np.count_nonzero(codes == i)) for i in (1, 2, 3))
            require(counts == expected, "Attribution: " + label)
            rec["checks"][label] = list(counts)
            display[label + "_valid"], display[label + "_direct"], display[label + "_patch"] = display_blocks(codes, domain)
            for i, name in enumerate(("direct", "patch_split", "patch_single_shrink"), 1):
                mask = codes == i
                n = int(mask.sum())
                n_assessed = int(np.count_nonzero(mask & shared))
                n_flood = int(np.count_nonzero(mask & shared & ref))
                rows.append(dict(contrast=label, mechanism=name, cells=n, km2=round(n*.0004, 4),
                                 assessed=n_assessed, reference_flood=n_flood,
                                 fraction_assessed=n_assessed/n, fraction_flood_of_assessed=n_flood/n_assessed))
            del codes, mask
        write_csv(a.output / "attribution.csv", rows)
        np.savez_compressed(a.output / "attribution_display.npz", **display)
        for observed, expected in zip(rows, frozen("mechanisms.csv")):
            require((observed["contrast"], observed["mechanism"]) == (expected["contrast"], expected["mechanism"]), "Mechanism order")
            require((observed["cells"], observed["assessed"], observed["reference_flood"]) ==
                    tuple(int(expected[k]) for k in ("all_changed_mechanism_cells", "assessed_mechanism_cells", "reference_flood_cells")),
                    "Frozen mechanism counts")
        joint = shared & final[5] & ref
        s2_only = shared & final[5] & ~ref
        dist = ndimage.distance_transform_edt(~joint, sampling=20.0)
        vals = dist[s2_only]
        median, p90 = float(np.median(vals)), float(np.percentile(vals, 90))
        rec["checks"]["distance_median_m"] = median
        rec["checks"]["distance_p90_m"] = p90
        require((median, p90) == (60.0, 260.0), "Distance summary")
        edges = (0, 20, 50, 100, 250, 500, float("inf"))
        bins = [int(np.count_nonzero((vals > lo) & (vals <= hi))) for lo, hi in zip(edges, edges[1:])]
        require(bins == [int(r["cells"]) for r in frozen("distance.csv")], "Frozen distance bins")
        write_csv(a.output / "distance_summary.csv", [dict(median_m=median, p90_m=p90, cells=int(s2_only.sum()))])
        rec["status"] = "PASS"
    except Exception as exc:
        rec["error"] = str(exc)
        raise
    finally:
        rec["elapsed_seconds"] = time.perf_counter() - start
        (a.output / "run_record.json").write_text(json.dumps(rec, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print("PASS: frozen-grid spatial checks")


if __name__ == "__main__":
    main()

"""Reproducible local no-slope comparison on the frozen JBASE candidates."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, csv, hashlib, inspect, json, platform, sys, time, traceback

import numpy as np
import rasterio
import scipy
import pyproj

ROOT = Path(__file__).resolve().parents[3]
OUT = None
BASE = ROOT / 'paper_journal' / 'J1 — Establish the baseline'
PHASE = ROOT / 'paper_journal' / 'phase_j2'
MASK = BASE / 'JBASE01_R01_masks.tif'
DIAG = BASE / 'JBASE01_R01_diagnostics.tif'
CONTROL_DIR = PHASE / 'j2_2_checkpoint_02_control' / 'run_02'
CONTROL = CONTROL_DIR / 'control_5deg.tif'
SHARED = PHASE / 'j2_4_reference_agreement' / 'run_01' / 'shared_footprint.tif'
REFERENCE = ROOT / 'outputs' / 'stage6_2_alignment' / 'unosat3342_on_sentinel2_grid.tif'
KEEP_MOD = PHASE / 'j2_1_design' / 'patch_rule.py'

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    global OUT
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', default='no_slope_run_02')
    run_name = parser.parse_args().run
    require(Path(run_name).name == run_name and run_name not in ('.', '..'), 'Use a new run name')
    OUT = Path(__file__).resolve().parent / run_name
    if OUT.exists():
        raise FileExistsError(f'Preserving existing run directory: {OUT}')
    OUT.mkdir(parents=True)
    t0 = time.perf_counter()
    paths = [MASK, DIAG, CONTROL, CONTROL_DIR / 'run_record.json',
             CONTROL_DIR / 'sha256.json', SHARED, REFERENCE, KEEP_MOD]
    rec = {
        'purpose': 'No terrain exclusion; same frozen raw candidates and verified eight-connected minimum-25-cell cleanup.',
        'started_utc': datetime.now(timezone.utc).isoformat(),
        'command': sys.orig_argv,
        'working_directory': str(Path.cwd()),
        'python': sys.version,
        'executable': sys.executable,
        'platform': platform.platform(),
        'libraries': {'numpy': np.__version__, 'scipy': scipy.__version__,
                      'rasterio': rasterio.__version__, 'gdal': rasterio.__gdal_version__,
                      'pyproj': pyproj.__version__},
        'driver_sha256': sha(Path(__file__)),
        'input_sha256': {str(p.resolve()): sha(p) for p in paths},
        'checks': {},
    }
    def check(name, observed, expected):
        passed = observed == expected
        rec['checks'][name] = {'observed': observed, 'expected': expected, 'passed': passed}
        require(passed, f'{name}: observed {observed!r}, expected {expected!r}')

    sys.path.insert(0, str(KEEP_MOD.parent))
    from patch_rule import keep25
    source_hash = hashlib.sha256(inspect.getsource(keep25).encode('utf-8')).hexdigest()
    accepted = json.loads((CONTROL_DIR / 'run_record.json').read_text(encoding='utf-8'))
    check('keep25_source_matches_accepted_control', source_hash,
          accepted['keep25_source_utf8_sha256'])
    rec['keep25_module_sha256'] = sha(KEEP_MOD)
    rec['keep25_source_sha256'] = source_hash

    with rasterio.open(MASK) as m, rasterio.open(DIAG) as d, \
         rasterio.open(CONTROL) as c, rasterio.open(SHARED) as s, \
         rasterio.open(REFERENCE) as r:
        signature = (m.crs, m.transform, m.width, m.height)
        signature_json = (str(m.crs), tuple(m.transform), m.width, m.height)
        for label, ds in [('diagnostics', d), ('control', c), ('shared', s), ('reference', r)]:
            check(f'{label}_grid_matches',
                  (str(ds.crs), tuple(ds.transform), ds.width, ds.height), signature_json)
        check('mask_band_names', tuple(m.descriptions[:7]),
              ('flood', 'valid_observation', 'raw_candidate', 'post_slope',
               'baseline_valid', 'event_valid', 'slope_valid'))
        check('diagnostic_slope_name', d.descriptions[3], 'slope_degrees')
        check('event_valid_dates_name', d.descriptions[5], 'event_valid_dates')
        check('shared_band_name', s.descriptions[0], 'shared_valid')
        valid = m.read(2) == 1
        raw_bytes = m.read(3)
        candidate = valid & (raw_bytes == 1)
        p5, f5 = (c.read(i) == 1 for i in (1, 2))
        shared = s.read(1) == 1
        rf, assessed = (r.read(i) == 1 for i in (1, 2))
        require(np.array_equal(shared, assessed & shared), 'Shared cells must all be UNOSAT-assessed')

        transform = m.transform
        lonlat = pyproj.Transformer.from_crs(32642, 4326, always_xy=True)
        x = transform.c + (np.arange(m.width) + 0.5) * transform.a
        in_aoi = np.zeros(valid.shape, dtype=bool)
        for y0 in range(0, m.height, 128):
            y1 = min(m.height, y0 + 128)
            y = transform.f + (np.arange(y0, y1) + 0.5) * transform.e
            xx, yy = np.broadcast_arrays(x[None, :], y[:, None])
            lon, lat = lonlat.transform(xx, yy)
            in_aoi[y0:y1] = ((lon >= 67.20) & (lon <= 68.60) &
                             (lat >= 26.40) & (lat <= 28.10))
        domain = in_aoi & valid
        check('full_grid_valid_cells', int(valid.sum()), 61064242)
        check('reporting_domain_cells', int(domain.sum()), 61050824)
        check('reporting_raw_candidates', int((domain & candidate).sum()), 23008251)
        check('shared_footprint_cells', int(shared.sum()), 41240062)

        f5_mismatch = int(np.count_nonzero(valid & (f5 != (m.read(1) == 1))))
        check('accepted_5deg_final_matches_frozen_band_on_valid_cells', f5_mismatch, 0)
        p0 = candidate
        f0 = keep25(p0)
        check('no_slope_contains_5deg_final_on_valid_grid',
              int(np.count_nonzero(valid & f5 & ~f0)), 0)
        patch_excluded = p0 & ~f0
        check('raw_candidate_partition_errors',
              int(np.count_nonzero(valid & ((patch_excluded & f0) |
                                             (candidate != (patch_excluded | f0))))), 0)

        counts = {
            'reporting_valid_cells': int(domain.sum()),
            'raw_candidates': int(np.count_nonzero(domain & candidate)),
            'post_slope_no_filter': int(np.count_nonzero(domain & p0)),
            'patch_excluded_no_filter': int(np.count_nonzero(domain & p0 & ~f0)),
            'final_no_filter': int(np.count_nonzero(domain & f0)),
            'added_vs_5': int(np.count_nonzero(domain & f0 & ~f5)),
            'removed_vs_5': int(np.count_nonzero(domain & f5 & ~f0)),
            'shared_assessed_cells': int(shared.sum()),
        }
        report_cm = {
            'TP': int(np.count_nonzero(shared & f0 & rf)),
            'FN': int(np.count_nonzero(shared & ~f0 & rf)),
            'FP': int(np.count_nonzero(shared & f0 & assessed & ~rf)),
            'TN': int(np.count_nonzero(shared & ~f0 & assessed & ~rf)),
        }
        check('no_slope_confusion_counts_sum_to_shared_domain', sum(report_cm.values()), 41240062)
        tp, fn, fp, tn = (report_cm[k] for k in ('TP', 'FN', 'FP', 'TN'))
        metrics = {'precision': tp / (tp + fp), 'recall': tp / (tp + fn),
                   'F1': 2 * tp / (2 * tp + fp + fn),
                   'IoU': tp / (tp + fp + fn)}

        event_dates = d.read(6)
        date_counts = {
            str(k): int(np.count_nonzero(domain & (event_dates == k))) for k in (0, 1, 2)
        }
        check('paired_domain_event_observation_counts_exhaust_domain', sum(date_counts.values()), 61050824)

        output_profile = m.profile.copy()
        output_profile.update(count=2, dtype='uint8', nodata=255, compress='deflate', predictor=2)
        tif = OUT / 'no_slope_masks.tif'
        with rasterio.open(tif, 'w', **output_profile) as dst:
            for idx, (name, arr) in enumerate([('P0_raw_candidate', p0), ('F0_patch_cleaned', f0)], 1):
                storage = np.where(valid, arr.astype('uint8'), raw_bytes).astype('uint8')
                dst.write(storage, idx)
                dst.set_band_description(idx, name)
        with rasterio.open(tif) as saved:
            check('output_grid', (str(saved.crs), tuple(saved.transform), saved.width, saved.height),
                  signature_json)
            check('output_band_names', tuple(saved.descriptions), ('P0_raw_candidate', 'F0_patch_cleaned'))
            check('output_nodata', tuple(saved.nodatavals), (255.0, 255.0))
            expected = [np.where(valid, p0.astype('uint8'), raw_bytes),
                        np.where(valid, f0.astype('uint8'), raw_bytes)]
            for idx, arr in enumerate(expected, 1):
                check(f'output_band_{idx}_full_array_mismatches',
                      int(np.count_nonzero(saved.read(idx) != arr)), 0)

    rec.update(counts=counts,
               areas_km2={k: v * 0.0004 for k, v in counts.items()
                          if k not in ('reporting_valid_cells', 'shared_assessed_cells')},
               confusion_counts=report_cm, agreement_metrics=metrics,
               event_valid_date_counts=date_counts,
               analysis_scope='Local scenario on frozen JBASE raw_candidate, not a fresh Earth Engine classification.')
    rec['end_utc'] = datetime.now(timezone.utc).isoformat()
    rec['elapsed_seconds'] = round(time.perf_counter() - t0, 3)
    rec['decision'] = 'PASS' if all(v['passed'] for v in rec['checks'].values()) else 'HOLD'
    rec['exit_status'] = 0 if rec['decision'] == 'PASS' else 1
    save_json(OUT / 'run_record.json', rec)
    fields = ['scenario', 'candidate_cells', 'patch_excluded_cells', 'final_cells', 'final_km2',
              'added_vs_5_cells', 'added_vs_5_km2', 'TP', 'FN', 'FP', 'TN',
              'precision', 'recall', 'F1', 'IoU']
    row = {'scenario': 'no slope exclusion', 'candidate_cells': counts['raw_candidates'],
           'patch_excluded_cells': counts['patch_excluded_no_filter'],
           'final_cells': counts['final_no_filter'], 'final_km2': counts['final_no_filter'] * 0.0004,
           'added_vs_5_cells': counts['added_vs_5'], 'added_vs_5_km2': counts['added_vs_5'] * 0.0004,
           **report_cm, **metrics}
    with (OUT / 'results.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerow(row)
    report = [
        '# Local no-slope control', '', f"**{rec['decision']}**. This scenario omits terrain exclusion and applies the same verified 25-cell, eight-connected cleanup across the full grid.",
        '', 'The map starts from the frozen JBASE raw candidate band. It is a local processing comparison, not a new Earth Engine export or classification.',
        '', '| Result | Cells | Area (km²) |', '|---|---:|---:|',
        f"| Raw candidates | {counts['raw_candidates']:,} | {counts['raw_candidates'] * 0.0004:,.4f} |",
        f"| Removed by patch cleanup | {counts['patch_excluded_no_filter']:,} | {counts['patch_excluded_no_filter'] * 0.0004:,.4f} |",
        f"| Final no-slope map | {counts['final_no_filter']:,} | {counts['final_no_filter'] * 0.0004:,.4f} |",
        f"| Added relative to 5° | {counts['added_vs_5']:,} | {counts['added_vs_5'] * 0.0004:,.4f} |",
        '', '| Shared-footprint agreement | Cells / value |', '|---|---:|',
    ]
    report.extend(f'| {k} | {v:,} |' for k, v in report_cm.items())
    report.extend(f'| {k} | {v:.6f} |' for k, v in metrics.items())
    report += ['', 'UNOSAT values describe satellite-reference agreement, not accuracy. This scenario does not test another elevation model or establish a preferred terrain setting.', '',
               f"Event-date observations on the paired-valid reporting domain: {date_counts['1']:,} cells had one valid event date and {date_counts['2']:,} had two.", '',
               'See run_record.json for input and code hashes, environment, command, timings and full-array checks.']
    (OUT / 'report.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    manifest = {p.name: sha(p) for p in sorted(OUT.iterdir()) if p.is_file()}
    save_json(OUT / 'sha256.json', manifest)
    print('\n'.join(report))
    return 0 if rec['decision'] == 'PASS' else 1

if __name__ == '__main__':
    raise SystemExit(main())

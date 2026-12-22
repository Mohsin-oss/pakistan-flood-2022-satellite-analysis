"""Compute proportional (finite-change) response ratios from archived OAT outputs."""
from pathlib import Path
from datetime import datetime, timezone
import csv, hashlib, json, re, sys

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'paper_conference' / 'phase_a4' / 'tables' / 'table03_processing_sensitivity.csv'
OUT = Path(__file__).resolve().parent / 'standardized_sensitivity.csv'
RECORD = OUT.with_name('standardized_sensitivity_run.json')

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def numeric_setting(text):
    match = re.search(r'[-+]?\d+(?:\.\d+)?', text)
    if not match:
        raise ValueError(f'No numeric setting in {text!r}')
    return float(match.group())

def main():
    before = sha(SOURCE)
    with SOURCE.open(newline='', encoding='utf-8-sig') as f:
        source_rows = list(csv.DictReader(f))
    groups = {}
    for row in source_rows:
        factor = row['factor']
        groups.setdefault(factor, []).append(row)
    out_rows = []
    for factor, rows in groups.items():
        control = next(r for r in rows if r['scenario'].lower() == 'control')
        cv = numeric_setting(control['setting'])
        ca = float(control['control_area_km2'])
        by_value = {numeric_setting(r['setting']): r for r in rows}
        lo, hi = min(v for v in by_value if v != cv), max(v for v in by_value if v != cv)
        record = {'factor': factor, 'domain': control['domain'], 'control_setting': cv,
                  'control_area_km2': ca}
        for label, value in [('lower', lo), ('upper', hi)]:
            row = by_value[value]
            delta_area_pct = 100 * float(row['delta_area_km2']) / ca
            delta_parameter_pct = 100 * (value - cv) / cv
            record[f'{label}_setting'] = value
            record[f'{label}_delta_area_km2'] = float(row['delta_area_km2'])
            record[f'{label}_area_change_pct'] = delta_area_pct
            record[f'{label}_parameter_change_pct'] = delta_parameter_pct
            record[f'{label}_relative_response'] = delta_area_pct / delta_parameter_pct
        out_rows.append(record)
    fields = list(out_rows[0])
    with OUT.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)
    after = sha(SOURCE)
    if after != before:
        raise RuntimeError('Input table changed during calculation')
    record = {'purpose': 'Descriptive relative area response ratios calculated from archived conference one-at-a-time results; no new classification.',
              'started_utc': datetime.now(timezone.utc).isoformat(),
              'command': sys.orig_argv,
              'input_path': str(SOURCE), 'input_sha256': before,
              'script_path': str(Path(__file__).resolve()), 'script_sha256': sha(Path(__file__)),
              'output_path': str(OUT), 'output_sha256': sha(OUT),
              'formula': '(delta area / control area) / (delta parameter / control parameter)',
              'n_rows': len(out_rows), 'decision': 'PASS'}
    RECORD.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(OUT.read_text(encoding='utf-8'))

if __name__ == '__main__':
    main()

"""Distance distribution of Sentinel-2-only cells to joint flood detections.

Uses the accepted 5 degree map and UNOSAT labels only on their shared assessment
footprint. Distances are Euclidean cell-centre distances on the fixed 20 m grid.
This is a spatial description, not evidence of flood propagation or accuracy.
"""
from pathlib import Path
import csv, hashlib, json, platform, sys, time
import numpy as np
import rasterio
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parents[3]
PHASE = ROOT / 'paper_journal' / 'phase_j2'
BASE = ROOT / 'paper_journal' / 'J1 — Establish the baseline'
CONTROL = PHASE / 'j2_2_checkpoint_02_control' / 'run_02' / 'control_5deg.tif'
SHARED = PHASE / 'j2_4_reference_agreement' / 'run_01' / 'shared_footprint.tif'
REFERENCE = ROOT / 'outputs' / 'stage6_2_alignment' / 'unosat3342_on_sentinel2_grid.tif'
OUT = Path(__file__).resolve().parent / 'distance_to_core_run_01'

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''): h.update(b)
    return h.hexdigest()

def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir()
    t0=time.perf_counter()
    paths=[CONTROL,SHARED,REFERENCE,BASE/'JBASE01_R01_masks.tif',PHASE/'j2_1_design/J2_1_review_protocol.md']
    record={'purpose':'Euclidean distance from assessed Sentinel-2-only detections to nearest joint S2-UNOSAT flood cell on shared valid footprint; descriptive only.',
            'command':sys.orig_argv,'python':sys.version,'platform':platform.platform(),
            'numpy':np.__version__,'scipy':__import__('scipy').__version__,
            'rasterio':rasterio.__version__,'gdal':rasterio.__gdal_version__,
            'input_sha256':{str(p):sha(p) for p in paths}}
    with rasterio.open(CONTROL) as c, rasterio.open(SHARED) as s, rasterio.open(REFERENCE) as r:
        assert (c.crs,c.transform,c.width,c.height)==(s.crs,s.transform,s.width,s.height)==(r.crs,r.transform,r.width,r.height)
        assert c.descriptions[1]=='F5' and s.descriptions[0]=='shared_valid'
        final=c.read(2)==1
        shared=s.read(1)==1
        ref_flood=r.read(1)==1
        assessed=r.read(2)==1
        assert np.array_equal(shared,assessed & shared)
    joint=shared & final & ref_flood
    s2_only=shared & final & ~ref_flood
    assert joint.any() and s2_only.any()
    # Sampling is in metres at the 20 m cell-centre spacing.
    dist=distance_transform_edt(~joint, sampling=20.0)
    vals=dist[s2_only]
    edges=[0,20,50,100,250,500,float('inf')]
    labels=['0–20 m','>20–50 m','>50–100 m','>100–250 m','>250–500 m','>500 m']
    rows=[]
    for lo,hi,label in zip(edges[:-1],edges[1:],labels):
        n=int(((vals>lo) & (vals<=hi)).sum()) if lo else int(((vals>=lo)&(vals<=hi)).sum())
        rows.append({'distance_bin':label,'cells':n,'km2':round(n*0.0004,4),
                     'fraction_of_assessed_Sentinel2_only':n/len(vals)})
    with (OUT/'distance_bins.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    record.update({'grid':'EPSG:32642, 20 m cells','shared_cells':int(shared.sum()),
                   'joint_core_cells':int(joint.sum()),'assessed_Sentinel2_only_cells':int(s2_only.sum()),
                   'distance_definition':'straight-line distance from each assessed S2-only cell centre to nearest jointly flood-labelled S2 and UNOSAT cell centre; shared footprint only',
                   'median_m':float(np.median(vals)),'mean_m':float(np.mean(vals)),
                   'p90_m':float(np.percentile(vals,90)),'max_m':float(np.max(vals)),
                   'bins':rows,'interpretation_limit':'Distance to the joint core does not identify when water arrived, demonstrate lateral expansion, or distinguish optical commission from SAR omission.',
                   'elapsed_seconds':time.perf_counter()-t0})
    (OUT/'run_record.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n',encoding='utf8')
    text=("# Distance to jointly detected core\n\n"
          f"On the {int(shared.sum()):,}-cell shared footprint, {int(s2_only.sum()):,} Sentinel-2-positive / UNOSAT-negative cells were assessed. "
          f"Their median distance to the nearest jointly flood-labelled cell was {np.median(vals):.1f} m (90th percentile {np.percentile(vals,90):.1f} m).\n\n"
          "Distance is measured between cell centres on the 20 m grid. It is a spatial description only: the earlier UNOSAT acquisition and composite Sentinel-2 event dates do not permit this pattern to establish flood expansion. See distance_bins.csv and run_record.json.\n")
    (OUT/'report.md').write_text(text,encoding='utf8')
    (OUT/'sha256.json').write_text(json.dumps({p.name:sha(p) for p in OUT.iterdir() if p.is_file()},indent=2)+'\n',encoding='utf8')
    print(text)

if __name__=='__main__': main()

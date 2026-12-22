"""Reconstruct the frozen 5-degree control. Run with the project Python, -B."""
from pathlib import Path
import argparse, datetime as dt, hashlib, inspect, json, platform, sys, time, traceback
from contextlib import ExitStack
import numpy as np
import scipy
import rasterio
from rasterio.windows import Window
from affine import Affine
import pyproj

here = Path(__file__).resolve().parent
design = here.parent / 'j2_1_design'
base = here.parents[1] / 'J1 — Establish the baseline'
project = base.parents[1]
prior = here.parent / 'j2_2_checkpoint_01_synthetic' / 'run_record.json'
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
def load(p):
    return json.loads(p.read_text(encoding='utf-8'))
def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()
p = argparse.ArgumentParser()
p.add_argument('--run', default='run_02')
args = p.parse_args()
if Path(args.run).name != args.run or args.run in ('.','..'):
    raise SystemExit('Use a new run folder name')
out = here / args.run
out.mkdir(exist_ok=False)
record = dict(start_utc=utc(), cwd=str(Path.cwd()), argv=sys.orig_argv, environment=dict(
    python=sys.version, executable=sys.executable, platform=platform.platform(), numpy=np.__version__,
    scipy=scipy.__version__, rasterio=rasterio.__version__, gdal=rasterio.__gdal_version__, pyproj=pyproj.__version__),
    checks={}, mismatch_examples={}, code_sha256={str(Path(__file__).resolve()):sha(Path(__file__))})
start = time.perf_counter()
def check(name, actual, expected):
    record['checks'][name]=dict(observed=actual, expected=expected, passed=actual==expected)
def require(condition, msg):
    if not condition: raise ValueError(msg)
def reconstruct():
    m=base/'JBASE01_R01_masks.tif'
    d=base/'JBASE01_R01_diagnostics.tif'
    ref=project/'outputs/stage6_2_alignment/unosat3342_on_sentinel2_grid.tif'
    j1=load(base/'verification_R01.json')
    frozen={m:j1['input_sha256'][str(m)],ref:j1['input_sha256'][str(ref)],
            d:load(base/'diagnostics_verification_R01.json')['input_sha256'][d.name]}
    frozen.update({base/n:v for n,v in load(base/'csv_execution_review_R01.json')['csv_sha256'].items()})
    cp=load(prior)
    require(cp['decision']=='PASS','Checkpoint 1 status')
    frozen.update({Path(n):v for n,v in cp['sha256'].items()})
    record['input_sha256']={str(path):sha(path) for path in frozen}
    for path,expected in frozen.items():
        require(record['input_sha256'][str(path)]==expected, 'Identity mismatch: '+str(path))
    r1=load(here/'run_01/review_run_record.json')
    expected_files={**r1['code_sha256'], **r1['input_sha256'],r1['reconstructed_tif']['path']:r1['reconstructed_tif']['sha256'],str(prior):r1['prior_record_sha256']}
    for name,digest in expected_files.items():
        actual=record['input_sha256'].get(name) or sha(Path(name))
        require(actual==digest,'Run 01 identity mismatch: '+name)
    record['run01_verified_hashes']=expected_files
    record['prior_documents_snapshot']={str(p):sha(p) for p in (here/'run_01').glob('*') if p.is_file()}
    sys.path.insert(0,str(design))
    from patch_rule import keep25
    require(Path(inspect.getfile(keep25)).resolve()==design/'patch_rule.py','Imported function path')
    record['code_sha256'][str(design/'patch_rule.py')]=sha(design/'patch_rule.py')
    record['keep25_source_utf8_sha256']=hashlib.sha256(inspect.getsource(keep25).encode()).hexdigest()
    record['prior_record_sha256']=sha(prior)
    names=[('flood','valid_observation','raw_candidate','post_slope','baseline_valid','event_valid','slope_valid'),
           ('baseline_mndwi','event_mndwi','delta_mndwi','slope_degrees','baseline_valid_dates','event_valid_dates','mndwi_20220829','mndwi_20220831'),
           ('unosat_flood','unosat_assessed','shared_valid')]
    with ExitStack() as stack:
        mask,diag,reference=[stack.enter_context(rasterio.open(path)) for path in (m,d,ref)]
        for ds,bands,dtype,nodata in zip((mask,diag,reference),names,['uint8','float32','uint8'],[255,-9999,255]):
            require(ds.crs.to_epsg()==32642 and ds.shape==(9478,7014) and ds.transform==Affine(20,0,320440,0,-20,3109600),'Grid: '+ds.name)
            require(ds.descriptions==bands and ds.dtypes==(dtype,)*len(bands) and ds.nodata==nodata,'Schema: '+ds.name)
        record['grid_schema']='All three frozen grids, bands, types and nodata matched J1'
        valid=mask.read(2)==1
        raw=mask.read(3)
        slope=diag.read(4)
        eligible=valid & (raw==1) & (mask.read(7)==1) & np.isfinite(slope) & (slope!=-9999)
        check('raw_without_valid_slope',int(np.count_nonzero(valid & (raw==1) & ~eligible)),0)
        t=np.float32(5)
        record['float32_raw_candidate_bins']=[dict(degrees=float(k),cells=int(np.count_nonzero(eligible & (slope==k)))) for k in
                [np.nextafter(t,np.float32(-np.inf)),t,np.nextafter(t,np.float32(np.inf))]]
        post=eligible & (slope<=t)
        final=keep25(post)
        profile=mask.profile.copy()
        profile.update(count=2,compress='deflate')
        dest=out/'control_5deg.tif'
        # Use only invariant bytes to define storage outside the paired domain.
        from collections import Counter
        from itertools import islice
        tally=Counter()
        for y in range(0,mask.height,128):
            w=Window(0,y,mask.width,min(128,mask.height-y))
            fields=mask.read([3,2,5,6,7],window=w)
            off=fields[1]!=1
            rows,nums=np.unique(fields[:,off].T,axis=0,return_counts=True)
            for row,n in zip(rows,nums): tally[tuple(map(int,row))]+=int(n)
        record['off_valid_columns']=['raw_candidate','valid_observation','baseline_valid','event_valid','slope_valid']
        record['off_valid_crosstab']=[dict(bytes=list(row),cells=n) for row,n in sorted(tally.items())]
        require(all(row[0] in (0,255) for row in tally),'Unsupported off-valid raw byte')
        with rasterio.open(dest,'w',**profile) as dst:
            for i,(name,data) in enumerate([('P5',post),('F5',final)],1):
                dst.write(np.where(valid,data,raw).astype('uint8'),i)
                dst.set_band_description(i,name)
        with rasterio.open(dest) as written, rasterio.open(here/'run_01/control_5deg.tif') as previous:
            require((written.crs,written.shape,written.transform)==(mask.crs,mask.shape,mask.transform) and written.descriptions==('P5','F5') and written.dtypes==('uint8','uint8') and written.nodata==255,'Reopened output schema')
            groups={'paired_valid':valid,'off_valid_zero':~valid&(raw==0),'off_valid_nodata':~valid&(raw==255)}
            record['category_cells']={k:int(v.sum()) for k,v in groups.items()}
            check('partition_cells',sum(record['category_cells'].values()),mask.height*mask.width)
            for i,(name,target) in enumerate([('P5',4),('F5',1)],1):
                observed=written.read(i)
                archived=mask.read(target)
                diff=observed!=archived
                check(name+'_full_array_mismatches',int(diff.sum()),0)
                for category,group in groups.items():
                    check(name+'_'+category+'_mismatches',int(np.count_nonzero(diff&group)),0)
                check(name+'_valid_differences_from_run01',int(np.count_nonzero(valid&(observed!=previous.read(i)))),0)
                examples=[]
                for row in islice(np.flatnonzero(diff.any(axis=1)),5):
                    for col in np.flatnonzero(diff[row])[:5-len(examples)]:
                        x,y=mask.xy(int(row),int(col))
                        value=float(slope[row,col])
                        examples.append(dict(row=int(row),column=int(col),x=x,y=y,valid=bool(valid[row,col]),raw=int(raw[row,col]),slope=value if np.isfinite(value) else None,expected=int(archived[row,col]),observed=int(observed[row,col])))
                record['mismatch_examples'][name]=examples
        record['reconstructed_tif']=dict(path=str(dest),sha256=sha(dest))
        del eligible,observed,archived,diff
        # Report only after whole-grid connectivity and both full-array comparisons.
        counts={}
        def add(k,z):
            counts[k]=counts.get(k,0)+int(np.count_nonzero(z))
        transform=pyproj.Transformer.from_crs(32642,4326,always_xy=True)
        xs=320440+(np.arange(mask.width)+.5)*20
        for y in range(0,mask.height,128):
            h=min(128,mask.height-y)
            w=Window(0,y,mask.width,h)
            sl=slice(y,y+h)
            ys=3109600-(np.arange(y,y+h)+.5)*20
            lon,lat=transform.transform(*np.broadcast_arrays(xs[None,:],ys[:,None]))
            inside=(lon>=67.2)&(lon<=68.6)&(lat>=26.4)&(lat<=28.1)
            domain=inside&valid[sl]
            bv,ev,sv=mask.read([5,6,7],window=w)==1
            b,e,delta,terrain=diag.read([1,2,3,4],window=w)
            present=lambda z: np.isfinite(z)&(z!=-9999)
            add('invariant_errors',inside&((bv!=present(b))|(ev!=present(e))|(sv!=present(terrain))|(valid[sl]!=(bv&ev))|(valid[sl]!=present(delta))))
            add('raw_rule_errors',domain&((raw[sl]==1)!=((e.astype('float64')>=0.10994999254541872)&(delta.astype('float64')>=0.4200440926570086))))
            c=raw[sl]==1
            pp=post[sl]
            ff=final[sl]
            rf,assessed,historical=reference.read(window=w)
            shared=domain&(assessed==1)
            for key,arr in [('AOI',inside),('valid',domain),('raw',domain&c),('P5',domain&pp),('F5',domain&ff),('direct_loss',domain&c&~pp),('patch_loss',domain&pp&~ff),('nesting_errors',domain&((ff&~pp)|(pp&~c))),('shared',shared),('shared_mask_errors',shared!=(historical==1)),('TP',shared&ff&(rf==1)),('FN',shared&~ff&(rf==1)),('FP',shared&ff&(rf==0)),('TN',shared&~ff&(rf==0))]:
                add(key,arr)
        expected=dict(AOI=65260928,valid=61050824,raw=23008251,P5=22441190,F5=22129740,direct_loss=567061,patch_loss=311450,shared=41240062,TP=13305161,FN=1381840,FP=5279646,TN=21273415,invariant_errors=0,raw_rule_errors=0,nesting_errors=0,shared_mask_errors=0)
        for k,v in expected.items(): check(k,counts[k],v)
        check('loss_balance',counts['raw']-counts['direct_loss']-counts['patch_loss']-counts['F5'],0)
        check('F5_km2',round(counts['F5']*.0004,4),8851.8960)
try:
    reconstruct()
except Exception:
    record['error']=traceback.format_exc()
ok='error' not in record and all(v['passed'] for v in record['checks'].values())
record.update(decision='PASS' if ok else 'HOLD',end_utc=utc(),elapsed_seconds=round(time.perf_counter()-start,3),exit_status=0 if ok else 1)
(out/'run_record.json').write_text(json.dumps(record,indent=2,allow_nan=False),encoding='utf8')
lines=['# J2.2 checkpoint 2 — local 5° reconstruction','',record['decision'],'','Whole-grid eight-connected cleanup preceded all AOI and reference accounting. The control targets were read for comparison only.','', '| Check | Expected | Observed |','|---|---:|---:|']
for k,v in record['checks'].items(): lines.append(f"| {k} | {v['expected']:,} | {v['observed']:,} |")
lines+=['','Raw candidates in successive float32 slope bins: '+', '.join(f"{v['degrees']}° = {v['cells']} cells" for v in record.get('float32_raw_candidate_bins',[]))+'.','','See run_record.json for input identities, code, environment, command, timing and mismatch examples. The two reconstructed bands are retained in control_5deg.tif. Historical Stage 6/7 difference remains unresolved.']
lines+=['','## Off-valid encoding','',
        'The J1 export applies paired validity and uses byte 255 for nodata. The observed raw band also contains stored zeros outside paired validity. Run 02 carries the raw byte through only outside paired validity and writes the independently computed binary class on paired-valid cells. Off-valid bytes do not enter detection, area or reference totals. The reconstruction uses no target values or run 01 mismatch locations. The full-array checks read back both output bands after the writer closed.','',
        '| raw_candidate | valid_observation | baseline_valid | event_valid | slope_valid | Cells |','|---:|---:|---:|---:|---:|---:|']
for row in record.get('off_valid_crosstab',[]):
    lines.append('| '+' | '.join(map(str,row['bytes']))+f" | {row['cells']:,} |")
if 'error' in record: lines.append(record['error'])
(out/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
print('\n'.join(lines))
sys.exit(record['exit_status'])

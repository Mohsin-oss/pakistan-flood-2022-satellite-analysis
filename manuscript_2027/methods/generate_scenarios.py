"""Run with project Python -B. All outputs go to a fresh run directory."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, csv, hashlib, inspect, json, platform, sys, time, traceback
import numpy as np
import rasterio, scipy, pyproj
from rasterio.windows import Window

here = Path(__file__).resolve().parent
phase = here.parent
base = phase.parent / 'J1 — Establish the baseline'
control_dir = phase / 'j2_2_checkpoint_02_control'
accepted = control_dir / 'run_02'
design = phase / 'j2_1_design'
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf8'))
def save(p,data): p.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8')
def require(ok,message):
    if not ok: raise ValueError(message)
def now(): return datetime.now(timezone.utc).isoformat()

parser=argparse.ArgumentParser()
parser.add_argument('--run',default='run_01')
args=parser.parse_args()
require(Path(args.run).name==args.run and args.run not in ('.','..'),'Use a new run name')
out=here/args.run
out.mkdir(exist_ok=False)
start=time.perf_counter()
rec=dict(started_utc=now(),argv=sys.orig_argv,cwd=str(Path.cwd()),python=sys.version,platform=platform.platform(),
         libraries=dict(numpy=np.__version__,scipy=scipy.__version__,rasterio=rasterio.__version__,GDAL=rasterio.__gdal_version__,pyproj=pyproj.__version__),
         driver_sha256=digest(Path(__file__)),checks={},cutoff_bins={},rows=[])
def gate(key,value,expected=0):
    value=int(value)
    rec['checks'][key]={'observed':value,'expected':expected}
    require(value==expected,f'{key}: observed {value}, expected {expected}')
def execute():
    manifest=load(accepted/'sha256.json')
    old=load(accepted/'run_record.json')
    frozen={**old['input_sha256'],**old['prior_documents_snapshot'],**old['run01_verified_hashes']}
    frozen.update({str(control_dir/name):value for name,value in manifest.items()})
    for name,value in frozen.items(): require(digest(Path(name))==value,'Hash mismatch: '+name)
    rec['verified_sha256']=frozen
    require(old['decision']=='PASS' and all(v['passed'] for v in old['checks'].values()),'5-degree comparator status')
    sys.path.insert(0,str(design))
    from patch_rule import keep25
    require(Path(inspect.getfile(keep25)).resolve()==design/'patch_rule.py','Wrong keep25 module')
    require(hashlib.sha256(inspect.getsource(keep25).encode()).hexdigest()==old['keep25_source_utf8_sha256'],'Wrong keep25 source')
    with rasterio.open(base/'JBASE01_R01_masks.tif') as m:
        valid=m.read(2)==1
        raw=m.read(3)
        slope_valid=m.read(7)==1
        profile=m.profile.copy()
        signature=(m.crs,m.shape,m.transform)
    with rasterio.open(base/'JBASE01_R01_diagnostics.tif') as d:
        require((d.crs,d.shape,d.transform)==signature and d.descriptions[3]=='slope_degrees' and d.dtypes[3]=='float32','Slope schema')
        slope=d.read(4)
    candidate=valid & (raw==1)
    gate('candidates_without_valid_slope',np.count_nonzero(candidate & ~(slope_valid & np.isfinite(slope) & (slope!=-9999))))
    del slope_valid
    gate('off_valid_zero',np.count_nonzero(~valid & (raw==0)),1202398)
    gate('off_valid_nodata',np.count_nonzero(~valid & (raw==255)),4212052)
    gate('full_grid_valid',valid.sum(),61064242)
    with rasterio.open(accepted/'control_5deg.tif') as c:
        require((c.crs,c.shape,c.transform)==signature and c.descriptions==('P5','F5'),'Control schema')
        pc,fc=c.read()
    pc=pc==1
    fc=fc==1
    # Same pixel-centre test as the accepted control. D is only used for summaries.
    domain=np.zeros_like(valid)
    inv=pyproj.Transformer.from_crs(32642,4326,always_xy=True)
    t=signature[2]
    xs=t.c+(np.arange(domain.shape[1])+.5)*t.a
    for y in range(0,len(domain),128):
        sl=slice(y,min(y+128,len(domain)))
        ys=t.f+(np.arange(sl.start,sl.stop)+.5)*t.e
        lon,lat=inv.transform(*np.broadcast_arrays(xs[None,:],ys[:,None]))
        domain[sl]=valid[sl]&(lon>=67.2)&(lon<=68.6)&(lat>=26.4)&(lat<=28.1)
    gate('reporting_domain',domain.sum(),61050824)
    gate('reporting_raw',np.count_nonzero(domain&candidate),23008251)
    profile.update(count=4,dtype='uint8',nodata=255,compress='deflate')
    for limit in [3,5,7]:
        if limit==5:
            post,final=pc,fc
            direct=candidate&~post
            patch=post&~final
        else:
            threshold=np.float32(limit)
            rec['cutoff_bins'][limit]=[dict(degrees=float(v),full_valid_raw=int(np.count_nonzero(candidate&(slope==v))),reporting_raw=int(np.count_nonzero(domain&candidate&(slope==v)))) for v in (np.nextafter(threshold,np.float32(-np.inf)),threshold,np.nextafter(threshold,np.float32(np.inf)))]
            post=candidate&(slope<=threshold)
            final=keep25(post)
            direct=candidate&~post
            patch=post&~final
            path=out/f'slope_{limit}deg.tif'
            names=('post_slope','final','direct_exclusion','patch_exclusion')
            with rasterio.open(path,'w',**profile) as dst:
                for i,(name,a) in enumerate(zip(names,[post,final,direct,patch]),1):
                    dst.write(np.where(valid,a,raw).astype('uint8'),i)
                    dst.set_band_description(i,name)
            with rasterio.open(path) as saved:
                require((saved.crs,saved.shape,saved.transform)==signature and saved.descriptions==names and saved.nodatavals==(255,)*4 and saved.dtypes==('uint8',)*4,'Reopened schema')
                for i,(name,a) in enumerate(zip(names,[post,final,direct,patch]),1):
                    byte=saved.read(i)
                    gate(f'S{limit}_{name}_encoding_or_value_mismatches',np.count_nonzero(byte!=np.where(valid,a,raw)))
                post,final,direct,patch=(saved.read(i)==1 for i in range(1,5))
            for stage,scenario,control in [('post',post,pc),('final',final,fc)]:
                violation=scenario&~control if limit==3 else control&~scenario
                gate(f'S{limit}_{stage}_nesting_violations',np.count_nonzero(valid&violation))
        membership=direct.astype('uint8')+patch+final
        gate(f'S{limit}_partition_errors',np.count_nonzero(valid&(membership!=candidate)))
        counts={key:int(np.count_nonzero(domain&layer)) for key,layer in
                [('raw',candidate),('post_slope',post),('direct_exclusion',direct),('patch_exclusion',patch),('final',final),
                 ('added_vs_5',final&~fc),('removed_vs_5',fc&~final)]}
        row={'degrees':limit}
        for key,num in counts.items():
            row[key+'_cells']=num
            row[key+'_km2']=round(num*.0004,4)
        rec['rows'].append(row)
    with (out/'results.csv').open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rec['rows'][0]))
        writer.writeheader()
        writer.writerows(rec['rows'])
    hist=base.parents[1]/'outputs/stage7-mndwi/stage7_3_slope_sensitivity.csv'
    with hist.open(encoding='utf-8-sig') as f:
        past={int(r['slope_limit_deg']):int(float(r['flood_pixels'])) for r in csv.DictReader(f)}
    rec['historical_context']={'file':str(hist),'sha256':digest(hist),'local_minus_stage7_final_cells':{r['degrees']:r['final_cells']-past[r['degrees']] for r in rec['rows']},'stage7_final_cells':past}
try:
    execute()
    rec['decision']='PASS'
except Exception:
    rec['decision']='HOLD'
    rec['error']=traceback.format_exc()
rec.update(end_utc=now(),elapsed_seconds=round(time.perf_counter()-start,3),exit_status=int(rec['decision']!='PASS'))
save(out/'run_record.json',rec)
lines=['# Checkpoint 3 · Local terrain scenarios','',rec['decision']+' for scenario generation and quality checks on frozen JBASE products. Exact cloud equivalence at 3° and 7° remains unverified.','','| Cutoff | Direct exclusions | Patch exclusions | Final cells | Final km² | Added vs 5° | Removed vs 5° |','|---|---:|---:|---:|---:|---:|---:|']
for r in rec['rows']:
    lines.append('| {degrees}° | {direct_exclusion_cells:,} | {patch_exclusion_cells:,} | {final_cells:,} | {final_km2:,.4f} | {added_vs_5_cells:,} | {removed_vs_5_cells:,} |'.format(**r))
lines+=['','Each scenario TIFF stores post-slope candidates, final detections, direct slope exclusions and subsequent patch exclusions, in that order. On paired-valid cells each band is binary. Elsewhere all four bands carry the original raw storage byte, 0 or 255. The frozen validity mask determines eligibility. All area and change summaries use the same 61,050,824 valid study-area cells. Each cell represents 0.0004 km². The 5° row uses the accepted run 02 comparator. See results.csv for counts and areas of every category.','','| Cutoff | Float32 bin (degrees) | Raw candidates on full valid grid | Raw candidates on reporting domain |','|---|---:|---:|---:|']
for lim,bins in rec['cutoff_bins'].items():
    for b in bins: lines.append(f"| {lim}° | {b['degrees']} | {b['full_valid_raw']} | {b['reporting_raw']} |")
if rec['decision']=='PASS':
    lines+=['','Both reopened rasters matched the generated values and storage categories for all four bands. Pixelwise post-slope and final nesting checks and disjoint raw-candidate partitions passed across the full paired-valid grid. Historical Stage 7 totals use a different control and denominator. Local minus historical final cell counts: '+str(rec['historical_context']['local_minus_stage7_final_cells'])+'. The cause of these historical differences remains unresolved.']
else: lines.append(rec['error'])
(out/'decision.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
save(out/'sha256.json',{str(p.resolve()):digest(p) for p in [Path(__file__),*sorted(out.iterdir())] if p.is_file()})
print('\n'.join(lines))
sys.exit(rec['exit_status'])

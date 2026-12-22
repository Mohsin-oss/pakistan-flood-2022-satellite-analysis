"""J2.4 local paired comparisons. Run with project Python -B compare.py RUN_NAME."""
import csv, datetime, hashlib, json, platform, sys, time, traceback
from pathlib import Path
import numpy as np
import pyproj, rasterio

here=Path(__file__).resolve().parent
phase=here.parent
base=phase.parent/'J1 — Establish the baseline'
ref=phase.parents[1]/'outputs/stage6_2_alignment/unosat3342_on_sentinel2_grid.tif'
j23=phase/'j2_3_spatial_attribution/run_01'
control=phase/'j2_2_checkpoint_02_control/run_02'
scenarios=phase/'j2_2_checkpoint_03_scenarios/run_01'
maps={3:scenarios/'slope_3deg.tif',5:control/'control_5deg.tif',7:scenarios/'slope_7deg.tif'}
mechanisms={3:j23/'removed_at_3_vs_5.tif',7:j23/'added_at_7_vs_5.tif'}
def load(p): return json.loads(p.read_text(encoding='utf8'))
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def table(path,rows):
    with path.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
name=sys.argv[1]
require(name.isidentifier(),'Use a new folder name')
out=here/name
out.mkdir(exist_ok=False)
t0=time.perf_counter()
rec=dict(started_utc=now(),argv=sys.orig_argv,cwd=str(Path.cwd()),driver_sha256=sha(Path(__file__)),python=sys.version,platform=platform.platform(),numpy=np.__version__,pyproj=pyproj.__version__,rasterio=rasterio.__version__,gdal=rasterio.__gdal_version__,checks={})
def gate(key,a,b):
    rec['checks'][key]=dict(observed=a,expected=b)
    require(a==b,key)
def main():
    a=load(j23/'run_record.json'); c=load(control/'run_record.json'); s=load(scenarios/'run_record.json')
    require(all(x['decision']=='PASS' for x in (a,c,s)),'Upstream decision')
    mask=base/'JBASE01_R01_masks.tif'
    paths=[mask,phase/'j2_1_design/J2_1_review_protocol.md',ref,*maps.values(),*mechanisms.values(),j23/'attribution.csv',control/'run_record.json',scenarios/'run_record.json']
    expected={**c['input_sha256'],**a['verified_inputs'],**a['outputs_sha256']}
    rec['input_hashes']={str(p):sha(p) for p in paths}
    require(all(rec['input_hashes'][str(p)]==expected[str(p)] for p in paths),'Input identity mismatch')
    rec['j23_record_sha256']=sha(j23/'run_record.json')
    with rasterio.open(mask) as d:
        require(d.descriptions[1]=='valid_observation' and d.nodata==255,'Validity band')
        valid=d.read(2)==1;sig=(d.shape,d.crs,d.transform);t=d.transform
        require(d.shape==(9478,7014) and d.crs.to_epsg()==32642 and tuple(t)[:6]==(20,0,320440,0,-20,3109600),'Baseline grid')
        profile=d.profile.copy()
    def band(path,i,desc):
        with rasterio.open(path) as d:
            require((d.shape,d.crs,d.transform)==sig and d.descriptions[i-1]==desc and d.nodata==255 and d.dtypes[i-1]=='uint8','Alignment/schema '+str(path))
            return d.read(i)
    inv=pyproj.Transformer.from_crs(32642,4326,always_xy=True)
    inside=np.zeros_like(valid)
    xs=t.c+(np.arange(valid.shape[1])+.5)*20
    for y in range(0,len(valid),128):
        ys=t.f-(np.arange(y,min(y+128,len(valid)))+.5)*20
        lon,lat=inv.transform(*np.broadcast_arrays(xs[None,:],ys[:,None]))
        inside[y:y+len(ys)]=(lon>=67.2)&(lon<=68.6)&(lat>=26.4)&(lat<=28.1)
    domain=inside&valid
    assessed=band(ref,2,'unosat_assessed')
    shared=domain&(assessed==1)
    encoded=np.where(inside,shared,255).astype('uint8')
    gate('shared_band_byte_mismatches',int(np.count_nonzero(encoded!=band(ref,3,'shared_valid'))),0)
    gate('reporting_domain',int(domain.sum()),61050824)
    gate('shared_cells',int(shared.sum()),41240062)
    rec['domain_reference_unknown']=int((domain&~shared).sum())
    rec['unobserved_inside_AOI']=int((inside&~valid).sum())
    profile.update(count=1,dtype='uint8',nodata=255,compress='deflate')
    with rasterio.open(out/'shared_footprint.tif','w',**profile) as dst:
        dst.write(encoded,1);dst.set_band_description(1,'shared_valid')
    rf=band(ref,1,'unosat_flood')
    require(np.isin(rf[shared],[0,1]).all(),'Reference classes')
    # R index 0=flood, 1=assessed non-flood, 2=reference unknown within D.
    refcat=np.where(shared,np.where(rf==1,0,1),2).astype('uint8')
    del encoded,valid,inside,rf,assessed
    def read_final(k):
        z=band(maps[k],2,'F5' if k==5 else 'final')
        require(np.isin(z[domain],[0,1]).all(),'Invalid detection on D')
        return z==1
    def confusion(f):
        tn,fp,fn,tp=map(int,np.bincount((refcat[shared]==0).astype('uint8')*2+f[shared],minlength=4))
        return dict(TP=tp,FN=fn,FP=fp,TN=tn,precision=tp/(tp+fp),recall=tp/(tp+fn),F1=2*tp/(2*tp+fp+fn),IoU=tp/(tp+fp+fn))
    baseline=read_final(5)
    scores={5:confusion(baseline)}
    for key,n in dict(TP=13305161,FN=1381840,FP=5279646,TN=21273415).items(): gate('control_'+key,scores[5][key],n)
    transitions=[];detail=[];fractions=[];recon=[]
    headers=['reference_flood','assessed_nonflood','reference_unknown']
    with (j23/'attribution.csv').open() as fp:
        previous={(r['contrast'],r['mechanism']):int(r['cells']) for r in csv.DictReader(fp)}
    for k,total in [(3,2473118),(7,423058)]:
        f=read_final(k);scores[k]=confusion(f)
        # Transition index (baseline*2 + scenario): NN, NP, PN, PP.
        tr=baseline[domain].astype('uint8')*2+f[domain]
        cats=refcat[domain]
        counts=np.bincount(3*tr+cats,minlength=12).reshape(4,3)
        for i,label in enumerate(['stable_negative','added','removed','stable_positive']):
            for h,n in zip(headers,counts[i]):
                transitions.append(dict(scenario=k,relative_to=5,transition=label,reference=h,cells=int(n),km2=round(int(n)*.0004,4)))
        gate(f'domain_partition_{k}',int(counts.sum()),61050824)
        gate(f'assessed_partition_{k}',int(counts[:,:2].sum()),41240062)
        changed=tr== (2 if k==3 else 1)
        gate(f'changed_{k}',int(changed.sum()),total)
        gate(f'reverse_{k}',int((tr==(1 if k==3 else 2)).sum()),0)
        direction=mechanisms[k].stem
        m=band(mechanisms[k],1,direction)
        require(np.array_equal(m!=255,domain),'Attribution domain')
        mc=m[domain]
        require(np.array_equal(mc>0,changed) and np.isin(mc,[0,1,2,3]).all(),'Attribution alignment')
        by=np.bincount(3*mc+cats,minlength=12).reshape(4,3)
        gate(f'mechanism_reference_partition_{k}',by[1:].sum(axis=0).tolist(),counts[2 if k==3 else 1].tolist())
        for i,label in enumerate(['direct','patch_split','patch_single_shrink'],1):
            n=int(by[i].sum()); ass=int(by[i,:2].sum()); flooded=int(by[i,0])
            gate(f'{k}_{label}_j23',n,previous[direction,label])
            for h,b in zip(headers,by[i]):
                detail.append(dict(contrast=direction,mechanism=label,reference=h,cells=int(b),km2=round(int(b)*.0004,4)))
            fractions.append(dict(contrast=direction,mechanism=label,all_changed_mechanism_cells=n,assessed_mechanism_cells=ass,reference_flood_cells=flooded,fraction_assessed_of_all_mechanism=ass/n if n else None,fraction_flood_of_assessed_mechanism=flooded/ass if ass else None))
        dtp,dfp=map(int,(counts[1]-counts[2])[:2])
        for key,implied in dict(TP=dtp,FN=-dtp,FP=dfp,TN=-dfp).items():
            observed=scores[k][key]-scores[5][key]
            gate(f'{k}_delta_{key}',observed,implied)
            recon.append(dict(scenario=k,relative_to=5,count=key,observed_delta=observed,transition_implied_delta=implied))
    score_rows=[dict(cutoff_deg=k,shared_cells=41240062,**scores[k],**{'delta_'+n:v-scores[5][n] for n,v in scores[k].items()}) for k in (3,5,7)]
    for filename,rows in [('agreement',score_rows),('transitions',transitions),('changed_mechanisms',detail),('mechanism_fractions',fractions),('reconciliation',recon)]:
        table(out/(filename+'.csv'),rows)
    lines=['# J2.4 · PASS','',f'One byte-identical assessment footprint covers 41,240,062 cells (16,496.0248 km²). Of the paired-valid study area, {rec["domain_reference_unknown"]:,} cells have unknown reference status. Another {rec["unobserved_inside_AOI"]:,} AOI cells lack paired Sentinel-2 observations. Footprint raster: 1 shared, 0 other AOI cells, 255 exterior.','', '| Slope | TP | FN | FP | TN | Precision | Recall | F1 | IoU |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in score_rows: lines.append('| {cutoff_deg}° | {TP:,} | {FN:,} | {FP:,} | {TN:,} | {precision:.6f} | {recall:.6f} | {F1:.6f} | {IoU:.6f} |'.format(**r))
    lines+=['',f"At 3°, removal of {scores[5]['FP']-scores[3]['FP']:,} detections over assessed non-flood reduced false positives. Removal of {scores[5]['TP']-scores[3]['TP']:,} over reference flood reduced true positives.",'',f"At 7°, newly detected pixels included {scores[7]['TP']-scores[5]['TP']:,} over reference flood and {scores[7]['FP']-scores[5]['FP']:,} over assessed non-flood.",'','All changed-pixel mechanism totals reproduce J2.3, and reference-labelled transitions explain every confusion-count delta exactly. Fraction assessed uses all changed cells of that mechanism. Fraction mapped as flood by UNOSAT uses only its assessed changed cells. All transition and mechanism areas use 0.0004 km²/cell. Metric deltas are scenario minus 5° in absolute units.','','UNOSAT Product 3342 is preliminary and covers part of the study area. Its 27 August observation precedes the Sentinel-2 dates by 2–4 days. The scores quantify satellite-reference agreement on the shared footprint.']
    (out/'decision.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
try:
    main();rec['decision']='PASS'
except Exception:
    rec['decision']='HOLD';rec['error']=traceback.format_exc()
    (out/'decision.md').write_text('# J2.4 · HOLD\n\n'+rec['error'],encoding='utf8')
rec.update(end_utc=now(),duration_seconds=round(time.perf_counter()-t0,3),outputs_sha256={p.name:sha(p) for p in sorted(out.iterdir())},exit_status=int(rec['decision']!='PASS'))
(out/'run_record.json').write_text(json.dumps(rec,allow_nan=False,indent=2),encoding='utf8')
print((out/'decision.md').read_text(encoding='utf8'))
sys.exit(rec['exit_status'])

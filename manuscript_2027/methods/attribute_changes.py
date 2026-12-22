"""Run from this directory using the existing project Python with -B."""
import argparse, csv, datetime, gzip, hashlib, json, platform, sys, time, traceback
from pathlib import Path
import numpy as np
import pyproj, rasterio, scipy
from scipy import ndimage

HERE=Path(__file__).resolve().parent
PHASE=HERE.parent
S=PHASE/'j2_2_checkpoint_03_scenarios/run_01'
B=PHASE/'j2_2_checkpoint_02_control/run_02'
BASE=PHASE.parent/'J1 — Establish the baseline/JBASE01_R01_masks.tif'
PROTO=PHASE/'j2_1_design/J2_1_review_protocol.md'
INPUT={3:S/'slope_3deg.tif',5:B/'control_5deg.tif',7:S/'slope_7deg.tif'}
CODES={1:'direct',2:'patch_split',3:'patch_single_shrink'}
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf8'))
def require(ok,msg):
    if not ok: raise ValueError(msg)
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def chunks(n):
    for y in range(0,n,256): yield slice(y,min(y+256,n))
def verify():
    refs=load(S/'sha256.json')
    expected={p:refs[str(p)] for p in (INPUT[3],INPUT[7],S/'run_record.json')}
    expected.update({B.parent/k:v for k,v in load(B/'sha256.json').items()})
    for p,h in expected.items(): require(sha(p)==h,'Hash mismatch '+str(p))
    sr=load(S/'run_record.json')
    require(sr['decision']==load(B/'run_record.json')['decision']=='PASS','Upstream decision')
    for p in [BASE,PROTO]:
        expected[p]=sr['verified_sha256'][str(p)]
        require(sha(p)==expected[p],'Hash mismatch '+str(p))
    return {str(p):v for p,v in expected.items()}

def domains(valid,t):
    # Codes 1 NW, 2 NE, 3 SW, 4 SE, geographic midlines of the approved AOI.
    zone=np.zeros(valid.shape,np.uint8)
    inverse=pyproj.Transformer.from_crs(32642,4326,always_xy=True)
    x=t.c+(np.arange(valid.shape[1])+.5)*t.a
    for sl in chunks(len(valid)):
        y=t.f+(np.arange(sl.start,sl.stop)+.5)*t.e
        lon,lat=inverse.transform(*np.broadcast_arrays(x[None,:],y[:,None]))
        on=valid[sl]&(lon>=67.2)&(lon<=68.6)&(lat>=26.4)&(lat<=28.1)
        zone[sl]=np.where(on,1+(lon>=67.9).astype('u1')+2*(lat<27.25),0)
    require(np.count_nonzero(zone)==61050824,'Reporting domain differs')
    return zone

def read_pair(limit,valid,profile):
    with rasterio.open(INPUT[limit]) as d:
        require(d.shape==valid.shape and d.transform==profile['transform'] and d.crs==profile['crs'] and d.nodata==255,'Input schema')
        names=('P5','F5') if limit==5 else ('post_slope','final')
        require(d.descriptions[:2]==names,'Band order')
        post,final=(d.read(i)==1 for i in (1,2))
    require(not np.any((post|final)&~valid),'Off-valid detection')
    return post,final

def components(mask,final):
    labels,n=ndimage.label(mask,structure=np.ones((3,3),np.uint8))
    sizes=np.bincount(labels.ravel(),minlength=n+1); sizes[0]=0
    for sl in chunks(len(mask)):
        require(np.array_equal(sizes[labels[sl]]>=25,final[sl]),'Component sizes disagree with final map')
    return labels,sizes

def attribute(low,high,label,total,valid,zone,profile,out):
    loose,lf=read_pair(high,valid,profile)
    tight,tf=read_pair(low,valid,profile)
    require(not np.any(tight&~loose) and not np.any(tf&~lf),'Unexpected reverse change')
    # Label full post-slope masks including all small foreground pieces.
    parent,ps=components(loose,lf)
    child,cs=components(tight,tf)
    owner=np.zeros(len(cs),np.int32)
    for sl in chunks(len(valid)):
        on=tight[sl]
        owner[child[sl][on]]=parent[sl][on]
    require(np.all(owner[1:]>0),'Orphan child')
    children=np.bincount(owner[1:],minlength=len(ps))
    grid=np.zeros(valid.shape,np.uint8)
    affected=np.zeros(len(ps),bool)
    trace_counts=np.zeros(len(cs),np.int64)
    for sl in chunks(len(valid)):
        on=tight[sl]
        require(np.array_equal(owner[child[sl][on]],parent[sl][on]),'Child spans parents')
        change=lf[sl]&~tf[sl]
        patch=change&on
        require(np.all(cs[child[sl][patch]]<25),'Unexpected retained child')
        grid[sl][change&~on]=1
        grid[sl][patch]=np.where(children[parent[sl][patch]]>=2,2,3)
        require(np.array_equal(grid[sl]>0,change),'Change partition mismatch')
        reported=patch&(zone[sl]>0)
        affected[parent[sl][reported]]=True
        np.add.at(trace_counts,child[sl][reported],1)
        grid[sl][zone[sl]==0]=255
    # All children of each affected parent, including siblings that stay >=25.
    trace=out/(label+'_lineage.csv.gz')
    with gzip.open(trace,'wt',newline='',encoding='utf8') as f:
        w=csv.writer(f); w.writerow(['looser_parent_id','parent_cells_full_grid','child_count_full_grid','tighter_child_id','child_cells_full_grid','changed_child_cells_in_domain'])
        for k in np.flatnonzero(affected[owner]):
            j=owner[k]; w.writerow([j,ps[j],children[j],k,cs[k],trace_counts[k]])
    path=out/(label+'.tif')
    pr=profile.copy(); pr.update(count=1,dtype='uint8',nodata=255,compress='deflate')
    with rasterio.open(path,'w',**pr) as dst:
        dst.write(grid,1); dst.set_band_description(1,label)
        dst.update_tags(legend='0 unchanged; 1 direct; 2 patch-mediated, split parent; 3 patch-mediated, single shrinking parent; 255 outside reporting domain',direction=label)
        dst.write_colormap(1,{0:(243,243,243,255),1:(25,100,158,255),2:(220,112,0,255),3:(127,48,135,255),255:(0,0,0,0)})
    with rasterio.open(path) as src:
        require(src.shape==grid.shape and src.crs==pr['crs'] and src.transform==pr['transform'] and src.nodata==255,'Written map grid')
        for _,w in src.block_windows(1):
            require(np.array_equal(src.read(1,window=w),grid[w.toslices()]),'Written map differs')
    counts=np.bincount(grid.ravel(),minlength=256)
    require(sum(counts[1:4])==total,'Changed count differs from checkpoint 3')
    require(sum(counts[2:4])==trace_counts.sum(),'Lineage counts disagree')
    vals={name:int(counts[i]) for i,name in CODES.items()}
    vals.update(patch_mediated_total=vals['patch_split']+vals['patch_single_shrink'],all_changes=total)
    rows=[dict(contrast=label,mechanism=k,cells=v,km2=round(v*.0004,4),percent_of_changed=round(100*v/total,5)) for k,v in vals.items()]
    quadrants={}
    for i,name in enumerate(['NW','NE','SW','SE'],1):
        c=np.bincount(grid[zone==i],minlength=4)
        quadrants[name]={k:int(c[j]) for j,k in CODES.items()}
    return rows,dict(confirmed_changed=total,quadrants=quadrants,affected_parents=int(affected.sum()),lineage_cells=int(trace_counts.sum()),split_parents=int(np.count_nonzero(affected&(children>1))),single_parents=int(np.count_nonzero(affected&(children==1))))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',default='run_01');a=p.parse_args()
    require(a.run.isidentifier(),'Use a new run directory name')
    out=HERE/a.run;out.mkdir(exist_ok=False)
    start=time.perf_counter()
    rec=dict(started=utc(),argv=sys.orig_argv,cwd=str(Path.cwd()),driver=str(Path(__file__).resolve()),driver_hash=sha(Path(__file__)),python=sys.version,platform=platform.platform(),libraries=dict(numpy=np.__version__,scipy=scipy.__version__,rasterio=rasterio.__version__,pyproj=pyproj.__version__),contrasts={})
    rows=[]
    try:
        rec['verified_inputs']=verify()
        with rasterio.open(BASE) as d:
            valid=d.read(2)==1;profile=d.profile.copy()
        zone=domains(valid,profile['transform'])
        for lo,hi,label,n in [(3,5,'removed_at_3_vs_5',2473118),(5,7,'added_at_7_vs_5',423058)]:
            print(label,flush=True)
            result,rec['contrasts'][label]=attribute(lo,hi,label,n,valid,zone,profile,out)
            rows.extend(result)
        with (out/'attribution.csv').open('x',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        rec['decision']='PASS'
    except Exception:
        rec['decision']='HOLD';rec['error']=traceback.format_exc()
    lines=['# J2.3 spatial attribution', '',rec['decision'],'','Labels follow the change relative to 5°. The direct and patch-mediated rows sum to all changes. The split and single-shrink rows are subdivisions of the patch-mediated total. All percentages use all changed reporting-domain cells in that contrast as denominator. Each cell covers 0.0004 km².','']
    for label,v in rec['contrasts'].items():
        lines.append('## '+label.replace('_',' ')); lines.append('')
        for r in rows:
            if r['contrast']==label: lines.append(f"- {r['mechanism']}: {r['cells']:,} cells, {r['km2']:,.4f} km² ({r['percent_of_changed']:.3f}%).")
        lines+=['',f"Full-grid lineage identified {v['split_parents']:,} split parents and {v['single_parents']:,} single-child parents contributing patch-mediated changes inside the reporting area.",'','| AOI quadrant | Direct cells | Split-child cells | Single-shrink cells |','|---|---:|---:|---:|']
        for q,n in v['quadrants'].items(): lines.append(f"| {q} | {n['direct']:,} | {n['patch_split']:,} | {n['patch_single_shrink']:,} |")
        lines.append('')
    lines+=['Quadrants use 67.90° E and 27.25° N. Counts describe the distribution of changed area; each quadrant has a different observed area.','','A direct loss fails the 3° cutoff; a direct gain first becomes eligible at 7°. Patch-mediated cells pass both cutoffs. Under tightening, either a split leaves a sub-25-cell piece or an intact patch shrinks below 25. For gains the tracing runs backwards from the 7° final patch: a previously subthreshold piece qualifies when connectivity or size is restored. Child counts include every nonempty piece after terrain filtering, before patch cleanup.','','GeoTIFF codes: 0 unchanged on the reporting domain, 1 direct, 2 patch-mediated from a split parent, 3 patch-mediated from a single shrinking parent, 255 outside the reporting domain. Both maps were reopened and checked. Compressed lineage tables retain full-grid parent and child sizes plus reporting-domain contributions.']
    if 'error' in rec: lines.append(rec['error'])
    (out/'decision.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    rec.update(finished=utc(),elapsed_seconds=round(time.perf_counter()-start,2),outputs_sha256={str(p):sha(p) for p in sorted(out.iterdir())},exit_status=int(rec['decision']!='PASS'))
    (out/'run_record.json').write_text(json.dumps(rec,indent=2,allow_nan=False),encoding='utf8')
    print(rec['decision'],rec.get('error',''),flush=True)
    return rec['exit_status']

if __name__=='__main__':sys.exit(main())

"""Synthetic only. Optional GEE output comparison; no classification or cloud calls."""
import argparse
from collections import deque
import numpy as np
from patch_rule import fixture, keep25

def bfs(mask):
    seen = set(); out = np.zeros_like(mask)
    for row, col in zip(*np.where(mask)):
        if (row, col) in seen: continue
        q = deque([(row, col)]); seen.add((row, col)); component = []
        while q:
            r,c = q.popleft(); component.append((r,c))
            for dr in (-1,0,1):
                for dc in (-1,0,1):
                    rr,cc = r+dr,c+dc
                    if 0<=rr<mask.shape[0] and 0<=cc<mask.shape[1] and mask[rr,cc] and (rr,cc) not in seen:
                        seen.add((rr,cc)); q.append((rr,cc))
        if len(component)>=25:
            for r,c in component: out[r,c]=True
    return out

def main():
    p=argparse.ArgumentParser(); p.add_argument('--gee'); a=p.parse_args()
    source,expected=fixture()
    if not np.array_equal(bfs(source),expected): raise SystemExit('BFS failed')
    if not np.array_equal(keep25(source),expected): raise SystemExit('SciPy failed')
    if a.gee:
        import rasterio
        from affine import Affine
        with rasterio.open(a.gee) as d:
            if d.shape!=(100,100) or d.crs.to_epsg()!=32642 or d.transform!=Affine(20,0,320000,0,-20,3110000):
                raise SystemExit('Synthetic grid mismatch')
            if d.descriptions!=('input','gee_kept','expected'): raise SystemExit('Synthetic schema mismatch')
            x,y,z=d.read()
        if not all(np.array_equal(v,e) for v,e in [(x,source),(y,expected),(z,expected)]):
            raise SystemExit('GEE patch semantics failed')
    print('PASS: hand-labelled fixture, independent BFS and SciPy'+('; GEE matched' if a.gee else '; GEE not yet checked'))

if __name__=='__main__': main()

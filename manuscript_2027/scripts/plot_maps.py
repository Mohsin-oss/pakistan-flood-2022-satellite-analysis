"""Rebuild manuscript Figures 1 and 3 from frozen aligned rasters. Display only uses nearest-neighbour resampling."""
from pathlib import Path
import os, json, argparse
parser=argparse.ArgumentParser()
parser.add_argument("--data",type=Path,required=True,help="Directory containing JBASE01_R01_masks.tif")
parser.add_argument("--reference",type=Path,required=True,help="Aligned UNOSAT raster")
parser.add_argument("--context",type=Path,required=True,help="Context boundary GeoJSON")
parser.add_argument("--output",type=Path,required=True,help="New figure directory")
args=parser.parse_args()
OUT=args.output
OUT.mkdir(parents=True,exist_ok=False)
os.environ['MPLCONFIGDIR']=str(OUT/'mplcache')
import numpy as np
import rasterio
from rasterio.enums import Resampling
import geopandas as gpd
from shapely.geometry import box
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
plt.rcParams.update({'font.size':9,'axes.titlesize':10,'axes.labelsize':8,'xtick.labelsize':8,'ytick.labelsize':8,'pdf.fonttype':42})
S=args.data/'JBASE01_R01_masks.tif'
R=args.reference
with rasterio.open(S) as s, rasterio.open(R) as r:
 assert s.crs==r.crs and s.transform==r.transform and s.shape==r.shape and s.crs.to_epsg()==32642
 shape=(1600,round(s.width*1600/s.height))
 rows=np.minimum(((np.arange(shape[0])+.5)*s.height/shape[0]).astype(int),s.height-1)
 cols=np.minimum(((np.arange(shape[1])+.5)*s.width/shape[1]).astype(int),s.width-1)
 from rasterio.windows import Window
 def sample(ds):
  out=np.empty((ds.count,len(rows),len(cols)),dtype=ds.dtypes[0])
  for start in range(0,ds.height,128):
   end=min(start+128,ds.height)
   ids=np.flatnonzero((rows>=start)&(rows<end))
   if len(ids):
    block=ds.read(window=Window(0,start,ds.width,end-start))
    out[:,ids,:]=block[:,rows[ids]-start,:][:,:,cols]
  return out
 f,v=sample(s)[:2]
 u,a,h=sample(r)
 extent=[s.bounds.left,s.bounds.right,s.bounds.bottom,s.bounds.top]
ao=a!=255
valid=ao&(v==1)&(f!=255)
shared=h==1
assert np.all(valid[shared]) and np.all(a[shared]==1)
def base(ax,z,colors):
 ax.imshow(np.ma.masked_equal(z,255),extent=extent,origin='upper',cmap=ListedColormap(colors),vmin=0,vmax=len(colors)-1,interpolation='nearest')
 ax.set_aspect('equal')
 ax.xaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x/1000:.0f}'))
 ax.yaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x/1000:.0f}'))
 ax.set_xlabel('Easting (km)');ax.set_ylabel('Northing (km)')
 ax.locator_params(axis='both',nbins=4)
 x=extent[0]+11000;y=extent[2]+11000
 ax.plot([x,x+40000],[y,y],color='black',lw=1.8)
 ax.text(x+20000,y+3500,'40 km',ha='center',fontsize=8,bbox={'fc':'white','ec':'none','pad':1})
def save(fig,name):
 fig.savefig(OUT/(name+'.png'),dpi=400,facecolor='white')
 fig.savefig(OUT/(name+'.pdf'),facecolor='white')
 plt.close(fig)
ctx=json.loads(args.context.read_text(encoding='utf8'))
for ft in ctx['features']:
 g=ft['geometry']; multi=g['type']=='MultiPolygon'
 polys=g['coordinates'] if multi else [g['coordinates']]
 cleaned=[]
 for poly in polys:
  if len(poly[0])>=4:cleaned.append([ring for ring in poly if len(ring)>=4])
 g['coordinates']=cleaned if multi else cleaned[0]
adm=gpd.GeoDataFrame.from_features(ctx['features'],crs=4326)
fig=plt.figure(figsize=(6.4,4.7))
gs=fig.add_gridspec(1,3,width_ratios=[.88,1,1],left=.075,right=.98,top=.84,bottom=.29,wspace=.38)
loc=fig.add_subplot(gs[0])
adm.plot(ax=loc,color='#e7e9e8',edgecolor='#777777',linewidth=.35)
adm[adm.NAME_1=='Sindh'].plot(ax=loc,color='#a8c9ba',edgecolor='#426757',linewidth=.6)
gpd.GeoSeries([box(67.2,26.4,68.6,28.1)],crs=4326).boundary.plot(ax=loc,color='#b53a20',linewidth=1.4)
loc.set_xlim(60,78);loc.set_ylim(23,38);loc.set_aspect(1/np.cos(np.deg2rad(30)))
loc.set_xticks([60,70,78]);loc.set_yticks([24,30,36]);loc.set_xlabel('Longitude (°E)');loc.set_ylabel('Latitude (°N)')
loc.set_title('(a) Context',fontsize=10)
z=np.full(f.shape,255,dtype='uint8');z[ao]=0;z[valid]=1;z[valid&(f==1)]=2
ax=fig.add_subplot(gs[1]);base(ax,z,['#e8dcca','#e8edef','#0072B2']);ax.set_title('(b) Candidate water',fontsize=10)
z=np.full(f.shape,255,dtype='uint8');z[ao]=0;z[valid]=1;z[shared]=2
ax=fig.add_subplot(gs[2]);base(ax,z,['#e8dcca','#b7cbd4','#4a8067']);ax.set_title('(c) Shared area',fontsize=10)
fig.suptitle('Dadu–Qambar study rectangle, August 2022',fontsize=12,y=.97)
handles=[Patch(color=c,label=l) for c,l in [('#0072B2','Candidate inundation'),('#e8edef','Valid, no candidate'),('#4a8067','Shared assessment'),('#b7cbd4','Valid, outside shared'),('#e8dcca','No paired observation')]]
fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.105),ncol=3,frameon=False,fontsize=8,handlelength=1.2,columnspacing=1)
fig.text(.075,.065,'Candidate: 8,851.9 km²   |   Valid: 24,420.3 km²   |   Shared: 16,496.0 km²',fontsize=8)
fig.text(.075,.025,'Maps: UTM 42N, 20 m grid. Locator boundaries are contextual.',fontsize=8)
save(fig,'figure_1')
fig=plt.figure(figsize=(6.4,4.9))
gs=fig.add_gridspec(1,2,width_ratios=[1.15,1],left=.11,right=.98,top=.84,bottom=.18,wspace=.27)
ax=fig.add_subplot(gs[0])
z=np.full(f.shape,255,dtype='uint8');z[shared]=2*u[shared]+f[shared]
colors=['#e0e4e6','#D55E00','#CC79A7','#0072B2']
base(ax,z,colors);ax.set_title('Shared assessment')
info=fig.add_subplot(gs[1]);info.axis('off')
counts=[21273415,5279646,1381840,13305161]
for j,(idx,label) in enumerate([(3,'Both maps'),(1,'Sentinel-2 only'),(2,'UNOSAT only'),(0,'Neither map')]):
 y=.96-j*.175
 info.add_patch(plt.Rectangle((0,y-.035),.065,.055,color=colors[idx],transform=info.transAxes))
 info.text(.10,y,label,transform=info.transAxes,fontsize=10,va='center')
 info.text(.10,y-.07,f'{counts[idx]*.0004:,.1f} km²  ({counts[idx]/sum(counts)*100:.1f}%)',transform=info.transAxes,fontsize=9,va='center')
info.text(0,.21,'Shared: 16,496.0 km²\nF1 = 0.800   IoU = 0.666\nAgreement = 0.838',transform=info.transAxes,fontsize=9,linespacing=1.5,va='top')
fig.suptitle('Agreement with the preliminary UNOSAT map',fontsize=12,y=.97)
fig.text(.11,.89,'Sentinel-1: 27 August | Sentinel-2: 29 and 31 August 2022',fontsize=8)
fig.text(.11,.07,'White: outside shared assessment. Disagreement is not confirmed error.',fontsize=8)
fig.text(.11,.03,'Areas and percentages use full-grid shared cells. UTM 42N.',fontsize=8)
save(fig,'figure_3')



import os,sys,re,json,math,time
from pathlib import Path
import numpy as np
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from rasterio.fill import fillnodata
from affine import Affine
from PIL import Image,ImageFilter
import rasterio.sample,rasterio.vrt,rasterio._features,rasterio._warp,rasterio._io
APP=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
ASSET=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
HOME=APP/'Workspace'
try: HOME.mkdir(exist_ok=True)
except OSError:
 HOME=Path.home()/'MapMaker'
 HOME.mkdir(exist_ok=True)
PRE=HOME/'Presets'
PRE.mkdir(exist_ok=True)
def savejson(p,d):
 p=Path(p)
 tmp=p.with_suffix(p.suffix+'.tmp')
 tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
 tmp.replace(p)
def readjson(p):
 return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def fill_curve(v):
 # Scale to a level surface. At maximum fill the derivative is still positive.
 ambient=v['env'] if v['hdr'] and v['env']>0 else v['ambient']
 limit=min(1.65,max(.22,.90*(ambient+v['power']*math.sin(math.radians(v['sun'])))))
 return limit,.46*limit*min(1.,max(0.,v.get('shadow_fill',0.)/100.))
def dims(a,n):
 return (n,max(1,round(n/a))) if a>=1 else (max(1,round(n*a)),n)
def read_dem(path,cap=2048):
 with rio.Env(GDAL_CACHEMAX=192*1024*1024,GDAL_NUM_THREADS='2'):
  with rio.open(path) as d:
   W,H=d.width,d.height
   if min(W,H)<2: raise ValueError('高程栅格宽、高均须大于 1 像元')
   w,h=dims(W/H,min(max(W,H),cap))
   if min(w,h)<2:raise ValueError('栅格长宽比过大')
   if d.count>=3 and d.dtypes[0]=='uint8':
    a=d.read([1,2,3],out_shape=(3,h,w))
    if not (np.array_equal(a[0],a[1]) and np.array_equal(a[0],a[2])):raise ValueError('这是彩色影像，请先载入单波段高程，再用「地形贴图」添加彩色影像。')
    del a
   z=d.read(1,out_shape=(h,w),out_dtype='float32',masked=True,resampling=Resampling.nearest).filled(np.nan)
   z*=d.scales[0]
   z+=d.offsets[0]
   good=np.isfinite(z)&(np.abs(z)<1e10)
   if not good.any():raise ValueError('没有有效高程，请检查 NoData 标记与波段。')
   z[~good]=np.nan
   lo,hi=float(np.nanmin(z)),float(np.nanmax(z))
   if not good.all():
    z[~good]=lo
    z=fillnodata(z,mask=good.astype('uint8'),max_search_distance=10)
   tr=d.transform*Affine.scale(W/w,H/h)
   dx,dy=math.hypot(tr.a,tr.d)*w,math.hypot(tr.b,tr.e)*h
   if d.crs and d.crs.is_geographic:
    dx*=111320*max(.01,math.cos(math.radians((d.bounds.bottom+d.bounds.top)*.5)))
    dy*=110574
   elif d.crs and d.crs.is_projected:
    dx*=d.crs.linear_units_factor[1];dy*=d.crs.linear_units_factor[1]
   if not dx or not dy:dx,dy=W,H
   z-=lo;z/=max(hi-lo,1.e-7)
   return dict(path=str(path),z=z,mask=good,w=w,h=h,W=W,H=H,lo=lo,hi=hi,crs=d.crs,tr=tr,aspect=dx/dy,
      relief=(hi-lo)/max(dx,dy) if d.crs and hi>lo else .045,invalid=100*(1-good.mean()),cap=cap)
def read_color(path,d,cap=4096):
 with rio.open(path) as r:
  if r.count<3:raise ValueError('地形贴图需要 RGB 三个颜色波段')
  w,h=dims(d['w']/d['h'],min(max(r.width,r.height),cap))
  if r.crs and d['crs']:
   a=np.zeros((3,h,w),dtype='uint8')
   reproject(rio.band(r,[1,2,3]),a,dst_transform=d['tr']*Affine.scale(d['w']/w,d['h']/h),dst_crs=d['crs'],resampling=Resampling.bilinear)
  else:
   a=r.read([1,2,3],out_shape=(3,h,w),out_dtype='uint8',resampling=Resampling.bilinear)
  return np.ascontiguousarray(a.transpose(1,2,0))
def read_hdr(path):
 with open(path,'rb') as f:
  for _ in range(128):
   line=f.readline()
   if not line:raise ValueError('HDR 头部无效')
   if not line.strip():break
  a=f.readline().split()
  if len(a)!=4 or a[0]!=b'-Y' or a[2]!=b'+X':raise ValueError('请选择标准 Radiance RGBE 环境贴图')
  h,w=int(a[1]),int(a[3])
  if not(0<w<=16384 and 0<h<=8192 and w*h<70000000):raise ValueError('环境贴图尺寸过大')
  step=max(1,(w+1023)//1024)
  out=[]
  for y in range(h):
   head=f.read(4)
   if head[:2]==b'\x02\x02' and int.from_bytes(head[2:],'big')==w:
    data=bytearray()
    for c in range(4):
     end=(c+1)*w
     while len(data)<end:
      n=f.read(1)[0]
      if n==0:raise ValueError('HDR 数据损坏')
      if n>128:data+=f.read(1)*(n-128)
      else:data+=f.read(n)
    row=np.frombuffer(data,np.uint8).reshape(4,w).T
   else:row=np.frombuffer(head+f.read(4*w-4),np.uint8).reshape(w,4)
   if y%step==0:out.append(row[::step].copy())
 a=np.array(out,dtype='f4')
 return np.minimum(a[:,:,:3]*np.exp2(a[:,:,3:]-136),50).astype('f4')
def legacy(path):
 text=Path(path).read_text(encoding='utf-8-sig',errors='replace')
 v={}
 for block in re.findall(r'render\s*:\s*\{([^}]+)',text):
  p=dict(re.findall(r"_(\w+)\s*=\s*'([^']*)'",block))
  k=p.get('type','').lstrip('_')
  if k=='inf':
   if 'angle' in p:v['sun'],v['az']=map(float,p['angle'].split())
   v['power']=float(p.get('i',1));v['soft']=float(p.get('area',.3))
  if k=='uni':v['ambient']=float(p.get('i',.6))
  if k=='lens' and 'fov' in p:v['focal']=18/math.tan(math.radians(float(p['fov'])/2))
  if k=='film':v.update(expo=float(p.get('expo',1)),gamma=float(p.get('gam',2.2)))
  if k=='fog':v['fog']=float(p.get('d',0))
  if k=='bounce':v['bounces']=int(p.get('diffuse',2))
  if k=='ibl' and p.get('path'):
   file=Path(path).parent/'ibl'/Path(p['path']).name
   if file.is_file():v.update(hdr=str(file),env=0)
 if not v:raise ValueError('未识别到 Aerialod 的 render 参数')
 return v
def write_image(path,pix,d,geo,denoise):
 path=Path(path)
 if path.exists():raise FileExistsError('文件已存在，请换用新的文件名。')
 tmp=path.with_name(path.name+'.part')
 im=Image.fromarray(pix)
 if denoise:im=im.filter(ImageFilter.SMOOTH)
 if not geo:im.save(tmp,format='PNG',compress_level=4)
 else:
  w,h=im.size
  with rio.open(tmp,'w',driver='GTiff',width=w,height=h,count=4,dtype='uint8',crs=d['crs'],transform=d['tr']*Affine.scale(d['w']/w,d['h']/h),compress='deflate',photometric='RGB',alpha='yes',tiled=True) as f:
   f.write(np.asarray(im).transpose(2,0,1))
   f.colorinterp=tuple([rio.enums.ColorInterp.red,rio.enums.ColorInterp.green,rio.enums.ColorInterp.blue,rio.enums.ColorInterp.alpha])
 tmp.rename(path)


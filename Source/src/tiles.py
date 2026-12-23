from dataio import *
from localtone import tone
from optics import panorama,finish_panorama
from rounding import height_mesh
from render import top,resolution
import hashlib,subprocess,shutil,struct,zlib
from rasterio.windows import Window
def find_blender():
 configured=os.environ.get('MAPMAKER_BLENDER')
 if configured:return Path(configured.strip('"'))
 local=APP/'Blender'/'blender.exe'
 if local.is_file():return local
 base=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation'
 versions=sorted(base.glob('Blender */blender.exe'),reverse=True)
 if versions:return next((p for p in versions if p.parent.name.startswith('Blender 4.2')),versions[0])
 return Path(shutil.which('blender.exe') or local)
BLENDER=find_blender()
def memory():
 try:
  return int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],creationflags=subprocess.CREATE_NO_WINDOW,timeout=3).splitlines()[0])
 except Exception:return 0
def grid(v):return [256,512,1024,1536,2048][v['subdiv']]
def palette(z,k):
 colors=[
 [[219,216,150],[117,176,108],[24,85,69],[154,132,106],[242,245,249]],
 [[211,213,214]]*5,
 [[29,65,69],[45,90,87],[94,131,122],[161,184,174],[246,242,220]],
 [[125,87,56],[151,110,72],[188,145,109],[229,205,174],[252,243,216]],
 [[39,60,79],[63,90,109],[98,132,160],[172,201,222],[236,247,255]]][k]
 rgb=np.empty(z.shape+(3,),np.uint8)
 for i in range(3):rgb[:,:,i]=np.interp(z,[0,.098,.255,.57,.90],[c[i] for c in colors])
 return rgb
def stitch(folder,out,core,w,h,d,v,stop):
 out=Path(out)
 if out.exists():raise ValueError('输出文件已存在')
 tmp=out.with_suffix(out.suffix+'.part')
 def piece(x,y):
  name,left,upper=core[x,y]
  with Image.open(folder/name) as im:
   a=np.asarray(im.convert('RGBA').crop((x-left,y-upper,x-left+min(t,w-x),y-upper+min(t,h-y))))
   if v['proj']>=2 and not v['geo']:a=finish_panorama(a,v,w,h,x,y)
   return tone(a,v,w,h,x,y)
 t=v['block']
 if v['geo']:
  with rio.open(tmp,'w',driver='GTiff',width=w,height=h,count=4,dtype='uint8',crs=d['crs'],transform=d['tr']*Affine.scale(d['w']/w,d['h']/h),compress='deflate',photometric='RGB',alpha='yes',tiled=True,BIGTIFF='IF_SAFER') as f:
   for x,y in core:
    if stop.is_set():raise InterruptedError()
    a=piece(x,y)
    f.write(a.transpose(2,0,1),window=Window(x,y,a.shape[1],a.shape[0]))
 else:
  with tmp.open('wb') as f:
   def chunk(n,data):
    if data:f.write(struct.pack('>I',len(data))+n+data+struct.pack('>I',zlib.crc32(n+data)))
   f.write(b'\x89PNG\r\n\x1a\n')
   chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
   enc=zlib.compressobj(3)
   for y in range(0,h,t):
    if stop.is_set():raise InterruptedError()
    a=np.empty((min(t,h-y),w,4),'u1')
    for x in range(0,w,t):a[:,x:x+t]=piece(x,y)
    for row in a:chunk(b'IDAT',enc.compress(b'\0'+row.tobytes()))
    del a
   chunk(b'IDAT',enc.flush())
   f.write(b'\0\0\0\0IEND\xaeB\x60\x82')
 tmp.rename(out)
def cycles(d,v,out,stop,pause,notify,renderer=None):
 if not BLENDER.is_file():raise ValueError('找不到 Blender。请设置 MAPMAKER_BLENDER 为 blender.exe 的完整路径，重启程序或使用高清重绘。')
 if Path(out).exists():raise ValueError('同名文件已存在')
 v=top(v) if v['geo'] else v.copy()
 W,H=resolution(d,v)
 free=memory()
 t=[(2048 if free>7200 else 1024 if free>3000 else 512),256,512,1024,2048,4096][v['tile']]
 record=HOME/'Tiles'/('auto-'+hashlib.sha256(json.dumps([v,d['path'],W,H],sort_keys=True).encode()).hexdigest()[:20]+'.txt')
 if not v['tile']:
  record.parent.mkdir(exist_ok=True,parents=True)
  if record.exists():t=int(record.read_text())
  if t not in (512,1024,2048):t=1024
  record.write_text(str(t))
 v['block']=t
 edge=min(v['overlap'],t//3)
 a=d['aspect'];span=[min(a,1),min(1,1/a)]
 tiles=[];core={}
 for y in range(0,H,t):
  for x in range(0,W,t):
   X=max(0,x-edge);Y=max(0,y-edge);name=f'{x}_{y}.png'
   tiles.append([name,X,Y,min(W,x+t+edge)-X,min(H,y+t+edge)-Y])
   core[x,y]=name,X,Y
 meta=[(str(p),Path(p).stat().st_mtime_ns) for p in [d['path'],v['texture'],v['hdr'],ASSET/'cycles_job.py'] if p]
 key=hashlib.sha256(json.dumps([v,meta,W,H],sort_keys=True).encode()).hexdigest()[:20]
 folder=HOME/'Tiles'/key;folder.mkdir(parents=True,exist_ok=True)
 job=dict(v=v,span=span,size=[W,H],tiles=tiles,relief=d['relief']*v['boost'])
 job['shadeFill']=fill_curve(v)
 job['fish']=panorama(v,max(span[1],span[0]*H/W),W/H)
 savejson(folder/'job.json',job)
 z=height_mesh(d,v)
 from sculpt import gains
 if any(gains(v)):
  if renderer is None:
   from render import Renderer
   renderer=Renderer()
  notify('生成山脊与岩纹几何',0.)
  renderer.surface(d,v)
  z+=renderer.sculpt.mesh_delta(v)
  np.clip(z,0.,1.,out=z)
 np.save(folder/'mesh.npy',z)
 tw,th=dims(d['w']/d['h'],min(max(d['w'],d['h']),8192))
 im=Image.fromarray(d['z']).resize((tw,th),Image.Resampling.BILINEAR)
 color=Image.fromarray(palette(np.asarray(im),v['style']))
 if v['texture']:
  rgb=Image.fromarray(read_color(v['texture'],d,8192)).resize(color.size)
  color=Image.blend(color,rgb,v['mix'])
 color.save(folder/'surface.png',compress_level=1)
 del color
 if v.get('realism',0)>0:
  notify('生成山体纹理',0.)
  if renderer is None:
   from render import Renderer
   renderer=Renderer()
  def check(_):
   if stop.is_set():raise InterruptedError()
  # Encode the same world-space normal delta and albedo gain as the preview.
  baked=renderer.draw(d,dict(top(v),channel=5,geo=True),tw,th,1,check)
  Image.fromarray(baked).save(folder/'weather.png',compress_level=1)
  del baked
 if stop.is_set():raise InterruptedError()
 flag=folder/'pause';flag.unlink(missing_ok=True)
 start=time.monotonic()
 count=lambda:sum(1 for p in folder.glob('*_*.png'))
 initial=count()
 if initial<len(tiles):
  env=os.environ.copy()
  for k in ['PYTHONHOME','PYTHONPATH','QT_PLUGIN_PATH']:env.pop(k,None)
  log=folder/'cycles.log'
  with log.open('wb') as stream:
   if getattr(sys,'frozen',False):
    import ctypes
    ctypes.windll.kernel32.SetDllDirectoryW(None)
   try:p=subprocess.Popen([str(BLENDER),'-b','--factory-startup','--disable-autoexec','--python-exit-code','9','-P',str(ASSET/'cycles_job.py'),'--',str(folder)],stdout=stream,stderr=stream,creationflags=subprocess.CREATE_NO_WINDOW,env=env)
   finally:
    if getattr(sys,'frozen',False):ctypes.windll.kernel32.SetDllDirectoryW(str(ASSET))
   try:
    while p.poll() is None:
     if stop.is_set():raise InterruptedError()
     if pause.is_set():flag.touch()
     elif flag.exists():flag.unlink()
     n=count()
     device=folder/'device.txt'
     msg=device.read_text(encoding='utf8') if device.exists() else '准备场景'
     s=time.monotonic()-start
     if n>initial:msg+=f'  预计余 {round(s*(len(tiles)-n)/(n-initial))} 秒'
     if time.monotonic()-start>3 and int(s)%6==0 and not hasattr(p,'mem'+str(int(s))):
      setattr(p,'mem'+str(int(s)),True);free=memory()
     notify(('分块间暂停  ' if pause.is_set() else '')+f'{n}/{len(tiles)}  '+msg+f'  空闲 {free} MB',n/len(tiles)*.97)
     time.sleep(.35)
   finally:
    if p.poll() is None:p.terminate();p.wait()
    flag.unlink(missing_ok=True)
  if p.returncode or count()!=len(tiles):raise RuntimeError('Cycles 渲染失败，分块已保留。日志 '+str(log)+'\n'+log.read_bytes()[-440:].decode('utf8','replace'))
 notify('自动裁边与拼接',.98)
 stitch(folder,out,core,W,H,d,v,stop)
 if v['clearcache'] and folder.resolve().parent==(HOME/'Tiles').resolve():
  if not v['tile']:record.unlink(missing_ok=True)
  for name in ['job.json','cycles.log','mesh.npy','surface.png','weather.png','device.txt']+[r[0] for r in tiles]:(folder/name).unlink(missing_ok=True)
  try:folder.rmdir()
  except OSError:pass


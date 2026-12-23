"""Bounded-memory PNG writer for the displayed frame and OpenGL bands."""
import os, struct, tempfile, zlib
from contextlib import contextmanager
from pathlib import Path
import numpy as np
from PIL import Image

@contextmanager
def stream_png(path,size,progress):
 path=Path(path)
 w,h=size
 if min(w,h)<1 or max(w,h)>2147483647:raise ValueError('无效的 PNG 尺寸')
 if path.exists():raise FileExistsError('同名文件已存在，请换一个名称。')
 progress(0,'准备 PNG')
 tmp=None
 try:
  with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.mapmaker-',suffix='.part',delete=False) as f:
   tmp=Path(f.name)
   def chunk(kind,data):
    f.write(struct.pack('>I',len(data)))
    f.write(kind)
    f.write(data)
    f.write(struct.pack('>I',zlib.crc32(data,zlib.crc32(kind))))
   f.write(b'\x89PNG\r\n\x1a\n')
   chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
   enc=zlib.compressobj(2)
   rows=0
   def push(band):
    nonlocal rows
    if band.shape[1:]!=(w,4) or band.dtype!=np.uint8 or rows+len(band)>h:
     raise ValueError('PNG 分段大小不一致')
    # PNG Sub filter, no dependency on a previous strip. Bound each buffer to ~2 MiB.
    step=max(1,min(128,524288//w))
    for start in range(0,len(band),step):
     part=band[start:start+step]
     raw=np.empty((len(part),w*4+1),'u1')
     raw[:,0]=1
     sub=raw[:,1:].reshape(len(part),w,4)
     sub[:,0]=part[:,0]
     np.subtract(part[:,1:],part[:,:-1],out=sub[:,1:])
     data=enc.compress(memoryview(raw))
     if data:chunk(b'IDAT',data)
     rows+=len(part)
     progress(.99*rows/h,f'写入 PNG   {rows:,} / {h:,} 行')
   yield push
   if rows!=h:raise ValueError('PNG 数据不完整')
   progress(.995,'完成 PNG 压缩')
   chunk(b'IDAT',enc.flush())
   chunk(b'IEND',b'')
   f.flush()
   os.fsync(f.fileno())
  progress(.999,'保存文件')
  if path.exists():raise FileExistsError('同名文件已存在')
  tmp.rename(path)
  tmp=None
 finally:
  if tmp is not None:tmp.unlink(missing_ok=True)

def preview_png(path,frame,size,progress):
 if not frame or frame.isNull():raise ValueError('当前没有可保存的预览。')
 w,h=size
 with stream_png(path,size,progress) as push:
  im=Image.frombytes('RGBA',(frame.width(),frame.height()),bytes(frame.constBits()))
  if im.size==size:
   push(np.asarray(im))
   return
  if w*h<=4194304:
   push(np.asarray(im.resize(size,Image.Resampling.LANCZOS)))
   return
  # Premultiply once to prevent color fringes on transparent contours.
  im=im.convert('RGBa')
  step=max(1,min(256,2097152//w))
  for y in range(0,h,step):
   end=min(h,y+step)
   progress(.99*y/h,f'缩放预览   {w:,} × {h:,}')
   # Use global sample coordinates and the full source for every Lanczos kernel.
   top,bottom=y*im.height/h,end*im.height/h
   if h<im.height:
    band=im.resize((im.width,end-y),Image.Resampling.LANCZOS,box=(0,top,im.width,bottom))
    band=band.resize((w,end-y),Image.Resampling.LANCZOS)
   else:
    # Always resize horizontally first, including the final partial band.
    lo=max(0,int(top)-4)
    hi=min(im.height,int(bottom)+5)
    source=im.crop((0,lo,im.width,hi))
    wide=source.resize((w,source.height),Image.Resampling.LANCZOS)
    band=wide.resize((w,end-y),Image.Resampling.LANCZOS,box=(0,top-lo,w,bottom-lo))
   push(np.asarray(band.convert('RGBA')))


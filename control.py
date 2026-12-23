"""Local MapMaker helper. Requires Python 3 and an explicitly enabled MapMaker session."""
import os,sys,json,time,base64,tempfile,argparse,ctypes
from pathlib import Path
PIPE=r'\\.\pipe\MapMaker.Lighting.21'
def call(msg):
 for _ in range(40):
  if not ctypes.windll.kernel32.WaitNamedPipeW(PIPE,500):
   raise RuntimeError('未开启接手。请在 MapMaker 中点击「允许接手」。')
  data=json.dumps(msg,allow_nan=False).encode()+b'\n'
  if len(data)>16000:raise ValueError('请求过长')
  with open(PIPE,'r+b',buffering=0) as f:
   f.write(data);buf=bytearray()
   while len(buf)<9000000:
    part=f.read(32768)
    if not part:break
    buf.extend(part)
    if buf.endswith(b'\n'):break
  obj=json.loads(buf)
  if obj.get('ok'):return obj
  if obj.get('error')!='busy':raise ValueError(obj['error'])
  time.sleep(.15)
 raise RuntimeError('正在刷新或导出，请稍后再试')
def fields(params):
 return {key:float(val) for key,val in [p.split('=',1) for p in params]}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('op',choices=['get','preview','adjust','undo'])
 p.add_argument('--rev');p.add_argument('--set',nargs='+');p.add_argument('--lamp',nargs='+')
 p.add_argument('--zone',nargs=6,type=float,metavar=('X','Y','RX','RY','EV','SOFT'))
 p.add_argument('--selected',type=float)
 a=p.parse_args();msg=dict(op=a.op)
 if a.op in ('adjust','undo'):
  if not a.rev:p.error('需要先读取最新 revision')
  msg['revision']=a.rev
 if a.set:msg['set']=fields(a.set)
 if a.lamp:msg.update(index=int(a.lamp[0])-1,lamp=fields(a.lamp[1:]))
 if a.zone:msg['zone']=dict(zip(('x','y','rx','ry','ev','soft'),a.zone))
 if a.selected is not None:msg['selected']=a.selected
 out=call(msg)
 if 'image' in out:
  img=base64.b64decode(out.pop('image'))
  with tempfile.NamedTemporaryFile(prefix='MapMaker-preview-',suffix='.jpg',delete=False) as f:
   f.write(img);out['preview']=f.name
 print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':
 try:main()
 except Exception as ex:print(str(ex),file=sys.stderr);sys.exit(1)


from params import *
from render import Renderer,resolution
from tiles import cycles
from threading import Event
import sys
r=Renderer()
d=r.load(str(ASSET/'Demo.tif'),1024)
for i in map(int,sys.argv[1:]):
 v=dict(DEFAULT,proj=i,fish_angle=112.,geo=False,zoom=.88,px=.074,py=.057,ratio=2 if i!=3 else 4,size=520,subdiv=0,spp=2,transparent=True,cycles=1,clearcache=True,tile=1,overlap=12,roll=12.,yaw=23.,pitch=64.,shadow_fill=25.,boost=2.)
 w,h=resolution(d,v)
 a=r.draw(d,v,w,h)
 Image.fromarray(a).save('gpu%d.png'%i)
 out=Path('test%d_%d.png'%(i,time.time_ns())).resolve()
 cycles(d,v,out,Event(),Event(),lambda *a:None)
 b=np.array(Image.open(out))
 Image.fromarray(b).save('pano%d.png'%i)
 scores=[]
 for m in [a,b]:
  y,x=np.where(m[:,:,3]>128)
  print(i,w,h,'extent',x.min(),x.max(),y.min(),y.max(),len(x),flush=True)
  scores.append(m[:,:,3]>128)
 print('IoU',i,np.sum(scores[0]&scores[1])/np.sum(scores[0]|scores[1]),flush=True)

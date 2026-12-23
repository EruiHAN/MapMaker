import numpy as np,math
def checked_zone(z):
 if type(z)!=dict or set(z)!=set(('x','y','rx','ry','ev','soft')):raise ValueError('局部明暗参数无效')
 result={}
 for k,lo,hi in [('x',0,1),('y',0,1),('rx',.005,1.),('ry',.005,1.),('ev',-3.,3.),('soft',.08,1.)]:
  val=z[k]
  if type(val) not in (float,int) or not lo<=val<=hi:raise ValueError(k+' 超出范围')
  result[k]=float(val)
 return result
def tone(a,v,W,H,X=0,Y=0):
 zones=v.get('zones',[])
 if not zones or v['channel']!=0:return a
 if not a.flags.writeable:a=a.copy()
 h,w=a.shape[:2]
 for row in range(0,h,256):
  end=min(h,row+256)
  ev=np.zeros((end-row,w),'f4')
  for z in zones:
   cx=z['x']*W-X;cy=z['y']*H-Y;rx=z['rx']*W;ry=z['ry']*H
   l=max(0,int(cx-rx));r=min(w,math.ceil(cx+rx))
   b=max(row,int(cy-ry));t=min(end,math.ceil(cy+ry))
   if l>=r or b>=t:continue
   x=((np.arange(l,r,dtype='f4')+.5-cx)/rx)**2
   y=((np.arange(b,t,dtype='f4')+.5-cy)/ry)**2
   k=np.clip((1-np.sqrt(y[:,None]+x))/z['soft'],0,1)
   ev[b-row:t-row,l:r]+=z['ev']*k*k*(3-2*k)
  if np.any(ev):
   sl=a[row:end]
   gain=np.exp2(np.clip(ev,-5,5)/2.2)
   gain[sl[:,:,3]==0]=1.
   sl[:,:,:3]=np.clip(sl[:,:,:3]*gain[:,:,None]+.5,0,255).astype('u1')
 return a


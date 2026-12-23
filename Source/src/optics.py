"""Radial projection shared by the interactive viewport and Cycles.
Radii are measured in full frame heights. The field angle refers to 1x zoom.
"""
import math
import numpy as np

MODELS=('正交投影','透视投影','鱼眼 · 等距','鱼眼 · 等立体角','鱼眼 · 立体投影')
TIPS=('正交模式通过缩放调整取景。','',
      '等角度间隔，适合看整片山脉。','更压缩边缘，突出中央地形。','边缘拉伸较少，局部形状更自然。')
def radial(mode,a):
 if mode==2:return a
 if mode==3:return 2*np.sin(a*.5)
 return 2*np.tan(a*.5)

def optics(v,height):
 if v['proj']<2 or v['geo']:return 0.,0.
 theta=math.radians(v['fish_angle'])*.5
 return height*.5/math.tan(theta),float(.5*v['zoom']/radial(v['proj'],theta))

def project(v,height,rho,depth):
 distance,scale=optics(v,height)
 radius=np.maximum(rho,1.e-10)
 angle=np.arctan2(radius,distance-depth)
 return scale*radial(v['proj'],np.minimum(angle,math.pi/2))/radius

def panorama(v,height,aspect):
 distance,scale=optics(v,height)
 if not distance:return None
 # The Cycles lens polynomial maps sensor radius (mm) to negative ray angle.
 mm=scale*36/aspect
 coeff=[0.,-1./mm,0.,0.,0.]
 if v['proj']==4:
  # Fourth order fit to 2*atan(r/2), constrained at the origin and horizon.
  r=np.linspace(0,2,1025)
  basis=np.stack([r**i*(2-r) for i in (1,2,3)],axis=1)
  a,b,c=np.linalg.lstsq(basis,2*np.arctan(.5*r)-math.pi*.25*r,rcond=None)[0]
  coeff=[0.,-(math.pi*.25+2*a)/mm,(a-2*b)/mm**2,(b-2*c)/mm**3,c/mm**4]
 return dict(distance=distance,lens=mm,coeff=coeff)

def finish_panorama(a,v,w,h,x,y):
 # Cycles marks invalid rays opaque black. Clip the 180-degree image circle
 # in full-frame coordinates even for overlapping render tiles.
 _,scale=optics(v,1.)
 r=scale*radial(v['proj'],math.pi/2)*h
 out=a.copy()
 dx=(np.arange(a.shape[1],dtype='f8')+x+.5-w*(.5+v['px']))**2
 for start in range(0,len(out),128):
  sl=out[start:start+128]
  dy=(np.arange(len(sl),dtype='f8')+y+start+.5-h*(.5+v['py']))**2
  sl[(dy[:,None]+dx)>r*r]=0
  if not v['transparent']:
   alpha=sl[:,:,3:4].astype('f4')/255.
   sl[:,:,:3]=sl[:,:,:3]*alpha+np.array([24,29,34],'f4')*(1.-alpha)+.5
   sl[:,:,3]=255
 return out


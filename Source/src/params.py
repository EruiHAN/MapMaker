from dataio import *
from localtone import checked_zone
DEFAULT=dict(yaw=0.,pitch=90.,roll=0.,zoom=1.,px=0.,py=0.,focal=50.,proj=0,pivot=.22,
 sun=32.,az=310.,power=1.18,ambient=.55,ao=1.05,soft=.48,shadow=.84,bounces=2,
 boost=2.5,style=0,channel=0,expo=1.04,gamma=2.2,fog=.03,gloss=.035,
 texture='',mix=.92,hdr='',env=.36,skyangle=0.,geo=False,transparent=False,denoise=False,ratio=0,size=4096,samples=1,detail=1)
DEFAULT.update(lights=[],locked=False,camera={},subdiv=2,cycles=1,spp=16,tile=0,overlap=32,match=False,clearcache=True)
DEFAULT['fish_angle']=105.
CAM=('yaw','pitch','roll','zoom','px','py','focal','proj','pivot','ratio','fish_angle')
def finalview(v):
 return {**v,**{k:v['camera'][k] for k in CAM if k in v['camera']}} if v['locked'] else v.copy()
DEFAULT['zones']=[]
DEFAULT['exportmode']=0
DEFAULT['rounding']=0.0
DEFAULT['shadow_fill']=0.0
DEFAULT.update(ridge=0.,displace=35.,realism=0.,grain_size=100.,grain_bump=65.,grain_seed=187)
BUILTIN={
 '山河青绿':dict(style=0),
 '白模光影':dict(style=1,sun=29,az=305,ambient=.5,power=1.35,ao=1.37,boost=3.5,gloss=.018),
 '松石暮色':dict(style=2,sun=24,ambient=.54,az=285,boost=3.,power=1.6,gloss=.08),
 '砂岩暖调':dict(style=3,sun=36,az=250,ambient=.59,power=1.05),
 '冰川蓝调':dict(style=4,sun=27,az=325,ambient=.68,power=1.15),
}
def simple(v):
 return {k:v[k] for k in DEFAULT}
def cleaned(doc):
 out=DEFAULT.copy()
 for k,t in DEFAULT.items():
  if k in doc:
   val=type(t)(doc[k])
   if isinstance(val,float) and not math.isfinite(val):raise ValueError('参数超出有效范围')
   out[k]=val
 out['rounding']=min(100.,max(0.,out['rounding']))
 out['shadow_fill']=min(100.,max(0.,out['shadow_fill']))
 # A textured 2.5 project had no geometric displacement. Retain its exact appearance.
 if 'displace' not in doc and out['realism']>0:out['displace']=0.
 out['fish_angle']=min(165.,max(40.,out['fish_angle']))
 for key,lo,hi in [('ridge',0.,100.),('displace',0.,100.),('realism',0.,100.),('grain_size',20.,400.),('grain_bump',0.,100.),('grain_seed',1,9999)]:
  out[key]=max(lo,min(hi,out[key]))
 if out['locked']:
  cam=out['camera'].copy()
  angle=float(cam.get('fish_angle',DEFAULT['fish_angle']))
  if not math.isfinite(angle):raise ValueError('鱼眼视角无效')
  cam['fish_angle']=min(165.,max(40.,angle))
  out['camera']=cam
 out['zones']=[checked_zone(z) for z in out['zones'][:16]]
 return out
def apply_preset(v,doc,adapt):
 s=cleaned(doc['settings'])
 if adapt:
  s['texture']=v['texture']
  if 'relief' in doc and doc['relief'] and doc.get('newrelief'):
   s['boost']=min(120,max(.01,s['boost']*doc['relief']/doc['newrelief']))
 return s


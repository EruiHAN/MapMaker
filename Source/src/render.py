from dataio import *
from natural import MATERIAL,make_volume
from sculpt import SAMPLE,Sculpt,gains
from localtone import tone
from rounding import target,LEVELS
from optics import optics
import moderngl as gl
from math import sin,cos,radians
VS="""#version 330
uniform sampler2D dem;
uniform sampler2D roundDEM;
uniform float amount;
"""+SAMPLE+"""
uniform vec2 span,grid,pan,ts,toff,jitter;
uniform vec3 eye,rt,up;
uniform float relief,zoom,aspect,lens,pivot;
uniform int fishMode;
uniform vec2 fish;
uniform bool planar;
out vec2 uv;
const vec2 corner[6]=vec2[](vec2(0.,0.),vec2(1.,0.),vec2(0.,1.),vec2(0.,1.),vec2(1.,0.),vec2(1.,1.));
void main(){
 int id=gl_VertexID/6;
 uv=(vec2(id%int(grid.x),id/int(grid.x))+corner[gl_VertexID%6])/grid;
 float h=planar?0.:textureLod(dem,uv,0.).r;
 if(!planar && amount>0.){
   vec2 q=uv+(.5-uv)/vec2(textureSize(roundDEM,0));
   h=mix(h,textureLod(roundDEM,q,0.).r,amount);
 }
 if(!planar && sculpted)h=clamp(h+offsetZ(uv),0.,1.);
 vec3 pos=vec3((uv-0.5)*span*vec2(1.,-1.),(h-pivot)*relief);
 float depth=dot(pos,eye);
 if(fishMode>=2){
  vec2 xy=vec2(dot(pos,rt),dot(pos,up));
  float r=max(length(xy),1.e-8);
  float forward=fish.x-depth;
  float theta=atan(r,forward);
  float radius=fishMode==2?theta:(fishMode==3?2.*sin(.5*theta):2.*tan(.5*min(theta,3.13)));
  vec2 q=xy/r*radius*fish.y*2.;
  q.x/=aspect;
  float dist=max(1.e-7,length(vec2(r,forward)));
  gl_Position=vec4((q+pan+jitter)*ts+toff,-1.+forward/(fish.x+2.),1.)*dist;
  return;
 }
 float w=1.-depth*lens;
 vec2 v=vec2(dot(pos,rt)/aspect,dot(pos,up))*zoom*2.;
 vec2 clip=(v+(pan+jitter)*w)*ts+toff*w;
 gl_Position=vec4(clip,-depth*0.2,w);
}
"""
FS="""#version 330
uniform sampler2D dem,maskTex,albedo,sky;
uniform sampler2D roundDEM;
uniform float amount;
"""+SAMPLE+"""
uniform vec2 span;
uniform vec3 sun,eye;
uniform float relief,sunPower,ambient,aoPower,softness,exposure,gm,fog,gloss,env,skyang,texmix,seed,shadowPower;
uniform vec2 shadeFill;
uniform int mode,channel,rays,steps,bounces;
uniform bool useTex,useSky;
uniform int nl;
uniform vec4 posL[16],rgbL[16],dirL[16],optL[16];
in vec2 uv;
out vec4 frag;
const float PI=3.14159265;
"""+MATERIAL+"""
float hash(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715))));}
float rounded(vec2 u){
 vec2 q=u+(.5-u)/vec2(textureSize(roundDEM,0));
 return textureLod(roundDEM,q,0.).r;
}
float originalHeight(vec2 u){
 float h=textureLod(dem,u,0.).r;
 if(amount>0.)h=mix(h,rounded(u),amount);
 return h;
}
float ht(vec2 u){
 float z=originalHeight(u);
 if(sculpted)z=clamp(z+offsetZ(u),0.,1.);
 return z;
}
bool outside(vec2 t){return any(lessThan(t,vec2(0.)))||any(greaterThan(t,vec2(1.)));}
vec3 ramp(float h){
 if(mode==1)return vec3(.83,.835,.84);
 if(mode==2)return mix(mix(vec3(.115,.255,.27),vec3(.39,.54,.50),smoothstep(.0,.28,h)),vec3(.965,.948,.86),smoothstep(.23,.86,h));
 if(mode==3)return mix(mix(vec3(.49,.34,.22),vec3(.81,.67,.50),smoothstep(.0,.36,h)),vec3(.99,.955,.85),smoothstep(.3,.94,h));
 if(mode==4)return mix(mix(vec3(.152,.235,.31),vec3(.445,.59,.68),smoothstep(.0,.36,h)),vec3(.925,.97,1.),smoothstep(.25,.92,h));
 vec3 low=mix(vec3(.86,.848,.59),vec3(.46,.69,.425),smoothstep(0.,.098,h));
 vec3 mid=mix(low,vec3(.095,.335,.27),smoothstep(.08,.255,h));
 vec3 hi=mix(mid,vec3(.605,.516,.417),smoothstep(.25,.57,h));
 return mix(hi,vec3(.95,.96,.978),smoothstep(.56,.90,h));
}
vec3 envColor(vec3 v){
 vec2 t=vec2(.5+atan(v.y,v.x)/(2.*PI)+skyang,acos(clamp(v.z,-1.,1.))/PI);
 return textureLod(sky,t,2.).rgb;
}
void main(){
 if(textureLod(maskTex,uv,0.).r<.5){
  if(channel==5){frag=vec4(.5);return;}
  discard;
 }
 vec2 pix=1./vec2(textureSize(dem,0));
 float baseHeight=originalHeight(uv);
 float h=baseHeight;
 vec2 slope=vec2(textureLod(dem,uv+vec2(pix.x,0),0.).r-textureLod(dem,uv-vec2(pix.x,0),0.).r,textureLod(dem,uv-vec2(0,pix.y),0.).r-textureLod(dem,uv+vec2(0,pix.y),0.).r)*relief/(2.*pix*span);
 if(amount>0.){
   vec2 stepUV=.65/(vec2(textureSize(roundDEM,0))-1.);
   vec2 ds=vec2(rounded(uv+vec2(stepUV.x,0))-rounded(uv-vec2(stepUV.x,0)),rounded(uv-vec2(0,stepUV.y))-rounded(uv+vec2(0,stepUV.y)));
   slope=mix(slope,ds*relief/(2.*stepUV*span),amount);
 }
 if(sculpted){
  h=clamp(h+offsetZ(uv),0.,1.);
  vec2 ds=1./(vec2(textureSize(sculptMap,0))-1.);
  vec2 ux=vec2(ds.x,0.),uy=vec2(0.,ds.y);
  slope+=vec2(offsetZ(uv+ux)-offsetZ(uv-ux),offsetZ(uv-uy)-offsetZ(uv+uy))*relief/(2.*ds*span);
 }
 vec3 n=normalize(vec3(-slope,1.));
 vec3 col=ramp(textureLod(dem,uv,0.).r);
 if(useTex)col=mix(col,textureLod(albedo,uv,0.).rgb,texmix);
 if((channel==0 || channel==5) && weathering.x>0.){
  vec3 base=n;
  float tint;
  eroded(n,tint,vec3((uv-.5)*span*vec2(1.,-1.),baseHeight*relief),dot(col,vec3(.2126,.7152,.0722)));
  if(channel==5){frag=vec4(clamp(.5+.5*(n-base),0.,1.),.5*tint);return;}
  col=clamp(col*tint,0.,1.);
 }
 float dx=max(pix.x*span.x,pix.y*span.y);
 vec2 conv=vec2(1.,-1.)/span;
 float rand=hash(gl_FragCoord.xy+seed*41.);
 float distanceToSun=max(.001,length(sun.xy));
 vec2 dir=sun.xy/distanceToSun;
 float slopeSun=sun.z/distanceToSun;
 float t=dx*1.2;
 float obstruction=-10.;
 if(shadowPower>.001 && sun.z<.99999){
   for(int i=0;i<steps;i++){
     vec2 q=uv+dir*conv*t;
     if(outside(q))break;
     float top=ht(q);
     float diff=((top-h)*relief-.16*dx)/t-slopeSun;
     obstruction=max(obstruction,diff);
     if(diff>.35||slopeSun*t>(1.-h)*relief)break;
     t+=dx+t*(steps<=16?.31:.126);
   }
 }
 float k=.008+softness*.24;
 float sh=1.-shadowPower*smoothstep(-k,k,obstruction);
 float ao=0.,reflection=0.;
 if(aoPower>.001||bounces>0){
   for(int j=0;j<rays;j++){
     float angle=(float(j)+.38+(seed==0.?0.:rand))*2.*PI/float(rays);
     vec2 d=vec2(cos(angle),sin(angle));
     float elev=0.,lit=0.;
     t=dx*1.4;
     for(int i=0;i<7;i++){
       vec2 q=uv+d*conv*t;
       if(outside(q))break;
       float s=(ht(q)-h)*relief/t;
       float a=clamp(s-dot(slope,d)*.65,0.,4.);
       a=a*inversesqrt(1.+a*a)/(1.+t*28.);
       if(a>elev){elev=a;lit=clamp(.3-dot(d,sun.xy)*.7,0.,1.);}
       t*=1.84;
     }
     ao+=elev;
     reflection+=elev*lit;
   }
   ao/=float(rays);reflection/=float(rays);
 }
 float skyVis=exp(-ao*aoPower*2.8);
 float lambert=max(0.,dot(n,sun));
 float light=ambient*(.71+.29*n.z)*skyVis+sunPower*lambert*sh;
 float bounce=reflection*sunPower*.42;
 for(int i=0;i<bounces;i++){light+=bounce;bounce*=ao*.55;}
 vec3 rgb=pow(max(col,vec3(0)),vec3(2.2))*light;
 float irradiance=light;
 vec3 p=vec3((uv-.5)*span*vec2(1.,-1.),(h-optL[0].w)*relief);
 for(int j=0;j<nl;j++){
  vec4 P=posL[j],D=dirL[j],O=optL[j];
  vec3 delta=P.xyz-p;
  float dist=max(.0001,length(delta));
  vec3 L=P.w==2.?D.xyz:delta/dist;
  float g=P.w==2.?1.:1./(39.4784*(dist*dist+O.x*O.x));
  if(P.w==1.)g*=4.*max(0.,dot(L,D.xyz));
  if(P.w==3.)g*=smoothstep(D.w,D.w+.45*(1.-D.w),dot(L,D.xyz));
  if(O.y>0.&&P.w!=2.)g*=1.-smoothstep(0.,O.y,dist);
  if(O.z>.5&&g>.001&&steps>16){
   float t2=dx*2.;
   for(int k2=0;k2<21;k2++){
    vec2 q=uv+L.xy*conv*t2;
    if(outside(q)||(P.w!=2.&&t2>=dist))break;
    if((ht(q)-h)*relief>L.z*t2+.25*dx){g=0.;break;}
    t2=t2*1.32+dx;
   }
  }
  rgb+=pow(col,vec3(2.2))*rgbL[j].rgb*rgbL[j].w*g*max(dot(n,L),0.);
  if(shadeFill.y>0.)irradiance+=dot(rgbL[j].rgb,vec3(.2126,.7152,.0722))*rgbL[j].w*g*max(dot(n,L),0.);
 }
 rgb+=gloss*vec3(1.,.955,.87)*pow(max(0.,dot(normalize(eye+sun),n)),24.)*sh;
 if(useSky)rgb+=env*skyVis*(envColor(n)*col*col*.65+envColor(reflect(-eye,n))*gloss*.15);
 if(shadeFill.y>0. && channel==0){
  if(useSky)irradiance+=env*skyVis*dot(envColor(n),vec3(.2126,.7152,.0722))*.65;
  float deficit=clamp(1.-irradiance/shadeFill.x,0.,1.);
  rgb+=pow(max(col,vec3(0)),vec3(2.2))*shadeFill.y*deficit*deficit;
 }
 if(channel==1)rgb=vec3(light*.62);
 if(channel==2)rgb=vec3(sh);
 if(channel==3)rgb=vec3(skyVis);
 if(channel==4)rgb=vec3(h);
 if(channel==0)rgb=mix(rgb,vec3(.74,.838,.89),clamp(fog*(.24+dot((.5-uv)*span*vec2(1.,-1.),eye.xy)),0.,.95));
 if(channel==0||channel==1)rgb=pow(max(rgb*exposure,vec3(.0)),vec3(1./gm));
 frag=vec4(rgb,1.);
}
"""
def resolution(d,v,n=None):
 if n is None and v.get('match') and (v['geo'] or not v['ratio']):return d['W'],d['H']
 a=d['aspect'] if v['geo'] or v['ratio']==0 else [0,1.,1.5,16/9,.8,2/3,4/3][v['ratio']]
 return dims(a,n or v['size'])
def top(v):
 return dict(v,yaw=0,pitch=90,roll=0,zoom=1,px=0,py=0,proj=0)
class Renderer:
 def __init__(self):
  self.ctx=gl.create_standalone_context(require=330)
  self.name=self.ctx.info['GL_RENDERER']
  self.pr=self.ctx.program(vertex_shader=VS,fragment_shader=FS)
  self.vao=self.ctx.vertex_array(self.pr,[])
  self.cache=None
  self.textures=[]
  self.round_key=None
  self.round_tex=None
  self.last=None
  self.rock=None
  self.sculpt=None
  self.pr["rockVolume"].value=5
 def load(self,path,cap):
  if self.cache is not None and self.cache['path']==str(path) and self.cache['cap']==cap:return self.cache
  d=read_dem(path,cap)
  self.cache=d
  return d
 def bind(self,d,v):
  key=(id(d['z']),v['texture'],v['hdr'])
  if self.last==key:return
  rgb=read_color(v['texture'],d) if v['texture'] else np.zeros((1,1,3),np.uint8)
  envmap=read_hdr(v['hdr']) if v['hdr'] else np.zeros((2,2,3),'f4')
  self.last=None
  for t in self.textures:t.release()
  self.textures=[]
  for i,(im,name) in enumerate(zip([d['z'],d['mask'].astype('uint8')*255,rgb,envmap],['dem','maskTex','albedo','sky'])):
   t=self.ctx.texture((im.shape[1],im.shape[0]),1 if im.ndim==2 else 3,np.ascontiguousarray(im),dtype='f4' if im.dtype==np.float32 else 'f1')
   t.repeat_x=i==3;t.repeat_y=False
   if i==3:t.build_mipmaps()
   if i==1:t.filter=gl.NEAREST,gl.NEAREST
   t.use(i);self.pr[name].value=i
   self.textures.append(t)
  self.last=key
  self.ref=d['z']
 def surface(self,d,v):
  self.bind(d,v)
  ctx=self.ctx
  ctx.enable(gl.DEPTH_TEST)
  strength=v.get('realism',0)*.01 if v['channel'] in (0,5) or gains(v)[1]>0 else 0.
  if strength>0:
   if self.rock is None:self.rock=make_volume(ctx)
   self.rock.use(5)
  self.pr['weathering'].value=(strength,37000./v.get('grain_size',100),.021*v.get('grain_bump',65))
  seed=int(v.get('grain_seed',187))
  offset=tuple((seed*k%10007)*.00959 for k in (6971,3191,7919))
  self.pr['rockOffset'].value=offset
  amount=v.get('rounding',0)*.01 if v['channel']!=4 else 0.
  if amount>0 and self.round_key!=(id(d['z']),v['subdiv']):
   z=target(d,v)
   tex=ctx.texture((z.shape[1],z.shape[0]),1,z,dtype='f4')
   tex.repeat_x=False;tex.repeat_y=False
   if self.round_tex is not None:self.round_tex.release()
   self.round_tex=tex
   self.round_key=(id(d['z']),v['subdiv'])
   self.round_ref=d['z']
  if amount>0:self.round_tex.use(4)
  self.pr['roundDEM'].value=4 if amount>0 else 0
  self.pr['amount'].value=amount
  for i,t in enumerate(self.textures):t.use(i)
  gain=gains(v)
  if any(gain):
   if self.sculpt is None:self.sculpt=Sculpt(ctx)
   self.sculpt.bake(d,v,amount,offset)
   self.sculpt.tex.use(6)
  self.pr['sculptMap'].value=6 if any(gain) else 0
  self.pr['sculptGain'].value=gain
  self.pr['sculpted'].value=any(gain)
 def draw(self,d,v,w,h,quality=1,progress=None,sink=None):
  if v['geo']:v=top(v)
  self.surface(d,v)
  ctx=self.ctx
  a,b,r=map(radians,[v['yaw'],v['pitch'],v['roll']])
  eye=np.array([sin(a)*cos(b),-cos(a)*cos(b),sin(b)])
  right=np.array([cos(a),sin(a),0.])
  up=np.cross(eye,right)
  x=right*cos(r)+up*sin(r);y=up*cos(r)-right*sin(r)
  sun,az=map(radians,[v['sun'],v['az']])
  asp=d['aspect']
  sx,sy=min(1.,asp),min(1.,1/asp)
  planar=v['pitch']==90 and v['proj']==0
  mx=min([350,1250,2400][quality],LEVELS[v['subdiv']])
  gw,gh=(1,1) if planar else dims(d['w']/d['h'],min(mx,max(d['w'],d['h'])))
  if v['geo']:
   sx=sy*w/h
  height=max(sy,sx*h/w)
  rel=d['relief']*v['boost']
  params=dict(grid=(gw,gh),span=(sx,sy),pan=(2*v['px'],-2*v['py']),pivot=v['pivot'],relief=rel,
    shadeFill=fill_curve(v),
    fishMode=v['proj'],fish=optics(v,height),
    eye=tuple(eye),rt=tuple(x),up=tuple(y),planar=planar,aspect=w/h,zoom=v['zoom']/height,
    lens=v['proj']*36/v['focal']/height,mode=v['style'],channel=v['channel'],sun=(sin(az)*cos(sun),cos(az)*cos(sun),sin(sun)),
    ambient=v['ambient'],aoPower=v['ao'],sunPower=v['power'],softness=v['soft'],shadowPower=v['shadow'],
    rays=[2,6,10][quality],steps=[15,36,55][quality],bounces=v['bounces'],exposure=v['expo'],gm=v['gamma'],fog=v['fog'],
    useTex=bool(v['texture']),useSky=bool(v['hdr']),gloss=v['gloss'],texmix=v['mix'],env=v['env'],skyang=v['skyangle']/360)
  if not v['geo'] and v['proj']==1:
   params['zoom']*=v['focal']/50
   params['lens']=.72/height
  for key,val in params.items():self.pr[key].value=val
  lamps=[l for l in v['lights'] if l['visible']][:16]
  self.pr['nl'].value=len(lamps)
  arr=np.zeros((4,16,4),'f4');arr[3,:,3]=v['pivot']
  for i,l in enumerate(lamps):
   az,el=radians(l['az']),radians(l['tilt'])
   arr[0,i]=[l['x']*sx,l['y']*sy,l['z'],l['kind']]
   arr[1,i]=[*l['rgb'],l['energy']]
   arr[2,i]=[sin(az)*cos(el),cos(az)*cos(el),sin(el),cos(radians(l['cone']/2))]
   arr[3,i,:3]=[l['radius'],l['range'],l['shadow']]
  for k,buff in zip(['posL','rgbL','dirL','optL'],arr):self.pr[k].write(buff.tobytes())
  ns=[1,2,4,8][v['samples']] if quality==2 else 1
  if sink is None:out=np.empty((h,w,4),'u1')
  tile=2048 if quality==2 else 2400
  stride=tile if sink is None else max(1,min(tile,16777216//w))
  todo=math.ceil(w/tile)*math.ceil(h/stride)*ns
  done=0
  for y0 in range(0,h,stride):
   if sink is not None:band=np.empty((min(stride,h-y0),w,4),dtype="u1")
   for x0 in range(0,w,tile):
    tw,th=min(w-x0,tile),min(h-y0,stride)
    color=ctx.renderbuffer((tw,th),components=4)
    depth=ctx.depth_renderbuffer((tw,th))
    f=ctx.framebuffer([color],depth)
    try:
     f.use()
     self.pr['ts'].value=(w/tw,h/th)
     self.pr['toff'].value=((w-2*x0-tw)/tw,(-h+2*y0+th)/th)
     if ns>1:acc=np.zeros((th,tw,4),'uint16')
     for i in range(ns):
      if progress:progress(done/todo)
      dx,dy=[(0,0),(-.27,.28),(.3,-.26),(-.36,-.34),(.36,.31),(.08,.44),(.4,.02),(-.23,-.1)][i]
      self.pr['jitter'].value=(2*dx/w,2*dy/h)
      self.pr['seed'].value=float(i)
      if v['transparent'] or v['geo']:f.clear(0,0,0,0)
      else:f.clear(.094,.113,.132,1)
      self.vao.render(vertices=gw*gh*6)
      px=np.frombuffer(f.read(components=4,alignment=1),'u1').reshape(th,tw,4)[::-1]
      if ns>1:acc+=px
      done+=1
     if ns>1:
      px=((acc+ns//2)//ns).astype('u1')
      if v['transparent'] or v['geo']:
       idx=(px[:,:,3]>0)&(px[:,:,3]<255)
       px[idx,:3]=np.minimum(255,px[idx,:3].astype('f4')*255/px[idx,3:4]).astype('u1')
     if sink is None:out[y0:y0+th,x0:x0+tw]=px
     else:band[:,x0:x0+tw]=tone(px,v,w,h,x0,y0)
    finally:
     f.release();depth.release();color.release()
   if sink is not None:
    sink(band)
    del band
  if sink is None:return tone(out,v,w,h)



"""Two signed height adjustments, baked once in terrain space for all cameras and tiles."""
import numpy as np
import moderngl as gl
from rounding import shape
from natural import MATERIAL

SAMPLE="""
uniform sampler2D sculptMap;
uniform vec2 sculptGain;
uniform bool sculpted;
float offsetZ(vec2 u){
 vec2 q=u+(.5-u)/vec2(textureSize(sculptMap,0));
 return dot(textureLod(sculptMap,q,0.).rg,sculptGain);
}
"""
QUAD="""#version 330
void main(){
 vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
 gl_Position=vec4(p*2.-1.,0.,1.);
}
"""
FIELD="""#version 330
uniform sampler2D dem,roundDEM,maskTex;
uniform float amount,relief;
uniform vec2 span,segments;
uniform bool doRock,doRidge;
out vec2 delta;
"""+MATERIAL+"""
float heightAt(vec2 p){
 float z=textureLod(dem,p,0.).r;
 if(amount>0.){
  vec2 q=p+(.5-p)/vec2(textureSize(roundDEM,0));
  z=mix(z,textureLod(roundDEM,q,0.).r,amount);
 }
 return z;
}
float shoulder(vec2 p,vec2 axis,float z){
 // A convex cross-section must fall away on BOTH sides. Never lift the crest itself.
 vec2 r=.009*axis/span;
 float left=heightAt(p-r),right=heightAt(p+r);
 float flank=min(z-left,z-right);
 if(flank<=0. || textureLod(maskTex,p+r,0.).r<.5 || textureLod(maskTex,p-r,0.).r<.5)return 0.;
 float peak=z;
 for(int k=1;k<=4;k++){
  vec2 u=r*(float(k)*.125);
  peak=max(peak,max(heightAt(p-u),heightAt(p+u)));
 }
 float gap=peak-z;
 float f=flank/(flank+gap+1.e-7);
 return gap*smoothstep(0.,.67,f)*smoothstep(.00015,.0025,flank*relief);
}
void main(){
 vec2 p=(gl_FragCoord.xy-.5)/segments;
 delta=vec2(0.);
 if(textureLod(maskTex,p,0.).r<.5 || relief<1.e-7)return;
 float z=heightAt(p);
 if(doRidge){
  float best=0.,sum=0.;
  for(int i=0;i<6;i++){
   float phi=3.14159265*float(i)/6.;
   float f=shoulder(p,vec2(cos(phi),sin(phi)),z);
   best=max(best,f);sum+=f;
  }
  delta.r=min(1.-z,.65*best+.35*sum/6.);
 }
 if(doRock){
  vec2 stepUV=1./segments;
  vec2 du=vec2(stepUV.x,0.),dv=vec2(0.,stepUV.y);
  vec2 slope=vec2(heightAt(p+du)-heightAt(p-du),heightAt(p-dv)-heightAt(p+dv))*relief/(2.*stepUV*span);
  float grade=length(normalize(vec3(-slope,1.)).xy);
  vec3 g;
  float spacing=max(stepUV.x*span.x,stepUV.y*span.y);
  float freq=weathering.y;
  float signal=rockField(vec3((p-.5)*span*vec2(1.,-1.),z*relief),grade,spacing*freq,g);
  float mask=smoothstep(.09,.53,grade)*mix(.48,1.,smoothstep(.26,.87,grade));
  float amp=min(.00145, .57/freq)*min(1.,relief/.018);
  delta.g=clamp(signal*mask*amp*4./relief,-z,1.-z);
 }
}
"""

def gains(v):
    if v['channel']==4:return (0.,0.)
    return (v.get('ridge',0.)*.01, v.get('displace',0.)*.01 if v.get('realism',0)>0 else 0.)

class Sculpt:
    def __init__(self,ctx):
        self.ctx=ctx
        self.pr=ctx.program(vertex_shader=QUAD,fragment_shader=FIELD)
        self.quad=ctx.vertex_array(self.pr,[])
        self.tex=None
        self.key=None
    def bake(self,d,v,amount,offset):
        ridge,rock=gains(v)
        w,h=shape(d,v)
        key=(id(d['z']),w,h,amount,v['boost'],bool(ridge),bool(rock),offset if rock else None,v.get('grain_size') if rock else None)
        if key==self.key:return
        a=d['aspect']
        params=dict(dem=0,maskTex=1,roundDEM=4 if amount else 0,rockVolume=5,
                    doRidge=bool(ridge),doRock=bool(rock),segments=(w-1,h-1),
                    span=(min(a,1.),min(1./a,1.)),amount=amount,relief=d['relief']*v['boost'],
                    rockOffset=offset,weathering=(1.,37000./v.get('grain_size',100),0.))
        for k,x in params.items():
            if k in self.pr:self.pr[k].value=x
        ctx=self.ctx
        if self.tex is None or self.tex.size!=(w,h):
            if self.tex is not None:self.tex.release()
            self.tex=ctx.texture((w,h),2,dtype='f4')
            self.tex.repeat_x=self.tex.repeat_y=False
        fbo=ctx.framebuffer([self.tex])
        self.key=None
        try:
            fbo.use()
            ctx.disable(gl.DEPTH_TEST)
            self.quad.render(vertices=3)
            self.key=key
            self.source=d['z']
        finally:
            fbo.release()
            ctx.enable(gl.DEPTH_TEST)
    def mesh_delta(self,v):
        w,h=self.tex.size
        pixels=np.frombuffer(self.tex.read(),dtype='f4').reshape(h,w,2)
        ridge,rock=gains(v)
        return pixels[:,:,0]*ridge+pixels[:,:,1]*rock


"""Rock and weathering material in terrain coordinates, independent of camera and tiles."""
import numpy as np
import moderngl as gl

def make_volume(ctx):
    # The volume stores the derivatives of a periodic scalar field and its height.
    rng=np.random.default_rng(41873)
    a=rng.standard_normal((96,96,96),dtype=np.float32)
    for axis in (0,1,2,0,1,2):
        a=(np.roll(a,1,axis)+2*a+np.roll(a,-1,axis))*.25
    a/=a.std()
    packed=np.empty(a.shape+(4,),np.uint8)
    for i,axis in enumerate((2,1,0)):
        grad=(np.roll(a,-1,axis)-np.roll(a,1,axis))*.5
        packed[...,i]=np.clip(128+grad*65,0,255)
    packed[...,3]=np.clip(128+a*42,0,255)
    tex=ctx.texture3d(a.shape,4,packed,dtype='f1')
    tex.repeat_x=tex.repeat_y=tex.repeat_z=True
    tex.build_mipmaps()
    tex.filter=(gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR)
    return tex

MATERIAL="""
uniform sampler3D rockVolume;
uniform vec3 rockOffset;
uniform vec3 weathering;
vec4 rockNoise(vec3 v, float footprint){
 float lod=max(0.,log2(max(.01,footprint*.73)));
 return (textureLod(rockVolume,v/96.,lod)-.5)*vec4(3.92,3.92,3.92,6.07);
}
float rockField(vec3 point,float grade,float fw,out vec3 g){
 // Long streaks follow the face, shorter cross-grain breaks up the streaks.
 vec3 q=point*weathering.y;
 float rock=smoothstep(.16,.84,grade);
 vec4 broad=rockNoise(q*.33+rockOffset,fw*.33);
 vec3 warp=vec3(broad.w,broad.x,broad.y)*.74;
 vec3 axis=vec3(1.,1.,.29);
 vec3 layer=vec3(.74,.81,1.52);
 vec4 a=rockNoise(q*axis+rockOffset.yzx+warp,fw);
 vec4 b=rockNoise(q*2.31*axis+rockOffset.zxy+1.3*warp,fw*2.31);
 vec4 c=rockNoise(q*4.7*layer+rockOffset+1.8*warp,fw*5.2);
 vec4 d=rockNoise(q*10.2+rockOffset.zxy+2.5*warp,fw*10.2);
 vec4 e=rockNoise(q*22.7+rockOffset.yzx+3.7*warp,fw*22.7);
 float seam=a.w+.33*b.w+.13*c.w;
 float crack=exp(-4.*seam*seam);
 float damp=1.-smoothstep(.9,3.,fw);
 float patina=.25*broad.w+.27*a.w+.25*b.w+.22*c.w+.19*d.w+.14*e.w;
 float vein=exp(-6.*b.w*b.w);
 float value=clamp(.16*patina+rock*damp*(.15*(.33-crack)+.14*(.28-vein)),-.38,.32);
 g=axis*(.21*a.xyz+.25*b.xyz)+.25*layer*c.xyz+.33*d.xyz+.29*e.xyz;
 g+=rock*damp*vein*b.w*2.5*b.xyz*axis;
 g+=rock*damp*seam*crack*2.1*(axis*(a.xyz+.76*b.xyz)+.61*layer*c.xyz);
 return value;
}
void eroded(inout vec3 n,out float tint,vec3 point,float brightness){
 vec3 q=point*weathering.y;
 float fw=max(length(dFdx(q)),length(dFdy(q)));
 float grade=length(n.xy);
 float rock=smoothstep(.16,.84,grade);
 float strength=weathering.x*smoothstep(.045,.44,grade)*mix(.52,1.,rock);
 strength*=1.-.46*smoothstep(.78,.98,brightness);
 vec3 g;
 tint=1.+strength*rockField(point,grade,fw,g);
 g-=n*dot(n,g);
 n=normalize(n-g*strength*weathering.z);
}
"""


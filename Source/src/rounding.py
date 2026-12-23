"""A mask-aware, ridge-sensitive height target, in mesh coordinates.
Both renderers interpolate from the original field; they never smooth a previous result.
"""
import numpy as np
from PIL import Image
from dataio import dims

LEVELS=(256,512,1024,1536,2048)
def shape(d,v):
    w,h=dims(d['w']/d['h'],LEVELS[v['subdiv']])
    return max(w,2),max(h,2)

def resized(z,size):
    return np.asarray(Image.fromarray(z).resize(size,Image.Resampling.BILINEAR),dtype=np.float32)

def target(d,v):
    size=shape(d,v)
    z=d['z']
    mask=d['mask']
    if mask.all():
        base=resized(z,size)
        good=None
    else:
        # Normalized filtering stops NoData pixels from pulling shoreline heights down.
        weight=resized(mask.astype('f4'),size)
        weighted=resized(np.where(mask,z,np.float32(0)),size)
        good=weight>1e-6
        base=np.divide(weighted,weight,out=np.zeros_like(weighted),where=good)
    h,w=base.shape
    field=np.pad(base,1,mode='edge')
    valid=None if good is None else np.pad(good,1,mode='edge')
    # Work in strips. Choose the least curved pair as the local ridge direction.
    result=np.empty_like(base)
    for y in range(0,h,192):
        stop=min(y+192,h)
        center=base[y:stop]
        best=np.full_like(center,2.)
        total=np.zeros_like(center)
        for dx,dy,weight in [(0,1,2),(1,0,2),(1,1,1),(1,-1,1)]:
            a=np.s_[1+y+dy:1+stop+dy,1+dx:1+w+dx]
            b=np.s_[1+y-dy:1+stop-dy,1-dx:1+w-dx]
            delta=.5*(field[a]+field[b])-center
            if valid is not None:
                delta=np.where(valid[a]&valid[b],delta,0.)
            total+=weight*delta
            best=np.where(np.abs(delta)<np.abs(best),delta,best)
        # The isotropic part attenuates stair steps; the directional part retains crests.
        result[y:stop]=center+total*(.68/8.)+best*.32
    if good is not None and not good.all():
        result[~good]=resized(np.nan_to_num(z),size)[~good]
    return np.ascontiguousarray(result,dtype='f4')

def height_mesh(d,v):
    w,h=shape(d,v)
    ix=np.rint(np.linspace(0,d['w']-1,w)).astype('i4')
    iy=np.rint(np.linspace(0,d['h']-1,h)).astype('i4')
    z=d['z'][iy[:,None],ix]
    strength=float(v.get('rounding',0))*.01
    if strength:
        z+=(target(d,v)-z)*strength
    z[~d['mask'][iy[:,None],ix]]=np.nan
    return z


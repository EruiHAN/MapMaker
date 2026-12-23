import bpy,sys,json,numpy as np,math,time,os
from mathutils import Vector,Matrix
from pathlib import Path
from math import radians,sin,cos
root=Path(sys.argv[-1])
job=json.loads((root/'job.json').read_text(encoding='utf8'))
v=job['v'];W,H=job['size'];sx,sy=job['span'];aspect=W/H
if v['geo']:sx=sy*aspect
height=max(sy,sx/aspect)
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;r=s.render
s.render.engine='CYCLES';cy=s.cycles
cy.samples=v['spp'];cy.max_bounces=max(1,v['bounces']+2);cy.diffuse_bounces=v['bounces']
cy.use_denoising=v['denoise'];cy.denoiser='OPENIMAGEDENOISE'
r.use_persistent_data=True
device='CPU'
prefs=bpy.context.preferences.addons['cycles'].preferences
for method in ['OPTIX','CUDA']:
 try:
  prefs.compute_device_type=method;prefs.refresh_devices()
  cards=[d for d in prefs.devices if d.type==method]
  if cards:
   for d in prefs.devices:d.use=d.type==method
   device=method+' '+cards[0].name;cy.device='GPU';break
 except Exception as e:print(e)
(root/'device.txt').write_text(device,encoding='utf8')
print('MapMaker device',device,flush=True)
r.resolution_percentage=100;r.resolution_x=W;r.resolution_y=H
r.film_transparent=v['transparent'] or v['geo'];r.image_settings.file_format='PNG';r.image_settings.color_mode='RGBA'
r.image_settings.compression=10
s.view_settings.view_transform='Standard'
s.view_settings.exposure=math.log2(v['expo']);s.view_settings.gamma=v['gamma']/2.2
limit,strength=job.get('shadeFill',(1.,0.))
if strength>0:
 # Use diffuse lighting before albedo. A dark texture in sunlight stays dark.
 layer=s.view_layers[0]
 layer.use_pass_diffuse_direct=True
 layer.use_pass_diffuse_indirect=True
 layer.use_pass_diffuse_color=True
 s.use_nodes=True
 r.use_compositing=True
 tree=s.node_tree
 tree.nodes.clear()
 def node(kind):
  return tree.nodes.new('CompositorNode'+kind)
 def wire(src,target,i):
  if isinstance(src,(int,float)):target.inputs[i].default_value=src
  else:tree.links.new(src,target.inputs[i])
 def calc(op,a,b):
  nd=node('Math');nd.operation=op
  wire(a,nd,0);wire(b,nd,1)
  return nd.outputs[0]
 def mix(op,a,b,fac=1.):
  nd=node('MixRGB');nd.blend_type=op
  wire(fac,nd,0);wire(a,nd,1);wire(b,nd,2)
  return nd.outputs[0]
 passes=node('RLayers').outputs
 lum=node('RGBToBW')
 wire(mix('ADD',passes['DiffDir'],passes['DiffInd']),lum,0)
 deficit=calc('MAXIMUM',0.,calc('SUBTRACT',1.,calc('DIVIDE',lum.outputs[0],limit)))
 gain=calc('MULTIPLY',strength,calc('MULTIPLY',deficit,deficit))
 result=mix('ADD',passes['Image'],passes['DiffCol'],gain)
 wire(result,node('Composite'),0)
def obj(name,dat):
 o=bpy.data.objects.new(name,dat);s.collection.objects.link(o);return o
def orient(o,d):o.rotation_euler=Vector(d).to_track_quat('-Z','Y').to_euler()
s.world=bpy.data.worlds.new('Environment')
s.world.use_nodes=True
nodes=s.world.node_tree.nodes;links=s.world.node_tree.links
bg=nodes.get('Background')
bg.inputs[0].default_value=(1,1,1,1);bg.inputs[1].default_value=v['ambient']
if v['hdr'] and v['env']>0:
 tx=nodes.new('ShaderNodeTexEnvironment');tx.image=bpy.data.images.load(v['hdr'])
 tc=nodes.new('ShaderNodeTexCoord');mp=nodes.new('ShaderNodeMapping')
 mp.inputs['Rotation'].default_value[2]=radians(v['skyangle'])
 links.new(tc.outputs['Generated'],mp.inputs[0]);links.new(mp.outputs[0],tx.inputs[0])
 links.new(tx.outputs[0],bg.inputs[0]);bg.inputs[1].default_value=v['env']
z=np.load(root/'mesh.npy');ny,nx=z.shape
ok=np.isfinite(z)
xyz=np.empty((ny,nx,3),'f4')
xyz[:,:,0]=np.linspace(-sx/2,sx/2,nx)
xyz[:,:,1]=np.linspace(sy/2,-sy/2,ny)[:,None]
xyz[:,:,2]=(np.nan_to_num(z)-v['pivot'])*job['relief']
idx=np.flatnonzero((ok[:-1,:-1]&ok[1:,1:]&ok[:-1,1:]&ok[1:,:-1]).ravel()).astype('i4')
idx+=idx//(nx-1)
faces=np.stack((idx,idx+nx,idx+nx+1,idx+1),axis=1).ravel()
m=bpy.data.meshes.new('Heightfield')
m.vertices.add(nx*ny);m.vertices.foreach_set('co',xyz.ravel())
m.loops.add(len(faces));m.loops.foreach_set('vertex_index',faces)
m.polygons.add(len(idx));m.polygons.foreach_set('loop_start',np.arange(0,len(faces),4,dtype='i4'))
m.polygons.foreach_set('use_smooth',np.ones(len(idx),dtype=bool))
m.update();o=obj('MapMaker terrain',m)
del xyz,idx,faces,z
mat=bpy.data.materials.new('Terrain');mat.use_nodes=True;m.materials.append(mat)
nodes=mat.node_tree.nodes;links=mat.node_tree.links
bs=nodes.get('Principled BSDF')
bs.inputs['Roughness'].default_value=.85-.55*v['gloss']
bs.inputs['Specular IOR Level'].default_value=v['gloss']
tx=nodes.new('ShaderNodeTexImage');tx.image=bpy.data.images.load(str(root/'surface.png'));tx.extension='EXTEND'
tc=nodes.new('ShaderNodeTexCoord')
links.new(tc.outputs['Generated'],tx.inputs[0]);links.new(tx.outputs[0],bs.inputs[0])
if v.get('realism',0)>0:
 detail=nodes.new('ShaderNodeTexImage')
 detail.image=bpy.data.images.load(str(root/'weather.png'))
 detail.image.colorspace_settings.name='Non-Color'
 detail.image.alpha_mode='CHANNEL_PACKED'
 detail.extension='EXTEND'
 links.new(tc.outputs['Generated'],detail.inputs[0])
 def vec(op,a,b):
  node=nodes.new('ShaderNodeVectorMath');node.operation=op
  for i,sock in enumerate((a,b)):
   if isinstance(sock,tuple):node.inputs[i].default_value=sock
   else:links.new(sock,node.inputs[i])
  return node.outputs[0]
 delta=vec('SUBTRACT',vec('MULTIPLY',detail.outputs['Color'],(2.,2.,2.)),(1.,1.,1.))
 normal=vec('ADD',nodes.new('ShaderNodeNewGeometry').outputs['Normal'],delta)
 norm=nodes.new('ShaderNodeVectorMath');norm.operation='NORMALIZE'
 links.new(normal,norm.inputs[0]);links.new(norm.outputs[0],bs.inputs['Normal'])
 gain=nodes.new('ShaderNodeMath');gain.operation='POWER'
 links.new(detail.outputs['Alpha'],gain.inputs[0]);gain.inputs[1].default_value=2.2
 albedo=vec('MULTIPLY',tx.outputs[0],vec('MULTIPLY',gain.outputs[0],(2.**2.2,)*3))
 links.new(albedo,bs.inputs[0])
def light(l):
 typ=['POINT','AREA','SUN','SPOT','POINT'][l['kind']]
 dat=bpy.data.lights.new(l['name'],typ);o=obj(l['name'],dat)
 o.location=(sx*l['x'],sy*l['y'],l['z'])
 a,b=radians(l['az']),radians(l['tilt'])
 orient(o,(-sin(a)*cos(b),-cos(a)*cos(b),-sin(b)))
 dat.color=l['rgb'];dat.use_shadow=l['shadow']
 dat.energy=l['energy']*(math.pi if typ=='SUN' else 1.)
 if typ=='SUN':dat.angle=radians(l['radius']*24)
 else:
  if typ=='AREA':dat.shape='DISK';dat.size=l['radius']*2
  else:dat.shadow_soft_size=l['radius']
  if typ=='SPOT':dat.spot_size=radians(l['cone']);dat.spot_blend=.45
  if l['range']>0:
   dat.use_custom_distance=True;dat.cutoff_distance=l['range']
   dat.use_nodes=True
   nd=dat.node_tree.nodes;lk=dat.node_tree.links
   em=nd.get('Emission')
   if em:
    path=nd.new('ShaderNodeLightPath');fade=nd.new('ShaderNodeMapRange')
    fade.inputs[2].default_value=l['range'];fade.inputs[3].default_value=1.;fade.inputs[4].default_value=0.
    fade.interpolation_type='SMOOTHERSTEP'
    lk.new(path.outputs['Ray Length'],fade.inputs[0]);lk.new(fade.outputs[0],em.inputs['Strength'])
light(dict(kind=2,name='Day',x=0,y=0,z=1,az=v['az'],tilt=v['sun'],rgb=[1,1,1],shadow=v['shadow']>0,energy=v['power'],radius=v['soft']*.45))
for l in v['lights']:
 if l['render']:light(l)
a,b,c=map(radians,[v['yaw'],v['pitch'],v['roll']])
eye=Vector((sin(a)*cos(b),-cos(a)*cos(b),sin(b)))
rt=Vector((cos(a),sin(a),0));up=eye.cross(rt)
cam=bpy.data.cameras.new('Locked camera');s.camera=obj('Camera',cam)
s.camera.matrix_world=Matrix((rt*cos(c)+up*sin(c),up*cos(c)-rt*sin(c),eye)).transposed().to_4x4()
s.camera.location=eye*(height/.72 if v['proj'] else 10)
cam.sensor_fit='HORIZONTAL';cam.sensor_width=36;cam.clip_start=.0001;cam.clip_end=200
cam.shift_x=-v['px'];cam.shift_y=v['py']/aspect
if job.get('fish'):
 fish=job['fish']
 s.camera.location=eye*fish['distance']
 cam.type='PANO'
 cam.shift_y=v['py']
 cam.sensor_height=36/aspect
 cam.fisheye_fov=math.pi
 if v['proj']==3:
  cam.panorama_type='FISHEYE_EQUISOLID'
  cam.fisheye_lens=fish['lens']
 else:
  cam.panorama_type='FISHEYE_LENS_POLYNOMIAL'
  for i,k in enumerate(fish['coeff']):setattr(cam,'fisheye_polynomial_k'+str(i),k)
 r.film_transparent=True
elif v['proj']:cam.lens=v['focal']*v['zoom']/aspect
else:cam.type='ORTHO';cam.ortho_scale=height*aspect/v['zoom']
r.use_border=True;r.use_crop_to_border=True
for name,x,y,w,h in job['tiles']:
 file=root/name
 if file.exists():continue
 while (root/'pause').exists():time.sleep(.25)
 r.border_min_x=0;r.border_min_y=0;r.border_max_x=1;r.border_max_y=1
 r.border_min_x=(x+.05)/W;r.border_max_x=min(1,(x+w+.05)/W)
 r.border_min_y=(H-y-h+.05)/H;r.border_max_y=min(1,(H-y+.05)/H)
 r.filepath=str(root/'working.png')
 bpy.ops.render.render(write_still=True)
 os.replace(r.filepath,file)


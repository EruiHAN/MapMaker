from widgets import *
from params import finalview,CAM
from optics import project
from render import resolution
from PySide6.QtGui import QImage
import copy
TYPES=['点光源','面光源','平行光 · 太阳','聚光灯','局部光']
def kelvin(k):
 t=k/100
 r=255 if t<=66 else 329.7*(t-60)**(-.1332)
 g=99.47*math.log(t)-161.12 if t<=66 else 288.1*(t-60)**(-.0755)
 b=255 if t>=66 else (0 if t<=19 else 138.51*math.log(t-10)-305.04)
 return [max(0,min(1,v/255)) for v in [r,g,b]]
class Studio:
 def studio(self):
  self.free=True;self.lightid=0;self.placing=False;self.axis='';self.fixing=False
  self.view.editor=self
  self.section('灯组')
  self.mountFill()
  self.heading('场景灯光  /  最多 16 盏')
  self.kind=Combo();self.kind.addItems(TYPES);self.c.addWidget(self.kind)
  self.pair('＋ 创建',self.newLight,'复制',lambda:self.newLight(True))
  self.pick=Combo();self.pick.activated.connect(self.selectLight);self.c.addWidget(self.pick)
  self.pair('重命名',self.renameLight,'删除',self.delLight)
  self.placebtn=btn('在视口点选位置',self.place,'soft');self.c.addWidget(self.placebtn)
  self.lightbox,self.ll=box(gap=6);self.c.addWidget(self.lightbox)
  self.lchecks={}
  for k,t in [('visible','视口显示'),('render','参与最终渲染'),('shadow','投射阴影')]:
   c=QCheckBox(t);c.clicked.connect(lambda val,key=k:self.patchLight(**{key:val}));self.ll.addWidget(c);self.lchecks[k]=c
  self.lcontrols={}
  for k,name,lo,hi,dec in [
   ('energy','功率',0,100,3),('x','X · 东西',-1,1,3),('y','Y · 南北',-1,1,3),('z','Z · 高度',-.5,2,3),('az','方向角',0,360,1),('tilt','俯角',-90,90,1),('radius','光源半径',.001,1,3),('range','作用距离',0,2,3),('cone','锥角',1,175,1),('temp','色温 K',1000,15000,0)]:
   c=Control(name,lo,hi,dec);self.lcontrols[k]=c;self.ll.addWidget(c)
   c.edited.connect(lambda val,key=k:self.patchLight(**({key:val,'rgb':kelvin(val)} if key=='temp' else {key:val})))
  self.colbtn=btn('选择光色',self.pickColor);self.ll.addWidget(self.colbtn)
  self.note('灯光位置以中心为原点，X / Y 各 ±0.5 为地形边缘，Z 按长边比例。方向角从北顺时针，俯角 90° 向下。距离 0 表示不限制。')
  self.c.addStretch()
  self.camkeys=[]
  for s,fn in [('Num+0',self.switchCam),('Ctrl+Alt+Num+0',self.alignCam),('0',self.switchCam),('Ctrl+Alt+0',self.alignCam)]:
   k=QShortcut(QKeySequence(s),self);k.activated.connect(fn);self.camkeys.append(k)
 def currentLight(self):
  return self.v['lights'][self.lightid] if self.v['lights'] and self.lightid<len(self.v['lights']) else None
 def selectLight(self,i):
  self.lightid=max(0,i);self.syncLight();self.view.update()
 def syncLight(self):
  self.fixing=True
  try:
   ls=self.v['lights'];self.lightid=max(0,min(len(ls)-1,self.lightid))
   labels=[('● ' if x['visible'] else '○ ')+x['name'] for x in ls]
   if labels!=[self.pick.itemText(i) for i in range(self.pick.count())]:
    self.pick.clear();self.pick.addItems(labels)
   self.pick.setCurrentIndex(self.lightid)
   l=self.currentLight()
   self.lightbox.setVisible(bool(ls));self.placebtn.setEnabled(bool(ls))
   if not l:return
   for k,c in self.lcontrols.items():
    c.put(l[k])
    c.setVisible(not ((k=='cone' and l['kind']!=3) or (k in ('az','tilt') and l['kind'] in (0,4)) or (k=='range' and l['kind']==2)))
   for k,c in self.lchecks.items():c.setChecked(l[k])
   self.colbtn.setStyleSheet('border-left:16px solid '+QColor.fromRgbF(*l['rgb']).name())
  finally:self.fixing=False
 def patchLight(self,**changes):
  if self.fixing or not self.currentLight():return
  lights=list(self.v['lights']);lights[self.lightid]=dict(lights[self.lightid],**changes)
  self.edit(dict(lights=lights))
 def newLight(self,duplicate=False):
  ls=self.v['lights']
  if len(ls)>=16:self.warn('当前场景最多 16 盏附加灯光');return
  i=self.kind.currentIndex()
  if duplicate and ls:
   l=copy.deepcopy(self.currentLight());l['name']+=' 副本';l['x']=min(1,l['x']+.08)
  else:
   l=dict(name=TYPES[i]+f' {len(ls)+1:02}',kind=i,x=0.,y=0.,z=.23,energy=[1.4,.48,.75,1.4,1.9][i],radius=.04,az=315.,tilt=45. if i==2 else 90.,cone=55.,temp=5500,rgb=kelvin(5500),range=.38 if i==4 else 0.,visible=True,shadow=True,render=True)
  self.lightid=len(ls);self.lastedit=0;self.edit(dict(lights=ls+[l]))
 def delLight(self):
  if self.currentLight():
   ls=list(self.v['lights']);ls.pop(self.lightid);self.lastedit=0;self.edit(dict(lights=ls))
 def renameLight(self):
  if self.currentLight():
   s,ok=QInputDialog.getText(self,'灯光','名称',text=self.currentLight()['name'])
   if ok and s:self.patchLight(name=s[:32])
 def pickColor(self):
  c=QColorDialog.getColor(QColor.fromRgbF(*self.currentLight()['rgb']),self)
  if c.isValid():self.patchLight(rgb=list(c.getRgbF()[:3]))
 def place(self):
  self.placing=True;self.view.setCursor(Qt.CrossCursor);self.status.setText('在画面上单击放置灯光，或拖动灯光坐标轴')
 def lockCam(self):
  if self.v['locked']:
   self.free=True;self.edit(dict(**self.v['camera'],locked=False,camera={}))
  else:self.alignCam()
 def alignCam(self):
  if self.v['geo']:self.warn('请先在输出页关闭正射 GeoTIFF。');return
  self.free=True;self.lastedit=0;self.edit(dict(locked=True,camera={k:self.v[k] for k in CAM}))
 def switchCam(self):
  if not self.v['locked']:self.alignCam();return
  self.free=not self.free;self.apply(self.v)
 def displaying(self):return finalview(self.v) if not self.free else self.v
 def syncStudio(self):
  v=self.v;self.syncLight()
  if not v['locked']:self.free=True
  self.lockbtn.setText('解锁相机' if v['locked'] else '锁定相机')
  self.switchbtn.setText('自由查看' if not self.free else '回到相机')
  self.switchbtn.setEnabled(v['locked'])
  self.view.v=self.displaying()
  if v['locked'] and not v['geo']:
   self.guide.setText(('自由查看 · 导出当前画面    /    0 回到相机' if v['exportmode']!=3 else '自由查看 · 独立渲染使用锁定相机') if self.free else '锁定的渲染相机    /    按 0 返回自由查看')
  if not self.free:
   for k in CAM:self.controls[k].setEnabled(False)
  self.controls['size'].setEnabled(not v['match'])
  self.controls['spp'].setEnabled(bool(v['cycles']))
  self.controls['samples'].setEnabled(not v['cycles'] or v['channel']!=0)
  if self.data:
   w,h=resolution(self.data,finalview(v));self.outLabel.setText(f'{w:,} × {h:,} px   '+('GeoTIFF' if v['geo'] else 'PNG'))
 def projectLight(self,l):
  r=self.view.rectImage;v=self.displaying()
  if v['geo']:v=top(v)
  a,b,c=map(math.radians,[v['yaw'],v['pitch'],v['roll']])
  eye=np.array([math.sin(a)*math.cos(b),-math.cos(a)*math.cos(b),math.sin(b)])
  rt=np.array([math.cos(a),math.sin(a),0]);up=np.cross(eye,rt)
  asp=self.data['aspect'];sx=min(asp,1);sy=min(1,1/asp)
  p=np.array([l['x']*sx,l['y']*sy,l['z']])
  H=max(sy,sx*r.height()/r.width())
  scale=v['zoom']*r.height()/H
  if v['proj']==1:scale*=v['focal']/50/max(.01,1-(p@eye)*.72/H)
  elif v['proj']>=2:scale=r.height()*project(v,H,math.hypot(p@rt,p@up),p@eye)
  return r.center()+QPointF(float(p@(rt*math.cos(c)+up*math.sin(c))*scale+v['px']*r.width()),float(-p@(up*math.cos(c)-rt*math.sin(c))*scale+v['py']*r.height()))
 def overlay(self,p):
  r=self.view.rectImage
  if not self.data or r.width()<1:return
  p.save();p.setClipRect(r);p.setRenderHint(QPainter.Antialiasing)
  self.picks=[]
  if self.right.currentIndex()==4:
   for i,l in enumerate(self.v['lights']):
    if not l['visible']:continue
    pos=self.projectLight(l);self.picks.append((pos,i,'xy'))
    p.setPen(QPen(QColor('#192633'),2));p.setBrush(QColor.fromRgbF(*l['rgb']));p.drawEllipse(pos,7,7)
    if i==self.lightid:
     p.setPen(QPen(QColor('#fff3b9'),1));p.setBrush(Qt.NoBrush);p.drawEllipse(pos,11,11)
     p.drawText(pos+QPointF(12,-13),l['name'])
     for axis,col in zip('xyz',['#ff8079','#a1ef8d','#63c3ff']):
      d=self.projectLight(dict(l,**{axis:l[axis]+.01}))-pos
      e=math.hypot(d.x(),d.y())
      if e<.01:continue
      q=pos+d*(44/e);self.picks.append((q,i,axis))
      p.setPen(QPen(QColor(col),2));p.drawLine(pos,q);p.drawText(q,axis.upper())
     az=math.radians(l['az']);angle=math.radians(l['tilt'])
     if l['kind'] in (1,2,3):
      p.setPen(QPen(QColor('#ffdf83'),2,Qt.DashLine));p.drawLine(pos,self.projectLight(dict(l,x=l['x']-.16*math.sin(az)*math.cos(angle),y=l['y']-.16*math.cos(az)*math.cos(angle),z=l['z']-.16*math.sin(angle))))
     if l['range']>0:
      p.setPen(QPen(QColor('#ffdf83'),1,Qt.DotLine))
      rad=l['range']*max(r.width(),r.height())*self.displaying()['zoom']
      p.drawEllipse(pos,rad,rad)
  p.restore()
  if self.free and self.v['locked'] and not self.v['geo'] and getattr(self,'mini',None):
   m=self.mini;ss=m.size().scaled(int(self.view.width()*.3),int(self.view.height()*.30),Qt.KeepAspectRatio)
   rr=QRectF(self.view.width()-ss.width()-14,self.view.height()-ss.height()-14,ss.width(),ss.height())
   p.fillRect(rr.adjusted(-2,-24,2,2),QColor('#273937'));p.setPen(QColor('#99f1d1'));p.drawText(rr.topLeft()+QPointF(5,-6),'锁定相机 · 按 0 切换');p.drawImage(rr,m)
 def pressLight(self,pos):
  if self.right.currentIndex()!=4 or not self.currentLight():return False
  if self.placing:self.placing=False;self.moveLight(pos,'xy');return True
  for q,i,ax in reversed(getattr(self,'picks',[])):
   if (q-pos).manhattanLength()<15:
    self.selectLight(i);self.axis=ax;return True
  return False
 def moveLight(self,pos,axis):
  l=self.currentLight()
  if not l:return
  q=self.projectLight(l);delta=pos-q;cols=[]
  for k in axis:
   d=self.projectLight(dict(l,**{k:l[k]+.001}))-q;cols.append([d.x()*1000,d.y()*1000])
  vec=np.linalg.lstsq(np.array(cols).T,[delta.x(),delta.y()],rcond=.003)[0]
  self.patchLight(**{k:float(l[k]+step) for k,step in zip(axis,vec)})


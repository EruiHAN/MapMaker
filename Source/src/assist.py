"""Opt-in, per-user MapMaker lighting controls. No network service or code evaluation."""
import base64,copy,json,math,secrets,time
from PySide6.QtNetwork import QLocalServer
from PySide6.QtCore import QBuffer,QIODevice
from widgets import *
from localtone import checked_zone
from params import finalview
from studio import kelvin
PIPE='MapMaker.Lighting.21'
GLOBAL=dict(ridge=(0,100),displace=(0,100),realism=(0,100),grain_size=(20,400),grain_bump=(0,100),grain_seed=(1,9999),rounding=(0,100),expo=(.05,4),gamma=(.5,4),sun=(1,90),az=(0,360),ambient=(0,2),power=(0,4),ao=(0,4),
 shadow_fill=(0,100),shadow=(0,1),soft=(0,1),gloss=(0,1),env=(0,3),skyangle=(0,360),fog=(0,1),mix=(0,1))
LIGHT=dict(energy=(0,100),x=(-1,1),y=(-1,1),z=(-.5,2),radius=(.001,1),range=(0,2),tilt=(-90,90),az=(0,360),cone=(1,175),temp=(1000,15000))
def valid(data,ranges):
 if type(data)!=dict:raise ValueError('参数格式错误')
 for k,v in data.items():
  if k not in ranges:raise ValueError('不允许调整 '+k)
  lo,hi=ranges[k]
  if type(v) not in (float,int) or not lo<=v<=hi:raise ValueError(k+' 不在允许范围内')
 return data.copy()
class Assist:
 def __init__(self,w,head,root):
  self.w=w;self.enabled=False;self.server=None;self.clients=set();self.rev=-1
  self.selected=None;self.picking=False;self.origin=None;self.current=None
  self.steps=[];self.turn=0;self.stamp='';self.last='';self.busy=False
  self.before=None;self.comparing=False;self.compare_rev=-1
  self.button=btn('允许接手',self.toggle,'soft','允许本机助手读取当前地图预览、调整光照和局部明暗。不会共享桌面。')
  head.addWidget(self.button)
  self.line,row=box(True,7,8);self.line.setObjectName('strip')
  self.clock=label('','section');row.addWidget(self.clock)
  self.info=label('','sub');self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);row.addWidget(self.info,1)
  self.pickBtn=btn('框选区域',self.pick,'soft','拖出椭圆，指定需要调整的位置')
  row.addWidget(self.pickBtn)
  self.reset=btn('清除选框',self.clearSelection,'plain');row.addWidget(self.reset)
  self.compare=QPushButton('按住对比');self.compare.pressed.connect(self.compareStart);self.compare.released.connect(self.compareStop)
  self.compare.setEnabled(False);row.addWidget(self.compare)
  self.revert=btn('撤销接手调整',self.undo);row.addWidget(self.revert)
  root.addWidget(self.line);self.line.hide()
  self.timer=QTimer(w);self.timer.setInterval(500);self.timer.timeout.connect(self.tick)
 def mount(self):
  w=self.w
  w.heading('局部明暗 · 输出画幅')
  self.zlist=Combo();self.zlist.activated.connect(self.choose);w.c.addWidget(self.zlist)
  self.level=Control('曝光补偿',-3,3,2,' EV');self.level.edited.connect(lambda x:self.change('ev',x))
  self.edge=Control('边缘柔度',.08,1,2);self.edge.edited.connect(lambda x:self.change('soft',x))
  w.c.addWidget(self.level);w.c.addWidget(self.edge)
  w.pair('框选调整',self.manual,'删除当前',self.remove)
  w.note('在完整渲染画面上拖出椭圆。调整跟随画幅位置，锁定相机后以出图构图为准。')
  self.manualPick=False;self.zid=0
 def choose(self,i):
  self.zid=i;self.sync();self.w.view.update()
 def sync(self):
  self.busy=True
  try:
   zs=self.w.v['zones']
   self.zid=min(max(0,self.zid),max(0,len(zs)-1))
   self.zlist.clear()
   if zs:
    for i,z in enumerate(zs):
     self.zlist.addItem(f'区域 {i+1:02}    {z["ev"]:+.2f} EV')
    self.zlist.setCurrentIndex(self.zid)
   else:self.zlist.addItem('尚无局部调整')
   for c,k in [(self.level,'ev'),(self.edge,'soft')]:
    c.setEnabled(bool(zs))
    if zs:c.put(zs[self.zid][k])
   self.revert.setEnabled(bool(self.steps))
  finally:self.busy=False
 def change(self,k,x):
  if self.busy:return
  zs=list(self.w.v['zones'])
  if zs:
   zs[self.zid]=dict(zs[self.zid],**{k:x})
   self.w.edit(dict(zones=zs))
 def remove(self):
  zs=list(self.w.v['zones'])
  if zs:
   zs.pop(self.zid);self.w.lastedit=0;self.w.edit(dict(zones=zs))
 def manual(self):
  if len(self.w.v['zones'])>=16:self.w.warn('最多 16 个区域');return
  self.pick(True)
 def outputView(self):
  w=self.w
  if w.v['locked'] and w.free and not w.v['geo']:w.switchCam()
 def pick(self,manual=False):
  if self.picking:self.clearSelection();return
  if self.w.v['channel']!=0:self.w.warn('请在输出页选择完整渲染。');return
  self.outputView();self.w.placing=False;self.picking=True;self.manualPick=manual
  self.selected=None;self.origin=None;self.current=None;self.turn+=1
  self.w.view.setCursor(Qt.CrossCursor);self.pickBtn.setText('取消框选')
  self.note('请在地图上按住左键拖出椭圆，Esc 取消')
 def clearSelection(self):
  self.selected=None;self.origin=None;self.current=None;self.picking=False;self.turn+=1
  self.w.view.setCursor(Qt.OpenHandCursor);self.pickBtn.setText('框选区域')
  self.reset.setEnabled(False);self.w.view.update()
 def note(self,t):
  self.info.setText(t);self.info.setToolTip(t);self.w.status.setText(t)
 def normalized(self,p):
  r=self.w.view.rectImage
  return max(0,min(1,(p.x()-r.x())/max(1,r.width()))),max(0,min(1,(p.y()-r.y())/max(1,r.height())))
 def press(self,p):
  if not self.picking:return False
  if self.w.view.rectImage.contains(p):self.origin=self.normalized(p)
  return True
 def move(self,p):
  if not self.picking:return False
  if self.origin is not None:
   x,y=self.normalized(p);u,v=self.origin
   self.current=dict(x=(x+u)*.5,y=(y+v)*.5,rx=abs(x-u)*.5,ry=abs(y-v)*.5)
   self.w.view.update()
  return True
 def release(self,p):
  if not self.picking:return False
  self.move(p);z=self.current;self.clearSelection()
  if not z or min(z['rx'],z['ry'])<.005:self.note('框选区域太小，请重新框选。');return True
  if self.manualPick:
   zs=self.w.v['zones'];self.zid=len(zs);self.w.lastedit=0
   self.w.edit(dict(zones=zs+[dict(z,ev=-.35,soft=.72)]));self.note('已添加区域，可在光照页调节曝光和边缘。')
  else:
   self.selected=z;self.reset.setEnabled(True);self.note('已选好区域，回到对话里描述要调亮或调暗的程度。')
  self.w.view.update();return True
 def draw(self,p):
  if self.comparing and self.before and self.compare_rev==self.w.revision:
   p.drawImage(self.w.view.rectImage,self.before);return
  z=self.current or self.selected
  if not z or (self.w.v['locked'] and self.w.free and not self.w.v['geo']):return
  r=self.w.view.rectImage;p.save();p.setClipRect(r)
  p.setPen(QPen(QColor('#183a3e'),3));p.setBrush(QColor(105,252,218,24) if self.current else Qt.NoBrush)
  c=QPointF(r.x()+z['x']*r.width(),r.y()+z['y']*r.height())
  p.drawEllipse(c,z['rx']*r.width(),z['ry']*r.height())
  p.setPen(QPen(QColor('#a5ffe5'),1.6,Qt.DashLine));p.drawEllipse(c,z['rx']*r.width(),z['ry']*r.height());p.restore()
 def toggle(self):
  if self.enabled:self.stop();return
  if self.w.loading or self.w.exporting or not self.w.data:self.w.warn('请等当前任务结束再开启接手。');return
  self.server=QLocalServer(self.w)
  self.server.setSocketOptions(QLocalServer.UserAccessOption)
  self.server.newConnection.connect(self.accept)
  if not self.server.listen(PIPE):
   self.server.deleteLater();self.server=None;self.w.warn('接手通道不可用，请检查是否有其他 MapMaker 窗口已开启。');return
  self.enabled=True;self.stamp=secrets.token_hex(8);self.until=time.monotonic()+900;self.steps=[]
  self.clearSelection();self.outputView();self.sync()
  self.button.setText('停止接手');self.button.setStyleSheet('background:#7b3928;color:#ffede3;border-color:#cd764b;')
  self.line.show();self.tick();self.timer.start()
  self.note('开放地图预览、光影和山体圆滑调整。请在 Codex 对话里告诉我你的要求。')
 def tick(self):
  remain=max(0,math.ceil(self.until-time.monotonic()))
  if remain==0:self.stop();return
  self.compare.setEnabled(self.compare_rev==self.w.revision and self.before is not None)
  self.clock.setText('接手已开启   %02d:%02d'%divmod(remain,60))
 def compareStart(self):
  self.comparing=True;self.w.view.update();self.info.setText('调整前 · 松开显示调整后')
 def compareStop(self):
  self.comparing=False;self.w.view.update();self.info.setText('当前画面 · 可继续调整或撤销')
 def stop(self):
  if not self.enabled:return
  self.enabled=False;self.timer.stop();self.line.hide();self.button.setText('允许接手');self.button.setStyleSheet('')
  self.server.close();self.server.deleteLater();self.server=None
  for s in list(self.clients):
   s.disconnectFromServer()
  self.clients.clear();self.clearSelection();self.before=None;self.comparing=False;self.steps=[]
  self.note('接手已结束。已保留调整，可用 Ctrl + Z 撤销。')
 def accept(self):
  while self.enabled and self.server.hasPendingConnections():
   s=self.server.nextPendingConnection();self.clients.add(s)
   s.disconnected.connect(lambda s=s:self.clients.discard(s))
   s.disconnected.connect(s.deleteLater)
   s.readyRead.connect(lambda s=s:self.receive(s))
   QTimer.singleShot(5000,lambda s=s:s.abort() if s in self.clients else None)
   if s.bytesAvailable():self.receive(s)
 def receive(self,s):
  if s not in self.clients or not self.enabled:return
  if s.bytesAvailable()>16384:s.abort();return
  if not s.canReadLine():return
  try:
   if time.monotonic()>=self.until:raise ValueError('接手已到期')
   req=json.loads(bytes(s.readLine()))
   result=self.handle(req)
   response=dict(ok=True,**result)
  except Exception as ex:response=dict(ok=False,error=str(ex)[:250])
  s.write((json.dumps(response,ensure_ascii=False)+'\n').encode('utf8'));s.flush();s.disconnectFromServer()
 def token(self):return f'{self.stamp}.{self.w.revision}.{self.turn}'
 def state(self,snapshot=False):
  w=self.w
  if w.loading or w.exporting or w.active or self.rev!=w.revision or self.picking or self.comparing or w.compareTerrain or w.compareFill:raise ValueError('busy')
  out=dict(revision=self.token(),seconds=int(self.until-time.monotonic()),channel=w.v['channel'],locked=w.v['locked'],geo=w.v['geo'],selection=self.selected,
   view='free' if w.v['locked'] and w.free and not w.v['geo'] else 'output',
   lighting={k:w.v[k] for k in GLOBAL},lights=w.v['lights'],zones=w.v['zones'],can_undo=bool(self.steps))
  if snapshot:
   if w.view.im is None:raise ValueError('busy')
   buf=QBuffer();buf.open(QIODevice.WriteOnly)
   im=w.view.im.scaled(1400,1400,Qt.KeepAspectRatio,Qt.SmoothTransformation) if max(w.view.im.width(),w.view.im.height())>1400 else w.view.im
   if not im.save(buf,'JPG',94):raise ValueError('预览编码失败')
   out['image']=base64.b64encode(bytes(buf.data())).decode('ascii')
   self.info.setText('本机助手已读取地图预览。你可以随时停止接手。')
  return out
 def handle(self,req):
  if not self.enabled:raise ValueError('接手已关闭')
  op=req['op'];w=self.w
  if op in ('get','preview'):return self.state(op=='preview')
  if req.get('revision')!=self.token():raise ValueError('画面已变化，请重新读取预览')
  if w.loading or w.exporting or self.picking or self.comparing or w.compareTerrain or w.compareFill or w.active or self.rev!=w.revision:raise ValueError('busy')
  if op=='undo':
   if not self.undo():raise ValueError('没有可撤销的接手调整，或参数已经手动修改。')
   return dict(revision=self.token())
  if op!='adjust' or set(req)-{'op','revision','set','lamp','zone','selected','index'}:raise ValueError('不支持此操作')
  if w.v['channel']!=0:raise ValueError('请先切换到完整渲染')
  if w.v['locked'] and w.free and not w.v['geo']:raise ValueError('请先点回到相机，确认最终构图。')
  patch=valid(req.get('set',{}),GLOBAL);names=list(patch)
  if 'lamp' in req:
   ls=copy.deepcopy(w.v['lights']);idx=req.get('index')
   if type(idx)!=int or not 0<=idx<len(ls):raise ValueError('灯号不存在')
   vals=valid(req['lamp'],LIGHT)
   if 'temp' in vals:vals['rgb']=kelvin(vals['temp'])
   ls[idx].update(vals);patch['lights']=ls;names.append('灯光 '+str(idx+1))
  if 'zone' in req or 'selected' in req:
   if 'selected' in req:
    if not self.selected:raise ValueError('未框选区域')
    z=checked_zone(dict(self.selected,ev=req['selected'],soft=.72))
   else:z=checked_zone(req['zone'])
   zs=list(w.v['zones'])
   if len(zs)>=16:raise ValueError('局部调整已达 16 个')
   patch['zones']=zs+[z];self.zid=len(zs);names.append('局部明暗 %+.2f EV'%z['ev'])
  if not patch:raise ValueError('没有指定要调的参数')
  before={k:copy.deepcopy(w.v[k]) for k in patch}
  prior=w.view.im.copy()
  w.lastedit=0;w.edit(patch);w.lastedit=0
  after={k:copy.deepcopy(w.v[k]) for k in patch}
  if before!=after:
   self.steps=(self.steps+[(before,after)])[-40:]
   self.before=prior;self.compare_rev=w.revision;self.compare.setEnabled(True)
  self.revert.setEnabled(bool(self.steps))
  labels={'ridge':'山脊丰厚度','displace':'几何置换强度','realism':'拟真强度','grain_size':'纹理大小','grain_bump':'表面起伏','grain_seed':'随机种子','shadow_fill':'阴影补光','rounding':'山体圆滑','power':'日光强度','ambient':'环境亮度','expo':'曝光','gamma':'伽马','az':'太阳方向','sun':'太阳高度','gloss':'光泽','shadow':'投影','soft':'阴影柔度','ao':'环境遮蔽','env':'环境强度','skyangle':'环境旋转','fog':'薄雾','mix':'贴图强度'}
  self.note('接手已调整   '+ '、'.join(labels.get(k,k) for k in names))
  return dict(revision=self.token())
 def undo(self):
  if not self.steps or self.w.loading or self.w.exporting:return False
  old,new=self.steps[-1]
  if any(self.w.v[k]!=v for k,v in new.items()):
   self.note('这些参数已有手动修改，未覆盖。请按 Ctrl + Z 逐步撤销。');return False
  self.steps.pop();self.w.lastedit=0;self.w.edit(old);self.w.lastedit=0;self.turn+=1
  self.sync();self.note('已撤销上一次接手调整。');return True


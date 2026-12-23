import traceback,threading,concurrent.futures as futures
from widgets import *
from render import Renderer
from optics import MODELS,TIPS,project
from studio import Studio
from assist import Assist
from tiles import cycles
from functools import partial
from datetime import datetime
FILTER='高程数据 (*.tif *.tiff *.asc *.grd *.img *.png *.vrt *.bil *.hgt *.dem *.xyz *.nc);;所有文件 (*)'
AUTO=HOME/'autosave.mapmaker'
PREF=HOME/'options.json'
def logfile():
 with (HOME/'MapMaker.log').open('a',encoding='utf8') as f:f.write(datetime.now().isoformat()+'\n'+traceback.format_exc()+'\n')
def when(ms,fn):
 t=QTimer();t.setSingleShot(True);t.setInterval(ms);t.timeout.connect(fn);return t
def fitname(s):return re.sub(r'[\\/:*?"<>|]','_',s).strip().strip('.')
class SignalBus(QObject):
 done=Signal(str,object,object)
 notify=Signal(str,float)
from pngstream import preview_png,stream_png

class Engine:
 def __init__(self):
  self.r=None;self.d=None;self.stop=threading.Event();self.pause=threading.Event()
 def run(self,kind,args,signal):
  if not self.r:self.r=Renderer()
  if kind=='read':
   p,detail=args
   d=self.r.load(p,[1024,2048,4096][detail])
   self.d=d
   return ({k:v for k,v in d.items() if k not in ('z','mask')},self.r.name)
  if kind=='preview':
   v,view,fast,idnum=args
   w,h=resolution(self.d,v,view)
   free=v.pop('_solo',False)
   pix=self.r.draw(self.d,dict(v,zones=[]) if free else v,w,h,0 if fast else 1)
   mini=None
   if v['locked'] and not fast and not v['geo']:
    u=finalview(v);mw,mh=resolution(self.d,u,340)
    mini=self.r.draw(self.d,u,mw,mh,0)
   return pix,idnum,mini,fast
  if kind=='output':
   v,jobs,ref=args
   done=[];failed=[]
   for i,(source,out) in enumerate(jobs):
    if self.stop.is_set():break
    last=[-1.,0.]
    def tick(f,stage='渲染画面'):
     if self.stop.is_set():raise InterruptedError()
     now=time.monotonic()
     if now-last[1]<.06 and f<.99:return
     last[:]=[max(f,last[0]),now]
     prefix=f'{i+1}/{len(jobs)}   ' if len(jobs)>1 else ''
     signal.emit(prefix+stage,(i+last[0])/len(jobs))
    def redraw(d,u,w,h,quality):
     written=[0.]
     def report(f,stage):
      written[0]=f
      tick(.99*(.75*drawn[0]+.25*f),stage)
     def renderstep(f):
      drawn[0]=f
      tick(.99*(.75*f+.25*written[0]),'分块渲染')
     drawn=[0.]
     with stream_png(out,(w,h),report) as push:
      self.r.draw(d,u,w,h,quality,renderstep,sink=push)
      drawn[0]=1.
    try:
     tick(0)
     if '_frame' in v:
      preview_png(out,v['_frame'],v['_dimensions'],tick)
      done.append(str(out));continue
     if v.get('_redraw'):
      w,h=resolution(self.d,v)
      redraw(self.d,v,w,h,1)
      done.append(str(out));continue
     use=v['cycles'] and v['channel']==0
     lim=min(8192,max([1024,2048,4096][v['detail']],8192 if v['match'] else v['size']))
     d=self.d if source==self.d['path'] and self.d['cap']>=lim else self.r.load(source,lim)
     u=v.copy()
     if ref and d['relief']>0:u['boost']=min(120,max(.01,ref*v['boost']/d['relief']))
     if u['geo'] and not d['crs']:raise ValueError('源数据没有坐标系，不能创建带定位的 GeoTIFF')
     w,h=resolution(d,u)
     if use:
      cycles(d,u,out,self.stop,self.pause,lambda msg,x:signal.emit(msg,(i+x)/len(jobs)),self.r)
      done.append(str(out));continue
     u['lights']=[dict(l,visible=l['render']) for l in u['lights']]
     if not u['geo'] and not u['denoise']:
      redraw(d,u,w,h,2)
      done.append(str(out));continue
     if max(w,h)>8192:raise ValueError('独立 OpenGL 的正射或降噪输出上限为 8192。请用预览导出，或关闭降噪、正射，或选用 Cycles 完整渲染。')
     pix=self.r.draw(d,u,w,h,2,tick)
     tick(.98,"保存图像")
     write_image(out,pix,d,u['geo'],u['denoise'])
     del pix
     done.append(str(out))
    except InterruptedError:break
    except Exception as e:logfile();failed.append(Path(source).name+'  '+str(e))
   self.r.cache=self.d
   return done,failed,self.stop.is_set()
class Main(Studio,QMainWindow):
 def __init__(self,initial=None):
  super().__init__()
  self.setWindowTitle('MapMaker 2.6.3  ·  地形渲染工作室')
  self.setWindowIcon(QIcon(iconimage()))
  self.setAcceptDrops(True)
  self.v=DEFAULT.copy();self.data=None;self.controls={};self.syncing=False;self.active=False;self.revision=0
  self.project=None;self.pending=None;self.loading=False;self.exporting=False;self.waiting=None
  self.history=[];self.redo=[];self.lastedit=0;self.bus=SignalBus();self.engine=Engine()
  self.pool=futures.ThreadPoolExecutor(1,thread_name_prefix='MapMakerGPU')
  self.bus.done.connect(self.result);self.bus.notify.connect(self.progress)
  self.delay=when(225,lambda:self.paint(False))
  self.autotimer=when(700,self.autosave)
  self.relayout=when(200,lambda:self.paint(False))
  try:self.pref=readjson(PREF)
  except Exception:self.pref={}
  self.recent=[s for s in self.pref.get('recent',[]) if Path(s).exists()][:10]
  self.frameRevision=-1;self.savePending=False
  self.compareTerrain=False
  self.compareFill=False
  self.fillRows=[]
  self.ui()
  self.uiScale.setCurrentIndex(max(0,min(4,self.pref.get('scale',1 if self.screen().availableGeometry().width()>=1500 else 0))))
  self.scaleui()
  self.apply(DEFAULT,False)
  self.setMinimumSize(900,560)
  self.resize(1500,935)
  self.keys=[]
  for shortcut,fn in [('Ctrl+O',self.openDem),('Ctrl+S',self.save),('Ctrl+Shift+S',lambda:self.save(True)),('Ctrl+E',self.export),('Ctrl+P',self.presetSave),('Ctrl+Z',self.undo),('Ctrl+Y',self.redoEdit),('F11',self.focusView),('F',self.fit),('Ctrl+0',self.north),('Esc',self.cancel)]:
   key=QShortcut(QKeySequence(shortcut),self);key.activated.connect(fn);self.keys.append(key)
  for shortcut,d in [('Ctrl+-',-1),('Ctrl+=',1)]:
   key=QShortcut(QKeySequence(shortcut),self);key.activated.connect(lambda step=d:self.uiScale.setCurrentIndex(min(4,max(0,self.uiScale.currentIndex()+step))));self.keys.append(key)
  QTimer.singleShot(0,lambda:self.start(initial))
 def start(self,initial):
  if initial and Path(initial).is_file():self.openAny(initial);return
  if AUTO.exists():
   try:
    j=readjson(AUTO)
    if Path(j['dem']).is_file():self.load(j['dem'],j['settings']);return
   except Exception:logfile()
  self.demo()
 def demo(self):
  self.load(str(ASSET/'Demo.tif'),dict(DEFAULT,yaw=326.,pitch=48.,zoom=.79,ratio=1,boost=2.25,py=.01,style=0))
 def ui(self):
  root,l=box(gap=0);self.setCentralWidget(root)
  topbar,row=box(True,11,9);topbar.setObjectName('head')
  self.logo=label('');row.addWidget(self.logo);row.addWidget(label('MapMaker 2.6.3','brand'));row.addSpacing(6)
  row.addWidget(btn('打开 DEM',self.openDem,'soft','Ctrl + O'))
  row.addWidget(btn('打开工程',self.openProj,'plain'))
  row.addWidget(btn('保存工程',self.save,'plain','Ctrl + S 保存，Ctrl + Shift + S 另存为'))
  self.quick=btn('存为预设',self.presetSave,'plain','保留当前视角、缩放与光照   Ctrl + P')
  row.addWidget(self.quick)
  row.addStretch()
  l.addWidget(topbar)
  self.assist=Assist(self,row,l)
  self.uiScale=Combo();self.uiScale.addItems(['界面 100%','界面 125%','界面 150%','界面 175%','界面 200%'])
  self.uiScale.currentIndexChanged.connect(self.scaleui)
  row.addWidget(self.uiScale)
  row.addWidget(btn('批量',self.batch))
  self.exportBtn=btn('导出预览',self.export,'primary','Ctrl + E');row.addWidget(self.exportBtn)
  self.split=QSplitter(Qt.Horizontal);self.split.setHandleWidth(4);self.split.setChildrenCollapsible(False);l.addWidget(self.split,1)
  self.left=QScrollArea();self.left.setWidgetResizable(True)
  body,b=box(False,14,8);body.setObjectName('side');self.left.setWidget(body)
  self.split.addWidget(self.left)
  b.addWidget(label('高程数据','section'))
  self.file=label('载入中…','title');self.file.setWordWrap(True);self.file.setMinimumWidth(50);self.file.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);b.addWidget(self.file)
  self.stat=label('','sub');self.stat.setWordWrap(True);b.addWidget(self.stat)
  self.files=Combo();self.files.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.files.setMinimumContentsLength(6)
  self.updateRecent();self.files.activated.connect(self.pickRecent);b.addWidget(self.files)
  b.addWidget(btn('载入合成山地示例',self.demo,'plain'))
  b.addWidget(label('地形风格','section'))
  self.looks=QListWidget();self.looks.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
  for n,co in zip(BUILTIN,['#6ab98c','#dde2e8','#568e8a','#c3916f','#7fabc9']):
   pix=QPixmap(15,15);pix.fill(QColor(co));self.looks.addItem(QListWidgetItem(QIcon(pix),n))
  self.looks.itemClicked.connect(lambda i:self.look(i.text()));b.addWidget(self.looks)
  b.addWidget(label('我的预设','section'))
  self.adapt=Combo();self.adapt.addItems(['精确复刻','跨地图适配']);self.adapt.setToolTip('精确复刻恢复原镜头与贴图。跨地图适配保留当前贴图，并按相对地形高差换算夸张倍数。');b.addWidget(self.adapt)
  self.presets=QListWidget();self.presets.itemDoubleClicked.connect(lambda i:self.presetLoad());self.refreshPresets();b.addWidget(self.presets,1)
  pair,pl=box(True);pl.addWidget(btn('保存',self.presetSave,'soft','Ctrl + P'));pl.addWidget(btn('应用',self.presetLoad));b.addWidget(pair)
  b.addWidget(btn('导入预设 / Aerialod',self.importPreset,'plain'))
  b.addWidget(btn('打开预设目录',lambda:os.startfile(str(PRE)),'plain'))
  center,cl=box(gap=0);self.split.addWidget(center)
  strip,sl=box(True,7,4);strip.setObjectName('strip')
  sl.addWidget(btn('左栏',lambda:self.toggle(self.left),'plain','显示或隐藏左栏'))
  sl.addStretch()
  for name,fn in [('俯视',self.north),('斜视',self.oblique),('适配',self.fit)]:
   sl.addWidget(btn(name,fn,'plain'))
  self.lockbtn=btn('锁定相机',self.lockCam,'soft');sl.addWidget(self.lockbtn)
  self.switchbtn=btn('回到相机',self.switchCam,'plain');sl.addWidget(self.switchbtn)
  sl.addStretch()
  sl.addWidget(btn('右栏',lambda:self.toggle(self.right),'plain','显示或隐藏右栏'))
  cl.addWidget(strip)
  self.view=View();cl.addWidget(self.view,1)
  self.view.changed.connect(self.edit);self.view.resized.connect(self.relayout.start)
  self.guide=label('','sub');self.guide.setAlignment(Qt.AlignCenter);self.guide.setContentsMargins(1,8,1,8)
  self.guide.setMinimumWidth(0);self.guide.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);cl.addWidget(self.guide)
  self.right=QTabWidget();self.right.setObjectName('side');self.split.addWidget(self.right)
  self.right.tabBar().setExpanding(True)
  self.split.setStretchFactor(0,0);self.split.setStretchFactor(1,1);self.split.setStretchFactor(2,0)
  self.section('地形')
  self.heading('表面材质')
  self.choice('style',list(BUILTIN))
  self.add('boost','高程夸张',.01,120,2,' ×')
  self.heading('DEM 细分 · 网格长边')
  self.choice('subdiv',['1  ·  256','2  ·  512','3  ·  1024','4  ·  1536','5  ·  2048'])
  self.add('ridge','山脊丰厚度',0,100,1,' %')
  self.note('抬高窄山脊两侧的山肩，减轻刀刃感。建议先试 40–60%。')
  self.add('rounding','山体圆滑',0,100,1,' %')
  self.controls['rounding'].num.setSingleStep(.1)
  self.controls['rounding'].setToolTip('柔化网格上的小棱角。细分越密，作用范围越小。原始 DEM 保持不变。')
  shapeRow,shapeLayout=box(True)
  self.rawBtn=QPushButton('按住看原貌')
  self.rawBtn.setCursor(Qt.PointingHandCursor)
  self.rawBtn.pressed.connect(lambda:self.compareShape(True))
  self.rawBtn.released.connect(lambda:self.compareShape(False))
  self.resetShape=btn('归零',lambda:self.edit({'rounding':0.,'ridge':0.}))
  shapeLayout.addWidget(self.rawBtn,2);shapeLayout.addWidget(self.resetShape,1);self.c.addWidget(shapeRow)
  self.note('可从 15–25% 试起。细分越密，圆滑范围越小。数值过高会削弱窄山脊。')
  self.add('pivot','旋转基准',0,1,2)
  self.add('gloss','光泽',0,1,2)
  self.heading('模型拟真 · 纹理与几何')
  self.add('realism','拟真强度',0,100,1,' %')
  self.add('grain_size','纹理大小',20,400,0,' %')
  self.add('grain_bump','表面起伏',0,100,0,' %')
  self.add('displace','几何置换强度',0,100,1,' %')
  self.controls['displace'].setToolTip('按岩纹抬高或压低网格顶点。关闭拟真时暂停置换并记住数值。')
  self.add('grain_seed','随机种子',1,9999,0)
  self.natureBtn=btn('开启拟真',self.toggleNatural,'soft')
  self.shuffleBtn=btn('换一组纹理',self.shuffleNatural)
  naturalRow,nl=box(True);nl.addWidget(self.natureBtn,1);nl.addWidget(self.shuffleBtn,1);self.c.addWidget(naturalRow)
  self.note('表面起伏调受光，几何置换改变模型轮廓。建议细分 4–5 档，置换先试 35%。关闭拟真会暂停置换。')
  self.heading('地形贴图')
  self.texture=label('未加载 RGB 影像','sub');self.texture.setWordWrap(True);self.c.addWidget(self.texture)
  self.pair('载入影像',lambda:self.asset('texture'),'移除',lambda:self.edit({'texture':''}))
  self.add('mix','贴图强度',0,1)
  self.note('带坐标的影像会按 DEM 配准。普通图片按整幅范围贴合。')
  self.heading('预览精度')
  self.choice('detail',['快速 · 1024','均衡 · 2048','精细 · 4096'])
  self.note('长边像素上限。预览导出沿用此网格。独立渲染按目标尺寸读取高程。')
  self.c.addStretch()
  self.section('光照')
  self.mountFill()
  self.assist.mount()
  self.heading('太阳与阴影')
  for p in [('az','方位角',0,360,1,'°'),('sun','高度角',1,90,1,'°'),('power','日光强度',0,4),('shadow','投影强度',0,1),('soft','阴影柔度',0,1),('ambient','环境亮度',0,2),('ao','环境遮蔽',0,4),('bounces','漫反射近似',0,6,0,' 次')]:self.add(*p)
  self.heading('环境贴图')
  self.hdr=label('未加载 HDR','sub');self.hdr.setWordWrap(True);self.c.addWidget(self.hdr)
  self.pair('加载 HDR',lambda:self.asset('hdr'),'移除',lambda:self.edit({'hdr':''}))
  self.add('env','环境强度',0,3)
  self.add('skyangle','环境旋转',0,360,1,'°')
  self.heading('色调')
  self.add('expo','曝光倍率',.05,4)
  self.add('gamma','伽马',.5,4)
  self.add('fog','薄雾',0,1)
  self.c.addStretch()
  self.section('相机')
  self.heading('投影方式')
  self.choice('proj',list(MODELS))
  self.camNote=label('','sub');self.camNote.setWordWrap(True);self.c.addWidget(self.camNote)
  self.add('focal','等效焦距',12,200,1,' mm')
  self.add('fish_angle','鱼眼视角',40,165,1,'°')
  self.controls['fish_angle'].setToolTip('以 1 倍缩放下的垂直视角为准。增大角度会拉近镜头并增强弯曲。')
  self.lensRow,lenses=box(True)
  for title,angle in [('轻微',65.),('标准',105.),('强烈',145.)]:
   lenses.addWidget(btn(title,partial(self.edit,{'fish_angle':angle})),1)
  self.c.addWidget(self.lensRow)
  self.renderLens=label('','info');self.renderLens.setWordWrap(True);self.c.addWidget(self.renderLens)
  self.setRenderCam=btn('将当前自由视角设为渲染相机',self.alignCam,'soft')
  self.c.addWidget(self.setRenderCam)
  self.note('按 0 切换自由查看和锁定相机。Ctrl + Alt + 0 更新出图镜头。')
  self.heading('镜头与构图')
  for p in [('yaw','水平旋转',0,360,1,'°'),('pitch','俯仰角',2,90,1,'°'),('roll','翻滚角',-180,180,1,'°'),('zoom','画面缩放',.05,25,3,' ×'),('px','水平平移',-20,20,3),('py','垂直平移',-20,20,3)]:self.add(*p)
  self.pair('正北俯视',self.north,'适配画面',self.fit)
  self.c.addWidget(btn('保存完整相机预设',self.presetSave,'soft'))
  self.note('预设保留镜头、画幅、材质、光照、贴图路径与输出设置。平移以整个画幅的宽高为单位。')
  self.c.addStretch()
  self.section('输出')
  self.heading('单张导出方式')
  self.choice('exportmode',['预览原样 · 按输出尺寸','预览原样 · 原始像素','预览高清重绘 · OpenGL','独立渲染 · 使用下方引擎'])
  self.saveHint=label('','hint');self.saveHint.setWordWrap(True);self.c.addWidget(self.saveHint)
  self.singleBtn=btn('导出预览',self.export,'primary','Ctrl + E');self.c.addWidget(self.singleBtn)
  self.heading('独立渲染与批量引擎')
  self.choice('cycles',['OpenGL · 快速','Cycles · 优先 OptiX'])
  self.add('spp','路径采样',1,1024,0)
  self.choice('tile',['自动分块 · 显存估算','256 px','512 px','1024 px','2048 px','4096 px'])
  self.add('overlap','重叠裁边',0,256,0)
  self.check('clearcache','成功后清理分块')
  self.note('Cycles 用于完整渲染。光影通道走 OpenGL。中断后以相同设置重新导出即可续渲。')
  self.heading('导出内容')
  self.choice('channel',['完整渲染','灰度晕渲','投影遮罩','环境遮蔽 AO','归一化高程'])
  self.check('geo','正射 GeoTIFF')
  self.note('正射模式自动按源范围和坐标系输出北向俯视图，关闭后恢复原镜头。')
  self.check('transparent','透明背景 PNG')
  self.heading('画幅与精度')
  self.choice('ratio',['跟随 DEM','1 : 1','3 : 2','16 : 9','4 : 5','2 : 3','4 : 3'])
  self.check('match','跟随 DEM 像素尺寸（原画幅）')
  self.add('size','长边像素',256,65536,0)
  self.outLabel=label('','info');self.c.addWidget(self.outLabel)
  self.choice('samples',['1 次采样 · 快速','2 次采样 · 均衡','4 次采样 · 精细','8 次采样 · 高质量'])
  self.check('denoise','降噪 · Cycles AI / 快速平滑')
  self.c.addWidget(btn('导出单张  ·  Ctrl + E',self.export,'primary'))
  self.c.addWidget(btn('批量独立渲染…',self.batch))
  self.note('批量与正射 GeoTIFF 走独立渲染。采样、降噪和灯光的渲染开关只影响独立渲染。')
  self.c.addStretch()
  self.studio()
  self.right.currentChanged.connect(lambda *_:self.view.update())
  foot,fl=box(True,8,9);foot.setObjectName('foot')
  self.pausebtn=btn('暂停',self.pauseJob);fl.addWidget(self.pausebtn);self.pausebtn.hide()
  self.status=label('准备图形引擎…','sub');self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
  fl.addWidget(self.status,1)
  self.bar=QProgressBar();self.bar.setTextVisible(False);self.bar.setFixedWidth(140);fl.addWidget(self.bar);self.bar.hide()
  self.panel=QFrame(self.view);self.panel.setObjectName('exportPanel');self.panel.hide()
  self.panel.setStyleSheet('QFrame#exportPanel{background:#19252b;border:1px solid #41545b;border-radius:10px;} QProgressBar#exportMeter{min-height:12px;max-height:12px;background:#35454c;border-radius:6px;} QProgressBar#exportMeter::chunk{background:#89e1c7;border-radius:6px;}')
  layout=QVBoxLayout(self.panel);layout.setContentsMargins(18,14,18,14);layout.setSpacing(10)
  line=QHBoxLayout()
  self.stage=label('','title');self.stage.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
  self.percent=label('0%','section')
  line.addWidget(self.stage,1);line.addWidget(self.percent);layout.addLayout(line)
  self.meter=QProgressBar();self.meter.setObjectName('exportMeter');self.meter.setRange(0,1000);self.meter.setTextVisible(False)
  layout.addWidget(self.meter)
  line=QHBoxLayout()
  self.elapsed=label('','sub');self.elapsed.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
  line.addWidget(self.elapsed,1);line.addWidget(btn('取消导出',self.cancel,'plain'));layout.addLayout(line)
  self.clock=QTimer(self);self.clock.setInterval(500);self.clock.timeout.connect(self.updateClock)
  self.view.resized.connect(self.placeMeter)
  self.stopbtn=btn('取消',self.cancel);fl.addWidget(self.stopbtn);self.stopbtn.hide()
  self.gpu=label('','hint');fl.addWidget(self.gpu)
  fl.addWidget(btn('操作说明',self.help,'plain'));l.addWidget(foot)
 def mountFill(self):
  self.heading('山体暗部')
  level=Control('阴影补光',0,100,1,' %')
  level.num.setSingleStep(.1)
  level.edited.connect(lambda val:self.edit({'shadow_fill':val}))
  self.c.addWidget(level)
  group,row=box(True)
  raw=QPushButton('按住看原光照')
  raw.setCursor(Qt.PointingHandCursor)
  raw.pressed.connect(lambda:self.showOriginalFill(True))
  raw.released.connect(lambda:self.showOriginalFill(False))
  reset=btn('归零',self.resetFill)
  row.addWidget(raw,2);row.addWidget(reset,1);self.c.addWidget(group)
  hint=label('','sub');hint.setWordWrap(True);self.c.addWidget(hint)
  self.fillRows.append((level,raw,reset,hint))
 def resetFill(self):
  self.lastedit=0
  self.edit({'shadow_fill':0.})
 def showOriginalFill(self,on):
  if self.compareFill==on:return
  self.compareFill=on
  self.delay.stop()
  self.revision+=1
  self.paint(False)
 def section(self,name):
  page,self.c=box(False,15,10)
  sc=QScrollArea();sc.setWidgetResizable(True);sc.setWidget(page)
  self.right.addTab(sc,name)
 def heading(self,s):self.c.addWidget(label(s,'section'))
 def note(self,s):
  z=label(s,'sub');z.setWordWrap(True);self.c.addWidget(z)
 def pair(self,n1,f1,n2,f2):
  w,l=box(True);l.addWidget(btn(n1,f1),1);l.addWidget(btn(n2,f2),1);self.c.addWidget(w)
 def add(self,k,*a):
  c=Control(*a);self.controls[k]=c;c.edited.connect(lambda val:self.edit({k:val}));self.c.addWidget(c)
 def choice(self,k,a):
  c=Combo();c.addItems(a);self.controls[k]=c;c.activated.connect(lambda val:self.edit({k:val}));self.c.addWidget(c)
 def check(self,k,s):
  c=QCheckBox(s);self.controls[k]=c;c.clicked.connect(lambda val:self.edit({k:val}));self.c.addWidget(c)
 def scaleui(self,*args):
  q=1+self.uiScale.currentIndex()*.25;self.scale=q
  self.quick.setVisible(self.screen().availableGeometry().width()>1150*q)
  self.assist.level.scale(q);self.assist.edge.scale(q)
  for level,*_ in self.fillRows:level.scale(q)
  self.setStyleSheet(style(q))
  self.logo.setPixmap(iconimage().scaled(int(32*q),int(32*q),Qt.KeepAspectRatio,Qt.SmoothTransformation))
  for c in self.lcontrols.values():c.scale(q)
  for c in self.controls.values():
   if isinstance(c,Control):c.scale(q)
  self.looks.setFixedHeight(int(170*q))
  self.presets.setMinimumHeight(int(88*q))
  self.left.setMinimumWidth(int(198*q));self.right.setMinimumWidth(int(297*q))
  self.split.setSizes([int(233*q),max(200,self.width()-int(567*q)),int(334*q)])
  self.pref['scale']=self.uiScale.currentIndex()
  self.writePrefs()
 def toggle(self,w):w.setVisible(not w.isVisible())
 def focusView(self):
  show=self.left.isHidden() and self.right.isHidden()
  self.left.setVisible(show);self.right.setVisible(show)
 def help(self):
  QMessageBox.information(self,'MapMaker  ·  快捷操作','左键拖动旋转，右键或 Shift + 左键平移，滚轮围绕指针缩放。双击恢复居中。\n\nCtrl + O  打开高程数据      Ctrl + S  保存工程\nCtrl + P  保存完整预设      Ctrl + E  导出\nCtrl + Z / Y  撤销 / 重做     F  适配画面\nF11  收放两侧栏                Esc  取消导出\n\n左栏切换精确复刻与跨地图适配，双击预设即可应用。右侧「输出」可切换正射 GeoTIFF。拖动面板分隔线可调整宽度。\n\n工程引用源文件。自动恢复和个人预设保存在：\n'+str(HOME))
 def writePrefs(self):
  self.pref['recent']=self.recent
  try:savejson(PREF,self.pref)
  except OSError:pass
 def updateRecent(self):
  self.files.clear();self.files.addItem('最近打开…')
  for p in self.recent:self.files.addItem(Path(p).name,p)
 def pickRecent(self,i):
  if i:self.openAny(self.files.itemData(i))
  self.files.setCurrentIndex(0)
 def look(self,n):
  self.edit({**{k:DEFAULT[k] for k in ('style','power','ambient','ao','gloss','sun','az','shadow','soft','expo','gamma','fog')},**BUILTIN[n]})
 def apply(self,raw,paint=True):
  v=cleaned(raw);self.syncing=True
  try:
   for k,c in self.controls.items():
    if isinstance(c,Control):v[k]=c.put(v[k])
    elif isinstance(c,Combo):
     v[k]=min(c.count()-1,max(0,v[k]));c.setCurrentIndex(v[k])
    else:c.setChecked(v[k])
   for key in ('texture','hdr'):
    if v[key] and not Path(v[key]).is_file():v[key]=''
   self.v=v
   if v['locked'] and not all(k in v['camera'] for k in CAM):v['locked']=False
   self.view.v=v
   self.looks.setCurrentRow(v['style'])
   self.texture.setText(Path(v['texture']).name if v['texture'] else '未加载 RGB 影像')
   self.hdr.setText(Path(v['hdr']).name if v['hdr'] else '未加载 HDR')
   self.controls['mix'].setEnabled(bool(v['texture']))
   for k in ('env','skyangle'):self.controls[k].setEnabled(bool(v['hdr']))
   for k in ('proj','yaw','pitch','roll','zoom','px','py','ratio','transparent'):self.controls[k].setEnabled(not v['geo'])
   view=self.displaying()
   model=view['proj']
   editable=not v['geo'] and self.free
   self.controls['pivot'].setEnabled(editable)
   if not self.free:
    for k in CAM:
     c=self.controls[k]
     if isinstance(c,Control):c.put(view[k])
     else:c.setCurrentIndex(view[k])
   fish=model>=2
   self.controls['focal'].setVisible(not fish)
   self.controls['focal'].setEnabled(model==1 and editable)
   self.controls['fish_angle'].setVisible(fish)
   self.controls['fish_angle'].setEnabled(fish and editable)
   self.lensRow.setVisible(fish);self.lensRow.setEnabled(editable)
   self.setRenderCam.setEnabled(editable)
   fov=math.degrees(2*math.atan(18/max(.01,view['focal'])))
   tip=f'全画幅等效视场角  {fov:.1f}°' if model==1 else TIPS[model]
   self.camNote.setText('正射 GeoTIFF 固定为俯视，关闭后可调镜头。' if v['geo'] else tip)
   render=finalview(v) if v['geo'] or v['exportmode']==3 else view
   lens=MODELS[render['proj']]+(f"  {render['fish_angle']:g}°" if render['proj']>=2 else '')
   self.renderLens.setText('出图 · 正射 GeoTIFF' if v['geo'] else ('当前画面 · ' if v['exportmode']!=3 else '锁定出图 · ' if v['locked'] else '出图 · ')+lens)
   self.guide.setText('正射输出   /   正北朝上，完整源范围' if v['geo'] else f'左键旋转    右键平移    滚轮缩放     ·     {v["zoom"]*100:.1f}%')
   if self.data:
    w,h=resolution(self.data,v);self.outLabel.setText(f'{w:,} × {h:,} px    '+('GeoTIFF' if v['geo'] else 'PNG'))
   self.controls['ridge'].setEnabled(v['channel']!=4)
   self.rawBtn.setEnabled((v['rounding']>0 or v['ridge']>0 or (v['realism']>0 and v['displace']>0)) and v['channel']!=4)
   self.resetShape.setEnabled(v['rounding']>0 or v['ridge']>0)
   full=v['channel']==0
   self.natureBtn.setText(('关闭拟真' if v['realism']>0 else '开启拟真') if full else '仅完整渲染')
   self.natureBtn.setEnabled(full);self.shuffleBtn.setEnabled(full)
   for k in ('displace','realism','grain_size','grain_bump','grain_seed'):self.controls[k].setEnabled(full)
   for level,raw,reset,hint in self.fillRows:
    level.put(v['shadow_fill']);level.setEnabled(full)
    raw.setEnabled(full and v['shadow_fill']>0)
    reset.setEnabled(full and v['shadow_fill']>0)
    hint.setText('自动提亮背光坡和暗谷，保留亮面。建议从 30% 试起。' if full else '切到「输出 → 完整渲染」后可调节阴影补光。')
   self.syncStudio()
   self.syncOutput()
   self.assist.sync()
  finally:self.syncing=False
  if paint:
   self.revision+=1;self.paint(True);self.delay.start();self.autotimer.start()
 def edit(self,updates):
  if self.syncing or self.loading:return
  if not self.free and not ('locked' in updates or 'camera' in updates) and any(k in updates for k in CAM):self.free=True
  if updates.get('displace',0)>0 and not self.v['realism'] and 'realism' not in updates:
   updates=dict(updates,realism=getattr(self,'previousStrength',55.))
  v={**self.v,**updates}
  if v==self.v:return
  t=time.monotonic()
  if t-self.lastedit>.45 or len(updates)>2:
   self.history=(self.history+[self.v.copy()])[-60:]
  self.lastedit=t;self.redo.clear()
  if self.exporting and v['detail']!=self.v['detail']:
   self.controls['detail'].setCurrentIndex(self.v['detail']);self.status.setText('导出完成后可更改预览精度')
  elif v['detail']!=self.v['detail'] and self.data:self.load(self.data['path'],v,self.project,keep=True)
  else:self.apply(v)
 def recall(self,v):
  if self.data and v['detail']!=self.v['detail']:self.load(self.data['path'],v,self.project,keep=True)
  else:self.apply(v)
 def undo(self):
  if self.history and not self.loading:
   self.redo.append(self.v.copy());self.recall(self.history.pop());self.lastedit=0
 def redoEdit(self):
  if self.redo and not self.loading:
   self.history.append(self.v.copy());self.recall(self.redo.pop())
 def north(self):self.edit(dict(top(self.v),geo=False,ratio=0))
 def oblique(self):self.edit(dict(geo=False,proj=0,yaw=325,pitch=43,roll=0,zoom=.78,px=0,py=.05,ratio=1))
 def fit(self):
  if self.v['geo']:return
  if not self.data:return
  v=self.v
  a=self.data['aspect'];sx=min(a,1);sy=min(1/a,1)
  w,h=resolution(self.data,v);aspect=w/h
  ang,p,roll=map(math.radians,[v['yaw'],v['pitch'],v['roll']])
  eye=np.array([math.sin(ang)*math.cos(p),-math.cos(ang)*math.cos(p),math.sin(p)])
  r=np.array([math.cos(ang),math.sin(ang),0]);u=np.cross(eye,r)
  height=max(sy,sx/aspect)
  pts=np.array([(x,y,(z-v['pivot'])*self.data['relief']*v['boost']) for x in (-sx/2,sx/2) for y in (-sy/2,sy/2) for z in (0,1)])
  xy=np.stack((pts@(r*math.cos(roll)+u*math.sin(roll))/aspect,pts@(u*math.cos(roll)-r*math.sin(roll))),axis=1)/height
  if v['proj']==1:xy=xy*v['focal']/50/np.maximum(.05,1-(pts@eye)*.72/height)[:,None]
  elif v['proj']>=2:
   # A curved outline can be widest halfway along an edge.
   t=np.linspace(0.,1.,129)[:,None]
   pts=np.concatenate([pts[i]*(1-t)+pts[i^bit]*t for bit in (1,2,4) for i in range(8) if not i&bit])
   x=pts@(r*math.cos(roll)+u*math.sin(roll));y=pts@(u*math.cos(roll)-r*math.sin(roll))
   xy=np.stack((x/aspect,y),axis=1)*project(dict(v,zoom=1.),height,np.hypot(x,y),pts@eye)[:,None]
  mi,ma=xy.min(0),xy.max(0);z=1/max(ma-mi);ctr=(mi+ma)/2*z
  self.edit(dict(zoom=z,px=-ctr[0],py=ctr[1]))
 def submit(self,kind,args):
  f=self.pool.submit(self.engine.run,kind,args,self.bus.notify)
  def finish(ft):
   try:x=ft.result()
   except Exception as e:
    logfile();self.bus.done.emit(kind,None,str(e) or type(e).__name__)
   else:self.bus.done.emit(kind,x,None)
  f.add_done_callback(finish)
 def toggleNatural(self):
  a=self.v['realism']
  if a>0:self.previousStrength=a
  self.lastedit=0
  self.edit({'realism':0. if a>0 else getattr(self,'previousStrength',55.)})
 def shuffleNatural(self):
  import random
  seed=1+(self.v['grain_seed']-1+random.randint(1,9998))%9999
  self.lastedit=0
  self.edit(dict(grain_seed=seed,realism=self.v['realism'] or getattr(self,'previousStrength',55.)))
 def compareShape(self,on):
  if self.compareTerrain==on:return
  self.compareTerrain=on
  self.delay.stop()
  self.revision+=1
  self.paint(False)
 def paint(self,fast=False):
  if not self.data or self.loading or self.exporting:return
  if self.active:self.waiting=fast;return
  self.waiting=None
  self.active=True
  w,h=resolution(self.data,self.displaying(),1000)
  vw,vh=self.view.width()-40,self.view.height()-40
  cap=900 if fast else 2100
  n=min(cap,max(280,round(1000*min(vw/w,vh/h)*self.devicePixelRatio())))
  u=self.displaying().copy()
  if self.compareTerrain:u.update(rounding=0.,ridge=0.,displace=0.)
  if self.compareFill:u['shadow_fill']=0.
  self.submit('preview',(dict(u,_solo=self.v['locked'] and self.free and not self.v['geo']),n,fast,self.revision))
 def placeMeter(self):
  width=max(1,min(round(480*getattr(self,'scale',1)),self.view.width()-20))
  height=self.panel.sizeHint().height()
  self.panel.setGeometry((self.view.width()-width)//2,max(0,self.view.height()-height-26),width,height)
 def updateClock(self):
  seconds=int(time.monotonic()-self.started)
  self.elapsed.setText(f'{self.exportSize}   ·   已用 {seconds//60:02d}:{seconds%60:02d}')
 def progress(self,s,x):
  if self.exporting and not self.engine.stop.is_set():
   value=min(999,max(self.meter.value(),int(x*1000)))
   self.meter.setValue(value);self.percent.setText(f'{value/10:.1f}%')
   self.stage.setText(s);self.stage.setToolTip(s)
   self.status.setText('正在导出   '+s+'   '+self.percent.text())
   self.bar.setValue(value//10)
 def result(self,kind,data,err):
  if kind=='preview':
   self.active=False
   if err:
    self.waiting=None;self.delay.stop()
    self.status.setText('渲染失败  ·  '+err);self.status.setToolTip(err)
    if (self.v['texture'] or self.v['hdr']) and not self.loading:
     self.apply(dict(self.v,texture='',hdr=''))
     self.warn('贴图读取失败，已恢复基础材质。\n'+err)
   elif not self.loading:
    pix,rev,mini,fast=data
    if not fast and rev==self.revision:self.assist.rev=rev
    if mini is not None:
     h,w=mini.shape[:2];self.mini=QImage(mini.data,w,h,4*w,QImage.Format_RGBA8888).copy()
    if rev==self.revision or self.waiting is not None:
     self.view.setimage(pix)
     self.frameRevision=-1 if fast else rev
     self.syncOutput()
   if err or self.loading:self.savePending=False
   if self.savePending and self.waiting is None and self.frameRevision==self.revision:
    self.savePending=False
    QTimer.singleShot(0,self.export)
   if self.waiting is not None:self.paint(self.waiting)
  elif kind=='read':
   p,v,project,keep=self.pending
   self.pending=None;self.loading=False;self.view.busy='';self.view.update()
   self.bar.hide();self.right.setEnabled(True);self.left.setEnabled(True)
   if err:
    self.status.setText('打开失败');self.warn('无法打开高程文件，已保留原画面。\n'+str(p)+'\n\n'+err);return
   d,gpu=data;self.data=d;self.project=project
   self.gpu.setText(gpu)
   if not keep:self.history.clear();self.redo.clear()
   demo=Path(p).name=='Demo.tif'
   self.file.setText('合成山地 · 示例' if demo else Path(p).stem);self.file.setToolTip(str(p))
   crs=d['crs'].to_string() if d['crs'] else '无地理坐标'
   self.stat.setText(f'{d["W"]:,} × {d["H"]:,} px\n{d["lo"]:,.1f} – {d["hi"]:,.1f}\n'+(crs if len(crs)<24 else '自定义坐标系')+f'\n无效像元  {d["invalid"]:.2f}%')
   if not demo:
    self.recent=([p]+[i for i in self.recent if i!=p])[:10];self.updateRecent();self.writePrefs()
   self.status.setText(f'已就绪   ·   预览网格 {d["w"]:,} × {d["h"]:,}   ·   高程范围按预览抽样')
   self.setWindowTitle('MapMaker 2.6.3   /   '+(Path(project).stem if project else self.file.text()))
   self.apply(v)
  else:
   self.clock.stop()
   if not err and not data[1] and not data[2]:
    self.meter.setValue(1000);self.percent.setText('100%');self.stage.setText('导出完成');self.panel.repaint()
   self.panel.hide()
   self.exporting=False;self.bar.hide();self.stopbtn.hide();self.pausebtn.hide();self.paint()
   if err:self.warn(err);return
   done,failed,stopped=data
   text=('已取消' if stopped else '导出完成')+f'   ·   {len(done)} 幅成功，{len(failed)} 幅失败'
   self.status.setText(text)
   if failed:self.warn(text+'\n\n'+'\n'.join(failed[:6]))
   elif done:
    dlg=QMessageBox(self);dlg.setWindowTitle('MapMaker');dlg.setText(text);dlg.setInformativeText(str(done[0] if len(done)==1 else Path(done[0]).parent))
    b=dlg.addButton('打开文件夹',QMessageBox.ActionRole);dlg.addButton('完成',QMessageBox.AcceptRole)
    dlg.exec()
    if dlg.clickedButton() is b:os.startfile(str(Path(done[0]).parent))
 def warn(self,s):QMessageBox.warning(self,'MapMaker',str(s)[:1300])
 def load(self,p,v=None,project=None,keep=False):
  if self.loading or self.exporting:return
  if not keep:self.assist.stop();self.assist.clearSelection()
  p=str(Path(p).resolve())
  if not Path(p).is_file():self.warn('找不到数据文件\n'+p);return
  if v is None:
   v=dict(self.v,texture='',zones=[])
   if self.data and Path(self.data['path']).name=='Demo.tif':v=dict(top(v),ratio=0)
  v=cleaned(v);v['detail']=max(0,min(2,v['detail']))
  self.loading=True;self.waiting=None;self.view.busy='正在读取高程网格…';self.view.update()
  self.left.setEnabled(False);self.right.setEnabled(False)
  self.pending=p,v,project,keep;self.bar.setRange(0,0);self.bar.show()
  self.status.setText('读取   /   '+Path(p).name)
  self.submit('read',(p,v['detail']))
 def openAny(self,p):
  ext=Path(p).suffix.lower()
  if ext=='.mapmaker':
   try:
    j=readjson(p)
    dem=j['dem']
    if not Path(dem).is_file():
     dem=QFileDialog.getOpenFileName(self,'重新定位原始 DEM',str(Path(p).parent),FILTER)[0]
     if not dem:return
    self.load(dem,j['settings'],p)
   except Exception as e:self.warn(e)
  elif ext in ('.json','.txt','.mmpreset'):self.importPreset(p)
  elif ext=='.hdr':self.edit({'hdr':p})
  else:self.load(p)
 def openDem(self):
  p=QFileDialog.getOpenFileName(self,'选择高程文件',self.folder(),FILTER)[0]
  if p:self.load(p)
 def folder(self):
  return str(Path(self.recent[0]).parent if self.recent else Path.home())
 def openProj(self):
  p=QFileDialog.getOpenFileName(self,'打开 MapMaker 工程',str(HOME),'MapMaker (*.mapmaker)')[0]
  if p:self.openAny(p)
 def asset(self,k):
  p=QFileDialog.getOpenFileName(self,'打开贴图',self.folder(),'RGB 贴图 (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)' if k=='texture' else 'Radiance (*.hdr)')[0]
  if p:self.edit({k:p})
 def dragEnterEvent(self,e):
  if e.mimeData().hasUrls():e.acceptProposedAction()
 def dropEvent(self,e):
  if e.mimeData().hasUrls():
   p=e.mimeData().urls()[0].toLocalFile()
   if p:self.openAny(p)
 def document(self):
  return dict(format='MapMaker',version=1,dem=self.data['path'],relief=self.data['relief'],settings=simple(self.v))
 def autosave(self):
  if self.data and not self.loading:
   try:savejson(AUTO,self.document())
   except Exception:logfile()
 def save(self,force=False):
  if not self.data or self.loading:return
  p=self.project
  if not p or force:
   p=QFileDialog.getSaveFileName(self,'保存工程',str(HOME/(Path(self.data['path']).stem+'.mapmaker')),'MapMaker (*.mapmaker)')[0]
  if p:
   try:
    if not p.lower().endswith('.mapmaker'):p+='.mapmaker'
    savejson(p,self.document());self.project=p;self.setWindowTitle('MapMaker   /   '+Path(p).stem);self.status.setText('工程已保存   '+p)
   except Exception as e:self.warn(e)
 def refreshPresets(self):
  self.presets.clear()
  for p in sorted(PRE.glob('*.mmpreset'),key=lambda f:f.stat().st_mtime,reverse=True):self.presets.addItem(p.stem)
  if self.presets.count():self.presets.setCurrentRow(0)
 def presetSave(self):
  if not self.data or self.loading:return
  s,ok=QInputDialog.getText(self,'保存全部参数','预设名称',text=Path(self.data['path']).stem+' · '+datetime.now().strftime('%H%M%S'))
  if ok and fitname(s):
   p=PRE/(fitname(s)+'.mmpreset')
   if p.exists() and QMessageBox.question(self,'保存预设','同名预设已存在，确认覆盖？')!=QMessageBox.Yes:return
   try:
    savejson(p,self.document());self.refreshPresets();self.status.setText('已保存完整预设   /   '+p.stem)
   except Exception as e:self.warn(e)
 def presetLoad(self):
  it=self.presets.currentItem()
  if it:self.importPreset(str(PRE/(it.text()+'.mmpreset')))
  else:self.importPreset()
 def importPreset(self,p=None):
  if not self.data:return
  if not p:p=QFileDialog.getOpenFileName(self,'导入预设',str(PRE),'预设 (*.mmpreset *.txt *.json *.mapmaker)')[0]
  if not p:return
  try:
   if p.lower().endswith('.txt'):
    self.edit(legacy(p));self.status.setText('已转换可识别的 Aerialod 光照、视场角与色调参数')
   else:
    j=readjson(p);j['newrelief']=self.data['relief']
    u=apply_preset(self.v,j,self.adapt.currentIndex()==1)
    missing=[u[k] for k in ['texture','hdr'] if u[k] and not Path(u[k]).is_file()]
    self.edit(u)
    self.status.setText('已应用预设   /   '+Path(p).stem)
    if missing:self.warn('部分贴图缺失，可手动重新载入。\n'+'\n'.join(missing))
  except Exception as e:self.warn('预设无法读取\n'+str(e))
 def pauseJob(self):
  if self.engine.pause.is_set():self.engine.pause.clear();self.pausebtn.setText('暂停')
  else:self.engine.pause.set();self.pausebtn.setText('继续')
 def output(self,jobs,adapt=False,preview=None):
  self.engine.pause.clear();self.pausebtn.setText('暂停');self.pausebtn.setVisible(bool(preview is None and self.v['cycles'] and self.v['channel']==0))
  self.exporting=True;self.engine.stop.clear()
  self.bar.setRange(0,100);self.bar.setValue(0);self.bar.show();self.stopbtn.show()
  current=preview if preview is not None else finalview(self.v)
  w,h=current.get('_dimensions') or resolution(self.data,current)
  self.exportSize=f'{w:,} × {h:,} px' if len(jobs)==1 else f'共 {len(jobs)} 幅'
  self.started=time.monotonic();self.updateClock();self.clock.start()
  self.meter.setValue(0);self.progress('准备导出',0);self.placeMeter();self.panel.show();self.panel.raise_()
  self.submit('output',(preview if preview is not None else finalview(self.v),jobs,self.data['relief'] if adapt else 0))
 def cancel(self):
  if self.savePending:self.savePending=False;self.status.setText('已取消导出');return
  if self.assist.picking:self.assist.clearSelection();return
  if self.assist.enabled and not self.exporting:self.assist.stop();return
  if self.exporting:self.engine.stop.set();self.status.setText('正在停止…');self.stage.setText('正在取消导出…')
 def syncOutput(self):
  v=self.v
  mode=3 if v['geo'] else v['exportmode']
  self.controls['exportmode'].setEnabled(not v['geo'])
  self.controls['size'].setEnabled(mode!=1 and not (v['match'] and (v['geo'] or not (finalview(v) if mode==3 else self.displaying())['ratio'])))
  self.controls['match'].setEnabled(mode!=1)
  title='导出 GeoTIFF' if v['geo'] else ['导出预览','原样保存','高清重绘','独立渲染'][mode]
  for b in (self.exportBtn,self.singleBtn):b.setText(title)
  self.saveHint.setText('北向正射，保留地理坐标。' if v['geo'] else [
   '按指定尺寸分段保存当前主画面，放大不新增细节。按 0 可切换至锁定相机。',
   '直接保存预览原始像素，不缩放，不含工具或边框。',
   '分块重绘当前视角，沿用预览光照和网格。细节会略有变化。',
   '使用独立引擎及渲染灯光。已锁定时使用锁定机位，效果可能与预览不同。'][mode])
  if not self.data:return
  if mode==1:
   if not self.view.im:return
   w,h=self.view.im.width(),self.view.im.height()
  else:w,h=resolution(self.data,finalview(v) if mode==3 else self.displaying())
  self.outLabel.setText(f'{w:,} × {h:,} px   '+('GeoTIFF' if v['geo'] else 'PNG'))
 def export(self):
  if not self.data or self.loading or self.exporting:return
  if self.v['geo'] and not self.data['crs']:self.warn('当前数据没有地理坐标，请改用 PNG。');return
  mode=3 if self.v['geo'] else self.v['exportmode']
  snapshot=None
  if mode!=3:
   if self.compareTerrain or self.compareFill or self.assist.comparing:
    self.status.setText('请松开对比按钮后再保存预览。');return
   if self.frameRevision!=self.revision or self.active or self.delay.isActive() or self.relayout.isActive() or not self.view.im:
    self.savePending=True;self.status.setText('正在等待清晰预览，按 Esc 取消导出…')
    self.delay.stop();self.relayout.stop()
    if not self.active or self.waiting is not None:self.paint(False)
    else:self.waiting=False
    return
   snapshot=self.displaying().copy()
   if self.free and snapshot['locked']:snapshot['zones']=[]
   if mode==2:snapshot['_redraw']=True
   else:
    frame=QImage(self.view.im)
    snapshot.update(_frame=frame,_dimensions=(frame.width(),frame.height()) if mode==1 else resolution(self.data,snapshot))
  ext='.tif' if self.v['geo'] else '.png'
  stem=Path(self.data['path']).stem+'_'+['预览原样','预览原像素','预览高清','独立渲染'][mode]+'_'+self.controls['channel'].currentText()+'_'+datetime.now().strftime('%H%M%S')
  p=QFileDialog.getSaveFileName(self,'导出图像',str(HOME/(stem+ext)),'GeoTIFF (*.tif)' if self.v['geo'] else 'PNG (*.png)',options=QFileDialog.DontConfirmOverwrite)[0]
  if p:
   if not p.lower().endswith(ext):p+=ext
   if Path(p).exists():self.warn('同名文件已存在，请换一个名称以保护原数据。');return
   self.output([(self.data['path'],p)],preview=snapshot)
 def batch(self):
  if not self.data or self.loading or self.exporting or self.savePending:return
  files=QFileDialog.getOpenFileNames(self,'选择多个 DEM',self.folder(),FILTER)[0]
  if not files:return
  if self.v['texture'] and QMessageBox.question(self,'批量渲染','将对每张地图使用同一个贴图文件，是否继续？')!=QMessageBox.Yes:return
  folder=QFileDialog.getExistingDirectory(self,'选择输出目录',str(HOME))
  if not folder:return
  ext='.tif' if self.v['geo'] else '.png'
  out=Path(folder)/datetime.now().strftime('MapMaker_%Y%m%d_%H%M%S')
  try:out.mkdir()
  except OSError as e:self.warn(e);return
  self.output([(f,str(out/(f'{i:02d}_'+Path(f).stem+ext))) for i,f in enumerate(files,1)],self.adapt.currentIndex()==1)
 def closeEvent(self,e):
  self.assist.stop()
  if self.exporting:self.cancel();e.ignore();return
  self.autosave();self.pool.shutdown(wait=False,cancel_futures=True);e.accept()
def selfcheck():
 import tempfile
 class Monitor:
  def emit(self,*a):pass
 r=Engine()
 check=Monitor()
 info,device=r.run('read',(str(ASSET/'Demo.tif'),0),check)
 v=dict(DEFAULT,proj=1,yaw=29.,pitch=55.,focal=42.,zoom=.73,transparent=True,rounding=25.,shadow_fill=35.)
 a=r.run('preview',(v,800,False,1),check)[0]
 textured=r.run('preview',(dict(v,realism=60.,displace=0.),800,False,1),check)[0]
 assert np.any(textured!=a) and np.array_equal(textured[:,:,3],a[:,:,3])
 raised=r.run('preview',(dict(v,realism=60.,ridge=65.,displace=60.),800,False,1),check)[0]
 assert np.any(raised!=textured) and np.isfinite(r.r.sculpt.mesh_delta(dict(v,realism=60.,ridge=65.,displace=60.))).all()
 assert a.std()>2 and a[:,:,3].min()==0
 for projection in (2,3,4):
  u=dict(v,proj=projection,fish_angle=110.,px=.04,py=-.05)
  pixels=r.run('preview',(u,512,False,2),check)[0]
  assert pixels[:,:,3].min()==0 and pixels[:,:,3].max()==255
 with tempfile.TemporaryDirectory() as td:
  path=Path(td)/'预览大图.png'
  frame=QImage(a.data,a.shape[1],a.shape[0],a.shape[1]*4,QImage.Format_RGBA8888).copy()
  preview_png(path,frame,(10000,300),lambda *args:None)
  with Image.open(path) as png:
   png.load()
   assert png.size==(10000,300)
  out=Path(td)/'地理配准测试.tif'
  v.update(geo=True,size=2100,samples=1,cycles=0)
  ok,fail,cancelled=r.run('output',(v,[(info['path'],out)],0),check)
  if fail:raise RuntimeError(str(fail))
  with rio.open(out) as ds,rio.open(info['path']) as orig:
   assert ds.crs==orig.crs and np.allclose(ds.bounds,orig.bounds)
   assert ds.read(1).std()>5
 if '--cycles' in sys.argv:
  with tempfile.TemporaryDirectory() as td:
   out=Path(td)/'鱼眼拼接.png'
   v.update(spp=2,size=588,subdiv=0,tile=1,clearcache=True,cycles=1,denoise=True,
            proj=2,geo=False,fish_angle=115.,px=.05,py=-.04,ratio=2)
   ref=r.run('preview',(v.copy(),588,False,3),check)[0][:,:,3]>127
   ok,fail,cancelled=r.run('output',(v,[(info['path'],out)],0),check)
   if fail:raise RuntimeError(str(fail))
   with Image.open(out) as im:
    mask=np.asarray(im)[:,:,3]>127
    assert (mask&ref).sum()>.96*(mask|ref).sum()
 savejson(HOME/'check.json',dict(ok=True,gpu=device,crs=str(info['crs']),cycles='--cycles' in sys.argv,fisheye=True))
if __name__=='__main__':
 if sys.argv[1:2] in (['--atlas-grid'],['--atlas-svg']):
  try:
   import io
   if sys.stdout is None:sys.stdout=io.StringIO()
   if sys.stderr is None:sys.stderr=io.StringIO()
   if not getattr(sys,'frozen',False):sys.path.append(str(Path(__file__).resolve().parents[2]/'skills/mapmaker-atlas/scripts'))
   if sys.argv.pop(1)=='--atlas-grid':from capture_grid import main as run_tool
   else:from project_svg import main as run_tool
   run_tool()
  except Exception:logfile();sys.exit(1)
  sys.exit(0)
 app=QApplication(sys.argv);app.setApplicationName('MapMaker');app.setStyle('Fusion')
 if '--check' in sys.argv:
  try:selfcheck()
  except Exception:logfile();sys.exit(1)
  sys.exit(0)
 try:
  mw=Main(sys.argv[1] if len(sys.argv)>1 else None)
  try:
   from ascii_wake import ASCIIWake
   intro=ASCIIWake(mw)
   intro.play()
  except Exception:
   logfile();mw.showMaximized()
  sys.exit(app.exec())
 except Exception as exc:
  logfile();QMessageBox.critical(None,'MapMaker',str(exc))





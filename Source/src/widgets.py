from PySide6.QtCore import Qt,QTimer,Signal,QObject,QRectF,QPointF,QSize,QEvent
from PySide6.QtGui import QColor,QPainter,QPixmap,QImage,QIcon,QPen,QFont,QShortcut,QKeySequence,QLinearGradient,QPainterPath
from PySide6.QtWidgets import *
from params import *
from render import top,resolution
def box(horizontal=False,pad=0,gap=8):
 w=QWidget()
 l=(QHBoxLayout if horizontal else QVBoxLayout)(w)
 l.setContentsMargins(pad,pad,pad,pad)
 l.setSpacing(gap)
 return w,l
def label(s,role=''):
 l=QLabel(s);l.setObjectName(role)
 return l
def btn(s,fn,role='',tip=''):
 b=QPushButton(s);b.clicked.connect(lambda checked=False:fn());b.setObjectName(role)
 b.setCursor(Qt.PointingHandCursor)
 if tip:b.setToolTip(tip)
 return b
def style(q):
 s="""
 QWidget {background:transparent;color:#e2e9ee;font-family:'Microsoft YaHei UI','Microsoft YaHei';font-size:14px;}
 QMainWindow,QDialog,QMessageBox,QInputDialog,QMenu {background:#181e23;}
 QWidget#side,QTabWidget::pane,QScrollArea {background:#1a2127;border:none;}
 QWidget#head {background:#20282e;border-bottom:1px solid #344047;}
 QWidget#foot {background:#1d252b;border-top:1px solid #344047;}
 QWidget#strip {background:#151c21;border-bottom:1px solid #29333a;}
 QLabel#brand {font-size:22px;font-weight:700;color:#f2fbfa;font-family:'Segoe UI';}
 QLabel#title {font-size:17px;font-weight:600;color:#eef3f4;}
 QLabel#sub {font-size:13px;color:#a3b3bf;}
 QLabel#hint {font-size:12px;color:#9aafba;}
 QLabel#section {color:#80d6c4;font-weight:600;font-size:14px;padding:6px 0px;}
 QLabel#info {color:#dfe9ec;font-family:'Consolas','Microsoft YaHei UI';font-size:14px;}
 QPushButton,QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox {border:1px solid #38454d;background:#253039;border-radius:6px;padding:6px 9px;min-height:20px;}
 QPushButton:hover,QComboBox:hover{background:#33434b;border-color:#536d75;}
 QPushButton:pressed {background:#101b20;}
 QPushButton#primary {background:#89e1c7;color:#102e2a;font-weight:bold;border:1px solid #89e1c7;padding:7px 16px;}
 QPushButton#primary:hover{background:#a0f3d7;}
 QPushButton#soft{background:#24433f;color:#aceddc;border-color:#365a54;}
 QPushButton#plain{background:transparent;border:none;color:#b7c7d0;}
 QPushButton#plain:hover{background:#324048;color:white;}
 QPushButton:disabled,QComboBox:disabled,QLabel:disabled,QDoubleSpinBox:disabled{color:#64747a;}
 QComboBox {padding-right:15px;}
 QComboBox QAbstractItemView,QMenu {background:#223039;selection-background-color:#345d56;outline:none;}
 QLineEdit,QDoubleSpinBox,QSpinBox {background:#11191e;border:1px solid #36434c;padding:3px 5px;color:#c6d9de;selection-background-color:#417067;}
 QLineEdit:focus,QDoubleSpinBox:focus {border-color:#80d6c4;}
 QSlider::groove:horizontal{height:4px;background:#374650;border-radius:2px;}
 QSlider::sub-page:horizontal {background:#70cbb6;border-radius:2px;}
 QSlider::handle:horizontal {background:#a2e8d5;width:14px;margin:-5px 0;border-radius:7px;}
 QSlider:disabled::handle:horizontal{background:#657880;}
 QTabBar::tab{padding:12px 10px;color:#9fadb8;background:#1a2127;border-bottom:2px solid #2a353b;}
 QTabBar::tab:selected {border-bottom:2px solid #80d6c4;color:#a9f2dc;font-weight:bold;}
 QTabBar::tab:hover{color:white;}
 QTabBar::scroller {width:22px;}
 QScrollBar:vertical {width:9px;background:transparent;}
 QScrollBar::handle:vertical {min-height:24px;background:#43525a;border-radius:4px;}
 QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
 QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
 QSplitter::handle{background:#323f46;}
 QSplitter::handle:hover{background:#5fb5a3;}
 QListWidget {background:#151c21;outline:none;border:1px solid #2c383f;border-radius:7px;padding:3px;}
 QListWidget::item {padding:6px 6px;color:#c6d1d6;border-radius:4px;}
 QListWidget::item:selected {background:#27433f;color:#b5eedf;}
 QListWidget::item:hover{background:#303e47;}
 QProgressBar {border:none;background:#36424b;border-radius:3px;max-height:6px;}
 QProgressBar::chunk{background:#80d6c4;border-radius:3px;}
 QToolTip{background:#253039;color:white;border:1px solid #4c646d;padding:6px;}
 QCheckBox {spacing:9px;min-height:27px;}
 QCheckBox::indicator {width:17px;height:17px;border:1px solid #566771;background:#10171d;border-radius:4px;}
 QCheckBox::indicator:checked {background:#88e1c8;border:3px solid #36625c;width:13px;height:13px;}
 """
 return re.sub(r'(?<![\d.])(\d+)px',lambda m:str(round(int(m[1])*q))+'px',s)
class Combo(QComboBox):
 def wheelEvent(self,e):e.ignore()
class Number(QDoubleSpinBox):
 def wheelEvent(self,e):e.ignore()
class Slide(QSlider):
 def wheelEvent(self,e):e.ignore()
class Control(QWidget):
 edited=Signal(object)
 def __init__(self,title,lo,hi,dec=2,suffix=''):
  super().__init__()
  self.mul=10**dec
  l=QHBoxLayout(self);l.setContentsMargins(0,1,0,1)
  self.title=label(title)
  self.s=Slide(Qt.Horizontal);self.s.setRange(round(lo*self.mul),round(hi*self.mul))
  self.num=Number();self.num.setRange(lo,hi);self.num.setDecimals(dec)
  self.num.setSingleStep({0:1,1:.5,2:.05,3:.01}[dec])
  self.num.setKeyboardTracking(False);self.num.setSuffix(suffix)
  self.num.setButtonSymbols(QAbstractSpinBox.NoButtons)
  self.num.setAlignment(Qt.AlignCenter)
  l.addWidget(self.title);l.addWidget(self.s,1);l.addWidget(self.num)
  self.s.valueChanged.connect(lambda v:self.num.setValue(v/self.mul))
  self.num.valueChanged.connect(self.new)
 def scale(self,q):
  self.title.setFixedWidth(round(q*(95 if self.title.text()=="几何置换强度" else 83)));self.num.setFixedWidth(round(q*80))
 def new(self,v):
  self.s.blockSignals(True);self.s.setValue(round(v*self.mul));self.s.blockSignals(False)
  self.edited.emit(v if self.mul!=1 else int(v))
 def put(self,v):self.num.setValue(v);return self.num.value() if self.mul!=1 else int(self.num.value())
class View(QWidget):
 changed=Signal(dict)
 resized=Signal()
 def __init__(self):
  super().__init__()
  self.setMinimumSize(200,165);self.v=DEFAULT.copy()
  self.im=None;self.busy='';self.drag=None
  self.setCursor(Qt.OpenHandCursor)
  self.setMouseTracking(True)
  self.rectImage=QRectF()
 def resizeEvent(self,e):self.resized.emit()
 def setimage(self,a):
  h,w=a.shape[:2]
  self.im=QImage(a.data,w,h,w*4,QImage.Format_RGBA8888).copy()
  self.update()
 def paintEvent(self,e):
  p=QPainter(self)
  p.fillRect(self.rect(),QColor('#10161a'))
  p.setPen(QColor('#253035'))
  for y in range(12,self.height(),23):
   for x in range(12,self.width(),23):p.drawPoint(x,y)
  if self.im:
   s=self.im.size().scaled(max(1,self.width()-40),max(1,self.height()-40),Qt.KeepAspectRatio)
   r=QRectF((self.width()-s.width())/2,(self.height()-s.height())/2,s.width(),s.height())
   self.rectImage=r
   p.setPen(QPen(QColor('#45525a'),1));p.drawRect(r.adjusted(-1,-1,1,1))
   if self.v['transparent'] or self.v['geo']:
    p.fillRect(r,QColor('#28343b'))
    for y in range(0,s.height(),14):
     for x in range(14*((y//14)%2),s.width(),28):
      p.fillRect(QRectF(r.x()+x,r.y()+y,min(s.width()-x,14),min(s.height()-y,14)),QColor('#303d44'))
   p.setRenderHint(QPainter.SmoothPixmapTransform)
   p.drawImage(r,self.im)
  if self.busy or not self.im:
   p.fillRect(self.rect(),QColor(13,21,25,155));p.setPen(QColor('#bcf3e7'))
   p.drawText(self.rect(),Qt.AlignCenter,self.busy or '将 DEM 拖到这里')
  if hasattr(self,'editor'):self.editor.overlay(p)
  if hasattr(self,'editor'):self.editor.assist.draw(p)
  p.end()
 def mousePressEvent(self,e):
  if self.editor.assist.press(e.position()):return
  if self.editor.pressLight(e.position()):return
  if not self.editor.free:return
  if self.v['geo'] or self.busy:return
  self.drag=e.position()
  self.orbit=e.button()==Qt.LeftButton and not(e.modifiers()&Qt.ShiftModifier)
  self.setCursor(Qt.ClosedHandCursor)
 def mouseMoveEvent(self,e):
  if self.editor.assist.move(e.position()):return
  if self.editor.axis and e.buttons():self.editor.moveLight(e.position(),self.editor.axis);return
  if self.drag is None or not e.buttons():return
  m=e.position()-self.drag;self.drag=e.position();v=self.v
  if self.orbit:self.changed.emit(dict(yaw=(v['yaw']-m.x()*.35)%360,pitch=min(90,max(2,v['pitch']+m.y()*.32))))
  else:self.changed.emit(dict(px=v['px']+m.x()/max(1,self.rectImage.width()),py=v['py']+m.y()/max(1,self.rectImage.height())))
 def mouseReleaseEvent(self,e):
  if self.editor.assist.release(e.position()):return
  self.editor.axis=''
  self.drag=None;self.setCursor(Qt.OpenHandCursor)
 def wheelEvent(self,e):
  if not self.editor.free or self.editor.assist.picking:return
  if self.v['geo'] or self.busy:return
  v=self.v;z=v['zoom'];z2=min(25,max(.05,z*1.13**(e.angleDelta().y()/120)))
  r=self.rectImage
  x=(e.position().x()-r.center().x())/max(1,r.width())
  y=(e.position().y()-r.center().y())/max(1,r.height())
  self.changed.emit(dict(zoom=z2,px=x+(v['px']-x)*z2/z,py=y+(v['py']-y)*z2/z))
 def mouseDoubleClickEvent(self,e):
  if not self.editor.free or self.editor.assist.picking:return
  if not self.v['geo']:self.changed.emit(dict(px=0,py=0,zoom=1))
def iconimage():
 pix=QPixmap(128,128);pix.fill(Qt.transparent)
 p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing)
 p.setBrush(QColor('#87e0c5'));p.setPen(Qt.NoPen);p.drawRoundedRect(4,4,120,120,28,28)
 for i,col in enumerate(['#183632','#315e53','#122826']):
  path=QPainterPath();path.moveTo(17,77+i*10);path.lineTo(48,31+i*16);path.lineTo(64,55+i*13);path.lineTo(82,38+i*15);path.lineTo(112,77+i*10)
  p.setPen(QPen(QColor(col),8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin));p.drawPath(path)
 p.end()
 return pix


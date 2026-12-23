from main import *
from control import call
from PySide6.QtTest import QTest
import base64,threading,sys,io
app=QApplication([]);app.setStyle('Fusion')
w=Main(str(ASSET/'Demo.tif'))
w.setAttribute(Qt.WA_DontShowOnScreen,True)
w.warn=lambda s:print('WARN',s,flush=True)
w.resize(1580,935);w.show()
errors=[]
class Cmd(QObject):
 act=Signal(str)
cmd=Cmd()
def do(s):
 if s=='end':w.close();app.quit()
 if s=='stop':w.assist.stop()
 if s=='grab':w.grab().save('assist.png')
 if s=='choose':
  w.assist.pick()
  r=w.view.rectImage
  QTest.mousePress(w.view,Qt.LeftButton,pos=QPointF(r.x()+.2*r.width(),r.y()+.22*r.height()).toPoint())
  QTest.mouseRelease(w.view,Qt.LeftButton,pos=QPointF(r.x()+.75*r.width(),r.y()+.8*r.height()).toPoint())
cmd.act.connect(do)
def check():
 try:
  def preview():
   out=call({'op':'preview'})
   im=np.asarray(Image.open(io.BytesIO(base64.b64decode(out['image']))))
   return out,im
  def action(p,**kw):return call(dict(op='adjust',revision=p['revision'],**kw))
  o,im=preview();print(o['view'],o['locked'],im.shape,flush=True)
  assert o['view']=='output' and o['locked']
  try:action(o,set=dict(yaw=22));raise AssertionError()
  except ValueError:pass
  cmd.act.emit('choose');time.sleep(.65)
  d,first=preview();print(d['selection'],flush=True)
  assert d['selection']
  try:action(o,set=dict(expo=1));raise AssertionError()
  except ValueError:pass
  action(d,selected=-1)
  d,second=preview()
  cmd.act.emit('grab')
  print('delta',first.mean()-second.mean(),flush=True)
  assert first.mean()-second.mean()>1
  assert np.array_equal(first[:40],second[:40])
  call(dict(op='undo',revision=d['revision']))
  d,third=preview()
  assert np.array_equal(first,third)
  action(d,set={'ambient':.45},index=0,lamp=dict(energy=.22))
  d,_=preview()
  assert d['lights'][0]['energy']==.22 and d['lighting']['ambient']==.45
  cmd.act.emit('stop');time.sleep(.5)
  try:preview();raise AssertionError('service not stopped')
  except RuntimeError:pass
  print('TEST OK',flush=True)
 except Exception:
  traceback.print_exc();errors.append(1)
 finally:cmd.act.emit('end')
def start():
 if w.data is None or w.active:QTimer.singleShot(200,start);return
 w.uiScale.setCurrentIndex(1);w.oblique();w.lockCam();w.newLight();w.right.setCurrentIndex(1)
 w.assist.button.click();print('ON',w.assist.server.fullServerName(),flush=True)
 threading.Thread(target=check,daemon=True).start()
QTimer.singleShot(1250,start)
QTimer.singleShot(22000,lambda:app.exit(9))
exitcode=app.exec()
sys.exit(1 if errors else exitcode)

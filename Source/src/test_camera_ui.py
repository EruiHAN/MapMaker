from main import *
from PySide6.QtTest import QTest
app=QApplication([])
app.setStyle('Fusion')
w=Main(str(ASSET/'Demo.tif'))
w.setAttribute(Qt.WA_DontShowOnScreen,True)
w.resize(1540,930)
w.show()
def wait():
 for i in range(700):
  QTest.qWait(35)
  if w.data and not w.active and not w.loading and not w.delay.isActive():
   assert '失败' not in w.status.text(),w.status.text()
   return
 raise Exception(w.status.text())
wait()
v=dict(DEFAULT,proj=1,locked=True,camera={k:DEFAULT[k] for k in CAM})
v['camera']['proj']=1
v.update(texture='',detail=0,subdiv=1)
w.right.setCurrentIndex(2)
w.apply(v)
wait()
assert w.v['locked']
w.controls['proj'].activated.emit(2)
wait()
assert w.controls['fish_angle'].isVisible() and finalview(w.v)['proj']==1
w.lensRow.findChildren(QPushButton)[2].click()
wait()
assert w.v['fish_angle']==145
w.setRenderCam.click()
w.edit(dict(proj=4,fish_angle=77.5))
wait()
assert finalview(w.v)['proj']==2 and finalview(w.v)['fish_angle']==145
w.switchCam();wait()
assert w.controls['proj'].currentIndex()==2 and w.controls['fish_angle'].num.value()==145
assert not w.lensRow.isEnabled()
w.switchCam()
w.fit()
wait()
assert w.v['fish_angle']==77.5 and w.controls['proj'].currentIndex()==4
w.right.grab().save('camerapanel.png')
w.autosave()
s=readjson(AUTO)['settings']
assert s['fish_angle']==77.5 and finalview(s)['fish_angle']==145
w.edit(dict(geo=True));wait()
assert not w.controls['proj'].isEnabled() and not w.lensRow.isEnabled()
w.edit(dict(geo=False));wait()
assert w.controls['fish_angle'].isEnabled()
w.lockCam();wait()
assert w.v['proj']==2 and not w.v['locked']
w.close()
print('PASS GUI projection switches, locked camera, fit, presets, autosave, geo')

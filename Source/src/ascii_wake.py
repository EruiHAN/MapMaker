"""Bencho ASCII wake (MIT), adapted for MapMaker's automatic Qt opening sequence.
https://bencho.dev/blocks/ascii-wake — see Bencho-MIT.txt in Source.
"""
from math import sin,cos,sqrt,pi
from PySide6.QtCore import Qt,QTimer,QElapsedTimer,QPointF,QRectF
from PySide6.QtGui import QPainter,QFont,QColor,QPen
from PySide6.QtWidgets import QWidget,QApplication
from math import hypot

def ease(x):
    x=max(0.,min(1.,x))
    return x*x*(3-2*x)

def noise(k,n):
    # A stable value per cell per deal, so the shimmer holds for a few frames.
    h=(k*374761393+n*668265263)&0xffffffff
    h=((h^(h>>13))*1274126177)&0xffffffff
    return (h^(h>>16))/4294967296

def cube(x,y):
    # Three faces of an isometric cube, lit from above. No face lighter
    # than a third of a full dot, so even the shaded face holds the wake.
    R=112
    c=cos(pi/6)*R
    T,UR,B,LL,UL,O=(0,-R),(c,-R/2),(0,R),(-c,R/2),(-c,-R/2),(0,0)
    def along(o,p,q):
        ax,ay=p[0]-o[0],p[1]-o[1]
        bx,by=q[0]-o[0],q[1]-o[1]
        dx,dy=x-o[0],y-o[1]
        det=ax*by-ay*bx
        return (dx*by-dy*bx)/det,(ax*dy-ay*dx)/det
    def lit(v):return .35+.65*v
    s,t=along(T,UR,UL)
    if 0<=s<=1 and 0<=t<=1:return 1 if max(s,t)>.955 else lit(.96-.05*(s+t))
    s,t=along(UL,O,LL)
    if 0<=s<=1 and 0<=t<=1:return 1 if s<.045 else lit(.56-.12*t)
    s,t=along(O,UR,B)
    if 0<=s<=1 and 0<=t<=1:return 1 if min(s,t)<.045 else lit(.13-.05*s)
    return 0

# The user's pencil sketch, translated into strokes in a shared coordinate
# system. Each sample is a destination for one dot of the original cube.
def mark():
    dots=[]
    def point(x,y,r,group):
        if not any(abs(x-a)<2.7 and hypot(x-a,y-b)<2.16 for a,b,_,_ in dots):
            dots.append((x,y,r,group))
    def stroke(group,step,r,*pts):
        for (x,y),(a,b) in zip(pts,pts[1:]):
            n=max(1,round(hypot(a-x,b-y)/step))
            for i in range(n+1):
                point(x+(a-x)*i/n,y+(b-y)*i/n,r,group)
    # The left peak is lower. The valley is offset to the left of centre.
    stroke(0,4.1,1.74,(-157,15),(-101,-54),(-29,15),(65,-68),(157,15))
    # Retain the original halftone inside the peaks. A sloping divide
    # separates the brighter western faces from the shadowed eastern ones.
    for left,peak,top,right,offset in ((-157,-101,-54,-29,-15),(-29,65,-68,157,-24)):
        for row in range(17):
            y=14-row*5.15
            if y<=top:break
            depth=(y-top)/(15-top)
            lo=peak+(left-peak)*depth
            hi=peak+(right-peak)*depth
            divide=peak+offset*depth
            for col in range(-31,32):
                x=(col+(row%2)*.5)*5.15
                if lo+3.8<x<hi-3.8:
                    radius=(1.98-.32*depth if x<divide else 1.31-.33*depth)
                    point(x,y,radius,0)
    for i in range(19):
        a=2*pi*i/19
        point(-76+12*cos(a),-86+12*sin(a),1.48,0)
    for i in range(8):
        a=i*pi/4
        stroke(0,3.5,1.33,(-76+19*cos(a),-86+19*sin(a)),(-76+26*cos(a),-86+26*sin(a)))
    stroke(1,4.,1.52,(-153,28),(153,28))
    stroke(1,4.,1.18,(-129,39),(139,39))
    # Monoline lettering. Curves and counters are explicit to keep each
    # letter legible at small scales, without depending on an installed font.
    letters={
        'M':[[(0,24),(0,0),(11,15),(22,0),(22,24)]],
        'A':[[(0,24),(10,0),(20,24)],[(5,15),(15,15)]],
        'P':[[(0,24),(0,0),(11,0),(15,2),(17,6),(16,11),(12,14),(0,14)]],
        'K':[[(0,24),(0,0)],[(18,0),(0,15)],[(8,9),(19,24)]],
        'E':[[(16,0),(0,0),(0,24),(16,24)],[(0,12),(13,12)]],
        'R':[[(0,24),(0,0),(11,0),(15,2),(17,6),(16,10),(12,13),(0,13)],[(9,13),(19,24)]]}
    word='MAP MAKER'
    advance=[max(x for line in letters[c] for x,y in line)+13 if c!=' ' else 17 for c in word]
    left=-(sum(advance)-13)/2
    for c,width in zip(word,advance):
        if c!=' ':
            for line in letters[c]:
                stroke(2,3.15,1.34,*[(left+x,y+66) for x,y in line])
        left+=width
    return dots

def tracks(cells):
    # Match particles by position, so each disturbance travels locally and
    # the two sweeps can arrive at the ridge and the lettering independently.
    available=set(range(len(cells)))
    mapping={}
    for x,y,r,g in sorted(mark(),key=lambda d:(d[3],d[0])):
        tx=x*.566
        ty=(y*.84-4 if g==0 else (26 if y<33 else 39) if g==1 else 55+(y-66)*.85)
        k=min(available,key=lambda i:(cells[i][0]-tx)**2*2.5+(cells[i][1]-ty)**2)
        available.remove(k)
        start=(.57,1.04,1.56)[g]+(x+157)/314*(1.22,1.04,1.07)[g]
        mapping[k]=(x,y,r,g,start)
    result=[]
    for k,(x,y,m,r,s) in enumerate(cells):
        destination=mapping.get(k)
        if destination is None:
            # The first wake crosses the upper half; the second sheds the
            # dots left at the base. Extra particles tumble out and cool.
            g=0 if y<0 else 2
            start=(.54 if g==0 else 1.46)+1.17*(x+98)/196+.13*sin(y*.052)+.15*(r-.5)
            destination=(x+15+48*r,y+(s-.5)*84,0.,g,start)
        result.append((x,y,m,r,s,*destination))
    return result

class ASCIIWake(QWidget):
    duration=3.78
    def __init__(self,main):
        super().__init__(None,Qt.SplashScreen|Qt.FramelessWindowHint)
        self.main=main
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setWindowTitle('MAP MAKER')
        area=main.screen().availableGeometry()
        scale=min(1.,area.width()/620,area.height()/470)
        self.resize(round(580*scale),round(430*scale))
        self.move(area.center()-self.rect().center())
        self.ink=QColor(247,247,247)
        self.cells=[]
        # Odd rows sit half a cell over: a halftone screen.
        for j in range(-22,23):
            for i in range(-20,21):
                x=(i+(j&1)*.5)*5.4
                y=j*5.4
                m=cube(x,y)
                if m:
                    k=len(self.cells)+1
                    self.cells.append((x,y,m,noise(k,17),noise(k,11)))
        self.mono=QFont('Consolas')
        self.mono.setPixelSize(9)
        self.cells=tracks(self.cells)
        self.mono.setPixelSize(9)
        self.time=QElapsedTimer()
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.step)
        self.ended=False
    def play(self):
        self.time.start()
        self.show()
        self.timer.start()
    def step(self):
        if self.time.elapsed()>=self.duration*1000:
            self.finish()
        else:self.update()
    def finish(self):
        if self.ended:return
        self.ended=True
        self.timer.stop()
        self.main.showMaximized()
        self.hide()
        self.deleteLater()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:self.finish()
    def closeEvent(self,event):
        self.finish()
        event.accept()
    def paintEvent(self,event):
        p=QPainter(self)
        try:self.frame(p,self.time.elapsed()*.001)
        finally:p.end()
    def frame(self,p,t):
        p.scale(self.width()/580,self.height()/430)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(22,22,22))
        p.drawRoundedRect(QRectF(0,0,580,430),15,15)
        p.translate(290,216)
        p.setFont(self.mono)
        p.setBrush(self.ink)
        deal=int(t*16)
        # A warm cell becomes ASCII, pulls toward the moving front, and
        # then cools into the mark. No cursor or pre-rendered icon is used.
        for k,(x,y,m,r,s,tx,ty,rad,group,start) in enumerate(self.cells):
            dt=t-start
            if dt>=.52:
                if rad:
                    p.setOpacity(1.)
                    p.drawEllipse(QPointF(tx,ty),rad,rad)
                continue
            enter=ease((t+.12-.1*r)/.31)
            if dt<-.16:
                p.setOpacity(enter)
                radius=2.04*sqrt(m)*(.48+.52*enter)
                p.drawEllipse(QPointF(x,y),radius,radius)
                continue
            progress=ease((dt+.035)/.55)
            heat=ease((dt+.16)/.21)*(1-ease((dt-.09)/.40))
            curl=sin(pi*progress)
            # Noise is stable in the cold field and flickers only in the wake.
            xx=x+(tx-x)*progress+curl*(12*r-3)
            yy=y+(ty-y)*progress+curl*((s-.55)*29+6*sin(x*.078+group))
            alpha=1. if rad else 1.-ease((dt-.03)/.47)
            if alpha<.003:continue
            p.setOpacity(alpha)
            if heat<.15:
                radius=2.04*sqrt(m)*(1-progress)+rad*progress
                p.drawEllipse(QPointF(xx,yy),radius,radius)
            else:
                p.setPen(self.ink)
                heat*=.55+.45*m
                index=min(9,max(1,int(heat*9+.5+(noise(k,deal)-.5)*1.6)))
                p.drawText(QPointF(xx-2.45,yy+3),' .:-=+*#%@'[index])
                p.setPen(Qt.NoPen)
        p.setOpacity(1.)

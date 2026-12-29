"""Native Qt charts shared by country trends and multi-workspace comparisons."""
from i18n import display,choose
from PySide6.QtWidgets import QWidget,QSizePolicy,QToolTip
from PySide6.QtGui import QColor,QPen,QPainter,QPainterPath,QFont,QPolygonF
from PySide6.QtCore import QPointF,Qt,QRectF,Signal
import math
from analysis_core import ordinal,date_key
from widgets import axis_options
from PySide6.QtWidgets import QToolButton,QApplication
import datetime

def game_day(x):
    yr,rem=divmod(round(x)-1,365)
    return str(yr)+'.'+(datetime.date(2001,1,1)+datetime.timedelta(days=rem)).strftime('%m.%d')


def number(x):
    if x is None:return '—'
    if isinstance(x,str):return x
    return f'{x:,.8f}'.rstrip('0').rstrip('.')

def short(x):
    if abs(x)>=1000000:return number(round(x/1000000,2))+'M'
    if abs(x)>=10000:return number(round(x/1000,2))+'k'
    return number(round(x,6)) if abs(x)>=0.001 else number(x)

def tick(v,whole):
    return f'{v:,.0f}' if whole else short(v)

class Plot(QWidget):
    interval=Signal(str,str)
    anchor=None
    span=None
    def mousePressEvent(self,e):
        if self.span and e.button()==Qt.MouseButton.LeftButton:
            self.anchor=e.position().x()
    def mouseReleaseEvent(self,e):
        a,self.anchor=self.anchor,None
        if self.span and a is not None and abs(e.position().x()-a)>6:
            left,width,start,end=self.span
            def day(x):return game_day(start+max(0,min(1,(x-left)/width))*(end-start))
            self.interval.emit(*sorted([day(a),day(e.position().x())]))

    """Line: (date,value[,sigma]), scatter: (x,y,date), bars: (name,value)."""
    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(175);self.setMouseTracking(True);self.hot=None;self.hits=[]
        self.axes={};self.kind='line'
        self.buttons=[]
        for text,slot in [(choose('智能分析','Insights'),self.analyze),('坐标轴',lambda:axis_options(self)),('复制图',self.copy_chart)]:
            b=QToolButton(self);b.setText(display(text));b.setFixedSize(max(46,b.fontMetrics().horizontalAdvance(b.text())+10),23);b.clicked.connect(slot);self.buttons.append(b)
            b.setStyleSheet('QToolButton{border:1px solid #658695;border-radius:4px;font-size:11px;} QToolButton:hover{background:#287763;color:white}')
        self.toolbar_width=sum(b.width()+4 for b in self.buttons)+4
        self.setdata([])
    def resizeEvent(self,e):
        super().resizeEvent(e)
        x=self.width()-self.toolbar_width
        for b in self.buttons:
            b.move(x,2);x+=b.width()+4
    def analyze(self):
        from insights import report
        from PySide6.QtWidgets import QDialog,QPlainTextEdit,QVBoxLayout,QPushButton
        d=QDialog(self);d.setWindowTitle(choose('智能分析 · 本地数据','Insights · Local data'));d.resize(790,545)
        layout=QVBoxLayout(d)
        text=QPlainTextEdit();text.setReadOnly(True)
        text.setPlainText(report(self.data,self.kind,self.axes,self.context,self.details))
        layout.addWidget(text)
        copy=QPushButton(choose('复制分析','Copy analysis'))
        copy.clicked.connect(lambda:QApplication.clipboard().setText(text.toPlainText()))
        layout.addWidget(copy)
        try:d.exec()
        finally:d.deleteLater()
    def snapshot(self):
        for b in self.buttons:b.hide()
        try:return self.grab()
        finally:
            for b in self.buttons:b.show()
    def copy_chart(self):
        QApplication.clipboard().setPixmap(self.snapshot())
        QToolTip.showText(self.mapToGlobal(self.buttons[-1].pos()),display('图表已复制'),self)
    def setdata(self,series,kind='line',title='',context=None,*,comparison=None,monthly=False,color_cycle=0):
        self.details=None
        self.comparison=comparison or {}
        self.monthly=monthly
        self.breaks={}
        self.colors=[]
        self.context=[] if isinstance(context,list) else context
        if (kind in ('scatter','numeric','bar'))!=(self.kind in ('scatter','numeric','bar')):self.axes={}
        self.kind=kind;self.title=title;self.span=None;self.hot=None;self.data=[];self.hits=[]
        for idx,(name,points) in enumerate(series):
            rows=[];gaps=set()
            for j,pt in enumerate(points):
                t,y,*extra=pt
                if self.comparison and y is None and rows:gaps.add(len(rows))
                if y is None or t is None:continue
                if kind in ('scatter','numeric'):x=t;tip=f'{extra[0]}   {number(x)}  →  {number(y)}'
                elif kind=='bar':x=j;tip=f'{t}   {number(y)}'
                else:
                    try:x=ordinal(t)
                    except ValueError:continue
                    tip=f'{t}   {number(y)}'
                sd=extra[0] if extra and kind=='band' else 0
                rows.append((x,y,t,sd,name+'   '+tip))
            if rows:
                if gaps:self.breaks[len(self.data)]=gaps
                self.colors.append(idx%color_cycle if color_cycle else len(self.data))
                self.data.append((name,rows))
                if isinstance(context,list):self.context.append(context[idx] if idx<len(context) else None)
        self.buttons[0].setEnabled(bool(self.data))
        self.update()
    def mouseMoveEvent(self,e):
        if not self.hits:return
        q=e.position()
        if self.comparison:
            x,y,tip=min(self.hits,key=lambda p:(abs(q.x()-p[0]),abs(q.y()-p[1])))
        else:x,y,tip=min(self.hits,key=lambda p:(q.x()-p[0])**2+(q.y()-p[1])**2)
        self.hot=(x,y);QToolTip.showText(e.globalPosition().toPoint(),tip if self.comparison else display(tip),self);self.update()
    def leaveEvent(self,e):self.hot=None;self.update()
    def paintEvent(self,e):
        import desktop as ui
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(),QColor(ui.color('#151e26')))
            gray=QColor(ui.color(ui.GRAY));p.setPen(gray);p.setFont(QFont('Microsoft YaHei UI',9))
            self.hits=[]
            if not self.data:
                p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,display('当前范围没有可用样本'));return
            palette=(['#007b67','#2e65be','#c16710','#8650bd','#ce4167','#147c93'] if ui.LIGHT else
                     ['#61e3be','#76adff','#fabb60','#c4a2ff','#ff829f','#62dbe5'])
            def ink(i):
                i=self.colors[i]
                return QColor(palette[i]) if i<6 else QColor.fromHsv(i*137%360,165,155 if ui.LIGHT else 235)
            w=self.width();h=self.height();fm=p.fontMetrics();sx=8;top=19
            opt=self.axes
            title='   ·   '.join(s for s in [self.title,'X '+opt['xlabel'] if 'xlabel' in opt else '', 'Y '+opt['ylabel'] if 'ylabel' in opt else ''] if s)
            if title or len(self.data)>1 or fm.horizontalAdvance(display(self.data[0][0]))+48>w-self.toolbar_width:
                p.drawText(8,top,display(fm.elidedText(display(title),Qt.TextElideMode.ElideRight,max(0,w-self.toolbar_width-12))));top+=21
            for i,(name,_) in enumerate(self.data):
                caption=fm.elidedText(display(name),Qt.TextElideMode.ElideRight,max(10,min(212,w-90)));width=fm.horizontalAdvance(caption)+36
                if sx+width>w-40:
                    if top>=60:p.drawText(sx,top,display(f'+{len(self.data)-i}'));break
                    sx=8;top+=20
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(ink(i))
                if self.comparison and name.startswith('B · '):
                    for offset in (0,8):p.drawRoundedRect(QRectF(sx+offset,top-8,5,5),1,1)
                else:p.drawRoundedRect(QRectF(sx,top-9,13,7),3,3)
                p.setPen(QColor(ui.color(ui.WHITE)));p.drawText(sx+19,top,display(caption));sx+=width
            numeric=self.kind in ('scatter','numeric')
            date=not numeric and self.kind!='bar'
            xdiv=opt.get('xdiv',1) if numeric else 1
            ydiv=opt.get('ydiv',1)
            series=[(name,[(x/xdiv,y/ydiv,t,sd/ydiv,tip) for x,y,t,sd,tip in points]) for name,points in self.data]
            rows=[r for _,points in series for r in points]
            left=min(rows,key=lambda r:r[0]);right=max(rows,key=lambda r:r[0]);a,b=left[0],right[0]
            lo=min(r[1]-r[3] for r in rows);hi=max(r[1]+r[3] for r in rows)
            if self.kind=='bar':lo=min(0,lo);hi=max(hi,0);a-=.5;b+=.5
            if hi==lo:lo-=1;hi+=1
            if a==b:a-=1;b+=1
            lo=opt.get('ymin',lo);hi=opt.get('ymax',hi)
            if hi<=lo:
                if 'ymin' in opt:hi=lo+1
                else:lo=hi-1
            def bound(key,old):
                v=opt.get(key,old)
                return ordinal(date_key(v)) if isinstance(v,str) else v
            a=bound('xmin',a);b=bound('xmax',b)
            if b<=a:
                if 'xmin' in opt:b=a+1
                else:a=b-1
            steps=min(5,max(2,int((h-top-35)/43)))
            step=opt.get('ystep',(hi-lo)/steps)
            whole=all(float(y).is_integer() and float(sd).is_integer() for _,y,_,sd,_ in rows)
            if whole:
                step=max(1,math.ceil(step))
                base=math.ceil(lo)
            else:base=lo
            if self.comparison and 'ystep' not in opt and step>0:
                unit=10**math.floor(math.log10(step))
                step=next(v*unit for v in (1,2,2.5,5,10) if v*unit>=step)
                if whole:step=math.ceil(step)
                base=math.ceil(lo/step)*step
            step*=max(1,math.ceil((hi-lo)/step/40))
            ys=[base+i*step for i in range(1+math.floor((hi-base)/step+1e-9))] or [base]
            ticks=[tick(v,whole) for v in ys]
            x0=14+max(fm.horizontalAdvance(s) for s in ticks);y0=top+20
            dx=max(20,w-x0-20);dy=max(12,h-y0-36)
            def X(v):return x0+dx*(v-a)/(b-a)
            def Y(v):return y0+dy*(hi-v)/(hi-lo)
            for i,lab in enumerate(ticks):
                yy=round(Y(ys[i]));p.setPen(QColor(ui.color('#2b3b47')));p.drawLine(x0,yy,w-20,yy)
                p.setPen(gray);p.drawText(x0-fm.horizontalAdvance(lab)-10,yy+4,display(lab))
            if self.kind=='bar':
                groups=max(1,b-a);period=max(1,int(opt.get('xstep',math.ceil(groups*55/dx))))
                width=min(90,.78*dx/groups)/len(series)
                labelled=set()
                for i,(_,points) in enumerate(series):
                    for x,y,t,_,tip in points:
                        if not a<=x<=b:continue
                        xx=X(x)+(i-(len(series)-1)/2)*width
                        v0=max(y0,min(y0+dy,Y(0)));yy=max(y0,min(y0+dy,Y(y)))
                        bw=max(1,width*.92)
                        p.fillRect(QRectF(xx-bw/2,min(yy,v0),bw,max(1,abs(yy-v0))),ink(i if len(series)>1 else int(x)))
                        if x not in labelled and x%period==0:
                            labelled.add(x)
                            txt=fm.elidedText(display(str(t)),Qt.TextElideMode.ElideLeft,int(max(45,dx/groups-4)))
                            p.drawText(int(X(x)-fm.horizontalAdvance(txt)/2),h-11,display(txt))
                        self.hits.append((xx,yy,tip))
                return
            xstep=opt.get('xstep',(b-a)/max(1,int(dx/120)))
            whole_x=numeric and all(float(r[0]).is_integer() for r in rows)
            if date:self.span=(x0,dx,a,b)
            if date or whole_x:xstep=max(1,math.ceil(xstep))
            xstep*=max(1,math.ceil((b-a)/xstep/60))
            month_ticks=self.monthly and 'xstep' not in opt
            if month_ticks:
                positions=sorted({r[0] for r in rows if a<=r[0]<=b})
            else:
                positions=[(math.ceil(a) if whole_x else a)+ix*xstep for ix in range(1+int((b-a)/xstep+1e-9))]
            last_label=-math.inf
            for ix,value in enumerate(positions):
                if value>b:break
                txt=tick(value,whole_x) if numeric else game_day(value)
                xx=X(value)
                if month_ticks:
                    txt=txt[:7]
                    if xx-last_label<fm.horizontalAdvance(txt)+24:continue
                    last_label=xx
                p.drawLine(round(xx),y0+dy,round(xx),y0+dy+4)
                if month_ticks or ix%max(1,math.ceil((fm.horizontalAdvance(txt)+8)*(b-a)/(xstep*dx)))==0:
                    p.drawText(max(0,min(w-8-fm.horizontalAdvance(txt),int(xx-fm.horizontalAdvance(txt)/2))),h-11,display(txt))
            p.setClipRect(QRectF(x0-3,y0-3,dx+6,dy+6))
            for i,(name,pts) in enumerate(series):
                c=ink(i);line=QPolygonF();segments=[];gaps=self.breaks.get(i,())
                for index,(x,y,t,sd,tip) in enumerate(pts):
                    xx=X(x);yy=Y(y)
                    if index in gaps:
                        segments.append(line);line=QPolygonF()
                    if self.kind=='step' and line.size():line.append(QPointF(xx,line.last().y()))
                    line.append(QPointF(xx,yy))
                    if a<=x<=b and lo<=y<=hi:self.hits.append((xx,yy,self.comparison.get(t,tip)))
                if self.kind=='area':
                    poly=QPolygonF(line);poly.append(QPointF(line.last().x(),Y(lo)));poly.append(QPointF(line.first().x(),Y(lo)))
                    shade=QColor(c);shade.setAlpha(50);p.setPen(Qt.PenStyle.NoPen);p.setBrush(shade);p.drawPolygon(poly)
                if self.kind=='band':
                    shape=QPolygonF([QPointF(X(r[0]),Y(r[1]+r[3])) for r in pts]+[QPointF(X(r[0]),Y(r[1]-r[3])) for r in reversed(pts)])
                    shade=QColor(c);shade.setAlpha(42);p.setPen(Qt.PenStyle.NoPen);p.setBrush(shade);p.drawPolygon(shape)
                pen=QPen(c,1.9 if len(self.data)<7 else 1.25)
                if name.startswith('B · '):pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen);p.setBrush(Qt.BrushStyle.NoBrush)
                if self.kind=='scatter':
                    p.setPen(QPen(c,4,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawPoints(line)
                else:
                    p.setBrush(c)
                    for part in [*segments,line]:
                        p.drawPolyline(part);p.drawEllipse(part.last(),2.6,2.6)
            if self.hot:
                p.setPen(QPen(gray,1,Qt.PenStyle.DashLine));p.drawLine(int(self.hot[0]),y0,int(self.hot[0]),y0+dy)
                p.setBrush(QColor(ui.color(ui.WHITE)))
                if self.comparison:
                    for x,y,_ in self.hits:
                        if x==self.hot[0]:p.drawEllipse(QPointF(x,y),4,4)
                else:p.drawEllipse(QPointF(*self.hot),4,4)
        finally:p.end()

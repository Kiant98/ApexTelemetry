"""Native Qt charts shared by country trends and multi-workspace comparisons."""
from i18n import display,choose
from PySide6.QtWidgets import QWidget,QSizePolicy,QToolTip
from PySide6.QtGui import QColor,QPen,QPainter,QFont,QPolygonF
from PySide6.QtCore import QPointF,Qt,QRectF,Signal
import math
from analysis_core import ordinal,date_key
from labels import NAMES
from widgets import axis_options
from chart_styles import StyleEditor,series_keys,style_for,ink,legend,paint_series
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

def country_subject(tag,widget=None):
    if tag=='*TOTAL':return display('全球合计')
    if tag=='*AVG':return display('国家均值')
    while widget is not None:
        world=getattr(widget,'world',None)
        if isinstance(world,dict):
            for row in world.get('rows',()):
                if row.get('tag')==tag:
                    name=(row.get('sample') or {}).get('name')
                    if name:return display(name)+' '+tag
                    break
            break
        widget=widget.parentWidget()
    return (display(NAMES.get(tag,''))+' '+str(tag)).strip() if tag else ''

class Plot(QWidget):
    """Line: (date,value[,sigma]), scatter: (x,y,date), bars: (name,value)."""
    interval=Signal(str,str)
    data_changed=Signal()
    def _scales(self):
        return tuple(min(self.zoom,limit) for limit in self.limits)
    def _move_view(self,x,y):
        sx,sy=self._scales()
        self.origin=(min(max(0,x),1-1/sx),min(max(0,y),1-1/sy))
        if self.hot is not None:QToolTip.hideText()
        self.hot=None
        self.update()
    def reset_zoom(self):
        self.zoom=1.
        self.pan=None
        self.anchor=None
        self.unsetCursor()
        self.zoom_button.setText('100%')
        self._move_view(0,0)
    def zoom_at(self,steps,point=None):
        if not self.data or not self.area.isValid():return
        box=self.area
        point=box.center() if point is None else point
        fx=max(0,min(1,(point.x()-box.left())/box.width()))
        fy=max(0,min(1,(point.y()-box.top())/box.height()))
        # Coordinates are fractions of the configured axes, with y measured from the top.
        old_x,old_y=self._scales()
        self.zoom=min(64.,max(self.limits),max(1.,self.zoom*1.25**max(-32,min(32,steps))))
        if self.zoom<1.000001:
            self.reset_zoom();return
        new_x,new_y=self._scales()
        self.zoom_button.setText(f'{self.zoom*100:.0f}%')
        self.anchor=None
        self._move_view(self.origin[0]+fx*(1/old_x-1/new_x),self.origin[1]+fy*(1/old_y-1/new_y))
    def wheelEvent(self,e):
        if not (e.modifiers() & Qt.KeyboardModifier.ControlModifier) or not self.data:
            e.ignore();return
        steps=e.angleDelta().y()/120 or e.pixelDelta().y()/80
        if not steps:
            e.ignore();return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.zoom_at(steps,e.position())
        e.accept()
    def keyPressEvent(self,e):
        key=e.key();keys=Qt.Key
        mods=e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        ctrl=Qt.KeyboardModifier.ControlModifier
        if mods==ctrl and key==keys.Key_K and self.candle_button.isEnabled():
            self.open_candles();return
        if mods==(ctrl|Qt.KeyboardModifier.ShiftModifier) and key==keys.Key_S and self.data:
            self.edit_styles();return
        if mods in (ctrl,ctrl|Qt.KeyboardModifier.ShiftModifier) and self.data:
            if key in (keys.Key_Equal,keys.Key_Plus):self.zoom_at(1);return
            if key==keys.Key_Minus:self.zoom_at(-1);return
            if key==keys.Key_0:self.reset_zoom();return
            if key==keys.Key_C and mods==ctrl:self.copy_chart();return
            if key in (keys.Key_Return,keys.Key_Enter):self.expand_chart();return
        if self.zoom>1 and mods==Qt.KeyboardModifier.NoModifier:
            moves={keys.Key_Left:(-1,0),keys.Key_Right:(1,0),keys.Key_Up:(0,-1),keys.Key_Down:(0,1)}
            if key in moves:
                dx,dy=moves[key];sx,sy=self._scales()
                self._move_view(self.origin[0]+dx*.15/sx,self.origin[1]+dy*.15/sy)
                return
        super().keyPressEvent(e)
    def mouseDoubleClickEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.data:
            self.anchor=None;self.expand_chart();return
        super().mouseDoubleClickEvent(e)
    def mousePressEvent(self,e):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if self.zoom>1 and e.button() in (Qt.MouseButton.RightButton,Qt.MouseButton.MiddleButton):
            self.anchor=None
            self.pan=(e.button(),e.position(),self.origin)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if self.span and e.button()==Qt.MouseButton.LeftButton:
            self.anchor=e.position().x()
    def mouseReleaseEvent(self,e):
        if self.pan and e.button()==self.pan[0]:
            self.pan=None;self.unsetCursor();return
        if e.button()!=Qt.MouseButton.LeftButton:return
        a,self.anchor=self.anchor,None
        if self.span and a is not None and abs(e.position().x()-a)>6:
            left,width,start,end=self.span
            def day(x):return game_day(start+max(0,min(1,(x-left)/width))*(end-start))
            self.interval.emit(*sorted([day(a),day(e.position().x())]))

    def __init__(self,scope='chart'):
        super().__init__()
        self.style_scope=scope
        self.candles=None
        self.candle_window=None
        self.local_styles={}
        self.preview_styles=None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.area=QRectF();self.limits=(64.,64.)
        self.zoom=1.;self.origin=(0.,0.);self.pan=None;self.anchor=None
        self.expanded=False
        self.snapshots=[]
        self.annotations=[]
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(175);self.setMouseTracking(True);self.hot=None;self.hits=[]
        self.axes={};self.kind='line'
        self.buttons=[]
        for text,slot in [(choose('智能分析','Insights'),self.analyze),('坐标轴',lambda:axis_options(self)),('100%',self.reset_zoom),
                          (choose('样式','Style'),self.edit_styles),(choose('K 线','OHLC'),self.open_candles),
                          (choose('极值','Extrema'),lambda:self.update()),('复制图',self.copy_chart)]:
            b=QToolButton(self);b.setText(display(text));b.setFixedSize(max(46,b.fontMetrics().horizontalAdvance(b.text())+10),23);b.clicked.connect(slot);self.buttons.append(b)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet('QToolButton{border:1px solid #658695;border-radius:4px;font-size:11px;} QToolButton:hover{background:#287763;color:white}')
        self.zoom_button=self.buttons[2]
        self.style_button=self.buttons[3]
        self.candle_button=self.buttons[4]
        self.markers=self.buttons[-2]
        self.markers.setCheckable(True);self.markers.setChecked(True)
        self.markers.setStyleSheet(self.markers.styleSheet()+' QToolButton:checked{background:#226e64;color:white}')
        self.markers.setToolTip(choose('标注可见样本的最高值与最低值','Label the highest and lowest visible samples'))
        self.candle_button.setToolTip(choose('按游戏日期查看开、高、低、收（Ctrl+K）','Candlesticks by game date (Ctrl+K)'))
        if scope=='candles':
            self.candle_button.hide();self.buttons.remove(self.candle_button)
        self.style_button.setToolTip(choose('自定义图表样式（Ctrl+Shift+S）','Customize chart styles (Ctrl+Shift+S)'))
        self.zoom_button.setFixedWidth(58)
        self.zoom_button.setAccessibleName(choose('重置图表缩放','Reset chart zoom'))
        self.zoom_button.setToolTip(choose('点击恢复原视图（Ctrl+0）\nCtrl+滚轮 或 Ctrl+加减键缩放\n右键拖动或方向键平移 · 双击放大查看',
                                           'Click to reset (Ctrl+0)\nCtrl+wheel or Ctrl+plus/minus to zoom\nRight-drag or use arrows to pan · Double-click to expand'))
        self.toolbar_width=sum(b.width()+4 for b in self.buttons)+4
        self.setdata([])
    def open_candles(self):
        if not self.candle_button.isEnabled():return
        from candles import CandleWindow
        if self.candle_window is None:
            self.candle_window=CandleWindow(self)
        if not self.candle_window.isVisible() or self.candle_window.isMinimized():self.candle_window.showNormal()
        self.candle_window.raise_()
        self.candle_window.activateWindow()
    def style_library(self):
        widget=self.parentWidget()
        while widget is not None:
            lib=getattr(widget,'lib',None)
            if lib is not None and hasattr(lib,'cfg') and hasattr(lib,'store'):return lib
            widget=widget.parentWidget()
    def style_settings(self):
        lib=self.style_library()
        if lib is None:return self.local_styles
        value=lib.cfg.get('chart_styles')
        return value if isinstance(value,dict) else {}
    def save_styles(self,draft):
        lib=self.style_library()
        saved=self.style_settings().copy()
        for key,settings in draft.items():
            if settings:saved[key]=settings.copy()
            else:saved.pop(key,None)
        if lib is None:
            self.local_styles.clear();self.local_styles.update(saved)
        else:
            previous=lib.cfg.copy()
            if saved:lib.cfg['chart_styles']=saved
            else:lib.cfg.pop('chart_styles',None)
            try:lib.store()
            except OSError:
                lib.cfg.clear();lib.cfg.update(previous)
                raise
        self.update()
    def edit_styles(self):
        if not self.data:return
        if self.candles:
            self.candles.edit(self);return
        dialog=StyleEditor(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
        try:dialog.exec()
        finally:
            self.preview_styles=None
            self.update()
            dialog.deleteLater()
    def series_styles(self):
        saved=self.style_settings()
        draft=self.preview_styles or {}
        return [style_for(self.kind,name,len(self.data),draft.get(key,saved.get(key)))
                for key,(name,_) in zip(self.style_keys,self.data)]
    def series_label(self,name):
        return ' · '.join(filter(None,('' if self.identified else self.subject,display(name))))
    def expand_chart(self):
        from PySide6.QtWidgets import QDialog,QVBoxLayout
        if self.expanded:
            self.window().accept();return
        if not self.data:return
        dlg=QDialog(self if QApplication.activeModalWidget() else None)
        dlg.lib=self.style_library()
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
        labels=[self.series_label(name) for name,_ in self.data]
        summary=' / '.join(labels[:2])
        if len(labels)>2:summary+=f'  +{len(labels)-2}'
        heading=display(self.title)
        if self.identified:
            summary=' · '.join(filter(None,(self.subject,heading)))
            heading=''
        dlg.setWindowTitle(' · '.join(dict.fromkeys(filter(None,(summary,heading,choose('图表快照','Chart snapshot'))))))
        dlg.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        layout=QVBoxLayout(dlg);view=Plot(self.style_scope);layout.addWidget(view)
        # The enlarged view holds the current snapshot while live sampling continues.
        for key in ('data','kind','title','comparison','monthly','breaks','colors','context','details','zoom','origin','style_keys','local_styles','candles','subject','identified'):
            setattr(view,key,getattr(self,key))
        view.markers.setChecked(self.markers.isChecked())
        view.candle_button.setEnabled(self.candle_button.isEnabled())
        view.axes=self.axes.copy();view.expanded=True
        view.zoom_button.setText(self.zoom_button.text())
        view.buttons[0].setEnabled(True)
        view.style_button.setEnabled(True)
        view.interval.connect(lambda a,b:self.interval.emit(a,b) if self.data is view.data else None)
        size=self.screen().availableGeometry()
        dlg.resize(int(size.width()*.9),int(size.height()*.85))
        self.snapshots.append(dlg)
        self.destroyed.connect(dlg.close)
        def release(_):
            if dlg in self.snapshots:self.snapshots.remove(dlg)
        dlg.finished.connect(release)
        dlg.finished.connect(self.update)
        dlg.show();view.setFocus()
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
        text.setPlainText(self.candles.report() if self.candles else report(self.data,self.kind,self.axes,self.context,self.details))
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
    def setdata(self,series,kind='line',title='',context=None,*,comparison=None,monthly=False,color_cycle=0,subject=None,identified=False):
        self.details=None
        if subject is None and isinstance(context,tuple) and len(context)>=3:
            subject=country_subject(context[2],self)
        self.subject=display(subject or '')
        self.identified=identified
        self.comparison=comparison or {}
        self.monthly=monthly
        self.breaks={}
        self.colors=[]
        self.context=[] if isinstance(context,list) else context
        if (kind in ('scatter','numeric','bar'))!=(self.kind in ('scatter','numeric','bar')):self.axes={}
        self.kind=kind;self.title=title;self.span=None;self.hot=None;self.data=[];self.hits=[]
        for idx,(name,points) in enumerate(series):
            rows=[];gaps=set()
            caption=self.series_label(name)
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
                text=extra[-1] if identified and extra and isinstance(extra[-1],str) else caption+'   '+tip
                rows.append((x,y,t,sd,text))
            if rows:
                if gaps:self.breaks[len(self.data)]=gaps
                self.colors.append(idx%color_cycle if color_cycle else len(self.data))
                self.data.append((name,rows))
                if isinstance(context,list):self.context.append(context[idx] if idx<len(context) else None)
        signature=(kind,title,monthly,self.subject,tuple(name for name,_ in self.data),self.context,self.axes.copy())
        if not self.data or signature!=getattr(self,'_signature',None):
            self.reset_zoom()
        self._signature=signature
        self.anchor=None
        self.buttons[0].setEnabled(bool(self.data))
        self.style_keys=series_keys(self.style_scope,kind,self.data)
        self.style_button.setEnabled(bool(self.data))
        self.candle_button.setEnabled(bool(self.data) and self.style_scope!='candles' and kind not in ('scatter','numeric','bar'))
        self.update()
        self.data_changed.emit()
    def mouseMoveEvent(self,e):
        if self.pan:
            button,start,origin=self.pan
            if e.buttons() & button and self.area.isValid():
                delta=e.position()-start;sx,sy=self._scales()
                self._move_view(origin[0]-delta.x()/self.area.width()/sx,origin[1]-delta.y()/self.area.height()/sy)
                return
            self.pan=None;self.unsetCursor()
        if not self.hits:return
        q=e.position()
        if self.comparison or self.candles:
            x,y,tip=min(self.hits,key=lambda p:(abs(q.x()-p[0]),abs(q.y()-p[1])))
        else:x,y,tip=min(self.hits,key=lambda p:(q.x()-p[0])**2+(q.y()-p[1])**2)
        if self.identified and not self.candles:
            matches=[text for xx,yy,text in self.hits if abs(xx-x)<.5 and abs(yy-y)<.5]
            if len(matches)>1:tip='\n\n'.join(matches)
        self.hot=(x,y);QToolTip.showText(e.globalPosition().toPoint(),tip if self.comparison else display(tip),self);self.update()
    def leaveEvent(self,e):self.hot=None;self.update()
    def draw_extrema(self,p,groups,ui):
        if not self.markers.isChecked() or self.area.height()<32:return
        p.save()
        p.setClipRect(self.area.adjusted(-2,-2,2,2))
        font=p.font();font.setPointSize(8);font.setBold(True);p.setFont(font)
        fm=p.fontMetrics();height=fm.height()+4
        occupied=[]
        for points in groups:
            if not points:continue
            high=max(points,key=lambda pt:pt[2])
            low=min(points,key=lambda pt:pt[2])
            for peak,(x,y,value,color) in enumerate([high] if high[2]==low[2] else [high,low]):
                text=number(value) if float(value).is_integer() else short(value)
                width=fm.horizontalAdvance(text)+10
                if width>self.area.width():continue
                for step in (1,-1,2,-2):
                    direction=step if peak else -step
                    top=y+(6 if direction>0 else -height-6)+(abs(step)-1)*(height+3)*(1 if direction>0 else -1)
                    left=max(self.area.left(),min(x-width/2,self.area.right()-width))
                    rect=QRectF(left,top,width,height)
                    if not self.area.contains(rect) or any(rect.intersects(other) for other in occupied):continue
                    occupied.append(rect.adjusted(-3,-2,3,2))
                    self.annotations.append((x,y,value))
                    p.setPen(QPen(color,1));p.setBrush(color)
                    point=QPointF(x,y)
                    p.drawEllipse(point,2.5,2.5)
                    p.drawLine(point,rect.center())
                    p.setBrush(QColor(ui.color('#151e26')))
                    p.drawRoundedRect(rect,4,4)
                    p.setPen(QColor(ui.color(ui.WHITE)))
                    p.drawText(rect,Qt.AlignmentFlag.AlignCenter,text)
                    break
        p.restore()
    def paintEvent(self,e):
        import desktop as ui
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(),QColor(ui.color('#151e26')))
            gray=QColor(ui.color(ui.GRAY));p.setPen(gray);p.setFont(QFont('Microsoft YaHei UI',9))
            self.hits=[];self.annotations=[]
            if not self.data:
                self.area=QRectF()
                p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,display('当前范围没有可用样本'));return
            styles=self.series_styles()
            colors=[ink(s,self.colors[i],ui.LIGHT) for i,s in enumerate(styles)]
            w=self.width();h=self.height();fm=p.fontMetrics();sx=8;top=19
            opt=self.axes
            title='   ·   '.join(s for s in [self.title,'X '+opt['xlabel'] if 'xlabel' in opt else '', 'Y '+opt['ylabel'] if 'ylabel' in opt else ''] if s)
            if self.identified and self.subject:title=title+'   ·   '+self.subject
            if title or len(self.data)>1 or fm.horizontalAdvance(self.series_label(self.data[0][0]))+48>w-self.toolbar_width:
                p.drawText(8,top,display(fm.elidedText(display(title),Qt.TextElideMode.ElideRight,max(0,w-self.toolbar_width-12))));top+=21
            if self.candles:
                self.candles.legend(p,top,w,ui)
            for i,(name,_) in enumerate(self.data if not self.candles else ()):
                caption=fm.elidedText(self.series_label(name),Qt.TextElideMode.ElideMiddle,max(10,min(460,w-90)));width=fm.horizontalAdvance(caption)+49
                if sx+width>w-40:
                    if top>=min(160 if self.expanded else 80,h*.28):p.drawText(sx,top,display(f'+{len(self.data)-i}'));break
                    sx=8;top+=20
                legend(p,sx,top-5,styles[i],colors[i],self.kind=='bar')
                p.setPen(QColor(ui.color(ui.WHITE)));p.drawText(sx+33,top,display(caption));sx+=width
            numeric=self.kind in ('scatter','numeric')
            date=not numeric and self.kind!='bar'
            xdiv=opt.get('xdiv',1) if numeric else 1
            ydiv=opt.get('ydiv',1)
            series=[(name,[(x/xdiv,y/ydiv,t,sd/ydiv,tip) for x,y,t,sd,tip in points]) for name,points in self.data]
            rows=[r for _,points in series for r in points]
            left=min(rows,key=lambda r:r[0]);right=max(rows,key=lambda r:r[0]);a,b=left[0],right[0]
            lo=min(r[1]-r[3] for r in rows);hi=max(r[1]+r[3] for r in rows)
            if self.candles:
                a,b,lo,hi=self.candles.bounds(ydiv)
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
            whole=all(float(y).is_integer() and float(sd).is_integer() for _,y,_,sd,_ in rows)
            if self.candles:whole=self.candles.whole(ydiv)
            whole_x=numeric and all(float(r[0]).is_integer() for r in rows)
            def limit(low,high,minimum):
                # Keep at least one date/category or whole unit and avoid rounding
                # both ends to the same number at large coordinate magnitudes.
                minimum=max(minimum,4*math.ulp(max(abs(low),abs(high))))
                return max(1.,min(64.,(high-low)/minimum))
            self.limits=(limit(a,b,1 if not numeric or whole_x else 0),limit(lo,hi,1 if whole else 0))
            if self.zoom>1:
                sx,sy=self._scales()
                left,top_offset=self.origin
                left=min(left,1-1/sx);top_offset=min(top_offset,1-1/sy)
                xspan=b-a;yspan=hi-lo
                a+=left*xspan;b=a+xspan/sx
                hi-=top_offset*yspan;lo=hi-yspan/sy
            steps=min(5,max(2,int((h-top-35)/43)))
            step=opt.get('ystep',(hi-lo)/steps)
            if whole:
                step=max(1,math.ceil(step))
                base=math.ceil(lo)
            else:base=lo
            if (self.comparison or self.candles) and 'ystep' not in opt and step>0:
                unit=10**math.floor(math.log10(step))
                step=next(v*unit for v in (1,2,2.5,5,10) if v*unit>=step)
                if whole:step=math.ceil(step)
                base=math.ceil(lo/step)*step
            step*=max(1,math.ceil((hi-lo)/step/40))
            ys=[base+i*step for i in range(1+math.floor((hi-base)/step+1e-9))] or [base]
            ticks=[tick(v,whole) for v in ys]
            x0=14+max(fm.horizontalAdvance(s) for s in ticks);y0=top+20
            if self.zoom>1 and self.area.isValid():x0=max(x0,int(self.area.left()))
            dx=max(20,w-x0-20);dy=max(12,h-y0-36)
            self.area=QRectF(x0,y0,dx,dy)
            self.bounds=(a,b,lo,hi)
            def X(v):return x0+dx*(v-a)/(b-a)
            def Y(v):return y0+dy*(hi-v)/(hi-lo)
            marks=[[] for _ in series]
            for i,lab in enumerate(ticks):
                yy=round(Y(ys[i]));p.setPen(QColor(ui.color('#2b3b47')));p.drawLine(x0,yy,w-20,yy)
                p.setPen(gray);p.drawText(x0-fm.horizontalAdvance(lab)-10,yy+4,display(lab))
            if self.kind=='bar':
                groups=max(1,b-a);period=max(1,int(opt.get('xstep',math.ceil(groups*55/dx))))
                width=min(90*self._scales()[0],.78*dx/groups)/len(series)
                labelled=set()
                for i,(_,points) in enumerate(series):
                    for x,y,t,_,tip in points:
                        xx=X(x)+(i-(len(series)-1)/2)*width
                        if xx+width/2<x0 or xx-width/2>x0+dx:continue
                        v0=max(y0,min(y0+dy,Y(0)));yy=max(y0,min(y0+dy,Y(y)))
                        bw=max(1,width*styles[i]['bar_width']/100)
                        bar_top=min(yy,v0)
                        if y==0 and lo<=0<=hi:bar_top=min(bar_top,self.area.bottom()-1)
                        rect=QRectF(xx-bw/2,bar_top,bw,max(1,abs(yy-v0))).intersected(self.area)
                        if not rect.isEmpty():
                            color=colors[i] if len(series)>1 else ink(styles[i],int(x),ui.LIGHT)
                            p.fillRect(rect,color)
                            if lo<=y<=hi:marks[i].append((rect.center().x(),yy,y,color))
                            self.hits.append((rect.center().x(),yy,tip))
                        if a<=x<=b and x not in labelled and x%period==0:
                            labelled.add(x)
                            txt=fm.elidedText(display(str(t)),Qt.TextElideMode.ElideLeft,int(max(45,dx/groups-4)))
                            p.drawText(int(X(x)-fm.horizontalAdvance(txt)/2),h-11,display(txt))
                self.draw_extrema(p,marks,ui)
                return
            xstep=opt.get('xstep',(b-a)/max(1,int(dx/120)))
            if date:self.span=(x0,dx,a,b)
            if date or whole_x:xstep=max(1,math.ceil(xstep))
            xstep*=max(1,math.ceil((b-a)/xstep/60))
            if self.candles and 'xstep' not in opt:
                self.candles.ticks(p,fm,X,a,b,w,h,y0+dy)
            month_ticks=self.monthly and 'xstep' not in opt and (self.zoom==1 or b-a>=60)
            if month_ticks:
                positions=sorted({r[0] for r in rows if a<=r[0]<=b})
                month_ticks=bool(positions)
            if not month_ticks:
                positions=[(math.ceil(a) if whole_x or date else a)+ix*xstep for ix in range(1+int((b-a)/xstep+1e-9))]
            last_label=-math.inf
            for ix,value in enumerate(() if self.candles and 'xstep' not in opt else positions):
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
            pad=max(3,max(max(s['size'],s['width']) for s in styles)/2)
            p.setClipRect(self.area.adjusted(-pad,-pad,pad,pad))
            if self.candles:
                self.candles.paint(p,self,X,Y,ydiv,ui)
                for bar in self.candles.bars:
                    if a<=bar.center<=b:
                        for value in (bar.high/ydiv,bar.low/ydiv):
                            if lo<=value<=hi:marks[0].append((X(bar.center),Y(value),value,gray))
            for i,(name,pts) in enumerate(series if not self.candles else ()):
                line=QPolygonF();segments=[];gaps=self.breaks.get(i,())
                first=0
                for index,(x,y,t,sd,tip) in enumerate(pts):
                    xx=X(x);yy=Y(y)
                    if index in gaps:
                        segments.append((line,first,index));line=QPolygonF();first=index
                    line.append(QPointF(xx,yy))
                    if a<=x<=b and lo<=y<=hi:
                        marks[i].append((xx,yy,y,colors[i]))
                        if t in self.comparison:tip=(self.subject+'\n' if self.subject else '')+self.comparison[t]
                        self.hits.append((xx,yy,tip))
                segments.append((line,first,len(pts)))
                for part,start,end in segments:
                    band=None
                    if self.kind=='band':
                        sub=pts[start:end]
                        band=QPolygonF([QPointF(X(r[0]),Y(r[1]+r[3])) for r in sub]+[QPointF(X(r[0]),Y(r[1]-r[3])) for r in reversed(sub)])
                    paint_series(p,part,styles[i],colors[i],Y(lo),band)
            self.draw_extrema(p,marks,ui)
            if self.hot:
                p.setPen(QPen(gray,1,Qt.PenStyle.DashLine));p.drawLine(int(self.hot[0]),y0,int(self.hot[0]),y0+dy)
                p.setBrush(QColor(ui.color(ui.WHITE)))
                if self.comparison:
                    for x,y,_ in self.hits:
                        if x==self.hot[0]:p.drawEllipse(QPointF(x,y),4,4)
                else:p.drawEllipse(QPointF(*self.hot),4,4)
        finally:p.end()

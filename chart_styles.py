"""Visual settings for the native charts. The original samples stay untouched."""
import json
import math
import re
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox,
    QVBoxLayout, QWidget)
from i18n import choose, display

PENS = dict(solid=Qt.PenStyle.SolidLine, dash=Qt.PenStyle.DashLine,
            dot=Qt.PenStyle.DotLine, dashdot=Qt.PenStyle.DashDotLine,
            dashdotdot=Qt.PenStyle.DashDotDotLine)
PALETTES = (('#61e3be','#76adff','#fabb60','#c4a2ff','#ff829f','#62dbe5'),
            ('#007b67','#2e65be','#c16710','#8650bd','#ce4167','#147c93'))

def palette_color(index,light):
    if index<6:return QColor(PALETTES[light][index])
    return QColor.fromHsv(index*137%360,165,155 if light else 235)

def series_keys(scope,kind,data):
    counts={}
    keys=[]
    for name,_ in data:
        n=counts.get(name,0)
        keys.append(json.dumps([scope,kind,name,n],ensure_ascii=False))
        counts[name]=n+1
    return keys

def style_for(kind,name,count,settings):
    style=dict(shape={'step':'step','scatter':'points'}.get(kind,'line'),
               pen='dash' if name.startswith('B · ') else 'solid',
               width=1.9 if count<7 else 1.25,opacity=100,
               marker='circle' if kind=='scatter' else 'last',size=4 if kind=='scatter' else 5,
               fill={'area':20,'band':16}.get(kind,0),bar_width=92,color=None)
    if isinstance(settings,dict):
        for key,allowed in [('shape',('line','step','smooth','points')),('pen',PENS),
                            ('marker',('last','none','circle','square','diamond','triangle'))]:
            if isinstance(settings.get(key),str) and settings[key] in allowed:style[key]=settings[key]
        for key,low,high in [('width',.5,12),('opacity',5,100),('size',2,20),('fill',0,100),('bar_width',10,100)]:
            v=settings.get(key)
            if type(v) in (float,int) and low<=v<=high:style[key]=v if key=='width' else int(v)
        color=settings.get('color')
        if isinstance(color,str) and re.fullmatch('#[0-9a-fA-F]{6}',color):style['color']=color
    if kind=='scatter':style['shape']='points'
    if style['shape']=='points' and style['marker'] in ('none','last'):style['marker']='circle'
    return style

def ink(style,index,light):
    c=QColor(style['color']) if style['color'] else palette_color(index,light)
    c.setAlphaF(style['opacity']/100)
    return c

def line_path(points,shape):
    path=QPainterPath(points.first())
    if shape=='smooth' and len(points)>2:
        # Monotone Hermite segments. Limit tangents to adjacent slopes so the
        # drawing never introduces an artificial peak between observations.
        slopes=[]
        for i in range(1,len(points)):
            a,b=points[i-1],points[i]
            dx=b.x()-a.x()
            slopes.append((b.y()-a.y())/dx if dx>0 else 0.)
        tangents=[slopes[0]]
        for u,v in zip(slopes,slopes[1:]):
            tangents.append(math.copysign(min(abs(u),abs(v)),u) if u*v>0 else 0.)
        tangents.append(slopes[-1])
        for i in range(1,len(points)):
            a,b=points[i-1],points[i]
            dx=(b.x()-a.x())/3
            if dx<=0:path.lineTo(b)
            else:path.cubicTo(a+QPointF(dx,dx*tangents[i-1]),b-QPointF(dx,dx*tangents[i]),b)
    elif shape=='step':
        for i in range(1,len(points)):
            path.lineTo(points[i].x(),points[i-1].y())
            path.lineTo(points[i])
    else:
        for i in range(1,len(points)):path.lineTo(points[i])
    return path

def marker(p,point,kind,size):
    r=size/2
    if kind=='square':p.drawRect(QRectF(point.x()-r,point.y()-r,size,size))
    elif kind in ('diamond','triangle'):
        corners=[(0,-r),(r,0),(0,r),(-r,0)] if kind=='diamond' else [(0,-r),(r,r),(-r,r)]
        p.drawPolygon(QPolygonF([point+QPointF(x,y) for x,y in corners]))
    else:p.drawEllipse(point,r,r)

def paint_series(p,points,style,c,bottom,band=None):
    if not points:return
    shape=style['shape']
    p.setBrush(Qt.BrushStyle.NoBrush)
    if style['fill'] and band is not None:
        shade=QColor(c);shade.setAlphaF(c.alphaF()*style['fill']/100)
        p.setBrush(shade);p.setPen(Qt.PenStyle.NoPen);p.drawPolygon(band)
    if shape!='points':
        path=line_path(points,shape) if shape!='line' or (style['fill'] and band is None) else None
        if style['fill'] and band is None:
            shade=QColor(c);shade.setAlphaF(c.alphaF()*style['fill']/100)
            area=QPainterPath(path)
            area.lineTo(points.last().x(),bottom)
            area.lineTo(points.first().x(),bottom)
            area.closeSubpath()
            p.fillPath(area,shade)
        pen=QPen(c,style['width'],PENS[style['pen']])
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen);p.setBrush(Qt.BrushStyle.NoBrush)
        if path is None:p.drawPolyline(points)
        else:p.drawPath(path)
    kind=style['marker']
    p.setBrush(c);p.setPen(Qt.PenStyle.NoPen)
    if kind=='last' or (kind=='none' and len(points)==1):
        marker(p,points.last(),'circle',style['size'])
    elif kind=='circle':
        p.setPen(QPen(c,style['size'],Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawPoints(points)
    elif kind!='none':
        for point in points:marker(p,point,kind,style['size'])

def legend(p,x,y,style,c,bar):
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(c)
    if bar:
        p.drawRoundedRect(QRectF(x,y-4,23,8),2,2)
        return
    if style['shape']!='points':
        sample=QPen(c,min(3.,style['width']),PENS[style['pen']])
        sample.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(sample)
        p.drawLine(QPointF(x,y),QPointF(x+26,y))
    if style['marker'] not in ('none','last'):
        p.setPen(Qt.PenStyle.NoPen)
        marker(p,QPointF(x+5,y),style['marker'],min(10,style['size']))

class Preview(QWidget):
    def __init__(self,editor):
        super().__init__(editor)
        self.editor=editor
        self.setFixedHeight(92)
    def paintEvent(self,event):
        import desktop
        e=self.editor;i=e.series.currentIndex()
        if i<0:return
        style=e.resolved(i)
        c=ink(style,e.colors[i],desktop.LIGHT)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(),QColor(desktop.color('#151e26')))
            w=self.width()
            p.setPen(QColor(desktop.color('#2b3b47')))
            for y in (22,46,70):p.drawLine(0,y,w,y)
            heights=(68,40,52,16,31,20)
            if e.kind=='bar':
                for n,y in enumerate(heights):
                    width=w/6*style['bar_width']/100
                    p.fillRect(QRectF((n+.5)*w/6-width/2,y,width,86-y),c)
                return
            pts=[QPointF(16+j*(w-32)/5,y) for j,y in enumerate(heights)]
            band=None
            if e.kind=='band':
                band=QPolygonF([pt-QPointF(0,10) for pt in pts]+[pt+QPointF(0,10) for pt in reversed(pts)])
            paint_series(p,QPolygonF(pts),style,c,86,band)

class StyleEditor(QDialog):
    def __init__(self,plot):
        super().__init__(plot)
        self.setWindowTitle(choose('图表样式','Chart styles'))
        self.setMinimumWidth(510)
        self.plot=plot
        self.keys=list(plot.style_keys)
        self.kind=plot.kind
        self.names=[s[0] for s in plot.data]
        self.colors=plot.colors[:]
        stored=plot.style_settings()
        self.draft={k:dict(stored[k]) if isinstance(stored.get(k),dict) else {} for k in self.keys}
        self.fields={}
        layout=QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16);layout.setSpacing(12)
        from metric_menu import MetricMenu
        from metric_groups import series_groups
        self.series=MetricMenu(group=series_groups(self.names),flat_limit=12)
        self.series.setMinimumContentsLength(16)
        self.series.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for i,name in enumerate(self.names):self.series.addItem(f'{i+1}   ·   '+display(name),i)
        layout.addWidget(self.series)
        self.preview=Preview(self);layout.addWidget(self.preview)
        form=QFormLayout();layout.addLayout(form)
        form.setVerticalSpacing(9);form.setHorizontalSpacing(18)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.color_button=QPushButton()
        self.color_button.clicked.connect(self.pick_color)
        palette=QHBoxLayout();palette.setSpacing(4);palette.addWidget(self.color_button,1)
        for color in ('#008a78','#3979e7','#ed8835','#a06fe3','#e24766','#21bdda'):
            b=QPushButton();b.setFixedSize(25,25);b.setToolTip(color)
            b.setAccessibleName(color)
            b.setStyleSheet(f'QPushButton{{background:{color};min-height:0;padding:0;border:1px solid #8899aa;border-radius:5px}} QPushButton:hover{{border:2px solid white}}')
            b.clicked.connect(lambda _,value=color:self.edit('color',value))
            palette.addWidget(b)
        auto=QPushButton(choose('自动','Auto'));palette.addWidget(auto)
        auto.clicked.connect(lambda:self.edit('color',None))
        form.addRow(choose('颜色','Color'),palette)
        def choices(key,title,options):
            box=QComboBox()
            for code,cn,en in options:box.addItem(choose(cn,en),code)
            box.currentIndexChanged.connect(lambda:self.edit(key,box.currentData()))
            form.addRow(title,box);self.fields[key]=box
        def spin(key,title,lo,hi,unit=' px'):
            field=QDoubleSpinBox() if key=='width' else QSpinBox()
            if key=='width':field.setDecimals(2);field.setSingleStep(.25)
            field.setRange(lo,hi);field.setSuffix(unit)
            field.valueChanged.connect(lambda v:self.edit(key,v))
            form.addRow(title,field);self.fields[key]=field
        if self.kind=='bar':
            spin('bar_width',choose('柱宽','Bar width'),10,100,'%')
        else:
            if self.kind!='scatter':
                choices('shape',choose('曲线类型','Curve'),[
                    ('line','折线','Straight'),('smooth','平滑曲线','Smooth'),
                    ('step','阶梯线','Step'),('points','仅数据点','Points only')])
                choices('pen',choose('线型','Line style'),[
                    ('solid','实线','Solid'),('dash','虚线','Dashed'),('dot','点线','Dotted'),
                    ('dashdot','点划线','Dash-dot'),('dashdotdot','双点划线','Dash-dot-dot')])
                spin('width',choose('线条粗细','Line width'),.5,12)
            markers=[('circle','圆形','Circle'),('square','方形','Square'),
                     ('diamond','菱形','Diamond'),('triangle','三角形','Triangle')]
            if self.kind!='scatter':markers=[('last','仅末点','Last point'),('none','不显示','None')]+markers
            choices('marker',choose('数据点','Markers'),markers)
            spin('size',choose('数据点大小','Marker size'),2,20)
            if self.kind!='scatter':
                spin('fill',choose('标准差带不透明度','Band opacity') if self.kind=='band' else
                     choose('曲线下方填充','Area fill'),0,100,'%')
        spin('opacity',choose('整体不透明度','Opacity'),5,100,'%')
        hint=QLabel(choose('上方为示意图。保存后，本页同类图表中的同名系列会沿用此样式。',
                           'Preview uses sample data. Styles are saved by page, chart type and series name.'))
        hint.setWordWrap(True);layout.addWidget(hint)
        actions=QHBoxLayout();layout.addLayout(actions)
        reset=QPushButton(choose('恢复默认','Reset series'));actions.addWidget(reset)
        reset.clicked.connect(self.reset_current)
        self.apply_all=QPushButton(choose('应用到全部系列','Apply to all series'))
        self.apply_all.setVisible(len(self.keys)>1)
        self.apply_all.clicked.connect(self.copy_all);actions.addWidget(self.apply_all)
        actions.addStretch()
        cancel=QPushButton(choose('取消','Cancel'));cancel.clicked.connect(self.reject);actions.addWidget(cancel)
        save=QPushButton(choose('保存','Save'));save.clicked.connect(self.accept)
        save.setDefault(True);save.setObjectName('main');actions.addWidget(save)
        self.series.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def resolved(self,i):
        return style_for(self.kind,self.names[i],len(self.keys),self.draft[self.keys[i]])

    def refresh(self):
        import desktop
        i=self.series.currentIndex();style=self.resolved(i)
        self.series.setToolTip(self.series.currentText())
        c=ink(style,self.colors[i],desktop.LIGHT)
        fg='#101820' if .299*c.red()+.587*c.green()+.114*c.blue()>148 else '#ffffff'
        self.color_button.setStyleSheet(f'background:{c.name()};color:{fg};font-weight:bold')
        self.color_button.setText(('' if style['color'] else choose('自动 ','Auto '))+c.name().upper())
        self.color_button.setToolTip(choose('选择颜色或输入十六进制色值','Choose a color or enter a hex value'))
        for key,field in self.fields.items():
            field.blockSignals(True)
            if isinstance(field,QComboBox):field.setCurrentIndex(field.findData(style[key]))
            else:field.setValue(style[key])
            field.blockSignals(False)
            if key in ('pen','width'):field.setEnabled(style['shape']!='points')
            if key=='fill':field.setEnabled(style['shape']!='points' or self.kind=='band')
            if key=='size':field.setEnabled(style['marker']!='none')
            if key=='marker' and self.kind!='scatter':
                for j in (0,1):field.model().item(j).setEnabled(style['shape']!='points')
        self.preview.update()
        self.plot.preview_styles=self.draft
        self.plot.update()

    def edit(self,key,value):
        settings=self.draft[self.keys[self.series.currentIndex()]]
        if value is None:settings.pop(key,None)
        else:settings[key]=value
        self.refresh()

    def pick_color(self):
        import desktop
        i=self.series.currentIndex()
        initial=ink(self.resolved(i),self.colors[i],desktop.LIGHT)
        color=QColorDialog.getColor(initial,self,choose('选择颜色','Choose color'),
                                    QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if color.isValid():self.edit('color',color.name())

    def reset_current(self):
        self.draft[self.keys[self.series.currentIndex()]]={}
        self.refresh()

    def copy_all(self):
        settings=self.draft[self.keys[self.series.currentIndex()]]
        self.draft={k:settings.copy() for k in self.keys}
        self.refresh()

    def accept(self):
        try:self.plot.save_styles(self.draft)
        except OSError as e:
            QMessageBox.warning(self,choose('无法保存样式','Could not save styles'),str(e))
            return
        super().accept()

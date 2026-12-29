"""Candlesticks from actual observations on the 365-day game calendar."""
from dataclasses import dataclass
from functools import lru_cache
import math
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer,QSignalBlocker
from PySide6.QtGui import QColor,QPen,QPainterPath
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QCheckBox,QComboBox,QSplitter,QDialogButtonBox,QFormLayout,QSpinBox,QColorDialog,QMessageBox)
from analysis_core import ordinal
from graphs import Plot,game_day,number
from i18n import choose as tr,display
from metric_menu import MetricMenu
from metric_groups import series_groups

PERIODS=(('day','日 K','Day'),('week','周 K','Week'),('month','月 K','Month'),
         ('quarter','季 K','Quarter'),('year','年 K','Year'))
EPOCH=ordinal('1936.01.01')
WINDOWS=(5,10,20)


@lru_cache(maxsize=16384)
def period(day,kind):
    """Inclusive bounds and a compact label. Weeks never restart at New Year."""
    if kind=='day':return day,day,game_day(day)
    if kind=='week':
        start=day-(day-EPOCH)%7
        return start,start+6,game_day(start)
    year,month,_=map(int,game_day(day).split('.'))
    size={'month':1,'quarter':3,'year':12}[kind]
    month=(month-1)//size*size+1
    start=ordinal(f'{year}.{month:02}.01')
    end=ordinal(f'{year+1}.01.01' if month+size>12 else f'{year}.{month+size:02}.01')-1
    label={'month':f'{year}.{month:02}','quarter':f'{year} Q{(month-1)//3+1}','year':str(year)}
    return start,end,label[kind]


@dataclass(frozen=True)
class Bar:
    start:int
    end:int
    label:str
    first:str
    last:str
    count:int
    open:float
    high:float
    low:float
    close:float
    averages:tuple

    @property
    def center(self):return (self.start+self.end)/2
    @property
    def change(self):return self.close-self.open


def aggregate(rows,kind,interval=None):
    # Rows contain the same observations as the source chart, never interpolated pixels or ±sigma.
    grouped={}
    for day,value,stamp,*_ in rows:
        if value is None or not math.isfinite(value):continue
        if interval and not interval[0]<=day<=interval[1]:continue
        grouped.setdefault(period(day,kind),[]).append((day,str(stamp),value))
    bars=[];closes=[]
    for (start,end,label),items in sorted(grouped.items()):
        items.sort(key=lambda r:r[:2])
        values=[r[2] for r in items]
        if bars and start!=bars[-1].end+1:closes.clear()
        closes.append(values[-1])
        averages=tuple(math.fsum(closes[-n:])/n if len(closes)>=n else None for n in WINDOWS)
        bars.append(Bar(start,end,label,items[0][1],items[-1][1],len(items),
                        values[0],max(values),min(values),values[-1],averages))
    return bars


def summary(bar):
    values=(bar.open,bar.high,bar.low,bar.close,bar.change)
    labels=tr(('开','高','低','收','变化'),('O','H','L','C','Δ'))
    return '    '.join(f'{key} {number(v)}' for key,v in zip(labels,values))


class Layer:
    def __init__(self,bars,title,averages,style):
        self.bars=bars
        self.title=title
        self.averages=averages
        self.style=style

    def bounds(self,div):
        low=min(b.low for b in self.bars)/div
        high=max(b.high for b in self.bars)/div
        pad=(high-low)*.07 if high>low else 1
        return self.bars[0].start-.5,self.bars[-1].end+.5,low-pad,high+pad

    def whole(self,div):
        return all((v/div).is_integer() for b in self.bars for v in (b.open,b.high,b.low,b.close))

    def colors(self,ui):
        return [QColor(self.style[k]) for k in ('rise','fall')]+[QColor(ui.color(ui.GRAY))]

    def lines(self,ui):
        palette=('#2369c7','#9953bf','#b36700') if ui.LIGHT else ('#72baff','#cf96fa','#ffcf62')
        return [(i,'MA'+str(n),QColor(palette[i])) for i,n in enumerate(WINDOWS) if n in self.averages]

    def legend(self,p,top,width,ui):
        x=9
        labels=tr(('上涨','下跌','持平','单样本'),('Up','Down','Flat','Single'))
        colors=self.colors(ui)
        for i,(text,c) in enumerate([*zip(labels,colors+[colors[2]]),*((key,c) for _,key,c in self.lines(ui))]):
            size=p.fontMetrics().horizontalAdvance(text)+34
            if x+size>width:break
            p.setPen(QPen(c,1.8))
            if i<2:p.fillRect(x,top-10,11,10,c)
            elif i==3:
                p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(QPointF(x+5,top-5),3,3)
            else:p.drawLine(x,top-5,x+12,top-5)
            p.setPen(QColor(ui.color(ui.WHITE)));p.drawText(x+17,top,text);x+=size

    def ticks(self,p,fm,X,a,b,w,h,bottom):
        previous=-1000
        for bar in self.bars:
            if a<=bar.center<=b:
                ww=fm.horizontalAdvance(bar.label)
                x=round(X(bar.center));left=max(1,min(x-ww//2,w-ww-4))
                if left<previous+15:continue
                p.drawLine(x,bottom,x,bottom+4);p.drawText(left,h-11,bar.label)
                previous=left+ww

    def paint(self,p,plot,X,Y,div,ui):
        rise,fall,flat=self.colors(ui)
        lines=self.lines(ui)
        p.setClipRect(plot.area.adjusted(-2,-3,2,3))
        a,b,lo,hi=plot.bounds
        for bar in self.bars:
            if not a<=bar.center<=b or bar.high/div<lo or bar.low/div>hi:continue
            x=X(bar.center)
            width=max(1,min(48,(X(bar.end+.5)-X(bar.start-.5))*self.style['width']/100))
            color=rise if bar.change>0 else fall if bar.change<0 else flat
            def scale(value):return max(plot.area.top()-5,min(plot.area.bottom()+5,Y(value/div)))
            op,close=scale(bar.open),scale(bar.close)
            p.setPen(QPen(color,1.4))
            if bar.count==1:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(x,close),min(3,width/2),min(3,width/2))
            else:
                p.drawLine(QPointF(x,scale(bar.high)),QPointF(x,scale(bar.low)))
                if abs(op-close)<1:
                    p.drawLine(QPointF(x-width/2,close),QPointF(x+width/2,close))
                else:p.fillRect(QRectF(x-width/2,min(op,close),width,abs(op-close)),color)
            count=tr(f'{bar.count} 个样本',f'{bar.count} samples')
            tip=f'{self.title}\n{bar.label}    {count}\n{bar.first}  →  {bar.last}\n{summary(bar)}'
            for i,key,_ in lines:
                if bar.averages[i] is not None:tip+=f'\n{key}   {number(bar.averages[i])}'
            plot.hits.append((x,max(plot.area.top(),min(plot.area.bottom(),close)),tip))
        for i,key,color in lines:
            path=QPainterPath();last=None
            for bar in self.bars:
                v=bar.averages[i]
                if v is None:continue
                point=QPointF(X(bar.center),Y(v/div))
                if last==bar.start-1:path.lineTo(point)
                else:path.moveTo(point)
                last=bar.end
            p.setPen(QPen(color,1.7));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)

    def report(self):
        bars=self.bars;multi=[b for b in bars if b.count>1]
        up=sum(b.change>0 for b in multi);down=sum(b.change<0 for b in multi)
        diff=number(bars[-1].close-bars[0].open)
        hi=max(bars,key=lambda b:b.high);lo=min(bars,key=lambda b:b.low)
        out=[self.title,f'{bars[0].first}  →  {bars[-1].last}',
             tr(f'首末净变化 {diff}，共 {len(bars)} 个有记录的周期。',f'Net change {diff} across {len(bars)} observed periods.'),
             tr(f'最高 {number(hi.high)}（{hi.label}），最低 {number(lo.low)}（{lo.label}）。',
                f'High {number(hi.high)} ({hi.label}), low {number(lo.low)} ({lo.label}).'),
             tr(f'周期内上涨 {up}，下跌 {down}，持平 {len(multi)-up-down}，单样本 {len(bars)-len(multi)}。',
                f'Within periods: {up} up, {down} down, {len(multi)-up-down} flat, {len(bars)-len(multi)} single samples.')]
        if multi:
            big=max(multi,key=lambda b:b.high-b.low)
            out.append(tr(f'波动范围最大的周期为 {big.label}，高低差 {number(big.high-big.low)}。',
                          f'Widest observed range: {number(big.high-big.low)} in {big.label}.'))
        else:out.append(tr('每个周期仅有一个样本，请改用更长周期观察波动。','Use longer periods to see changes within each period.'))
        out.append(tr('仅统计来源图中的有效值。采样之间的峰谷未知，单样本不计入涨跌。','Only observed values are counted. Extremes between samples are unknown. Single samples do not count as up, down or flat.'))
        return '\n\n'.join(out)

    def edit(self,plot):
        d=QDialog(plot);d.setWindowTitle(tr('K 线样式','Candlestick style'));form=QFormLayout(d)
        draft=self.style.copy()
        def pick(key,button):
            c=QColorDialog.getColor(QColor(draft[key]),d)
            if c.isValid():draft[key]=c.name();button.setText(c.name())
        for key,name in [('rise',tr('上涨颜色','Up color')),('fall',tr('下跌颜色','Down color'))]:
            btn=QPushButton(draft[key]);form.addRow(name,btn)
            btn.clicked.connect(lambda _,k=key,b=btn:pick(k,b))
        width=QSpinBox();width.setRange(10,95);width.setSuffix('%');width.setValue(draft['width'])
        form.addRow(tr('实体宽度','Body width'),width)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);form.addRow(buttons)
        if d.exec():
            draft['width']=width.value()
            try:plot.save_styles({'candlesticks':draft})
            except OSError as exc:QMessageBox.warning(plot,tr('无法保存样式','Could not save styles'),str(exc))
            else:self.style.update(draft);plot.update()
        d.deleteLater()


class CandleWindow(QDialog):
    """One live view per source chart. Never queries the game or writes observations."""
    def __init__(self,source):
        super().__init__(source)
        from atlas import grid
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,source.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen))
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle(tr('K 线分析','Candlestick analysis'))
        size=source.screen().availableGeometry()
        self.resize(min(1110,int(size.width()*.94)),min(745,int(size.height()*.89)))
        self.interval=None
        self.keys=[]
        self.settings=dict(rise='#db5150',fall='#139675',width=64)
        saved=source.style_settings().get('candlesticks')
        if isinstance(saved,dict):
            for key in ('rise','fall'):
                if isinstance(saved.get(key),str) and QColor.isValidColorName(saved[key]):self.settings[key]=saved[key]
            if type(saved.get('width')) is int and 10<=saved['width']<=95:self.settings['width']=saved['width']
        self.source_rows=None
        layout=QVBoxLayout(self);layout.setContentsMargins(14,12,14,12)
        bar=QHBoxLayout();layout.addLayout(bar)
        self.series=MetricMenu(flat_limit=12);self.series.setMinimumContentsLength(10)
        bar.addWidget(self.series,1)
        self.period=QComboBox()
        for code,zh,en in PERIODS:self.period.addItem(tr(zh,en),code)
        self.period.setCurrentIndex(3 if source.monthly else 2)
        bar.addWidget(self.period)
        self.lines={}
        for n in WINDOWS:
            check=QCheckBox(f'MA{n}');check.setChecked(n==5)
            check.setToolTip(tr(f'连续 {n} 个周期收值的移动平均',f'Mean close over {n} consecutive periods'))
            bar.addWidget(check);self.lines[n]=check
            check.toggled.connect(self.update_lines)
        self.reset=QPushButton(tr('全部时段','Full range'));bar.addWidget(self.reset)
        self.reset.clicked.connect(self.clear_range)
        export=QPushButton(tr('导出明细','Export table'));bar.addWidget(export)
        export.clicked.connect(lambda:self.table.export_table())
        self.latest=QLabel();self.latest.setWordWrap(True)
        self.latest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.latest)
        self.plot=Plot('candles')
        self.plot.local_styles=source.local_styles
        self.plot.style_button.setToolTip(tr('设置涨跌颜色和实体宽度','Edit up/down colors and body width'))
        self.plot.interval.connect(self.cut)
        self.table=grid()
        split=QSplitter(Qt.Orientation.Vertical);split.setChildrenCollapsible(False)
        split.addWidget(self.plot);split.addWidget(self.table);split.setSizes([355,215])
        layout.addWidget(split,1)
        self.note=QLabel();self.note.setWordWrap(True);layout.addWidget(self.note)
        self.period.currentIndexChanged.connect(self.clear_range)
        self.series.currentIndexChanged.connect(self.clear_range)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(120)
        self.timer.timeout.connect(self.sync)
        source.data_changed.connect(self.schedule)
        self.finished.connect(self.detach)
        self.sync()

    def schedule(self):
        if not self.timer.isActive():self.timer.start()

    def detach(self,*_):
        self.timer.stop()
        source=self.parentWidget()
        source.data_changed.disconnect(self.schedule)
        source.candle_window=None

    def sync(self):
        source=self.parentWidget()
        names=[display(name) for name,_ in source.data] if source.candle_button.isEnabled() else []
        keys=list(source.style_keys) if names else []
        old=self.keys[self.series.currentIndex()] if self.keys else None
        if keys!=self.keys:
            with QSignalBlocker(self.series):
                self.series.clear()
                self.series.group=series_groups(names)
                for i,name in enumerate(names):self.series.addItem(f'{i+1}  ·  {name}',i)
                if old in keys:self.series.setCurrentIndex(keys.index(old))
                else:
                    self.interval=None
                    self.plot.axes={}
            self.series.caption()
            self.keys=keys
        if source.monthly and self.period.currentIndex()<2:
            with QSignalBlocker(self.period):self.period.setCurrentIndex(3)
        for i in (0,1):self.period.model().item(i).setEnabled(not source.monthly)
        self.rebuild()

    def clear_range(self,*_):
        self.interval=None
        self.plot.axes={}
        self.plot.reset_zoom()
        self.rebuild()

    def cut(self,first,last):
        kind=self.period.currentData()
        self.interval=(period(ordinal(first),kind)[0],period(ordinal(last),kind)[1])
        self.plot.reset_zoom()
        self.rebuild()

    def active_lines(self):
        return tuple(n for n,c in self.lines.items() if c.isChecked())

    def update_lines(self,*_):
        if self.plot.candles:
            self.plot.candles.averages=self.active_lines()
            self.plot.update()

    def rebuild(self):
        from atlas import fill
        source=self.parentWidget()
        i=self.series.currentIndex()
        if self.keys and self.keys!=source.style_keys:
            self.sync();return
        rows=source.data[i][1] if i>=0 else []
        kind=self.period.currentData()
        self.reset.setEnabled(bool(self.interval))
        title='   ·   '.join(filter(None,[self.period.currentText(),source.series_label(source.data[i][0]) if i>=0 else '',display(source.title)]))
        signature=(rows,kind,title,self.interval,source.monthly)
        if self.source_rows==signature:return
        self.source_rows=signature
        bars=aggregate(rows,kind,self.interval)
        self.plot.candles=Layer(bars,title,self.active_lines(),self.settings) if bars else None
        self.setWindowTitle(tr('K 线分析','Candlestick analysis')+' · '+title)
        self.plot.setdata([(title,[(game_day(b.center),b.close) for b in bars])],'candles',title)
        headers=tr(['周期','开','高','低','收','周期内变化','高低差','样本数','首个样本','末个样本'],
                   ['Period','Open','High','Low','Close','Change','Range','Samples','First sample','Last sample'])
        fill(self.table,headers+[f'MA{n}' for n in WINDOWS],
             [[b.label,b.open,b.high,b.low,b.close,b.change,b.high-b.low,b.count,b.first,b.last,*b.averages]
              for b in reversed(bars)])
        if not bars:
            self.latest.setText(tr('当前范围没有有效样本','No samples in this range'))
            self.note.setText(tr('请切换回日期轴图表或重置时段。','Return to a date chart or reset the range.'))
            return
        last=bars[-1]
        self.latest.setText(f'{last.label}    {summary(last)}    ·    '+tr(f'{last.count} 个样本',f'{last.count} samples'))
        n=sum(b.count==1 for b in bars)
        text=tr(f'{len(bars)} 个周期，单样本 {n} 个。首末值与高低点取自来源图的有效样本，空缺周期不补值。横向拖选可截取时段。',
                f'{len(bars)} periods, {n} single samples. OHLC uses observed chart values only. Gaps stay empty. Drag to select periods.')
        if source.monthly:text+=tr(' 来源为按月汇总值。',' Source values are monthly aggregates.')
        elif kind=='week':text+=tr(' 周期从 1936.01.01 起每 7 个游戏日划分。',' Weeks are seven game days from 1936.01.01.')
        if n==len(bars):text+=tr(' 可改用更长周期查看波动。',' Try a longer period to see changes.')
        self.note.setText(text)

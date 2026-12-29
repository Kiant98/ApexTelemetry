"""Multi-indicator charts and tables. No network or browser dependencies."""
from i18n import display
from PySide6.QtWidgets import (QWidget,QLineEdit,QDialog,QVBoxLayout,QTabWidget,QSplitter,QComboBox,QHeaderView,
    QSizePolicy,QApplication,QLabel,QFileDialog,QMessageBox)
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from PySide6.QtGui import QColor
import time,statistics
from table_export import choose_table,table_writer
from graphs import country_subject,Plot,number
from widgets import pick
from multidata import collect,paired
from probe import FIELDS,SAVE_KEYS
from desktop import row,button,label,combo,table,cell,MINT,WHITE,GRAY
from panels import HEAD

class Load(QThread):
    done_data=Signal(object)
    def __init__(self,params,parent):
        super().__init__(parent);self.params=params
    def run(self):
        try:self.done_data.emit(collect(**self.params,cancel=self.isInterruptionRequested))
        except Exception as e:self.done_data.emit(str(e))

class Lab(QWidget):
    def __init__(self,win,params=None,selected=None):
        super().__init__()
        self.win=win;self.params=params;self.thread=None;self.data=[];self.cache=None;self.requery=False
        self.keys=selected or win.lib.cfg.get('indicators',['DIV','INF','FUEL'])
        self.keys=[k for k in self.keys if k in FIELDS] or ['DIV']
        v=QVBoxLayout(self);v.setContentsMargins(0,8,0,0);v.setSpacing(6)
        bar=row(5);v.addLayout(bar)
        self.selector=button('选指标',self.choose);bar.addWidget(self.selector)
        self.mode=combo([('scale','标准化曲线'),('line','原值曲线'),('area','面积图'),('step','阶梯图'),('scatter','相关散点'),('bar','末值柱状图'),('delta','净变化柱状图')])
        bar.addWidget(self.mode,1)
        bar.addWidget(label('横轴',GRAY,12))
        from metric_menu import MetricMenu
        self.x=MetricMenu();self.x.setMinimumContentsLength(5);self.x.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.x,1)
        if params is None:bar.addWidget(button('放大',self.expand))
        else:bar.addWidget(button('导出表格',self.export))
        span=row(5);v.addLayout(span);span.addWidget(label('时段',GRAY))
        self.dates=[]
        for k in ('start','end'):
            field=QLineEdit((params or {}).get(k) or '');field.setPlaceholderText(display('年.月.日'));field.setClearButtonEnabled(True)
            field.returnPressed.connect(self.refresh);span.addWidget(field,1);self.dates.append(field)
        span.addWidget(button('统计',self.refresh));span.addWidget(button('重置',lambda:self.cut(*[(params or {}).get(k) or '' for k in ('start','end')])))
        self.note=label('',GRAY,12);self.note.setWordWrap(True);v.addWidget(self.note)
        split=QSplitter(Qt.Orientation.Vertical);v.addWidget(split,1)
        self.chart=Plot('lab');split.addWidget(self.chart);self.chart.interval.connect(self.cut);self.chart.setToolTip(display('在日期轴图中横向拖选时段'))
        self.tabs=QTabWidget();split.addWidget(self.tabs)
        self.daily=table([]);self.matrix=table([]);self.stats=table([])
        for tab,title in [(self.daily,'逐日数值'),(self.matrix,'相关矩阵'),(self.stats,'指标统计')]:
            self.tabs.addTab(tab,display(title));tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tabs.setMinimumHeight(115);split.setSizes([330,220]);split.setChildrenCollapsible(False)
        self.tabs.currentChanged.connect(self.populate);self.mode.currentIndexChanged.connect(self.draw);self.x.currentIndexChanged.connect(self.draw)
        self.reset_axes()
        if params is not None:QTimer.singleShot(0,self.refresh)
    def reset_axes(self):
        old=self.x.currentData();self.x.blockSignals(True);self.x.clear();self.x.addItem(display('日期'),'')
        for k in self.keys:self.x.addItem(display(HEAD[k]),k)
        self.x.setCurrentIndex(max(0,self.x.findData(old)));self.x.blockSignals(False)
        self.selector.setText(display(f'选指标 · {len(self.keys)}'))
        self.selector.setToolTip(display(' / '.join(HEAD[k] for k in self.keys)))
    def choose(self):
        keys=pick(self,self.keys)
        if not keys:return
        if self.params is None:
            self.win.lib.cfg['indicators']=keys;self.win.lib.store()
        self.keys=keys;self.reset_axes();self.refresh()
    def set_metric(self,k,other=''):
        self.keys=[k]+([other] if other else [])
        self.reset_axes();self.x.setCurrentIndex(0);self.mode.setCurrentIndex(0 if other else 1)
        if not self.win.tabs.isTabVisible(self.win.tabs.indexOf(self)):
            self.expand()
            return
        self.win.tabs.setCurrentWidget(self);self.refresh()
    def live(self):
        w=self.win
        return dict(groups=[(w.lib.meta['name'],w.opts.db,[w.world['run']])],source='save' if w.is_save else 'sample',tag=w.tag)
    def cut(self,start,end):
        for box,value in zip(self.dates,(start,end)):box.setText(display(value))
        self.chart.axes={};self.refresh()
    def span(self):
        from analysis_core import date_key
        a,b=[date_key(w.text().strip()) if w.text().strip() else '' for w in self.dates]
        if a and b and a>b:raise ValueError('开始日期晚于结束日期')
        return dict(start=a,end=b)
    def expand(self):
        try:show_lab(self.win,dict(self.live(),**self.span()),self.keys)
        except ValueError as e:self.note.setText(display(str(e)))
    def refresh(self,*_):
        w=self.win
        if self.params is None and (not w.tag or w.tabs.currentWidget()!=self):return
        if self.thread and self.thread.isRunning():
            self.requery=True;return
        args=dict(self.params or self.live(),keys=list(self.keys))
        try:args.update(self.span())
        except ValueError as e:self.note.setText(display(str(e)));return
        token=(repr(args),w.feed.rev if self.params is None else None)
        if self.cache==token:return
        self.cache=token;self.note.setText(display('读取数据…'));self.data=[];self.chart.setdata([])
        for tab in (self.daily,self.matrix,self.stats):tab.setRowCount(0)
        if self.thread:self.thread.deleteLater()
        self.thread=Load(args,self)
        self.thread.done_data.connect(self.loaded);self.thread.finished.connect(self.finished);self.thread.start()
    def loaded(self,data):
        if self.thread!=self.sender() or self.requery:return
        if isinstance(data,str):self.note.setText(display(data));self.cache=None;return
        self.data=data;self.draw();self.populate()
    def finished(self):
        if self.requery:self.requery=False;self.refresh()
    def stop(self):
        self.requery=False
        if self.thread and self.thread.isRunning():self.thread.requestInterruption();self.thread.wait()
    def draw(self,*_):
        kind=self.mode.currentData();horizontal=self.x.currentData()
        bars=kind in ('bar','delta');self.x.setEnabled(not bars)
        if bars:horizontal=''
        if kind=='scatter' and not horizontal:
            horizontal=self.keys[0]
            self.x.blockSignals(True);self.x.setCurrentIndex(1);self.x.blockSignals(False)
        series=[];values=[];absent=0
        for k in self.keys:
            pts=[(d,r[k]) for d,r,_ in self.data if k in r]
            if not pts:absent+=1;continue
            if bars:values.append((HEAD[k],pts[-1][1]-(pts[0][1] if kind=='delta' else 0)));continue
            if horizontal==k:continue
            if kind=='scale':
                lo=min(v for d,v in pts);hi=max(v for d,v in pts)
                pts=[(d,100*(v-lo)/(hi-lo) if hi!=lo else 50) for d,v in pts]
            if horizontal:
                by_day=dict(pts)
                pts=[(r[horizontal],by_day[d],d) for d,r,_ in self.data if horizontal in r and d in by_day]
                if kind!='scatter':pts.sort()
            series.append((HEAD[k],pts))
        if bars:series=[(self.mode.currentText(),values)]
        style='bar' if bars else 'scatter' if kind=='scatter' else 'numeric' if horizontal else 'line' if kind=='scale' else kind
        params=self.params or self.live()
        groups=params['groups']
        ctx=(groups[0][1],groups[0][2][0],params['tag']) if len(groups)==1 and len(groups[0][2])==1 else None
        self.chart.setdata(series,style,self.mode.currentText()+(' · X  '+HEAD[horizontal] if horizontal else ''),ctx,subject=country_subject(params['tag'],self))
        info=[f'{len(self.data)} 天']
        if absent:info.append(f'{absent} 项缺测')
        if kind=='scale':info.append('各列缩放至 0–100，常量置于 50')
        if horizontal:info.append('仅同日配对'+('，按横轴值排序' if kind!='scatter' else ''))
        if len(self.keys)==2:
            n,r=paired(self.data,*self.keys);info.append(f'配对 {n} 天 · r {number(r)}')
        if self.tabs.currentWidget()==self.matrix:info.append('悬停查看配对数，相关不代表因果')
        self.note.setText(display('   ·   '.join(info)))
    def populate(self,*_):
        target=self.tabs.currentWidget()
        if not target:return
        self.draw()
        matrix=target==self.matrix;daily_view=target==self.daily
        if matrix:cols=['相关系数']+[HEAD[k] for k in self.keys]
        elif daily_view:cols=['游戏日期']+[HEAD[k] for k in self.keys]
        else:cols=['指标','天数','初值','末值','变化','均值','中位数','最低','最高','总体标准差']
        target.setUpdatesEnabled(False);target.setColumnCount(len(cols));target.setHorizontalHeaderLabels(display(cols))
        target.setRowCount(min(len(self.data),1000) if daily_view else len(self.keys))
        for i,col in enumerate(cols):target.setColumnWidth(i,max(112,len(col)*14+36,190 if not i and not daily_view else 0))
        if daily_view:
            for i,(d,record,counts) in enumerate(reversed(self.data[-1000:])):
                target.setItem(i,0,cell(d,MINT))
                for j,k in enumerate(self.keys,1):
                    item=cell(number(record.get(k)),WHITE,True);item.setToolTip(display(HEAD[k]+'   '+str(record.get(k,'—'))+f'    有效 {counts.get(k,0)} 局'))
                    target.setItem(i,j,item)
            if len(self.data)>1000:self.note.setText(display(self.note.text()+' · 表格显示最近 1000 天，导出表格含全部日期'))
        elif matrix:
            for i,a in enumerate(self.keys):
                target.setItem(i,0,cell(HEAD[a],MINT))
                for j,b in enumerate(self.keys[:i+1]):
                    n,r=paired(self.data,a,b)
                    for u,v in {(i,j),(j,i)}:
                        item=cell(number(r),WHITE,True);item.setToolTip(display(f'{HEAD[a]} / {HEAD[b]}    同日配对 {n} 天'))
                        if r!=None:item.setBackground(QColor(15,166,132,int(116*abs(r))) if r>=0 else QColor(230,97,74,int(125*abs(r))))
                        target.setItem(u,v+1,item)
        else:
            for i,k in enumerate(self.keys):
                vals=[r[k] for _,r,_ in self.data if k in r]
                row=[HEAD[k],len(vals)]+([vals[0],vals[-1],vals[-1]-vals[0],statistics.fmean(vals),statistics.median(vals),min(vals),max(vals),statistics.pstdev(vals)] if vals else [None]*8)
                for j,v in enumerate(row):target.setItem(i,j,cell(number(v),WHITE if j else MINT,j>0))
        target.setUpdatesEnabled(True)
    def export(self):
        path=choose_table(self,'导出全时段',self.win.lib.path/'导出'/('多指标 - '+time.strftime('%Y%m%d %H%M%S')))
        if not path:return
        try:
            with table_writer(path) as w:
                w.writerow(display(['国家','日期',*[HEAD[k] for k in self.keys],*[k+' 有效局数' for k in self.keys]]))
                for d,r,n in self.data:w.writerow([self.params['tag'],d,*[r.get(k) for k in self.keys],*[n.get(k,0) for k in self.keys]])
        except (OSError,ValueError) as e:QMessageBox.warning(self,display('导出失败'),display(str(e)))

def show_lab(win,params,keys):
    d=QDialog(win);d.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint);d.setWindowTitle(display('多指标分析   /   '+params['tag']))
    geo=QApplication.primaryScreen().availableGeometry();d.resize(min(1320,geo.width()-18),min(865,geo.height()-60))
    lay=QVBoxLayout(d)
    n=sum(len(runs) for _,_,runs in params['groups'])
    lay.addWidget(label(f"{params['tag']}   ·   {n} 局   ·   "+('所选局按同日有效值取均值，悬停数值查看有效局数。' if n>1 else '同日保留最后一次快照。')+' 原始数值中比例为 0–1。',GRAY))
    view=Lab(win,params,keys);lay.addWidget(view,1)
    try:d.exec()
    finally:view.stop();d.deleteLater()

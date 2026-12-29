"""On-demand national archive panels. Never parse a save on the GUI thread."""
from i18n import display,choose
import contextlib,i18n
from pathlib import Path
from functools import lru_cache
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QLineEdit,QHeaderView,QTreeWidget,QTreeWidgetItem,
    QStackedWidget,QTabWidget,QComboBox,QFileDialog,QMessageBox,QDialog)
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from desktop import label,row,table,combo,button,fmt,country,MINT,GRAY,AMBER
from graphs import number
from dossier import extract
from local_api import reader
from experiments import Numeric
from probe import FIELDS
from metric_menu import MetricMenu
from metric_groups import calendar

ROLE=Qt.ItemDataRole.UserRole
class Sortable(Numeric):
    def __lt__(self,other):
        a,b=self.data(ROLE),other.data(ROLE)
        if isinstance(a,str)!=isinstance(b,str) and None not in (a,b):return str(a)<str(b)
        return super().__lt__(other)
def grid():
    g=table([]);g.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    g.setSortingEnabled(True);return g

def fill(g,cols,rows):
    sort=g.horizontalHeader().sortIndicatorSection();order=g.horizontalHeader().sortIndicatorOrder()
    changed=getattr(g,'cols',None)!=cols
    g.cols=cols;g.setUpdatesEnabled(False);g.setSortingEnabled(False);g.setColumnCount(len(cols))
    g.setHorizontalHeaderLabels(display(cols));g.setRowCount(len(rows))
    for i,r in enumerate(rows):
        for j,x in enumerate(r):
            text=str(x) if x is not None and (cols[j].endswith('ID') or cols[j]=='省份') else number(x)
            item=Sortable(display(text));item.setToolTip(display(item.text()))
            item.setData(ROLE,(float(x) if isinstance(x,(int,float)) else str(x)) if x!=None else None)
            item.setData(ROLE+1,i);g.setItem(i,j,item)
    if changed:
        for j,col in enumerate(cols):
            size=max([g.fontMetrics().horizontalAdvance(display(col))+36]+[g.fontMetrics().horizontalAdvance(display(number(r[j])))+24 for r in rows[:60]])
            g.setColumnWidth(j,max(86,min(270,size)))
        sort=-1
    g.setSortingEnabled(True);g.sortItems(sort,order);g.setUpdatesEnabled(True)

def wrap(a,b,first,second):
    t=QTabWidget();t.addTab(a,display(first));t.addTab(b,display(second));return t

@lru_cache(maxsize=6)
def cached(path,tag,game,mtime,lang):
    return extract(path,tag,game,lang)

class Read(QThread):
    ready=Signal(object,object)
    def __init__(self,key,parent):
        super().__init__(parent);self.key=key
    def run(self):
        try:d=cached(*self.key)
        except Exception as e:d='读取失败 · '+str(e)
        self.ready.emit(self.key,d)

class Atlas:
    def __init__(self,w):
        self.w=w;self.pages=[];self.worker=None;self.pending=None;self.local=None
        self.source=MetricMenu(group=calendar,flat_limit=12);self.source.setMinimumContentsLength(13)
        self.source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.source.currentIndexChanged.connect(self.refresh)
        self.last=None;self.loaded=None
    def page(self,*keys):
        cls=Panel
        if keys[0] in ('生产线','建筑汇总'):
            from industry_view import IndustryPanel
            cls=IndustryPanel
        panel=cls(self,keys);self.pages.append(panel);return panel
    def active(self):
        p=self.w.tabs.currentWidget()
        if p==self.w.forces:p=p.tabs
        while isinstance(p,QTabWidget):p=p.currentWidget()
        return p if p in self.pages else None
    def refresh(self,*_):
        w=self.w;p=self.active()
        self.source.setVisible(bool(p))
        if not p:return
        run=w.world.get('run')
        if not run or not w.tag:
            p.clear('暂无国家记录')
            return
        token=(str(w.opts.db),run,w.feed.rev)
        if self.last!=token:
            same=self.last and self.last[:2]==token[:2]
            old=self.source.currentData() if same else None
            if not same:self.local=None
            self.last=token
            with contextlib.closing(reader(w.opts.db)) as c:
                files=c.execute('select stamp,file from archives where run=? order by id desc',(run,)).fetchall() if c.execute("select 1 from sqlite_master where name='archives'").fetchone() else []
            self.source.blockSignals(True);self.source.clear()
            self.source.addItem(display('跟随最新存档'),None)
            for date,name in files:self.source.addItem(display(date),str(w.lib.path/f'第 {run:02} 局'/'自动存档'/name))
            if self.local:self.source.addItem(display(Path(self.local).name),self.local)
            self.latest=self.source.itemData(1) if files else None
            self.source.setCurrentIndex(max(0,self.source.findData(old)));self.source.blockSignals(False)
            self.source.caption()
        path=self.source.currentData() or self.latest
        if not path or not Path(path).is_file():
            self.pending=None;p.clear('暂无对应归档。选择本地存档，或等待下一次自动存档。');return
        key=(path,w.tag,w.lib.cfg.get('paths',{}).get('game',''),Path(path).stat().st_mtime_ns,i18n.LANG)
        self.pending=key
        if p.shown==key:
            if hasattr(p,'refresh_samples'):p.refresh_samples()
            return
        if self.loaded and self.loaded[0]==key:p.present(*self.loaded);return
        p.clear('正在读取 '+w.tag+' 的存档明细…')
        if self.worker:return
        self.worker=Read(key,w);self.worker.ready.connect(self.result);self.worker.finished.connect(self.finished);self.worker.start()
    def result(self,key,d):
        self.loaded=(key,d)
        if key==self.pending and self.active():self.active().present(key,d)
    def finished(self):
        self.worker.deleteLater();self.worker=None
        if not self.w.stopped:self.refresh()
    def stop(self):
        if self.worker:self.worker.wait()
    def browse(self):
        path,_=QFileDialog.getOpenFileName(self.w,display('选择二进制存档'),'','HOI4 (*.hoi4)')
        if not path:return
        self.local=path
        if self.source.findData(path)<0:self.source.addItem(display(Path(path).name),path)
        self.source.setCurrentIndex(self.source.findData(path))

class Panel(QWidget):
    def __init__(self,atlas,keys):
        super().__init__();self.atlas=atlas;self.keys=keys;self.shown=None;self.data=None
        v=QVBoxLayout(self);v.setContentsMargins(0,8,0,0);v.setSpacing(6)
        bar=row(5);v.addLayout(bar)
        self.mode=combo([(k,k) for k in keys]);bar.addWidget(self.mode)
        self.branch={'陆军编制':'army','特遣舰队':'navy','空军编队':'air'}.get(keys[0])
        self.pending_analysis=None
        if self.branch:
            self.analysis_button=button(choose('分类分析','By type'),self.analyse_units)
            self.analysis_button.setEnabled(False);bar.addWidget(self.analysis_button)
        self.find=QLineEdit();self.find.setClearButtonEnabled(True);self.find.setPlaceholderText(display('筛选型号、地区、代码…'));bar.addWidget(self.find,1)
        self.depth=combo([(0,'只看大类'),(1,'展开类别'),(2,'展开等级'),(3,'全部展开'),(-1,'平铺表格')]);self.depth.setCurrentIndex(1)
        bar.addWidget(self.depth);self.trend=button('逐档变化',self.history);bar.addWidget(self.trend);bar.addWidget(button('读档',atlas.browse))
        self.summary=label('',MINT,13,True);self.summary.setWordWrap(True);v.addWidget(self.summary)
        self.stack=QStackedWidget();v.addWidget(self.stack,1)
        self.grid=grid();self.tree=QTreeWidget();self.tree.setUniformRowHeights(True);self.tree.setIndentation(15)
        self.tree.setStyleSheet('QTreeWidget{border:0;} QTreeWidget::item{height:29px;}')
        self.stack.addWidget(self.grid);self.stack.addWidget(self.tree)
        self.note=label('',GRAY,12);self.note.setWordWrap(True);v.addWidget(self.note)
        self.mode.currentIndexChanged.connect(self.draw);self.find.textChanged.connect(self.draw);self.depth.currentIndexChanged.connect(self.draw)
        self.depth.setVisible(keys[0]=='装备型号')
        self.grid.cellDoubleClicked.connect(self.detail)
    def analyse_units(self):
        if self.atlas.active()!=self:return
        if not self.data:
            if self.atlas.worker:self.pending_analysis=self.atlas.pending
            return
        from service_view import Breakdown
        dlg=Breakdown(self)
        try:dlg.exec()
        finally:dlg.deleteLater()

    def history(self):
        if not self.data:return
        from archive_curve import Timeline,IDENTITY
        selected=None;key=self.mode.currentData()
        if self.stack.currentWidget()==self.tree:
            leaf=self.tree.currentItem()
            if leaf:selected=leaf.data(0,ROLE)
        elif self.grid.currentRow()>=0:selected=self.current_rows[self.grid.item(self.grid.currentRow(),0).data(ROLE+1)]
        if key in IDENTITY and not selected:
            QMessageBox.information(self,display('逐档变化'),display('请先选中要追踪的表格行或展开到具体型号。'));return
        dlg=Timeline(self,key,selected)
        try:dlg.exec()
        finally:dlg.deleteLater()
    def detail(self,i,j):
        dlg=QDialog(self);dlg.setWindowTitle(display(self.mode.currentText()));dlg.resize(680,470)
        v=QVBoxLayout(dlg)
        from PySide6.QtWidgets import QPlainTextEdit
        text=QPlainTextEdit();text.setReadOnly(True);v.addWidget(text)
        text.setPlainText(display('\n\n'.join(c+'    '+self.grid.item(i,j).text() for j,c in enumerate(self.grid.cols))));dlg.exec()
    def clear(self,msg):
        if self.branch:self.analysis_button.setEnabled(False)
        self.shown=None;self.data=None;self.summary.setText(display(msg));self.note.clear();self.grid.setRowCount(0);self.tree.clear()
    def present(self,key,d):
        if isinstance(d,str):self.clear(d);self.shown=key;return
        self.shown=key;self.data=d;self.draw()
        if self.branch:
            self.analysis_button.setEnabled(True)
            if self.pending_analysis==key:QTimer.singleShot(0,self,self.analyse_units)
            self.pending_analysis=None
    def draw(self,*_):
        if not self.data:return
        d=self.data;s=d['summary'];key=self.mode.currentData()
        cols,raw=d['tables'][key];q=self.find.text().casefold().strip()
        rows=[r for r in raw if not q or q in (' '.join(map(str,r))+' '+display(' '.join(map(str,r)))).casefold()]
        self.current_rows=rows
        self.trend.setVisible(key not in ('全局一次性事件','生产线','机构与型号','营连参数','舰船参数','飞机参数'))
        head=f"{d['date']}   ·   {d['tag']}    "
        note='双击表格行查看详细数值。横线表示存档未提供该字段。'
        if self.keys[0] in ('生产分配','部队目标','编制角色','外交态度'):
            from ai_intent import TRACK
            from ai_view import describe
            self.trend.setVisible(key in TRACK)
            info,note=describe(key,raw)
            head+=info
        elif '空军编队' in self.keys:
            head+=f"联队 {s['wings']}   部署 {number(s['planes'])} / {number(s['plane_need'])}   估算满编 {number(s['air_fill'])}%   总数 {number(s['aircraft'])}"
            note='按原版常规联队 100 架、侦察及小型舰载联队 10 架估算，特殊编队可能有偏差。总数为已识别库存与部署之和。'
        elif '舰船' in self.keys:
            head+=f"舰队 {s['fleets']}   特遣舰队 {s['tasks']}   舰艇 {s['ships']}   舰员 {number(s['crew'])} / {number(s['crew_need'])}   满编 {number(s['navy_fill'])}%"
        elif '建筑汇总' in self.keys:
            note='按控制地区及本国核心统计。铁路累计省份等级。轰炸日期按地区记录，损伤可来自其他原因。'+('省份归属按本机地图。' if s['map_loaded'] else '未检测到游戏地图，缺少省级建筑。')
        elif '地区人口' in self.keys:note='地区人力为存档 2FE8 估值。兵员按师内来源国汇总，地区人口并非可征召人数。'
        elif key=='全局一次性事件':note='全局累计清单，不分国家。触发时间和选项仅在有事件探针日志时可查。'
        elif key=='学说':note='等级和掌握进度保留存档原值，不将未知的进度上限换算为百分比。'
        if key=='装备型号':note='型号按库存与已识别部队统计。运输船池等独立数据请看分类库存。选择平铺表格可复制。'
        if key.endswith('参数'):note='双击行展开本机原版定义和各模块数值。未叠加科技、军工机构、学说和战场修正。'
        self.summary.setText(display(head+f'   ·   {len(rows)} 条'));self.note.setText(display(note))
        models=key in ('装备型号','舰艇型号','飞机型号');self.depth.setVisible(models)
        if not models or self.depth.currentData()==-1:
            self.stack.setCurrentWidget(self.grid);fill(self.grid,cols,rows);return
        self.stack.setCurrentWidget(self.tree);tree=self.tree;tree.clear()
        tree.setHeaderLabels(display(['类别 / 等级 / 型号',*cols[4:]]))
        nodes={};totals={}
        for r in rows:
            parent=tree.invisibleRootItem()
            for i in range(3):
                path=tuple(r[:i+1])
                if path not in nodes:
                    text='等级 '+str(r[i]) if i==2 and r[i]!=None else str(r[i] or '未分级')
                    nodes[path]=QTreeWidgetItem(parent,display([text]));totals[path]=[0,0,0]
                parent=nodes[path]
                for j,x in enumerate(r[4:7]):totals[path][j]+=x
            leaf=QTreeWidgetItem(parent,display([str(r[3]),*map(number,r[4:])]))
            leaf.setData(0,ROLE,r)
            for j in range(tree.columnCount()):leaf.setToolTip(display(j),leaf.text(j))
        for path,node in nodes.items():
            for j,x in enumerate(totals[path],1):node.setText(display(j),number(x))
        for j,width in enumerate([208,80,80,80,78,60,240,155,195,82]):tree.setColumnWidth(j,width)
        if self.depth.currentData():tree.expandToDepth(self.depth.currentData()-1)

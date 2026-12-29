"""Select types or designs, inspect a save and compare matching units across archives."""
from collections import defaultdict
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal,QTimer,QSignalBlocker
from PySide6.QtWidgets import (QApplication,QDialog,QLabel,QLineEdit,QSplitter,QTabWidget,
                               QTreeWidget,QTreeWidgetItem,QVBoxLayout,QWidget)
from analysis_core import date_key
from archive_curve import snapshot
from atlas import grid,fill
from desktop import button,combo,label,row,MINT,GRAY
from graphs import country_subject,Plot,number
from i18n import choose as tr,display
from service_data import METRICS,observations,aggregate
from metric_menu import MetricMenu
from metric_groups import detail

YES=Qt.CheckState.Checked
NO=Qt.CheckState.Unchecked

class ReadHistory(QThread):
    sample=Signal(object,object)
    def __init__(self,parent,files):
        super().__init__(parent)
        self.files=files;self.tag=parent.tag;self.branch=parent.branch
        self.game=parent.game;self.cache=parent.root/'存档报告'/'明细缓存'
    def run(self):
        for path in self.files:
            if self.isInterruptionRequested():return
            try:
                d=snapshot(path,self.tag,self.game,self.cache)
                self.sample.emit(d['date'],observations(d,self.branch))
            except Exception as e:self.sample.emit(None,str(e))

def groups(frame,selected,mode):
    result=defaultdict(list)
    for mid,rec in frame.items():
        if mid not in selected:continue
        key=rec['kind'] if mode=='type' else mid if mode=='model' else 'total'
        result[key].append(rec)
    return result

class Breakdown(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        w=panel.atlas.w;self.branch=panel.branch;self.data=panel.data
        self.tag=self.data['tag'];self.date=self.data['date'];self.worker=None
        self.lib=w.lib;self.game=w.lib.cfg['paths'].get('game','')
        run=w.world['run'];self.root=self.lib.path/f'第 {run:02} 局'
        self.context=(w.opts.db,run,self.tag)
        src=panel.atlas.source
        self.files=[(src.itemText(i)[:10],Path(src.itemData(i))) for i in range(1,src.count())
                    if src.itemData(i) and src.itemText(i)[:4].isdigit() and
                    Path(src.itemData(i)).parent==self.root/'自动存档']
        if src.currentData() and Path(src.currentData()) not in [p for _,p in self.files]:
            self.files=[];self.context=None
        self.current=observations(self.data,self.branch)
        self.frames={self.date:self.current}
        self.metrics=METRICS[self.branch]
        self.item_label='编制' if self.branch=='army' else '型号'
        service={'army':'陆军建设','navy':'海军建设','air':'空军建设'}[self.branch]
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle(display(service)+'   /   '+tr('分类分析','Type analysis')+'   /   '+self.tag)
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1380,area.width()-30),min(845,area.height()-60))
        outer=QVBoxLayout(self);split=QSplitter();outer.addWidget(split)
        left=QWidget();split.addWidget(left);v=QVBoxLayout(left);v.setContentsMargins(0,0,6,0)
        v.addWidget(label(tr('按类型或'+self.item_label+'多选','Select types or '+('templates' if self.branch=='army' else 'models')),MINT,15,True))
        self.search=QLineEdit();self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr('筛选名称、类型、编号','Filter name, type or ID'))
        v.addWidget(self.search)
        bar=row(4);v.addLayout(bar)
        for title,mode in [('全选','all'),('清空','none'),(tr('仅匹配','Matches'),'matches')]:
            bar.addWidget(button(title,lambda _,m=mode:self.check(m)))
        self.tree=QTreeWidget();self.tree.setHeaderHidden(True);self.tree.setUniformRowHeights(True)
        v.addWidget(self.tree,1)
        self.search.textChanged.connect(self.filter)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.redraw)
        self.tree.itemChanged.connect(lambda *_:self.debounce.start(50))
        right=QWidget();split.addWidget(right);v=QVBoxLayout(right);v.setContentsMargins(5,0,0,0)
        split.setSizes([290,980]);split.setChildrenCollapsible(False)
        self.summary=label('',MINT,14,True);self.summary.setWordWrap(True);v.addWidget(self.summary)
        pane=QSplitter(Qt.Orientation.Vertical);v.addWidget(pane,1)
        self.tabs=QTabWidget();pane.addWidget(self.tabs)
        self.totals=self.add_table('类型汇总');self.models=self.add_table(self.item_label+'汇总')
        self.detail=self.add_table({'army':'编制装备','navy':'建造明细','air':'联队机型'}[self.branch])
        self.units=self.add_table({'army':'陆军明细','navy':'舰船','air':'生产线'}[self.branch])
        self.history=self.add_table('逐档变化')
        self.tabs.setCornerWidget(button('导出表格',lambda:self.tabs.currentWidget().export_table()))
        bottom=QWidget();pane.addWidget(bottom);pane.setChildrenCollapsible(False)
        v=QVBoxLayout(bottom);v.setContentsMargins(0,4,0,0)
        bar=row(5);v.addLayout(bar)
        self.indicator=MetricMenu(((m,m) for m in self.metrics),group=detail,flat_limit=8)
        self.indicator.setMinimumContentsLength(12)
        self.mode=combo([('total',tr('所选合计','Selection total')),('type',tr('按类型','By type')),
                         ('model',tr('按'+self.item_label,'By template' if self.branch=='army' else 'By model'))])
        for box in (self.indicator,self.mode):
            bar.addWidget(box,1);box.currentIndexChanged.connect(self.reset_axes)
        self.lo=QLineEdit();self.hi=QLineEdit()
        for edit,title in [(self.lo,'起始日'),(self.hi,'结束日')]:
            edit.setPlaceholderText(display(title)+' YYYY.MM.DD');edit.setMaximumWidth(158);edit.setClearButtonEnabled(True)
            edit.returnPressed.connect(self.scan);bar.addWidget(edit,1)
        self.go=button('读取时段',self.scan);self.go.setEnabled(bool(self.files));bar.addWidget(self.go)
        self.stop=button('停止',self.cancel);bar.addWidget(self.stop);self.stop.setEnabled(False)
        self.plot=Plot('service_view');self.plot.setMinimumHeight(165);self.plot.interval.connect(self.cut);v.addWidget(self.plot,1)
        self.status=label('',MINT,12);self.status.setWordWrap(True);v.addWidget(self.status)
        self.status.setText(tr('点击“读取时段”绘制多份存档的变化曲线。日期留空读取本局全部归档。','Load a period for history. Blank dates use all archives in this run.') if self.files else
                            tr('只分析当前存档。没有可关联的本局归档。','Current save only. No matching run archives.'))
        note=label({
            'army':tr('按最多的作战营归类，并列时优先装甲。齐装率按本机营连配置逐师、逐类封顶估算，模组可能有差异。双击装备行追踪型号。',
                      'Grouped by dominant line battalion, armor first on ties. Equipment coverage uses local unit definitions, capped by type per division. Mods may differ. Double-click gear to track a model.'),
            'navy':tr('优先采用现役舰种，否则按舰体与模块推断。已分配船坞或已有进度的产线各计一个在建项目，可能含改装。不累计后续订单。',
                      'Uses known ship classes, then hulls and modules. Assigned or started lines count as one project each, including possible refits. Future orders excluded.'),
            'air':tr('按机型代码归类。联队按编号去重，混编联队可涉及多种飞机，型号联队数不能相加。',
                     'Types use equipment codes. Mixed wings may contain several models. Wing totals count each wing once.')
        }[self.branch],GRAY,12);note.setWordWrap(True);v.addWidget(note)
        if self.branch=='army':
            from dossier import category
            self.detail.cellDoubleClicked.connect(self.track_gear)
            models={r[1]:(r[3],category(r[2] or '')) for r in self.data['tables']['编制装备'][1]}
            self.indicator.group=lambda key:('装备型号',models[key][1]) if key in models else detail(key)
            for mid,(name,_) in sorted(models.items(),key=lambda x:str(x[1][0])):
                self.indicator.addItem(f'{name} #{mid}',mid)
        pane.setSizes([310,380])
        self.build_tree();self.redraw()

    def add_table(self,name):
        g=grid();self.tabs.addTab(g,display(name));return g

    def build_tree(self):
        old=self.selection() if hasattr(self,'leaves') else None
        checked_types={k for k,node in getattr(self,'parents_by_type',{}).items() if node.checkState(0)==YES}
        all_checked=old is None or len(old)==len(self.leaves)
        self.catalog={}
        for _,frame in sorted(self.frames.items()):self.catalog.update(frame)
        self.catalog.update(self.current)
        with QSignalBlocker(self.tree):
            self.tree.clear();self.leaves={};self.parents_by_type={}
            for mid,r in sorted(self.catalog.items(),key=lambda pair:(str(pair[1]['kind']),str(pair[1]['name']),str(pair[0]))):
                kind=r['kind']
                if kind not in self.parents_by_type:
                    node=QTreeWidgetItem(self.tree,[display(kind)])
                    node.setFlags(node.flags()|Qt.ItemFlag.ItemIsAutoTristate|Qt.ItemFlag.ItemIsUserCheckable)
                    self.parents_by_type[kind]=node
                node=self.parents_by_type[kind]
                child=QTreeWidgetItem(node,[str(r['name'])+f'  #{mid}'])
                child.setToolTip(0,child.text(0)+'  '+r['code'])
                child.setCheckState(0,YES if all_checked or mid in old or kind in checked_types else NO)
                self.leaves[mid]=child
            for node in self.parents_by_type.values():node.setText(0,f'{node.text(0)} ({node.childCount()})')
        self.filter()

    def selection(self):
        return {mid for mid,item in self.leaves.items() if item.checkState(0)==YES}

    def filter(self,*_):
        q=self.search.text().strip().casefold()
        for item in self.leaves.values():
            item.setHidden(q not in (item.parent().text(0)+' '+item.toolTip(0)).casefold())
        for node in self.parents_by_type.values():
            node.setHidden(all(node.child(i).isHidden() for i in range(node.childCount())))
            node.setExpanded(bool(q) or len(self.leaves)<25)

    def check(self,mode):
        with QSignalBlocker(self.tree):
            for item in self.leaves.values():
                item.setCheckState(0,YES if mode=='all' or (mode=='matches' and not item.isHidden()) else NO)
        self.redraw()

    def track_gear(self,i,j):
        self.indicator.setCurrentIndex(self.indicator.findData(int(self.detail.item(i,4).text())))

    def reset_axes(self,*_):
        self.plot.axes={};self.draw_history()

    def redraw(self):
        selected=self.selection();frame={k:r for k,r in self.current.items() if k in selected}
        totals=aggregate(frame.values(),self.branch)
        def values(items):
            stats=aggregate(items,self.branch)
            return [stats.get(k) for k in self.metrics]
        focus={'army':['现役师','实员','人员满编率%','陆军师齐装率（估算）%'],'navy':['现役舰艇','在建项目','待开工','船坞分配'],
               'air':['飞机总数','已部署','库存','涉及联队数']}[self.branch]
        head=f'{self.date}   ·   {self.tag}   ·   '+tr(f'已选 {len(selected)} 项',f'{len(selected)} selected')
        self.summary.setText(head+'    '+'   ·   '.join(display(k)+' '+number(totals.get(k)) for k in focus))
        type_rows=[[kind,*values(items)] for kind,items in groups(frame,selected,'type').items()]
        if frame:type_rows.insert(0,['合计',*values(frame.values())])
        fill(self.totals,['类型',*self.metrics],type_rows)
        fill(self.models,[self.item_label,'类型',*self.metrics,self.item_label+'ID'],
             [[r['name'],r['kind'],*values([r]),mid] for mid,r in frame.items()])
        t=self.data['tables']
        if self.branch=='army':
            fill(self.detail,['编制','装备型号','实装数量','装备代码','型号ID','编制ID'],
                 [[frame[tid]['name'],name,n,code,mid,tid] for tid,mid,code,name,n in t['编制装备'][1] if tid in frame])
            cols,rows=t['陆军明细'];fill(self.units,cols,[r for r in rows if r[-1] in frame])
        else:
            cols,rows=t['生产线']
            if self.branch=='navy':
                fill(self.detail,['状态',*cols],[[('在建' if r[1] or r[10] else '待开工'),*r] for r in rows if r[5] in frame and r[6]=='海军船坞'])
                cols,rows=t['舰船'];fill(self.units,cols,[r for r in rows if r[-1] in frame])
            else:
                wings=t['空军编队'][1]
                fill(self.detail,['联队','型号','已部署','联队飞机数','估算编制','估算满编率%','编队组ID','型号ID'],
                     [[wings[i][0],frame[mid]['name'],n,*wings[i][1:4],wings[i][7],mid] for i,mid,n in t['联队机型'][1] if mid in frame])
                fill(self.units,cols,[r for r in rows if r[5] in frame and r[6]=='军用工厂'])
        self.draw_history()

    def draw_history(self):
        if not hasattr(self,'leaves'):return
        selected=self.selection();mode=self.mode.currentData();metric=self.indicator.currentData()
        series=defaultdict(list);rows=[];prev={}
        for date,frame in sorted(self.frames.items()):
            for key,items in groups(frame,selected,mode).items():
                title=(self.mode.currentText() if mode=='total' else display(key) if mode=='type'
                       else str(self.catalog[key]['name'])+f' #{key}')
                value=(sum(r['gear'].get(metric,0) for r in items) if isinstance(metric,int)
                       else aggregate(items,self.branch).get(metric))
                if value is None:continue
                series[title].append((date,value))
                rows.append([date,title,value,value-prev[key] if key in prev else None])
                prev[key]=value
        fill(self.history,['日期','分组',self.indicator.currentText(),'较前次有效值变化'],rows)
        self.plot.setdata(list(series.items()),title=self.indicator.currentText(),context=self.context,subject=country_subject(self.tag,self))

    def cut(self,a,b):
        self.lo.setText(a);self.hi.setText(b);self.scan()

    def scan(self):
        if not self.files or self.worker and self.worker.isRunning():return
        try:
            a,b=date_key(self.lo.text()),date_key(self.hi.text())
            if a and b and a>b:raise ValueError('开始日期晚于结束日期')
        except ValueError as e:self.status.setText(display(str(e)));return
        paths=[p for d,p in sorted(self.files) if (not a or d>=a) and (not b or d<=b)]
        if not paths:self.status.setText(display('本局所选时段没有归档'));return
        if self.worker:self.worker.deleteLater()
        self.pending={};self.errors=0;self.read=0
        self.go.setEnabled(False);self.stop.setEnabled(True)
        self.status.setText(display('正在读取…'));self.status.setToolTip('')
        self.worker=ReadHistory(self,paths)
        self.worker.sample.connect(self.receive);self.worker.finished.connect(self.finish);self.worker.start()

    def receive(self,date,value):
        self.read+=1
        if date:self.pending[date]=value
        else:self.errors+=1;self.status.setToolTip(str(value))
        self.status.setText(tr(f'已读 {self.read}/{len(self.worker.files)}，失败 {self.errors}',
                               f'Read {self.read}/{len(self.worker.files)}, failed {self.errors}'))

    def finish(self):
        self.go.setEnabled(True);self.stop.setEnabled(False)
        if self.pending:
            self.frames=self.pending;self.build_tree();self.plot.axes={};self.redraw()
            self.tabs.setCurrentWidget(self.history)
        self.status.setText(self.status.text()+tr('。上方汇总按所选存档，曲线按读取时段，缺失记录不补零。',
                                                 '. Summary uses the selected save. Chart uses the loaded period. Missing observations remain missing.'))

    def cancel(self):
        if self.worker:self.worker.requestInterruption()

    def done(self,value):
        self.cancel()
        if self.worker:self.worker.wait()
        super().done(value)

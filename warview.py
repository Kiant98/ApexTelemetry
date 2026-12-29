"""Local live war observer for an individual test run."""
from i18n import display
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QFileDialog,QMessageBox,QHeaderView,QApplication
from PySide6.QtCore import QTimer,Qt
from desktop import table,row,label,button,cell,combo,WHITE,MINT,GRAY,AMBER,fmt
from wartime import periods,events,export_period
from lab import show_lab
from local_api import reader
import contextlib
from atlas import grid,fill,ROLE
from contrast import compare,names,title
from PySide6.QtWidgets import QTabWidget

def show_wars(win):
    dlg=Wars(win)
    dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dlg.finished.connect(dlg.timer.stop)
    dlg.show()

class Wars(QDialog):
    def __init__(self,win):
        super().__init__(win);self.win=win;self.db=win.opts.db;self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint);self.rev=None;self.items=[]
        geo=QApplication.primaryScreen().availableGeometry();self.resize(min(1350,geo.width()-20),min(825,geo.height()-55))
        self.setWindowTitle(display('战争记录   /   '+win.lib.meta['name']))
        lay=QVBoxLayout(self);bar=row();lay.addLayout(bar)
        bar.addWidget(label('战争记录',WHITE,19,True))
        self.run=combo([(0,'跟随最新对局')]);bar.addWidget(self.run)
        for r in win.world['runs']:
            self.run.addItem(display(f"第 {r['id']:02} 局")+(' · '+r['name'] if r.get('name') else ''),r['id'])
        self.run.setCurrentIndex(max(0,self.run.findData(win.runs.currentData() or 0)))
        self.tag=QLineEdit();self.tag.setPlaceholderText(display('国家 TAG · 留空看全部'));self.tag.setClearButtonEnabled(True);self.tag.setMaxLength(3)
        bar.addWidget(self.tag,1)
        bar.addWidget(button('战时多指标分析',self.lab));bar.addWidget(button('导出战时快照',self.export))
        bar.addWidget(button('战时全记录',self.full))
        self.note=label('',MINT);lay.addWidget(self.note)
        self.pages=QTabWidget();lay.addWidget(self.pages,3)
        self.wars=grid();self.wars.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);self.pages.addTab(self.wars,display('分场战争'))
        self.wars.cellDoubleClicked.connect(self.battle)
        bar.insertWidget(3,button('双方实力对比',self.battle))
        self.period=table(['国家','首次参战采样','末次参战采样','首次和平采样','末次敌方','快照数','师数','师数变化','军工变化','伤亡（k）','伤亡变化（k）','投降进度'])
        self.period.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i,n in enumerate([72,135,135,135,163,78,74,81,82,98,125,95]):self.period.setColumnWidth(i,n)
        self.pages.addTab(self.period,display('各国参战区间'));self.period.cellDoubleClicked.connect(lambda *_:self.lab())
        lay.addWidget(label('原生事件   /   宣战、建立交战关系、投降与和会结束',WHITE,14,True))
        self.history=table(['游戏时间','主体','事件','对方']);lay.addWidget(self.history,2)
        legend=label('分场按宣战日志列出，双击分析参战双方。点击列头排序。区间页按国家从参战到恢复和平分段，多线战争共享国家指标。伤亡变化为各场战争合计计数的首末差，计数重置可导致负值。和平时间缺失表示尚未观察到和平。事件在日志刷新后显示，战时数据沿用快照采样间隔。',GRAY,12)
        legend.setWordWrap(True);lay.addWidget(legend)
        self.tag.textChanged.connect(self.refresh);self.run.currentIndexChanged.connect(self.refresh)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(1200);self.refresh()
    def refresh(self,*_):
        if self.win.opts.db!=self.db or getattr(self.win,"stopped",False):self.close();return
        tag=self.tag.text().strip().upper()
        run=self.run.currentData() or (self.win.world['runs'][0]['id'] if self.win.world['runs'] else 0)
        key=(run,self.win.feed.rev,tag)
        if key==self.rev:return
        prev=self.selected()
        self.rev=key;self.number=run
        with contextlib.closing(reader(self.win.opts.db)) as c:
            c.execute('BEGIN')
            self.items=periods(c,run,tag);log=events(c,run,tag,limit=-1)
        self.note.setText(display(f'第 {run} 局    ·    {len(self.items)} 段国家参战记录    ·    最近 {len(log)} 条事件' if log or self.items else '还没有可识别的战争记录。请启用新版 Observer 并推进游戏。'))
        self.labels=names(self.win)
        current=self.wars.currentRow()
        oldseed=self.seeds[self.wars.item(current,0).data(ROLE+1)] if current>=0 else None
        self.seeds=[(r['tag'],r['target'],r['stamp']) for r in log if r['action']=='DECLARE' and r['target']]
        self.pages.setTabText(0,display(f'分场战争 · {len(self.seeds)}'))
        if not self.seeds:self.pages.setCurrentIndex(1)
        fill(self.wars,['宣战日期','宣战国','目标国'],[[s,title(a,self.labels),title(b,self.labels)] for a,b,s in self.seeds])
        if self.seeds:
            position=self.seeds.index(oldseed) if oldseed in self.seeds else None
            self.wars.selectRow(next((x for x in range(len(self.seeds)) if self.wars.item(x,0).data(ROLE+1)==position),0))
        rows=[];index=0
        for i,r in enumerate(self.items):
            if prev and r['first']==prev['first']:index=i
            data=[title(r['tag'],self.labels),r['start'],r['end'],r['peace'] or '未观测',' / '.join(title(t,self.labels) for t in r['enemies']) or '—',r['n'],r['div'],r['change'],r['mil_change'],r['loss'],r['loss_change'],fmt('SURRENDER',r['progress'])]
            rows.append(data)
        cols=[self.period.horizontalHeaderItem(j).text() for j in range(self.period.columnCount())]
        fill(self.period,cols,rows)
        for i in range(len(rows)):
            if self.period.item(i,0).data(ROLE+1)==index:index=i;break
        if self.items:self.period.setCurrentCell(index,0)
        fill(self.history,['游戏时间','主体','事件','对方'],[[r['stamp'],title(r['tag'],self.labels),r['label'],title(r['target'],self.labels)] for r in log])
    def battle(self,*_):
        self.pages.setCurrentIndex(0);i=self.wars.currentRow()
        if i<0:return
        seed=self.seeds[self.wars.item(i,0).data(ROLE+1)]
        compare(self.win,self.number,[],['DIV','MIL','SHIPS','ALL_PLANES','LOSS'],seed=seed)
    def selected(self):
        i=self.period.currentRow()
        return self.items[self.period.item(i,0).data(ROLE+1)] if 0<=i<len(self.items) else None
    def lab(self):
        if self.pages.currentIndex()==0:return self.battle()
        r=self.selected()
        if not r:return
        params=dict(groups=[(self.win.lib.meta['name'],self.win.opts.db,[self.number])],source='sample',tag=r['tag'],only_war=True,
                     start=r['start'][:10],end=r['end'][:10],first_id=r['first'],last_id=r['last'])
        show_lab(self.win,params,['DIV','LOSS','MIL','INF','OUT_INFANTRY'])
    def export(self):
        if self.pages.currentIndex()==0:self.pages.setCurrentIndex(1);self.note.setText(display('请选中一个国家参战区间后再导出。'));return
        r=self.selected()
        if not r:return
        from table_export import choose_table
        dest=self.win.lib.path/f'第 {self.number:02} 局'/'导出'/f"{r['tag']} - 战时快照 - {r['start']}"
        path=choose_table(self,'战时全指标',dest)
        if path:
            try:
                with contextlib.closing(reader(self.win.opts.db)) as c:export_period(c,self.number,r,path)
                self.note.setText(display('已保存  '+path))
            except (OSError,ValueError) as ex:QMessageBox.warning(self,display('无法导出'),display(str(ex)))
    def full(self):
        if self.pages.currentIndex()==0:self.pages.setCurrentIndex(1);self.note.setText(display('请选中一个国家参战区间后再导出。'));return
        from wartime import export_full
        r=self.selected()
        if not r:return
        dest=self.win.lib.path/f'第 {self.number:02} 局'/'导出'/f"{r['tag']} - 战时全记录 - {r['start']}.zip"
        path,_=QFileDialog.getSaveFileName(self,display('导出战时全记录'),str(dest),'ZIP (*.zip)')
        if path:
            try:
                with contextlib.closing(reader(self.win.opts.db)) as c:export_full(c,self.number,r,path)
                self.note.setText(display('已保存  '+path))
            except OSError as ex:QMessageBox.warning(self,display('无法导出'),display(str(ex)))

"""Explicit, cancellable archive scans for a selected model, state, doctrine or organization."""
from i18n import display
from pathlib import Path
import hashlib,json,statistics,i18n
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QSplitter
from desktop import label,row,button,MINT,GRAY
from metric_menu import MetricMenu
from metric_groups import detail
from atlas import grid,fill,cached
from graphs import Plot,number
from analysis_core import date_key
from save_reader import transaction
from army_equipment import definition_key
from ai_intent import TRACK

IDENTITY={'装备型号':[-1],'飞机型号':[-1],'舰艇型号':[-1],'建筑汇总':[0],
          '建筑分布':[0,1,3],'受损建筑':[0,1,3],'地区人口':[0],'人口汇总':[0],'学说':[0,-1],
          '军工机构':[-2],'陆军编制':[-1],'兵员来源':[0],'省份建筑':[0],
          '生产线':[-1,5,6],'型号汇总':[-1],'类别汇总':[0],'建造队列':[-1,0,1],'建筑速度':[0]}
IDENTITY.update(TRACK)
SERIES={'wings':'联队数','planes':'部署飞机','aircraft':'飞机总数','air_fill':'估算满编率%',
        'fleets':'舰队数','tasks':'特遣舰队数','ships':'舰船数','crew':'舰员','navy_fill':'舰员满编率%',
        'divisions':'现役师数','army_equipment':'全国陆军师齐装率（估算）%'}

def snapshot(path,tag,game,folder):
    st=path.stat()
    key=hashlib.sha256(repr((str(path),st.st_size,st.st_mtime_ns,game,tag,13,i18n.LANG,definition_key(game))).encode()).hexdigest()
    dest=folder/(key+'.json')
    if dest.is_file():
        try:return json.loads(dest.read_text(encoding='utf8'))
        except (ValueError,OSError):pass
    d=cached(str(path),tag,game,st.st_mtime_ns,i18n.LANG)
    if not folder.exists():folder.mkdir(parents=True,exist_ok=True)
    transaction(dest,d)
    return d

class Scan(QThread):
    step=Signal(int,object)
    def __init__(self,parent,tasks,tag,game,folder,key,identity):
        super().__init__(parent);self.tasks=tasks;self.tag=tag;self.game=game
        self.folder=folder;self.key=key;self.identity=identity
    def run(self):
        for j,path in enumerate(self.tasks,1):
            if self.isInterruptionRequested():break
            try:
                d=snapshot(path,self.tag,self.game,self.folder)
                data={SERIES[k]:x for k,x in d['summary'].items() if k in SERIES}
                if self.identity:
                    cols,rows=d['tables'][self.key]
                    r=next((r for r in rows if [r[i] for i in IDENTITY[self.key]]==self.identity),None)
                    if r:
                        for col,x in zip(cols,r):
                            if isinstance(x,(int,float)):data[col]=x
                    if self.key=='建筑汇总':
                        rate=next((v for v in d['tables']['建筑速度'][1] if v[0]==self.identity[0]),None)
                        if rate:data.update({'分配民工':rate[2],'日投入IC':rate[3]})
                self.step.emit(j,(d['date'],data))
            except Exception as e:self.step.emit(j,str(e))

class Timeline(QDialog):
    def __init__(self,panel,key,selected):
        super().__init__(panel)
        self.atlas=panel.atlas;self.tag=panel.data['tag'];self.key=key;self.worker=None
        self.resize(970,655);v=QVBoxLayout(self)
        self.identity=None;options=[]
        if selected and key in IDENTITY:
            self.identity=[selected[i] for i in IDENTITY[key]]
            cols=panel.grid.cols if key=='建筑汇总' else panel.data['tables'][key][0]
            options=[c for c,x in zip(cols,selected) if isinstance(x,(int,float)) and not c.endswith('ID') and c not in ('省份','队列顺序','数量原值')]
            if key=='建筑汇总' and '日投入IC' not in options:options.append('日投入IC')
            if '日产IC' in options:options.insert(0,'日产IC')
            if key in TRACK:
                options=[c for c in options if not c.endswith('编号')]
                options.sort(key=lambda c:c not in ('角色目标值','目标工厂','需求原值'))
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle(display('逐档变化   /   '+self.tag+'   /   '+key))
        desc=' · '.join(str(x) for x in selected[:4]) if self.identity else '三军总览'
        self.caption=display(key)+' · '+display(str(selected[0])) if self.identity else display(desc)
        v.addWidget(label(desc[:100],MINT,15,True))
        bar=row(6);v.addLayout(bar)
        if not hasattr(panel,'building') and key not in TRACK:options.extend(SERIES.values())
        self.indicator=MetricMenu(((x,x) for x in dict.fromkeys(options)),group=detail,flat_limit=8)
        self.indicator.setMinimumContentsLength(12);bar.addWidget(self.indicator)
        self.start=QLineEdit();self.end=QLineEdit()
        for w,s in [(self.start,'开始 年.月.日'),(self.end,'结束 年.月.日')]:
            w.setPlaceholderText(display(s));w.setClearButtonEnabled(True);bar.addWidget(w,1);w.returnPressed.connect(self.scan)
        self.go=button('读取时段',self.scan);bar.addWidget(self.go)
        bar.addWidget(button('停止',self.cancel))
        self.note=label('留空读取本局全部归档。首次逐档解码较慢，可随时停止。拖选曲线可重算统计。',GRAY,12);v.addWidget(self.note)
        self.stats=label('',MINT);v.addWidget(self.stats)
        split=QSplitter(Qt.Orientation.Vertical);v.addWidget(split,1)
        self.plot=Plot('archive_curve');self.table=grid();split.addWidget(self.plot);split.addWidget(self.table);split.setSizes([325,205])
        self.values=[];self.indicator.currentIndexChanged.connect(self.draw);self.plot.interval.connect(self.cut)
    def cut(self,a,b):
        self.start.setText(display(a));self.end.setText(display(b));self.draw()
    def scan(self):
        if self.worker and self.worker.isRunning():return
        try:
            a,b=date_key(self.start.text()),date_key(self.end.text())
            if a and b and a>b:raise ValueError('开始日期晚于结束日期')
        except ValueError as e:self.note.setText(display(str(e)));return
        src=self.atlas.source
        files=[Path(src.itemData(i)) for i in range(1,src.count()) if src.itemText(i)[:4].isdigit() and
               (not a or a<=src.itemText(i)[:10]) and (not b or b>=src.itemText(i)[:10]) and Path(src.itemData(i)).parent.name=='自动存档']
        if not files:self.note.setText(display('本局所选时段没有归档'));return
        self.n=len(files);self.values=[];self.errors=0;self.go.setEnabled(False);self.note.setText(display('正在读取…'))
        if self.worker:self.worker.deleteLater()
        self.worker=Scan(self,list(reversed(files)),self.tag,self.atlas.w.lib.cfg['paths'].get('game',''),files[0].parent.parent/'存档报告'/'明细缓存',self.key,self.identity)
        self.worker.step.connect(self.receive);self.worker.finished.connect(self.finish);self.worker.start()
    def receive(self,j,value):
        if isinstance(value,str):self.errors+=1;self.note.setToolTip(display(value))
        else:self.values.append(value)
        self.note.setText(display(f'已读 {j} / {self.n}    失败 {self.errors}    未找到对应记录的日期不补零。'))
        if j%5==0:self.draw()
    def finish(self):
        self.go.setEnabled(True);self.draw()
    def draw(self,*_):
        k=self.indicator.currentData()
        try:a,b=date_key(self.start.text()),date_key(self.end.text())
        except ValueError:return
        points=[(d,x[k]) for d,x in self.values if x.get(k)!=None and (not a or d[:10]>=a) and (not b or d[:10]<=b)]
        self.plot.setdata([(self.caption+" · "+(k or ""),points)],context=(self.atlas.w.opts.db,self.atlas.w.world['run'],self.tag))
        if self.key in ('生产线','型号汇总','类别汇总','建造队列','建筑汇总','省份建筑','建筑分布','受损建筑'):
            self.plot.details=dict(self.values)
        fill(self.table,['日期',k,'较前次有效值变化'],[[d,x,x-points[i-1][1] if i else None] for i,(d,x) in enumerate(points)])
        ys=[v for _,v in points]
        self.stats.setText(display(f'{len(ys)} 个有效值    区间变化 {number(ys[-1]-ys[0])}    均值 {number(statistics.fmean(ys))}    最低 {number(min(ys))}    最高 {number(max(ys))}' if ys else '没有有效值'))
    def cancel(self):
        if self.worker:self.worker.requestInterruption()
    def done(self,n):
        self.cancel()
        if self.worker:self.worker.wait()
        super().done(n)

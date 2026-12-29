"""Same-day comparisons for selected countries, national wartime coalitions and factions."""
from i18n import display,choose
import contextlib,json,statistics
from collections import defaultdict
from PySide6.QtCore import Qt,QThread,Signal,QSignalBlocker
from PySide6.QtWidgets import (QLineEdit,QSplitter,QDialog,QTreeWidget,QTreeWidgetItem,
    QVBoxLayout,QWidget,QCheckBox,QTabWidget,QApplication)
from desktop import button,combo,label,row,GRAY,MINT,country,fmt
from atlas import grid,fill,ROLE
from labels import NAMES
from local_api import reader
from graphs import Plot,number
from widgets import pick
from probe import FIELDS,count_sample,COUNT_KEYS
from analysis_core import date_key

def names(w):
    return {r['tag']:country(r) or NAMES.get(r['tag'],'未知国家') for r in w.world['rows']}

def title(t,d):
    return f"{d.get(t) or NAMES.get(t) or '未知国家'} {t}" if t else '—'

def observations(db,run,tags,start,end,archive=False,war=False):
    if not tags:return
    tables="save_samples" if archive else "records"
    clause="" if archive else " AND kind='sample'"
    params=[run,*tags]
    if start:clause+=' AND stamp>=?';params.append(start)
    if end:clause+=' AND stamp<?';params.append(end+'~')
    sql=f"SELECT tag,stamp,data FROM {tables} WHERE run=? AND tag IN ({','.join('?'*len(tags))})"+clause
    with contextlib.closing(reader(db)) as c:
        for tag,stamp,raw in c.execute(sql,params):
            d=json.loads(raw)
            if not war or d.get('WAR')==1:yield tag,stamp,d

def sides(db,run,seed,alltags):
    a,b,stamp=seed
    # Stop at the first observed break in this bilateral relationship.
    dates={};end=''
    for t,s,d in observations(db,run,[a,b],stamp,''):
        if 'enemies' in d or d.get('WAR')==0:dates[s,t]=set(d.get('enemies',[]))
    first={a:stamp,b:stamp};groups={a:'宣战方',b:'被宣战方'};seen=False
    for (s,t),foes in sorted(dates.items()):
        if (b if t==a else a) not in foes:
            if seen or not foes:break
            continue
        seen=True;end=s[:10]
        for f in foes:
            if f not in groups:groups[f]='被宣战方' if t==a else '宣战方';first[f]=s
    return groups,first,end

def compute(db,run,tags,keys,start,end,mode,groupmap,first,war,archive,include_members=False):
    normalize='ARMY_EQUIP_RATE' in keys or not COUNT_KEYS.isdisjoint(keys)
    days=defaultdict(dict)
    members=defaultdict(list)
    for tag,stamp,d in observations(db,run,tags,start,end,archive,war):
        if stamp<first.get(tag,''):continue
        day=stamp[:10]
        if day not in days[tag] or stamp>=days[tag][day][0]:
            if normalize:count_sample(d,metrics=keys)
            days[tag][day]=(stamp,{k:d[k] for k in (*keys,'LOSS','faction') if k in d})
    grouped=defaultdict(lambda:defaultdict(list));loss=defaultdict(float);samples=defaultdict(int)
    for t,obs in days.items():
        prev=None
        for date,(_,d) in sorted(obs.items()):
            faction=d.get('faction')
            g=groupmap.get(t,t) if mode=='side' else (faction or '无阵营 · '+t) if mode=='faction' else t
            cur=d.get('LOSS')
            if prev!=None and cur!=None and cur>=prev:loss[g]+=cur-prev;samples[g]+=1
            prev=cur
            for k in keys:
                if isinstance(d.get(k),(int,float)):
                    grouped[g,k][date].append(d[k])
                    if include_members and mode!='country':members[g,k,date].append(t)
    output=[]
    for (g,k),pts in sorted(grouped.items()):
        mean=k.startswith('MOD_') or FIELDS[k][1].endswith('%') or k in ('AI','WAR','CAP','MAJOR','IRR')
        values=[(d,statistics.fmean(v) if mean else sum(v),len(v)) for d,v in sorted(pts.items())]
        output.append((g,k,values))
    return (output,dict(loss),dict(members)) if include_members else (output,dict(loss))


YES=Qt.CheckState.Checked
NO=Qt.CheckState.Unchecked

class CountryTree(QTreeWidget):
    """Group the picker independently from the aggregation used for the chart."""
    def __init__(self,tags,labels,groups,samples,initial):
        super().__init__();self.setHeaderHidden(True);self.setIndentation(16)
        self.tags=sorted(set(tags));self.labels=labels;self.groups=groups;self.samples=samples
        self.selected_tags={t for t in self.tags if not initial or t==initial}
        self.setUniformRowHeights(True);self.setMinimumWidth(170)
        self.text='';self.itemChanged.connect(self.changed)
        self.rebuild('side' if groups else 'faction')

    def rebuild(self,mode):
        with QSignalBlocker(self):
            self.clear();self.branches={};self.leaves={}
            for t in self.tags:
                sample=self.samples.get(t,{})
                group={'side':self.groups.get(t),'faction':sample.get('faction') or '无阵营',
                       'tag':t[:1],'power':{1:'主要国家',0:'其他国家'}.get(sample.get('MAJOR'),'未知')}.get(mode)
                if group not in self.branches:
                    parent=QTreeWidgetItem(self,[display(group)])
                    parent.setData(0,ROLE,group);self.branches[group]=parent
                    font=parent.font(0);font.setBold(True);parent.setFont(0,font)
                    parent.setFlags(parent.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                name=display(title(t,self.labels))
                item=QTreeWidgetItem(self.branches[group],[name]);item.setData(0,ROLE,t)
                item.setToolTip(0,name);self.leaves[t]=item
            self.filter(self.text)

    def filter(self,s):
        self.text=s
        with QSignalBlocker(self):
            for key,node in self.branches.items():
                for i in range(node.childCount()):
                    item=node.child(i)
                    item.setHidden(s.strip().casefold() not in (display(key)+' '+item.text(0)).casefold())
                node.setExpanded(bool(s) or len(self.branches)<=4 or node.childCount()<=5)
            self.sync()

    def sync(self):
        with QSignalBlocker(self):
            for t,item in self.leaves.items():item.setCheckState(0,YES if t in self.selected_tags else NO)
            for group,parent in self.branches.items():
                shown=[parent.child(i) for i in range(parent.childCount()) if not parent.child(i).isHidden()]
                n=sum(item.checkState(0)==YES for item in shown)
                parent.setHidden(not shown)
                parent.setText(0,f'{display(group)}   {n}/{len(shown)}')
                parent.setCheckState(0,NO if not n else YES if n==len(shown) else Qt.CheckState.PartiallyChecked)

    def changed(self,item,column):
        select=item.checkState(0)==YES
        for child in ([item] if item.parent() else [item.child(i) for i in range(item.childCount())]):
            if not child.isHidden():
                (self.selected_tags.add if select else self.selected_tags.discard)(child.data(0,ROLE))
        self.sync()

    def check(self,visible):
        if visible:self.selected_tags.update(t for t,item in self.leaves.items() if not item.isHidden())
        else:self.selected_tags.clear()
        self.sync()

class Job(QThread):
    ready=Signal(object)
    def __init__(self,params,parent):
        super().__init__(parent);self.params=params
    def run(self):
        try:self.ready.emit(compute(*self.params))
        except Exception as e:self.ready.emit(str(e))

class Compare(QDialog):
    def __init__(self,w,run,tags,keys,seed=None,archive=False,initial=None):
        super().__init__(w);self.w=w;self.run=run;self.keys=keys;self.archive=archive
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.db=w.opts.db
        world=w.world
        if world.get('run')!=run:
            from collector import dashboard
            with contextlib.closing(reader(self.db)) as c:world=dashboard(c,run)
        self.names={r['tag']:country(r) for r in world['rows']}
        self.worker=None;self.seed=seed;self.lines=[]
        self.sides={};self.first={};start=end=''
        if seed:
            self.sides,self.first,end=sides(self.db,run,seed,tags);start=seed[2][:10];tags=list(self.sides)
        geo=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1380,geo.width()-28),min(860,geo.height()-60))
        self.setWindowTitle(display('多国时段分析   /   第 %02d 局'%run+('    '+title(seed[0],self.names)+'  →  '+title(seed[1],self.names) if seed else '')))
        v=QVBoxLayout(self)
        top=row(6);v.addLayout(top)
        self.select=button('选择指标',self.choose);top.addWidget(self.select)
        self.by=combo(([('side','按交战方')] if seed else [])+[('country','按国家'),('faction','按当日阵营')]);top.addWidget(self.by)
        self.style=combo([('scale','标准化曲线'),('line','原值曲线'),('index','首值指数'),('step','阶梯图'),('bar','末值柱状图')]);top.addWidget(self.style)
        self.start=QLineEdit(start);self.end=QLineEdit(end)
        for field,hint in [(self.start,'开始 年.月.日'),(self.end,'结束 年.月.日')]:
            field.setPlaceholderText(display(hint));field.setClearButtonEnabled(True);top.addWidget(field,1);field.returnPressed.connect(self.go)
        self.submit=button('统计',self.go);top.addWidget(self.submit);top.addWidget(button('重置时段',lambda:self.cut(start,end)))
        self.status=label('',MINT);self.status.setWordWrap(True);v.addWidget(self.status)
        body=QSplitter();v.addWidget(body,1)
        side=QWidget();l=QVBoxLayout(side);l.setContentsMargins(0,0,4,0)
        find=QLineEdit();find.setPlaceholderText(display('搜索国家或 TAG'));find.setClearButtonEnabled(True);l.addWidget(find)
        self.grouping=combo(([('side','按交战方')] if seed else [])+[('faction',choose('按最新阵营分组','Latest faction')),
                            ('power',choose('按主要国家分组','Major status')),('tag',choose('按 TAG 首字母','TAG initial'))])
        l.addWidget(self.grouping)
        self.list=CountryTree(tags,self.names,self.sides,{r['tag']:r.get('sample') or {} for r in world['rows']},initial)
        l.addWidget(self.list,1)
        self.grouping.currentIndexChanged.connect(lambda:self.list.rebuild(self.grouping.currentData()))
        find.textChanged.connect(self.list.filter)
        btns=row();l.addLayout(btns)
        for name,flag in [('选中可见',True),('清空',False)]:
            btns.addWidget(button(name,lambda _,yes=flag:self.list.check(yes)))
        body.addWidget(side)
        split=QSplitter(Qt.Orientation.Vertical);body.addWidget(split);body.setSizes([236,1000])
        self.plot=Plot('contrast');self.plot.interval.connect(self.cut);split.addWidget(self.plot)
        tabs=QTabWidget();self.stats=grid();self.detail=grid();tabs.addTab(self.stats,display('时段统计'));tabs.addTab(self.detail,display('逐日对比'));split.addWidget(tabs);split.setSizes([430,230])
        note=label(('每次宣战单独列出，双方由宣战国与目标的直接敌对快照推断，合并战争可能重叠。' if seed else '')+
            '按日取末次有效快照。比例取均值，数量求和。伤亡为国家各战场合计的非负增量，跳过重置。横向拖选曲线可缩短统计区间。',GRAY,12)
        note.setWordWrap(True);v.addWidget(note)
        self.page=combo([]);self.page.setFixedWidth(134);self.page.hide();self.page.currentIndexChanged.connect(self.page_changed)
        top.addWidget(self.page)
        self.style.currentIndexChanged.connect(self.draw);self.by.currentIndexChanged.connect(self.go);self.go()
    def choose(self):
        keys=pick(self,self.keys)
        if keys:self.keys=keys;self.go()
    def cut(self,a,b):
        self.start.setText(display(a));self.end.setText(display(b));self.plot.axes={};self.go()
    def go(self,*_):
        if self.worker and self.worker.isRunning():return
        try:
            a,b=date_key(self.start.text()),date_key(self.end.text())
            if a and b and a>b:raise ValueError('开始日期晚于结束日期')
        except ValueError as e:self.status.setText(display(str(e)));return
        tags=sorted(self.list.selected_tags)
        self.select.setText(display('指标 · '+str(len(self.keys))))
        self.status.setText(display('统计中…'));self.submit.setEnabled(False);self.by.setEnabled(False);self.select.setEnabled(False)
        if self.worker:self.worker.deleteLater()
        self.worker=Job((self.db,self.run,tags,self.keys,a,b,self.by.currentData(),self.sides,self.first,bool(self.seed),self.archive,True),self)
        self.worker.ready.connect(self.loaded);self.worker.start()
    def loaded(self,result):
        self.submit.setEnabled(True);self.by.setEnabled(True);self.select.setEnabled(True)
        self.page.hide();self.lines=[];self.plot.setdata([]);self.stats.setRowCount(0);self.detail.setRowCount(0)
        if isinstance(result,str):self.status.setText(display(result));return
        self.lines,loss,self.members=result
        self.groups=defaultdict(set)
        for (g,k,date),ts in self.members.items():self.groups[g,k].update(ts)
        rows=[];matrix=defaultdict(dict);heads=[]
        for i,(g,k,pts) in enumerate(self.lines):
            name=self.group_caption(g,k);metric=FIELDS[k][1].rstrip('%')
            values=[x for _,x,_ in pts]
            rows.append([name,metric,pts[0][0],pts[-1][0],len(pts),values[0],values[-1],values[-1]-values[0],min(values),max(values),statistics.fmean(values),pts[-1][2]])
            heads.append(name+' '+metric)
            for d,x,n in pts:matrix[d][i]=x
        fill(self.stats,'国家或分组 指标 首日 末日 采样日 首值 末值 变化 最低 最高 均值 末日国家数'.split(),rows)
        self.heads=heads;self.matrix=matrix
        self.page.blockSignals(True);self.page.clear()
        for j in range(0,len(heads),24):self.page.addItem(display(f'序列 {j+1}–{min(len(heads),j+24)}'),j)
        self.page.blockSignals(False);self.page.setVisible(len(heads)>24)
        self.page_changed()
        text=f'{len(self.lines)} 条序列  ·  {len(matrix)} 个采样日  ·  比例原值为 0–1'
        if len(loss)==2:
            a,b=sorted(loss);ratio=number(loss[a]/loss[b]) if loss[b] else '—'
            text+=f'    伤亡比 {self.name(a)} / {self.name(b)}  {number(loss[a])}k / {number(loss[b])}k = {ratio}'
        elif len(loss)==1:text+='    伤亡增加 '+number(sum(loss.values()))+'k'
        self.status.setText(display(text));self.draw()
    def page_changed(self,*_):
        start=self.page.currentData() or 0
        indices=range(start,min(len(self.heads),start+24))
        fill(self.detail,['日期',*self.heads[start:start+24]],[[d,*[values.get(i) for i in indices]] for d,values in sorted(self.matrix.items(),reverse=True)])
        self.draw()
    def name(self,g):return title(g,self.names) if self.by.currentData()=='country' else g
    def group_caption(self,g,k):
        tags=sorted(self.groups.get((g,k),()))
        if self.by.currentData()=='country' or not tags:return self.name(g)
        if self.seed and g in ('宣战方','被宣战方'):
            lead=self.seed[0 if g=='宣战方' else 1]
            if lead in tags:tags.remove(lead);tags.insert(0,lead)
        first=title(tags[0],self.names)
        count=choose(f'等 {len(tags)} 国',f' + {len(tags)-1}') if len(tags)>1 else ''
        return f'{g} · {first}{count}'
    def draw(self,*_):
        kind=self.style.currentData();series=[]
        start=self.page.currentData() or 0
        labels={};members={}
        for g,k,pts in self.lines[start:start+24]:
            data=[(d,x) for d,x,n in pts];ys=[x for d,x in data];lo=min(ys);hi=max(ys)
            if kind=='scale':data=[(d,(x-lo)*100/(hi-lo) if hi>lo else 50) for d,x in data]
            if kind=='index':data=[(d,100*x/ys[0]) for d,x in data] if ys[0] else []
            name=self.group_caption(g,k)+'  ·  '+FIELDS[k][1].rstrip('%')
            details=[]
            for (date,y),(_,raw,n) in zip(data,pts):
                tags=tuple(sorted(self.members.get((g,k,date),())))
                if tags and tags not in members:
                    countries=[title(t,self.names) for t in tags]
                    members[tags]='\n'.join('、'.join(countries[i:i+3]) for i in range(0,len(countries),3))
                text=self.name(g)+' · '+FIELDS[k][1].rstrip('%')+'   '+date
                if kind=='scale':text+='\n'+choose('标准化分数 ','Score ')+number(round(y,2))+' / 100'
                if kind=='index':text+='\n'+choose('首值指数 ','Index ')+number(round(y,2))
                text+='\n'+choose('原值 ','Raw ')+number(raw)
                if tags:text+='    '+choose(f'{n} 国',f'{n} countries')+'\n'+members[tags]
                details.append((date,y,text))
            series.append((name,details))
            labels[g]=self.group_caption(g,k)
        if kind=='bar':series=[(choose('末值','Last')+' · '+' / '.join(labels.values()),[(n,p[-1][1]) for n,p in series if p])]
        contexts=[(self.db,self.run,g) if self.by.currentData()=='country' else None for g,_,_ in self.lines[start:start+24]]
        subject=' / '.join(list(labels.values())[:2])
        if len(labels)>2:subject+=f'  +{len(labels)-2}'
        if self.seed and self.by.currentData()=='side':subject=title(self.seed[0],self.names)+' → '+title(self.seed[1],self.names)
        metrics=list(dict.fromkeys(FIELDS[k][1].rstrip('%') for _,k,_ in self.lines[start:start+24]))
        caption=self.style.currentText()+' · '+' / '.join(metrics[:2])
        if len(metrics)>2:caption+=f'  +{len(metrics)-2}'
        self.plot.setdata(series,'line' if kind in ('scale','index') else kind,caption,contexts,
                          subject=subject,identified=True)
    def done(self,n):
        if self.worker:self.worker.wait()
        super().done(n)

def compare(*args,**kwargs):
    dlg=Compare(*args,**kwargs)
    dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dlg.show()

class World(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.keys=['DIV','MIL','CIV','MP','LOSS','ALL_PLANES','SHIPS'];self.token=None
        v=QVBoxLayout(self);v.setContentsMargins(0,8,0,0)
        bar=row();v.addLayout(bar)
        self.find=QLineEdit();self.find.setPlaceholderText(display('筛选国家、TAG、阵营'));self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self.draw);bar.addWidget(self.find,1)
        bar.addWidget(button('选指标',self.choose));bar.addWidget(button('对比所选国家',self.compare))
        self.g=grid();self.g.setSelectionMode(self.g.SelectionMode.ExtendedSelection)
        v.addWidget(self.g,1);v.addWidget(label('按 Ctrl 或 Shift 多选。未选行则比较筛选结果。日期为各国最后采样时间。',GRAY,12))
    def choose(self):
        keys=pick(self,self.keys)
        if keys:self.keys=keys;self.draw()
    def refresh(self,*_):
        token=(str(self.w.opts.db),self.w.world.get('run'),self.w.feed.rev)
        if self.w.tabs.currentWidget()==self and self.token!=token:self.token=token;self.draw()
    def draw(self,*_):
        rows=[];q=self.find.text().casefold()
        for r in self.w.world['rows']:
            s=r.get('sample',{});name=(country(r) or '未知国家')+' '+r['tag'];f=s.get('faction') or ''
            if q in (name+' '+f+' '+display(name+' '+f)).casefold():rows.append([name,f,s.get('time'),*[s.get(k) for k in self.keys]])
        fill(self.g,['国家 / TAG','阵营','时间',*[FIELDS[k][1].rstrip('%') for k in self.keys]],rows)
    def compare(self):
        ids=self.g.selected_row_ids() or range(self.g.rowCount())
        tags=[self.g.item(i,0).text().split()[-1] for i in ids]
        if tags:compare(self.w,self.w.world['run'],tags,self.keys,archive=all(r.get('sample',{}).get('code')=='save' for r in self.w.world['rows'] if r.get('sample')))

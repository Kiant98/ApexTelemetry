"""Compare multiple runs and workspaces without locking the recorder."""
from i18n import display,choose
from PySide6.QtCore import Qt,QThread,Signal,QTimer,QSignalBlocker
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QDialog,QLineEdit,QListWidget,QHeaderView,QTabWidget,QTabBar,
                               QFileDialog,QMessageBox,QSplitter,QComboBox,QTableWidgetItem,QCheckBox,QMenu)
import contextlib,time,re
from pathlib import Path
from panels import HEAD,metric_box,check_item,checked,rows,CHECK,NO
from desktop import label,button,combo,row,table,cell,WHITE,GRAY,MINT,AMBER
from graphs import country_subject,Plot,number
from probe import FIELDS,SAVE_KEYS
from metric_menu import MetricMenu
from metric_groups import country
from save_reader import transaction
from labels import NAMES
from local_api import reader
from analysis_core import daily,date_key,result,workspace_means
from collector import recent_runs
from table_export import choose_table,table_writer

def compare_stats(observations,other):
    stats=result(observations)
    if other:
        # Keep independent calendars. Only correlations and scatter points require a pair.
        stats['B']=result([(ws,n,[(d,y,x) for d,x,y in pts]) for ws,n,pts in observations])
    return stats

class Evaluate(QThread):
    ready=Signal(object)
    failed=Signal(str)
    def __init__(self,items,params,parent):
        super().__init__(parent);self.items=items;self.params=params
    def run(self):
        observations=[]
        try:
            if hasattr(self,'destination'):
                from reports import bundle
                bundle(self.destination,self.items,self.params,self.isInterruptionRequested)
                self.ready.emit(self.destination);return
            for ws,file,runs in self.items:
                with contextlib.closing(reader(file)) as c:
                    c.execute('BEGIN')
                    c.set_progress_handler(lambda:int(self.isInterruptionRequested()),10000)
                    for run in runs:
                        if self.isInterruptionRequested():return
                        observations.append((ws,run,daily(c,run,**self.params)))
            self.ready.emit((self.params,observations,compare_stats(observations,self.params['other'])))
        except Exception as ex:
            if not self.isInterruptionRequested():self.failed.emit(str(ex))

BASE={'n':'样本数','mean':'平均值','median':'中位数','low':'最小值','high':'最大值','sd':'总体标准差'}
GROUP={'space':'工作区','runs':'选中局数',**BASE,'first_end':'最早终点','last_end':'最晚终点'}
DETAIL={'space':'工作区','run':'局号','run_name':'对局名称','start':'开始日期','end':'结束日期','initial':'初值','final':'末值','change':'变化量','pairs':'配对日数','r':'相关系数',**BASE}
DAY={'space':'工作区','date':'游戏日期',**BASE}
MEANS={'space':'工作区','mean':'工作区均值','difference':'较基准差值','relative':'相对变化%',
       'n':'有效局数','runs':'选中局数','sd':'总体标准差','baseline':'基准工作区','reference':'基准均值',
       'start':'开始日期','end':'结束日期','median':'中位数','low':'最小值','high':'最大值'}
class Numeric(QTableWidgetItem):
    def __lt__(self,other):
        a=self.data(Qt.ItemDataRole.UserRole);b=other.data(Qt.ItemDataRole.UserRole)
        if a is None:return False
        if b is None:return True
        return a<b

class Experiment(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.setWindowTitle(display('统计分析   /   工作区与对局'))
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(area.width()-16,1420),min(area.height()-50,880))
        self.lib=parent.lib;self.task=None;self.payload=None;self.tables={}
        lay=QVBoxLayout(self);lay.setContentsMargins(15,14,15,14);lay.setSpacing(10)
        bar=row();lay.addLayout(bar)
        bar.addWidget(label('实验对照',WHITE,20,True))
        bar.addWidget(label(choose('按游戏日期对齐 · 每局独立计权','Game dates · Equal run weights'),GRAY,12));bar.addStretch()
        bar.addWidget(button('多指标分析',self.multi))
        for fmt,title in [('png','保存图表'),('csv','导出表格'),('json','完整结果 JSON'),('zip','各国全指标报表')]:
            bar.addWidget(button(title,lambda _,f=fmt:self.export(f)))
        splitter=QSplitter();lay.addWidget(splitter,1)
        left=QWidget();splitter.addWidget(left);ll=QVBoxLayout(left);ll.setContentsMargins(0,0,7,0)
        ll.addWidget(label('选择工作区与对局',WHITE,14,True))
        self.space=combo([('*','全部工作区')])
        for k,v in self.lib.list().items():self.space.addItem(v['name'],k)
        self.space.setMinimumContentsLength(9);self.space.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.space.setCurrentIndex(self.space.findData(self.lib.space));ll.addWidget(self.space)
        self.runs=QListWidget();ll.addWidget(self.runs,1)
        self.meta=self.lib.list();tags=set();self.mapping={};self.run_names={};source='sample'
        for k,v in self.meta.items():
            db=self.lib.root/k/'遥测.sqlite3'
            with contextlib.closing(reader(db)) as c:
                self.mapping[k]=(v['name'],db)
                for r in sorted(recent_runs(c),key=lambda r:r['id']):
                    num=r['id'];name=r['name']
                    self.run_names[v['name'],num]=name
                    title=v['name']+'   ·   '+display(f'第 {num:02} 局')+(' · '+name if name else '')
                    obj=check_item(self.runs,'',(k,num),k==self.lib.space)
                    obj.setText(title);obj.setToolTip(title+'\n'+r['reason']+'   /   '+r['started'])
                tags.update(t[0] for t in c.execute('SELECT DISTINCT tag FROM latest'))
                tags.update(t[0] for t in c.execute('SELECT DISTINCT tag FROM save_samples'))
                if k==self.lib.space and not c.execute("SELECT 1 FROM latest WHERE kind='sample' LIMIT 1").fetchone() and c.execute('SELECT 1 FROM save_samples LIMIT 1').fetchone():source='save'
        self.space.currentIndexChanged.connect(self.select)
        bar=row(5);ll.addLayout(bar)
        self.pick_spaces=button('多选工作区',self.choose_spaces);bar.addWidget(self.pick_spaces)
        bar.addWidget(button('全选',lambda:self.space.setCurrentIndex(0) if self.space.currentIndex()!=0 else self.select()))
        bar.addWidget(button('清空',lambda:[i.setCheckState(NO) for i in rows(self.runs)]))
        self.count=label('',GRAY,12);ll.addWidget(self.count)
        right=QWidget();splitter.addWidget(right);vl=QVBoxLayout(right);vl.setContentsMargins(8,0,0,0);vl.setSpacing(10)
        splitter.setSizes([265,1100]);splitter.setChildrenCollapsible(False)
        bar=row(7);vl.addLayout(bar)
        self.source=combo([('sample','探针与校准'),('save','自动存档')]);self.source.setCurrentIndex(self.source.findData(source))
        self.tag=MetricMenu([('*TOTAL','全球合计'),('*AVG','国家均值')]+[(k,k+' '+NAMES.get(k,'')) for k in sorted(tags)],group=country,flat_limit=12)
        self.tag.setCurrentIndex(max(0,self.tag.findData(parent.tag or 'GER')))
        self.tag.setEditable(True);self.tag.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.tag.setMinimumContentsLength(8);self.tag.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.source);bar.addWidget(self.tag,1)
        self.a=metric_box('DIV');self.b=metric_box('INF' if source=='sample' else 'SAVE_MIL',True)
        for tag,w in [('A',self.a),('B',self.b)]:
            bar.addWidget(label(tag,MINT,14,True));bar.addWidget(w,2)
        self.source.currentIndexChanged.connect(self.fields);self.fields()
        bar=row(7);vl.addLayout(bar)
        self.mode=combo([('line','各局趋势'),('means','工作区均值对比'),('band','工作区均值 ± 标准差'),('bar','各局末值对比'),('scatter','A / B 相关散点'),('change','各局净变化'),('n','工作区样本量')])
        bar.addWidget(self.mode,1)
        self.focus_metric=combo([('both','A + B'),('A',choose('仅 A','A only')),('B',choose('仅 B','B only'))])
        bar.addWidget(self.focus_metric)
        self.scaled=QCheckBox(choose('缩放 0–100','Scale 0–100'))
        self.scaled.setToolTip(choose('每条曲线按各自的最小值和最大值缩放，常量显示为 50，表格保留原值。',
                                       'Scale each line by its own range. Constants show as 50. Tables keep original values.'))
        bar.addWidget(self.scaled)
        self.lo=QLineEdit();self.hi=QLineEdit()
        for widget,desc in [(self.lo,'起始日'),(self.hi,'结束日')]:
            widget.setPlaceholderText(display(desc+'  年.月.日'));widget.setMaximumWidth(175);widget.setClearButtonEnabled(True);bar.addWidget(widget)
        self.start=button('生成分析',self.execute);self.start.setObjectName('main');bar.addWidget(self.start)
        self.mean_options=QWidget();vl.addWidget(self.mean_options)
        bar=row(7);bar.setContentsMargins(0,0,0,0);self.mean_options.setLayout(bar)
        self.mean_view=QTabBar()
        self.mean_view.setExpanding(False)
        self.mean_view.addTab(choose('均值曲线','Mean curves'))
        self.mean_view.addTab(choose('汇总柱图','Summary bars'))
        bar.addWidget(self.mean_view)
        self.frequency=combo([('daily',choose('按日','Daily')),('monthly',choose('按月','Monthly'))])
        bar.addWidget(self.frequency)
        self.method=combo([('period','时段均值'),('final','各局末值的均值'),('change','各局净变化的均值')])
        self.method.hide()
        bar.addWidget(self.method)
        self.plot_value=combo([('mean','工作区均值'),('difference','较基准差值'),('relative','相对变化%')])
        bar.addWidget(self.plot_value)
        bar.addWidget(label('基准工作区',GRAY,12))
        self.baseline=combo([]);self.baseline.setMinimumContentsLength(7)
        self.baseline.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.baseline,1)
        self.common=QCheckBox(display('仅共同日期'));bar.addWidget(self.common)
        self.common.setToolTip(choose('每个指标只保留所有已选对局都有该指标的日期。任一局完全缺失时，该指标没有共同日期。',
                                      'For each metric, keep only dates present in every selected run. A run with no values leaves no shared dates.'))
        self.mean_options.hide()
        self.chart=Plot('experiments')
        vert=QSplitter(Qt.Orientation.Vertical);vl.addWidget(vert,1);vert.addWidget(self.chart)
        self.tabs=QTabWidget();vert.addWidget(self.tabs);vert.setSizes([410,235]);vert.setChildrenCollapsible(False)
        for key,title,columns in [('groups','工作区末值汇总',GROUP),('means','工作区均值对比',MEANS),('details','各局统计',DETAIL),('days','逐日汇总',DAY)]:
            columns={'metric':'指标',**columns}
            tab=table(list(columns.values()));self.tabs.addTab(tab,display(title))
            h=tab.horizontalHeader();h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            tab.setMinimumHeight(106)
            for j,k in enumerate(columns):
                width=180 if k=='metric' else 152 if k=='space' else 112 if k in ('start','end','first_end','last_end','date') else 101
                if key=='means':
                    width=max(width,h.fontMetrics().horizontalAdvance(tab.horizontalHeaderItem(j).text())+30)
                h.resizeSection(j,width)
            self.tables[key]=(tab,columns)
        self.note=label('',AMBER,12);self.note.setWordWrap(True);vl.addWidget(self.note)
        self.mean_table=self.tables['means'][0]
        self.mean_table.horizontalHeaderItem(4).setToolTip(choose('差值 ÷ 基准均值的绝对值 × 100。基准为零时留空。',
                                                                  'Difference divided by the absolute baseline mean × 100. Blank for a zero baseline.'))
        self.mode.currentIndexChanged.connect(self.switch_mode)
        self.tabs.currentChanged.connect(self.switch_tab)
        self.mean_view.currentChanged.connect(self.switch_mean_view)
        self.frequency.currentIndexChanged.connect(self.switch_mean_view)
        self.method.currentIndexChanged.connect(self.replot)
        self.plot_value.currentIndexChanged.connect(self.replot)
        self.baseline.currentIndexChanged.connect(self.replot)
        self.common.toggled.connect(self.replot)
        self.focus_metric.currentIndexChanged.connect(self.replot)
        self.scaled.toggled.connect(self.replot)
        self.runs.itemChanged.connect(self.dirty)
        self.tag.currentTextChanged.connect(self.dirty)
        for w in [self.source,self.a,self.b]:w.currentIndexChanged.connect(self.dirty)
        for w in (self.lo,self.hi):w.textChanged.connect(self.dirty)
        self.dirty();QTimer.singleShot(0,self.execute)
    def multi(self):
        if not self.payload or self.stale or self.task and self.task.isRunning():
            self.note.setText(display('请先按当前选择生成分析。'));return
        from lab import show_lab
        params=self.payload[0].copy();keys=[params.pop('field'),params.pop('other')]
        keys=[k for k in keys if k]
        keys+=['SAVE_CIV' if params['source']=='save' else 'MIL']
        params['groups']=self.selection
        show_lab(self.parent(),params,list(dict.fromkeys(keys)))
    def fields(self,*_):
        for w in (self.a,self.b):
            last=w.currentData();w.blockSignals(True);w.clear()
            if w==self.b:w.addItem(display('不配对'),'')
            avail=SAVE_KEYS.values() if self.source.currentData()=='save' else [k for k,v in FIELDS.items() if v[0]!='存档']
            for k in avail:w.addItem(display(HEAD[k]),k)
            default='DIV' if w==self.a else ('SAVE_MIL' if self.source.currentData()=='save' else 'MIL')
            w.setCurrentIndex(w.findData(last) if w.findData(last)>=0 else max(0,w.findData(default)))
            w.blockSignals(False);w.caption()
    def select(self,*_):
        key=self.space.currentData();self.runs.blockSignals(True)
        for obj in rows(self.runs):obj.setCheckState(CHECK if key in ('*',obj.data(Qt.ItemDataRole.UserRole)[0]) else NO)
        self.runs.blockSignals(False);self.dirty()
    def choose_spaces(self):
        menu=QMenu(self)
        for k,(name,_) in self.mapping.items():
            entries=[obj for obj in rows(self.runs) if obj.data(Qt.ItemDataRole.UserRole)[0]==k]
            n=sum(obj.checkState()==CHECK for obj in entries)
            action=menu.addAction(f'{name}   {n}/{len(entries)}')
            action.setCheckable(True);action.setEnabled(bool(entries));action.setChecked(bool(entries) and n==len(entries))
            action.triggered.connect(lambda on,items=entries:self.mark_runs(items,on))
        try:menu.exec(self.pick_spaces.mapToGlobal(self.pick_spaces.rect().bottomLeft()))
        finally:menu.deleteLater()
    def mark_runs(self,items,on):
        with QSignalBlocker(self.runs):
            for obj in items:obj.setCheckState(CHECK if on else NO)
        self.dirty()
    def switch_mode(self,*_):
        comparing=self.mode.currentData()=='means'
        self.mean_options.setVisible(comparing)
        self.scaled.setVisible(self.mode.currentData()=='line')
        if self.stale or self.payload is None:self.chart.setdata([])
        with QSignalBlocker(self.tabs):
            if comparing:self.tabs.setCurrentWidget(self.mean_table)
            elif self.tabs.currentWidget()==self.mean_table:self.tabs.setCurrentIndex(0)
        self.replot()
    def switch_tab(self,*_):
        if self.tabs.currentWidget()==self.mean_table:
            self.mode.setCurrentIndex(self.mode.findData('means'))
    def mean_method(self):
        return self.frequency if self.mean_view.currentIndex()==0 else self.method
    def switch_mean_view(self,*_):
        curves=self.mean_view.currentIndex()==0
        self.frequency.setVisible(curves)
        self.method.setVisible(not curves)
        monthly=self.mean_method().currentData()=='monthly'
        self.common.setText(choose('仅共同月份','Shared months only') if monthly else display('仅共同日期'))
        self.common.setToolTip(choose('按指标保留全部已选对局都有数据的月份，各局采样日期可不同。',
                                      'Each selected run must have this metric in the month. Days can differ.') if monthly else
                               choose('每个指标只保留所有已选对局都有该指标的日期。','Keep dates available in every selected run for each metric.'))
        self.replot()
    def dirty(self,*_):
        picks=checked(self.runs);n=len({k for k,_ in picks})
        self.count.setText(choose(f'已选 {n} 个工作区 · {len(picks)} / {self.runs.count()} 局',f'{n} workspaces · {len(picks)} / {self.runs.count()} runs'))
        self.mean_table.setRowCount(0)
        self.mean_options.setEnabled(False)
        if self.mode.currentData()=='means':self.chart.setdata([])
        self.stale=True;self.note.setText(display('选择范围后点击「生成分析」。日期留空时使用整个对局。'))
    def execute(self,*_):
        if self.task and self.task.isRunning():return
        try:
            picks=checked(self.runs);items=[]
            for k,(name,db) in self.mapping.items():
                runs=[r for w,r in picks if w==k]
                if runs:items.append((name,db,runs))
            if not items:raise ValueError('请先勾选需要比较的对局。')
            start,end=date_key(self.lo.text()),date_key(self.hi.text())
            if start and end and start>end:raise ValueError('开始日期不能晚于结束日期')
            text=self.tag.currentText().strip()
            tag=self.tag.currentData() if text==self.tag.itemText(self.tag.currentIndex()) else text.upper().split(' ')[0]
            if tag not in ('*TOTAL','*AVG') and not re.fullmatch('[A-Z0-9]{3}',tag or ''):raise ValueError('请填写三位国家代码或从列表选择国家')
            params=dict(tag=tag,source=self.source.currentData(),field=self.a.currentData(),other=self.b.currentData(),start=start,end=end)
            self.payload=None;self.stale=False;self.start.setEnabled(False);self.note.setText(display('正在按对局汇总…'))
            self.selection=items
            self.task=Evaluate(items,params,self);self.task.failed.connect(self.failed)
            self.task.ready.connect(self.render);self.task.finished.connect(lambda:self.start.setEnabled(True));self.task.start()
        except ValueError as e:self.note.setText(display(str(e)))
    def failed(self,msg):
        self.stale=True;self.note.setText(display(msg))
    def render(self,payload):
        if self.stale:return
        self.payload=payload;params,runs,stats=payload
        self.mean_options.setEnabled(True)
        self.chart.axes={}
        old=self.baseline.currentData()
        with QSignalBlocker(self.baseline):
            self.baseline.clear()
            for name in dict.fromkeys(ws for ws,_,_ in runs):self.baseline.addItem(name,name)
            self.baseline.setCurrentIndex(max(0,self.baseline.findData(old)))
        if not params['other']:
            with QSignalBlocker(self.focus_metric):self.focus_metric.setCurrentIndex(0)
        metrics=[('A',params['field'],stats)]
        if params['other']:metrics.append(('B',params['other'],stats['B']))
        for key in ('groups','details','days'):
            data=[dict(r,metric=slot+' · '+display(HEAD[field])) for slot,field,summary in metrics for r in summary[key]]
            if key=='details':
                for r in data:r['run_name']=self.run_names.get((r['space'],r['run']),'')
            self.fill_table(key,data)
        self.draw()
    def fill_table(self,key,data):
        tab,columns=self.tables[key]
        tab.setSortingEnabled(False);tab.setUpdatesEnabled(False);tab.setRowCount(len(data))
        for i,r in enumerate(data):
            for j,k in enumerate(columns):
                value=r.get(k)
                text=number(round(value,2)) if k=='relative' and value is not None else number(value)
                o=Numeric(text if k in ('space','baseline','run_name') else display(text));o.setData(Qt.ItemDataRole.UserRole,value)
                o.setToolTip(display(str(value) if value is not None else '缺少数据'));tab.setItem(i,j,o)
        tab.setUpdatesEnabled(True);tab.setSortingEnabled(True);tab.sortItems(0,Qt.SortOrder.AscendingOrder)
    def replot(self,*_):
        self.chart.axes={}
        self.draw()
    def compare_workspaces(self,runs,slots,title):
        method=self.mean_method().currentData();common=self.common.isChecked()
        baseline=self.baseline.currentData()
        column=self.plot_value.currentData()
        curves=method in ('daily','monthly')
        monthly=method=='monthly'
        result_rows=[];series=[];warnings=[];comparison={}
        spaces=list(dict.fromkeys(ws for ws,_,_ in runs))
        if len(spaces)==1:
            warnings.append(choose('勾选其他工作区的对局并重新生成，可跨区比较。','Add runs from other workspaces and regenerate to compare.'))
        for slot,key,_,_ in slots:
            caption=slot+' · '+display(HEAD[key])
            data=workspace_means(runs,slot,method,baseline,common)
            result_rows.extend(dict(r,metric=caption) for r in data)
            if curves:
                lines={s:[] for s in spaces}
                for r in data:
                    if not r['date']:continue
                    date=r['date']+('.01' if monthly else '')
                    space=r['space']
                    if r['n']:lines[space].append((date,r.get(column)))
                    block=comparison.setdefault(date,[r['date']])
                    if space==spaces[0]:block.append(caption+'   ·   '+self.plot_value.currentText())
                    value=number(round(r[column],4)) if r.get(column) is not None else '—'
                    if column=='relative' and r.get(column) is not None:value+='%'
                    count=choose(f"{r['n']}/{r['runs']} 局",f"{r['n']}/{r['runs']} runs")
                    block.append(f"  {space}    {value}    ·   {count}")
                for space,points in lines.items():series.append((slot+' · '+space+' / '+display(HEAD[key]),points))
            else:series.append((caption,[(r['space'],r.get(column)) for r in data]))
            if not any(r['n'] for r in data):
                warnings.append(slot+' '+(choose('无共同月份','No shared months') if common and monthly else
                                          choose('无共同日期','No shared dates') if common and method!='change'
                                           else choose('有效数据不足','Insufficient data')))
            elif any(r['n']<r['runs'] for r in data):
                warnings.append(slot+' '+choose('部分对局缺少数据，请核对有效局数。','Some runs lack data. Check valid run counts.'))
        self.mean_result=dict(method=method,plotted=column,common_dates=common,baseline=baseline,metrics=[s[0] for s in slots],rows=result_rows)
        self.fill_table('means',result_rows)
        header=self.mean_table.horizontalHeader()
        columns=list(self.tables['means'][1])
        date_col=columns.index('start')
        self.mean_table.horizontalHeaderItem(date_col).setText(choose('游戏月份','Game month') if monthly else display('游戏日期' if curves else '开始日期'))
        self.mean_table.setColumnHidden(columns.index('end'),curves)
        header.moveSection(header.visualIndex(date_col),1 if curves else date_col)
        self.tabs.setCurrentWidget(self.mean_table)
        title+='   /   '+self.mean_method().currentText()
        if column!='mean':
            title+='   /   '+self.plot_value.currentText()+' · '+baseline
        if common:title+='   ·   '+self.common.text()
        self.chart.setdata(series,'line' if curves else 'bar',title,subject=country_subject(self.payload[0]["tag"],self),monthly=monthly,color_cycle=len(spaces) if curves else 0,
                           comparison={d:'\n'.join(lines) for d,lines in comparison.items()})
        explanations={
            'period':choose('先算每局有效日期的均值，再按局等权平均。','Average valid days per run, then give each run equal weight.'),
            'daily':choose('同日各局等权平均。悬停对比各工作区数值和有效局数。','Equal weight per run each day. Hover to compare values and run counts.'),
            'monthly':choose('先算每局月均值，再按局等权平均。悬停查看同月对比。','Average days per run, then runs per month. Hover to compare months across workspaces.'),
            'final':choose('每局取最后一个有效值再平均，末值日期可能不同。','Average the last valid value of each run. End dates may differ.'),
            'change':choose('每局末值减初值再平均，至少需要两个有效日期。','Average final minus initial values. Each run needs two valid dates.')}
        units=choose('缺失值不补零。比例指标保留 0–1 原值。','Missing values are excluded. Ratios use raw 0–1 values.')
        if column=='relative':units=choose('差值 ÷ 基准均值的绝对值 × 100。基准为零或缺失时留空。',
                                          'Difference divided by the absolute baseline mean × 100. Blank if the baseline is zero or missing.')
        elif column=='difference':units=choose('差值为工作区均值减基准均值。基准缺失时留空。','Workspace mean minus baseline. Blank if the baseline is missing.')
        self.note.setText('  '.join([explanations[method],units,*warnings]))
    def draw(self,*_):
        if not self.payload or self.stale:return
        p,runs,stats=self.payload;mode=self.mode.currentData()
        field=p['field'];other=p['other']
        base={'*TOTAL':'全球合计','*AVG':'国家均值'}.get(p['tag'],p['tag'])
        self.focus_metric.setEnabled(bool(other) and mode!='scatter')
        self.scaled.setVisible(mode=='line')
        scale=mode=='line' and self.scaled.isChecked()
        slots=[('A',field,stats,1)]
        if other:slots.append(('B',other,stats['B'],2))
        focus=self.focus_metric.currentData()
        if other and mode!='scatter' and focus!='both':slots=[s for s in slots if s[0]==focus]
        title=base+'   /   '+self.mode.currentText()
        if mode=='means':
            self.compare_workspaces(runs,slots,title)
            return
        if scale:title+=choose('   ·   缩放 0–100','   ·   Scaled 0–100')
        series=[];kind='line';contexts=[]
        sources={(name,run):db for name,db,ids in self.selection for run in ids}
        def caption(slot,key):return slot+' · '+display(HEAD[key])
        def run_title(ws,num):
            name=self.run_names.get((ws,num))
            return f'{ws} #{num}'+(' · '+name if name else '')
        if mode=='scatter':
            kind='scatter';title+='    X '+HEAD[field]+'    Y '+HEAD.get(other,'请选择 B')
            if other:
                for ws,num,points in runs:
                    series.append((run_title(ws,num),[(x,y,d) for d,x,y in points if x is not None and y is not None]))
        elif mode=='line':
            for ws,num,points in runs:
                for slot,key,_,idx in slots:
                    values=[(pt[0],pt[idx]) for pt in points if pt[idx] is not None]
                    if scale and values:
                        lo=min(y for _,y in values);hi=max(y for _,y in values)
                        values=[(d,(y-lo)*100/(hi-lo) if hi!=lo else 50) for d,y in values]
                    series.append((caption(slot,key)+' / '+run_title(ws,num),values))
                    contexts.append((sources[ws,num],num,p['tag']) if (ws,num) in sources and not p['tag'].startswith('*') else None)
        elif mode in ('band','n'):
            kind='band' if mode=='band' else 'line'
            for ws in dict.fromkeys(s for s,_,_ in runs):
                for slot,key,summary,_ in slots:
                    values=[(r['date'],r['mean'],r['sd']) if mode=='band' else (r['date'],r['n'])
                            for r in summary['days'] if r['space']==ws]
                    series.append((caption(slot,key)+' / '+ws,values))
        else:
            kind='bar';value='final' if mode=='bar' else 'change'
            for slot,key,summary,_ in slots:
                series.append((caption(slot,key),[(run_title(r['space'],r['run']),r.get(value)) for r in summary['details']]))
        self.chart.setdata(series,kind,title,contexts,subject=country_subject(p["tag"],self))
        ends={r.get('end') for _,_,summary,_ in slots for r in summary['details'] if r['n']}
        note=[]
        for slot,_,summary,_ in slots:
            n=sum(r['n'] for r in summary['groups'])
            note.append(choose(f'{slot} 有效 {n}/{len(runs)} 局',f'{slot} valid in {n}/{len(runs)} runs') if n else
                        choose(f'{slot} 无数据，请检查来源、日期或国家',f'No {slot} data. Check source, dates and country.'))
        if mode=='scatter':
            if not other:note.append(choose('请选择 B 指标后生成分析','Select B and regenerate the analysis'))
            elif not self.chart.data:note.append(choose('A 和 B 没有同日有效数据','No same-day pairs for A and B'))
            else:note.append('同日配对，相关系数见各局统计。相关不代表因果')
        elif mode=='band':note.append('阴影为同日均值 ± 总体标准差，各日样本量可能不同')
        if len(ends)>1:note.append('末值日期不同，建议设置统一日期并核对各局终点')
        if p['tag'].startswith('*'):note.append('仅纳入当日有值国家，比例指标请优先选均值')
        note.append(choose('各曲线独立缩放，表格保留原值','Lines scaled separately. Tables keep raw values.') if scale else '数值采用原始单位，百分比以 0–1 表示')
        self.note.setText(display('   ·   '.join(note)))
    def export(self,fmt):
        if self.stale or not self.payload or self.task and self.task.isRunning():
            self.note.setText(display('请先按当前选择生成分析。'));return
        p,runs,stats=self.payload
        title='对局分析 - '+p['tag'].replace('*','')+' - '+re.sub(r'[<>:"/\\|?*]','_',HEAD[p['field']])+' - '+time.strftime('%Y%m%d %H%M%S')
        if fmt=='csv':
            path=choose_table(self,'导出表格',self.lib.path/'导出'/title)
            if not path:return
            try:
                with table_writer(path) as writer:
                    prefix=['来源','国家','指标A','指标B'];meta=[p['source'],p['tag'],p['field'],p['other']]
                    if self.tabs.currentWidget()==self.mean_table:
                        prefix+=['统计方式',self.common.text(),'起始日','结束日']
                        meta+=[self.mean_method().currentText(),int(self.common.isChecked()),p['start'],p['end']]
                    self.tabs.currentWidget().write_table(writer,prefix=display(prefix),metadata=meta)
                self.note.setText(display('已保存  '+path))
            except (OSError,ValueError) as e:QMessageBox.warning(self,display('导出失败'),str(e))
            return
        title+='.'+fmt
        if fmt=='zip':title='各国全指标报表 - '+time.strftime('%Y%m%d %H%M%S')+'.zip'
        path,_=QFileDialog.getSaveFileName(self,display('导出'),str(self.lib.path/'导出'/title),display(f'{fmt.upper()} (*.{fmt})'))
        if not path:return
        try:
            if fmt=='zip':
                self.start.setEnabled(False);self.note.setText(display('按已选对局、日期和来源汇总全部国家及指标…'))
                self.task=Evaluate(self.selection,p,self);self.task.destination=path
                self.task.ready.connect(lambda path:self.note.setText(display('已保存  '+path)))
                self.task.failed.connect(self.failed);self.task.finished.connect(lambda:self.start.setEnabled(True))
                self.task.start();return
            if fmt=='png':
                if not self.chart.snapshot().save(path,'PNG'):raise OSError('保存失败')
            elif fmt=='json':
                output=dict(query=p,summary=stats,observations=[dict(space=s,run=r,run_name=self.run_names.get((s,r),''),points=pts) for s,r,pts in runs],columns=['date','A','B'])
                if self.mode.currentData()=='means':output['workspace_means']=self.mean_result
                transaction(path,output)
            self.note.setText(display('已保存  '+path))
        except OSError as e:QMessageBox.warning(self,display('导出失败'),display(str(e)))
    def done(self,value):
        if self.task and self.task.isRunning():self.task.requestInterruption();self.task.wait()
        super().done(value)

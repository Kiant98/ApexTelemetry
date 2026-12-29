"""Deployed units, attributed manpower and national equipment coverage."""
from i18n import display,choose
import contextlib,json,hashlib,time
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QTabWidget,QLineEdit,QComboBox,
    QHeaderView,QCheckBox,QFileDialog,QMessageBox,QProgressDialog,QAbstractItemView)
from probe import FIELDS,NET_KEYS,whole_count
from army_equipment import probe_coverage
from labels import NAMES
from local_api import reader
from desktop import label,button,combo,cell,table,box,row,WHITE,GRAY,MINT,AMBER
from graphs import Plot,number,country_subject
from formation_data import frames,changes,totals,ratio,delta
from table_export import choose_table,table_writer

def pct(v):
    return '—' if v is None else f'{v:.2%}'
def change(v,unit=''):
    if v is None:return '—'
    if unit:return f'{v*100:+.2f} {unit}'
    return f'{v:+,}' if v else '0'

HEAD=['编制名称','师数','变化','人员满编率','陆军师齐装率（估算）','上次师数','满编率变化','实有人数','应有人数','人员缺额','满编师数','来源国','编制编号','有效实装','估算应配']
def template_row(r):
    return [r['name'],number(r['count']),change(r['change']),pct(r['fill']),pct(r.get('equipment_fill')),number(r['previous']),change(r['fill_change'],'百分点'),
            number(r['people']),number(r['required']),number(r['shortage']),number(r['full']),r['owner'] or '—',r['id'],
            number(whole_count(r.get('equipment_ready'))),number(whole_count(r.get('equipment_need')))]

def equipped(shot):
    pair=probe_coverage(shot,NET_KEYS)
    return pair[0]/pair[1] if pair else None
EQUIP=[k for k,(g,l,v) in FIELDS.items() if l.endswith('库存') and g in ('装备','燃油与运输','旧版校准')]
def gear_stats(shot,k):
    stored=shot.get(k);used=shot.get(k+'_USED');need=shot.get(k+'_NEED')
    return whole_count(stored),whole_count(used),whole_count(need),ratio(used,need),ratio(stored,need),ratio(stored,used)
def setup_grid(headers,widths):
    tab=table(headers);tab.setWordWrap(False)
    tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    for i,width in enumerate(widths):tab.setColumnWidth(i,width)
    return tab
def fill_grid(grid,rows,emphasize):
    grid.setUpdatesEnabled(False);grid.setRowCount(len(rows))
    for i,vals in enumerate(rows):
        for j,v in enumerate(vals):
            grid.setItem(i,j,cell(v,MINT if j in emphasize else WHITE,j>0))
    grid.setUpdatesEnabled(True)

class Forces(QWidget):
    def __init__(self,win,standalone=False):
        super().__init__();self.win=win;self.standalone=standalone;self.key=None;self.data=[];self.snapshots=[]
        self.frame=None;self.series_key='all';self.tag=''
        v=QVBoxLayout(self);v.setContentsMargins(0,9,0,0);v.setSpacing(7)
        bar=row(6);v.addLayout(bar)
        self.source=label('',GRAY,12);self.source.setWordWrap(True);bar.addWidget(self.source,1)
        if not standalone:
            bar.addWidget(button(choose('分类分析','By type'),self.analyse_units))
            bar.addWidget(button('读取本地存档',self.browse))
        bar.addWidget(button('导出',self.export))
        cards=row(6);v.addLayout(cards);self.cards=[]
        for title in ('部队数量（师）','较上次变化','人员满编率','人员缺额','陆军师齐装率'):
            w,lay=box(8,'tile',3);lay.addWidget(label(title,GRAY,12))
            num=label('—',MINT if not self.cards else WHITE,17,True,True);lay.addWidget(num)
            cards.addWidget(w,1);self.cards.append(num)
        self.cover_title=lay.itemAt(0).widget()
        self.cover_title.setWordWrap(True)
        self.summary=label('',GRAY,12);self.summary.setWordWrap(True);v.addWidget(self.summary)
        self.tabs=QTabWidget();v.addWidget(self.tabs,1)
        page=QWidget();l=QVBoxLayout(page);l.setContentsMargins(0,6,0,0);l.setSpacing(5)
        bar=row(6);l.addLayout(bar)
        self.search=QLineEdit();self.search.setPlaceholderText(display('编制名称 / 编号 / 来源国'));self.search.setClearButtonEnabled(True);bar.addWidget(self.search,1)
        self.idle=QCheckBox(display('含未部署'));bar.addWidget(self.idle)
        self.base=combo([('prev','与前一档比'),('first','与首档比')]);bar.addWidget(self.base)
        self.grid=setup_grid(HEAD,[172,60,66,108,164,86,136,99,99,99,86,78,82,108,108]);l.addWidget(self.grid)
        self.grid.cellDoubleClicked.connect(self.show_template)
        self.tabs.addTab(page,display('各编制'))
        self.equipment=setup_grid(['装备','库存率','实装率','库存','库存变化','现役','应配','缺装','库存 / 现役'],[130,89,89,99,102,105,105,92,112])
        if not standalone:
            self.army_panel=win.atlas.page('陆军编制','陆军明细','营连参数','兵员来源')
            self.tabs.addTab(self.army_panel,display('编制明细'))
            self.tabs.addTab(self.equipment,display('装备保障'))
        self.equipment.cellDoubleClicked.connect(self.show_item)
        trend=QWidget();t=QVBoxLayout(trend);t.setContentsMargins(0,6,0,0);t.setSpacing(3)
        from metric_menu import MetricMenu
        self.curve=MetricMenu();self.curve.setMinimumContentsLength(10)
        t.addWidget(self.curve);self.plot=Plot('force_view');t.addWidget(self.plot,1);self.tabs.addTab(trend,display('变化趋势'))
        self.hint=label('',AMBER,12);self.hint.setWordWrap(True);v.addWidget(self.hint)
        self.search.textChanged.connect(self.list_units);self.idle.toggled.connect(self.list_units)
        self.base.currentIndexChanged.connect(self.render);self.curve.currentIndexChanged.connect(self.draw);self.tabs.currentChanged.connect(self.message)
    def analyse_units(self):
        self.tabs.setCurrentWidget(self.army_panel)
        self.army_panel.analyse_units()

    def refresh(self,*_):
        w=self.win
        if self.standalone or w.tabs.currentWidget()!=self or not w.tag:return
        run=w.world['run'];key=(w.opts.db,run,w.tag,w.feed.rev)
        if key==self.key:return
        if self.key is not None and key[:3]!=self.key[:3]:
            self.search.clear();self.curve.clear()
        self.key=key;self.tag=w.tag
        with contextlib.closing(reader(w.opts.db)) as c:
            c.execute('BEGIN')
            self.data=frames(c,run,w.tag)
            self.snapshots=[(stamp,json.loads(raw)) for stamp,raw in c.execute("""SELECT stamp,data FROM records
                WHERE run=? AND tag=? AND kind='sample' ORDER BY id DESC LIMIT 2""",(run,w.tag))][::-1]
        self.render()
    def render(self,*_):
        self.frame=None
        if self.data:
            self.frame=changes(self.data,len(self.data)-1,None if self.base.currentIndex()==0 else 0)
        a=self.frame or {};total=a.get('total',{})
        last=self.snapshots[-1] if self.snapshots else ('',{})
        prior=self.snapshots[-2][1] if len(self.snapshots)>1 else {}
        self.last=last[1];self.prior=prior
        live=last[1].get('DIV') is not None and (not self.data or last[0]>=a['date'])
        if live:
            n=last[1]['DIV'];diff=delta(n,prior.get('DIV'))
            source='快照 '+last[0][:10]
        else:
            n=total.get('count');diff=a.get('count_change');source='存档 '+a.get('date','—')[:10]
        self.source.setText(display(source+('   ·   编制 '+a['date'][:10] if live and a else '')))
        self.cards[0].setText(display(number(n)));self.cards[1].setText(display(change(diff)))
        self.cards[2].setText(display(pct(total.get('fill'))));self.cards[3].setText(display(number(total.get('shortage'))))
        observed=equipped(self.last)
        estimate=total.get('equipment_fill')
        use_probe=observed is not None and (estimate is None or last[0]>=a['date'])
        self.cover_title.setText(display('陆军师齐装率（估算）' if not use_probe and estimate is not None else '陆军师齐装率'))
        self.cards[4].setText(pct(observed if use_probe else estimate))
        self.cover_note=choose('探针按各类现役装备与应配数量中的较小值求和，再除以应配总数。存档按本机营连配置逐师估算，模组可能有差异。库存不计入。缺少应配数据时留空。',
                               'Probe coverage divides issued equipment capped by type by total requirements. Save estimates use local unit definitions per division. Mods may differ. Stockpiles are excluded. Missing requirements leave a blank.')
        stamp=('快照 '+last[0] if use_probe else '存档 '+a['date'] if estimate is not None else '')
        self.cards[4].parentWidget().setToolTip(display(stamp)+'\n'+self.cover_note)
        self.cards[4].setToolTip(self.cards[4].parentWidget().toolTip())
        if a:
            self.summary.setText(display(f"人员 {number(total['people'])} / {number(total['required'])}    ·    满编 {number(total['full'])} / {total['count']} 师    ·    启用 {sum(r['count']>0 for r in a['formations'])} 种编制"))
        else:
            self.summary.setText(display('编制和人员来自自动存档。可读取已有存档，或等待本局下一次自动保存。'))
        if self.last.get('WANT') is not None or self.last.get('QUEUE') is not None:
            self.summary.setText(display(self.summary.text()+f"    ·    AI 目标 {number(self.last.get('WANT'))} 师    ·    训练人力 {number(self.last.get('QUEUE'))}"))
        self.summary.setToolTip(display('人员满编率 = 已识别编制的实有人数之和 ÷ 应有人数之和。满编师数只计算人员达到应有人数的师。'))
        self.cards[1].setToolTip(display('总师数按最近两次国家快照比较。无快照时采用编制存档的比较基准。'))
        self.list_units()
        gear=[]
        self.keys=[k for k in EQUIP if k!='TANK' or k in self.last]
        for k in self.keys:
            stock,used,need,fill,rate,cover=gear_stats(self.last,k)
            gap=delta(need,used)
            gear.append([FIELDS[k][1][:-2],pct(rate),pct(fill),number(stock),change(delta(stock,whole_count(prior.get(k)))),number(used),number(need),
                         number(max(0,gap) if gap is not None else None),pct(cover)])
        fill_grid(self.equipment,gear,(1,2))
        old=self.curve.currentData()
        self.curve.blockSignals(True);self.curve.clear()
        for key,title in [('all','总师数'),('strength','人员满编率'),('equipment_rate','陆军师齐装率'),('people','实有与应有人数'),('full','人员满编师数')]:
            self.curve.addItem(display(title),key)
        for r in a.get('formations',[]):
            if r['count'] or r['previous']:
                self.curve.addItem(display(f"{r['name']}  ·  {r['owner']} #{r['id']}  /  师数"),'c:'+r['id'])
                self.curve.addItem(display(f"{r['name']}  ·  {r['owner']} #{r['id']}  /  满编率"),'f:'+r['id'])
                self.curve.addItem(display(f"{r['name']}  ·  {r['owner']} #{r['id']}  /  陆军师齐装率（估算）"),'q:'+r['id'])
        if not self.standalone:
            for k in self.keys:self.curve.addItem(display(FIELDS[k][1][:-2]+'  /  实装率与库存率'),'e:'+k)
        self.curve.setCurrentIndex(max(0,self.curve.findData(old)));self.curve.blockSignals(False)
        self.curve.caption()
        self.message()
    def list_units(self,*_):
        q=self.search.text().strip().casefold()
        self.units=[r for r in (self.frame or {}).get('formations',[]) if
            (self.idle.isChecked() or r['count'] or r['previous']) and q in (r['name']+' '+r['id']+' '+r['owner']).casefold()]
        fill_grid(self.grid,[template_row(r) for r in self.units],(1,3,4))
        for i,r in enumerate(self.units):self.grid.item(i,0).setToolTip(display(f"{r['name']}    #{r['id']}    {r['owner']}"))
    def show_item(self,i,j):
        self.curve.setCurrentIndex(self.curve.findData('e:'+self.keys[i]));self.tabs.setCurrentIndex(self.tabs.count()-1)
    def show_template(self,i,j):
        key=('q:' if j in (4,13,14) else 'f:' if j in (3,6) else 'c:')+self.units[i]['id'];index=self.curve.findData(key)
        if index>=0:self.curve.setCurrentIndex(index);self.tabs.setCurrentIndex(self.tabs.count()-1)
    def message(self,*_):
        chart=self.tabs.currentIndex()==self.tabs.count()-1
        for num in self.cards:num.parentWidget().setVisible(not chart)
        self.summary.setVisible(not chart)
        if self.tabs.currentIndex()==0:
            previous=(self.frame or {}).get('previous_date')
            self.hint.setText(display('对比 '+previous[:10]+'   ·   ' if previous else '')+choose('双击师数、人员满编率或齐装率查看趋势。旧档可在“分类分析”中重新读取。','Double-click counts or fill rates to view trends. Use By type to read older saves.'))
        elif self.tabs.currentWidget()==self.equipment:
            stamp=self.snapshots[-1][0][:10] if self.snapshots else '无探针快照'
            self.hint.setText(display(stamp+'   ·   库存率＝库存 ÷ 应配，实装率＝现役 ÷ 应配。缺少应配或应配为零时留空。'))
        elif chart:self.draw()
        else:self.hint.setText(self.cover_note)

    def coverage_series(self,tail,key):
        points=[]
        for rec in tail:
            if key=='equipment_rate':value=totals(rec['groups'])['equipment_fill']
            else:value=next((g.get('equipment_fill') for g in rec['groups'] if g['id']==key[2:]),None)
            if value is not None:points.append((rec['date'],100*value))
        lines=[('陆军师齐装率（估算）%',points)]
        if key=='equipment_rate' and self.snapshots and not self.standalone:
            with contextlib.closing(reader(self.win.opts.db)) as c:
                rows=c.execute("SELECT stamp,data FROM records WHERE run=? AND tag=? AND kind='sample' ORDER BY stamp,id",(self.key[1],self.tag))
                lines.insert(0,('陆军师齐装率%',[(d,100*v) for d,data in rows if (v:=equipped(json.loads(data))) is not None]))
        return lines
    def draw(self,*_):
        key=self.curve.currentData()
        if not key or self.tabs.currentIndex()!=self.tabs.count()-1:return
        series=[];tail=[]
        for r in reversed(self.data):
            if tail and (tail[-1]['campaign']!=r['campaign'] or tail[-1]['date']<r['date']):break
            tail.append(r)
        tail.reverse()
        summaries=[(r['date'],totals(r['groups'])) for r in tail]
        if key=='equipment_rate' or key.startswith('q:'):
            self.cover_lines=self.coverage_series(tail,key)
            self.plot.setdata(self.cover_lines,title=self.curve.currentText(),context=self.key[:3] if self.key else None,subject=country_subject(self.tag,self))
            self.hint.setText(self.cover_note)
            return
        if key=='all':
            series=[('存档师数',[(d,v['count']) for d,v in summaries])]
            if not self.standalone and self.snapshots:
                with contextlib.closing(reader(self.win.opts.db)) as c:
                    history=list(c.execute("SELECT stamp,json_extract(data,'$.DIV') FROM records WHERE run=? AND tag=? AND kind='sample' ORDER BY stamp,id",(self.key[1],self.tag)))
                series.append(('快照师数',history))
        elif key in ('people','strength','full'):
            for k,title in {'people':[('people','实有'),('required','应有')],'strength':[('fill','满编率 %')],'full':[('full','满编师数')]}[key]:
                series.append((title,[(d,v[k]*(100 if k=='fill' else 1)) for d,v in summaries if v[k] is not None]))
        elif key.startswith('e:'):
            k=key[2:];points=[]
            with contextlib.closing(reader(self.win.opts.db)) as c:
                for d,stock,used,need in c.execute("""SELECT stamp,json_extract(data,?),json_extract(data,?),json_extract(data,?) FROM records
                        WHERE run=? AND tag=? AND kind='sample' ORDER BY stamp,id""",('$.'+k,'$.'+k+'_USED','$.'+k+'_NEED',self.key[1],self.tag)):
                    if need and need>0:points.append((d,ratio(stock,need),ratio(used,need)))
            series=[(name,[(p[0],100*p[j]) for p in points if p[j] is not None]) for j,name in [(1,'库存率 %'),(2,'实装率 %')]]
        else:
            points=[]
            for rec in tail:
                r=next((g for g in rec['groups'] if g['id']==key[2:]),None)
                val=(r['count'] if r else 0) if key.startswith('c:') else (100*r['fill'] if r and r['fill'] is not None else None)
                points.append((rec['date'],val))
            series=[('满编率 %' if key.startswith('f:') else '编制师数',points)]
        self.plot.setdata(series,title=self.curve.currentText(),context=self.key[:3] if self.key else None,subject=country_subject(self.tag,self))
        self.hint.setText(display('各编制按存档编号区分。快照和存档采样频率不同，单个数据点无法计算变化。'))
    def export(self):
        coverage=self.tabs.currentIndex()==self.tabs.count()-1 and (self.curve.currentData() or '').startswith(('equipment_rate','q:'))
        if coverage and not any(points for _,points in self.cover_lines):
            self.hint.setText(display('当前范围没有可用样本'));return
        if self.tabs.currentWidget()==self.equipment and not self.snapshots:
            self.hint.setText(display('当前没有可导出的装备快照。'));return
        if not coverage and self.tabs.currentWidget()!=self.equipment and not self.data:
            self.hint.setText(display('请先读取存档，再导出编制明细。'));return
        path=self.win.lib.path/'导出'/(self.tag+' - 陆军建设 - '+time.strftime('%Y%m%d %H%M%S'))
        name=choose_table(self,'导出陆军建设',path)
        if not name:return
        try:
            with table_writer(name) as w:
                if coverage:
                    w.writerow(display(['国家','日期','指标','来源','陆军师齐装率%']))
                    for title,points in self.cover_lines:
                        for stamp,value in points:
                            w.writerow([self.tag,stamp,self.curve.currentText(),display('存档' if '估算' in title else '快照'),value])
                elif self.tabs.currentWidget()==self.equipment:
                    self.equipment.write_table(w,prefix=display(['国家','日期']),metadata=[self.tag,self.snapshots[-1][0]])
                else:
                    w.writerow(display(['国家','存档日期','对比日期',*HEAD]))
                    for i in range(len(self.data)):
                        info=changes(self.data,i,0 if self.base.currentIndex() else None)
                        for r in info['formations']:
                            w.writerow([self.tag,info['date'],info['previous_date'],*template_row(r)])
            self.hint.setText(display('已保存  '+name))
        except (OSError,ValueError) as e:QMessageBox.warning(self,display('导出失败'),display(str(e)))
    def browse(self):
        files,_=QFileDialog.getOpenFileNames(self,display('选择同一战役的一份或多份存档'),self.win.lib.cfg['paths']['saves'],display('存档 (*.hoi4 *.zip *.txt)'))
        if not files:return
        from studio import Scan
        tasks=[dict(path=f,space='本地',run='',cache=self.win.lib.base/'analysis-cache'/(hashlib.sha256(str(Path(f).resolve()).encode()).hexdigest()+'.json')) for f in files]
        dialog=QProgressDialog('正在解析编制…','取消',0,len(tasks),self)
        dialog.setMinimumDuration(0);dialog.setAutoClose(False);dialog.setAutoReset(False)
        scan=Scan(tasks,self);scan.progress.connect(lambda n,f:dialog.setValue(n))
        scan.finished.connect(dialog.accept);scan.start();accepted=dialog.exec();scan.requestInterruption();scan.wait()
        scan.deleteLater();dialog.deleteLater()
        if not accepted:return
        present(self.win,tasks,self.tag)

def present(win,items,tag):
    rows=[item for item in items if item.get('report',{}).get('countries') and any('formations' in v for v in item['report']['countries'].values())]
    if not rows:QMessageBox.information(win,display('陆军建设'),display('没有可识别的编制记录，请检查所选存档。'));return
    rows.sort(key=lambda item:item['report'].get('date',''))
    d=QDialog(win);d.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint);d.setWindowTitle(display('陆军建设   /   独立存档对照'))
    geo=QApplication.primaryScreen().availableGeometry();d.resize(min(1230,geo.width()-18),min(830,geo.height()-60))
    v=QVBoxLayout(d);bar=row();v.addLayout(bar)
    from metric_menu import MetricMenu
    from metric_groups import calendar,country
    nations=MetricMenu([(k,k+' '+NAMES.get(k,'')) for k in sorted({k for item in rows for k in item['report']['countries']})],group=country,flat_limit=12)
    nations.setCurrentIndex(max(0,nations.findData(tag)));bar.addWidget(nations)
    archive=MetricMenu([(i,r['report'].get('date','')+'   /   '+Path(r['path']).name) for i,r in enumerate(rows)],group=calendar,flat_limit=12)
    archive.setMinimumContentsLength(20)
    archive.setCurrentIndex(len(rows)-1);bar.addWidget(archive,1)
    v.addWidget(label('只比较同一对局标识下不晚于所选日期的存档。未识别对局标识时，外部文件独立展示。',GRAY,12))
    panel=Forces(win,True);v.addWidget(panel,1)
    def reload(*_):
        panel.tag=nations.currentData();i=archive.currentData();a=rows[i];campaign=a['report'].get('campaign')
        panel.data=[]
        for j,item in enumerate(rows[:i+1]):
            if item['run']!=a['run'] or item['space']!=a['space']:continue
            if item['report'].get('campaign')!=campaign or not campaign and not a['run'] and i!=j:continue
            r=item['report']['countries'].get(panel.tag,{})
            if 'formations' in r:panel.data.append(dict(groups=r['formations'],date=item['report'].get('date',''),campaign=campaign,aid=j))
            elif i==j:panel.data=[]
        panel.render()
        if not panel.data:panel.summary.setText(display('所选存档中没有该国的编制数据。'))
    archive.currentIndexChanged.connect(reload);nations.currentIndexChanged.connect(reload);reload()
    d.exec();d.deleteLater()

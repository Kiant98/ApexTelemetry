"""Industrial telemetry, joined by country, campaign and observation date."""
import contextlib
import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import QSplitter,QComboBox,QDialog,QVBoxLayout,QWidget
from atlas import Panel,fill,grid
from analysis_core import ordinal
from desktop import combo,button,label,row,GRAY,MINT
from graphs import Plot,number
from i18n import choose as tr,display
from industry_data import PLANTS,base_cap
from insights import paired
from local_api import reader
from probe import FIELDS,COUNT_KEYS,whole_count
from metric_menu import MetricMenu
from metric_groups import industry,industry_filters

FACTORIES=['CIV','MIL','DOCK']
BUILDS=[k for k in FIELDS if k.startswith('BUILT_')]
OUTPUT=[k for k in FIELDS if k.startswith('OUT_')]
PRODUCTION=['MOD_INDUSTRIAL_CAPACITY_FACTORY','MOD_INDUSTRIAL_CAPACITY_DOCKYARD',
            'MOD_PRODUCTION_FACTORY_MAX_EFFICIENCY_FACTOR','MOD_PRODUCTION_FACTORY_EFFICIENCY_GAIN_FACTOR',
            'MOD_PRODUCTION_FACTORY_START_EFFICIENCY_FACTOR','MOD_LINE_CHANGE_PRODUCTION_EFFICIENCY_FACTOR',
            'MOD_PRODUCTION_LACK_OF_RESOURCE_PENALTY_FACTOR','MOD_EQUIPMENT_CONVERSION_SPEED']
CONSTRUCTION=['MOD_PRODUCTION_SPEED_BUILDINGS_FACTOR','MOD_REPAIR_SPEED_FACTOR',
              'MOD_CONSUMER_GOODS_FACTOR','MOD_GLOBAL_BUILDING_SLOTS_FACTOR']
SUPPLY=['MIL','MIL_AV','DOCK','DOCK_AV','ENERGY','STEEL','ALU','RUBBER','TUNG','CHROME']
KEYS=set(FACTORIES+BUILDS+OUTPUT+PRODUCTION+CONSTRUCTION+SUPPLY+['CIV_AV','INFRA','BOMB_STATES'])

@lru_cache(maxsize=4)
def history(db,run,tag,revision):
    by_day={}
    with contextlib.closing(reader(db)) as c:
        for stamp,raw in c.execute("""SELECT stamp,data FROM records WHERE run=? AND tag=? AND kind='sample'
                                      ORDER BY stamp,id""",(run,tag)):
            if not stamp:continue
            try:
                ordinal(stamp)
                values=json.loads(raw)
            except (TypeError,ValueError):continue
            by_day[stamp[:10]]={k:v for k,v in values.items() if k in KEYS and isinstance(v,(int,float))}
    return list(by_day.items())

def series(samples,key,rate=False):
    """Snapshot endpoint rate. Do not turn a counter reset into negative production."""
    points={}
    last=None
    for date,values in samples:
        if key not in values:continue
        y=values[key]
        if not rate:
            if key in COUNT_KEYS:y=whole_count(y)
            points[date]=round(100*y,6) if key.startswith('MOD_') else y
        elif last and y>=last[1] and ordinal(date)>last[0]:
            points[date]=(y-last[1])/(ordinal(date)-last[0])
        last=ordinal(date),y
    return points

def normalize(points):
    if not points:return []
    low=min(points.values());width=max(points.values())-low
    return [(d,(y-low)*100/width if width else 50) for d,y in points.items()]

def caption(k):
    return display(FIELDS[k][1])+(' (%)' if k.startswith('MOD_') else '')

def compact(box,n=10):
    box.setMinimumContentsLength(n)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumWidth(70)
    return box

CAP='MOD_PRODUCTION_FACTORY_MAX_EFFICIENCY_FACTOR'

class IndustryPanel(Panel):
    def __init__(self,atlas,keys):
        super().__init__(atlas,keys)
        self.building=keys[0]=='建筑汇总'
        self.token=None;self.samples=[];self.status=''
        self.filter=compact(MetricMenu(flat_limit=8),tr(9,15))
        self.filter.currentIndexChanged.connect(self.filter_changed)
        self.scope=compact(combo([('', '全部范围'),('核心','核心'),('非核心','非核心')]),6)
        self.scope.currentIndexChanged.connect(self.draw)
        self.scope.setVisible(self.building)
        self.head=row(6);self.head.addWidget(self.filter,1);self.head.addWidget(self.scope)
        self.details=button(tr('速度与加成','Rates and bonuses'),self.explain)
        self.head.addStretch()
        self.toggle=button(tr('曲线','Chart'),self.draw)
        self.toggle.setCheckable(True);self.toggle.setChecked(True)
        self.toggle.setToolTip(tr('显示或收起下方图表','Toggle the chart below'))
        self.head.addWidget(self.toggle)
        self.head.addWidget(self.details)
        layout=self.layout()
        layout.insertLayout(1,self.head)
        self.find.setMinimumWidth(55)
        compact(self.mode,tr(7,13))
        self.plot=Plot('industry_view')
        self.plot.setMinimumHeight(148)
        self.curve=compact(MetricMenu(group=industry))
        self.compare=compact(MetricMenu(group=industry))
        self.chartbar=row(5)
        self.chartbar.addWidget(self.curve,1);self.chartbar.addWidget(self.compare,1)
        self.many=button(tr('多指标','Metrics'),self.more_metrics)
        self.many.setToolTip(tr('在独立窗口对比原始指标，日均曲线对应累计计数。','Compare raw metrics in a separate window. Rates use their underlying counters.'))
        self.chartbar.addWidget(self.many)
        self.charts=QWidget();v=QVBoxLayout(self.charts);v.setContentsMargins(0,0,0,0);v.setSpacing(3)
        v.addLayout(self.chartbar);v.addWidget(self.plot,1)
        self.footer=label('',MINT,12);self.footer.setWordWrap(True);self.footer.setMinimumHeight(36);v.addWidget(self.footer)
        self.charts.setMinimumHeight(226)
        split=QSplitter(Qt.Orientation.Vertical);split.setChildrenCollapsible(False)
        at=layout.indexOf(self.stack);layout.removeWidget(self.stack)
        split.addWidget(self.stack);split.addWidget(self.charts);layout.insertWidget(at,split,1)
        self.stack.setMinimumHeight(96);split.setSizes([225,265])
        self.stack.setCurrentWidget(self.grid)
        self.curve.addItem(tr('三类工厂总数','Factory totals') if self.building else tr('步兵装备 · 日均产量','Infantry · daily output'),
                           'plants' if self.building else 'rate:OUT_INFANTRY')
        for key in (FACTORIES+['CIV_AV','MIL_AV','DOCK_AV','INFRA','BOMB_STATES']+BUILDS+CONSTRUCTION if self.building else OUTPUT+PRODUCTION+SUPPLY):
            if key.startswith(('OUT_','BUILT_')) and key!='OUT_INFANTRY':
                self.curve.addItem(caption(key).replace('累计','').replace('Cumulative ','')+tr(' / 日',' / day'),'rate:'+key)
            self.curve.addItem(caption(key),key)
        self.compare.addItem(tr('不叠加','No overlay'),'')
        for k in (CONSTRUCTION+FACTORIES+['CIV_AV','INFRA','BOMB_STATES'] if self.building else PRODUCTION+SUPPLY):
            self.compare.addItem(caption(k),k)
        self.curve.currentIndexChanged.connect(self.chart_changed)
        self.compare.currentIndexChanged.connect(self.chart_changed)
        self.plot.interval.connect(self.more_metrics)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.filter_mode=None

    def filter_changed(self,*_):
        if self.mode.currentData()=='建筑汇总':
            kind=self.filter.currentData()
            key=FACTORIES[PLANTS.index(kind)] if kind in PLANTS else 'plants' if not kind else None
            if key:
                with QSignalBlocker(self.curve):self.curve.setCurrentIndex(self.curve.findData(key))
                self.curve.caption()
                self.plot.axes={}
        self.draw()

    def chart_changed(self,*_):
        self.plot.axes={}
        self.draw()

    def refresh_samples(self):
        w=self.atlas.w
        token=(str(w.opts.db),w.world.get('run'),w.tag,w.feed.rev)
        if token!=self.token:
            self.token=token
            self.draw()

    def clear(self,msg):
        super().clear(msg)
        self.last_grid=None
        self.status=msg
        self.draw()

    def present(self,key,d):
        self.status=''
        super().present(key,d)

    def load_samples(self):
        w=self.atlas.w
        self.token=(str(w.opts.db),w.world.get('run'),w.tag,w.feed.rev)
        self.samples=[]
        # An external save has no reliable association with the open campaign.
        path=self.atlas.source.currentData()
        external=bool(path and self.token[1] and Path(path).parent.absolute()!=(w.lib.path/f"第 {self.token[1]:02} 局"/'自动存档').absolute())
        self.external=bool(external)
        if not self.token[1] or not w.tag or external:return
        cutoff=self.data.get('date') if path and self.data else None
        if path and not cutoff:return
        try:
            samples=history(*self.token)
            self.samples=[(d,r) for d,r in samples if not cutoff or d<=cutoff[:10]]
        except (sqlite3.Error,OSError):self.status=tr('无法读取探针历史','Cannot read probe history')

    def make_filter(self,key,cols,rows):
        options=[]
        if key in ('建筑汇总','建筑分布','受损建筑','建造队列'):
            options=list(dict.fromkeys([*PLANTS,*[r[0] for r in rows]]))
        elif key=='省份建筑':options=cols[5:]
        elif key=='生产线':options=list(dict.fromkeys([r[6] for r in rows]+[r[7] for r in rows]))
        elif key in ('科技加成','建造加成'):options=list(dict.fromkeys(r[1] for r in rows))
        elif key=='类别汇总':options=[r[0] for r in rows]
        old=self.filter.currentData() if self.filter_mode==key else ''
        with QSignalBlocker(self.filter):
            self.filter.group=industry_filters(key,rows)
            self.filter.clear();self.filter.addItem(tr('全部类型','All types'),'')
            for x in options:self.filter.addItem(display(x),x)
            self.filter.setCurrentIndex(max(0,self.filter.findData(old)))
        self.filter_mode=key
        self.filter.caption()
        self.filter.setVisible(bool(options))
        self.scope.setVisible(key in ('省份建筑','建筑分布','受损建筑'))

    def chart_series(self):
        key=self.curve.currentData()
        compare=self.compare.currentData()
        keys=FACTORIES if key=='plants' else [key]
        curves=[]
        for code in dict.fromkeys(keys+([compare] if compare else [])):
            k=code.removeprefix('rate:')
            title=caption(k) if k==code else self.curve.currentText()
            points=series(self.samples,k,k!=code)
            curves.append((title,points))
        return curves

    def relationship(self,points):
        rows=[]
        for key in PRODUCTION+SUPPLY:
            col=series(self.samples,key)
            n,r=paired(points,col)
            rows.append([caption(key),next(reversed(col.values()),None),n,r,key])
        return ['参数','最近值','配对天数','相关系数','代码'],rows

    def draw(self,*_):
        if not hasattr(self,'filter_mode'):return
        self.load_samples()
        key=self.mode.currentData()
        tables=self.data['tables'] if self.data else {}
        date=self.data.get('date') if self.data else ''
        curves=self.chart_series()
        cols,raw=tables.get(key,([],[]))
        if key=='建筑汇总' and self.data:
            speeds={r[0]:r[1:] for r in tables['建筑速度'][1]}
            cols=cols[:4]+['分配民工','日投入IC']+cols[4:]
            raw=[r[:4]+speeds.get(r[0],[0,0,None,None])[1:3]+r[4:] for r in raw]
        if key=='参数关联':cols,raw=self.relationship(curves[0][1])
        if key in ('建造加成','科技加成'):
            cols,raw=tables.get('科技加成',([],[]))
            raw=[r for r in raw if (r[-1].startswith('production_speed_') or r[-1]=='repair_speed_factor')==self.building]
            cols=['来源','修正','加成%','日期','科技代码','修正代码']
            totals=[]
            if self.samples:
                day,values=self.samples[-1]
                totals=[[tr('国家总修正','Country total'),FIELDS[k][1],round(values[k]*100,5),day,None,k]
                        for k in (CONSTRUCTION if self.building else PRODUCTION) if k in values]
            raw=totals+[[*r[:3],date,*r[3:]] for r in raw]
        self.make_filter(key,cols,raw)
        kind=self.filter.currentData()
        scope=self.scope.currentData() if not self.scope.isHidden() else ''
        q=self.find.text().strip().casefold()
        rows=[]
        for r in raw:
            if scope and r[2]!=scope:continue
            if kind:
                if key=='生产线':
                    if kind not in r[6:8]:continue
                elif key=='省份建筑':
                    if not r[cols.index(kind)]:continue
                elif key in ('科技加成','建造加成'):
                    if r[1]!=kind:continue
                elif kind!=r[0]:continue
            if q:
                text=' '.join(map(str,r))
                if q not in (text+' '+display(text)).casefold():continue
            rows.append(r)
        self.current_rows=rows
        self.trend.setVisible(key not in ('参数关联','建造加成','科技加成'))
        self.trend.setEnabled(bool(rows) and not self.external)
        self.trend.setToolTip(tr('请从本局归档中选择存档，以免混入其他对局。','Select an archive from this run to track its history.') if self.external else '')
        if getattr(self,'last_grid',None)!=(key,cols,rows):
            self.grid.clearSelection();self.grid.setCurrentCell(-1,-1)
            fill(self.grid,cols,rows)
            self.last_grid=(key,cols,rows)
        self.summary.setText(self.header(key,tables,rows,date))
        self.note.setText(self.hint(key))
        chart_mode=key in ('建筑汇总','生产线','型号汇总','类别汇总','参数关联')
        self.toggle.setVisible(chart_mode)
        self.charts.setVisible(chart_mode and self.toggle.isChecked())
        self.many.setEnabled(bool(self.samples))
        normalized=bool(self.compare.currentData())
        title=tr('同轴缩放 0–100','Scaled 0–100') if normalized else ''
        self.plot.setdata([(name,normalize(p) if normalized else list(p.items())) for name,p in curves],
                          title=title,context=self.token[:3])
        self.footer.setText(self.speed(tables))
        self.footer.setToolTip(self.footer.text())

    def header(self,key,tables,rows,date):
        head=(str(date or '')+'  ·  '+self.token[2]+'   ') if date else display(self.status)+'   '
        if key=='建筑汇总' and self.data:
            if not tables['地区人口'][1]:return head+tr('存档中没有控制地区','No controlled states in this save')
            counts={r[0]:r[1] for r in tables[key][1]}
            return head+'  ·  '.join(display(k)+' '+number(counts.get(k)) for k in PLANTS)
        if key=='生产线' and self.data:
            head+='  '.join(display(k)+' '+number(sum(r[1] for r in rows if r[6]==k)) for k in PLANTS[1:])+'   '
        if key=='省份建筑' and self.data and not self.data['summary']['map_loaded']:
            return head+tr('缺少本机省份地图，请检测游戏路径','Detect the game directory to load the province map')
        return head+tr(f'{len(rows)} 条',f'{len(rows)} rows')

    def hint(self,key):
        if key=='省份建筑':return tr('每省一行，数字为省级建筑等级。地区工厂仅在建筑分布中统计，不重复分摊。省份归属依本机地图。','One row per province, with province building levels. State factories are counted separately. Uses the local map.')
        if key=='生产线':return tr('选中产线后可查逐档变化。日产量、逐厂效率为估算值，船坞不计效率。','Select a line for history. Unit rates and military factory efficiencies are estimates.')
        if key in ('科技加成','建造加成'):return tr('国家总修正来自探针。科技行按本机定义列出可识别来源，不能与总修正重复相加。','Country totals are sampled. Technology rows show identifiable sources from local definitions. Do not add them to totals.')
        if key=='参数关联':return tr('按下方第一项的原始序列计算同日相关性。至少三个配对日，常量不计算。双击查看详情。','Same-day Pearson r against the first unscaled series. Requires three paired observations and non-constant values.')
        if self.building:
            return tr('存档按控制地区统计，曲线取国家探针口径。队列速度按存档进度估算，受损不一定源自轰炸。','Save totals cover controlled territory. Curves use country samples. Queue speeds are estimates. Damage may have other causes.')
        return tr('选中行后用“逐档变化”追踪产线或型号。日产量按日产 IC ÷ 单件成本估算，未扣除非连续生产影响。','Select a row to track a line or model across saves. Estimated units/day = daily IC ÷ unit cost, assuming continuous production.')

    def speed(self,tables):
        bits=[]
        if self.building and '建造队列' in tables:
            rates=[r[3] for r in tables['建筑速度'][1]]
            total=sum(rates) if None not in rates else None
            bits.append(tr('队列日投入估算 ','Estimated IC/day ')+number(total)+' IC')
        if self.samples:
            date,r=self.samples[-1]
            bits.append(tr('探针 ','Probe ')+date)
            for k,title in ([(CONSTRUCTION[0],tr('建造修正','Construction'))] if self.building else
                            [(PRODUCTION[0],tr('产出修正','Output')),(CAP,tr('上限修正','Cap')),(PRODUCTION[3],tr('增长修正','Growth'))]):
                if k in r:bits.append(title+f' {r[k]*100:+.1f}%')
            if self.data and self.data.get('date') and ordinal(self.data['date'])-ordinal(date)>14:
                bits.append(tr('历史采样，非当前值','Older sample'))
        else:bits.append(tr('无对应探针样本','No matched probe samples'))
        return '  ·  '.join(bits)

    def more_metrics(self,start='',end=''):
        if not self.samples:return
        from lab import show_lab
        w=self.atlas.w
        base=self.curve.currentData().removeprefix('rate:')
        keys=(FACTORIES if base=='plants' else [base])+([self.compare.currentData()] if self.compare.currentData() else [])
        keys=list(dict.fromkeys(keys+(CONSTRUCTION[:2] if self.building else PRODUCTION[:4])))
        show_lab(w,dict(groups=[(w.lib.meta['name'],w.opts.db,[w.world['run']])],source='sample',
                        tag=w.tag,start=start if isinstance(start,str) else '',end=end or self.samples[-1][0]),keys)

    def explain(self):
        d=QDialog(self);d.setWindowTitle(self.details.text());d.resize(890,615)
        v=QVBoxLayout(d)
        tables=self.data['tables'] if self.data else {}
        v.addWidget(label(self.speed(tables),MINT,13,True))
        rows=[]
        if self.building:
            groups={r[0]:r[1:] for r in tables.get('建筑速度',([],[]))[1]}
            for name in dict.fromkeys([*PLANTS,*[r[0] for r in tables.get('建筑汇总',([],[]))[1]],*groups]):
                rows.append([name,*groups.get(name,(0,0,None,None))])
            g=grid();fill(g,['建筑','队列数','分配民工','日投入IC','每厂日投入'],rows);v.addWidget(g)
        g=grid();latest=self.samples[-1][1] if self.samples else {}
        fields=CONSTRUCTION if self.building else PRODUCTION
        mods=[[caption(k),round(latest[k]*100,4) if k in latest else None,k] for k in fields]
        if not self.building and CAP in latest:
            base=base_cap(self.atlas.w.lib.cfg['paths'].get('game'))
            if base is not None:
                mods.insert(0,[tr('效率上限估算（基础值 + 国家修正）','Estimated cap (base + country modifier)'),
                               base+latest[CAP]*100,'BASE_FACTORY_MAX_EFFICIENCY_FACTOR'])
        fill(g,['国家加成','修正%','代码'],mods);v.addWidget(g)
        g=grid()
        rates=[]
        for key in BUILDS if self.building else OUTPUT:
            values=series(self.samples,key)
            daily=series(self.samples,key,True)
            end=next(reversed(values),None)
            rates.append([caption(key),values.get(end),daily.get(end),end])
        fill(g,['指标','累计','最近区间日均','采样日期'],rates);v.addWidget(g)
        info=label(tr('建造和生产日均取最近两个有效探针采样的累计差值。计数回退或缺少样本时留空。科技来源见加成页。','Rates use the last two valid samples. Gaps and resets are not treated as output. See the bonuses page for technology sources.'),GRAY,12)
        info.setWordWrap(True);v.addWidget(info)
        try:d.exec()
        finally:d.deleteLater()

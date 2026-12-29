"""Windows desktop UI. All views query local SQLite, independently of the optional API."""
from i18n import display
import contextlib, datetime, threading, time, sqlite3, json
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF,QSize
from PySide6.QtGui import QColor,QFont,QIcon,QPixmap,QPainter,QPen,QPainterPath,QLinearGradient,QPalette
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
 QFrame,QLabel,QPushButton,QLineEdit,QComboBox,QTabWidget,QTableWidget,QTableWidgetItem,QHeaderView,
 QDialog,QMessageBox,QFileDialog,QMenu,QPlainTextEdit,QScrollArea,QAbstractItemView,QSplitter,QSizePolicy,QCheckBox)
from collector import Collector,dashboard,detail
from probe import FIELDS,DIP,install
from local_api import API, reader
from contract import VERSION,ROOT,PREFIX,PORT,mcp_config
from labels import FLAGS,NAMES,BUILDS

MINT='#62e3c1'; GRAY='#96acbc'; AMBER='#f1c382'; WHITE='#e9f1f7'
ALIGN=Qt.AlignmentFlag
LIGHT=False
LIGHT_COLORS={MINT:'#007966',GRAY:'#50667a',WHITE:'#192a39',AMBER:'#985405',
 '#10171d':'#f3f6f9','#121b22':'#ffffff','#1c2933':'#edf3f7','#205049':'#b8e6dc',
 '#8197a7':'#657d8e','#e4edf3':'#172e42','#0e141a':'#f0f4f8','#151e26':'#ffffff',
 '#26343f':'#cbd8e1','#344652':'#bfced8','#0b2522':'#ffffff','#9af5da':'#096850',
 '#1b2832':'#ffffff','#334650':'#9fb6c8','#28524e':'#b7e7de','#24343e':'#dae4ed',
 '#202e38':'#e2ebf1','#20443f':'#c8eee6','#e6fff7':'#004f43','#1d303b':'#edf6fa',
 '#1c2832':'#e9eff5','#9fb3c2':'#374f62','#2c3a45':'#d3dfe6','#9fb1bd':'#3a5269',
 '#68e3c5':'#007762','#131d24':'#f3f7fa','#354c5b':'#b1c3cf','#2b3b47':'#d6e2e9'}
def color(value):return LIGHT_COLORS.get(value,value) if LIGHT else value
def theme(app,light=False):
    global LIGHT
    LIGHT=light
    app.setStyle('Fusion')
    app.setFont(QFont('Microsoft YaHei UI',10))
    pal=app.palette()
    for key,value in {'Window':'#10171d','Base':'#121b22','WindowText':WHITE,'Text':WHITE,'Button':'#1c2933',
                      'ButtonText':WHITE,'Highlight':'#205049','HighlightedText':WHITE,'PlaceholderText':'#8197a7'}.items():
        pal.setColor(getattr(QPalette.ColorRole,key),QColor(color(value)))
    app.setPalette(pal)
    css="""
    QWidget{color:#e4edf3;font-size:13px}
    QMainWindow,QDialog{background:#0e141a}
    QMenuBar{background:#151e26;padding:2px 6px;border-bottom:1px solid #26343f}
    QMenuBar::item{padding:5px 11px;border-radius:4px}
    QMenuBar::item:selected{background:#28524e}
    QFrame#box{background:#151e26;border:1px solid #26343f;border-radius:10px}
    QFrame#tile{background:#1c2933;border-radius:7px}
    QLabel{background:transparent}
    QPushButton,QComboBox,QLineEdit{min-height:23px;border:1px solid #344652;border-radius:6px;background:#1c2933;padding:5px 10px}
    QPushButton:hover,QComboBox:hover,QLineEdit:focus{border-color:#62e3c1}
    QPushButton#main{background:#62e3c1;color:#0b2522;font-weight:700;border:1px solid #62e3c1}
    QPushButton#main:hover{background:#9af5da}
    QPushButton:disabled{color:#6e8291}
    QComboBox QAbstractItemView,QMenu,QPlainTextEdit{background:#1b2832;border:1px solid #334650;selection-background-color:#28524e}
    QMenu::item{padding:8px 22px} QMenu::item:selected{background:#28524e}
    QListWidget{background:#151e26;border:1px solid #26343f;border-radius:6px;outline:none} QListWidget::item{padding:7px} QListWidget::item:selected{background:#20443f}
    QTableWidget{background:#151e26;outline:none;border:none;gridline-color:#24343e}
    QTableWidget::item{padding:0 5px;border-bottom:1px solid #202e38}
    QTableWidget::item:selected{background:#20443f;color:#e6fff7}
    QTableWidget::item:hover:!selected{background:#1d303b}
    QHeaderView::section{background:#1c2832;color:#9fb3c2;padding:7px 4px;border:none;font-size:12px}
    QHeaderView{background:#1c2832}
    QTabWidget::pane{border:0;border-top:1px solid #2c3a45}
    QTabBar::tab{padding:9px 9px;color:#9fb1bd;border-bottom:2px solid transparent}
    QTabBar::tab:selected{color:#68e3c5;border-color:#68e3c5}
    QTabBar::tab:hover{color:white}
    QTabBar::scroller{width:44px}
    QTabBar QToolButton{background:#1c2933;color:#e4edf3;border:1px solid #344652;border-radius:4px}
    QTabBar QToolButton:hover:enabled{background:#1d303b;color:#62e3c1;border-color:#62e3c1}
    QTabBar QToolButton:pressed:enabled{background:#205049;color:#e6fff7;border-color:#62e3c1}
    QTabBar QToolButton:disabled{background:#131d24;color:#8197a7;border-color:#26343f}
    QScrollArea{border:0;background:transparent}
    QScrollBar{background:#131d24;border:none;width:9px;height:9px}
    QScrollBar::handle{background:#354c5b;border-radius:4px;min-height:20px;min-width:20px}
    QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0}
    QScrollBar::add-page,QScrollBar::sub-page{background:none}
    QSplitter::handle{background:transparent}
    QToolTip{background:#20343d;color:white;border:1px solid #587180;padding:4px}
    """
    if LIGHT:
        for old,new in LIGHT_COLORS.items():css=css.replace(old,new)
        css+="QTabBar::tab:hover{color:#006655}"
    app.setStyleSheet(css)
    for widget in app.allWidgets():
        rule=widget.property('apexRule')
        if rule:widget.setStyleSheet('color:'+color(widget.property('apexColor'))+';'+rule)
        if widget.objectName()=='overview':widget.setStyleSheet('QWidget#overview{background:'+color('#151e26')+'}')
    logo=QPixmap(96,96); logo.fill(Qt.GlobalColor.transparent)
    p=QPainter(logo); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color(MINT)),6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPointF(x,y) for x,y in [(6,79),(48,10),(90,79),(66,79),(48,49),(30,79),(6,79)]])
    p.setPen(QPen(QColor('#c4fff2'),4))
    p.drawPolyline([QPointF(x,y) for x,y in [(7,56),(30,56),(38,44),(48,65),(55,56),(88,56)]])
    p.end();app.setWindowIcon(QIcon(logo))

def label(text='',color=WHITE,size=13,bold=False,mono=False):
    w=QLabel(display(text)); w.setTextFormat(Qt.TextFormat.PlainText)
    rule=f"font-size:{size}px;font-weight:{700 if bold else 400};"+("font-family:Consolas,'Microsoft YaHei UI';" if mono else '')
    w.setProperty('apexColor',color);w.setProperty('apexRule',rule)
    w.setStyleSheet('color:'+(LIGHT_COLORS.get(color,color) if LIGHT else color)+';'+rule)
    return w
def row(gap=10):
    lay=QHBoxLayout();lay.setSpacing(gap);lay.setContentsMargins(0,0,0,0);return lay
def box(m=14,style='box',gap=10):
    w=QFrame();w.setObjectName(style)
    lay=QVBoxLayout(w);lay.setContentsMargins(m,m,m,m);lay.setSpacing(gap)
    return w,lay
def button(text,action):
    b=QPushButton(display(text));b.clicked.connect(action);b.setCursor(Qt.CursorShape.PointingHandCursor);return b
def combo(items):
    w=QComboBox()
    for k,n in items: w.addItem(display(n),k)
    return w
def table(labels):
    from widgets import Grid
    w=Grid(0,len(labels))
    w.setHorizontalHeaderLabels(display(labels));w.verticalHeader().setDefaultSectionSize(36)
    w.setShowGrid(False);w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return w
def cell(text,color=WHITE,right=False):
    item=QTableWidgetItem(display(str(text)));item.setForeground(QColor(LIGHT_COLORS.get(color,color) if LIGHT else color));item.setToolTip(display(str(text)))
    item.setTextAlignment(ALIGN.AlignVCenter|(ALIGN.AlignRight if right else ALIGN.AlignLeft))
    return item
def day(t):return t[:10] if t else '—'
def fmt(k,v):
    if v is None:return '—'
    if k in ['AI','WAR','MAJOR','CAP']:return '是' if v else '否'
    if FIELDS.get(k,('',''))[1].endswith('%'):return f'{v*100:.2f}%'
    return f'{v:,.8f}'.rstrip('0').rstrip('.')
def country(r):return (r.get('sample') or {}).get('name') or NAMES.get(r['tag'],'')
def event_text(e):
    if not e:return '暂无事件'
    if e['kind']=='event':return e['action']+'  '+e['code']+('  →  '+e['option'] if e.get('option') else '')
    if e['kind']=='war':
        from catalog import WAR_ACTIONS
        return WAR_ACTIONS.get(e['code'],e['code'])+'  '+e.get('target','')
    if e['kind']=='build':
        return {'proposal':'考虑建设','zero':'未下单','placed':'下单'}.get(e['action'],'建设')+' · '+BUILDS.get(e['code'],e['code'])+' × '+str(e['count'])
    if e['kind']=='law':return '占领法 · '+e['raw']
    return {'SET':'设置','CLEAR':'清除','REFRESH':'刷新'}.get(e['action'],'标志')+' · '+FLAGS.get(e['code'],e['code'])

from studio import Feed, Studio

class Window(QMainWindow,Studio):
    def __init__(self,opts,export):
        super().__init__()
        from panels import HEAD,DEFAULT,choose_columns
        from lab import Lab as Relations
        from experiments import Experiment
        self.opts=opts;self.export_csv=export;self.is_save=False
        from i18n import load_game
        load_game(opts.lib.cfg.get('paths',{}).get('game',''))
        self.columns=[k for k in opts.lib.cfg.get('columns',DEFAULT) if k in HEAD and k!='TAG']
        self.setWindowTitle('Apex Telemetry v'+VERSION)
        avail=QApplication.primaryScreen().availableGeometry()
        self.resize(min(avail.width()-24,1360),min(avail.height()-60,858))
        self.setMinimumSize(995,650)
        self.tag='';self.world={'rows':[],'run':0};self.rows=[];self.rev=None;self.sort=1;self.desc=True
        self.feed=Feed(opts);self.api=API(opts.db,self.feed.state,opts.port,opts.lib.base/'api.key')
        self.stopped=False
        root=QWidget();self.setCentralWidget(root)
        main=QVBoxLayout(root);main.setContentsMargins(16,12,16,10);main.setSpacing(10)
        top=row(7);main.addLayout(top)
        logo=QLabel();logo.setPixmap(QApplication.windowIcon().pixmap(30,30));top.addWidget(logo)
        from i18n import choose
        from menus import switch_language
        top.addWidget(label('Apex Telemetry',WHITE,17,True))
        top.addWidget(label('v'+VERSION,GRAY,11))
        self.language_btn=button(choose('English','简体中文'),lambda:switch_language(self))
        top.addStretch()
        self.status=label('●  正在接入',MINT);top.addWidget(self.status)
        self.runs=QComboBox();self.runs.setMinimumWidth(155);self.runs.setMaximumWidth(222)
        self.runs.currentIndexChanged.connect(self.reload)
        def compare_runs():
            dlg=Experiment(self);dlg.exec();dlg.deleteLater()
        self.compare_btn=button('统计分析',compare_runs);self.compare_btn.setObjectName('main')
        top.addWidget(self.compare_btn)
        top.addWidget(button('存档与对比',self.inspect_saves))
        out=QPushButton(display('导出表格'));menu=QMenu(out)
        for title,cat in [('国家快照','sample'),('外交战略值','dip'),('事件记录','events')]:
            for single in (True,False):
                menu.addAction(display(('所选国家' if single else '全部国家')+'   /   '+title),lambda chk=False,k=cat,s=single:self.export(k,s))
        out.setMenu(menu);top.addWidget(out)
        top.addWidget(button('采集设置',self.settings))
        gate=button('AI 接口',self.gateway);top.addWidget(gate)
        self.appearance=button('深色' if opts.lib.cfg.get('light') else '浅色',self.toggle_theme);top.addWidget(self.appearance)
        top.addWidget(self.language_btn)
        self.toolbar(main)
        kpis=row(12);main.addLayout(kpis);self.kpis=[]
        for n,t in enumerate(('最后游戏日期','累计国家代码','最近采样日的国家数','探针覆盖国家数')):
            frame,lay=box(10,gap=2);lay.addWidget(label(t,GRAY,12));num=label('—',MINT if n==0 else WHITE,20,True,True)
            lay.addWidget(num);self.kpis.append(num);kpis.addWidget(frame,1)
        splitter=QSplitter();splitter.setHandleWidth(13);main.addWidget(splitter,1)
        left,ls=box(0,gap=0);splitter.addWidget(left);left.setMinimumWidth(417)
        bar=row(6);bar.setContentsMargins(10,11,10,11);ls.addLayout(bar)
        self.count=label('国家',WHITE,15,True);bar.addWidget(self.count);bar.addStretch()
        self.search=QLineEdit();self.search.setClearButtonEnabled(True);self.search.setPlaceholderText(display('搜索国家或 TAG'))
        self.search.setMaximumWidth(205);self.search.setMinimumWidth(95);bar.addWidget(self.search,1)
        self.filter=combo(enumerate(('全部记录','最新采样日','有快照','主要国家','参战国家','AI 控制','有状态标志')))
        bar.addWidget(self.filter);bar.addWidget(button('自定义列',lambda:choose_columns(self)))
        self.search.textChanged.connect(self.populate);self.filter.currentIndexChanged.connect(self.populate)
        self.table=table([]);self.table.verticalHeader().setDefaultSectionSize(39)
        self.build_columns()
        header=self.table.horizontalHeader();header.sectionClicked.connect(self.sort_by)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(lambda *_:choose_columns(self))
        self.table.cellDoubleClicked.connect(lambda i,j:self.open_metric(self.columns[j-1]) if j else None)
        self.table.currentCellChanged.connect(self.select_country)
        ls.addWidget(self.table)
        self.notice=label('',AMBER,12);self.notice.setWordWrap(True);self.notice.setContentsMargins(13,8,10,9);ls.addWidget(self.notice)
        right,rs=box(15,gap=6);right.setMinimumWidth(475);splitter.addWidget(right);splitter.setSizes([620,675]);splitter.setChildrenCollapsible(False)
        titles=row();self.title=label('等待采样',WHITE,18,True);self.title.setWordWrap(True);self.title.setMinimumWidth(100);self.source=label('',AMBER,12,True)
        titles.addWidget(self.title,1);titles.addWidget(self.source);rs.addLayout(titles)
        self.meta=label('',GRAY,12);self.meta.setWordWrap(True);rs.addWidget(self.meta)
        from tool_tabs import ToolTabs
        self.tabs=ToolTabs(self);rs.addWidget(self.tabs,1)
        outer=QScrollArea();outer.setWidgetResizable(True)
        overview=QWidget();overview.setStyleSheet("QWidget#overview{background:"+color('#151e26')+"}");overview.setObjectName('overview')
        outer.setWidget(overview);ol=QVBoxLayout(overview);ol.setContentsMargins(0,12,4,2);ol.setSpacing(11)
        self.tabs.add_card('overview',outer,'概览')
        grid=QGridLayout();ol.addLayout(grid);self.cards={}
        for i,k in enumerate(('DIV','WANT','ALL_PLANES','FUEL','INF','CONVOY')):
            f,layout=box(10,'tile',4)
            layout.addWidget(label(FIELDS[k][1].rstrip('%'),GRAY,12))
            self.cards[k]=label('—',WHITE,18,True,True);layout.addWidget(self.cards[k])
            grid.addWidget(f,i//3,i%3);grid.setColumnStretch(i%3,1)
        t=row();ol.addLayout(t);t.addWidget(label('历史趋势',WHITE,15,True));self.samples=label('',GRAY,12);t.addWidget(self.samples)
        from metric_menu import MetricMenu
        t.addStretch();self.field=MetricMenu((k,v[1].rstrip('%')) for k,v in FIELDS.items())
        self.field.setMinimumWidth(176)
        self.field.setCurrentIndex(self.field.findData('DIV'));self.field.currentIndexChanged.connect(self.show_detail)
        from graphs import Plot
        t.addWidget(self.field);self.chart=Plot('desktop');ol.addWidget(self.chart,1)
        self.foot=label('',GRAY,12);self.foot.setWordWrap(True);ol.addWidget(self.foot)
        self.flags=label('',AMBER,12);self.flags.setWordWrap(True);ol.addWidget(self.flags)
        self.relations=Relations(self);self.tabs.add_card('trends',self.relations,'趋势与关联')
        self.tabs.currentChanged.connect(self.relations.refresh)
        from atlas import Atlas,wrap
        from contrast import World
        self.atlas=Atlas(self)
        self.nav=combo([]);self.nav.setFixedWidth(127)
        titles.addWidget(self.atlas.source);self.atlas.source.hide();titles.addWidget(self.nav)
        self.gear=table(['装备类别','库存','现役','应配','充足率','净余缺'])
        self.gear.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.gear.horizontalHeader().setStretchLastSection(True)
        self.gear.cellDoubleClicked.connect(self.gear_curve)
        gear_tab=QWidget();gl=QVBoxLayout(gear_tab);gl.setContentsMargins(0,10,0,0)
        gl.addWidget(label('双击装备查看库存与现役曲线，双击应配列对比现役与应配。',GRAY,12))
        gl.addWidget(self.gear)
        gl.addWidget(label(choose('净余缺 = 库存 + 现役 − 应配。数量按整件计算，悬停可查看取整前的值。','Net = stockpile + deployed − required. Hover over rounded counts for raw values.'),GRAY,12))
        for hint in gear_tab.findChildren(QLabel):hint.setWordWrap(True)
        self.equip_pages=wrap(gear_tab,self.atlas.page('装备型号'),'分类库存','型号与等级')
        self.tabs.add_card('equipment',self.equip_pages,'装备')
        from force_view import Forces
        self.forces=Forces(self);self.tabs.add_card('army',self.forces,'陆军建设')
        self.tabs.add_card('navy',self.atlas.page('特遣舰队','舰船','舰艇型号','舰船参数'),'海军建设')
        self.tabs.add_card('air',self.atlas.page('空军编队','飞机型号','飞机参数'),'空军建设')
        self.tabs.add_card('production',self.atlas.page('生产线','型号汇总','类别汇总','参数关联','科技加成'),'生产')
        self.tabs.add_card('construction',self.atlas.page('建筑汇总','建筑分布','受损建筑','省份建筑','建造队列','建造加成'),'建造')
        mp=QWidget();mpbox=QVBoxLayout(mp);self.people=table(['人力指标','最新数值']);mpbox.addWidget(self.people)
        self.mpkeys=['MP','MP_AV','MP_MAX','DEPLOY','LAND','AIR','NAVY','QUEUE','GARRISON','FOREIGN_MP','LOSS']
        self.people.cellDoubleClicked.connect(lambda i,j:self.open_metric(self.mpkeys[i]))
        mpbox.addWidget(button('人力变化与战损比 · 选择对比国家',self.manpower))
        self.people_pages=wrap(mp,self.atlas.page('人口汇总','地区人口','兵员来源'),'人力与战损','来源与占领区')
        self.tabs.add_card('manpower',self.people_pages,'人力')
        self.tabs.add_card('doctrines',self.atlas.page('学说'),'学说研究')
        self.tabs.add_card('mio',self.atlas.page('军工机构','机构与型号','生产线'),'军工机构')
        self.tabs.currentChanged.connect(self.forces.refresh)
        from ai_view import tabs as ai_tabs,history as ai_history
        ai=QWidget();self.ai_pages=ai_tabs(self,ai)
        self.tabs.add_card('ai',self.ai_pages,'AI 倾向');al=QVBoxLayout(ai);al.setContentsMargins(0,10,0,0)
        self.intent=label('',MINT,14,True);self.intent.setWordWrap(True);al.addWidget(self.intent)
        self.explain=label('目标差额是扩军需求的推算。下表为各目标最后采样的原生战略值，不能当作行动概率。',GRAY,12)
        self.explain.setWordWrap(True);al.addWidget(self.explain)
        self.dip_mode=combo([('base','外交与战争'),('extra','扩展战略'),('attitude','态度权重'),('all','全部权重')])
        dl=row();dl.addWidget(self.dip_mode)
        self.intent_more=label('',GRAY,12);self.intent_more.setWordWrap(True);dl.addWidget(self.intent_more,1);al.addLayout(dl)
        dl.addWidget(button(display('部队目标趋势'),lambda:ai_history(self)))
        self.dip=table(['目标','采样日期',*DIP.values()])
        self.dip.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i in range(self.dip.columnCount()):
            self.dip.setColumnWidth(i,155 if i==0 else 119 if i==1 else max(80,self.dip.fontMetrics().horizontalAdvance(self.dip.horizontalHeaderItem(i).text())+26))
        self.dip_mode.currentIndexChanged.connect(self.dip_columns);self.dip_columns()
        self.dip.cellDoubleClicked.connect(lambda i,j:ai_history(self,self.dip.item(i,0).text().split()[0],list(DIP)[j-2]) if j>=2 else None)
        al.addWidget(self.dip)
        self.ai_note=label('',AMBER,12);self.ai_note.setWordWrap(True);al.addWidget(self.ai_note)
        met=QWidget();ml=QVBoxLayout(met);ml.setContentsMargins(0,9,0,0)
        self.find_metric=QLineEdit();self.find_metric.setPlaceholderText(display('搜索分类、指标、变量名或代码，双击数值查看趋势'));self.find_metric.setClearButtonEnabled(True)
        ml.addWidget(self.find_metric)
        self.metrics=table(['类别','指标','指标代码','数值']);self.tabs.add_card('metrics',met,'全部指标');ml.addWidget(self.metrics)
        self.find_metric.textChanged.connect(self.filter_metrics)
        self.metrics.cellDoubleClicked.connect(lambda i,j:self.open_metric(self.metrics.item(i,2).text()))
        self.metrics.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.metrics.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for j,width in enumerate([145,175,150,110]):self.metrics.setColumnWidth(j,width)
        self.events=table(['游戏时间','事件','记录'])
        events_page=QWidget();ev=QVBoxLayout(events_page);ev.setContentsMargins(0,6,0,0)
        actions=row(6);ev.addLayout(actions)
        actions.addWidget(label('触发与选择需启用 Event Log',GRAY,12),1)
        actions.addWidget(button('生成事件探针',self.generate_events))
        ev.addWidget(self.events,1)
        self.choices=table(['日期','事件 ID','选项或状态'])
        self.event_pages=wrap(events_page,self.atlas.page('全局一次性事件'),'本国日志','全局事件存档')
        self.event_pages.insertTab(1,self.choices,display('触发与选择'))
        self.event_pages.currentChanged.connect(self.read_choices)
        self.tabs.add_card('events',self.event_pages,'事件流')
        self.all_page=World(self);self.tabs.add_card('world',self.all_page,'全部国家',1)
        self.tabs.currentChanged.connect(self.all_page.refresh)
        self.tabs.currentChanged.connect(self.scope_title)
        for tab in [self.tabs,self.equip_pages,self.people_pages,self.event_pages,self.forces.tabs,self.ai_pages]:tab.currentChanged.connect(self.atlas.refresh)
        for i,w in enumerate([138,83]):
            self.events.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeMode.Fixed);self.events.setColumnWidth(i,w)
        bottom=row();main.addLayout(bottom)
        self.line=label('',GRAY,12);self.line.setWordWrap(True);bottom.addWidget(self.line,1)
        self.api_state=label('',MINT,12);bottom.addWidget(self.api_state)
        from menus import build
        build(self,menu)
        self.switch_api(not opts.no_api)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(1000);QTimer.singleShot(100,self.poll)

    def poll(self):
        if self.stopped:return
        if self.api_retry and time.monotonic()>=self.api_retry:
            self.switch_api(True,self.api_attempt+1)
        if self.api.server:self.show_clients_count()
        rev=self.feed.rev
        self.sync_bar()
        if rev==-1:return
        changed=self.rev!=rev
        if not self.feed.error:
            text=display(f'{self.feed.status}   ·   {rev[0]:,} 条记录')
            if self.feed.log_stats is not None:
                from i18n import choose
                count,size=self.feed.log_stats
                amount=f'{size/1048576:.1f} MiB' if size>=1048576 else f'{size/1024:.1f} KiB' if size>=1024 else f'{size} B'
                text+='   ·   '+choose(f'日志转存 {count} 份',f'Archived logs {count}')+f' / {amount}'
            self.line.setText(text+'    '+display(self.feed.warn))
        if changed:
            self.reload();self.rev=rev

    def reload(self,*_):
        with contextlib.closing(reader(self.opts.db)) as c:
            self.world=dashboard(c,self.runs.currentData() or 0)
        runlist=self.world['runs']
        run_labels=[(r['id'],r['name'],r['reason'],r['started']) for r in runlist]
        if self.runs.count()!=len(runlist)+1 or getattr(self,'run_labels',None)!=run_labels:
            self.run_labels=run_labels
            prev=self.runs.currentData() or 0
            self.runs.blockSignals(True);self.runs.clear()
            follow=display('跟随最新对局')
            if runlist and runlist[0]['name']:follow+=' · '+runlist[0]['name']
            self.runs.addItem(follow,0)
            for num,name,reason,started in run_labels:
                caption=f'#{num}  '+(name or display(reason[:15]))+'  '+started.replace('T',' ')
                self.runs.addItem(caption,num)
                self.runs.setItemData(self.runs.count()-1,caption+'\n'+reason,Qt.ItemDataRole.ToolTipRole)
            self.runs.setCurrentIndex(max(0,self.runs.findData(prev)));self.runs.blockSignals(False)
        self.runs.setToolTip(self.runs.currentData(Qt.ItemDataRole.ToolTipRole) or self.runs.currentText())
        samples=[r['sample'] for r in self.world['rows'] if 'sample' in r]
        self.recent=max((day(s['time']) for s in samples),default=None)
        live=sum(s['code']=='probe' for s in samples)
        for w,val in zip(self.kpis,[day(self.world['date']),len(self.world['rows']),sum(day(s['time'])==self.recent for s in samples),live]):
            w.setText(display(str(val)))
        bad=next((r['bad'] for r in runlist if r['id']==self.world['run']),0)
        archive=any(s.get('code')=='save' for s in samples)
        self.notice.setText(display((f'格式异常 {bad} 条。' if bad else '')+('' if live else
            '自动存档采样 · 辖区工业等指标可在自定义列中添加。' if archive else
            '当前为历史校准记录，未采集的字段显示为横线。' if samples else
            '开始测试后等待探针日志或自动存档。')))
        self.notice.setVisible(bool(self.notice.text()))
        self.populate()

    def scope_title(self,*_):
        if self.tabs.currentWidget()==self.all_page:
            self.tabs.show()
            self.title.setText(display('全部国家'));self.source.setText(display(str(len(self.world['rows']))+' 个 TAG'))
            self.meta.setText(display('各国最新快照 · 各列支持排序，点击“对比所选国家”查看时段变化'))
        elif self.title.text()==display('全部国家'):self.show_detail()
    def generate_events(self):
        from event_probe import generate
        msg='在用户模组目录生成独立的原版事件日志模组。启用后会改变校验和，并与修改同名事件文件的模组冲突。仅供单机本地测试，请勿分发。继续生成？'
        if QMessageBox.question(self,display('生成可选事件探针'),display(msg))!=QMessageBox.StandardButton.Yes:return
        try:
            n,m,skipped=generate(self.lib.cfg['paths']['game'],self.opts.mod_dir)
            QMessageBox.information(self,display('已生成'),display(f'覆盖 {n} 个事件、{m} 个选项。跳过 {len(skipped)} 个文件。请在测试播放集启用 Event Log (local) 后重启游戏。'))
        except Exception as e:QMessageBox.warning(self,display('生成失败'),display(str(e)))
    def read_choices(self,*_):
        if self.event_pages.currentWidget()!=self.choices or not self.tag:return
        from atlas import fill
        with contextlib.closing(reader(self.opts.db)) as c:
            rows=[[d,k,o or '已触发'] for d,k,o in c.execute("select stamp,code,json_extract(data,'$.option') from records where run=? and tag=? and kind='event' order by id desc",(self.world['run'],self.tag))]
        fill(self.choices,['日期','国家事件 ID','选项或状态'],rows)
    def manpower(self):
        from contrast import Compare
        d=Compare(self,self.world['run'],[r['tag'] for r in self.world['rows'] if r.get('sample')],['MP','LAND','LOSS'],initial=self.tag)
        try:d.exec()
        finally:d.deleteLater()
    def filter_metrics(self,*_):
        q=self.find_metric.text().strip().upper()
        for i,text in enumerate(getattr(self,'metric_text',[])):self.metrics.setRowHidden(i,q not in text and q not in display(text).upper())
    def build_columns(self):
        from panels import HEAD
        keys=['TAG']+self.columns;self.table.setColumnCount(len(keys))
        self.table.setHorizontalHeaderLabels(display([HEAD[k] for k in keys]))
        h=self.table.horizontalHeader();h.setSectionsClickable(True);h.setSortIndicatorShown(True)
        h.setMinimumSectionSize(52);h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i,k in enumerate(keys):
            h.resizeSection(i,140 if not i else max(83,h.fontMetrics().horizontalAdvance(display(HEAD[k]))+38))
            self.table.horizontalHeaderItem(i).setToolTip(display(HEAD[k]+'  /  '+k+'  ·  右键自定义列'))
        self.sort=1 if self.columns else 0;self.desc=bool(self.columns)
        h.setSortIndicator(self.sort,Qt.SortOrder.DescendingOrder if self.desc else Qt.SortOrder.AscendingOrder)
    def open_metric(self,k):
        if k.endswith('_FILL'):self.relations.set_metric(k[:-5]+'_USED',k[:-5]+'_NEED')
        elif k in FIELDS:self.relations.set_metric(k)
    def gear_curve(self,i,j):
        k=self.equipment[i]
        if k+'_USED' not in FIELDS:self.open_metric(k)
        elif j==5 and k+'_NET' in FIELDS:self.open_metric(k+'_NET')
        elif j>=3:self.relations.set_metric(k+'_USED',k+'_NEED')
        else:self.relations.set_metric(k,k+'_USED')
    def sort_by(self,i):
        self.desc=not self.desc if i==self.sort else i!=0;self.sort=i
        self.table.horizontalHeader().setSortIndicator(i,Qt.SortOrder.DescendingOrder if self.desc else Qt.SortOrder.AscendingOrder)
        self.populate()

    def populate(self,*_):
        q=self.search.text().strip().upper();mode=self.filter.currentIndex()
        rows=[]
        for r in self.world['rows']:
            s=r.get('sample',{})
            if q not in (r['tag']+' '+country(r)+' '+NAMES.get(r['tag'],'')+' '+display(country(r))+' '+display(NAMES.get(r['tag'],''))).upper():continue
            if not (True,s and day(s['time'])==self.recent,s,s.get('MAJOR'),s.get('WAR'),s.get('AI'),r['flags'])[mode]:continue
            rows.append(r)
        def val(r):
            s=r.get('sample',{})
            if self.sort==0:return r['tag']
            k=self.columns[self.sort-1]
            return r['last'] if k=='LAST' else s.get(k)
        rows.sort(key=lambda r:r['tag'])
        rows.sort(key=lambda r:val(r) or 0,reverse=self.desc)
        rows.sort(key=lambda r:val(r) is None)
        self.count.setText(display('国家   '+str(len(rows))));self.rows=rows
        tb=self.table;tb.blockSignals(True);tb.setUpdatesEnabled(False)
        bar=tb.verticalScrollBar();pos=bar.value()
        tb.setRowCount(len(rows));index=0
        for i,r in enumerate(rows):
            s=r.get('sample',{})
            if r['tag']==self.tag:index=i
            title=r['tag']+'   '+country(r)
            tb.setItem(i,0,cell(title,MINT))
            for j,k in enumerate(self.columns,1):
                v=s.get(k);tb.setItem(i,j,cell(day(r['last']) if k=='LAST' else fmt(k,v),WHITE if v is not None else GRAY,True))
        x=tb.horizontalScrollBar().value()
        if rows:tb.setCurrentCell(index,0)
        tb.horizontalScrollBar().setValue(x)
        bar.setValue(pos);tb.setUpdatesEnabled(True);tb.blockSignals(False)
        self.select_country(index if rows else -1)

    def select_country(self,i,*_):
        self.tag=self.rows[i]['tag'] if i>=0 else ''
        self.show_detail()
    def dip_columns(self,*_):
        from probe import BASE_DIP,EXTRA_DIP
        mode=self.dip_mode.currentData()
        for i,key in enumerate(DIP,2):
            group='base' if key in BASE_DIP else 'extra' if key in EXTRA_DIP else 'attitude'
            self.dip.setColumnHidden(i,mode not in ('all',group))

    def show_detail(self,*_):
        if not hasattr(self,'tabs'):return
        r=next((r for r in self.rows if r['tag']==self.tag),None)
        self.tabs.setVisible(bool(r) or self.tabs.currentWidget()==self.all_page);self.source.clear();self.meta.clear()
        if not r:self.title.setText(display('无匹配的国家记录'));return
        s=r.get('sample',{});field=self.field.currentData() or 'DIV'
        with contextlib.closing(reader(self.opts.db)) as c:
            self.is_save=s.get('code')=='save'
            data=detail(c,self.world['run'],self.tag,field,self.is_save or field.startswith('SAVE_'))
        self.title.setText(display(self.tag+'   '+country(r)));self.title.setToolTip(self.title.text())
        self.source.setText(display({'probe':'探针快照','phase1':'旧版 Phase 1','save':'自动存档'}.get(s.get('code'),'仅事件')))
        self.meta.setText(display('   ·   '.join(v for v in ['快照 '+day(s.get('time')),
            {1:'AI 控制',0:'玩家控制'}.get(s.get('AI')),{1:'参战',0:'和平'}.get(s.get('WAR')),s.get('ideology'),s.get('faction')] if v)))
        for k,w in self.cards.items():
            field_key={'WANT':'SHIPS','ALL_PLANES':'STATES','FUEL':'SAVE_TECH','INF':'SAVE_MIL','CONVOY':'SAVE_CIV'}.get(k,k) if self.is_save else k
            w.parentWidget().layout().itemAt(0).widget().setText(display(FIELDS[field_key][1].rstrip('%')))
            w.setText(display(fmt(field_key,s.get(field_key))))
        pts=[(d,v) for d,v in data['history'] if v!=None]
        self.chart.setdata([(FIELDS[field][1],pts)],context=(self.opts.db,self.world['run'],self.tag),subject=self.title.text())
        self.samples.setText(display(f'{len(pts)} 个有效样本'))
        build=r.get('build')
        self.foot.setText(display('最近建设    '+(event_text(build)+'   '+day(build['time']) if build else '—')))
        self.flags.setText(display('Apex 标志    '+('   ·   '.join(FLAGS.get(f,f) for f in r['flags']) or '—')))
        delta=s['WANT']-s['DIV'] if s.get('WANT') is not None and s.get('DIV') is not None else None
        self.intent.setText(display(f"现役 {fmt('DIV',s.get('DIV'))}   /   目标 {fmt('WANT',s.get('WANT'))}     "+
             ('缺少目标数据，无法推算' if delta is None else f'差额 {delta:+g}   '+('存在扩军需求' if delta>0 else '现役已达到目标'))))
        from i18n import choose
        self.intent_more.setText(display('AI非理性值')+'  '+fmt('IRR',s.get('IRR'))+'    ·    '+
            choose('训练队列人力','Training manpower')+'  '+fmt('QUEUE',s.get('QUEUE')))
        self.ai_note.setText(display(('未采到双边战略值。默认每周采集 AI 对指定目标的权重。  ' if not data['dip'] else '')+self.flags.text())+
            choose('    ·    双击权重查看趋势。扩展字段需要新版探针，缺失值显示为 —。','    ·    Double-click a weight for history. Extended fields require the new probe. Missing values show as —.'))
        self.dip.setRowCount(len(data['dip']))
        for i,d in enumerate(data['dip']):
            self.dip.setItem(i,0,cell(d['code']+'  '+NAMES.get(d['code'],''),MINT));self.dip.setItem(i,1,cell(day(d['time']),GRAY))
            for j,k in enumerate(DIP,2):
                x=d.get(k);self.dip.setItem(i,j,cell(fmt(k,x),MINT if (x or 0)>0 else AMBER if x else GRAY,True))
        metrics=[(g,l.rstrip('%'),k,fmt(k,s.get(k))) for k,(g,l,v) in FIELDS.items() if v or k in s]
        self.relations.refresh()
        self.forces.refresh()
        self.atlas.refresh();self.ai_rules.refresh();self.all_page.refresh();self.read_choices();self.scope_title()
        self.people.setRowCount(len(self.mpkeys))
        for i,k in enumerate(self.mpkeys):
            self.people.setItem(i,0,cell(FIELDS[k][1]))
            self.people.setItem(i,1,cell(fmt(k,s.get(k)),MINT,True))
        self.equipment=[k for k,(g,l,v) in FIELDS.items() if (g=='装备' and l.endswith('库存')) or k in ('TRAINS','CONVOY') or k=='TANK' and k in s]
        self.gear.setRowCount(len(self.equipment))
        for i,k in enumerate(self.equipment):
            need=s.get(k+'_NEED');used=s.get(k+'_USED')
            raw=s.get('raw_counts',{})
            raw_used=raw.get(k+'_USED',used);raw_need=raw.get(k+'_NEED',need)
            ratio=fmt('FUEL',raw_used/raw_need) if raw_used is not None and raw_need and raw_need>0 else '—'
            fields=(None,k,k+'_USED',k+'_NEED',None,k+'_NET')
            for j,val in enumerate((FIELDS[k][1][:-2],fmt(k,s.get(k)),fmt(k,used),fmt(k,need),ratio,fmt(k,s.get(k+'_NET')))):
                item=cell(val,AMBER if str(val).startswith('-') else MINT if j==1 else WHITE,j>0)
                if fields[j] in raw:item.setToolTip(choose('取整前  ','Before rounding  ')+fmt(k,raw[fields[j]]))
                self.gear.setItem(i,j,item)
            if k+'_NEED' not in FIELDS:continue
            metrics.append(('推算',FIELDS[k][1][:-2]+'充足率',k+'_FILL',ratio))
        from probe import CATEGORIES
        self.metric_text=[(' '.join(CATEGORIES.get(k,()))+' '+l+' '+k+' '+str(FIELDS.get(k,('','',None))[2])).upper() for g,l,k,v in metrics]
        metrics=[(' / '.join(CATEGORIES[k][:2]) if k in CATEGORIES else g,l,k,v) for g,l,k,v in metrics]
        self.metrics.setRowCount(len(metrics))
        for i,vals in enumerate(metrics):
            for j,v in enumerate(vals): self.metrics.setItem(i,j,cell(v,[GRAY,WHITE,GRAY,MINT][j],j==3))
        self.filter_metrics()
        self.events.setRowCount(len(data['events']))
        for i,e in enumerate(data['events']):
            self.events.setItem(i,0,cell(e['time'],GRAY))
            self.events.setItem(i,1,cell({'flag':'状态','build':'建设','law':'占领法','war':'战争','event':'游戏事件'}[e['kind']],MINT))
            v=cell(event_text(e));v.setToolTip(display(e.get('raw') or e['code']));self.events.setItem(i,2,v)

    def export(self,kind,single):
        tag=self.tag if single else '';run=self.world['run']
        if not run or single and not tag:
            QMessageBox.information(self,display('导出'),display('请先选择有数据的对局和国家。'));return
        from table_export import choose_table,table_writer
        from app import record_rows
        path=choose_table(self,'导出表格',self.lib.path/f'第 {run:02} 局'/'导出'/f'第 {run:02} 局 - {tag or "全部国家"} - {dict(sample="国家快照",dip="外交战略",events="事件记录")[kind]}')
        if not path:return
        try:
            with contextlib.closing(reader(self.opts.db)) as c,table_writer(path) as writer:
                for record in record_rows(c,run,kind,tag):writer.writerow(record)
            QMessageBox.information(self,display('导出完成'),display(path))
        except Exception as e:QMessageBox.warning(self,display('导出失败'),display(str(e)))
    def settings(self):
        dlg=QDialog(self);dlg.setWindowTitle(display('采集设置'));dlg.setMinimumWidth(570)
        lay=QVBoxLayout(dlg);lay.setSpacing(12);lay.setContentsMargins(22,20,22,20)
        lay.addWidget(label('游戏日志与采集模组',WHITE,18,True))
        for k,v in [('日志目录',self.opts.logs),('记录库',self.opts.db)]:
            l=label(k+'    '+str(v),GRAY,12)
            l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);l.setWordWrap(True);lay.addWidget(l)
        if self.lib.cfg.get('workshop'):
            from i18n import choose
            desc=label(choose('创意工坊探针每周采集一次。请在启动器中仅启用 Apex Telemetry - Workshop，无需安装本地 Observer。','The Workshop probe samples weekly. Enable Apex Telemetry - Workshop without a second Observer.'),AMBER)
            desc.setWordWrap(True);lay.addWidget(desc)
            lay.addWidget(button('完成',dlg.accept));dlg.exec();return
        desc=label('仅用于单人观察测试。以下为安装参数，安装后需在测试播放集中启用 Apex Telemetry - Observer 并重启游戏。',AMBER)
        desc.setWordWrap(True);lay.addWidget(desc)
        opts=[('daily','每天'),('weekly','每周'),('monthly','每月')]
        a=combo(opts);b=combo(opts)
        a.setCurrentIndex(a.findData(self.opts.interval));b.setCurrentIndex(b.findData(self.opts.diplomacy))
        line=row();line.addWidget(label('国家快照'));line.addWidget(a,1);line.addWidget(label('AI 战略'));line.addWidget(b,1);lay.addLayout(line)
        lay.addWidget(label('外交目标国家代码，用空格分隔，最多 30 个',GRAY))
        targets=QLineEdit(self.opts.targets);lay.addWidget(targets)
        def save():
            try:
                install(self.opts.mod_dir,targets.text(),a.currentData(),b.currentData())
                self.opts.targets=targets.text();self.opts.interval=a.currentData();self.opts.diplomacy=b.currentData()
                QMessageBox.information(dlg,display('已安装'),display('请确认播放集已启用采集模组并完整重启游戏。'))
                dlg.accept()
            except Exception as e: QMessageBox.warning(dlg,display('无法安装'),display(str(e)))
        optsbar=row();optsbar.addStretch();optsbar.addWidget(button('取消',dlg.reject));optsbar.addWidget(button('安装或更新采集模组',save));lay.addLayout(optsbar)
        dlg.exec()
    def save_api_settings(self,**changes):
        from i18n import choose
        previous=self.lib.cfg.copy()
        self.lib.cfg.update(changes)
        try:self.lib.store()
        except OSError as e:
            self.lib.cfg.clear();self.lib.cfg.update(previous)
            QMessageBox.warning(self,'Apex Telemetry',choose('无法保存 AI 接口设置','Cannot save API settings')+'\n'+str(e))
    def switch_api(self,enabled,attempt=0):
        self.api_wanted=enabled
        self.api_attempt=attempt
        self.api_retry=None
        self.api_error=''
        self.api_state.setToolTip('')
        if enabled:
            try:self.api.start()
            except (OSError,ValueError,OverflowError) as e:
                self.api_error=str(e)
                if isinstance(e,OSError) and attempt<4:
                    self.api_retry=time.monotonic()+2**(attempt+1)
            else:
                if self.opts.port and self.lib.cfg.get('api_port',PORT)!=self.api.port:
                    self.save_api_settings(api_port=self.api.port)
        else:self.api.stop()
        self.api_state.setText(display(f'●   AI 接口   127.0.0.1:{self.api.port}' if self.api.server else ('接口启动失败 · 点击 AI 接口查看' if self.api_error else '本机接口已关闭')))
        if self.api.server:self.show_clients_count()
    def show_clients_count(self):
        from i18n import choose
        entries=self.api.clients()
        self.api_state.setText(choose('●  AI 接口','●  API')+f'  127.0.0.1:{self.api.port}  ·  '+choose(f'{len(entries)} 个接入会话',f'{len(entries)} sessions'))
        self.api_state.setToolTip('\n'.join(f"{e['transport']}  ·  {e['name']}" for e in entries).replace('<','＜'))
    def gateway(self):
        from i18n import choose
        dlg=QDialog(self);dlg.setWindowTitle(choose('AI 工具接入','AI tool connections'));dlg.resize(790,650)
        lay=QVBoxLayout(dlg);lay.setContentsMargins(22,18,22,18);lay.setSpacing(12)
        line=row();line.addWidget(label('本机只读接口',WHITE,18,True));line.addStretch();toggle=QPushButton();line.addWidget(toggle);lay.addLayout(line)
        info=label('',MINT);info.setWordWrap(True);lay.addWidget(info)
        restore=QCheckBox(choose('重启或更新后自动开启 AI 接口','Start the API automatically after a restart or update'))
        restore.setToolTip(choose('仅影响下次启动。手动启动或关闭接口也会同步此设置。',
                                  'Applies on the next launch. Starting or stopping the API also updates this setting.'))
        restore.setChecked(bool(self.lib.cfg.get('api_autostart',True)))
        lay.addWidget(restore)
        note=label(choose('选择“后台运行”可保持连接。完全退出后接口暂停，重开时仍在运行的 MCP 工具会自动重连。HTTP 工具在下次请求时显示。',
                          'Run in background to stay connected. Exiting pauses the API. Running MCP clients reconnect on launch. HTTP clients appear on their next request.'),GRAY,12)
        note.setWordWrap(True);lay.addWidget(note)
        head=row();lay.addLayout(head);summary=label('',WHITE,14,True);head.addWidget(summary);head.addStretch()
        listing=table(choose(['工具名称','协议','会话','上次活动','最近调用','请求数'],
                             ['Client','Protocol','Session','Last seen','Last call','Calls']))
        listing.verticalHeader().hide();listing.setMinimumHeight(118);lay.addWidget(listing,1)
        hint=label(choose('MCP 每 20 秒报告在线状态，75 秒无响应后移除。HTTP 显示最近 5 分钟的已验证访问。',
                          'MCP heartbeat every 20s, expires after 75s. HTTP shows authenticated activity in the last 5 minutes.'),GRAY,12)
        hint.setWordWrap(True);lay.addWidget(hint)
        def refresh_clients():
            rows=self.api.clients()
            summary.setText(choose('已接入的 AI 工具','AI tool sessions')+f'   ·   {len(rows)}')
            listing.setRowCount(len(rows))
            for n,r in enumerate(rows):
                for j,k in enumerate(('name','transport','session','when','op','calls')):
                    listing.setItem(n,j,QTableWidgetItem(str(r[k]) or '—'))
            if self.api.server:self.show_clients_count()
            else:self.api_state.setToolTip('')
        head.addWidget(button('刷新',refresh_clients))
        lay.addWidget(label(choose('MCP   /   将下方条目合并到支持 stdio 的本地 AI 客户端配置中',
                                   'MCP   /   Add this entry to a local AI client that supports stdio.'),GRAY))
        text=QPlainTextEdit();text.setReadOnly(True);text.setStyleSheet("font-family:Consolas;font-size:13px;padding:8px;");lay.addWidget(text,1)
        status=label('配置只包含路径和端口。请勿将令牌或记录库发给其他人。',AMBER,12);status.setWordWrap(True)
        def copy(v):
            QApplication.clipboard().setText(v);status.setText(display('已复制到剪贴板。'))
        buttons=row(8);lay.addLayout(buttons)
        cfg=button('复制 MCP 配置',lambda:copy(text.toPlainText()))
        addr=button('复制 API 地址',lambda:copy(f'http://127.0.0.1:{self.api.port}'+PREFIX))
        token=button('复制令牌',lambda:copy(self.api.server.key))
        for item in [cfg,addr,token]:buttons.addWidget(item)
        buttons.addStretch();buttons.addWidget(button('完成',dlg.accept));lay.addWidget(status)
        def update():
            refresh_clients()
            up=bool(self.api.server);toggle.setText(display('关闭接口' if up else '启动接口'))
            if self.api_retry:
                toggle.setText(choose('停止重试','Stop retrying'))
                info.setText(choose('正在等待接口恢复 · ','Waiting to retry · ')+self.api_error)
            else:
                if up:
                    info.setText(choose('接口运行中','API running')+f'   http://127.0.0.1:{self.api.port}{PREFIX}    ·    '+choose('Bearer 验证','Bearer authentication'))
                else:
                    info.setText(self.api_error or choose('接口已关闭，桌面采集继续运行。','API off. Desktop collection continues.'))
            for btn in (token,addr,cfg): btn.setEnabled(up)
            config=mcp_config(self.api.port,self.api.keyfile)
            if text.toPlainText()!=config:text.setPlainText(config)
        def remember(checked):
            self.save_api_settings(api_autostart=checked)
            restore.setChecked(bool(self.lib.cfg.get('api_autostart',True)))
        def toggle_api():
            enabled=not (self.api.server or self.api_retry)
            self.switch_api(enabled)
            remember(enabled)
            update()
        restore.clicked.connect(remember)
        toggle.clicked.connect(toggle_api)
        timer=QTimer(dlg);timer.timeout.connect(update);timer.start(3000)
        update()
        try:dlg.exec()
        finally:timer.stop();dlg.deleteLater()
    def stop(self):
        if not self.stopped:
            self.closing.hide_icon()
            from graphs import Plot
            for plot in self.findChildren(Plot):
                for dialog in list(plot.snapshots):dialog.close()
            self.stopped=True;self.atlas.stop();self.relations.stop();self.timer.stop();self.api.stop();self.feed.stop()
    def closeEvent(self,event):
        if not self.stopped and not QApplication.instance().isSavingSession() and not self.closing.accept_close():
            event.ignore()
            return
        self.stop();event.accept()

"""AI views share the normal archive picker, table export and history controls."""
from pathlib import Path
import contextlib
import json
import i18n
from i18n import choose as tr,display
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QTabWidget,QLineEdit,QFileDialog,QMessageBox,
                               QDialog,QPlainTextEdit,QCheckBox,QComboBox)
from desktop import row,button,combo,label,MINT,GRAY
from atlas import grid,fill,ROLE
from ai_rules import HEADERS,collect


def history(w,target='',field=''):
    from graphs import Plot,country_subject
    from PySide6.QtCore import Qt
    from probe import DIP
    from local_api import reader
    with contextlib.closing(reader(w.opts.db)) as db:
        sql='SELECT stamp,data FROM records WHERE run=? AND tag=? AND kind=?'
        args=[w.world['run'],w.tag,'dip' if target else 'sample']
        if target:sql+=' AND code=?';args.append(target)
        data=[(stamp,json.loads(raw)) for stamp,raw in db.execute(sql+' ORDER BY stamp,id',args)]
    fields={field:DIP[field]} if target else {'DIV':tr('现役师','Active divisions'),'WANT':tr('目标师数','Target divisions')}
    series=[(display(name),[(day,r.get(key)) for day,r in data]) for key,name in fields.items()]
    subject=country_subject(w.tag,w)+(' → '+country_subject(target,w) if target else '')
    title=tr('外交倾向','Diplomatic priorities') if target else tr('部队规模','Army size')
    dialog=QDialog(w);dialog.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint);dialog.setWindowTitle(subject+' · '+title);dialog.resize(880,510)
    chart=Plot('ai_history');QVBoxLayout(dialog).addWidget(chart)
    chart.setdata(series,title=title,subject=subject)
    dialog.exec();dialog.deleteLater()


def tabs(w,live):
    view=QTabWidget()
    view.addTab(live,tr('实时目标','Live goals'))
    for name,keys in [('生产倾向',('生产分配','产线目标','建造需求')),
                      ('部队倾向',('部队目标','海空需求')),
                      ('编制偏好',('编制角色',)),
                      ('战略与外交',('外交态度','战略明细','计划记录'))]:
        view.addTab(w.atlas.page(*keys),display(name))
    w.ai_rules=Rules(w)
    view.addTab(w.ai_rules,tr('脚本候选','Script candidates'))
    return view


def describe(key,rows):
    if key=='部队目标':
        targets=[r[2] for r in rows if r[2] is not None]
        active=sum(r[3] for r in rows)
        total=sum(targets) if targets else '—'
        return tr(f'角色目标合计 {total}   ·   现役 {active} 师',f'Role targets {total}   ·   Active divisions {active}'),tr(
            '角色目标值减去同角色现役师数得到差额。角色合计可能与探针的目标师数不同。未标记编制不推定角色。',
            'Gap = saved role target minus active divisions in that role. Totals may differ from the live probe. Unmarked roles stay unassigned.')
    if key=='编制角色':
        return tr('存档角色标记','Saved role assignments'),tr(
            '列出当前编制与角色的对应关系。可在「脚本候选」按角色代码查看目标编制、优先级和升级条件。',
            'Saved templates by role. Search the role code in Script candidates for designs, priorities and upgrade conditions.')
    if key in ('生产分配','产线目标'):
        from ai_intent import total
        idx=3 if key=='生产分配' else 2
        goals=[]
        for plant in dict.fromkeys(r[0 if idx==3 else 1] for r in rows):
            subset=[r for r in rows if r[0 if idx==3 else 1]==plant]
            values=[total(r[j] for r in subset) for j in (idx,idx+1)]
            goals.append(display(plant)+'  '+' / '.join(str(x) if x is not None else '—' for x in values))
        return tr('分配 / 目标    ','Assigned / target    ')+'    '.join(goals),tr(
            '差额 = 目标工厂 − 已分配工厂。占比按已分配军工和船坞分别计算。产线记录反映实际安排，脚本权重请查「脚本候选」。',
            'Gap = target minus assigned factories. Shares use assigned military factories and dockyards separately. See Script candidates for rule weights.')
    if key in ('海空需求','建造需求','战略明细'):
        return tr('存档战略记录','Saved strategy records'),tr(
            '按 1.20 存档结构推定类别，保留原始编号。未核实的类型留空或标为未分类。需求值不等于实际交付量或行动概率。',
            'Categories inferred from 1.20 save structure. Unverified types keep raw IDs. Values do not measure deliveries or action probabilities.')
    if key=='计划记录':
        return tr('计划标识','Plan identifiers'),tr('可能包含互斥方案，无法据此确认当前启用的路线。',
                                            'Identifiers can include mutually exclusive plans. Their presence does not prove activation.')
    return tr('存档外交态度','Saved attitudes'),tr('仅列出明确记录的对外态度。探针对指定国家的权重见「实时目标」。',
                                              'Only explicitly recorded attitudes are listed. See Live goals for probe weights.')


class Rules(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w=w;self.token=None;self.rows=[];self.bad=[]
        v=QVBoxLayout(self);v.setContentsMargins(0,8,0,0)
        controls=row(5);v.addLayout(controls)
        self.mode=combo((k,k) for k in HEADERS)
        self.source=QComboBox();self.source.setMinimumContentsLength(10)
        self.source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.source.addItem(tr('本机原版','Base game'),'')
        self.filter=QCheckBox(tr('筛选当前 TAG','Filter by TAG'));self.filter.setChecked(True)
        controls.addWidget(self.mode);controls.addWidget(self.source,1);controls.addWidget(self.filter)
        controls.addWidget(button(tr('选择模组','Mod folder'),self.browse))
        controls.addWidget(button(tr('刷新','Refresh'),self.reload))
        self.query=QLineEdit();self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(tr('搜索角色、策略类型、装备、条件或文件名…','Search roles, types, equipment, conditions or files…'))
        v.addWidget(self.query)
        self.status=label('',MINT,13,True);v.addWidget(self.status)
        self.table=grid();v.addWidget(self.table,1)
        note=label(tr('每次读取一个来源。TAG 筛选仅检查显式国家限制和文件名前缀。未计算触发条件、模组覆盖或最终权重，候选项不代表 AI 已选用。双击可查看条件。',
                      'One source at a time. TAG filtering checks direct country restrictions and file prefixes. Conditions, overrides and final weights are not evaluated. Double-click for details.'),GRAY,12)
        note.setWordWrap(True);v.addWidget(note)
        self.query.textChanged.connect(self.draw)
        self.mode.currentIndexChanged.connect(self.reload);self.source.currentIndexChanged.connect(self.reload)
        self.filter.toggled.connect(self.reload)
        self.table.cellDoubleClicked.connect(self.detail)

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()

    def browse(self):
        path=QFileDialog.getExistingDirectory(self,tr('选择包含 common 的模组目录','Choose a mod folder containing common'))
        if not path:return
        base=Path(path)
        if base.name=='common':base=base.parent
        if not any((base/'common'/name).is_dir() for name in ('ai_strategy','ai_strategy_plans','ai_equipment','ai_templates')):
            QMessageBox.information(self,'AI',tr('未找到支持的 AI 脚本目录。','No supported AI folder found.'));return
        if self.source.findData(str(base))<0:self.source.addItem(base.name,str(base))
        self.source.setCurrentIndex(self.source.findData(str(base)))

    def reload(self,*_):
        self.token=None;self.refresh()

    def refresh(self):
        if not self.isVisible():return
        from dossier import resources
        from design_data import unit_label
        game=self.w.lib.cfg.get('paths',{}).get('game','')
        path=self.source.currentData() or game
        mode=self.mode.currentData()
        tag=self.w.tag if self.filter.isChecked() else ''
        token=(path,tag,mode,game,i18n.LANG)
        if token==self.token:return
        self.token=token
        self.source.setToolTip(path or '')
        self.rows=[];self.bad=[]
        if path:
            names=resources(game,i18n.LANG)[0] if game and mode=='编制候选' else {}
            self.rows,self.bad=collect(path,tag,mode,lambda k:unit_label(k,names,i18n.LANG))
        self.draw()

    def draw(self,*_):
        if not self.token:return
        path,tag,mode,*_=self.token
        terms=self.query.text().casefold().split()
        self.cols=HEADERS[mode].split()
        self.filtered=[]
        for r in self.rows:
            if terms:
                text=' '.join(r)
                hay=(text+' '+display(text)).casefold()
                if not all(q in hay for q in terms):continue
            self.filtered.append(r)
        fill(self.table,self.cols,self.filtered)
        caption=(tag or tr('所有国家','All countries'))+f'   ·   {len(self.filtered)} / {len(self.rows)}'
        if not path:caption=tr('请检测游戏路径或选择模组目录。','Detect game paths or select a mod folder.')
        if self.bad:caption+=tr('   ·   未能读取 ','   ·   Skipped ')+str(len(self.bad))
        self.status.setText(caption);self.status.setToolTip('\n'.join(self.bad))

    def detail(self,i,j):
        values=self.filtered[self.table.item(i,0).data(ROLE+1)]
        d=QDialog(self);d.setWindowTitle(self.mode.currentText());d.resize(750,510)
        text=QPlainTextEdit();text.setReadOnly(True)
        text.setPlainText('\n\n'.join(display(k)+'    '+(v or '—') for k,v in zip(self.cols,values)))
        QVBoxLayout(d).addWidget(text)
        d.exec();d.deleteLater()

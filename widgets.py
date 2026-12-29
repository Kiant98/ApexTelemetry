"""Copyable grids and chart controls."""
from i18n import display,choose
import csv,io,math,re
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QToolButton,QApplication,QTableWidget,QDialog,QDialogButtonBox,QFormLayout,QLineEdit,QLabel,
                               QMessageBox,QTreeWidget,QTreeWidgetItem,QVBoxLayout,QHBoxLayout,QPushButton,QMenu)
from PySide6.QtGui import QKeySequence
from probe import CATEGORIES,FIELDS

class Grid(QTableWidget):
    def __init__(self,n,m):
        super().__init__(n,m)
        self.setSelectionBehavior(self.SelectionBehavior.SelectItems)
        self.setSelectionMode(self.SelectionMode.ExtendedSelection)
        self.corner=QToolButton(self);self.corner.setText(display('复制'))
        self.corner.setToolTip(choose('单击复制整表。右键可复制或导出选区和整表（Excel、CSV、TSV、JSON）。',
                                     'Click to copy. Right-click to copy or export selected cells or the full table (Excel, CSV, TSV, JSON).'))
        self.corner.setStyleSheet('QToolButton {font-size:11px;background:#20655e;color:white;border:0;padding:0;} QToolButton:hover{background:#357969;color:white}')
        self.corner.clicked.connect(lambda:self.copy_data(False));self.verticalHeader().setFixedWidth(39)
        self.corner.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.corner.customContextMenuRequested.connect(lambda pos:self.copy_menu(self.corner.mapToGlobal(pos)))
        self.verticalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'corner'):
            self.corner.setGeometry(1,1,self.verticalHeader().width(),self.horizontalHeader().height())
            self.corner.raise_()
    def selected_row_ids(self):
        return sorted({i for part in self.selectedRanges() for i in range(part.topRow(),part.bottomRow()+1)
                       if not self.isRowHidden(i)})

    def contextMenuEvent(self,event):
        self.copy_menu(event.globalPos())
        event.accept()

    def copy_menu(self,pos):
        menu=QMenu(self)
        selected=self.selectionModel().hasSelection()
        for title,mode,headers in [
                (choose('复制选区','Copy selection')+'\tCtrl+C','cells',False),
                (choose('复制选区（含表头）','Copy selection with headers')+'\tCtrl+Alt+C','cells',True),
                (choose('复制所选行（含表头）','Copy selected rows with headers'),'rows',True),
                (choose('复制所选列（含表头）','Copy selected columns with headers'),'columns',True),
                (choose('复制整表（含表头）','Copy table with headers'),'all',True)]:
            if mode=='all':menu.addSeparator()
            action=menu.addAction(title)
            action.setEnabled(mode=='all' or selected)
            action.triggered.connect(lambda checked=False,m=mode,h=headers:self.copy_data(m!='all',m,h))
        menu.addSeparator()
        menu.addAction(choose('导出选区…','Export selection…'),lambda:self.export_table(True)).setEnabled(selected)
        menu.addAction(choose('导出整表…','Export table…'),lambda:self.export_table(False))
        try:menu.exec(pos)
        finally:menu.deleteLater()

    def region(self,selection,mode='cells'):
        rows=range(self.rowCount())
        cols=[self.horizontalHeader().logicalIndex(i) for i in range(self.columnCount())]
        cols=[i for i in cols if not self.isColumnHidden(i)]
        parts=self.selectedRanges() if selection else []
        if selection:
            if not parts:return [],[],False
            if mode!='columns':rows=self.selected_row_ids()
            if mode!='rows':
                chosen={i for p in parts for i in range(p.leftColumn(),p.rightColumn()+1)}
                cols=[i for i in cols if i in chosen]
        return rows,cols,selection and mode=='cells' and len(parts)>1

    def export_table(self,selection=False):
        from table_export import choose_table,table_writer
        from contract import ROOT
        import time
        window=self
        while window is not None and not hasattr(window,'lib'):window=window.parentWidget()
        base=window.lib.path if window is not None else ROOT
        title=choose('导出选区','Export selection') if selection else display('导出表格')
        path=choose_table(self,title,base/'导出'/(title+' - '+time.strftime('%Y%m%d %H%M%S')))
        if not path:return
        try:
            with table_writer(path) as writer:self.write_table(writer,selection)
            QMessageBox.information(self,display('导出完成'),path)
        except (OSError,ValueError) as e:QMessageBox.warning(self,display('导出失败'),str(e))

    def write_table(self,writer,selection=False,prefix=(),metadata=()):
        rows,cols,sparse=self.region(selection)
        if not cols or (selection and not rows):raise ValueError(choose('未选择单元格','No selected cells'))
        headers=[self.horizontalHeaderItem(j).text() if self.horizontalHeaderItem(j) else '' for j in cols]
        writer.writerow([*prefix,*headers])
        for i in rows:
            if self.isRowHidden(i):continue
            values=list(metadata)
            for j in cols:
                item=self.item(i,j)
                if item is None or (sparse and not item.isSelected()):
                    values.append(None);continue
                text=item.text();raw=item.data(Qt.ItemDataRole.UserRole)
                if isinstance(raw,str) and raw==text:
                    # Explicit text such as game month 1936.10 must not become 1936.1.
                    values.append(text)
                elif isinstance(raw,(int,float)) and re.fullmatch(r'[+-]?[0-9,.]+',text):
                    values.append(raw)
                elif re.fullmatch(r'[+-]?(?:0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)(?:\.\d+)?',text):
                    number=text.replace(',','')
                    values.append(float(number) if '.' in number else int(number))
                else:values.append(text)
            writer.writerow(values)

    def copy_data(self,selection=False,mode='cells',headers=False):
        from app import safe
        rows,cols,sparse=self.region(selection,mode)
        if not rows or not cols:return
        buf=io.StringIO();w=csv.writer(buf,delimiter='\t',lineterminator='\n')
        if not selection or headers:
            w.writerow([safe(self.horizontalHeaderItem(i).text()) if self.horizontalHeaderItem(i) else '' for i in cols])
        def value(r,i):
            if sparse and not self.selectionModel().isSelected(self.model().index(r,i)):return ''
            item=self.item(r,i)
            text=item.text() if item else ''
            # Keep signed numbers usable in spreadsheets while escaping formulas.
            if re.fullmatch(r'[+-](?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?%?',text):return text
            return safe(text)
        for r in rows:
            if not self.isRowHidden(r):w.writerow([value(r,i) for i in cols])
        text=buf.getvalue().removesuffix('\n')
        if selection and mode=='cells' and not headers and len(rows)==len(cols)==1:
            text=value(rows[0],cols[0])
        QApplication.clipboard().setText(text);self.corner.setText(display('已复制'))
        QTimer.singleShot(1200,self,self.reset_caption)
    def reset_caption(self):self.corner.setText(display('复制'))
    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_C and e.modifiers()==(Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier):
            self.copy_data(True,headers=True)
        elif e.matches(QKeySequence.StandardKey.Copy):self.copy_data(True)
        else:super().keyPressEvent(e)

def axis_options(plot):
    dlg=QDialog(plot);dlg.setWindowTitle(display('坐标轴与刻度'));form=QFormLayout(dlg)
    form.addRow(QLabel(display('留空使用自动范围。缩放除数为 1000 时以 k 为单位。\n数值刻度按缩放后单位设置，日期间隔按游戏天数。')))
    edits={}
    for key,title in [('xlabel','横轴名称 / 单位'),('ylabel','纵轴名称 / 单位'),('xdiv','横轴数值除数'),('ydiv','纵轴数值除数'),
                      ('xmin','横轴下限'),('xmax','横轴上限'),('xstep','横轴间隔'),('ymin','纵轴下限'),('ymax','纵轴上限'),('ystep','纵轴间隔')]:
        edit=QLineEdit(str(plot.axes.get(key,'')));edits[key]=edit;form.addRow(title,edit)
        if key in ('xmin','xmax'):edit.setPlaceholderText(display('数值或 YYYY.MM.DD'))
    bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Reset)
    bb.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(lambda:[w.clear() for w in edits.values()])
    bb.accepted.connect(dlg.accept);bb.rejected.connect(dlg.reject);form.addRow(bb)
    while dlg.exec():
        try:
            from analysis_core import date_key,ordinal
            out={}
            for k,edit in edits.items():
                s=edit.text().strip()
                if not s:continue
                if k.endswith('label'):out[k]=s;continue
                date=plot.kind not in ('bar','scatter','numeric','numeric_step')
                if date and k in ('xmin','xmax'):
                    date_key(s);out[k]=s;continue
                v=float(s)
                if not math.isfinite(v) or abs(v)>1e14 or v!=0 and abs(v)<1e-10:raise ValueError('数值超出可用范围')
                if k.endswith(('step','div')) and v<=0:raise ValueError('间隔和除数必须大于 0')
                if k=='xstep' and date and v!=int(v):raise ValueError('日期间隔请填写整数天数')
                out[k]=v
            for ax in 'xy':
                low=out.get(ax+'min');high=out.get(ax+'max')
                if low is not None and high is not None:
                    if isinstance(low,str):low,high=ordinal(date_key(low)),ordinal(date_key(high))
                    if low>=high:raise ValueError('上限必须大于下限')
            plot.axes=out;plot.reset_zoom();return
        except ValueError as e:QMessageBox.warning(dlg,display('无法应用'),display(str(e)))

def pick(parent,selected,available=None):
    d=QDialog(parent);d.resize(570,680);d.setWindowTitle(display('选择多个指标'))
    lay=QVBoxLayout(d);search=QLineEdit();search.setClearButtonEnabled(True);search.setPlaceholderText(display('搜索名称、分类、变量或代码'));lay.addWidget(search)
    tree=QTreeWidget();tree.setHeaderLabels(display(['分类与指标','代码']));tree.setColumnWidth(0,328);lay.addWidget(tree,1)
    roots={};items={};check=Qt.CheckState.Checked;uncheck=Qt.CheckState.Unchecked
    for k in (available if available is not None else FIELDS):
        node=tree.invisibleRootItem();path=CATEGORIES[k]
        for n in range(1,4):
            name=path[:n]
            if name not in roots:
                branch=QTreeWidgetItem(node,display([name[-1]]))
                branch.setFlags(branch.flags()|Qt.ItemFlag.ItemIsAutoTristate|Qt.ItemFlag.ItemIsUserCheckable)
                branch.setCheckState(0,uncheck);roots[name]=branch
            node=roots[name]
        obj=QTreeWidgetItem(node,display([FIELDS[k][1],k]));items[k]=obj
        obj.setCheckState(0,check if k in selected else uncheck)
        obj.setToolTip(0,str(FIELDS[k][2] or FIELDS[k][0]))
    def find(text):
        for k,obj in items.items():obj.setHidden(text.upper() not in (' '.join(CATEGORIES[k])+' '+k+' '+str(FIELDS[k])+' '+display(' '.join(CATEGORIES[k])+' '+FIELDS[k][1])).upper())
        for node in reversed(list(roots.values())):
            node.setHidden(all(node.child(i).isHidden() for i in range(node.childCount())))
            node.setExpanded(bool(text) or node.checkState(0)!=uncheck)
    search.textChanged.connect(find);find('')
    r=QHBoxLayout();lay.addLayout(r);count=QLabel();r.addWidget(count)
    def update_count(*_):count.setText(display('已选 '+str(sum(i.checkState(0)==check for i in items.values()))+' 项'))
    tree.itemChanged.connect(update_count);update_count()
    for title,slot in [('取消全选',lambda:[i.setCheckState(0,uncheck) for i in items.values()]),('展开',tree.expandAll),('收起',tree.collapseAll),('确定',d.accept)]:
        b=QPushButton(display(title));r.addWidget(b);b.clicked.connect(slot)
    if d.exec():return [k for k in dict.fromkeys([*selected,*items]) if k in items and items[k].checkState(0)==check]
    return None

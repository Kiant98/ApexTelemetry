"""Column preferences, country drilldown and experiment comparison window."""
from i18n import display
import contextlib, csv, re, time
from pathlib import Path
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QDialog,QLineEdit,QListWidget,QListWidgetItem,
        QHeaderView,QTabWidget,QFileDialog,QMessageBox,QSplitter,QApplication,QComboBox,QAbstractItemView)
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from PySide6.QtGui import QColor
from desktop import label,button,combo,row,table,cell,fmt,WHITE,GRAY,MINT,AMBER
from labels import NAMES
from local_api import reader
from save_reader import transaction
from probe import FIELDS,SAVE_KEYS,CATEGORIES
from analysis_core import date_key,daily,result,correlation
from graphs import Plot,number

CHECK=Qt.CheckState.Checked
NO=Qt.CheckState.Unchecked
HEAD={k:v[1].rstrip('%') for k,v in FIELDS.items()}
HEAD.update(LAST='最后记录',TAG='国家 / TAG')
DEFAULT=['DIV','MIL','MP_AV','FUEL']
def check_item(widget,text,data,selected):
    obj=QListWidgetItem(display(text))
    obj.setData(Qt.ItemDataRole.UserRole,data);obj.setCheckState(CHECK if selected else NO)
    widget.addItem(obj);return obj
def rows(widget):
    return [widget.item(i) for i in range(widget.count())]
def checked(widget):
    return [obj.data(Qt.ItemDataRole.UserRole) for obj in rows(widget) if obj.checkState()==CHECK]
def metric_box(value,empty=False):
    from metric_menu import MetricMenu
    w=MetricMenu(([('','不叠加')] if empty else [])+[(k,HEAD[k]) for k in FIELDS])
    w.setCurrentIndex(w.findData(value));w.setMinimumContentsLength(6)
    w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    for i in range(w.count()):
        k=w.itemData(i)
        if k:w.setItemData(i,HEAD[k]+'  /  '+k,Qt.ItemDataRole.ToolTipRole)
    return w
def choose_columns(win):
    d=QDialog(win);d.resize(465,640);d.setWindowTitle(display('自定义国家列表'))
    lay=QVBoxLayout(d);lay.addWidget(label('国家与 TAG 始终显示。勾选指标后拖动排序。',GRAY))
    query=QLineEdit();query.setPlaceholderText(display('搜索分类、指标或代码'));query.setClearButtonEnabled(True);lay.addWidget(query)
    listing=QListWidget();listing.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove);lay.addWidget(listing,1)
    def rebuild(keys):
        query.clear();listing.clear()
        for k in dict.fromkeys(keys+['LAST']+list(FIELDS)):
            check_item(listing,(' / '.join(CATEGORIES[k][:2]) if k in FIELDS else '时间')+'   /   '+HEAD[k]+'      '+k,k,k in keys)
    rebuild(win.columns)
    def filter_list(s):
        for obj in rows(listing):obj.setHidden(s.strip().upper() not in obj.text().upper())
    query.textChanged.connect(filter_list)
    bar=row();lay.addLayout(bar)
    def categories():
        from widgets import pick
        keys=checked(listing)
        sel=pick(d,[k for k in keys if k in FIELDS])
        if sel!=None:rebuild(sel+(['LAST'] if 'LAST' in keys else []))
    bar.addWidget(button('分类',categories))
    bar.addWidget(button('默认',lambda:rebuild(DEFAULT)))
    bar.addWidget(button('工业',lambda:rebuild(['CIV','MIL','DOCK','INFRA','MIL_AV'])))
    bar.addWidget(button('兵力',lambda:rebuild(['DIV','WANT','MP','MP_AV','LAND','QUEUE'])))
    bar.addWidget(button('清空',lambda:rebuild([])));bar.addStretch()
    b=button('应用',d.accept);b.setObjectName('main');bar.addWidget(b)
    if d.exec():
        win.columns=checked(listing);win.lib.cfg['columns']=win.columns;win.lib.store()
        win.build_columns();win.populate()

"""A keyboard-searchable, hierarchical popup for existing QComboBox consumers."""
from i18n import display
from PySide6.QtCore import Qt,QEvent,QPoint,QTimer
from PySide6.QtGui import QGuiApplication,QFont
from PySide6.QtWidgets import QComboBox,QFrame,QLabel,QVBoxLayout,QLineEdit,QTreeWidget,QTreeWidgetItem,QApplication
from probe import FIELDS,CATEGORIES,SAVE_KEYS
ROLE=Qt.ItemDataRole.UserRole

def family(k):
    if k in ('all','strength','people','full','equipment_rate'):return ('部队概况',)
    if k.startswith('q:'):return ('各编制','陆军师齐装率')
    if k.startswith('c:'):return ('各编制','部队数量')
    if k.startswith('f:'):return ('各编制','人员满编率')
    if k.startswith('e:'):return ('装备保障',*CATEGORIES.get(k[2:],('','其他'))[1:2])
    if k.startswith('SAVE_'):
        return ('存档','陆军建设' if k.startswith('SAVE_ARMY_') or k in ('SAVE_TEMPLATES','SAVE_TASK','SAVE_FLEETS') else
                '工业与领土' if k in ('SAVE_MIL','SAVE_CIV','SAVE_REF','SAVE_RADAR','SAVE_AA','SAVE_OWNED') else '国家状况')
    path=CATEGORIES.get(k,())
    if not path:return ()
    return tuple(p for p in path if p not in ('基础数据','指标') and p!=FIELDS[k][1])

class MetricMenu(QComboBox):
    def __init__(self,items=(),archive=False):
        super().__init__()
        self.archive=archive;self.panel=None
        for key,title in items:self.addItem(display(title),key)
        self.setMinimumContentsLength(7)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.currentIndexChanged.connect(self.caption)
        self.caption()
    def key_for(self,i):
        k=self.itemData(i)
        return SAVE_KEYS.get(k,k) if self.archive else k
    def caption(self,*_):
        k=self.key_for(self.currentIndex())
        self.setToolTip(display('  /  '.join((*family(k),self.currentText())) if k else self.currentText()))
    def wheelEvent(self,e):e.ignore()
    def showPopup(self):
        if self.panel is not None:self.panel.close()
        self.panel=Browser(self);self.panel.launch()
    def hidePopup(self):
        if self.panel is not None:self.panel.close()
        super().hidePopup()

class Browser(QFrame):
    def __init__(self,owner):
        super().__init__(owner,Qt.WindowType.Popup)
        self.owner=owner;self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        import desktop as ui
        self.setObjectName('metricBrowser')
        self.setStyleSheet('QFrame#metricBrowser{background:'+ui.color('#151e26')+';border:1px solid '+ui.color('#344652')+';border-radius:8px;}'
            'QTreeWidget{background:transparent;border:none;outline:0;} QTreeWidget::item{height:31px;padding-left:3px;}'
            'QTreeWidget::item:hover{background:'+ui.color('#1d303b')+'} QTreeWidget::item:selected{background:'+ui.color('#20443f')+'}')
        lay=QVBoxLayout(self);lay.setContentsMargins(10,10,10,8);lay.setSpacing(6)
        self.search=QLineEdit();self.search.setPlaceholderText(display('搜索指标、分类、代码或变量'));self.search.setClearButtonEnabled(True);lay.addWidget(self.search)
        self.tree=QTreeWidget();self.tree.setHeaderHidden(True);self.tree.setIndentation(16);self.tree.setExpandsOnDoubleClick(False)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);lay.addWidget(self.tree,1)
        self.status=QLabel();lay.addWidget(self.status)
        self.nodes={};self.leaves=[];self.selected=None
        for i in range(owner.count()):
            key=owner.key_for(i);title=owner.itemText(i);path=family(key) if key else ()
            parent=self.tree.invisibleRootItem()
            for level,group in enumerate(path,1):
                idx=path[:level]
                if idx not in self.nodes:
                    node=QTreeWidgetItem(parent,display([group]));self.nodes[idx]=node
                    font=node.font(0);font.setBold(level==1);node.setFont(0,font)
                    node.setForeground(0,ui.QColor(ui.color(ui.MINT if level==1 else ui.WHITE)))
                parent=self.nodes[idx]
            leaf=QTreeWidgetItem(parent,display([title]));leaf.setData(0,ROLE,i)
            text=' / '.join((*path,title))+'   '+(key or '')+'   '+(FIELDS.get(key,('','',None))[2] or '')
            leaf.setToolTip(0,text)
            self.leaves.append((leaf,text.casefold()))
            if i==owner.currentIndex():self.selected=leaf
        for idx,node in reversed(list(self.nodes.items())):
            count=sum(node.child(i).data(0,Qt.ItemDataRole.UserRole+1) or 1 for i in range(node.childCount()))
            node.setData(0,Qt.ItemDataRole.UserRole+1,count)
            node.setText(0,node.text(0)+'    '+str(count))
        self.search.textChanged.connect(self.filter)
        self.tree.itemClicked.connect(self.clicked)
        self.search.installEventFilter(self);self.tree.installEventFilter(self)
        self.filter('')
    def filter(self,text):
        tokens=text.casefold().split();first=None;n=0
        for item,s in self.leaves:
            show=all(t in s for t in tokens)
            item.setHidden(not show)
            if show:
                n+=1
                if first is None:first=item
        for node in reversed(list(self.nodes.values())):
            node.setHidden(all(node.child(i).isHidden() for i in range(node.childCount())))
            node.setExpanded(bool(tokens))
        chosen=first if tokens else self.selected
        if chosen:
            ancestor=chosen.parent()
            while ancestor:
                ancestor.setExpanded(True);ancestor=ancestor.parent()
            self.tree.setCurrentItem(chosen);self.tree.scrollToItem(chosen)
        self.status.setText(display(f'  {n} 项    ·    回车选择    Esc 取消' if n else '  没有匹配项'))
    def launch(self):
        w=self.owner;pos=w.mapToGlobal(QPoint(0,0))
        screen=QGuiApplication.screenAt(pos) or w.screen();bounds=screen.availableGeometry()
        above=pos.y()-bounds.top()-6;below=bounds.bottom()-pos.y()-w.height()-6
        height=min(475,max(230,above,below));width=min(bounds.width(),max(342,w.width()))
        y=pos.y()+w.height()+3 if below>=height else pos.y()-height-3
        self.resize(width,height)
        self.move(min(bounds.right()-width+1,max(bounds.left(),pos.x())),max(bounds.top(),y))
        self.show();self.search.setFocus()
        if self.selected:self.tree.scrollToItem(self.selected)
    def eventFilter(self,obj,e):
        if e.type()==QEvent.Type.KeyPress:
            if e.key()==Qt.Key.Key_Escape:self.close();return True
            if obj==self.search and e.key()==Qt.Key.Key_Down:
                self.tree.setFocus();return True
            if e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
                item=self.tree.currentItem()
                if item and not item.isHidden():self.clicked(item)
                return True
        return super().eventFilter(obj,e)
    def clicked(self,item,*_):
        index=item.data(0,ROLE)
        if index is None:
            item.setExpanded(not item.isExpanded());return
        owner=self.owner;self.close();owner.setCurrentIndex(index);owner.activated.emit(index);owner.caption()
    def closeEvent(self,event):
        if self.owner.panel is self:self.owner.panel=None
        super().closeEvent(event)

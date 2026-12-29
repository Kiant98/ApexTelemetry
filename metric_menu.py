"""A keyboard-searchable, hierarchical popup for existing QComboBox consumers."""
from i18n import display,choose
from PySide6.QtCore import Qt,QEvent,QPoint,QSignalBlocker
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox,QFrame,QLabel,QVBoxLayout,QLineEdit,QTreeWidget,
                               QTreeWidgetItem,QHBoxLayout,QPushButton,QHeaderView)
from metric_groups import industry,calendar,equipment_group
from probe import FIELDS,CATEGORIES,SAVE_KEYS
ROLE=Qt.ItemDataRole.UserRole

def family(k):
    if not isinstance(k,str):return ()
    if k.startswith('OUT_'):return ('工业与生产','累计产量',equipment_group(k[4:].lower()))
    if k in ('all','strength','people','full','equipment_rate'):return ('部队概况',)
    if k.startswith('q:'):return ('各编制','陆军师齐装率')
    if k.startswith('c:'):return ('各编制','部队数量')
    if k.startswith('f:'):return ('各编制','人员满编率')
    if k.startswith('e:'):return ('装备保障',*CATEGORIES.get(k[2:],('','其他'))[1:2])
    if k.startswith('SAVE_'):
        return ('存档','海军建设' if k in ('SAVE_TASK','SAVE_FLEETS') else
                '陆军建设' if k.startswith('SAVE_ARMY_') or k=='SAVE_TEMPLATES' else
                '工业与领土' if k in ('SAVE_MIL','SAVE_CIV','SAVE_REF','SAVE_RADAR','SAVE_AA','SAVE_OWNED') else '国家状况')
    path=CATEGORIES.get(k,())
    if not path:return ()
    return tuple(p for p in path if p not in ('基础数据','指标') and p!=FIELDS[k][1])

class MetricMenu(QComboBox):
    def __init__(self,items=(),archive=False,*,group=family,flat_limit=0):
        super().__init__()
        self.archive=archive;self.panel=None
        self.group=group;self.flat_limit=flat_limit
        for key,title in items:self.addItem(display(title),key)
        self.setMinimumContentsLength(7)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.currentIndexChanged.connect(self.caption)
        self.caption()
    def key_for(self,i):
        k=self.itemData(i)
        return SAVE_KEYS.get(k,k) if self.archive else k
    def path_for(self,i):
        if i<0:return ()
        if self.group is calendar:return calendar(self.itemText(i))
        key=self.key_for(i)
        return () if key in (None,'') else self.group(key) or ()
    def caption(self,*_):
        self.setToolTip('  /  '.join([*display(self.path_for(self.currentIndex())),self.currentText()]))
    def wheelEvent(self,e):e.ignore()
    def showPopup(self):
        if self.panel is not None:self.panel.close()
        if not self.count():return
        if self.count()<=self.flat_limit:return super().showPopup()
        self.panel=Browser(self);self.panel.launch()
    def hidePopup(self):
        if self.panel is not None:self.panel.close()
        super().hidePopup()

class Browser(QFrame):
    @property
    def owner(self):
        return self.parentWidget()

    def __init__(self,owner):
        super().__init__(owner,Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        import desktop as ui
        self.setObjectName('metricBrowser')
        self.setStyleSheet('QFrame#metricBrowser{background:'+ui.color('#151e26')+';border:1px solid '+ui.color('#344652')+';border-radius:8px;}'
            'QTreeWidget{background:transparent;border:none;outline:0;} QTreeWidget::item{height:31px;padding-left:3px;}'
            'QTreeWidget::item:hover{background:'+ui.color('#1d303b')+'} QTreeWidget::item:selected{background:'+ui.color('#20443f')+'}')
        lay=QVBoxLayout(self);lay.setContentsMargins(10,10,10,8);lay.setSpacing(6)
        bar=QHBoxLayout();lay.addLayout(bar)
        self.search=QLineEdit();self.search.setPlaceholderText(choose('搜索名称、分类或代码','Search names, groups or codes'));self.search.setClearButtonEnabled(True);bar.addWidget(self.search,1)
        self.fold=QPushButton();self.fold.clicked.connect(self.toggle);bar.addWidget(self.fold)
        self.tree=QTreeWidget();self.tree.setHeaderHidden(True);self.tree.setIndentation(16);self.tree.setExpandsOnDoubleClick(False)
        self.tree.setUniformRowHeights(True);self.tree.setColumnCount(2)
        head=self.tree.header();head.setStretchLastSection(False)
        head.setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);head.resizeSection(1,44)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);lay.addWidget(self.tree,1)
        self.status=QLabel();lay.addWidget(self.status)
        self.nodes={};self.leaves=[];self.selected=None;self.values=[]
        for i in range(owner.count()):
            key=owner.key_for(i);title=owner.itemText(i);path=owner.path_for(i)
            self.values.append(owner.itemData(i))
            parent=self.tree.invisibleRootItem()
            for level,group in enumerate(path,1):
                idx=path[:level]
                if idx not in self.nodes:
                    node=QTreeWidgetItem(parent,display([group]));self.nodes[idx]=node
                    font=node.font(0);font.setBold(level==1);node.setFont(0,font)
                    node.setForeground(0,ui.QColor(ui.color(ui.MINT if level==1 else ui.WHITE)))
                    node.setForeground(1,ui.QColor(ui.color(ui.GRAY)))
                    node.setTextAlignment(1,Qt.AlignmentFlag.AlignCenter)
                parent=self.nodes[idx]
            leaf=QTreeWidgetItem(parent,[title]);leaf.setData(0,ROLE,i);leaf.setFirstColumnSpanned(True)
            text=' / '.join([*display(path),title])
            terms=[text,*path]
            if owner.group in (family,industry) and isinstance(key,str) and key:
                code=key.removeprefix('rate:');field=FIELDS.get(code)
                text+='    '+key
                terms.append(key)
                if field and field[2]:terms.append(field[2])
                if code.startswith(('OUT_','BUILT_')):
                    terms.append('日均 每日 daily / day' if key!=code else '累计 总量 cumulative total')
            elif owner.group is not calendar and key is not None:terms.append(str(key))
            leaf.setToolTip(0,text)
            self.leaves.append((leaf,' '.join(terms).casefold()))
            if i==owner.currentIndex():self.selected=leaf
        self.fold.setVisible(bool(self.nodes))
        self.tree.itemExpanded.connect(self.update_button)
        self.tree.itemCollapsed.connect(self.update_button)
        self.search.textChanged.connect(self.filter)
        self.tree.itemClicked.connect(self.clicked)
        self.search.installEventFilter(self);self.tree.installEventFilter(self)
        self.filter('')
    def update_button(self,*_):
        expanded=any(node.isExpanded() for node in self.nodes.values())
        self.fold.setText(choose('收起全部','Collapse all') if expanded else choose('定位当前','Find current'))
        self.fold.setEnabled(expanded or bool(self.selected and not self.selected.isHidden()))
    def toggle(self):
        if any(node.isExpanded() for node in self.nodes.values()):
            with QSignalBlocker(self.tree):self.tree.collapseAll()
            self.tree.scrollToTop()
            self.tree.setCurrentItem(self.tree.itemAt(5,5))
        elif self.selected:
            self.tree.setCurrentItem(self.selected)
            self.tree.scrollToItem(self.selected)
        self.update_button()
        self.search.setFocus()
    def filter(self,text):
        tokens=text.casefold().split();first=None;n=0
        for item,s in self.leaves:
            show=all(t in s for t in tokens)
            item.setHidden(not show)
            if show:
                n+=1
                if first is None:first=item
        with QSignalBlocker(self.tree):
            for node in reversed(list(self.nodes.values())):
                count=0
                for i in range(node.childCount()):
                    child=node.child(i)
                    if not child.isHidden():count+=child.data(1,ROLE) or 1
                node.setData(1,ROLE,count);node.setText(1,str(count));node.setHidden(not count)
                node.setExpanded(bool(tokens and count))
        chosen=first if tokens else self.selected
        # Open large industrial lists at the category level, with all branches visible.
        if not tokens and self.owner.group is industry and n>25 and chosen:
            while chosen.parent():chosen=chosen.parent()
        if chosen:
            ancestor=chosen.parent()
            while ancestor:
                ancestor.setExpanded(True);ancestor=ancestor.parent()
            self.tree.setCurrentItem(chosen);self.tree.scrollToItem(chosen)
        else:self.tree.setCurrentItem(None)
        self.update_button()
        self.status.setText(choose(f'  {n} 项    ·    回车选择    Esc 取消',f'  {n} items    ·    Enter to select    Esc to cancel')
                            if n else choose('  没有匹配项','  No matches'))
    def launch(self):
        w=self.owner;pos=w.mapToGlobal(QPoint(0,0))
        screen=QGuiApplication.screenAt(pos) or w.screen();bounds=screen.availableGeometry()
        above=pos.y()-bounds.top()-6;below=bounds.bottom()-pos.y()-w.height()-6
        height=min(505,max(230,above,below));width=min(bounds.width(),max(410,w.width()))
        y=pos.y()+w.height()+3 if below>=height else pos.y()-height-3
        self.resize(width,height)
        self.move(min(bounds.right()-width+1,max(bounds.left(),pos.x())),max(bounds.top(),y))
        self.show();self.search.setFocus()
        if self.tree.currentItem():self.tree.scrollToItem(self.tree.currentItem())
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
        owner=self.owner;value=self.values[index]
        # A live refresh can reorder options while the popup is open.
        if index>=owner.count() or owner.itemData(index)!=value:index=owner.findData(value)
        self.close()
        if index>=0:
            owner.setCurrentIndex(index);owner.activated.emit(index);owner.caption()
    def closeEvent(self,event):
        if self.owner.panel is self:self.owner.panel=None
        super().closeEvent(event)

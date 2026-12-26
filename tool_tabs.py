"""Personalize the country detail tabs without changing telemetry or page indices."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QTabWidget, QVBoxLayout)
from i18n import choose, display


class ToolTabs(QTabWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.button = QPushButton(choose('工具卡', 'Tabs'))
        self.button.setStyleSheet('QPushButton{min-height:20px;padding:4px 10px;margin-left:5px}')
        self.button.setToolTip(choose('选择要显示的工具卡', 'Choose visible tabs'))
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self.customize)
        self.setCornerWidget(self.button, Qt.Corner.TopRightCorner)
        self.setUsesScrollButtons(True)

    def add_card(self, key, page, title, index=-1):
        pos = self.insertTab(index, page, display(title))
        self.tabBar().setTabData(pos, key)

    def keys(self):
        return [self.tabBar().tabData(i) for i in range(self.count())]

    def bind(self, nav, actions):
        self.nav = nav
        self.actions_by_tab = actions
        self.nav.currentIndexChanged.connect(self.navigate)
        self.currentChanged.connect(self.sync_nav)
        self.show_cards(self.window.lib.cfg.get('visible_tool_tabs'))

    def navigate(self, row):
        if row >= 0:
            self.setCurrentIndex(self.nav.itemData(row))

    def sync_nav(self, index):
        with QSignalBlocker(self.nav):
            self.nav.setCurrentIndex(self.nav.findData(index))

    def show_cards(self, saved):
        keys = self.keys()
        selected = [i for i, key in enumerate(keys) if isinstance(saved, list) and key in saved]
        if not selected:
            selected = list(range(self.count()))
        # Reveal the destination before hiding the old page, even for disjoint selections.
        for i in selected:
            self.setTabVisible(i, True)
        if self.currentIndex() not in selected:
            self.setCurrentIndex(selected[0])
        with QSignalBlocker(self.nav):
            self.nav.clear()
            for i, action in enumerate(self.actions_by_tab):
                visible = i in selected
                self.setTabVisible(i, visible)
                action.setVisible(visible)
                if visible:
                    self.nav.addItem(self.tabText(i), i)
            self.nav.setCurrentIndex(self.nav.findData(self.currentIndex()))

    def save_cards(self, selected):
        lib = self.window.lib
        old = lib.cfg.copy()
        if len(selected) == self.count():
            lib.cfg.pop('visible_tool_tabs', None)
        else:
            lib.cfg['visible_tool_tabs'] = selected
        try:
            lib.store()
        except OSError:
            lib.cfg.clear()
            lib.cfg.update(old)
            raise
        self.show_cards(selected)

    def customize(self):
        dialog = QDialog(self.window)
        dialog.setWindowTitle(choose('自定义工具卡', 'Customize tabs'))
        dialog.setMinimumWidth(choose(430, 500))
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        top = QHBoxLayout()
        heading = QLabel(choose('选择要显示的工具卡', 'Choose visible tabs'))
        heading.setStyleSheet('font-size:16px;font-weight:600')
        top.addWidget(heading)
        top.addStretch()
        count = QLabel()
        top.addWidget(count)
        layout.addLayout(top)
        panel = QFrame()
        panel.setObjectName('box')
        panel.setStyleSheet('QCheckBox::indicator:unchecked{border:1px solid #8197a7;border-radius:2px;width:12px;height:12px}')
        grid = QGridLayout(panel)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setSpacing(12)
        layout.addWidget(panel)
        boxes = []
        for i in range(self.count()):
            box = QCheckBox(self.tabText(i))
            box.setChecked(self.isTabVisible(i))
            grid.addWidget(box, i // 2, i % 2)
            boxes.append(box)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addWidget(QLabel(choose('隐藏工具卡不会影响数据采集。', 'Hiding tabs does not affect data collection.')))
        footer = QHBoxLayout()
        layout.addLayout(footer)
        all_button = QPushButton(choose('显示全部', 'Show all'))
        clear = QPushButton(choose('清空', 'Clear'))
        cancel = QPushButton(choose('取消', 'Cancel'))
        apply = QPushButton(choose('应用', 'Apply'))
        apply.setObjectName('main')
        for button in (all_button, clear, cancel, apply):
            button.setAutoDefault(False)
            if button is cancel:
                footer.addStretch()
            footer.addWidget(button)
        apply.setDefault(True)

        def refresh():
            n = sum(box.isChecked() for box in boxes)
            count.setText(choose(f'已选 {n} / {len(boxes)}', f'{n} / {len(boxes)} selected')
                          if n else choose('请至少选择一项', 'Select at least one'))
            apply.setEnabled(n > 0)
            clear.setEnabled(n > 0)
            all_button.setEnabled(n != len(boxes))

        def select_all(value):
            for box in boxes:
                box.setChecked(value)

        def commit():
            selected = [key for key, box in zip(self.keys(), boxes) if box.isChecked()]
            if not selected:
                return
            try:
                self.save_cards(selected)
            except OSError as err:
                QMessageBox.warning(dialog, choose('无法保存工具卡设置', 'Could not save tabs'), str(err))
                return
            dialog.accept()

        for box in boxes:
            box.toggled.connect(refresh)
        all_button.clicked.connect(lambda: select_all(True))
        clear.clicked.connect(lambda: select_all(False))
        cancel.clicked.connect(dialog.reject)
        apply.clicked.connect(commit)
        refresh()
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

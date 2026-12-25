"""Close preferences and Windows notification area controls."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout,
    QLabel, QMenu, QMessageBox, QPushButton, QSystemTrayIcon, QVBoxLayout)
from i18n import choose


class CloseBehavior:
    def __init__(self, window, file_menu):
        self.window = window
        self.tray = None
        self.prompting = False
        self.menu = file_menu.addMenu(choose('关闭窗口时', 'When closing the window'))
        group = QActionGroup(self.menu)
        self.actions = {}
        for key, title in [('ask', choose('每次询问', 'Ask every time')),
                           ('background', choose('后台运行', 'Run in background')),
                           ('exit', choose('直接退出', 'Exit the app'))]:
            action = self.menu.addAction(title)
            group.addAction(action)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, key=key: self.remember(key))
            self.actions[key] = action
        self.menu.aboutToShow.connect(self.refresh)
        self.refresh()

    def preference(self):
        value = self.window.lib.cfg.get('close_action')
        return value if value in ('exit', 'background') else 'ask'

    def available(self):
        return QSystemTrayIcon.isSystemTrayAvailable() and not self.window.windowIcon().isNull()

    def refresh(self):
        self.actions[self.preference()].setChecked(True)
        self.actions['background'].setEnabled(self.available())

    def remember(self, key):
        lib = self.window.lib
        old = self.preference()
        lib.cfg['close_action'] = key
        try:
            lib.store()
        except OSError as err:
            lib.cfg['close_action'] = old
            QMessageBox.warning(self.window, choose('无法保存关闭设置', 'Could not save preference'), str(err))
        self.refresh()

    def ask(self, available):
        d = QDialog(self.window)
        d.setWindowTitle(choose('关闭 Apex Telemetry', 'Close Apex Telemetry'))
        layout = QVBoxLayout(d)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        title = QLabel(choose('关闭窗口后，是否继续运行？', 'Keep running after closing the window?'))
        title.setStyleSheet('font-size:16px;font-weight:600')
        layout.addWidget(title)
        message = choose('后台运行会将程序收至系统托盘，继续当前采集和已开启的本机接口。\n点击托盘图标可恢复窗口。直接退出会停止采集并关闭接口。',
                         'Background mode keeps active recording and the local API running.\nClick the tray icon to restore the window. Exiting stops both.')
        if not available:
            message = choose('系统托盘不可用。直接退出会停止采集并关闭本机接口。\n要保持程序运行，请选择取消。',
                             'The system tray is unavailable. Exiting stops recording and the local API.\nChoose Cancel to keep the window open.')
        layout.addWidget(QLabel(message))
        remember = QCheckBox(choose('记住我的选择，设为默认操作', 'Remember my choice'))
        layout.addWidget(remember)
        layout.addWidget(QLabel(choose('可在「文件 → 关闭窗口时」中更改。', 'Change this in File → When closing the window.')))
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addStretch()
        cancel = QPushButton(choose('取消', 'Cancel'))
        leave = QPushButton(choose('直接退出', 'Exit the app'))
        hide = QPushButton(choose('后台运行', 'Run in background'))
        hide.setObjectName('main')
        hide.setEnabled(available)
        for button in (cancel, leave, hide):
            row.addWidget(button)
            button.setAutoDefault(False)
        cancel.setDefault(True)
        cancel.clicked.connect(d.reject)
        leave.clicked.connect(lambda: d.done(1))
        hide.clicked.connect(lambda: d.done(2))
        try:
            return {1:'exit', 2:'background'}.get(d.exec()), remember.isChecked()
        finally:
            d.deleteLater()

    def restore(self):
        w = self.window
        w.setWindowState(w.windowState() & ~Qt.WindowState.WindowMinimized)
        w.show()
        w.raise_()
        w.activateWindow()
        self.hide_icon()

    def hide_icon(self):
        if self.tray:
            self.tray.hide()

    def background(self):
        if not self.available():
            return False
        w = self.window
        if not self.tray:
            self.tray = QSystemTrayIcon(w.windowIcon(), w)
            self.tray.setToolTip(w.windowTitle() + choose(' · 后台运行', ' · Running in background'))
            self.tray_menu = QMenu(w)
            self.tray_menu.addAction(choose('显示主窗口', 'Show window'), self.restore)
            self.tray_menu.addSeparator()
            self.tray_menu.addAction(choose('退出', 'Exit'), self.exit_app)
            self.tray.setContextMenu(self.tray_menu)
            self.tray.activated.connect(self.activated)
        self.tray.show()
        if not self.tray.isVisible():
            return False
        w.hide()
        return True

    def activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore()

    def exit_app(self):
        self.window.stop()
        self.window.close()
        QApplication.quit()

    def accept_close(self):
        if self.prompting:
            return False
        self.prompting = True
        try:
            key = self.preference()
            save = False
            if key == 'ask' or (key == 'background' and not self.available()):
                key, save = self.ask(self.available())
            if not key:
                return False
            if key == 'background' and not self.background():
                QMessageBox.warning(self.window, 'Apex Telemetry',
                                    choose('系统托盘不可用，窗口已保留。', 'Tray unavailable. The window will stay open.'))
                return False
            if save:
                self.remember(key)
            return key == 'exit'
        finally:
            self.prompting = False

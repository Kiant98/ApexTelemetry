"""Close dialog, preference persistence and background collection with synthetic data."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton, QSystemTrayIcon
from app import export, api_options
from bridge import call, Session
from contract import PORT
from desktop import Window, theme
from i18n import use
from probe import TARGETS
from test_telemetry import lines
from workspaces import Library


class CloseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme(cls.app)

    def setUp(self):
        use('zh')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.lib = Library(base/'data'/'apex.sqlite3', base)
        self.lib.cfg['paths'].update(logs=str(base/'logs'), saves=str(base/'saves'), game='')
        opts = SimpleNamespace(no_api=False, port=0, interval='weekly', diplomacy='weekly', targets=TARGETS)
        self.lib.apply(opts)
        opts.logs.mkdir(exist_ok=True)
        opts.saves.mkdir(exist_ok=True)
        self.log = opts.logs/'game.log'
        self.log.write_bytes(b'')
        self.w = Window(opts, export)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.addCleanup(self.finish)
        self.wait(lambda: self.w.feed.rev != -1)

    def finish(self):
        self.w.stop()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def wait(self, condition):
        end = time.monotonic()+6
        while not condition() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.04)
        self.assertTrue(condition(), self.w.feed.error)

    def choose(self, label, remember=False):
        clicked = []
        def click():
            d = self.app.activeModalWidget()
            d.findChild(QCheckBox).setChecked(remember)
            for button in d.findChildren(QPushButton):
                if button.text() == label and button.isEnabled():
                    clicked.append(label)
                    button.click()
                    return
            d.reject()
        QTimer.singleShot(30, click)
        result = self.w.close()
        self.assertEqual(clicked, [label])
        return result

    def test_cancel_then_exit(self):
        self.assertFalse(self.choose('取消', True))
        self.assertTrue(self.w.isVisible())
        self.assertEqual(self.w.closing.preference(), 'ask')
        self.assertTrue(self.choose('直接退出', True))
        self.assertTrue(self.w.stopped)
        self.assertEqual(json.loads(self.lib.config.read_text(encoding='utf-8-sig'))['close_action'], 'exit')

    def test_reopen_with_client_and_port(self):
        w=self.w
        port=w.api.port
        key=w.api.keyfile
        # Simulate a successful explicit --port launch.
        w.opts.port=port
        w.switch_api(True)
        s=Session(port,key)
        self.addCleanup(s.close)
        s.start({'clientInfo':{'name':'Tool'}})
        self.wait(lambda:len(w.api.clients())==1)
        token=w.api.server.key
        self.assertTrue(self.choose('直接退出'))
        lib=Library(self.lib.legacy,self.lib.base.parent)
        opts=SimpleNamespace(no_api=False,port=None,interval='weekly',diplomacy='weekly',targets=TARGETS)
        lib.apply(opts)
        api_options(opts,lib.cfg)
        self.assertEqual(opts.port,port)
        self.w=Window(opts,export)
        self.assertEqual(self.w.api.server.key,token)
        self.wait(lambda:len(self.w.api.clients())==1)
        self.assertEqual(self.w.api.clients()[0]['name'],'Tool')
        self.assertIn('run',s.request('status',{}))

    def test_gateway_preferences(self):
        w=self.w
        states=[]
        def operate():
            d=self.app.activeModalWidget()
            try:
                box=d.findChild(QCheckBox)
                toggle=next(b for b in d.findChildren(QPushButton) if b.text()=='关闭接口')
                def record():
                    states.append((bool(w.api.server),box.isChecked(),json.loads(self.lib.config.read_text(encoding='utf-8-sig')).get('api_autostart')))
                toggle.click()
                record()
                toggle.click()
                record()
                box.click()
                record()
            finally:d.accept()
        QTimer.singleShot(20,operate)
        w.gateway()
        self.assertEqual(states,[(False,False,False),(True,True,True),(True,False,False)])
        opts=SimpleNamespace(port=None,no_api=False)
        api_options(opts,self.lib.cfg)
        self.assertTrue(opts.no_api)
        self.assertEqual(opts.port,PORT)
        opts=SimpleNamespace(port=15555,no_api=True)
        api_options(opts,{'api_port':18765,'api_autostart':True})
        self.assertEqual((opts.port,opts.no_api),(15555,True))

    def test_retry_and_cancel(self):
        w=self.w
        w.switch_api(False)
        with patch.object(w.api,'start',side_effect=OSError('busy')):
            w.switch_api(True)
            self.assertTrue(w.api_retry)
            w.switch_api(False)
            self.assertIsNone(w.api_retry)
            w.switch_api(True)
        w.api_retry=time.monotonic()-1
        w.poll()
        self.assertTrue(w.api.server)
        self.assertFalse(w.api_retry)

    def test_unavailable(self):
        self.w.closing.remember('background')
        with patch.object(self.w.closing, 'available', return_value=False):
            self.assertFalse(self.choose('取消'))
            self.assertTrue(self.w.isVisible())
            self.w.closing.actions['ask'].trigger()
            self.assertEqual(self.w.closing.preference(), 'ask')

    def test_record_and_restore(self):
        w = self.w
        w.feed.submit('start', 'tray-test', False)
        self.wait(lambda: w.feed.active)
        native = self.app.platformName() == 'windows'
        if native:
            self.assertTrue(w.closing.available())
        with patch.object(w.closing, 'available', return_value=True):
            self.assertFalse(self.choose('后台运行', True))
            self.assertFalse(w.isVisible())
            self.assertTrue(w.closing.tray.isVisible())
            self.assertEqual(json.loads(self.lib.config.read_text(encoding='utf-8-sig'))['close_action'], 'background')
            with self.log.open('a', encoding='utf-8') as out:
                out.writelines(lines())
            self.wait(lambda: w.feed.rev[0] > 0)
            self.assertEqual(call('status', {}, w.api.port, w.api.keyfile)['run'], w.feed.active)
            w.closing.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
            self.assertTrue(w.isVisible())
            self.assertFalse(w.closing.tray.isVisible())
            self.assertFalse(w.close())
            self.assertFalse(w.isVisible())
            w.closing.tray_menu.actions()[0].trigger()
            self.assertTrue(w.isVisible())
            w.closing.actions['exit'].trigger()
            self.assertTrue(w.close())
            self.assertTrue(w.stopped)

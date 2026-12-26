"""Country detail navigation, persisted preferences and the card picker."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from app import export
from desktop import Window, theme
from i18n import use
from probe import TARGETS
from workspaces import Library


class ToolTabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(use, 'zh')
        self.root = Path(tmp.name)
        self.start('zh')

    def start(self, lang):
        use(lang)
        theme(self.app, lang == 'zh')
        lib = Library(self.root/'data'/'test.sqlite3', self.root)
        lib.cfg['paths'].update(logs=str(self.root/'logs'), saves=str(self.root/'saves'), game='')
        opts = SimpleNamespace(no_api=True, port=0, interval='weekly', diplomacy='weekly', targets=TARGETS)
        lib.apply(opts)
        opts.logs.mkdir(exist_ok=True)
        opts.saves.mkdir(exist_ok=True)
        self.w = w = Window(opts, export)
        self.tabs = w.tabs
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        self.app.processEvents()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        self.addCleanup(w.stop)

    def check_tabs(self, keys):
        tabs = self.tabs
        nav = self.w.nav
        order = tabs.keys()
        self.assertEqual(keys, [order[i] for i in range(tabs.count()) if tabs.isTabVisible(i)])
        self.assertEqual(keys, [order[nav.itemData(i)] for i in range(nav.count())])
        self.assertEqual(keys, [order[i] for i, a in enumerate(tabs.actions_by_tab) if a.isVisible()])
        self.assertEqual(nav.currentData(), tabs.currentIndex())
        self.assertTrue(tabs.isTabVisible(tabs.currentIndex()))

    def test_navigation_and_restart(self):
        tabs = self.tabs
        self.assertEqual(len(set(tabs.keys())), 15)
        self.assertIn('production',tabs.keys())
        self.assertIn('construction',tabs.keys())
        selected = ['overview', 'equipment', 'army', 'ai']
        tabs.save_cards(selected)
        self.check_tabs(selected)
        self.w.nav.setCurrentIndex(2)
        self.assertIs(tabs.currentWidget(), self.w.forces)
        tabs.actions_by_tab[tabs.keys().index('equipment')].trigger()
        self.assertIs(tabs.currentWidget(), self.w.equip_pages)
        self.assertEqual(self.w.nav.currentIndex(), 1)
        with patch.object(self.w.relations, 'expand') as expand:
            self.w.open_metric('DIV')
            expand.assert_called_once()
        self.check_tabs(selected)
        self.w.stop()
        self.w.close()
        self.start('en')
        self.check_tabs(selected)
        self.assertEqual(self.w.nav.itemText(2), 'Army')
        self.tabs.save_cards(['world'])
        self.check_tabs(['world'])
        self.tabs.save_cards(['events', 'metrics'])
        self.check_tabs(['metrics', 'events'])

    def test_picker(self):
        errors = []
        def edit():
            dialog = self.app.activeModalWidget()
            try:
                buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
                buttons['清空'].click()
                self.assertFalse(buttons['应用'].isEnabled())
                for box in dialog.findChildren(QCheckBox):
                    if box.text() in ('陆军建设', '人力'):
                        box.setChecked(True)
                self.assertTrue(buttons['应用'].isEnabled())
                buttons['应用'].click()
            except Exception as exc:
                errors.append(exc)
                dialog.reject()
        QTimer.singleShot(30, edit)
        self.tabs.button.click()
        self.assertFalse(errors, errors)
        self.check_tabs(['army', 'manpower'])
        self.tabs.save_cards(self.tabs.keys())
        self.check_tabs(self.tabs.keys())
        self.assertNotIn('visible_tool_tabs', self.w.lib.cfg)

    def test_invalid_settings_and_write_failure(self):
        self.tabs.show_cards(['retired'])
        self.check_tabs(self.tabs.keys())
        with patch.object(self.w.lib, 'store', side_effect=OSError('read only')):
            with self.assertRaises(OSError):
                self.tabs.save_cards(['army'])
        self.check_tabs(self.tabs.keys())
        self.assertNotIn('visible_tool_tabs', self.w.lib.cfg)

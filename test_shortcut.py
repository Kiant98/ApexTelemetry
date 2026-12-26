"""Test Windows shell links in a temporary desktop folder."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QFileInfo
from PySide6.QtWidgets import QMessageBox
import menus


@unittest.skipUnless(os.name == 'nt', 'Windows desktop shortcuts')
class ShortcutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / '测试 程序'
        self.root.mkdir()
        self.desktop = Path(folder.name) / '桌面'
        self.desktop.mkdir()
        self.exe = self.root / 'ApexTelemetry.exe'
        self.exe.touch()
        self.link = self.desktop / 'Apex Telemetry.lnk'
        self.enterContext(patch.object(menus, 'ROOT', self.root))
        paths = self.enterContext(patch.object(menus, 'QStandardPaths'))
        paths.writableLocation.return_value = str(self.desktop)
        self.notice = self.enterContext(patch.object(QMessageBox, 'information'))
        self.warning = self.enterContext(patch.object(QMessageBox, 'warning'))
        self.ask = self.enterContext(patch.object(QMessageBox, 'question'))

    def test_creation_and_replacement(self):
        menus.create_desktop_shortcut(None)
        self.notice.assert_called_once()
        self.ask.assert_not_called()
        self.assertEqual(Path(QFileInfo(str(self.link)).symLinkTarget()), self.exe)
        self.link.write_bytes(b'existing file')
        self.ask.return_value = QMessageBox.StandardButton.No
        menus.create_desktop_shortcut(None)
        self.assertEqual(self.link.read_bytes(), b'existing file')
        self.ask.return_value = QMessageBox.StandardButton.Yes
        menus.create_desktop_shortcut(None)
        self.assertEqual(Path(QFileInfo(str(self.link)).symLinkTarget()), self.exe)
        self.assertEqual(list(self.desktop.iterdir()), [self.link])
        self.warning.assert_not_called()

    def test_creation_failure_preserves_existing_link(self):
        self.link.write_bytes(b'previous')
        self.ask.return_value = QMessageBox.StandardButton.Yes
        with patch.object(menus, 'QFile') as file:
            file.return_value.link.return_value = False
            file.return_value.errorString.return_value = 'Access denied'
            menus.create_desktop_shortcut(None)
        self.assertEqual(self.link.read_bytes(), b'previous')
        self.warning.assert_called_once()
        self.notice.assert_not_called()

    def test_missing_executable(self):
        self.exe.unlink()
        menus.create_desktop_shortcut(None)
        self.warning.assert_called_once()
        self.assertFalse(self.link.exists())

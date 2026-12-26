"""Unit names and spreadsheet-friendly grid selection."""
import os
import unittest
from collections import Counter
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu,QTableWidgetSelectionRange
from desktop import table,cell
from design_data import unit_keys,unit_label,UNIT_TOKENS


class UnitNames(unittest.TestCase):
    def test_identifiers(self):
        expected={'$2780':'骑兵','$2781':'步兵','$2f8a':'摩托化步兵','$2f89':'机械化步兵',
                  '$3772':'海军陆战队','$35ee':'山地步兵','$2782':'火炮支援连',
                  '$2fa4':'骑兵侦察分队','$2f86':'防空炮支援连','$2f87':'反坦克炮支援连'}
        result=[unit_label(k,{},'zh') for k in unit_keys(expected.items())]
        self.assertEqual(result,list(expected.values()))
        self.assertEqual(unit_label(UNIT_TOKENS['$3772'],{},'en'),'Marines')
        self.assertEqual(unit_label('infantry',{'infantry':'Custom'},'en'),'Custom')
        self.assertEqual(unit_label('custom_unit',{},'zh'),'custom_unit')

    def test_aggregate_normalized_keys(self):
        items=[('$2781',[]),('infantry',[]),('medium_armor',[])]
        self.assertEqual(Counter(unit_keys(items)),{'infantry':2,'medium_armor':1})


class CopySelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.g=table(['A','B','C'])
        self.g.setRowCount(3)
        for i in range(3):
            for j in range(3):self.g.setItem(i,j,cell(f'r{i}c{j}'))
        self.addCleanup(self.g.deleteLater)
        mock=patch.object(QApplication,'clipboard')
        self.clip=mock.start().return_value.setText
        self.addCleanup(mock.stop)

    def select(self,*bounds):
        self.g.setRangeSelected(QTableWidgetSelectionRange(*bounds),True)

    def test_cells_and_headers(self):
        self.select(0,1,1,2)
        QTest.keyClick(self.g,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        self.clip.assert_called_with('r0c1\tr0c2\nr1c1\tr1c2')
        QTest.keyClick(self.g,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier)
        self.clip.assert_called_with('B\tC\nr0c1\tr0c2\nr1c1\tr1c2')

    def test_sparse_rows_and_columns(self):
        self.select(0,0,0,0)
        self.select(2,2,2,2)
        self.assertEqual(self.g.selected_row_ids(),[0,2])
        self.g.copy_data(True)
        self.clip.assert_called_with('r0c0\t\n\tr2c2')
        self.g.copy_data(True,'rows',True)
        self.clip.assert_called_with('A\tB\tC\nr0c0\tr0c1\tr0c2\nr2c0\tr2c1\tr2c2')
        self.g.copy_data(True,'columns',True)
        self.clip.assert_called_with('A\tC\nr0c0\tr0c2\nr1c0\tr1c2\nr2c0\tr2c2')

    def test_all_visible_and_empty_selection(self):
        self.g.copy_data(True)
        self.clip.assert_not_called()
        self.g.hideColumn(1)
        self.g.hideRow(0)
        self.g.horizontalHeader().moveSection(2,0)
        self.g.corner.click()
        self.clip.assert_called_with('C\tA\nr1c2\tr1c0\nr2c2\tr2c0')

    def test_single_and_formula(self):
        self.g.setCurrentCell(1,0)
        self.g.item(1,0).setText('-1,234.5')
        self.g.copy_data(True)
        self.clip.assert_called_with('-1,234.5')
        self.g.item(1,0).setText('=2+2')
        self.g.copy_data(True)
        self.clip.assert_called_with("'=2+2")

    def test_popup(self):
        self.select(1,1,1,1)
        def copy_with_header():
            menu=self.g.findChild(QMenu)
            menu.actions()[1].trigger()
            menu.close()
        QTimer.singleShot(10,copy_with_header)
        view=self.g.viewport()
        pt=QPoint(30,30)
        QApplication.sendEvent(view,QContextMenuEvent(QContextMenuEvent.Reason.Mouse,pt,view.mapToGlobal(pt)))
        self.clip.assert_called_with('B\nr1c1')

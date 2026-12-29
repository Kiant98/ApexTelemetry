"""Exercise dropdowns on real Qt widgets with no live game or workspace."""
import os
import unittest
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt,QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import i18n
from industry_view import IndustryPanel,OUTPUT,BUILDS
from metric_menu import MetricMenu,Browser
from metric_groups import calendar,country,detail,series_groups
from probe import FIELDS


class MenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.addCleanup(i18n.use,i18n.LANG)
        self.addCleanup(self.app.sendPostedEvents,None,QEvent.Type.DeferredDelete)
        i18n.use('zh')

    def panel(self,mode):
        panel=IndustryPanel(SimpleNamespace(browse=lambda:None),[mode])
        panel.draw=lambda:None
        self.addCleanup(panel.deleteLater)
        return panel

    def open(self,box):
        popup=Browser(box)
        box.panel=popup
        popup.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        popup.launch()
        popup.resize(440,500)
        self.app.processEvents()
        self.addCleanup(box.hidePopup)
        return popup

    def test_coverage_and_paths(self):
        for mode,keys in [('生产线',OUTPUT),('建筑汇总',BUILDS)]:
            panel=self.panel(mode)
            for box in (panel.compare,panel.curve):
                b=self.open(box)
                self.assertEqual(len(b.leaves),box.count())
                self.assertEqual(len(set(b.values)),box.count())
                for i,k in enumerate(b.values):
                    if k not in ('plants',''):self.assertTrue(box.path_for(i),k)
                if box==panel.compare:box.hidePopup()
            box=panel.curve
            for key in keys:
                path=box.path_for(box.findData(key))
                self.assertEqual(len(path),2)
                self.assertEqual(box.path_for(box.findData('rate:'+key)),path)
                self.assertEqual(box.panel.nodes[path].text(1),'2')
            self.assertFalse(any(node.isExpanded() for node in box.panel.nodes.values()))
            box.hidePopup()

    def test_mouse_and_live_curve(self):
        p=self.panel('生产线')
        p.samples=[('1936.01.01',{'OUT_ARTILLERY':10}),('1936.01.04',{'OUT_ARTILLERY':19})]
        box=p.curve
        b=self.open(box)
        def click(item):
            b.tree.scrollToItem(item)
            self.app.processEvents()
            rect=b.tree.visualItemRect(item)
            self.assertTrue(rect.isValid())
            QTest.mouseClick(b.tree.viewport(),Qt.MouseButton.LeftButton,pos=rect.center())
        click(b.nodes['陆军装备',])
        group=b.nodes['陆军装备','火炮']
        click(group)
        self.assertTrue(group.isExpanded())
        self.assertEqual(box.currentData(),'rate:OUT_INFANTRY')
        click(group.child(0))
        self.assertEqual(box.currentData(),'rate:OUT_ARTILLERY')
        self.assertEqual(p.chart_series()[0][1],{'1936.01.04':3})
        self.assertIn('陆军装备',box.toolTip())
        b=self.open(box)
        b.fold.click()
        self.assertTrue(b.selected.parent().isExpanded())
        b.fold.click()
        self.assertFalse(any(n.isExpanded() for n in b.nodes.values()))
        b.search.setText('火炮 累计')
        QTest.keyClick(b.search,Qt.Key.Key_Return)
        self.assertEqual(box.currentData(),'OUT_ARTILLERY')
        self.assertEqual(p.chart_series()[0][1]['1936.01.04'],19)

    def test_search_counts_keyboard_and_cancel(self):
        i18n.use('en')
        p=self.panel('生产线')
        b=self.open(p.curve)
        b.search.setText('fighter daily')
        air=b.nodes['空军装备',]
        self.assertEqual(air.text(0),'Air equipment')
        self.assertEqual(air.text(1),'2')
        self.assertTrue(air.isExpanded())
        self.assertTrue(b.nodes['海军装备',].isHidden())
        b.search.setText('impossible key')
        QTest.keyClick(b.search,Qt.Key.Key_Return)
        self.assertIsNone(b.tree.currentItem())
        QTest.keyClick(b.search,Qt.Key.Key_Escape)
        self.assertIsNone(p.curve.panel)
        self.assertEqual(p.curve.currentData(),'rate:OUT_INFANTRY')
        b=self.open(p.curve)
        b.search.setText('total_equipment_produced_naval_bomber daily')
        QTest.keyClick(b.search,Qt.Key.Key_Down)
        QTest.keyClick(b.tree,Qt.Key.Key_Return)
        self.assertEqual(p.curve.currentData(),'rate:OUT_NAVAL_BOMBER')
        b=self.open(p.compare)
        b.search.setText('MOD_PRODUCTION_FACTORY_MAX')
        QTest.keyClick(b.search,Qt.Key.Key_Return)
        self.assertEqual(p.compare.currentData(),'MOD_PRODUCTION_FACTORY_MAX_EFFICIENCY_FACTOR')

    def test_dynamic_options(self):
        box=MetricMenu([('AAA','First'),('ABB','Second')],group=country)
        box.setEditable(True)
        b=self.open(box)
        b.search.setText('abb')
        box.insertItem(0,'New','NEW')
        QTest.keyClick(b.search,Qt.Key.Key_Return)
        self.assertEqual(box.currentData(),'ABB')
        self.assertEqual(box.currentText(),'Second')
        dates=MetricMenu([(0,'1936.02.20 / A'),(1,'1936.03.02 / B')],group=calendar)
        self.assertEqual(dates.path_for(0),('1936','1936.02'))
        series=MetricMenu(enumerate(['A · 1','B · 2']),group=series_groups(['A · 1','B · 2']))
        self.assertEqual(series.path_for(0),('A',))
        self.assertEqual(series.path_for(1),('B',))
        self.assertEqual(detail('日产IC'),('产出与进度',))
        basic=MetricMenu((k,v[1]) for k,v in FIELDS.items())
        b=self.open(basic)
        b.search.setText('OUT_NAVAL_BOMBER')
        self.assertEqual(b.tree.currentItem().parent().text(0),'空军装备')

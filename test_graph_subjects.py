"""Country grouping, provenance and labels on actual Qt chart widgets."""
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QWidget
from graphs import Plot
from contrast import Compare,CountryTree,YES,NO


class SubjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_extrema_and_snapshot(self):
        p=Plot()
        p.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        p.resize(840,420);p.show()
        self.addCleanup(p.deleteLater)
        self.addCleanup(p.close)
        pts=[('1936.01.01',5),('1936.01.02',-4),('1936.01.03',15)]
        p.setdata([('Quantity',pts)],context=('db',1,'AAA'))
        p.snapshot()
        self.assertEqual({m[2] for m in p.annotations},{-4,15})
        self.assertIn('AAA',p.hits[0][2])
        p.expand_chart()
        dlg=p.snapshots[0]
        self.assertIn('AAA',dlg.windowTitle())
        self.assertIn('Quantity',dlg.windowTitle())
        self.assertFalse(dlg.isModal())
        p.showMinimized();self.app.processEvents()
        self.assertTrue(dlg.isVisible())
        self.assertFalse(dlg.isMinimized())
        p.showNormal()
        p.axes={'ymax':10};p.snapshot()
        self.assertEqual({m[2] for m in p.annotations},{-4,5})
        p.setdata([('B',pts[:1])],subject='BBB');p.snapshot()
        self.assertEqual(len(p.annotations),1)
        self.assertIn('AAA',dlg.findChild(Plot).hits[0][2])
        dlg.reject()
        self.assertFalse(p.snapshots)
        p.markers.click();p.snapshot()
        self.assertFalse(p.annotations)

    def test_filtered_groups(self):
        tree=CountryTree(['AAA','BBB','CCC'],{},dict(AAA='A',BBB='B',CCC='B'),
                         dict(AAA=dict(faction='F'),BBB=dict(faction='F')),None)
        self.addCleanup(tree.deleteLater)
        tree.filter('BBB')
        tree.branches['B'].setCheckState(0,NO)
        self.assertEqual(tree.selected_tags,{'AAA','CCC'})
        tree.rebuild('faction')
        tree.filter('')
        self.assertEqual(tree.branches['F'].checkState(0),Qt.CheckState.PartiallyChecked)
        tree.branches['F'].setCheckState(0,YES)
        self.assertEqual(tree.selected_tags,{'AAA','BBB','CCC'})

    def test_coalition(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/'battle.db'
            w=QWidget();w.opts=SimpleNamespace(db=db)
            w.world=dict(run=1,rows=[dict(tag=t,sample=dict(name='Test '+t)) for t in ('AAA','BBB','CCC')])
            c=sqlite3.connect(db)
            c.execute('create table records(run,kind,tag,stamp,data)')
            for day in range(1,4):
                for tag in ['AAA','BBB','CCC']:
                    if tag=='CCC' and day==1:continue
                    enemies=(['BBB','CCC'] if day>1 else ['BBB']) if tag=='AAA' else ['AAA']
                    d=dict(WAR=1,enemies=enemies)
                    if tag!='CCC' or day!=3:d['DIV']=day*2
                    c.execute('insert into records values(1,"sample",?,?,?)',(tag,f'1940.01.0{day}.01',json.dumps(d)))
            c.commit();c.close()
            dlg=Compare(w,1,[],['DIV'],seed=('AAA','BBB','1940.01.01.01'))
            dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            self.addCleanup(w.deleteLater)
            self.addCleanup(dlg.close)
            dlg.show();self.assertTrue(dlg.worker.wait(3000));self.app.processEvents()
            plot=dlg.plot
            name,pts=next(pair for pair in plot.data if 'BBB' in pair[0])
            self.assertIn('Test BBB',name)
            self.assertIn('CCC',pts[1][-1])
            self.assertNotIn('CCC',pts[0][-1])
            self.assertNotIn('CCC',pts[2][-1])
            self.assertIn('/ 100',pts[1][-1])
            self.assertIn('8 ',pts[1][-1])
            self.assertIn('1940.01.02',pts[1][-1])

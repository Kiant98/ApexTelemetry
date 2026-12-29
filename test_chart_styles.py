"""Native chart style controls, rendering and per-series persistence."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt,QTimer,QPointF
from PySide6.QtGui import QColor,QPolygonF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QWidget
from chart_styles import StyleEditor,line_path,style_for,paint_series
from graphs import Plot
from workspaces import Library

class ChartStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        host=self.host=QWidget()
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.resize(760,375)
        host.lib=Library(self.root/'data'/'app.sqlite3',self.root)
        self.series=[('A · Base',[('1936.01.01',3),('1936.01.02',9),('1936.01.03',4)]),
                     ('B · Mod',[('1936.01.01',2),('1936.01.02',4),('1936.01.03',7)])]
        self.plot=Plot('experiment')
        self.plot.setParent(host)
        self.plot.resize(host.size())
        self.plot.setdata(self.series)
        host.show()
        self.app.processEvents()
        self.addCleanup(host.deleteLater)
        self.addCleanup(host.close)

    def edit(self,operation,shortcut=False):
        errors=[]
        def run():
            d=self.app.activeModalWidget()
            try:
                self.assertIsInstance(d,StyleEditor)
                operation(d)
            except Exception as exc:errors.append(exc)
            finally:
                if d and d.isVisible():d.reject()
        QTimer.singleShot(10,run)
        if shortcut:QTest.keyClick(self.plot,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
        else:self.plot.style_button.click()
        if errors:raise errors[0]
        self.assertIsNone(self.plot.preview_styles)

    def test_persistence_and_reorder(self):
        p=self.plot
        original=p.snapshot().toImage()
        def configure(d):
            with patch('chart_styles.QColorDialog.getColor',return_value=QColor('#cd237a')):
                d.color_button.click()
            for field,value in (('shape','smooth'),('pen','dot'),('marker','square')):
                d.fields[field].setCurrentIndex(d.fields[field].findData(value))
            d.fields['width'].setValue(4.5)
            d.fields['opacity'].setValue(73)
            d.fields['fill'].setValue(15)
            self.assertFalse(d.preview.grab().isNull())
            self.assertNotEqual(original,p.snapshot().toImage())
            d.accept()
        self.edit(configure,shortcut=True)
        first,second=p.series_styles()
        self.assertEqual((first['color'],first['shape'],first['width'],first['marker']),('#cd237a','smooth',4.5,'square'))
        self.assertEqual((second['color'],second['pen']),(None,'dash'))
        self.assertNotEqual(original,p.snapshot().toImage())
        self.assertEqual(len(p.hits),6)
        self.host.lib=Library(self.root/'data'/'app.sqlite3',self.root)
        p.setdata(self.series[::-1])
        self.assertEqual(p.series_styles(),[second,first])
        other=Plot('another-page');other.setParent(self.host);other.setdata(self.series)
        self.assertIsNone(other.series_styles()[0]['color'])
        self.assertEqual(self.series[0][1][1],('1936.01.02',9))

    def test_cancel_copy_reset_and_write_error(self):
        p=self.plot
        initial=p.series_styles()
        def all_series(d):
            d.edit('color','#ea5731');d.fields['width'].setValue(7)
            d.apply_all.click()
            self.assertTrue(all(s['color']=='#ea5731' and s['width']==7 for s in p.series_styles()))
        self.edit(all_series)
        self.assertEqual(p.series_styles(),initial)
        self.assertNotIn('chart_styles',self.host.lib.cfg)
        with patch.object(self.host.lib,'store',side_effect=OSError('test')),patch('chart_styles.QMessageBox.warning') as warning:
            self.edit(lambda d:(all_series(d),d.accept()))
            warning.assert_called_once()
        self.assertNotIn('chart_styles',self.host.lib.cfg)
        self.edit(lambda d:(all_series(d),d.accept()))
        self.edit(lambda d:(d.reset_current(),d.accept()))
        self.assertEqual(p.series_styles()[0],initial[0])
        self.assertEqual(p.series_styles()[1]['width'],7)
        self.edit(lambda d:(d.reset_current(),d.copy_all(),d.accept()))
        self.assertEqual(p.series_styles(),initial)
        self.assertNotIn('chart_styles',json.loads(self.host.lib.config.read_text(encoding='utf-8-sig')))

    def test_expanded_styles_and_export(self):
        p=self.plot
        p.save_styles({p.style_keys[0]:dict(width=3,color='#123456')})
        seen=[]
        def edit_large():
            d=p.snapshots[-1]
            self.assertFalse(d.isModal())
            try:
                view=d.findChild(Plot)
                seen.append(view.series_styles()[0]['color'])
                view.save_styles({view.style_keys[0]:dict(width=6,color='#008866',shape='smooth')})
                seen.append(not view.snapshot().isNull())
            finally:d.reject()
        p.expand_chart()
        edit_large()
        self.assertEqual(seen,['#123456',True])
        self.assertEqual(p.series_styles()[0]['width'],6)
        dest=self.root/'curve.png'
        self.assertTrue(p.snapshot().save(str(dest),'PNG'))
        self.assertTrue(dest.is_file())

    def test_gaps_and_styles(self):
        p=self.plot
        data=self.series[0][1]
        p.setdata([('A',[data[0],(data[1][0],None),data[2]])],comparison={data[0][0]:'first'})
        for shape in ('smooth','step','line','points'):
            p.save_styles({p.style_keys[0]:dict(shape=shape,fill=40,marker='triangle')})
            with patch('graphs.paint_series',wraps=paint_series) as draw:
                self.assertFalse(p.snapshot().isNull())
                self.assertEqual([len(call.args[1]) for call in draw.call_args_list],[1,1])
            self.assertEqual(len(p.hits),2)
        for kind in ('scatter','bar','band','area','numeric'):
            pts=[(i,y,d) for i,(d,y) in enumerate(data)] if kind in ('scatter','numeric') else data
            p.setdata([('A',pts)],kind)
            self.edit(lambda d:(d.edit('color','#95ef8c'),d.accept()))
            self.assertFalse(p.snapshot().isNull())
            self.assertEqual(len(p.hits),3)
        p.setdata([])
        self.assertFalse(p.style_button.isEnabled())

    def test_smoothing_and_bad_preferences(self):
        pts=QPolygonF([QPointF(0,0),QPointF(1,50),QPointF(2,51),QPointF(10,32),QPointF(10,28)])
        path=line_path(pts,'smooth')
        for i in range(501):
            pt=path.pointAtPercent(i/500)
            self.assertTrue(-1e-7<=pt.y()<=51.00001)
            if 1<pt.x()<2:self.assertTrue(50<=pt.y()<=51)
        invalid=dict(shape='?',width=-1,pen=[],color='invalid',opacity=999)
        self.assertEqual(style_for('line','A',1,invalid),style_for('line','A',1,{}))

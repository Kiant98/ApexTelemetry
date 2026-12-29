"""K-line calculations and native chart interaction on synthetic game data."""
import os
import unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QSpinBox
from analysis_core import ordinal
from graphs import Plot,game_day
from candles import aggregate,period


def rows(pairs):
    return [(ordinal(t),value,t) for t,value in pairs]


class CandleValues(unittest.TestCase):
    def test_sort_missing_negative_and_same_day(self):
        data=rows([('1936.01.05',-3),('1936.01.01.19',-20),('1936.01.01.08',-11),
                   ('1936.01.02',0),('1936.01.03',None),('1936.02.01',float('nan')),('1936.03.09',4)])
        first,last=aggregate(data,'month')
        self.assertEqual((first.open,first.high,first.low,first.close,first.count,first.change),(-11,0,-20,-3,4,8))
        self.assertEqual((last.count,last.open,last.close),(1,4,4))
        self.assertEqual(aggregate(data,'day')[0].close,-20)
        self.assertEqual(aggregate(data,'quarter')[0].count,5)
        self.assertEqual(aggregate(data,'month',(ordinal('1936.01.02'),ordinal('1936.01.04')))[0].open,0)

    def test_game_calendar(self):
        for date,kind,start,end in [('1936.02.01','month','1936.02.01','1936.02.28'),
                                   ('1936.12.31','week','1936.12.31','1937.01.06'),
                                   ('1937.01.01','week','1936.12.31','1937.01.06'),
                                   ('1936.05.08','quarter','1936.04.01','1936.06.30'),
                                   ('1936.12.31','year','1936.01.01','1936.12.31')]:
            a,b,_=period(ordinal(date),kind)
            self.assertEqual((game_day(a),game_day(b)),(start,end))

    def test_ma_gaps(self):
        start=ordinal('1936.01.01')
        data=[(start+i,i,game_day(start+i)) for i in range(28) if i!=20]
        bars=aggregate(data,'day')
        self.assertEqual(bars[19].averages,(17,14.5,9.5))
        self.assertEqual(bars[20].averages,(None,None,None))
        self.assertEqual(bars[24].averages,(23,None,None))


class CandleWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        p=self.p=Plot()
        p.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        p.resize(870,380)
        self.start=ordinal('1936.01.01')
        self.a=('A',[(game_day(self.start+i*7),i-8) for i in range(45)])
        self.b=('B',[('1936.01.01',0),('1936.01.18',-21),('1936.02.03',10)])
        p.setdata([self.a,self.b]);p.show()
        self.addCleanup(p.deleteLater)
        self.addCleanup(p.close)
        QTest.keyClick(p,Qt.Key.Key_K,Qt.KeyboardModifier.ControlModifier)
        self.app.processEvents()
        self.d=p.candle_window
        self.assertTrue(self.d.isVisible())
        self.addCleanup(self.d.close)

    def test_select_cut_live_refresh(self):
        d=self.d
        self.assertEqual(d.period.currentData(),'month')
        self.assertEqual(d.table.rowCount(),11)
        d.series.setCurrentIndex(1)
        self.assertEqual(d.table.rowCount(),2)
        self.assertEqual(d.plot.candles.bars[0].close,-21)
        self.assertTrue(d.plot.candles.report())
        d.cut('1936.01.04','1936.01.05')
        self.assertEqual(d.table.rowCount(),1)
        self.assertEqual(d.plot.candles.bars[0].count,2)
        d.reset.click()
        self.p.setdata([('B',self.b[1]+[('1936.03.30',-34)]),self.a])
        QTest.qWait(185)
        self.assertEqual(d.series.currentIndex(),0)
        self.assertEqual(d.table.rowCount(),3)
        self.assertEqual(d.plot.candles.bars[-1].close,-34)
        self.assertEqual(d.table.item(0,4).text(),'-34')
        self.p.setdata([('B',[('1936.01.01',2,999)])],'band')
        d.sync()
        self.assertEqual(d.plot.candles.bars[0].low,2)
        self.p.setdata([self.a],monthly=True)
        d.sync()
        self.assertFalse(d.period.model().item(1).isEnabled())

    def test_render_styles_zoom_and_expansion(self):
        d=self.d;p=d.plot
        d.lines[10].setChecked(True)
        self.assertEqual(p.candles.averages,(5,10))
        p.axes={'ydiv':1000}
        self.assertFalse(p.snapshot().isNull())
        self.assertEqual(len(p.hits),11)
        self.assertLess(p.bounds[2],-.008)
        p.zoom_at(2);self.assertGreater(p.zoom,1)
        p.reset_zoom()
        seen=[]
        def inspect():
            dialog=p.snapshots[-1]
            self.assertFalse(dialog.isModal())
            try:
                view=dialog.findChild(Plot)
                seen.append(len(view.candles.bars))
                seen.append(not view.snapshot().isNull())
            finally:dialog.reject()
        p.expand_chart()
        inspect()
        self.assertEqual(seen,[11,True])
        def style():
            dialog=self.app.activeModalWidget()
            dialog.findChild(QSpinBox).setValue(75)
            dialog.accept()
        QTimer.singleShot(20,style)
        p.style_button.click()
        self.assertEqual(self.p.local_styles['candlesticks']['width'],75)
        self.assertEqual(p.candles.style['width'],75)

    def test_unsupported_and_close(self):
        d=self.d;p=self.p
        for kind in ('scatter','numeric','bar'):
            pts=[('A',1)] if kind=='bar' else [(1,2,'1936.01.01')]
            p.setdata([('x',pts)],kind);d.sync()
            self.assertFalse(p.candle_button.isEnabled())
            self.assertEqual(d.table.rowCount(),0)
        p.setdata([]);d.sync()
        self.assertIsNone(d.plot.candles)
        d.close()
        self.assertIsNone(p.candle_window)

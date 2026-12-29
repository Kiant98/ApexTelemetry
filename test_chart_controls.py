"""Exercise chart input with real Qt events and synthetic observations."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPoint,QPointF,QTimer,Qt
from PySide6.QtGui import QWheelEvent,QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from graphs import Plot,game_day
from analysis_core import ordinal

CTRL=Qt.KeyboardModifier.ControlModifier
NONE=Qt.KeyboardModifier.NoModifier
LEFT=Qt.MouseButton.LeftButton
RIGHT=Qt.MouseButton.RightButton

class ChartControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        plot=self.plot=Plot()
        plot.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        plot.resize(850,365)
        self.start=ordinal('1936.01.01')
        self.data=[('A',[(game_day(self.start+i),i) for i in range(101)])]
        plot.setdata(self.data)
        plot.show()
        self.addCleanup(plot.deleteLater)
        self.addCleanup(plot.close)
        self.render()

    def render(self):
        self.app.processEvents()
        self.assertFalse(self.plot.snapshot().isNull())

    def wheel(self,amount=120,mods=CTRL,fx=.5,fy=.5,pixels=0):
        p=self.plot;box=p.area
        pos=QPointF(box.left()+fx*box.width(),box.top()+fy*box.height())
        event=QWheelEvent(pos,p.mapToGlobal(pos),QPoint(0,pixels),QPoint(0,amount),
                          Qt.MouseButton.NoButton,mods,Qt.ScrollPhase.ScrollUpdate,False)
        self.app.sendEvent(p,event)
        self.render()
        return event.isAccepted()

    def test_pointer_zoom_reset_and_plain_scrolling(self):
        p=self.plot;old=p.bounds
        self.assertFalse(self.wheel(mods=NONE))
        self.assertEqual(p.zoom,1)
        self.assertTrue(self.wheel(fx=.25,fy=.75))
        self.assertEqual(p.zoom_button.text(),'125%')
        self.assertEqual(p.bounds,(self.start+5,self.start+85,5,85))
        self.assertEqual(len(p.hits),81)
        self.wheel(-120,fx=.25,fy=.75)
        self.assertEqual(p.bounds,old)
        self.assertTrue(self.wheel(0,pixels=80))
        p.zoom_button.click();self.render()
        self.assertEqual(p.bounds,old)
        p.setdata([])
        self.assertFalse(self.wheel())

    def test_axes_refresh_and_keyboard(self):
        p=self.plot
        p.axes=dict(xmin='1936.01.11',xmax='1936.04.01',ymin=-100,ymax=100,ydiv=2)
        p.setdata(self.data);self.render()
        old=p.bounds
        QTest.keyClick(p,Qt.Key.Key_Equal,CTRL)
        QTest.keyClick(p,Qt.Key.Key_Plus,CTRL|Qt.KeyboardModifier.ShiftModifier)
        QTest.keyClick(p,Qt.Key.Key_Minus,CTRL)
        self.assertAlmostEqual(p.zoom,1.25)
        p.setdata(self.data);self.render()
        self.assertAlmostEqual(p.zoom,1.25)
        x,y=p.origin
        QTest.keyClick(p,Qt.Key.Key_Right)
        self.assertGreater(p.origin[0],x)
        self.assertEqual(p.origin[1],y)
        with patch.object(p,'copy_chart') as copy:
            QTest.keyClick(p,Qt.Key.Key_C,CTRL)
            copy.assert_called_once()
        QTest.keyClick(p,Qt.Key.Key_0,CTRL);self.render()
        self.assertEqual(p.bounds,old)
        self.assertEqual(p.axes['ydiv'],2)
        self.wheel()
        p.setdata([('B',self.data[0][1])]);self.render()
        self.assertEqual(p.zoom,1)

    def test_panning_and_date_selection(self):
        p=self.plot;intervals=[]
        p.interval.connect(lambda a,b:intervals.append((a,b)))
        self.wheel()
        start=p.area.center().toPoint()
        end=start+QPoint(35,-20)
        before=p.origin
        QTest.mousePress(p,RIGHT,NONE,start)
        event=QMouseEvent(QMouseEvent.Type.MouseMove,QPointF(end),QPointF(p.mapToGlobal(end)),
                          Qt.MouseButton.NoButton,RIGHT,NONE)
        self.app.sendEvent(p,event)
        QTest.mouseRelease(p,RIGHT,NONE,end);self.render()
        self.assertFalse(intervals)
        self.assertLess(p.origin[0],before[0])
        self.assertGreater(p.origin[1],before[1])
        a,b=p.bounds[:2]
        QTest.mousePress(p,LEFT,NONE,p.area.topLeft().toPoint())
        QTest.mouseRelease(p,LEFT,NONE,p.area.topRight().toPoint())
        self.assertEqual(intervals,[(game_day(a),game_day(b))])

    def test_expanded_snapshot_is_independent(self):
        p=self.plot
        self.wheel()
        seen=[]
        def inspect():
            dlg=p.snapshots[-1]
            self.assertFalse(dlg.isModal())
            try:
                view=dlg.findChild(Plot)
                seen.append((view.expanded,view.zoom,len(view.data)))
                view.reset_zoom()
            finally:dlg.reject()
        QTest.keyClick(p,Qt.Key.Key_Return,CTRL)
        inspect()
        self.assertEqual(seen,[(True,1.25,1)])
        self.assertEqual(p.zoom,1.25)

    def test_all_styles_and_limits(self):
        p=self.plot
        for kind in ('line','area','band','step','bar','numeric','scatter'):
            with self.subTest(kind=kind):
                pts=self.data[0][1]
                if kind in ('numeric','scatter'):pts=[(y,y-50,d) for d,y in pts]
                if kind=='band':pts=[(d,y,5) for d,y in pts]
                p.setdata([('A',pts)],kind);self.render()
                self.assertEqual(len(p.hits),len(pts))
                before=p.bounds
                self.wheel(120*30)
                a,b,lo,hi=p.bounds
                self.assertGreater(b,a);self.assertGreater(hi,lo)
                self.assertGreaterEqual(a,before[0]);self.assertLessEqual(b,before[1])
                self.assertEqual(p.zoom,64)
                self.wheel(-120*32)
                self.assertEqual(p.bounds,before)

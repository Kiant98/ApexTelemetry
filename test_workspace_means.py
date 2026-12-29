"""Run weights, date alignment and baseline handling in experiment comparisons."""
from unittest import TestCase

from analysis_core import workspace_means


class WorkspaceMeans(TestCase):
    def setUp(self):
        self.runs=[
            ('Base',1,[('01',10,None),('02',20,8),('03',30,6)]),
            ('Base',2,[('01',100,4)]),
            ('Mod',1,[('01',50,-10),('02',40,10)]),
            ('Mod',2,[('01',30,0),('02',20,0)]),
        ]

    def test_equal_run_weights(self):
        base,mod=workspace_means(self.runs,'A')
        self.assertEqual((base['mean'],base['n'],base['sd']),(60,2,40))
        self.assertEqual((mod['mean'],mod['reference'],mod['difference']),(35,60,-25))
        self.assertAlmostEqual(mod['relative'],-100*25/60)
        self.assertEqual(workspace_means(self.runs,'A',baseline='Mod')[0]['difference'],25)

    def test_alignment_separate_for_each_metric(self):
        aligned=workspace_means(self.runs,'A',common=True)
        self.assertEqual([r['mean'] for r in aligned],[55,40])
        self.assertEqual([r['n'] for r in workspace_means(self.runs,'B',common=True)],[0,0])
        self.assertEqual([r['mean'] for r in workspace_means(self.runs,'B')],[5.5,0])

    def test_daily_missing_is_not_zero(self):
        data=workspace_means(self.runs,'A','daily',baseline='Mod')
        self.assertEqual(len(data),6)
        self.assertEqual([r.get('mean') for r in data],[55,40,20,30,30,None])
        self.assertEqual([r['n'] for r in data],[2,2,1,2,1,0])
        self.assertIsNone(data[-2]['difference'])
        self.assertIsNone(data[-2]['relative'])

    def test_zero_and_negative_baselines(self):
        records=[('Zero',1,[('01',0,0)]),('Loss',1,[('01',-4,0)])]
        zero=workspace_means(records,'A')
        self.assertIsNone(zero[1]['relative'])
        self.assertEqual(zero[1]['difference'],-4)
        self.assertEqual(workspace_means(records,'A',baseline='Loss')[0]['relative'],100)

    def test_final_and_change(self):
        self.assertEqual([r['mean'] for r in workspace_means(self.runs,'A','final')],[65,30])
        change=workspace_means(self.runs,'A','change')
        self.assertEqual([(r['n'],r['mean']) for r in change],[(1,20),(2,-10)])
        self.assertEqual(workspace_means(self.runs,'A','change',common=True)[0]['n'],0)

    def test_missing_run_and_single_workspace(self):
        single=self.runs[:2]+[('Base',3,[])]
        row,=workspace_means(single,'A')
        self.assertEqual((row['mean'],row['runs'],row['n']),(60,3,2))
        self.assertEqual(workspace_means(single,'A',common=True)[0]['n'],0)
        self.assertEqual(workspace_means([],'A'),[])

    def test_monthly_run_weights_and_shared_months(self):
        runs=[('Base',1,[('1936.01.01',0,1),('1936.01.02',20,3),('1936.02.01',40,None)]),
              ('Base',2,[('1936.01.21',90,None)]),('Mod',1,[('1936.01.05',75,4)])]
        a,b=workspace_means(runs,'A','monthly',common=True)
        self.assertEqual((a['date'],a['mean'],a['sd'],a['n']),('1936.01',50,40,2))
        self.assertEqual((b['difference'],b['relative']),(25,50))
        self.assertFalse(any(r['n'] for r in workspace_means(runs,'B','monthly',common=True)))
        self.assertFalse(any(r['n'] for r in workspace_means(runs,'A','daily',common=True)))
        self.assertEqual([r.get('mean') for r in workspace_means(runs,'A','monthly')],[50,75,40,None])


class MeanCurveUI(TestCase):
    def test_comparison_tabs_and_exports(self):
        import contextlib,csv,json,os,sqlite3,tempfile
        from pathlib import Path
        from unittest.mock import patch
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication,QWidget
        from experiments import Experiment
        from workspaces import Library
        import i18n
        app=QApplication.instance() or QApplication([])
        self.addCleanup(i18n.use,i18n.LANG)
        i18n.use('zh')
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        parent=QWidget();parent.tag=''
        lib=parent.lib=Library(root/'data'/'apex.sqlite3',root)
        lib.create('Mod')
        for i,space in enumerate(lib.list()):
            with contextlib.closing(sqlite3.connect(lib.root/space/'遥测.sqlite3')) as c,c:
                for run in (1,2):
                    c.execute("INSERT INTO runs(id,started,reason) VALUES(?,'','')",(run,))
                    for month,value in [(9,10),(10,0),(11,20)]:
                        data=json.dumps(dict(DIV=value*run+i*5,INF=-run-i))
                        c.execute("INSERT INTO records(run,stamp,tag,kind,data) VALUES(?,?,'GER','sample',?)",
                                  (run,f'1936.{month:02}.01',data))
        dlg=Experiment(parent)
        self.addCleanup(parent.deleteLater)
        self.addCleanup(dlg.reject)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dlg.space.setCurrentIndex(0)
        dlg.mode.setCurrentIndex(dlg.mode.findData('means'))
        dlg.show();app.processEvents()
        self.assertTrue(dlg.task.wait(5000))
        app.processEvents()
        graph=dlg.chart
        self.assertEqual((dlg.mean_result['method'],graph.kind),('daily','line'))
        self.assertEqual(graph.colors,[0,1,0,1])
        self.assertEqual([rows[0][1] for _,rows in graph.data],[15,20,-1.5,-2.5])
        self.assertIn('Mod    20',graph.comparison['1936.09.01'])
        self.assertIn('2/2 局',graph.comparison['1936.09.01'])
        dlg.focus_metric.setCurrentIndex(dlg.focus_metric.findData('A'))
        dlg.plot_value.setCurrentIndex(dlg.plot_value.findData('relative'))
        self.assertEqual(graph.breaks,{0:{1},1:{1}})
        self.assertEqual(len(graph.data[1][1]),2)
        self.assertFalse(graph.snapshot().isNull())
        dlg.frequency.setCurrentIndex(dlg.frequency.findData('monthly'))
        dlg.common.setChecked(True)
        dlg.plot_value.setCurrentIndex(0)
        self.assertTrue(graph.monthly)
        self.assertEqual(dlg.mean_table.rowCount(),6)
        self.assertFalse(graph.snapshot().isNull())
        self.assertEqual(len(graph.hits),6)
        with patch('experiments.choose_table',return_value=str(root/'out.csv')):
            dlg.export('csv')
        with (root/'out.csv').open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        self.assertEqual({r['游戏月份'] for r in rows},{'1936.09','1936.10','1936.11'})
        with patch('experiments.QFileDialog.getSaveFileName',return_value=(str(root/'out.json'),'')):
            dlg.export('json')
        saved=json.loads((root/'out.json').read_text(encoding='utf-8-sig'))['workspace_means']
        self.assertEqual((saved['method'],saved['metrics'],len(saved['rows'])),('monthly',['A'],6))
        dlg.mean_view.setCurrentIndex(1)
        self.assertEqual((graph.kind,dlg.mean_result['method'],dlg.mean_table.rowCount()),('bar','period',2))
        self.assertFalse(graph.comparison)
        dlg.mean_view.setCurrentIndex(0)
        self.assertTrue(graph.monthly)
        dlg.focus_metric.setCurrentIndex(dlg.focus_metric.findData('B'))
        self.assertEqual([rows[0][1] for _,rows in graph.data],[-1.5,-2.5])

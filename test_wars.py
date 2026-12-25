import unittest,tempfile,contextlib,zipfile,csv,io
from types import SimpleNamespace
from pathlib import Path
from workspaces import Library,Recorder
from local_api import query
from wartime import export_full,periods
from multidata import collect,paired
from probe import make_probe,CATEGORIES,FIELDS
from catalog import PRODUCTION

class WarTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        opts=SimpleNamespace();lib=Library(self.base/'data/db.sqlite3',self.base)
        lib.cfg['paths'].update(logs=str(self.base),saves=str(self.base));lib.apply(opts)
        self.rec=Recorder(opts);self.addCleanup(self.rec.close);self.rec.start();self.db=opts.db
        self.log=self.base/'game.log';self.c=self.rec.c
    def append(self,items):
        with self.log.open('a',encoding='utf8') as f:
            for d,item in items:f.write(f'[1938.01.{d:02}.01]: AXT1 {item} |END\n')
        self.rec.poll()
    def test_warlog(self):
        self.append([(1,'S TAG=GER WAR=0 DIV=20'),(2,'W TAG=GER ACTION=DECLARE TO=POL'),
            (2,'W TAG=GER ACTION=JOIN TO=POL'),(2,'E TAG=GER TO=POL'),(2,'S TAG=GER WAR=1 FOES=1 DIV=21 LOSS=5 MIL=40'),
            (2,'D TAG=GER TO=POL conquer=10'),(3,'S TAG=GER WAR=1 DIV=23 LOSS=6 MIL=41'),
            (3,'W TAG=POL ACTION=CAPITULATE TO=GER'),(4,'W TAG=GER ACTION=CONFERENCE'),(4,'S TAG=GER WAR=0 DIV=27')])
        self.assertEqual(query(self.c,'series',dict(tag='GER',metrics='DIV,MIL,LOSS',wartime=1),{})['items'][1]['values']['DIV'],23)
        wars=query(self.c,'wars',{'tag':'GER'},{})
        self.assertEqual(len(wars['events']),4)
        r=wars['periods'][0]
        self.assertEqual((r['n'],r['change'],r['mil_change'],r['loss_change']),(2,2,1,1))
        self.assertEqual(r['peace'],'1938.01.04.01')
        self.append([(5,'E TAG=GER TO=FRA'),(5,'S TAG=GER WAR=1 FOES=1 DIV=50')])
        self.assertEqual(periods(self.c,1)[0]['enemies'],['FRA'])
        dest=self.base/'report.zip';export_full(self.c,1,r,dest)
        with zipfile.ZipFile(dest) as z:
            self.assertEqual(len(list(csv.reader(io.StringIO(z.read('战时国家快照.csv').decode('utf-8-sig'))))),3)
            self.assertEqual(len(z.read('事件明细.jsonl').splitlines()),3)
            self.assertIn('POL',z.read('战时外交.csv').decode('utf-8-sig'))
    def test_multi(self):
        self.append([(1,'S TAG=GER WAR=1 DIV=30 INF=10 MIL=2'),(2,'S TAG=GER WAR=1 DIV=40 INF=5 MIL=6')])
        self.rec.finish();self.rec.start();self.append([(1,'S TAG=GER WAR=1 DIV=32 INF=6 MIL=4'),(2,'S TAG=GER WAR=0 DIV=40')])
        data=collect([('原版',self.db,[1,2])],'sample','GER',['DIV','MIL','INF'],only_war=True)
        self.assertEqual(data[0][1],dict(DIV=31,MIL=3,INF=8))
        self.assertEqual(data[1][2]['DIV'],1)
        self.assertAlmostEqual(paired(data,'DIV','INF')[1],-1)
        self.assertEqual(paired(data,'DIV','MP'),(0,None))
    def test_catalog(self):
        self.assertEqual(len(CATEGORIES),len(FIELDS))
        self.assertTrue(all(len(path)==3 for path in CATEGORIES.values()))
        self.assertIn('on_war_relation_added',make_probe())
        self.assertIn('modifier@industrial_capacity_factory',make_probe())
        self.assertIn('total_equipment_produced_infantry',make_probe())
        self.assertGreater(len(PRODUCTION),30)

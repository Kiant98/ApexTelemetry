from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json,zipfile,shutil,csv,io
from collector import dashboard
from workspaces import Library,Recorder
from local_api import query
from analysis_core import daily,result,date_key,correlation
from reports import bundle
from test_telemetry import lines
from test_workspaces import sample

class TestAnalysis(TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.lib=Library(self.root/'data/apex.sqlite3',self.root)
        self.lib.cfg['paths'].update(logs=str(self.root/'logs'),saves=str(self.root/'saves'))
        self.opt=SimpleNamespace();self.lib.apply(self.opt)
        self.opt.logs.mkdir();self.opt.saves.mkdir()
        self.rec=Recorder(self.opt);self.addCleanup(self.rec.close);self.c=self.rec.c
        self.rec.start('基准')
    def test_new_tags(self):
        log=self.opt.logs/'game.log'
        log.write_text(''.join(lines()),encoding='utf8');self.rec.poll()
        with log.open('a',encoding='utf8') as f:f.write(''.join(lines('D09','1937.01.02.01')))
        self.rec.poll()
        rows=dashboard(self.c,1)['rows']
        self.assertEqual({r['tag'] for r in rows},{'GER','D09'})
        self.assertEqual(rows[0]['sample']['INFRA'],1)
        self.assertEqual(rows[0]['sample']['MT_NEED'],1)
        self.assertEqual(rows[0]['sample']['MP_AV'],1)
    def test_daily_and_reports(self):
        with self.c:
            for date,x,y in [('01.01',0,30),('01.12',2,1),('02.12',4,2),('03.12',10,None)]:
                self.c.execute("INSERT INTO records(run,stamp,kind,code,tag,data) VALUES(1,?,'sample','probe','GER',?)",('1936.01.'+date,json.dumps(dict(DIV=x,INF=y))))
        pts=daily(self.c,1,'GER','DIV','INF')
        self.assertEqual([p[1] for p in pts],[2,4,10])
        self.assertEqual(correlation(pts),1)
        self.assertEqual(len(daily(self.c,1,'GER','DIV','INF',end='1936.01.01')),1)
        self.assertEqual(query(self.c,'compare',dict(tag='GER',other='INF'),{})['details'][0]['change'],8)
        self.assertRaises(ValueError,date_key,'1936.02.29')
        self.assertRaises(ValueError,date_key,'1940.02.29')
        stats=result([('A',1,pts),('B',2,[]),('A',2,[('1936.01.02',2,1)])])
        self.assertEqual(stats['groups'][0]['mean'],6)
        self.assertEqual(stats['groups'][1]['n'],0)
        self.assertEqual(stats['days'][1]['sd'],1)
        dest=self.root/'report.zip'
        bundle(dest,[('A',self.lib.db,[1])],dict(source='sample',start='',end=''))
        with zipfile.ZipFile(dest) as z:
            self.assertEqual(len(z.namelist()),8)
            self.assertIn('GER',z.read(z.namelist()[0]).decode('utf8'))
    def test_save_only(self):
        source=self.opt.saves/'autosave.hoi4';source.write_bytes(sample())
        from workspaces import signature
        self.rec.archive(source,signature(source))
        self.assertEqual(query(self.c,'country',{'tag':'GER'}, {})['country']['sample']['DIV'],41)
        self.assertEqual(daily(self.c,1,'SOV','SAVE_MIL',source='save')[0][1],4)
        dest=self.root/'report.zip'
        bundle(dest,[('A',self.lib.db,[1])],dict(source='save',start='',end=''))
        with zipfile.ZipFile(dest) as z:self.assertIn('SOV',z.read(z.namelist()[0]).decode('utf8'))
    def test_v12_layout(self):
        self.rec.finish();self.rec.close()
        legacy=self.root/'old/data/workspaces/ws-abc123-原版'
        legacy.mkdir(parents=True)
        shutil.copy2(self.lib.db,legacy/'telemetry.sqlite3')
        (legacy/'workspace.json').write_text('{"name":"旧版"}',encoding='utf8')
        (legacy/'run-01/saves').mkdir(parents=True)
        (legacy/'run-01/saves/a.hoi4').write_bytes(sample())
        for _ in range(2):
            v=Library(self.root/'old/data/apex.sqlite3',self.root)
            self.assertEqual(len(v.list()),1)
            self.assertEqual(v.root,self.root/'old/工作区')
            self.assertEqual((v.path/'第 01 局/自动存档/a.hoi4').read_bytes(),sample())
            self.assertTrue((legacy/'run-01/saves/a.hoi4').exists())

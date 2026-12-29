"""Workspace and archive regression tests. No user directories are written."""
import os,sqlite3,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace
from local_api import query
from workspaces import Library,Recorder,Full,record_paths,read,next_run_number
from collector import dashboard
from save_reader import analyze,compare,cached
from test_telemetry import lines

def sample(campaign='one',date='1936.1.1',n=41):
    return f"""HOI4txt
date="{date}"
campaign_id="{campaign}"
player=GER
countries={{ GER={{ num_divisions={n} current_focus="X" }} SOV={{ num_ships=5 }} }}
states={{ 1={{ owner=GER controller=SOV buildings={{ arms_factory={{ level=4 }} }} }} }}
""".encode()

class ArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.lib=Library(self.root/'db.sqlite3',self.root)
        self.opts=SimpleNamespace()
        self.lib.cfg['paths']['saves']=str(self.root/'saves')
        self.lib.cfg['paths']['logs']=str(self.root/'logs')
        self.lib.apply(self.opts)
        self.opts.logs.mkdir();self.opts.saves.mkdir()
        self.source=self.opts.saves/'autosave.hoi4'
        self.log=self.opts.logs/'game.log'
        self.open()
    def open(self):
        self.rec=Recorder(self.opts)
        self.addCleanup(self.rec.close)
    def write(self,data):
        self.source.write_bytes(data)
        os.utime(self.source,(1300000000+self.seq,1300000000+self.seq))
        self.seq+=1
    seq=0
    def test_rename_and_reuse(self):
        ident=self.lib.space
        folder=self.lib.path
        first=self.rec.start('original note',name='initial name')
        self.write(sample())
        self.rec.capture(force=True)
        self.rec.capture(force=True)
        before={p:p.read_bytes() for p in record_paths(folder)}
        self.assertTrue(before)
        self.lib.rename(ident,'  Baseline / A  ')
        self.lib.rename(ident,' Run 甲 ',first)
        self.assertEqual(self.rec.active,first)
        self.assertEqual(self.lib.path,folder)
        self.assertEqual(self.lib.meta['name'],'Baseline / A')
        row=query(self.rec.c,'runs',{}, {})['items'][0]
        self.assertEqual((row['id'],row['name'],row['reason']),(first,'Run 甲','original note'))
        self.rec.finish()
        self.rec.close()
        lib=Library(self.lib.legacy,self.root)
        self.assertEqual(lib.meta['name'],'Baseline / A')
        self.open()
        self.assertEqual(dashboard(self.rec.c,0)['runs'][0]['name'],'Run 甲')
        self.assertEqual({p:p.read_bytes() for p in record_paths(folder)},before)
        self.assertEqual(read(folder/'第 01 局'/'对局信息.json')['note'],'original note')
        self.rec.start('second');self.rec.finish()
        self.lib.rename(ident,None,first)
        self.assertEqual(dashboard(self.rec.c,0)['runs'][1]['name'],'')
        self.lib.rename(ident,'renamed',first)
        self.assertEqual(dashboard(self.rec.c,0)['run'],2)
        self.rec.close()
        self.lib.remove(ident,first)
        self.open()
        self.assertEqual(self.rec.start('third'),first)
        self.assertEqual(dashboard(self.rec.c,0)['runs'][0]['name'],'')

    def test_reject_invalid_names(self):
        ident=self.lib.space
        self.rec.start(name='initial')
        self.rec.finish()
        self.lib.create('Control')
        with self.assertRaises(ValueError):self.lib.rename(ident,'stale')
        self.lib.select(ident)
        for name in (' ','a'*65,'CONTROL','line\nbreak'):
            with self.assertRaises(ValueError):self.lib.rename(ident,name)
        for name,run in [(' ',1),('a'*101,1),('x',True),('x',7)]:
            with self.assertRaises(ValueError):self.lib.rename(ident,name,run)
        self.assertEqual(dashboard(self.rec.c,0)['runs'][0]['name'],'initial')
        self.assertEqual(self.lib.meta['name'],'原版基线')

    def test_delete(self):
        first=self.lib.space
        self.rec.start('first')
        with self.assertRaises(ValueError):self.lib.remove(first,1)
        with self.assertRaises(ValueError):self.lib.remove(first)
        self.write(sample());self.rec.capture(True)
        self.log.write_text(''.join(lines()),encoding='utf8');self.rec.finish()
        self.rec.start('second');self.rec.finish()
        self.rec.close()
        with self.assertRaises(ValueError):self.lib.remove('../other',1)
        self.lib.remove(first,1)
        self.assertFalse((self.lib.path/'第 01 局').exists())
        self.assertTrue((self.lib.path/'第 02 局').exists())
        self.assertEqual(self.source.read_bytes(),sample())
        self.open()
        for table in ('records','latest','war_periods','archives','save_samples','forces','force_index'):
            self.assertEqual(self.rec.c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
        self.assertEqual(self.rec.count(),1)
        self.rec.close();self.lib.remove(first,2);self.open()
        self.assertEqual(self.rec.start('next'),1)
        self.rec.finish();self.rec.close()
        self.lib.create('test space')
        self.lib.remove(self.lib.space)
        self.assertEqual(first,self.lib.space)
        self.lib.remove(first)
        self.assertEqual(len(self.lib.list()),1)
        self.lib.apply(self.opts);self.open()
        self.assertEqual(self.rec.count(),0)
        self.assertTrue(self.source.is_file())
    def test_reuse_tail_after_legacy_deletion(self):
        for i in range(1,6):
            self.assertEqual(self.rec.start(str(i)),i)
            self.rec.finish()
        self.rec.close()
        for i in (4,5):self.lib.remove(self.lib.space,i)
        self.open()
        with self.rec.c:
            self.rec.c.execute("DELETE FROM state WHERE key='run_order'")
            self.rec.put('next_run',6)
        self.assertEqual(dashboard(self.rec.c,0)['run'],3)
        self.assertEqual(next_run_number(self.rec.c,self.lib.path),4)
        self.assertEqual(self.rec.start('new 4'),4)
        self.assertEqual(read(self.lib.path/'第 04 局'/'对局信息.json')['note'],'new 4')
        self.rec.finish()
        self.assertEqual(self.rec.start('new 5'),5)
        self.rec.finish()
        self.assertFalse((self.lib.path/'第 06 局').exists())

    def test_reuse_middle_and_follow_latest(self):
        for i in range(1,6):
            self.rec.start(str(i));self.rec.finish()
        keep=self.lib.path/'第 05 局'/'对局信息.json'
        original=keep.read_bytes()
        self.rec.close()
        for i in (2,4):self.lib.remove(self.lib.space,i)
        self.open()
        self.assertEqual(self.rec.start('new 2'),2)
        self.assertEqual(dashboard(self.rec.c,0)['run'],2)
        self.log.write_bytes(b'[[ Launching A ]]\n[[ Launching B ]]\n')
        self.rec.poll()
        self.assertEqual(self.rec.active,4)
        self.rec.finish()
        with self.rec.c:self.rec.c.execute("UPDATE runs SET started='2026-01-01T00:00:00'")
        self.rec.close();self.open()
        self.assertEqual(dashboard(self.rec.c,0)['run'],4)
        self.assertEqual(query(self.rec.c,'status',{}, {})['run'],4)
        self.assertEqual([r['id'] for r in query(self.rec.c,'runs',{}, {})['items']],[4,2,5,3,1])
        self.assertEqual(keep.read_bytes(),original)
        self.rec.close();self.lib.remove(self.lib.space,4);self.open()
        self.assertEqual(dashboard(self.rec.c,0)['run'],2)

    def test_orphan_directory_never_overwritten(self):
        root=self.lib.path/'第 01 局'
        root.mkdir();(root/'marker').write_bytes(b'private')
        self.assertEqual(next_run_number(self.rec.c,self.lib.path),2)
        self.assertEqual(self.rec.start(),2)
        self.rec.finish()
        self.assertEqual((root/'marker').read_bytes(),b'private')

    def test_delete_rollback(self):
        self.rec.start();self.rec.finish()
        self.rec.c.execute("CREATE TRIGGER fail BEFORE DELETE ON runs BEGIN SELECT RAISE(ABORT,'test'); END")
        self.rec.close()
        with self.assertRaises(sqlite3.IntegrityError):self.lib.remove(self.lib.space,1)
        self.assertTrue((self.lib.path/'第 01 局/对局信息.json').is_file())
        self.open();self.assertEqual(self.rec.count(),1)
    def test_resume_and_archive(self):
        self.write(sample('old'))
        self.rec.start('first')
        self.rec.capture(True)
        self.assertEqual(self.rec.saved,0)
        self.write(sample())
        self.rec.poll()
        self.assertEqual(self.rec.saved,0)
        self.rec.capture(True)
        self.assertEqual(self.rec.saved,1)
        self.rec.close();self.open()
        self.assertEqual(self.rec.active,1)
        self.write(sample())
        self.rec.capture(True)
        self.assertEqual(self.rec.saved,1)
        self.write(sample('two'))
        self.rec.capture(True)
        self.assertEqual(self.rec.active,2)
        self.assertEqual(self.source.read_bytes(),sample('two'))
        self.rec.finish()
        self.assertEqual(len(record_paths(self.lib.path)),2)
        self.assertEqual(read(self.lib.path/'第 01 局/对局信息.json')['saves'],1)
        state={'workspace':self.lib.space}
        files=query(self.rec.c,'saves',{'run':1},state)
        self.assertEqual(files['total'],1)
        args=dict(tag='GER',run=1,save_id=files['items'][0]['id'])
        data=query(self.rec.c,'save_country',args,state)
        self.assertEqual(data['country']['DIV'],41)
        self.assertEqual(data['country']['OWNED'],1)
        self.assertEqual(data['workspace'],self.lib.space)
        self.assertRaises(LookupError,query,self.rec.c,'save_country',dict(args,run=2),state)
        self.assertRaises(ValueError,query,self.rec.c,'save_country',dict(args,save_id='../'),state)
    def test_separate_launches_in_one_read(self):
        self.log.write_text(''.join(lines('USA')),encoding='utf8')
        self.rec.start()
        with self.log.open('a',encoding='utf8') as f:
            for tag in ('GER','SOV','ITA'):
                f.write('preamble\n[[ Launching a test ]]\n'+''.join(lines(tag)))
        self.rec.poll()
        self.assertEqual(self.rec.active,3)
        self.assertEqual([tuple(x) for x in self.rec.c.execute('SELECT DISTINCT run,tag FROM records ORDER BY run')],[(1,'GER'),(2,'SOV'),(3,'ITA')])
    def test_full_and_isolation(self):
        for i in range(1,21):
            self.assertEqual(self.rec.start(),i)
            if i<20:self.rec.finish()
        self.write(sample());self.rec.capture(True)
        self.write(sample('b'))
        self.assertRaises(Full,self.rec.capture,True)
        self.assertEqual(self.rec.active,0)
        self.assertEqual(self.rec.count(),20)
        self.assertRaises(Full,self.rec.start)
        self.assertRaises(sqlite3.IntegrityError,self.rec.worker.start,'overflow')
        original=self.lib.space
        self.rec.close()
        self.lib.create('对照 A','Apex','V2')
        self.lib.apply(self.opts);self.open()
        self.assertEqual(self.rec.count(),0)
        self.assertEqual(self.rec.start(),1)
        self.assertFalse(record_paths(self.lib.path))
        self.assertEqual(len(record_paths(self.lib.root/original)),1)
    def test_zip_text_and_stats(self):
        packed=self.root/'archive.zip'
        with zipfile.ZipFile(packed,'w') as z:z.writestr('gamestate',sample())
        first=analyze(packed);self.assertEqual(first['countries']['SOV']['MIL'],4)
        self.write(sample('one','1936.1.2',43))
        cache=self.root/'cache.json'
        second=cached(self.source,cache)
        self.write(sample('two','1936.1.3',49))
        third=cached(self.source,cache)
        rows=[dict(space='A',path=str(i),report=x) for i,x in enumerate([first,second,third])]
        self.assertEqual(compare(rows,'GER','DIV')[1],[('A',2,46,46,43,49,3)])
        self.assertEqual(compare(rows,'GER','DIV',False)[1][0][1],3)
        self.assertEqual(compare(rows,'SOV','DIV')[2],2)
        self.write(b'HOI4txt\ncountries={')
        self.assertRaises(ValueError,analyze,self.source)
    def test_no_auto_split(self):
        self.rec.start(continuous=False)
        for k in ('new','other'):
            self.write(sample(k));self.rec.capture(True)
        self.rec.finish()
        self.assertEqual(len(record_paths(self.lib.path)),2)
        self.assertEqual(self.rec.count(),1)
    def test_legacy_partition(self):
        from collector import Collector
        source=self.root/'previous'/'apex.sqlite3'
        prior=Collector(self.opts.logs,source)
        with prior.c:
            for i in range(21):prior.start(str(i))
        prior.close()
        library=Library(source,self.root)
        self.assertEqual(len(library.list()),2)
        self.assertEqual(sorted(len(list(p.glob('第 * 局'))) for p in library.root.iterdir()),[1,20])

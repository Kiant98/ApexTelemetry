"""Offline tests use temporary synthetic logs only. Run with py -m unittest."""
import csv,io,re,tempfile,unittest
from pathlib import Path
from app import export
from collector import Collector, dashboard, detail, parse
from probe import FIELDS, DIP, make_probe, install

def lines(tag='GER',date='1936.01.02.01',ai=True):
    for body in re.findall(r'log = "(AXT1 [^"]+)"',make_probe('SOV')):
        if body.startswith(('AXT1 E','AXT1 W')):continue
        if body.startswith('AXT1 D') and not ai: continue
        body=body.replace('[This.GetTag]',tag).replace('[This.GetName]','测试国').replace('[This.GetRulingIdeology]','democratic').replace('[This.GetFactionName]','测试阵营')
        overrides={'axt_ai':int(ai),'axt_want':45,'num_divisions':30,'fuel_ratio':0.1234,'ai_strategy_conquer@SOV':-120}
        body=re.sub(r'\[\?([^\]]+)\]',lambda m:str(overrides.get(m[1],1)),body)
        yield f'[12:34:56][1936.01.01.12]: [12:34:56][{date}]: {body}\n'

class TestTelemetry(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)
        self.game=self.path/'game.log'
        self.ai=self.path/'ai.log'
        self.db=self.path/'test.db'
        self.worker=Collector(self.path,self.db)
    def tearDown(self):
        self.worker.close();self.tmp.cleanup()
    def append(self,source,txt):
        with source.open('ab') as f: f.write(txt.encode('utf8'))
    def overview(self):
        return dashboard(self.worker.c,0)
    def test_snapshot(self):
        self.append(self.game,''.join(lines())+''.join(lines('D01',ai=False)))
        self.assertEqual(self.worker.poll(),3)
        w=self.overview()
        self.assertEqual(len(w['rows']),2)
        self.assertEqual(w['date'],'1936.01.02.01')
        bytag={r['tag']:r['sample'] for r in w['rows']}
        self.assertIsNone(bytag['D01']['WANT'])
        s=bytag['GER']
        self.assertTrue(all(k in s for k,(_,_,v) in FIELDS.items() if v))
        self.assertEqual((s['WANT'],s['name'],s['FUEL']),(45,'测试国',.1234))
        d=detail(self.worker.c,w['run'],'GER','DIV')
        self.assertEqual(d['history'],[['1936.01.02.01',30]])
        self.assertEqual(d['dip'][0]['conquer'],-120)
        self.assertTrue(set(DIP).issubset(d['dip'][0]))
        for kind,count in [('sample',2),('dip',1)]:
            stream=io.BytesIO()
            export(self.worker.c,w['run'],kind,'',stream)
            self.assertEqual(len(list(csv.DictReader(io.StringIO(stream.getvalue().decode('utf-8-sig'))))),count)
    def test_split_restart(self):
        data=list(lines())
        self.append(self.game,''.join(data[:3])+data[3][:80])
        self.assertEqual(self.worker.poll(),0)
        self.worker.close()
        self.worker=Collector(self.path,self.db)
        self.append(self.game,data[3][80:]+''.join(data[4:]))
        self.assertEqual(self.worker.poll(),2)
        self.assertEqual(self.worker.poll(),0)
        self.assertEqual(self.overview()['rows'][0]['sample']['STAB'],1)
    def test_rotation_and_rewind(self):
        self.append(self.game,''.join(lines(date='1942.05.01.01')))
        self.worker.poll()
        self.append(self.game,''.join(lines()))
        self.worker.poll()
        self.assertEqual(len(self.overview()['runs']),2)
        self.game.write_text(''.join(lines('FRA')),encoding='utf-8')
        self.worker.poll()
        w=self.overview()
        self.assertEqual(len(w['runs']),3)
        self.assertEqual(w['rows'][0]['tag'],'FRA')
    def test_legacy_and_build(self):
        prefix='[11:22:33][1942.10.01.01]: '
        self.append(self.game,prefix+'APEX_PHASE1_CAL TAG=GER INF=-1.25 DIV=42\n'+prefix+'APEX_PHASE1_FLAG_SET TAG=GER FLAG=fuel_crisis\n')
        self.append(self.ai,prefix+'GER ordered 0/1(60) arms_factory\n')
        self.assertEqual(self.worker.poll(),3)
        row=self.overview()['rows'][0]
        self.assertEqual(row['sample']['INF'],-1)
        self.assertEqual(row['sample']['raw_counts']['INF'],-1.25)
        self.assertEqual(row['flags'],['fuel_crisis'])
        self.assertEqual(row['build']['action'],'zero')
        self.append(self.game,prefix+'APEX_PHASE1_FLAG_CLEAR TAG=GER FLAG=fuel_crisis\n')
        self.worker.poll()
        self.assertFalse(self.overview()['rows'][0]['flags'])
        self.assertEqual(parse(prefix+'ITA Would have ordered 3 dockyard','ai')[-1]['action'],'proposal')
    def test_bad_packet(self):
        self.append(self.game,'[1936.01.01.01]: AXT1 S TAG=GER PART=1/1 DIV=0\n')
        self.worker.poll()
        self.assertEqual(self.overview()['runs'][0]['bad'],1)
    def test_generator(self):
        path=install(self.path/'mod','SOV ENG','weekly','weekly')
        text=path.read_text(encoding='utf8')
        self.assertEqual(text.count('{'),text.count('}'))
        self.assertEqual(text.count('on_weekly ='),1)
        self.assertNotIn('every_country',text)
        self.assertEqual(text.count('AXT1 D '),2)
        self.assertRaises(ValueError,make_probe,'invalid')
        self.assertTrue(max(map(len,text.splitlines()))<800)

if __name__=='__main__': unittest.main()

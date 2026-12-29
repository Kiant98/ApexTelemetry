"""AI tables and extended logs, using only small artificial fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from ai_intent import extract_ai
from ai_rules import parse,entries,collect
from collector import Collector,detail
from probe import DIP,make_probe


class IntentTests(unittest.TestCase):
    def test_ai_tables(self):
        def record(k,t,v):return ('$3100',[('$e1',k),('$b',t),('$308',v)])
        country=[('$2b47',[record(9,'armor',6),record(9,'garrison',0),record(8,11,25),
                             record(1,2,80),record(777,3,-7),('$3b9c',[(None,'path')])]),
                 ('$28e8',[('$2e43',[('BBB',[('$2dd9','attitude_friendly')])])])]
        tables={'陆军编制':[[],[['A',4,3,1,'','','',1],['B',1,2,0,'','','',2]]],
                '生产线':[[],[['G',4,8,12,1,42,'军用工厂','火炮',*([None]*7),'gun',16],
                             ['S',2,2,2,1,45,'海军船坞','海军',*([None]*7),'ship',17]]]}
        def add(k,h,r):
            rows=list(r)
            self.assertTrue(all(len(row)==len(h.split()) for row in rows))
            tables[k]=[h.split(),rows]
        extract_ai(country,'AAA',tables,{1:[('$37c7','armor')]},add,['AAA','BBB'])
        self.assertEqual(tables['部队目标'][1][0][2:5],[6,4,2])
        self.assertEqual(tables['部队目标'][1][1][2],0)
        self.assertIsNone(tables['部队目标'][1][2][2])
        self.assertEqual(tables['战略明细'][1][3][3],'BBB')
        self.assertEqual(tables['战略明细'][1][-1][-1],-7)
        self.assertEqual(tables['生产分配'][1][0][3:7],[4,8,4,100])
        self.assertEqual(tables['外交态度'][1][0][-1],'attitude_friendly')
        self.assertEqual(tables['海空需求'][1][0][-1],25)
        extract_ai([],'AAA',tables,{},add)
        self.assertFalse(tables['战略明细'][1])

    def test_rules_are_candidates(self):
        root=parse('group={available_for={AAA} role=armor design={upgrade_prio={base=4} target_template={regiments={armor=3} support={engineer=1}}}}')
        def read(tag):return list(entries(root,tag,'编制候选','file',str))
        self.assertEqual(read('BBB'),[])
        self.assertEqual(read('AAA')[0][2:5],['4','armor × 3','engineer × 1'])
        with TemporaryDirectory() as folder:
            path=Path(folder)/'common/ai_strategy'
            path.mkdir(parents=True)
            (path/'one.txt').write_text('a={enable={has_war=yes} ai_strategy={type=unit_ratio id=fighter value=20} ai_strategy={type=role_ratio id=armor value=-10}}')
            (path/'bad.txt').write_text('bad={')
            rows,errors=collect(folder,'AAA','生产规则',str)
            self.assertEqual([x[2] for x in rows],['20','-10'])
            self.assertIn('has_war',rows[1][-2])
            self.assertEqual(errors,['bad.txt'])

    def test_extended_probe_packets(self):
        self.assertEqual(len(DIP),27)
        self.assertIn('ai_attitude_hostile_weight@BBB',make_probe('BBB'))
        with TemporaryDirectory() as folder:
            base=Path(folder);log=base/'game.log'
            def write(line):
                with log.open('a',encoding='utf8') as f:f.write('[1936.01.02.01]: AXT1 '+line+' |END\n')
            worker=Collector(base,base/'db')
            write('X TAG=AAA TO=BBB A=-15 L=89')
            worker.poll();worker.close()
            worker=Collector(base,base/'db')
            try:
                write('D TAG=AAA TO=BBB conquer=13')
                write('X TAG=AAA TO=BBB A=-8')
                write('D TAG=AAA TO=CCC conquer=12')
                self.assertEqual(worker.poll(),2)
                run=worker.c.execute('select max(id) from runs').fetchone()[0]
                first,second=detail(worker.c,run,'AAA','DIV')['dip']
                self.assertEqual((first['consider_weak'],first['attitude_hostile_weight']),(-15,89))
                self.assertIsNone(second['consider_weak'])
            finally:worker.close()

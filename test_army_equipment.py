import json
import sqlite3
import unittest
from analysis_core import daily
from army_equipment import coverage,division_coverage,parse_needs,template_need
from formation_data import equipment_totals
from probe import balances
from save_reader import compare


class EquipmentTests(unittest.TestCase):
    def test_by_type_and_no_stockpile(self):
        shot=dict(INF_USED=150,INF_NEED=100,ART_USED=0,ART_NEED=25,ART=900)
        self.assertEqual(balances(shot)['ARMY_EQUIP_RATE'],.8)
        self.assertEqual(balances(dict(INF_USED=0,INF_NEED=100))['ARMY_EQUIP_RATE'],0)

    def test_missing_or_invalid(self):
        for shot in ({},{'INF_NEED':50},{'INF_USED':5},{'INF_NEED':0,'INF_USED':0},
                     {'INF_USED':-1,'INF_NEED':20},{'INF_USED':5,'INF_NEED':20,'ART_USED':10}):
            self.assertNotIn('ARMY_EQUIP_RATE',balances(shot))
        self.assertIsNone(coverage({},{}))
        self.assertIsNone(division_coverage({5:1},{},{'rifle':1}))

    def test_all_three_slots_and_generations(self):
        needs=dict(parse_needs('''sub_units={
          infantry={need={ rifle=100 }}
          engineer={need={ kit=25 }}
          battery={need={ gun=5 }} # test
        }'''))
        template=[('$2fa3',[('$2781',[])]),('$2f9c',[('engineer',[])]),('$41e7',[('battery',[])])]
        target=template_need(template,needs)
        self.assertEqual(target,{'rifle':100,'kit':25,'gun':5})
        self.assertEqual(division_coverage({1:75,2:40,3:4,4:50},
                         {1:'rifle_1',2:'rifle_2',3:'gun_3',4:'other_1'},target),(104,130))
        self.assertIsNone(template_need(template,{'infantry':{'rifle':100}}))

    def test_aggregate_by_requirement(self):
        rows=[dict(count=1,equipment_ready=10,equipment_need=10),
              dict(count=3,equipment_ready=0,equipment_need=90),dict(count=0)]
        self.assertEqual(equipment_totals(rows)['equipment_fill'],.1)
        self.assertIsNone(equipment_totals(rows+[dict(count=1)])['equipment_fill'])
        nations={str(i):dict(ARMY_EQUIP_RATE=r['equipment_ready']/r['equipment_need'],formation_summary=r)
                 for i,r in enumerate(rows[:2])}
        item=dict(space='Test',run=1,report=dict(countries=nations))
        self.assertEqual(compare([item],'*','ARMY_EQUIP_RATE')[0][0][1],.1)

    def test_historical_daily_without_migration(self):
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.execute('CREATE TABLE records(id INTEGER PRIMARY KEY,run,tag,kind,stamp,data)')
        for tag,n in [('A',0),('B',80)]:
            c.execute("INSERT INTO records(run,tag,kind,stamp,data) VALUES(1,?,'sample','1940.01.01',?)",
                      (tag,json.dumps(dict(INF_USED=n,INF_NEED=100))))
        k='ARMY_EQUIP_RATE'
        self.assertEqual(daily(c,1,'A',k,k),[('1940.01.01',0,0)])
        self.assertEqual(daily(c,1,'*TOTAL','INF_NEED',k),[('1940.01.01',200,.4)])
        self.assertNotIn(k,c.execute('SELECT data FROM records').fetchone()[0])

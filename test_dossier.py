import unittest,tempfile,sqlite3,json
from pathlib import Path
from collector import parse
from dossier import quantities,pct,read
from probe import balances
from event_probe import instrument
from graphs import tick,number
from contrast import compute,sides
from design_data import parse as definition

class DossierTests(unittest.TestCase):
    def test_signed(self):
        import struct
        amount,end=read(struct.pack('<Hq',13,-624),0)
        self.assertEqual(end,10)
        self.assertEqual(number(amount),'-0.000624')
        self.assertEqual(quantities([('$2f4e',[('$b',[('$b',23)]),('$1a1',amount)])])[23],-0.00624)
        self.assertEqual(balances(dict(INF=-1.015,INF_USED=20,INF_NEED=30))['INF_NET'],-11.015)
        self.assertNotIn('INF_NET',balances({'INF':0,'INF_NEED':1}))
        self.assertEqual(tick(13256,True),'13,256')
        self.assertEqual(pct(0,100),0);self.assertIsNone(pct(0,0))
    def test_choices(self):
        src='# example\ncountry_event = { id = demo.3 title = "hi # }" immediate = { foo = x } option = { name = demo.a country_event = { id = demo.2 } } option = { name = { text = foo } } }'
        text,n,o=instrument(src)
        self.assertEqual((n,o),(1,2));self.assertEqual(text.count('immediate ='),1)
        self.assertIn('OPTION=option_2',text);self.assertIn('ID=demo.3 OPTION=demo.a',text)
        self.assertNotIn('ID=demo.2',text)
        _,tag,k,key,d=parse('[1939.5.1.1] AXT1 EVENT TAG=GER ID=demo.3 OPTION=demo.a INDEX=1 |END','game')
        self.assertEqual((tag,k,key,d['option'],d['index']),('GER','event','demo.3','demo.a',1))
        self.assertIn('immediate =',instrument('news_event = { id = world.1 }')[0])
    def test_components(self):
        out={};definition('modules = { a = { add_stats = { naval_speed = 3 } multiply_stats = { air_attack = -0.1 } } }',out)
        self.assertEqual(out['a']['增加·航速'],3)
        self.assertEqual(out['a']['倍率修正·对空攻击'],-0.1)
    def test_sides_and_resets(self):
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'sample.db'
            c=sqlite3.connect(db);c.execute('create table records(run,kind,tag,stamp,data)')
            for day,loss in enumerate([2,5,1,6],1):
                for tag,foes in [('AAA',['BBB','CCC']),('BBB',['AAA']),('CCC',['AAA'])]:
                    c.execute('insert into records values(?,?,?,?,?)',(1,'sample',tag,'1940.01.0%d.01'%day,json.dumps(dict(enemies=foes,WAR=1,DIV=3,LOSS=loss))))
            c.commit();c.close()
            groups,first,end=sides(db,1,('AAA','BBB','1940.01.01.01'),[])
            rows,loss=compute(db,1,list(groups),['DIV'],'',end,'side',groups,first,True,False)
            self.assertEqual(loss['宣战方'],8)
            self.assertEqual(loss['被宣战方'],16)
            self.assertEqual(next(pts[0][1] for g,k,pts in rows if g=='被宣战方'),6)

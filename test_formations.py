import unittest,tempfile,struct,sqlite3
from pathlib import Path
from formation_data import *
from workspaces import create_schema,index_save,connect
from local_api import query
from save_reader import analyze
class TestFormation(unittest.TestCase):
    def test_refs_and_coverage(self):
        def ref(i):return struct.pack('<HHHIHHHIH',11,1,20,i,225,1,20,52,4)
        def string(key,v):return struct.pack('<HHHH',key,1,15,len(v))+v
        def people(n):return obj(0x308)+string(0x2a02,b'GER')+struct.pack('<HHHIH',0x308,1,12,n,4)
        def unit(i,n):return DIVISION+ref(40)+obj(0x3142)+ref(i)+ROSTER+people(n)+TARGET+people(1000)+b'\x04\0\x04\0'
        data=b''.join(obj(0x2f50)+obj(11)+ref(i)+string(0x1b,b'Infantry')+string(0x289a,b'GER') for i in [1,2])
        templates=catalogue(data,len(data))
        groups=extract(unit(1,1000)+unit(1,800)+unit(2,900),'GER',templates)
        self.assertEqual(len(groups),2)
        self.assertEqual([g['count'] for g in groups],[2,1])
        self.assertEqual(totals(groups)['fill'],.9)
        self.assertEqual(totals(groups)['full'],1)
        self.assertEqual(totals(groups)['shortage'],300)
        self.assertIsNone(extract(unit(1,500)[:-10],'GER',templates)[0]['fill'])
    def test_inventory(self):
        self.assertEqual(ratio(50,200),.25);self.assertIsNone(ratio(20,None))
        self.assertEqual(ratio(-1,100),-.01);self.assertIsNone(ratio(0,0))
    def test_comparison(self):
        def group(k):
            r=blank(k,'同名','GER');add(r,1,2);return finish(r)
        a=dict(aid=1,date='1940.01.01',campaign='abc',groups=[group('a')])
        b=dict(aid=2,date='1940.01.02',campaign='abc',groups=[group('b')])
        self.assertEqual([r['change'] for r in changes([a,b],1)['formations']],[1,-1])
        b['campaign']='other'
        self.assertIsNone(changes([a,b],1)['count_change'])
    def test_archive(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path);db=folder/'t.db';create_schema(db,folder)
            c=connect(db)
            try:
                c.execute('insert into runs(id) values(1)')
                for i in (1,2):
                    units='division={ division_template="Infantry" manpower=600 max_manpower=1000 } '*i
                    source=folder/'test.hoi4'
                    source.write_text('HOI4txt\ndate=1940.1.'+str(i)+'\ncountries={ GER={ units={ '+units+' } } }')
                    r=analyze(source)
                    c.execute("insert into archives(id,run,stamp,campaign) values(?,1,?,'abc')",(i,r['date']))
                    index_save(c,1,i,r)
                data=query(c,'formations',dict(tag='GER',limit=1),{})
                self.assertEqual(len(data['items']),1)
                self.assertEqual(data['items'][0]['count_change'],1)
                self.assertEqual(data['items'][0]['total']['fill'],.6)
            finally:c.close()

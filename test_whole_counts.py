"""Signed HOI4 counters are discrete at the observation level only."""
import json
from pathlib import Path
import tempfile
import unittest

from analysis_core import daily
from app import record_rows
from collector import Collector,dashboard,detail
from contrast import compute
from dossier import allocate_units
from industry_view import series
from local_api import query
from multidata import collect
from probe import count_sample,whole_count


class WholeCounts(unittest.TestCase):
    def test_signed_and_continuous(self):
        self.assertEqual([whole_count(v) for v in (None,0,1.49,1.5,-1.5,-1.49,-.25)],
                         [None,0,1,2,-2,-1,0])
        s=count_sample(dict(ART=-.27274,INF=12.5,INF_USED=2.6,INF_NEED=10,
                            MT=None,TRAINS=2.3,MP=1.23,STAB=.695,ARMY_RATIO=2.1),True)
        self.assertEqual((s['ART'],s['INF'],s['TRAINS'],s['MT']),(0,13,2,None))
        self.assertEqual(s['raw_counts']['ART'],-.27274)
        self.assertEqual(s['raw_counts']['INF_NET'],5.1)
        self.assertEqual(s['INF_NET'],6)
        self.assertNotIn('ART_NET',s)
        self.assertEqual((s['MP'],s['STAB'],s['ARMY_RATIO']),(1.23,.695,2.1))
        self.assertAlmostEqual(s['ARMY_EQUIP_RATE'],.26)

    def test_model_totals(self):
        rows=[{1:1.4,2:.1},{1:2.4,2:1.5},{1:3.4,2:.9}]
        allocate_units(rows)
        self.assertEqual([sum(q[mid] for q in rows) for mid in (1,2)],[7,3])
        self.assertTrue(all(type(x) is int for q in rows for x in q.values()))
        self.assertEqual([q[2] for q in rows],[0,2,1])

    def test_production_rates(self):
        pts=[('1940.01.01',dict(OUT_INFANTRY=1.5)),('1940.01.03',dict(OUT_INFANTRY=4.8))]
        self.assertEqual(list(series(pts,'OUT_INFANTRY').values()),[2,5])
        self.assertAlmostEqual(series(pts,'OUT_INFANTRY',True)['1940.01.03'],1.65)

    def test_all_readers_keep_original_samples(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            db=root/'test.db'
            (root/'game.log').write_text(
                '[1940.01.01.01]: AXT1 S TAG=AAA INF=-1.5 INF_USED=1.49 INF_NEED=6 |END\n'
                '[1940.01.01.01]: AXT1 S TAG=BBB INF=2.8 INF_USED=3 INF_NEED=4 |END\n')
            worker=Collector(root,db)
            try:
                worker.poll()
                c=worker.c
                row=c.execute("select data from records where tag='AAA'").fetchone()
                self.assertEqual(json.loads(row[0])['INF'],-1.5)
                # A precomputed fractional net is not the displayed balance.
                self.assertEqual(json.loads(row[0])['INF_NET'],-6.01)
                sample=next(r['sample'] for r in dashboard(c,1)['rows'] if r['tag']=='AAA')
                self.assertEqual(sample['INF_NET'],-7)
                self.assertEqual(sample['raw_counts']['INF_NET'],-6.01)
                self.assertEqual(detail(c,1,'AAA','INF_NET')['history'][0][1],-7)
                self.assertEqual(daily(c,1,'AAA','INF','INF_NET')[0][1:],(-2,-7))
                self.assertEqual(daily(c,1,'*AVG','INF','INF_NET')[0][1:],(.5,-2.5))
                result=query(c,'series',dict(tag='AAA',metrics='INF,INF_NET'),{})
                self.assertEqual(result['items'][0]['values'],{'INF':-2,'INF_NET':-7})
                self.assertEqual(query(c,'history',dict(tag='AAA',field='INF'),{})['items'][0]['value'],-2)
                rows=record_rows(c,1,'sample','AAA')
                self.assertEqual(dict(zip(next(rows),next(rows)))['INF_NET'],-7)
                tags=['AAA','BBB']
                curves,_=compute(db,1,tags,['INF'],'','','side',{t:'group' for t in tags},{},False,False)
                self.assertEqual(curves[0][2][0][1],1)
                self.assertEqual(collect([('W',db,[1])],'sample','AAA',['INF_NET'])[0][1]['INF_NET'],-7)
                self.assertEqual(c.execute("select data from records where tag='AAA'").fetchone()[0],row[0])
                # Historical logs can have every component but no saved net.
                with c:c.execute("update records set data=json_remove(data,'$.INF_NET')")
                self.assertEqual(detail(c,1,'AAA','INF_NET')['history'][0][1],-7)
            finally:worker.close()

"""Regression cases for branch totals, independent calendars and table exports."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from experiments import compare_stats
from service_data import aggregate, observations, army_type, air_type
from table_export import table_writer, MAIN


def snapshot(**rows):
    return {'tables':{name:[[],values] for name,values in rows.items()}}


class BranchTests(unittest.TestCase):
    def test_mixed_wing(self):
        data=snapshot(军种分类=[['air','战斗机','A',1,'a'],['air','战斗机','B',2,'b']],
                      联队机型=[[0,1,30],[0,2,70],[1,2,16]],生产线=[],
                      装备型号=[['','','','',9,1]])
        stats=aggregate(observations(data,'air').values(),'air')
        self.assertEqual((stats['涉及联队数'],stats['已部署'],stats['飞机总数']),(2,116,125))
        self.assertEqual(air_type('mothership_equipment_0'),'空天母舰')

    def test_navy_current_order_only(self):
        data=snapshot(军种分类=[['navy','潜艇','A',7,'ship_hull_submarine_1']],
                      舰船=[['A','潜艇','ship',10,12,7]],
                      生产线=[['A',n,99,4,1,7,'海军船坞','海军',None,None,p,8]
                            for n,p in [(3,0),(0,2),(0,0)]])
        stats=aggregate(observations(data,'navy').values(),'navy')
        self.assertEqual((stats['现役舰艇'],stats['在建项目'],stats['待开工']),(1,2,1))
        self.assertEqual(stats['建造进度%'],12.5)

    def test_army_weighting_and_common_equipment(self):
        data=snapshot(军种分类=[['army','步兵','A',1,''],['army','步兵','B',2,'']],
                      陆军编制=[['A',1,4,1,1],['B',1,6,2,2]],
                      陆军明细=[['A','1',25,50,1],['B','2',150,150,2]],
                      编制装备=[[1,33,'inf','rifle',8],[2,33,'inf','rifle',9]])
        stats=aggregate(observations(data,'army').values(),'army')
        self.assertEqual((stats['实装型号数'],stats['实装数量'],stats['人员满编率%']),(1,17,87.5))
        self.assertEqual(army_type(['infantry','medium_armor'],str),'装甲部队')

    def test_independent_b(self):
        stats=compare_stats([('WS',1,[('01',10,None),('02',None,0),('03',9,-2)]),
                             ('WS',2,[('02',None,6)])],'INF')
        self.assertEqual(stats['groups'][0]['n'],1)
        self.assertEqual(stats['B']['groups'][0]['n'],2)
        self.assertEqual(stats['B']['days'][0]['mean'],3)
        self.assertEqual(stats['B']['details'][0]['change'],-2)
        self.assertEqual(stats['B']['details'][0]['pairs'],1)


class ExportTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            for ext in ('csv','tsv','json','xlsx'):
                f=Path(folder)/('table.'+ext)
                with table_writer(f) as writer:
                    writer.writerow(['名称','A','A','型号'])
                    writer.writerow(['中,文\n表',-7,None,'=text'])
                if ext=='json':
                    self.assertEqual(json.loads(f.read_bytes()),[{'名称':'中,文\n表','A':-7,'A (2)':None,'型号':'=text'}])
                elif ext=='xlsx':
                    with ZipFile(f) as z:
                        sheet=ElementTree.fromstring(z.read('xl/worksheets/sheet1.xml'))
                        self.assertEqual(sheet.findtext(".//x:c[@r='B2']/x:v",namespaces={'x':MAIN}),'-7')
                        self.assertIsNone(sheet.find('.//{*}f'))
                        self.assertEqual(sheet.findtext(".//x:c[@r='D2']/x:is/x:t",namespaces={'x':MAIN}),'=text')
                else:
                    with f.open(encoding='utf-8-sig',newline='') as stream:
                        row=list(csv.reader(stream,delimiter=',' if ext=='csv' else '\t'))[1]
                        self.assertEqual(row,['中,文\n表','-7','',"'=text"])

    def test_error_keeps_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.xlsx'
            path.write_bytes(b'previous')
            with self.assertRaises(ValueError),table_writer(path) as writer:
                writer.writerow(['column'])
                writer.writerow(['a'*32768])
            self.assertEqual(path.read_bytes(),b'previous')
            self.assertEqual(list(Path(folder).iterdir()),[path])

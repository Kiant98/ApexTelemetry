"""End-to-end HTTP and stdio tests against a disposable database."""
import http.client, tempfile, unittest, json, sys, subprocess
from pathlib import Path
from contract import OPS, ROOT
from collector import Collector
from test_telemetry import lines
from local_api import API
from bridge import call

class TestAPI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.dir=Path(self.tmp.name)
        (self.dir/'game.log').write_text(''.join(lines())+''.join(lines('D01',ai=False)),encoding='utf-8')
        self.worker=Collector(self.dir,self.dir/'db.sqlite3')
        self.worker.poll()
        self.api=API(self.worker.db,lambda:{'collecting':True},0,self.dir/'api.key')
        self.api.start()
    def tearDown(self):
        self.api.stop();self.worker.close();self.tmp.cleanup()
    def req(self,name,args=None):
        return call(name,args or {},self.api.port,self.api.keyfile)
    def raw(self,path,method='GET',auth=True):
        conn=http.client.HTTPConnection('127.0.0.1',self.api.port,timeout=4)
        try:
            conn.request(method,path,headers={'Authorization':'Bearer '+self.api.server.key} if auth else {})
            resp=conn.getresponse()
            return resp.status,json.loads(resp.read())
        finally:conn.close()
    def test_contract(self):
        self.assertEqual(self.raw('/api/v1/countries',auth=False)[0],401)
        self.assertFalse(self.api.clients())
        self.assertEqual(self.raw('/api/v1/status','POST')[0],405)
        self.assertEqual(self.raw('/api/v1/country?tag=x')[0],400)
        self.assertEqual(self.raw('/api/v1/history?tag=GER&field=MISSING')[0],400)
        self.assertEqual(self.raw('/api/v1/changes?after=0&limit=201')[0],400)
        self.assertEqual(self.raw('/api/v1/country?tag=ITA')[0],404)
        self.assertEqual(self.raw('/api/v1/country?tag=ITA&tag=GER')[0],400)
        self.assertEqual(len(self.raw('/openapi.json')[1]['paths']),len(OPS))
    def test_data(self):
        self.assertEqual(self.req('compare',dict(tag='GER',field='DIV'))['details'][0]['final'],30)
        self.assertEqual(self.raw('/api/v1/compare?tag=GER&other=MISSING')[0],400)
        self.assertEqual(self.req('status')['latest_id'],3)
        self.assertEqual(self.req('runs')['items'][0]['id'],1)
        self.assertEqual(self.req('countries')['total'],2)
        self.assertTrue(self.req('fields')['fields']['FUEL']['ratio'])
        self.assertEqual(self.req('country',{'tag':'ger'})['country']['sample']['WANT'],45)
        self.assertEqual(self.req('history',{'tag':'GER'})['items'][0]['value'],30)
        self.assertEqual(self.req('diplomacy',{'tag':'GER','target':'SOV'})['items'][0]['conquer'],-120)
        self.assertEqual(self.req('events')['items'],[])
        page=self.req('changes',{'limit':1})
        self.assertTrue(page['has_more'])
        tail=self.req('changes',{'after':page['next_after']})
        self.assertEqual([x['id'] for x in tail['items']],[2,3])
        self.assertFalse(tail['has_more'])
    def test_multiple_clients(self):
        from bridge import Session
        from concurrent.futures import ThreadPoolExecutor
        clients=[Session(self.api.port,self.api.keyfile) for _ in range(3)]
        try:
            for s,name in zip(clients,['客户端','Tool B','Tool B']):s.start({'clientInfo':{'name':name}})
            with ThreadPoolExecutor(3) as pool:
                rows=list(pool.map(lambda s:call('countries',{},s.port,s.keyfile,s.headers),clients))
            self.assertTrue(all(r['total']==2 for r in rows))
            seen=self.api.clients()
            self.assertEqual(len({r['session'] for r in seen}),3)
            self.assertTrue(all(r['calls']==1 and r['op']=='countries' for r in seen))
            self.assertIn('客户端',[r['name'] for r in seen])
            clients[0].announce()
            self.assertEqual(self.api.clients()[0]['calls'],1)
        finally:
            for s in clients:s.close()
        self.assertFalse(self.api.clients())
        self.raw('/api/v1/status')
        self.assertEqual(self.api.clients()[0]['transport'],'HTTP')
        for row in self.api.server.clients.entries.values():row['seen']-=301
        self.assertFalse(self.api.clients())
    def test_stdio(self):
        reqs=[('initialize',{'protocolVersion':'2025-11-25'}),('notifications/initialized',{}),
              ('tools/list',{}),('tools/call',{'name':'apex_country','arguments':{'tag':'GER'}}),
              ('tools/call',{'name':'apex_changes','arguments':{'limit':1}})]
        data=''
        for i,(m,p) in enumerate(reqs):
            msg=dict(jsonrpc='2.0',method=m,params=p)
            if i!=1:msg['id']=i
            data+=json.dumps(msg)+'\n'
        exe=ROOT/'ApexTelemetryMCP.exe'
        cmd=[str(exe)] if exe.exists() else [sys.executable,str(ROOT/'bridge.py')]
        res=subprocess.run(cmd+['--port',str(self.api.port),'--key-file',str(self.api.keyfile)],input=data.encode(),capture_output=True,check=True,timeout=20)
        replies=[json.loads(line) for line in res.stdout.splitlines()]
        self.assertEqual([r['id'] for r in replies],[0,2,3,4])
        self.assertEqual(len(replies[1]['result']['tools']),len(OPS))
        self.assertEqual(json.loads(replies[2]['result']['content'][0]['text'])['country']['sample']['name'],'测试国')
        self.assertFalse(replies[3]['result']['isError'])

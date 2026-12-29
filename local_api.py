"""Versioned local API. Independent SQLite read transactions only."""
import contextlib, http.server, json, re, secrets, sqlite3, threading
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
import time,unicodedata
from collector import dashboard, unpack,has_archive,recent_runs,metric_sql
from contract import OPS, PORT, PREFIX, KEY, VERSION, openapi, api_marker
from probe import FIELDS,DIP,CATEGORIES,balances
from labels import NAMES

def reader(db):
    c=sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA query_only=ON')
    return c

def validate(op,args):
    _,props,required=OPS[op]
    if set(args)-set(props) or set(required)-set(args): raise ValueError('Unexpected or missing parameters')
    clean={}
    for k,v in args.items():
        rule=props[k]
        if rule['type']=='integer':
            if not re.fullmatch('[0-9]{1,19}',str(v)) or not rule['minimum']<=int(v)<=rule['maximum']: raise ValueError('Invalid '+k)
            clean[k]=int(v)
        else:
            if not isinstance(v,str) or not re.fullmatch(rule['pattern'],v): raise ValueError('Invalid '+k)
            clean[k]=v.upper()
    if clean.get('field','DIV') not in FIELDS: raise ValueError('Unknown field')
    return clean

def summary(r):
    s=r.get('sample',{})
    return {'tag':r['tag'],'name':s.get('name') or NAMES.get(r['tag']),'last':r['last'],'sample_time':s.get('time'),
            'source':s.get('code'),**{k:s.get(k) for k in ('AI','WAR','DIV','WANT','MIL_AV','FUEL')}}
def query(c,op,args,state):
    p=validate(op,args)
    run=p.get('run',0) or next(recent_runs(c,1),(0,))[0]
    limit=p.get('limit',30)
    tag=p.get('tag')
    result={'version':VERSION,'run':run}
    if 'workspace' in state:result['workspace']=state['workspace']
    if op=='status':
        return dict(result,**{k:v for k,v in state.items() if not k.startswith('_')},latest_id=c.execute('SELECT coalesce(max(id),0) FROM records').fetchone()[0])
    if op=='fields':
        from save_reader import METRICS
        return dict(result,fields={k:{'section':g,'category':CATEGORIES[k],'label':l,'variable':v,'legacy_only':g=='旧版校准','archive_only':g=='存档','ratio':l.endswith('%')} for k,(g,l,v) in FIELDS.items()},diplomacy=DIP,save_fields=METRICS)
    if op=='runs':
        return dict(result,items=[dict(r) for r in recent_runs(c,limit)])
    if op=='compare':
        from analysis_core import daily,result as summarize
        source='save' if p.get('archive') else 'sample'
        field=p.get('field','DIV');other=p.get('other','MIL')
        if other not in FIELDS:raise ValueError('Unknown other field')
        rows=[(state.get('workspace_name',''),r[0],daily(c,r[0],tag,field,other,source)) for r in c.execute('SELECT id FROM runs ORDER BY id')]
        stats=summarize(rows)
        return dict(result,tag=tag,source=source,field=field,other=other,groups=stats['groups'],details=stats['details'])
    if run and not c.execute('SELECT 1 FROM runs WHERE id=?',(run,)).fetchone(): raise LookupError('Unknown run')
    if op=='formations':
        from formation_data import frames,changes
        data=frames(c,run,tag,limit+1)
        return dict(result,tag=tag,items=[changes(data,i) for i in range(len(data)-1,max(-1,len(data)-1-limit),-1)])
    if op=='wars':
        from wartime import periods,events
        return dict(result,periods=periods(c,run,tag,limit),events=events(c,run,tag,limit))
    if op=='series':
        fields=list(dict.fromkeys(p['metrics'].split(',')))
        if any(k not in FIELDS for k in fields):raise ValueError('Unknown metric')
        clause=" AND json_extract(data,'$.WAR')=1" if p.get('wartime') else ''
        sql="""WITH obs AS (SELECT stamp,data,row_number() OVER(PARTITION BY substr(stamp,1,10) ORDER BY stamp DESC,id DESC) n
              FROM records WHERE run=? AND kind='sample' AND tag=?"""+clause+") SELECT stamp,data FROM obs WHERE n=1 ORDER BY stamp DESC LIMIT ?"
        items=[]
        for stamp,data in c.execute(sql,(run,tag,limit)):
            snapshot=json.loads(data)
            if 'ARMY_EQUIP_RATE' in fields:balances(snapshot)
            items.append(dict(time=stamp,values={k:snapshot.get(k) for k in fields}))
        return dict(result,tag=tag,items=items[::-1])
    if op in ('saves','save_country','dossier'):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='archives'").fetchone():
            if op=='saves':return dict(result,items=[],total=0)
            raise LookupError('No archive')
        if op=='saves':
            rows=c.execute('SELECT id,run,stamp,bytes,campaign,captured FROM archives WHERE run=? ORDER BY id DESC LIMIT ? OFFSET ?',
                           (run,limit,p.get('offset',0)))
            return dict(result,items=[dict(r) for r in rows],total=c.execute('SELECT count(*) FROM archives WHERE run=?',(run,)).fetchone()[0])
        sid=p.get('save_id')
        item=c.execute('SELECT id,file FROM archives WHERE run=? AND (? IS NULL OR id=?) ORDER BY id DESC LIMIT 1',(run,sid,sid)).fetchone()
        if not item or not re.fullmatch(r'[a-z0-9. 自动存档-]+\.hoi4',item[1]):raise LookupError('Unknown archive')
        root=Path(c.execute('PRAGMA database_list').fetchone()[2]).parent
        if op=='dossier':
            from dossier import extract
            src=root/f'第 {run:02} 局'/'自动存档'/item[1]
            if not src.is_file():raise LookupError('Missing archive')
            detail=extract(src,tag,state.get('_game',''))
            # Keep the six legacy v1 columns in place for existing MCP / HTTP readers.
            cols,rows=detail['tables']['生产线']
            front=['型号','分配工厂','机构','装备代码','型号ID']
            order=[cols.index(k) for k in front]+[i for i,k in enumerate(cols) if k not in front]
            headers=[cols[i] for i in order]
            headers.insert(2,'进度原值')
            output=[]
            for row in rows:
                values=[row[i] for i in order]
                speed=row[cols.index('日产IC')]
                values.insert(2,round(speed/10,6) if speed is not None else None)
                output.append(values)
            detail['tables']['生产线']=[headers,output]
            for key in ('陆军编制','陆军明细'):
                cols,items=detail['tables'][key]
                extra=('陆军师齐装率（估算）%','有效实装','估算应配')
                order=sorted(range(len(cols)),key=lambda i:cols[i] in extra)
                headers=['满编率%' if cols[i]=='人员满编率%' else cols[i] for i in order]
                detail['tables'][key]=[headers,[[row[i] for i in order] for row in items]]
            detail['tables']['建筑汇总'][0][1]='等级合计'
            return dict(result,save_id=item[0],**detail)
        report=root/f'第 {run:02} 局'/'存档报告'/(Path(item[1]).stem+'.json')
        try:d=json.loads(report.read_text(encoding='utf8'))
        except (OSError,ValueError):raise LookupError('Report unavailable or pending')
        if tag not in d['countries']:raise LookupError('No country in this save')
        return dict(result,save_id=item[0],tag=tag,country=d['countries'][tag],date=d.get('date'),
                    build=d.get('version'),mods=d.get('mods'),warnings=d.get('warnings'))
    if tag and not c.execute('SELECT 1 FROM records WHERE run=? AND tag=? LIMIT 1',(run,tag)).fetchone():
        if not has_archive(c) or not c.execute('SELECT 1 FROM save_samples WHERE run=? AND tag=? LIMIT 1',(run,tag)).fetchone():raise LookupError('Unknown country in this run')
    if op in ('countries','country'):
        world=dashboard(c,run)
        rows=world['rows']
        if op=='country':
            item=next((r for r in rows if r['tag']==tag),{'tag':tag,'flags':[]})
            sample=item.get('sample')
            return dict(result,country=item,sample_source=sample and sample['code'],sample_time=sample and sample['time'])
        offset=p.get('offset',0)
        rows.sort(key=lambda r:r['tag'])
        return dict(result,game_time=world['date'],total=len(rows),offset=offset,items=[summary(r) for r in rows[offset:offset+limit]])
    if op=='history':
        field=p.get('field','DIV')
        points=c.execute(f"""SELECT stamp,code,{metric_sql(c,field)} FROM records WHERE run=? AND tag=?
                    AND kind='sample' ORDER BY stamp DESC,id DESC LIMIT ?""",('$.'+field,run,tag,limit))
        return dict(result,tag=tag,field=field,items=[{'time':t,'source':s,'value':v} for t,s,v in points][::-1])
    if op=='diplomacy':
        data=c.execute("""SELECT r.* FROM latest l JOIN records r ON r.id=l.id WHERE l.run=? AND l.tag=?
        AND l.kind='dip' ORDER BY l.code""",(run,tag))
        return dict(result,tag=tag,items=[dict(unpack(r),target=r['code']) for r in data if 'target' not in p or p['target']==r['code']])
    sql='SELECT * FROM records WHERE run=?'
    vals=[run]
    if tag: sql+=' AND tag=?';vals.append(tag)
    if op=='events':
        sql+=" AND kind IN ('flag','build','law','war','event') ORDER BY stamp DESC,id DESC LIMIT ?"
        vals.append(limit)
    else:
        sql+=' AND id>? ORDER BY id LIMIT ?'
        vals.extend([p.get('after',0),limit+1])
    items=[dict(unpack(r),id=r['id']) for r in c.execute(sql,vals)]
    if op=='changes':
        result.update(has_more=len(items)>limit,next_after=items[min(len(items),limit)-1]['id'] if items else p.get('after',0))
    return dict(result,items=items[:limit])

class Clients:
    """Only authenticated activity, kept in memory and bounded per running API."""
    def __init__(self):
        self.lock=threading.Lock();self.entries={}
    def expire(self,now):
        for key,row in list(self.entries.items()):
            if now-row['seen']> (75 if row['transport']=='MCP' else 300):del self.entries[key]
    def touch(self,headers,operation):
        name=unquote(headers.get('X-Apex-Client','')[:720]) or headers.get('User-Agent','')[:80]
        name=''.join(ch for ch in name if not unicodedata.category(ch).startswith('C')).strip()[:64] or 'HTTP'
        sid=headers.get('X-Apex-Session','')
        if not re.fullmatch('[A-Za-z0-9_.-]{1,80}',sid):sid=''
        transport='MCP' if sid and headers.get('X-Apex-Protocol')=='MCP' else 'HTTP'
        key=(transport,name,sid)
        with self.lock:
            now=time.monotonic();self.expire(now)
            if operation=='disconnect':
                self.entries.pop(key,None);return
            if key not in self.entries and len(self.entries)>=128:
                del self.entries[min(self.entries,key=lambda k:self.entries[k]['seen'])]
            row=self.entries.setdefault(key,dict(name=name,transport=transport,session=sid[:8],calls=0,op=''))
            row.update(seen=now,when=time.strftime('%H:%M:%S'))
            if operation!='heartbeat':row.update(calls=row['calls']+1,op=operation)
    def snapshot(self):
        with self.lock:
            self.expire(time.monotonic())
            return sorted((dict(x) for x in self.entries.values()),key=lambda x:-x['seen'])

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def setup(self):
        super().setup()
        self.connection.settimeout(10)
    def send_json(self,code,payload):
        data=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(code)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        try: self.dispatch()
        except (ConnectionError,TimeoutError): pass
    def dispatch(self):
        port=self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'):
            return self.send_json(403,{'error':'Local access only'})
        if not secrets.compare_digest(self.headers.get('Authorization','').encode(),b'Bearer '+self.server.key.encode()):
            return self.send_json(401,{'error':'Bearer token required'})
        try:
            u=urlsplit(self.path)
            if u.path==PREFIX+'presence':
                self.server.clients.touch(self.headers,'disconnect' if self.headers.get('X-Apex-State')=='closed' else 'heartbeat')
                return self.send_json(200,{'ok':True})
            if u.path=='/openapi.json':
                self.server.clients.touch(self.headers,'openapi')
                return self.send_json(200,openapi(port))
            op=u.path.removeprefix(PREFIX)
            if not u.path.startswith(PREFIX) or op not in OPS: raise LookupError('Unknown operation')
            params=parse_qs(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=8)
            if any(len(v)!=1 for v in params.values()): raise ValueError('Duplicate parameter')
            with contextlib.closing(reader(self.server.db)) as c:
                c.execute('BEGIN')
                result=query(c,op,{k:v[0] for k,v in params.items()},self.server.status())
            self.server.clients.touch(self.headers,op)
            self.send_json(200,result)
        except LookupError as e: self.send_json(404,{'error':str(e)})
        except ValueError as e: self.send_json(400,{'error':str(e)})
        except sqlite3.Error: self.send_json(503,{'error':'Database unavailable'})
    def reject(self): self.send_json(405,{'error':'GET only'})
    do_POST=do_DELETE=do_PUT=do_PATCH=do_OPTIONS=reject

class API:
    def __init__(self,db,status,port=PORT,keyfile=KEY):
        self.db,self.status,self.port,self.keyfile=db,status,port,Path(keyfile)
        self.server=None
    def signal(self,online):
        # The adapter watches the file metadata, never a destination from disk.
        # Zero length means a deliberate stop. Missing means a legacy server.
        marker=api_marker(self.keyfile,self.port)
        temp=marker.with_suffix('.'+secrets.token_hex(8))
        try:
            with temp.open('xb') as f:
                if online:f.write(b'1')
            temp.replace(marker)
        except OSError:
            # Keep the ordinary heartbeat working if notifications are unavailable.
            with contextlib.suppress(OSError):temp.unlink()
            with contextlib.suppress(OSError):marker.unlink()
    def start(self):
        if self.server: return
        self.keyfile.parent.mkdir(parents=True,exist_ok=True)
        if not self.keyfile.exists():
            with self.keyfile.open('x',encoding='ascii') as f: f.write(secrets.token_urlsafe(32))
        key=self.keyfile.read_text(encoding='ascii').strip()
        if not re.fullmatch('[A-Za-z0-9_-]{32,100}',key): raise ValueError('令牌文件格式不正确')
        srv=http.server.ThreadingHTTPServer(('127.0.0.1',self.port),Handler)
        srv.db,srv.key,srv.status=self.db,key,self.status
        srv.clients=Clients()
        self.port=srv.server_port
        self.server=srv
        self.thread=threading.Thread(target=srv.serve_forever,args=(.12,),daemon=True)
        self.thread.start()
        self.signal(True)
    def clients(self):
        server=self.server
        return server.clients.snapshot() if server else []
    def stop(self):
        if self.server:
            self.signal(False)
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
            self.server=None

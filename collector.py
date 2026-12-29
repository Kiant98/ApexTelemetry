"""Incremental, read-only HOI4 log collector. State and offsets commit together."""
from pathlib import Path
import re, json, sqlite3, datetime, math
from probe import FIELDS, DIP, EXTRA_WIRE, balances, count_sample, COUNT_KEYS, NET_KEYS
from wartime import schema,track

DATE = re.compile(r'\[(\d{4})\.(\d{1,2})\.(\d{1,2})\.(\d{1,2})\]')
TAG = re.compile(r'\bTAG=([A-Z0-9]{3})\b')
KV = re.compile(r'\b([a-zA-Z_]+)=([^\s|]+)')
BUILD = re.compile(r'\]: ([A-Z0-9]{3}) (ordered|Would have ordered) (\d+)(?:/(\d+)\(\d+\))? (\w+)')
LAW = re.compile(r'\]: tag:([A-Z0-9]{3}) changed law for\s+(.+)')
APEX = re.compile(r'APEX_PHASE1_(FLAG_SET|FLAG_CLEAR|FLAG_REFRESH|CAL\w*)\b')
TYPES = ('sample','dip','flag','build','law','war','event','calibration')
def value(s):
    if s is None:return None
    try:
        x=float(s.replace(',',''))
        if math.isfinite(x):
            return int(x) if x.is_integer() else x
    except (ValueError,TypeError):
        pass
    return None

def parse(line,source):
    if source=='game':
        if 'AXT1 ' in line:
            content=line.split('AXT1 ',1)[1].strip()
            if not content.endswith('|END'): raise ValueError('快照尾标缺失')
            typ=content.split(' ',1)[0]
        elif 'APEX_PHASE1_' in line:
            m=APEX.search(line)
            if not m: return
            typ=m[1]
            content=line[m.end():]
        else: return
        m=TAG.search(content)
        if not m: raise ValueError('国家代码缺失')
        tag=m[1]
        head,*labels=content.split('|')
        pairs=dict(KV.findall(head))
        if typ in ('S','CAL'):
            kind='sample'
            key='probe' if typ=='S' else 'phase1'
            data={k:value(v) for k,v in pairs.items() if k in FIELDS}
            if not any(v is not None for v in data.values()): raise ValueError('无数字')
            if typ=='S':
                if 'PART' in pairs:
                    data['_part']=list(map(int,pairs['PART'].split('/')))
                if len(labels)>=4:
                    data.update(zip(('name','ideology','faction'),labels[:3]))
        elif typ=='EVENT':
            kind,key,data='event',pairs['ID'],dict(option=pairs.get('OPTION',''),index=value(pairs.get('INDEX')),action='选择' if pairs.get('OPTION') else '触发')
        elif typ=='E':
            kind,key,data='enemy',pairs.get('TO',''),{}
            if not re.fullmatch('[A-Z0-9]{3}',key):raise ValueError('敌方代码无效')
        elif typ=='W':
            from catalog import WAR_ACTIONS
            kind,key,data='war',pairs.get('ACTION',''),dict(target=pairs.get('TO',''))
            if key not in WAR_ACTIONS:raise ValueError('未知战争事件')
        elif typ in ('D','X'):
            kind='dip' if typ=='D' else 'dip_extra'
            key=pairs.get('TO','')
            if not re.fullmatch('[A-Z0-9]{3}',key): raise ValueError('目标代码无效')
            data=({k:value(pairs.get(k)) for k in DIP} if typ=='D' else
                  {k:value(pairs.get(short)) for short,k in EXTRA_WIRE.items()})
        elif typ.startswith('FLAG_'):
            kind,key,data='flag',pairs['FLAG'],{'action':typ[5:]}
        elif typ.startswith('CAL_'):
            kind,key,data='calibration',typ,dict(pairs)
        else: return
    else:
        m=BUILD.search(line)
        if m:
            tag,op,count,request,key=m.groups()
            kind='build'
            data={'action':'proposal' if op!='ordered' else 'placed' if int(count)>0 else 'zero',
                  'count':int(count),'requested':int(request) if request else None,'raw':m[0][3:]}
        else:
            m=LAW.search(line)
            if not m: return
            tag=m[1]
            kind,key,data='law','occupation',{'raw':m[2]}
    dates=DATE.findall(line)
    if not dates: raise ValueError('缺少日期')
    y,mo,d,h=map(int,dates[-1])
    return f'{y:04}.{mo:02}.{d:02}.{h:02}',tag,kind,key,data

def connect(db):
    c=sqlite3.connect(db,timeout=15)
    c.row_factory=sqlite3.Row
    return c

class Collector:
    def __init__(self,logs,db,managed=False):
        self.managed=managed
        self.logs=Path(logs)
        self.db=Path(db)
        self.db.parent.mkdir(parents=True,exist_ok=True)
        self.c=connect(db)
        self.c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, val TEXT);
        CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, started TEXT, reason TEXT, bad INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS records (id INTEGER PRIMARY KEY, run INTEGER, stamp TEXT,
            tag TEXT, kind TEXT, code TEXT, data TEXT);
        CREATE INDEX IF NOT EXISTS lookup ON records(run,tag,kind,stamp,id);
        CREATE INDEX IF NOT EXISTS bulk ON records(run,kind,id);
        CREATE TABLE IF NOT EXISTS latest(run INTEGER,tag TEXT,kind TEXT,code TEXT,id INTEGER,
            PRIMARY KEY(run,tag,kind,code));
        """)
        schema(self.c)
        self.warn=''
        self.revision=self.c.execute('SELECT coalesce(max(id),0) FROM records').fetchone()[0]
        self.status='等待读取'
    def close(self): self.c.close()
    def start(self,reason,run_id=None):
        now=datetime.datetime.now().isoformat(timespec='seconds')
        # Unmanaged imports pass NULL and let SQLite allocate the next rowid.
        return self.c.execute('INSERT INTO runs(id,started,reason) VALUES(?,?,?)',
                              (run_id,now,reason)).lastrowid
    def state(self):
        row=self.c.execute("SELECT val FROM state WHERE key='offsets'").fetchone()
        return json.loads(row[0]) if row else {'root':str(self.logs.resolve()),'run':0}
    def poll(self,on_launch=None):
        self.more=False
        self.log_limits={}
        st=self.state()
        root=str(self.logs.resolve())
        if st['root']!=root: st={'root':root,'run':0}
        blocks={}
        rotated=[]
        for src in ('game','ai'):
            path=self.logs/(src+'.log')
            old=st.get(src,{})
            pos=old.get('pos',0)
            try:
                with path.open('rb') as f:
                    f.seek(0,2)
                    n=f.tell()
                    f.seek(max(0,pos-96))
                    tail=f.read(min(pos,96)).hex()
                    if pos and (n<pos or tail!=old['anchor']):
                        rotated.append(src)
                        pos=0
                    f.seek(pos)
                    chunk=f.read(min(4*1024*1024,max(0,n-pos)))
                    stop=chunk.rfind(b'\n')+1
                    if not stop and len(chunk)==4*1024*1024: stop=len(chunk)
                    if src=='game' and on_launch:
                        # Leave each launch line at the beginning of a separate transaction.
                        start=chunk.find(b'[[ Launching ',0,stop)
                        if start>=0 and b'\n' not in chunk[:start]:
                            on_launch(st)
                            st=self.state()
                            start=chunk.find(b'[[ Launching ',chunk.find(b'\n')+1,stop)
                        if start>=0:
                            stop=chunk.rfind(b'\n',0,start)+1
                            self.more=True
                    # Do not let raw game logs cross the launch marker for the next run.
                    end=pos+len(chunk)
                    pos+=stop
                    cut=src=='game' and (self.more or b'[[ Launching ' in chunk[stop:])
                    self.log_limits[src+'.log']=pos if cut or end<n else end
                    f.seek(max(0,pos-96))
                    st[src]={'pos':pos,'anchor':f.read(min(pos,96)).hex()}
                    blocks[src]=chunk[:stop]
            except FileNotFoundError: pass
        self.status=' / '.join(k+'.log' for k in blocks) or '未找到日志'
        if not rotated and not any(blocks.values()): return 0
        added=0
        with self.c:
            if self.managed and not st['run']:raise RuntimeError('需要先开始测试')
            if not self.managed and (not st['run'] or 'game' in rotated or ('ai' in rotated and 'game' not in blocks)):
                st['run']=self.start('日志重建' if rotated else '首次接入')
                st['last']=''
                st['active']=False
                st['partial']={}
            for src,block in blocks.items():
                if not block: continue
                for raw in block.splitlines():
                    line=raw.decode('utf-8','replace')
                    if not self.managed and src=='game' and ('Resetting game' in line or '[[ Launching ' in line) and st.get('active'):
                        st.update(run=self.start('新开局或读档'),last='',active=False,partial={})
                    try:
                        r=parse(line,src)
                        if not r: continue
                        stamp,tag,kind,key,data=r
                    except (ValueError,KeyError,IndexError) as err:
                        self.warn=str(err)
                        self.c.execute('UPDATE runs SET bad=bad+1 WHERE id=?',(st['run'],))
                        continue
                    if src=='game':
                        if not self.managed and stamp[:10]<st.get('last','')[:10]:
                            st.update(run=self.start('游戏日期回退'),last='',partial={})
                        st['last']=stamp
                        st['active']=True
                    if kind=='dip_extra':
                        st['dip_extra']=[st['run'],stamp,tag,key,data]
                        continue
                    if kind=='dip':
                        extra=st.pop('dip_extra',None)
                        if extra and extra[:4]==[st['run'],stamp,tag,key]:data.update(extra[4])
                    if kind=='enemy':
                        foes=st.setdefault('opponents',{})
                        if foes.get(tag,[None])[0]!=stamp:foes[tag]=[stamp,[]]
                        foes[tag][1].append(key)
                        continue
                    if key=='probe':
                        if '_part' in data:
                            part=data.pop('_part')
                            pending=st.setdefault('partial',{})
                            if part[0]==1 or tag not in pending or pending[tag][0]!=stamp:
                                pending[tag]=[stamp,{}]
                            pending[tag][1].update(data)
                            if part[0]!=part[-1]: continue
                            data=pending.pop(tag)[1]
                        if data.get('AI')==0: data['WANT']=data['IRR']=None
                        if 'FOES' in data:
                            t,tags=st.setdefault('opponents',{}).pop(tag,('',[]))
                            data['enemies']=sorted(set(tags)) if t==stamp else []
                            if len(data['enemies'])!=data['FOES']:self.warn='交战对象与计数不一致，请核对游戏日志'
                        balances(data)
                        if data.get('WAR')==0:
                            for k in ('ARMY_RATIO','NAVY_RATIO'):
                                if k in data:data[k]=None
                        if any(data[k] is None for k in data if k in FIELDS and k not in ('WANT','IRR','ARMY_RATIO','NAVY_RATIO')):
                            self.warn='有字段未解析，缺值保留为空'
                    row=self.c.execute('INSERT INTO records(run,stamp,tag,kind,code,data) VALUES (?,?,?,?,?,?)',
                        (st['run'],stamp,tag,kind,key,json.dumps(data,ensure_ascii=False,separators=(',',':'))))
                    if kind=='sample':track(self.c,st['run'],tag,row.lastrowid,data)
                    if kind!='calibration':
                        slot=key if kind in ('dip','flag') else ''
                        self.c.execute('INSERT OR REPLACE INTO latest VALUES (?,?,?,?,?)',
                                       (st['run'],tag,kind,slot,row.lastrowid))
                    added+=1
            self.c.execute("INSERT OR REPLACE INTO state VALUES ('offsets',?)",(json.dumps(st),))
        self.revision+=added
        return added

def unpack(row):
    return dict(time=row['stamp'],tag=row['tag'],kind=row['kind'],code=row['code'],**json.loads(row['data']))

def recent_runs(c,limit=-1):
    """Newest first, including same-second launches. Legacy IDs were monotonic."""
    return c.execute("""SELECT r.*,coalesce(json_extract(n.val,'$'),'') AS name FROM runs r
        LEFT JOIN state n ON n.key='run_name:'||r.id
        LEFT JOIN json_each((SELECT val FROM state WHERE key='run_order')) seq ON seq.value=r.id
        ORDER BY seq.key DESC,r.id DESC LIMIT ?""",(limit,))

def dashboard(c,run):
    runs=[dict(r) for r in recent_runs(c)]
    if not run and runs: run=runs[0]['id']
    countries={}
    latest=''
    for row in c.execute("""SELECT r.* FROM latest l JOIN records r ON l.id=r.id WHERE l.run=?
                          AND l.kind!='dip'""",(run,)):
        rec=unpack(row)
        item=countries.setdefault(rec['tag'],{'tag':rec['tag'],'flags':[]})
        if rec['kind']=='flag':
            if rec['action']!='CLEAR': item['flags'].append(rec['code'])
        else: item[rec['kind']]=count_sample(rec,retain_raw=True) if rec['kind']=='sample' else rec
        item['last']=max(rec['time'],item.get('last',''))
        latest=max(latest,item['last'])
    for tag,stamp in c.execute("SELECT l.tag,max(r.stamp) FROM latest l JOIN records r ON l.id=r.id WHERE l.run=? AND l.kind='dip' GROUP BY l.tag",(run,)):
        countries.setdefault(tag,dict(tag=tag,last=stamp,flags=[]))
        latest=max(latest,stamp)
    if has_archive(c):
        for r in c.execute("""SELECT * FROM save_samples WHERE run=? AND aid=(SELECT max(aid) FROM save_samples WHERE run=?)""",(run,run)):
            item=countries.setdefault(r['tag'],dict(tag=r['tag'],flags=[],last=r['stamp']))
            if 'sample' not in item:
                item['sample']=dict(time=r['stamp'],code='save',**json.loads(r['data']))
                item['last']=max(item['last'],r['stamp'])
                latest=max(latest,r['stamp'])
    return dict(run=run,runs=runs,rows=list(countries.values()),date=latest)

def has_archive(c):
    return c.execute("SELECT 1 FROM sqlite_master WHERE name='save_samples'").fetchone() is not None

def metric_sql(c,key):
    """Existing databases can derive equipment coverage without rewriting samples."""
    if key in COUNT_KEYS:
        value='round(json_extract(data,?))'
        if key.endswith('_NET') and key[:-4] in NET_KEYS:
            # Only interpolate known field names. Keep one bound JSON path,
            # including for historical records without a materialized net.
            base=key[:-4]
            stock,used,need=[f"round(json_extract(data,'$.{base}{s}'))" for s in ('','_USED','_NEED')]
            value=f'coalesce({stock}+{used}-{need},{value})'
        return f'cast({value} as integer)'
    if key=='ARMY_EQUIP_RATE':
        def rate(raw):
            from army_equipment import probe_coverage
            from probe import NET_KEYS
            pair=probe_coverage(json.loads(raw),NET_KEYS)
            return pair[0]/pair[1] if pair else None
        if not c.execute("SELECT 1 FROM pragma_function_list WHERE name='apex_equipment_rate' AND narg=1").fetchone():
            c.create_function('apex_equipment_rate',1,rate,deterministic=True)
        return 'coalesce(json_extract(data,?),apex_equipment_rate(data))'
    return 'json_extract(data,?)'

def detail(c,run,tag,field,archive=False):
    if field not in FIELDS: field='DIV'
    dip=[unpack(r) for r in c.execute("""SELECT r.* FROM latest l JOIN records r ON l.id=r.id
          WHERE l.run=? AND l.tag=? AND l.kind='dip' ORDER BY l.code""",(run,tag))]
    events=[unpack(r) for r in c.execute("""SELECT * FROM records WHERE run=? AND tag=?
        AND kind IN ('build','flag','law','war','event') ORDER BY stamp DESC,id DESC LIMIT 70""",(run,tag))]
    source='save_samples' if archive else 'records'
    clause='ORDER BY stamp,aid' if archive else "AND kind='sample' ORDER BY stamp,id"
    history=[[r[0],r[1]] for r in c.execute(f"SELECT stamp,{metric_sql(c,field)} FROM {source} WHERE run=? AND tag=? {clause}",('$.'+field,run,tag))]
    return dict(dip=dip,events=events,history=history)

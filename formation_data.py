"""Read deployment, template refs and manpower from HOI4 1.20 saves."""
from collections import defaultdict
import re,struct

def obj(k):return struct.pack('<HHH',k,1,3)
DIVISION=obj(0x1d7)+obj(11)
def reference(prefix):
    return re.compile(re.escape(prefix+struct.pack('<HHH',11,1,20))+b'(.{4})'+
                      re.escape(struct.pack('<HHHIH',0xe1,1,20,52,4)),re.S)
DECL=reference(obj(0x2f50)+obj(11))
REF=reference(obj(0x3142))
CONTRIB=re.compile(re.escape(obj(0x308)+struct.pack('<HHHH',0x2a02,1,15,3))+b'[A-Z0-9-]{3}'+
                   re.escape(struct.pack('<HHH',0x308,1,12))+b'(.{4})\x04\x00',re.S)
ROSTER=obj(0x36fa)+obj(0x36fb)
TARGET=b'\x04\0'+obj(0x36fc)
def u(b):return int.from_bytes(b,'little')
def catalogue(b,stop):
    from save_reader import named
    defs={};owned=defaultdict(list)
    for m in DECL.finditer(b,0,stop):
        block=b[m.end():m.end()+256]
        key=str(u(m[1]));owner=named(block,0x289a)
        name=named(block,0x1b) or named(block,0x31f)
        if name=='ARMY_HQ_TEMPLATE_NAME':name='集团军司令部'
        defs[key]=(name or '未命名编制',owner)
        if owner:owned[owner].append(key)
    return defs,owned

def personnel(chunk):
    """A current and target list of national contributions, both required."""
    pos=chunk.find(ROSTER)
    if pos<0:return None,None
    pos+=len(ROSTER);totals=[]
    for delimiter in (TARGET,b'\x04\0\x04\0'):
        total=0
        while m:=CONTRIB.match(chunk,pos):
            amount=u(m[1])
            if amount>10000000:return None,None
            total+=amount;pos=m.end()
        if not chunk.startswith(delimiter,pos):return None,None
        pos+=len(delimiter);totals.append(total)
    return totals if totals[1]>0 else (None,None)

def blank(key,name,owner):
    return dict(id=key,name=name,owner=owner,count=0,people=0,required=0,full=0,observed=0)
def add(r,people,required):
    r['count']+=1
    if people is not None and required is not None and required>0:
        r['observed']+=1;r['people']+=people;r['required']+=required
        r['full']+=int(people>=required)
def finish(r):
    if not r['count'] or r['observed']!=r['count']:
        r.update(people=None,required=None,full=None,fill=None,shortage=None)
    else:
        r.update(fill=r['people']/r['required'],shortage=max(0,r['required']-r['people']))
    return r

def extract(block,tag,templates):
    defs,owned=templates
    groups={k:blank(k,*defs[k]) for k in owned.get(tag,())}
    parts=block.split(DIVISION)
    for part in parts[1:]:
        hit=REF.search(part,0,1600)
        key=str(u(hit[1])) if hit else '?'
        if key not in groups:
            groups[key]=blank(key,*defs.get(key,('未识别编制','')))
        add(groups[key],*personnel(part[:8192]))
    return [finish(r) for r in groups.values()]

def totals(groups):
    fields=('count','people','required','full','observed')
    rec={k:sum(r.get(k) or 0 for r in groups) for k in fields}
    return finish(rec)
def attach(row,groups):
    row['formations']=groups
    row['TEMPLATES']=len(groups)
    total=totals(groups)
    row['formation_summary']=total
    row.update(ARMY_PEOPLE=total['people'],ARMY_REQUIRED=total['required'],ARMY_FULL=total['full'],ARMY_SHORTAGE=total['shortage'])
def ratio(value,required):
    return value/required if value is not None and required and required>0 else None
def delta(new,old):
    return new-old if new is not None and old is not None else None
def diff(now,prev=None):
    a={r['id']:r for r in now};b={r['id']:r for r in (prev or [])}
    result=[]
    for key in a.keys()|b.keys():
        r=dict(a[key]) if key in a else finish(blank(key,b[key]['name'],b[key]['owner']))
        before=b.get(key,{}).get('count',0) if prev is not None else None
        r.update(previous=before,change=delta(r['count'],before),fill_change=delta(r['fill'],b.get(key,{}).get('fill')))
        result.append(r)
    return sorted(result,key=lambda r:(-r['count'], -(r['previous'] or 0),r['name'],r['id']))

def frames(c,run,tag,limit=-1):
    import json
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='forces'").fetchone():return []
    return [dict(date=stamp,aid=aid,campaign=campaign or '',groups=json.loads(data)) for stamp,aid,campaign,data in
        c.execute("SELECT a.stamp,f.aid,a.campaign,f.data FROM forces f JOIN archives a ON a.id=f.aid WHERE f.run=? AND f.tag=? ORDER BY f.aid DESC LIMIT ?",(run,tag,limit))][::-1]
def changes(records,i,base=None):
    frame=records[i];groups=frame['groups'];prev=None
    j=i-1 if base is None else base
    if 0<=j<i:
        old=records[j]
        if (old['campaign']==frame['campaign'] and old['date']<=frame['date']):
            prev=old
    summary=totals(groups)
    first=totals(prev['groups']) if prev else {}
    return dict(date=frame['date'],aid=frame['aid'],previous_date=prev['date'] if prev else None,
        total=summary,count_change=delta(summary['count'],first.get('count')),
        fill_change=delta(summary['fill'],first.get('fill')),
        formations=diff(groups,prev['groups'] if prev else None))

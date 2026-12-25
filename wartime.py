"""Observed national wartime intervals and original engine event log."""
import json, csv
from catalog import WAR_ACTIONS

def track(c,run,tag,row_id,data):
    if data.get('WAR') not in (0,1):return
    key=(run,tag)
    if data['WAR']:
        c.execute("""INSERT INTO war_periods(run,tag,first,last,n) VALUES(?,?,?,?,1)
         ON CONFLICT(run,tag) WHERE peace IS NULL DO UPDATE SET last=excluded.last,n=n+1""",(*key,row_id,row_id))
    else:c.execute("UPDATE war_periods SET peace=? WHERE run=? AND tag=? AND peace IS NULL",(row_id,*key))
def schema(c):
    c.executescript("""
      CREATE TABLE IF NOT EXISTS war_periods(run INTEGER,tag TEXT,first INTEGER PRIMARY KEY,last INTEGER,n INTEGER,peace INTEGER);
      CREATE UNIQUE INDEX IF NOT EXISTS current_wars ON war_periods(run,tag) WHERE peace IS NULL;
      CREATE INDEX IF NOT EXISTS war_events ON records(run,kind,stamp) WHERE kind='war';""")
    if not c.execute("SELECT 1 FROM state WHERE key='war_index'").fetchone():
        with c:
            for r in c.execute("SELECT run,tag,id,json_extract(data,'$.WAR') FROM records WHERE kind='sample' ORDER BY id"):
                track(c,r[0],r[1],r[2],dict(WAR=r[3]))
            c.execute("INSERT OR REPLACE INTO state VALUES('war_index','1')")
def periods(c,run,tag=None,limit=10000):
    where=' AND w.tag=?' if tag else ''
    entries=[]
    for t,first,last,n,start,end,peace,a,b in c.execute("""SELECT w.tag,w.first,w.last,w.n,a.stamp,b.stamp,p.stamp,a.data,b.data
         FROM war_periods w JOIN records a ON a.id=w.first JOIN records b ON b.id=w.last LEFT JOIN records p ON p.id=w.peace
         WHERE w.run=?"""+where+" ORDER BY w.last DESC LIMIT ?",[run]+([tag] if tag else [])+[limit]):
        a,b=json.loads(a),json.loads(b)
        def delta(k):
            return b[k]-a[k] if a.get(k)!=None and b.get(k)!=None else None
        entries.append(dict(tag=t,first=first,last=last,start=start,end=end,peace=peace,n=n,
              enemies=b.get('enemies',[]),div=b.get('DIV'),change=delta('DIV'),mil_change=delta('MIL'),
              loss=b.get('LOSS'),loss_change=delta('LOSS'),progress=b.get('SURRENDER')))
    return entries
def events(c,run,tag=None,limit=5000):
    condition=" AND (tag=? OR json_extract(data,'$.target')=?)" if tag else ''
    return [dict(stamp=s,tag=t,action=k,target=y,label=WAR_ACTIONS.get(k,k)) for s,t,k,y in
        c.execute("SELECT stamp,tag,code,json_extract(data,'$.target') FROM records WHERE run=? AND kind='war'"+condition+
        " ORDER BY id DESC LIMIT ?",[run]+([tag,tag] if tag else [])+[limit])]
def export_period(c,run,period,path):
    from probe import FIELDS
    from app import safe
    keys=[k for k,(_,_,v) in FIELDS.items() if v]
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['局号','国家','时间','敌方',*[FIELDS[k][1]+' '+k for k in keys]])
        for stamp,s in c.execute("""SELECT stamp,data FROM records WHERE run=? AND tag=? AND kind='sample'
          AND id BETWEEN ? AND ? ORDER BY id""",(run,period['tag'],period['first'],period['last'])):
            d=json.loads(s)
            if d.get('WAR')==1:w.writerow([run,period['tag'],stamp,safe(' '.join(d.get('enemies',[]))),*[d.get(k) for k in keys]])

def export_full(c,run,period,path):
    """Export all recorded fields, plus links to related saves. No save blobs copied."""
    import zipfile,tempfile,os
    from pathlib import Path
    from reports import sheet
    from probe import DIP
    from collector import unpack
    dest=Path(path);tag=period['tag']
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp=Path(tmp)
        csvpath=tmp/'战时国家快照.csv'
        export_period(c,run,period,csvpath)
        payload=tmp/'战时全记录.zip'
        args=[run,period['start'],period['end']]
        with zipfile.ZipFile(payload,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(csvpath,csvpath.name)
            z.writestr('区间说明.json',json.dumps(dict(run=run,period=period,
                scope='参战快照按记录编号截取，其他事件按首末参战采样时间闭区间整理，相关事件包含该国作为来源或目标的记录。'),ensure_ascii=False,indent=2))
            with sheet(z,'战时外交',['时间','来源','目标',*DIP.values()]) as add:
                for r in c.execute("SELECT * FROM records WHERE run=? AND stamp BETWEEN ? AND ? AND kind='dip' AND (tag=? OR code=?) ORDER BY stamp,id",[*args,tag,tag]):
                    d=unpack(r);add([r['stamp'],r['tag'],r['code'],*[d.get(k) for k in DIP]])
            with z.open('事件明细.jsonl','w') as out:
                for r in c.execute("SELECT * FROM records WHERE run=? AND stamp BETWEEN ? AND ? AND kind NOT IN ('sample','dip') AND (tag=? OR (kind='war' AND json_extract(data,'$.target')=?)) ORDER BY stamp,id",[*args,tag,tag]):
                    out.write((json.dumps(unpack(r),ensure_ascii=False)+chr(10)).encode('utf8'))
            with sheet(z,'相关存档',['归档编号','游戏日期','文件名']) as add:
                for row in c.execute("SELECT id,stamp,file FROM archives WHERE run=? AND stamp BETWEEN ? AND ? ORDER BY id",args):add(list(row))
        os.replace(payload,dest)

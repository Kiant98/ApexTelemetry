"""Read multiple quantitative series and compare matched days."""
import json,statistics,contextlib
from collections import defaultdict
from local_api import reader
from probe import FIELDS,count_sample

def collect(groups,source,tag,keys,start='',end='',only_war=False,first_id=None,last_id=None,cancel=lambda:False):
    """One point per country-day. Each experiment-day uses equally weighted valid runs."""
    if not keys or any(k not in FIELDS for k in keys):raise ValueError('请先选择有效指标')
    table,idx,where=('save_samples','aid','') if source=='save' else ('records','id'," AND kind='sample'")
    args=[]
    if tag not in ('*TOTAL','*AVG'):where+=' AND tag=?';args.append(tag)
    if start:where+=' AND stamp>=?';args.append(start)
    if end:where+=' AND stamp<?';args.append(end+'~')
    if only_war:where+=" AND json_extract(data,'$.WAR')=1"
    if first_id is not None:where+=' AND id BETWEEN ? AND ?';args.extend([first_id,last_id])
    query=f'SELECT stamp,tag,data FROM {table} WHERE run=? {where} ORDER BY stamp,{idx}'
    merged=defaultdict(lambda:defaultdict(lambda:[0,0]))
    for space,file,runs in groups:
        with contextlib.closing(reader(file)) as c:
            c.set_progress_handler(lambda:int(cancel()),5000);c.execute('BEGIN')
            for run in runs:
                day=None;latest={}
                def flush():
                    if not latest:return
                    for key in keys:
                        vals=[rec[key] for rec in latest.values() if rec.get(key) is not None]
                        if vals:
                            entry=merged[day][key]
                            entry[0]+=statistics.fmean(vals) if tag=='*AVG' or key in ('ARMY_EQUIP_RATE','SAVE_ARMY_EQUIP_RATE') else sum(vals)
                            entry[1]+=1
                for stamp,t,data in c.execute(query,[run,*args]):
                    if cancel():raise InterruptedError()
                    if stamp[:10]!=day:
                        flush();day=stamp[:10];latest={}
                    latest[t]=count_sample(json.loads(data),metrics=keys)
                flush()
    return [(d,{k:s if n==1 else s/n for k,(s,n) in row.items()},{k:n for k,(s,n) in row.items()}) for d,row in sorted(merged.items())]
def paired(rows,a,b):
    pairs=[(r[a],r[b]) for d,r,_ in rows if r.get(a)!=None and r.get(b)!=None]
    try:return len(pairs),statistics.correlation(*zip(*pairs)) if len(pairs)>1 else None
    except statistics.StatisticsError:return len(pairs),None

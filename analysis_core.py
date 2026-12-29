"""Calendar-aligned comparisons. One observation per country/day, equal weights per run."""
from collections import defaultdict
import statistics as stat
import re,datetime
from probe import FIELDS,SAVE_KEYS
from collector import has_archive,metric_sql

def date_key(s):
    s=s.strip().replace('-','.')
    if not s:return ''
    if not re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',s):raise ValueError('日期格式示例 1941.01.01')
    d=datetime.date(*map(int,s.split('.')))
    if d.day==29 and d.month==2:raise ValueError('游戏日历没有 2 月 29 日')
    return d.strftime('%Y.%m.%d')
def ordinal(s):
    y,m,d=map(int,s[:10].split('.'))
    return y*365+datetime.date(2001,m,d).timetuple().tm_yday
def desc(vals):
    v=[x for x in vals if x is not None]
    if not v:return dict(n=0)
    return dict(n=len(v),mean=stat.fmean(v),median=stat.median(v),low=min(v),high=max(v),sd=stat.pstdev(v))
def correlation(points):
    pairs=[(a,b) for _,a,b in points if a is not None and b is not None]
    if len(pairs)<2:return None
    try:return stat.correlation(*zip(*pairs))
    except stat.StatisticsError:return None

def daily(c,run,tag,field,other='',source='sample',start='',end=''):
    if field not in FIELDS or (other and other not in FIELDS):raise ValueError('指标不存在')
    if source=='save' and not has_archive(c):return []
    table,idx,where=('save_samples','aid','') if source=='save' else ('records','id'," AND kind='sample'")
    params=['$.'+field,'$.'+(other or 'missing'),run]
    if tag not in ('*TOTAL','*AVG'):
        where+=' AND tag=?';params.append(tag)
    if start:where+=' AND stamp>=?';params.append(start)
    if end:where+=' AND stamp<?';params.append(end+'~')
    # Keep the last intraday snapshot even when its fields are missing.
    sql=f"""WITH daily AS (SELECT substr(stamp,1,10) d,tag,{metric_sql(c,field)} a,{metric_sql(c,other)} b,
            row_number() OVER(PARTITION BY substr(stamp,1,10),tag ORDER BY stamp DESC,{idx} DESC) rn
            FROM {table} WHERE run=? {where}) """
    def op(key):return 'avg' if tag=='*AVG' or key in ('ARMY_EQUIP_RATE','SAVE_ARMY_EQUIP_RATE') else 'sum'
    sql+=f"SELECT d,{op(field)}(a),{op(other)}(b) FROM daily WHERE rn=1 GROUP BY d ORDER BY d"
    return [(d,x,y) for d,x,y in c.execute(sql,params) if x is not None or y is not None]

def result(runs):
    """runs = [(workspace,run,[(day,x,y),...])]. Unknown outcomes are not zero."""
    by_space=defaultdict(list);details=[];timeline=defaultdict(lambda:defaultdict(list))
    for ws,num,rows in runs:
        points=[(d,v) for d,v,_ in rows if v is not None]
        rec=dict(space=ws,run=num,**desc([v for d,v in points]),pairs=sum(x is not None and y is not None for _,x,y in rows),r=correlation(rows))
        if points:
            rec.update(start=points[0][0],end=points[-1][0],initial=points[0][1],final=points[-1][1],change=points[-1][1]-points[0][1])
            for d,v in points:timeline[ws][d].append(v)
        details.append(rec);by_space[ws].append(rec)
    groups=[];days=[]
    for ws,rr in by_space.items():
        ends=[r['end'] for r in rr if r['n']]
        groups.append(dict(space=ws,runs=len(rr),**desc([r.get('final') for r in rr]),first_end=min(ends,default=''),last_end=max(ends,default='')))
        for d,vs in sorted(timeline[ws].items()):days.append(dict(space=ws,date=d,**desc(vs)))
    return dict(groups=groups,details=details,days=days)


def workspace_means(runs,slot,method='period',baseline=None,common=False):
    """Reduce each run before comparing workspaces. Dates are game days from daily()."""
    if slot not in ('A','B') or method not in ('period','daily','monthly','final','change'):
        raise ValueError('Invalid comparison settings')
    column=1 if slot=='A' else 2
    groups=defaultdict(list)
    shared=None
    for space,_,points in runs:
        values={point[0]:point[column] for point in points if point[column] is not None}
        if method=='monthly':
            # First reduce each run to one observation per month. Dense runs
            # should never outweigh sparse runs in a workspace comparison.
            months=defaultdict(list)
            for day,value in values.items():months[day[:7]].append(value)
            values={month:stat.fmean(samples) for month,samples in months.items()}
        groups[space].append(values)
        if common:
            shared=set(values) if shared is None else shared.intersection(values)
    if not groups:return []
    if baseline is None:baseline=next(iter(groups))
    if baseline not in groups:raise ValueError('Unknown baseline workspace')
    buckets=defaultdict(lambda:defaultdict(list))
    bounds={}
    for space,series in groups.items():
        for values in series:
            days=sorted(values if shared is None else shared)
            if not days or (method=='change' and len(days)<2):continue
            if method in ('daily','monthly'):
                for day in days:buckets[day][space].append(values[day])
                continue
            first,last=days[0],days[-1]
            if method=='period':value=stat.fmean(values[day] for day in days)
            elif method=='final':value=values[last]
            else:value=values[last]-values[first]
            buckets[None][space].append(value)
            lo,hi=bounds.get(space,(first,last))
            bounds[space]=(min(lo,first),max(hi,last))
    rows=[]
    for day in sorted(buckets) or [None]:
        samples=buckets[day]
        reference=stat.fmean(samples[baseline]) if samples[baseline] else None
        for space,series in groups.items():
            stats=desc(samples[space])
            value=stats.get('mean')
            diff=value-reference if value is not None and reference is not None else None
            relative=100*diff/abs(reference) if diff is not None and reference else None
            lo,hi=bounds.get(space,(day,day))
            rows.append(dict(slot=slot,space=space,date=day,start=lo,end=hi,runs=len(series),
                             baseline=baseline,reference=reference,difference=diff,relative=relative,**stats))
    return rows

"""Offline chart interpretation. Context is always scoped to the chart's run and country."""
import contextlib
import json
import math
import sqlite3
from functools import lru_cache
from itertools import combinations
from statistics import correlation, StatisticsError, fmean
from analysis_core import ordinal
from i18n import choose as tr, display
from local_api import reader
from probe import FIELDS


def paired(a, b):
    dates=sorted(a.keys() & b.keys())
    pairs=[(a[k],b[k]) for k in dates if a[k] is not None and b[k] is not None]
    if len(pairs)<3:return len(pairs),None
    try:r=correlation(*zip(*pairs))
    except StatisticsError:return len(pairs),None
    return len(pairs),round(r,4) if math.isfinite(r) else None


def num(x):
    return f'{x:,.5f}'.rstrip('0').rstrip('.')


def evidence(context,start,end):
    db,run,tag=context
    if not run or not tag:return []
    result=[]
    try:
        with contextlib.closing(reader(db)) as c:
            samples=[]
            for day in (start,end):
                row=c.execute("""SELECT stamp,data FROM records WHERE run=? AND tag=? AND kind='sample'
                    AND stamp<? ORDER BY stamp DESC,id DESC LIMIT 1""",(run,tag,day+'~')).fetchone()
                samples.append(json.loads(row[1]) if row and 0<=ordinal(day)-ordinal(row[0])<=14 else {})
            events=c.execute("""SELECT stamp,kind,code,data FROM records WHERE run=? AND tag=?
                AND kind IN ('war','law','event') AND stamp>? AND stamp<? AND code!='occupation'
                ORDER BY stamp DESC,id DESC LIMIT 4""",(run,tag,start+'~',end+'~')).fetchall()
    except (OSError,sqlite3.Error,ValueError):return []
    for stamp,kind,code,data in reversed(events):
        try:target=json.loads(data).get('target','')
        except ValueError:target=''
        result.append(f'{stamp[:10]}  {display({"war":"战争","law":"法律","event":"事件"}[kind])}  {code} {target}')
    a,b=samples
    changes=[]
    def delta(k):
        x,y=a.get(k),b.get(k)
        return y-x if isinstance(x,(float,int)) and isinstance(y,(float,int)) else 0
    for key in ('WAR','CAP','STATES','BOMB_STATES','BUILT_CIVILIAN_FACTORY','BUILT_MILITARY_FACTORY',
                'BUILT_DOCKYARD','CIV','MIL','DOCK','MIL_AV','CIV_AV','DOCK_AV','ENERGY',
                'MOD_PRODUCTION_SPEED_BUILDINGS_FACTOR','MOD_INDUSTRIAL_CAPACITY_FACTORY',
                'MOD_INDUSTRIAL_CAPACITY_DOCKYARD','MOD_PRODUCTION_FACTORY_MAX_EFFICIENCY_FACTOR',
                'MOD_PRODUCTION_FACTORY_EFFICIENCY_GAIN_FACTOR','DIV','LOSS','MP_AV','FUEL'):
        x,y=a.get(key),b.get(key)
        if not all(isinstance(v,(float,int)) for v in (x,y)) or x==y or key not in FIELDS:continue
        k=100 if key.startswith('MOD_') else 1
        changes.append(f'{display(FIELDS[key][1])} {num(x*k)} → {num(y*k)}'+('%' if k==100 else ''))
    if changes:result.append('  ·  '.join(changes))
    if delta('STATES'):
        result.append(tr('控制地区发生变化。核对地区转手对建筑、资源及人力统计范围的影响。',
                         'Territorial control changed. Check whether the set of states counted changed.'))
    for factory,counter in [('CIV','BUILT_CIVILIAN_FACTORY'),('MIL','BUILT_MILITARY_FACTORY'),('DOCK','BUILT_DOCKYARD')]:
        total=delta(factory);built=delta(counter)
        if total and built>=0 and counter in a and counter in b:
            label=display(FIELDS[factory][1])
            if total!=built:
                result.append(label+tr(f'净变化 {total:+g}，同期新建 {built:g}。核对控制权、贸易或辖区外工厂变化。',
                                       f' changed by {total:+g}, with {built:g} built. Check territorial, trade or off-map changes.'))
            elif built:
                result.append(label+tr('增量与新建数量一致，竣工可能解释该变化。',' growth matches completions. Construction is one possible explanation.'))
    if delta('MIL_AV')<0 and delta('MIL')>=0:
        result.append(tr('军工总数未下降，可用军工减少。请检查维修、分配和生产线占用。','Available military factories fell while the total held or rose. Check repairs and line assignments.'))
    if delta('ENERGY')<0 or delta('MOD_INDUSTRIAL_CAPACITY_FACTORY')<0:
        result.append(tr('能源满足率或工厂产出修正降低，可能压低单位工厂产出。可对照产线的每厂日产 IC。','Energy coverage or factory output modifiers fell. Check daily IC per factory.'))
    if delta('DIV')>0 and delta('MP_AV')<0:
        result.append(tr('师数量增加而可用人力下降。扩军可能消耗人力，请与同期伤亡、训练队列对照。','Division count rose as free manpower fell. Check recruitment, losses and the training queue.'))
    if (b.get('BOMB_STATES') or 0)>0:
        result.append(tr('近期有地区遭轰炸。请对照受损建筑和可用工厂，核实是否影响产能。',
                         'Recent bombing was recorded. Check building damage and available factories.'))
    if any((b.get(k) or 0)<0 for k in ('STEEL','ALU','RUBBER','TUNG','CHROME')):
        result.append(tr('期末存在资源缺口，建议核对对应生产线的资源供应。','A resource deficit was recorded. Check the affected lines.'))
    return result


def archived_changes(details,start,end,metric):
    """Only compare fields from the same selected row in both saves."""
    if not details:return []
    a,b=details.get(start,{}),details.get(end,{})
    fields=('分配工厂','目标工厂','产线数','生产效率估算%','每厂日产IC','单件成本IC','日产IC',
            '日产量估算','分配民工','日投入IC','每厂日投入','核心','非核心','完好','受损等级','等级合计')
    lines=[]
    for k in fields:
        if k!=metric and k in a and k in b and a[k]!=b[k]:
            lines.append(f'{display(k)}  {num(a[k])} → {num(b[k])}')
    result=[tr('同期存档明细','Matching archive details')+'   '+'  ·  '.join(lines)] if lines else []
    for count,per,total in [('分配工厂','每厂日产IC','日产IC'),('分配民工','每厂日投入','日投入IC')]:
        if metric!=total or not all(k in row for k in (count,per,total) for row in (a,b)):continue
        volume=(b[count]-a[count])*a[per]
        unit=b[count]*(b[per]-a[per])
        if abs(volume+unit-(b[total]-a[total]))<0.01:
            result.append(tr('日投入或产出的变化分解（先按期初每厂值计算数量变化，再计算单厂变化）',
                             'Daily IC decomposition (factory count first at initial rate, then rate at final count)')+
                          f'   {display(count)} {volume:+.3f} IC   ·   {display(per)} {unit:+.3f} IC')
    return result


def report(data,kind,axes,contexts=None,details=None):
    lines=[];aligned=[]
    is_time=kind not in ('bar','scatter','numeric')
    lookup=lru_cache(maxsize=32)(evidence)
    for i,(name,points) in enumerate(data):
        points=sorted(points,key=lambda p:p[0])
        if is_time:
            for key,direction in [('xmin',1),('xmax',-1)]:
                if key in axes:
                    x=axes[key]
                    bound=ordinal(x) if isinstance(x,str) else x
                    points=[p for p in points if (p[0]-bound)*direction>=0]
        if not points:continue
        ys=[p[1] for p in points]
        lines.append(f'◆ {display(name)}    n = {len(ys)}')
        if kind=='bar':
            lo=min(points,key=lambda p:p[1]);hi=max(points,key=lambda p:p[1])
            lines.append(tr('最高','Highest')+f'  {display(str(hi[2]))}  {num(hi[1])}     '+
                         tr('最低','Lowest')+f'  {display(str(lo[2]))}  {num(lo[1])}     Δ {num(hi[1]-lo[1])}')
            lines.append(tr('柱形图比较各项数值，无法单独还原变化时间。','Bars compare categories without a time history.'))
            continue
        if not is_time:
            n,r=paired(dict(enumerate(p[0] for p in points)),dict(enumerate(ys)))
            lines.append(f'X ↔ Y    r = {r}' if r is not None else tr('有效点不足或数值恒定，无法计算相关性。','Too few pairs or a constant axis.'))
            lines.append(tr('纵轴范围','Y range')+f'   {num(min(ys))} – {num(max(ys))}')
            continue
        aligned.append((display(name),{p[0]:p[1] for p in points}))
        first,last=points[0],points[-1]
        days=last[0]-first[0]
        lines.append(f'{first[2][:10]} → {last[2][:10]}    {num(ys[0])} → {num(ys[-1])}    Δ {num(ys[-1]-ys[0])}')
        if not days:
            lines.append(tr('单个日期不足以判断趋势。','One date cannot establish a trend.'));continue
        if max(ys)==min(ys):
            lines.append(tr('区间内保持不变。','No observed change.'));continue
        pairs=[(a,b) for a,b in zip(points,points[1:]) if b[0]>a[0]]
        a,b=max(pairs,key=lambda p:abs(p[1][1]-p[0][1]))
        peak=max(points,key=lambda p:p[1])
        lines.append(tr('日均净变化','Net per day')+f' {num((ys[-1]-ys[0])/days)}    '+
                     tr('均值','Mean')+f' {num(fmean(ys))}    '+tr('峰值','Peak')+f' {num(peak[1])} ({peak[2][:10]})')
        lines.append(tr('最大相邻变化','Largest adjacent change')+f'   {a[2][:10]} → {b[2][:10]}    Δ {num(b[1]-a[1])}')
        if len(pairs)>1:
            u,v=pairs[-1]
            recent=(v[1]-u[1])/(v[0]-u[0])
            lines.append(tr('最近区间日均变化','Latest net per day')+f' {num(recent)}')
            prev=(u[1]-first[1])/(u[0]-first[0])
            if prev*recent<0:
                lines.append(tr('最近区间与此前整体趋势方向相反，需检查后续采样是否持续。','The latest interval reverses the earlier trend. Check subsequent samples.'))
        context=contexts[i] if isinstance(contexts,list) and i<len(contexts) else contexts if isinstance(contexts,tuple) else None
        clues=archived_changes(details,a[2],b[2],name)
        if context:clues.extend(lookup(tuple(context),a[2][:10],b[2][:10]))
        if clues:
            lines.append(tr('同期线索（邻近采样及事件）','Context from nearby samples and events'))
            lines.extend('  • '+s for s in clues)
        else:lines.append(tr('缺少可对应的同期记录，无法判定原因。','No matching evidence for the cause of this change.'))
        lines.append('')
    if not lines:return tr('当前图表没有可分析的数据。','No chart data available.')
    relations=[]
    for (a,x),(b,y) in combinations(aligned[:32],2):
        n,r=paired(x,y)
        if r is not None:relations.append((abs(r),f'{a} ↔ {b}    r = {r}    n = {n}'))
    if relations:
        lines.append(tr('同日相关性（按强度排列）','Same-day correlations by strength'))
        lines.extend(s for _,s in sorted(relations,reverse=True)[:10])
    lines.append(tr('按图中序列计算，归一化及指数图使用变换后的值。同期变化和相关性不能证明因果。','Uses plotted values, including scaling and indexing. Coincidence and correlation do not establish cause.'))
    return '\n'.join(lines)

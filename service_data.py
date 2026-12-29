"""Compact per-template and per-design observations from one decoded save."""
from collections import Counter,defaultdict
from dossier import pct

def army_type(keys,label):
    # Classify only by line battalions. Keep support companies out of the vote.
    def family(k):
        if k.startswith('hq_'):return '司令部'
        if k.endswith('_armor') or k=='armor':return '装甲部队'
        if 'artillery_brigade' in k:return '炮兵'
        return label(k)
    count=Counter(family(k) for k in keys)
    if not count:return '未分类'
    return max(count,key=lambda k:(count[k],k=='装甲部队'))

def ship_type(code,modules):
    for token,kind in [('submarine','潜艇'),('carrier','航空母舰'),('destroyer','驱逐舰'),
                       ('ship_hull_light','驱逐舰'),('battle_cruiser','战列巡洋舰'),('battleship','战列舰'),
                       ('heavy_cruiser','重巡洋舰'),('light_cruiser','轻巡洋舰'),('super_heavy','战列舰')]:
        if token in code:return kind
    if 'cruiser' in code:
        if any(m.startswith('ship_medium_battery_') for m in modules):return '重巡洋舰'
        if any('light_battery' in m or 'light_medium_battery' in m for m in modules):return '轻巡洋舰'
        return '巡洋舰（未细分）'
    if 'ship_hull_heavy' in code:
        if any('armor_bc_' in m for m in modules):return '战列巡洋舰'
        if any('armor_bb_' in m for m in modules):return '战列舰'
        return '重型舰（未细分）'
    return '其他舰艇'

def air_type(code):
    raw=code.lower()
    for tokens,kind in [
        (('mothership',),'空天母舰'),(('transport_plane',),'运输机'),(('scout_plane',),'侦察机'),
        (('maritime_patrol',),'海上巡逻机'),(('interceptor',),'截击机'),
        (('heavy_fighter','medium_plane_fighter'),'重型战斗机'),
        (('naval_bomber','nav_bomber'),'海军轰炸机'),(('cas_',),'近距支援机'),
        (('strat_bomber','large_plane_airframe'),'战略轰炸机'),
        (('tac_bomber','medium_plane_airframe'),'战术轰炸机'),
        (('fighter','small_plane_airframe'),'战斗机')]:
        if any(t in raw for t in tokens):return '舰载'+kind if raw.startswith('cv_') else kind
    return '其他飞机'

METRICS={
    'army':['现役师','实员','应有','人员缺额','人员满编率%','陆军师齐装率（估算）%','有效实装','估算应配','作战营数','支援连数','实装数量','实装型号数'],
    'navy':['现役舰艇','在建项目','待开工','船坞分配','日投入IC','已投入IC','需求IC','建造进度%','舰员','应有舰员','舰员满编率%'],
    'air':['飞机总数','已部署','库存','涉及联队数','分配军工','日产IC','日产量估算'],
}

def sum_field(rows,i):
    return None if any(r[i] is None for r in rows) else round(sum(r[i] for r in rows),6)

def observations(data,branch):
    t=data['tables']
    groups=defaultdict(list);lines=defaultdict(list);gear=defaultdict(dict);wings=defaultdict(set)
    if branch=='army':
        for r in t['陆军明细'][1]:groups[r[-1]].append(r)
        for tid,mid,code,name,value in t['编制装备'][1]:gear[tid][mid]=value
        templates={r[-1]:r for r in t['陆军编制'][1]}
    else:
        for r in t['生产线'][1]:
            if (branch=='navy')==(r[6]=='海军船坞'):lines[r[5]].append(r)
        if branch=='navy':
            for r in t['舰船'][1]:groups[r[-1]].append(r)
        else:
            stock={r[-1]:r[4] for r in t['装备型号'][1]}
            for idx,mid,n in t['联队机型'][1]:
                wings[mid].add(idx);groups[mid].append(n)
    result={}
    for service,kind,name,mid,code in t['军种分类'][1]:
        if service!=branch:continue
        units=groups[mid];queue=lines[mid]
        if branch=='army':
            spec=templates[mid]
            stats={'现役师':len(units),'实员':sum_field(units,2),'应有':sum_field(units,3),
                   '作战营数':spec[2]*len(units),'支援连数':spec[3]*len(units),
                   '实装数量':round(sum(gear[mid].values()),6)}
            cols=t['陆军明细'][0]
            for name in ('有效实装','估算应配'):
                stats[name]=sum_field(units,cols.index(name)) if name in cols else None
        elif branch=='navy':
            started=[r for r in queue if (r[1] or 0)>0 or (r[10] or 0)>0]
            stats={'现役舰艇':len(units),'在建项目':len(started),'待开工':len(queue)-len(started),
                   '船坞分配':sum_field(queue,1),'日投入IC':sum_field(started,3),
                   '已投入IC':sum_field(started,10),'需求IC':sum_field(started,11),
                   '舰员':sum_field(units,3),'应有舰员':sum_field(units,4)}
        else:
            deployed=round(sum(units),6);stored=stock.get(mid,0)
            stats={'飞机总数':round(deployed+stored,6),'已部署':deployed,'库存':stored,
                   '分配军工':sum_field(queue,1),'日产IC':sum_field(queue,3),'日产量估算':sum_field(queue,4)}
        result[mid]=dict(kind=kind,name=name or code or str(mid),code=code,stats=stats,gear=gear[mid],wings=wings[mid])
    return result

def aggregate(items,branch):
    items=list(items)
    if not items:return {}
    totals={}
    for k in items[0]['stats']:
        values=[r['stats'][k] for r in items]
        totals[k]=round(sum(values),6) if None not in values else None
    if branch=='army':
        a,b=totals['实员'],totals['应有']
        totals['人员满编率%']=pct(a,b)
        totals['陆军师齐装率（估算）%']=pct(totals['有效实装'],totals['估算应配'])
        totals['人员缺额']=b-a if None not in (a,b) else None
        totals['实装型号数']=len({mid for r in items for mid in r['gear']})
    elif branch=='navy':
        totals['舰员满编率%']=pct(totals['舰员'],totals['应有舰员'])
        totals['建造进度%']=pct(totals['已投入IC'],totals['需求IC'])
    else:
        totals['涉及联队数']=len({i for r in items for i in r['wings']})
    return totals

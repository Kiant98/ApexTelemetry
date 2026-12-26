"""HOI4 1.20 archive breakdowns. Keep snapshot rates separate from observed totals."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import re
from catalog import MODS

BUILDINGS={'$2fab':'基础设施','$2fb6':'空军基地','$4bf6':'海军船坞','$3c8f':'燃油储备库',
           '$4cc1':'铁路','$4cbe':'补给节点','$31f6':'海军基地','industrial_complex':'民用工厂',
           'arms_factory':'军用工厂','dockyard':'海军船坞','bunker':'陆上要塞','coastal_bunker':'海岸要塞',
           'anti_air_building':'防空炮阵','synthetic_refinery':'合成炼油厂','radar_station':'雷达站',
           '$27d2':'海军补给中心'}
PLANTS=('民用工厂','军用工厂','海军船坞')
RESOURCES={'$3e03':'钢','$3e05':'橡胶','$3e06':'钨','$3e07':'铬','aluminium':'铝','coal':'煤'}

@lru_cache(maxsize=4)
def base_cap(game):
    if not game:return None
    try:text=(Path(game)/'common/defines/00_defines.lua').read_text(encoding='utf-8-sig',errors='replace')
    except OSError:return None
    match=re.search(r'(?m)^\s*BASE_FACTORY_MAX_EFFICIENCY_FACTOR\s*=\s*(\d+(?:\.\d+)?)',text)
    return float(match[1]) if match else None

def scaled(x):
    return round(x*10,6) if isinstance(x,(int,float)) else None

def ratio(x,y):
    return round(x/y,5) if x is not None and y else None

def production(industry,models,model,mios,add):
    from dossier import val,get,many,category,pct
    orgs=defaultdict(int)
    rows=[]
    for token,label in ((0x2fb0,'军用工厂'),(0x2fb1,'海军船坞')):
        for line in many(industry,token):
            mid=val(line,0x3643,11)
            if mid is None:continue
            mio=val(line,0x4ad8,11)
            if mio:orgs[mio]+=1
            code=models.get(mid,('',[]))[0]
            qty=val(line,0x35ce) or 0
            progress=scaled(val(line,0x2fac))
            cost=scaled(val(line,0x2853))
            speed=scaled(val(line,0x6e))
            slots=get(line,0x35b3)
            resources=[]
            for _,res in get(line,0x2e42):
                resource=val(res,0x3064)
                if resource:
                    resources.append(f'{RESOURCES.get(resource,resource)} × {scaled(val(res,0x1a1))} / {scaled(val(res,0x2f4f))}')
            group='海军' if token==0x2fb1 else category(code)
            # Per-factory 1.20 fixed-point slots. Inactive reserve slots are not producing.
            active=[x/32768 for _,x in slots[:qty] if type(x)==int] if token==0x2fb0 else []
            efficiency=round(sum(active)/qty,4) if qty and len(active)==qty else None
            rows.append([model(mid),qty,val(line,0x35c9),speed,ratio(speed,cost),mid,label,group,
                         efficiency,ratio(speed,qty),progress,cost,pct(progress,cost),len(slots) or None,
                         mios.get(mio),code,val(line,0x8d),val(line,0x1a1),' · '.join(resources),
                         ' · '.join(f'{x:.2f}%' for x in active),val(line,11,11)])
    add('生产线','型号 分配工厂 目标工厂 日产IC 日产量估算 型号ID 工厂类型 类别 生产效率估算% 每厂日产IC 已投入IC 单件成本IC 进度% 槽位数 机构 装备代码 队列顺序 数量原值 资源原值 逐厂效率估算 产线ID',rows)
    for name,idx in [('型号汇总',5),('类别汇总',7)]:
        groups=defaultdict(list)
        for r in rows:groups[r[idx]].append(r)
        summary=[]
        for key,lines in groups.items():
            def total(j):
                return round(sum(r[j] for r in lines),6) if all(r[j] is not None for r in lines) else None
            summary.append([lines[0][0] if idx==5 else key,len(lines),total(1),total(2),total(3),total(4),
                            ratio(total(3),total(1)),key])
        add(name,'型号 产线数 分配工厂 目标工厂 日产IC 日产量估算 每厂日产IC 型号ID' if idx==5 else
            '类别 产线数 分配工厂 目标工厂 日产IC 日产量估算 每厂日产IC 分类键',summary)
    return orgs

@lru_cache(maxsize=4)
def tech_factors(game):
    # Only direct, numeric technology effects. Ignore paths, conditions and AI weights.
    from design_data import LEX
    if not game:return {}
    output=defaultdict(dict)
    for path in (Path(game)/'common/technologies').glob('*.txt'):
        levels=[];before=last=''
        for m in LEX.finditer(path.read_text(encoding='utf-8-sig',errors='replace')):
            token=m[0]
            if token.startswith('#'):continue
            key=before if last=='=' else ''
            if token=='{':levels.append(key)
            elif token=='}':
                if levels:levels.pop()
            elif len(levels)==2 and levels[0]=='technologies' and (key.startswith('production_speed_') or key in MODS['工业与科研']):
                try:value=float(token)
                except ValueError:pass
                else:output[levels[1]][key]=value
            before,last=last,token
    return output

def queue_and_bonus(t,industry,game,loc,add):
    from dossier import val,get,pct
    rows=[]
    for token,v in get(industry,0x2fb2):
        if not isinstance(v,list):continue
        info=get(v,0x284f)
        code=val(info,0x4c1a) or token
        if not code:continue
        location=val(info,0x286d)
        if token=='$4cc1':location=' → '.join(str(x) for _,x in get(v,0x4cc1))
        cost=scaled(val(v,0x2853));progress=scaled(val(v,0x2fac))
        speed=scaled(val(v,0x6e));assigned=val(v,0x35ce) or 0
        rows.append([BUILDINGS.get(code,loc(code)),location,assigned,speed,ratio(speed,assigned),progress,
                     cost,pct(progress,cost),ratio(max(0,cost-progress),speed) if cost and progress is not None else None,
                     val(v,0x1a1),val(v,0x8d),val(v,11,11)])
    add('建造队列','建筑 地点ID 分配民工 日投入IC 每厂日投入 已投入IC 需求IC 进度% 剩余天数估算 数量原值 队列顺序 项目ID',rows)
    add('建筑速度','建筑 队列数 分配民工 日投入IC 每厂日投入',queue_rates(rows))
    tech=tech_factors(game)
    bonuses=[]
    for name,record in get(t,0x285f,0x2e5d):
        if not val(record,0x286c):continue
        for key,value in tech.get(name,{}).items():
            bonuses.append([loc(name),MODS['工业与科研'].get(key,key),round(value*100,5),name,key])
    add('科技加成','科技 修正 加成% 科技代码 修正代码',bonuses)

def queue_rates(rows):
    groups=defaultdict(list)
    for r in rows:groups[r[0]].append(r)
    for name,lines in groups.items():
        factories=sum(r[2] for r in lines)
        daily=None if any(r[2] and r[3] is None for r in lines) else round(sum(r[3] or 0 for r in lines),6)
        yield [name,len(lines),factories,daily,ratio(daily,factories)]

def provinces(locations,prov,states,tag,cores,buildings,add,loc):
    """Each province appears once, including empty map entries. No state buildings allocated to provinces."""
    from dossier import val
    control={s:val(v,0x283f) or val(v,0x283e) for s,v in states}
    overrides={str(p):val(v,0x283f) for p,v in prov if val(v,0x283f)}
    by_id=defaultdict(dict)
    for kind,_,_,pid,level,*_ in buildings:
        if pid is not None:by_id[str(pid)][kind]=level
    kinds=sorted({key for items in by_id.values() for key in items})
    rows=[]
    for pid,s in locations.items():
        if overrides.get(str(pid),control.get(s))!=tag:continue
        items=by_id[str(pid)]
        rows.append([int(pid),str(loc('STATE_'+str(s)))+' #'+str(s),'核心' if s in cores else '非核心',
                     len(items),sum(items.values()),*[items.get(k,0) for k in kinds]])
    add('省份建筑',['省份','地区','范围','建筑种类','等级合计',*kinds],rows)

"""Read-only HOI4 1.20 AI evidence. Keep saved targets separate from observed allocations."""
from collections import defaultdict,Counter
from labels import NAMES

ROLES=dict(infantry='步兵',armor='装甲',motorized='摩托化',mechanized='机械化',mechanized_assault='机械化突击',
           cavalry='骑兵',garrison='守备',suppression='镇压',mountaineers='山地步兵',marines='海军陆战队',
           paratroopers='伞兵',anti_armor='反装甲',rangers_role='游骑兵',hq_role='指挥部',
           mega_heavy_breakthrough_role='巨型突破部队',super_heavy_breakthrough_role='超重型突破部队')
ATTITUDE=dict(allied='盟友',friendly='友善',hostile='敌对',neutral='中立',outraged='愤怒',
              protective='保护',threatened='受威胁')
# Inferred 1.20 identifiers. Keep numeric IDs and never guess unknown or modded entries.
AIR={11:'战斗机',12:'近距支援机',14:'战术轰炸机',15:'战略轰炸机',16:'海军轰炸机',
     17:'运输机',35:'舰载战斗机',38:'舰载海军轰炸机',40:'侦察机'}
DIP_TYPES={1:'敌对',2:'交好',3:'保护',6:'结盟',13:'遏制'}
STRATEGY={**DIP_TYPES,7:'舰艇需求',8:'飞机需求',9:'陆军角色目标',10:'建造需求'}
TRACK={'部队目标':[0],'编制角色':[-1],'生产分配':[0,1],'产线目标':[-1,5],
       '海空需求':[0,1],'建造需求':[0,1]}


def gap(target,current):
    return None if target is None or current is None else target-current


def total(values):
    values=list(values)
    return sum(values) if values and None not in values else None


def extract_ai(t,tag,tables,builds,add,countries=()):
    from dossier import get,val
    block=get(t,0x2b47)
    raw=[];goals={};weapons=[];construction=[]
    for key,row in block:
        if key not in ('$3100','$3a32') or not isinstance(row,list):continue
        kind=val(row,0xe1);target=val(row,11);weight=val(row,0x308);extra=val(row,0x6b)
        other=countries[target-1] if kind in DIP_TYPES and type(target)==int and 0<target<=len(countries) else ''
        raw.append([key[1:].upper(),kind,STRATEGY.get(kind,'未分类'),other,NAMES.get(other,''),target,extra,weight])
        if key!='$3100' or type(weight) not in (float,int):continue
        if kind==9 and isinstance(target,str):goals[target]=weight
        elif kind in (7,8):
            name=AIR.get(target) if kind==8 else None
            weapons.append(['空军' if kind==8 else '海军',target,name,weight])
        elif kind==10:construction.append([target,extra,weight])
    add('战略明细','记录组 类型编号 推定类别 TAG 国家 目标标识 附加目标 战略原值',raw)
    add('海空需求','军种 类型编号 推定机型 需求原值',weapons)
    add('建造需求','建筑类型编号 地点编号 需求原值',construction)
    add('计划记录','计划代码',([name] for _,name in get(block,0x3b9c) if isinstance(name,str)))
    deployed=Counter();templates=defaultdict(list);matches=[]
    for name,count,n,ns,combat,support,coverage,tid in tables['陆军编制'][1]:
        role=val(builds.get(tid),0x37c7)
        if not isinstance(role,str) or not role:role=''
        deployed[role]+=count
        templates[role].append(name or f'#{tid}')
        matches.append([ROLES.get(role,role or '未标记'),role,name,count,n,ns,coverage,combat,support,tid])
    add('编制角色','角色 角色代码 编制 现役师 作战营数 支援数 陆军师齐装率（估算）% 作战营构成 支援连构成 编制ID',matches)
    roles=[]
    for role in dict.fromkeys([*goals,*templates]):
        target=goals.get(role)
        roles.append([role,ROLES.get(role,role or '未标记'),target,deployed[role],gap(target,deployed[role]),
                      len(templates[role]),' · '.join(templates[role])])
    add('部队目标','角色代码 角色 角色目标值 现役师 目标差额 编制数 对应编制',roles)
    lines=[];groups=defaultdict(list);plants=Counter()
    for row in tables['生产线'][1]:
        model,active,wanted,ic,output,mid,plant,category=row[:8]
        groups[plant,category].append(row)
        plants[plant]+=active or 0
        lines.append([model,plant,active,wanted,gap(wanted,active),mid,category,ic,output,row[15],row[-1]])
    add('产线目标','型号 工厂类型 分配工厂 目标工厂 目标差额 型号ID 类别 日产IC 日产量估算 装备代码 产线ID',lines)
    production=[]
    for (plant,category),rows in groups.items():
        active=total(r[1] for r in rows);wanted=total(r[2] for r in rows)
        share=round(100*active/plants[plant],2) if active is not None and plants[plant] else None
        production.append([plant,category,len(rows),active,wanted,gap(wanted,active),share,
                           total(r[3] for r in rows),' · '.join(str(r[0]) for r in rows)])
    add('生产分配','工厂类型 类别 产线数 分配工厂 目标工厂 目标差额 同类工厂占比% 日产IC 生产型号',production)
    attitudes=[]
    for other,row in get(t,0x28e8,0x2e43):
        code=val(row,0x2dd9)
        if other!=tag and isinstance(code,str) and code.startswith('attitude_'):
            attitudes.append([other,NAMES.get(other,''),ATTITUDE.get(code[9:],code[9:]),code])
    add('外交态度','TAG 国家 态度 态度代码',attitudes)

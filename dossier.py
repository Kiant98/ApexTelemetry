"""Read-only HOI4 1.20 binary detail tables. Keep repeated keys and fixed point signs."""
import re,struct
from functools import lru_cache
from collections import defaultdict,Counter
from pathlib import Path
from probe import whole_count
from save_reader import COUNTRY,U16,I32,obj,payload,header,game_date

def read(b,i):
    k=U16(b,i)[0];i+=2
    if k==3:return group(b,i)
    if k in (15,23):
        size=U16(b,i)[0];return b[i+2:i+size+2].decode('utf8','replace'),i+size+2
    if k==14:return bool(b[i]),i+1
    if k==0x29c:return 0,i+8
    if k in (12,20,13,22,0x317,0x167,0x284d):
        if k in (0x167,0x317):return struct.unpack_from('<Q',b,i)[0],i+8
        if k in (12,20):return I32(b,i)[0],i+4
        if k==13:return struct.unpack_from('<q',b,i)[0]/1e6,i+8
    return '$%x'%k,i
def group(b,i):
    a=[]
    while U16(b,i)[0]!=4:
        k,i=read(b,i)
        if U16(b,i)[0]==1:
            v,i=read(b,i+2);a.append((k,v))
        else:a.append((None,k))
    return a,i+2
def child(t,k,default=None):
    if not isinstance(t,list):return default
    return next((v for a,v in t if a==k),default)

def get(t,*keys):
    for k in keys:
        t=child(t,'$%x'%k if type(k)==int else k,[])
    return t

def val(t,*keys):
    v=get(t,*keys)
    return None if isinstance(v,list) else v

def many(t,k):
    return [v for a,v in t if a=='$%x'%k and isinstance(v,list)]

def pct(a,b):
    return round(a*100/b,3) if a!=None and b else None

@lru_cache(maxsize=3)
def resources(game,lang):
    names={};states={}
    if game:
        base=Path(game)
        for f in (base/'history/states').glob('*.txt'):
            s=re.sub(r'#.*','',f.read_text(encoding='utf-8-sig',errors='replace'))
            i=re.search(r'\bid\s*=\s*(\d+)',s);p=re.search(r'\bprovinces\s*=\s*\{([^{}]*)\}',s)
            if i and p:
                states.update({j:int(i[1]) for j in p[1].split() if j.isdigit()})
        for f in (base/'localisation'/('english' if lang=='en' else 'simp_chinese')).rglob('*.yml'):
            text=f.read_text(encoding='utf-8-sig',errors='replace')
            for k,v in re.findall(r'(?m)^\s*([\w.]+):\d*\s*"([^"\n]{1,55})"',text):
                if not any(c in v for c in '$§[]'):names[k]=v
    return names,states

def category(token):
    if any(x in token for x in ('plane','airframe','fighter','bomber','cas_equipment','interceptor','naval_patrol','mothership_equipment')):return '空军'
    if 'tank' in token or 'armored' in token:return '装甲'
    if any(x in token for x in ('ship_','submarine','cruiser','destroyer','carrier','battleship','convoy')):return '海军'
    if 'artillery' in token or 'anti_' in token:return '火炮'
    if 'train' in token or 'motorized' in token:return '运输'
    return '陆军及其他'

def quantities(container):
    out=Counter()
    for v in many(container,0x2f4e):
        ref=val(v,11,11);x=val(v,0x1a1)
        if ref is not None and isinstance(x,(float,int)):out[ref]+=round(x*10,6)
    return out

def allocate_units(groups):
    """Reconcile each model's rounded total with its distribution across units.
    Only fractional allocations need adjustment. Stable ties follow save order.
    """
    import math
    by_model=defaultdict(list)
    for q in groups:
        for mid,n in q.items():
            base=math.floor(n)
            q[mid]=base
            if n!=base:by_model[mid].append((q,n-base))
    for mid,parts in by_model.items():
        base=sum(q[mid] for q,_ in parts)
        remainder=whole_count(round(base+math.fsum(frac for _,frac in parts),6))-base
        for q,_ in sorted(parts,key=lambda pair:-pair[1])[:remainder]:
            q[mid]+=1


def extract(path,tag,game='',lang='zh'):
    b=payload(path)[0];found=list(COUNTRY.finditer(b))
    if not found:raise ValueError('详细解码需要 HOI4 1.20 二进制存档')
    match=next((m for m in found if m[1]==tag.encode()),None)
    if not match:raise ValueError('此日期没有 '+tag+' 的国家记录')
    t=group(b,match.start()+11)[0]
    names,locations=resources(str(game),lang)
    def loc(x):
        return names.get(x,x)
    def ref(t):return val(t,11,11)
    def root(k,start=0):
        i=b.find(obj(k),start,found[0].start())
        if i<0:raise ValueError(f'未找到区块 {k:x}，请核对存档版本')
        return read(b,i+4)
    prov,end=root(0x2830)
    states,end=root(0x2e3b,end)
    equipment,end=root(0x2f5a,end)
    templates,end=root(0x3439,end)
    doctrines,_=root(0x35f9,end)
    tables={}
    def add(key,cols,rows):
        tables[key]=[cols.split() if isinstance(cols,str) else cols,list(rows)]
    models={ref(v):(k,v) for k,v in equipment if k and isinstance(v,list)}
    industry=get(t,0x2fb4)
    stock=quantities(get(industry,0x2f5a))
    for mid in stock:stock[mid]=whole_count(round(stock[mid],6))
    mios={ref(v):val(v,27) or loc(k) for k,v in get(industry,0x4ada) if isinstance(v,list)}
    def model(i):
        k,v=models.get(i,('未知型号',[]))
        return val(v,27) or loc(k)
    def parts(i):
        return ' · '.join(str(loc(v)) for _,v in get(models.get(i,('',[]))[1],0x3b6b) if isinstance(v,str))
    def equipment_list(q):
        return ' · '.join(f'{model(i)} × {n}' for i,n in q.items() if n)
    def display(v,key):
        return val(v,key,0x38e1) or '#'+str(val(v,key,0x38e3) or ref(v) or '—')
    army=Counter();navy=Counter();air=Counter()
    builds={ref(v):v for v in many(templates,0x2f50)}
    from army_equipment import requirements,template_need,division_coverage
    unit_needs=requirements(game)
    codes={mid:k for mid,(k,_) in models.items()}
    needs={};coverage=defaultdict(list)
    forces=get(t,0x2faa)
    divisions=[];counts=Counter();sources=Counter();assigned=defaultdict(Counter)
    loadouts=[]
    for v in many(forces,0x1d7):
        i=val(v,0x3142,11);counts[i]+=1
        q=quantities(get(v,0x2f4e));loadouts.append(q)
        mp=[]
        for k in (0x36fb,0x36fc):
            groups=many(get(v,0x36fa,k),0x308)
            mp.append(sum(val(a,0x308) or 0 for a in groups) if groups else None)
            if k==0x36fb:
                for a in groups:sources[val(a,0x2a02) or '未知']+=val(a,0x308) or 0
        if i not in needs:needs[i]=template_need(builds.get(i),unit_needs)
        pair=division_coverage(q,codes,needs[i]) if isinstance(child(v,'$2f4e'),list) else None
        coverage[i].append(pair)
        ready,required=pair or (None,None)
        divisions.append([val(builds.get(i),27),display(v,0x3904),*mp,pct(*mp),pct(ready,required),
                          whole_count(ready),whole_count(required),val(v,0x286d),val(v,0x2e9a),'',i])
    allocate_units(loadouts)
    for row,q in zip(divisions,loadouts):
        army.update(q);assigned[row[-1]].update(q)
        row[-2]=equipment_list(q)
    def equipped(pairs):
        if not pairs or None in pairs:return None
        return pct(sum(a for a,b in pairs),sum(b for a,b in pairs))
    from design_data import unit_keys,unit_label
    def unit_name(k):return unit_label(k,names,lang)
    def battalions(v,k):
        return ' · '.join(f'{unit_name(a)} × {n}' for a,n in Counter(unit_keys(get(v,k))).items())
    add('陆军编制','编制 现役师 作战营数 支援数 作战营构成 支援连构成 陆军师齐装率（估算）% 编制ID',
        ([val(v,27),counts[i],len(get(v,0x2fa3)),len(get(v,0x2f9c)),battalions(v,0x2fa3),battalions(v,0x2f9c),equipped(coverage[i]),i] for i,v in builds.items() if counts[i] or val(v,0x289a)==tag))
    add('陆军明细','编制 师名或序号 实员 应有 人员满编率% 陆军师齐装率（估算）% 有效实装 估算应配 省份 经验原值 装备明细 编制ID',divisions)
    add('编制装备','编制ID 型号ID 装备代码 型号 实装数量',
        ([tid,mid,models.get(mid,('',[]))[0],model(mid),round(amount,6)]
         for tid,gear in assigned.items() for mid,amount in gear.items() if amount))
    add('兵员来源','人员来源国 现役陆军人数 占比%',([k,v,pct(v,sum(sources.values()))] for k,v in sources.most_common()))
    fleets=[];ships=[]
    for fleet in many(forces,0x3b34):
        for force in many(fleet,0x3b35):
            pair=[val(fleet,27),val(force,27)]
            units=many(force,0x28a0);now=need=0
            for ship in units:
                q=quantities(get(ship,0x2f4e));i=next(iter(q),None)
                if i is not None:navy[i]+=1
                a=val(ship,0x283c);r=val(ship,0x2970);now+=a or 0;need+=r or 0
                ships.append([model(i),{'$2f8d':'潜艇','$2f8f':'航空母舰'}.get(val(ship,0x2fe3),loc(val(ship,0x2fe3))),display(ship,0x3c8c),a,r,pct(a,r),val(ship,0x2e9a),*pair,parts(i),i])
            fleets.append([*pair,len(units),now,need,pct(now,need),val(force,0x286d)])
    add('特遣舰队','舰队 特遣舰队 舰艇数 舰员 应有舰员 满编率% 省份',fleets)
    add('舰船','型号 舰种 舰名或序号 舰员 应有舰员 满编率% 经验原值 舰队 特遣舰队 模块 型号ID',ships)
    end=b.find(b'\4\0\4\0'+obj(0x2a7d),found[-1].start())
    start=b.find(obj(0x2fd7),end) if end>=0 else -1
    if start<0:raise ValueError('未识别空军区块')
    stop=b.find(obj(0x2916),start)
    j=b.find(b'\x0f\0\3\0'+tag.encode()+b'\1\0\3\0',start,stop)
    wings=[];wing_models=[];squadrons=[]
    if j>=0:
        for group_ in many(group(b,j+11)[0],0x2fd8):
            for v in many(group_,0x2fb5):
                q=quantities(get(v,0x2f4e))
                unit=val(group_,0x2fe3) or ''
                if unit in ('guided_missile','explosive_ammo','nuclear_missile','ballistic_missile'):continue
                squadrons.append((v,unit,group_,q))
    allocate_units(q for _,_,_,q in squadrons)
    for v,unit,group_,q in squadrons:
        n=sum(q.values())
        air.update(q)
        small=unit in ('$4bd9','$2a1d','$2fa0','scout_plane','maritime_patrol_plane') or unit.startswith('cv_')
        need=10 if small and n<=10 else 100
        wings.append([val(v,27) or ref(v),n,need,pct(n,need),val(v,0x283c),val(v,0x2e9a),equipment_list(q),ref(group_),val(v,0x2a02)])
        wing_models.extend([len(wings)-1,mid,num] for mid,num in q.items() if num)
    add('空军编队','联队 已部署 估算编制 估算满编率% 人力 经验原值 型号明细 编队组ID 所属国',wings)
    add('联队机型','联队行号 型号ID 已部署',wing_models)
    from industry_data import production,queue_and_bonus
    orgs=production(industry,models,model,mios,add)
    queue_and_bonus(t,industry,game,loc,add)
    rows=[]
    for i in sorted(set(stock)|set(army)|set(navy)|set(air)):
        k,v=models.get(i,('未知',[]));match=re.match(r'(.+?)_(\d+)$',k)
        kind,level=match.groups() if match else (k,None)
        used=round(army[i]+navy[i]+air[i],6)
        if not (stock[i] or used):continue
        rows.append(['空军' if air[i] else '海军' if navy[i] else category(k),loc(kind),level,model(i),round(stock[i],6),used,round(stock[i]+used,6),val(v,0x306d),val(v,0xee),parts(i),mios.get(val(v,0x4ad7,11)),k,i])
    cols='大类 类别 等级 型号 库存 已部署 合计 来源国 改型 模块 研发机构 装备代码 型号ID'
    add('装备型号',cols,rows)
    for key,kind in [('飞机型号','空军'),('舰艇型号','海军')]:
        add(key,cols,[r for r in rows if r[0]==kind and r[11]!='convoy_1'])
    from service_data import army_type,ship_type,air_type
    kinds={r[-1]:r[1] for r in ships if r[1]}
    index=[]
    for r in tables['陆军编制'][1]:
        kind=army_type(unit_keys(get(builds[r[-1]],0x2fa3)),unit_name)
        index.append(['army',kind,r[0],r[-1],''])
    for mid in (set(air)|set(navy)|set(stock)|{r[5] for r in tables['生产线'][1]}):
        code,design=models.get(mid,('',[]))
        if mid in kinds or (mid not in air and category(code)=='海军' and 'convoy' not in code):
            kind=kinds.get(mid) or ship_type(code,[m for _,m in get(design,0x3b6b) if isinstance(m,str)])
            index.append(['navy',kind,model(mid),mid,code])
        elif mid in air or category(code)=='空军':
            index.append(['air',air_type(code),model(mid),mid,code])
    add('军种分类','军种 类型 名称 ID 装备代码',index)
    add('军工机构','机构 规模 资金原值 特质数 特质 关联产线 机构代码 ID',
        ([mios[ref(v)],val(v,0x2f),val(v,0x4ad9),len(many(v,0x38a4)),' · '.join(str(loc(val(a,0x2e8e))) for a in many(v,0x38a4)),orgs[ref(v)],k,ref(v)]
        for k,v in get(industry,0x4ada) if isinstance(v,list) and not k.startswith('DEBUG_')))
    add('机构与型号','军工机构 型号 关联计数原值 型号ID 机构代码',
        ([mios[ref(v)],model(val(a,0x2f4e,11)),val(a,0xf0,0x2faa),val(a,0x2f4e,11),k]
         for k,v in get(industry,0x4ada) if isinstance(v,list) and not k.startswith('DEBUG_')
         for a in many(v,0x2835) if val(a,0x2f4e,11)!=None))
    doc=[]
    for _,d in get(doctrines,0x2d49):
        if val(d,0x289a)!=tag:continue
        for _,branch in get(d,0x2e61):
            for _,v in get(branch,0x4184) or [(None,[])]:
                doc.append([{'land':'陆军','air':'空军','naval':'海军','special_forces':'特种部队'}.get(val(branch,0x2e61),val(branch,0x2e61)),loc(val(branch,0x4187)),loc(val(v,0x418a)),val(v,0x4182),val(v,0x418c),val(v,0x418e),val(v,0x418a)])
    add('学说','军种 总学说 分支 等级 掌握进度原值 418E原值 分支代码',doc)
    fired=b.find(obj(0x4ba2),0,found[0].start())
    add('全局一次性事件','事件ID 本地化标题',([v,loc(str(v)+'.t')] for k,v in (read(b,fired+4)[0] if fired>=0 else []) if k=='$b'))
    from design_data import design_tables
    design_tables(str(game),add,tables,models,builds,get,val,loc,unit_name)
    infrastructure(t,states,prov,tag,tables,add,locations,loc)
    from ai_intent import extract_ai
    extract_ai(t,tag,tables,builds,add,[r[1].decode() for r in found])
    planes=sum(x[1] for x in wings);target=sum(x[2] or 0 for x in wings)
    people=sum(x[3] for x in fleets);required=sum(x[4] for x in fleets)
    meta=header(b)
    return dict(tag=tag,date=meta.get('date'),tables=tables,
        summary=dict(wings=len(wings),planes=planes,plane_need=target,air_fill=pct(planes,target),
        aircraft=round(sum(x[6] for x in tables['飞机型号'][1]),6),fleets=len(many(forces,0x3b34)),
        tasks=len(fleets),ships=len(ships),crew=people,crew_need=required,navy_fill=pct(people,required),
        divisions=len(divisions),army_equipment=equipped([p for pairs in coverage.values() for p in pairs]),map_loaded=bool(locations)))

def infrastructure(t,states,prov,tag,tables,add,locations,loc):
    cores={v for _,v in get(t,0x3361)}
    from industry_data import BUILDINGS,provinces,PLANTS
    districts=[];buildings=[];totals=defaultdict(Counter)
    by_state=defaultdict(list)
    for p,v in prov:
        if str(p) in locations:by_state[locations[str(p)]].append((p,v))
    for s,v in states:
        owner=val(v,0x283e)
        controller=val(v,0x283f) or owner
        controlled=controller==tag
        blocks=[(p,b) for p,b in by_state[s] if (val(b,0x283f) or controller)==tag]
        if not controlled and not blocks:continue
        zone='核心' if s in cores else '非核心'
        name=str(loc('STATE_'+str(s)))+' #'+str(s)
        last=val(v,0x3c94)
        date=game_date(last) if isinstance(last,int) and last>0 else None
        if controlled:
            districts.append([name,zone,owner,val(v,0x3635,0x2a12),val(v,0x3635,0x2de4),val(v,0x3635,0x2fe8),val(v,0x32e1,0x3d6c),val(v,0x32e1,0x32e1),date])
            blocks.insert(0,(None,v))
        for p,block in blocks:
            for k,u in get(block,0x2f59):
                level=val(u,0x286c);ok=val(u,0x4880);damage=val(u,0x487f)
                if level==None:continue
                hit=level-ok if ok is not None else None
                kind=BUILDINGS.get(k,loc(k))
                buildings.append([kind,name,zone,p,level,ok,hit,damage,date,k])
                r=totals[kind];r['总']+=level;r[zone]+=level;r['可用']+=ok or 0;r['损']+=hit or 0;r['点']+=damage or 0
                r[zone+'损']+=hit or 0
    provinces(locations,prov,states,tag,cores,buildings,add,loc)
    if districts:
        for name in PLANTS:totals[name]
    add('建筑汇总','建筑 数量或等级 核心 非核心 完好 受损等级 核心受损 非核心受损 损伤原值',
        ([k,r['总'],r['核心'],r['非核心'],r['可用'],r['损'],r['核心损'],r['非核心损'],round(r['点'],6)]
         for k,r in sorted(totals.items(),key=lambda item:PLANTS.index(item[0]) if item[0] in PLANTS else 3)))
    add('建筑分布','建筑 地区 范围 省份 等级 完好 受损等级 损伤原值 地区上次轰炸 代码',buildings)
    add('受损建筑','建筑 地区 范围 省份 等级 完好 受损等级 损伤原值 地区上次轰炸 代码',[r for r in buildings if r[6] or r[7]])
    add('地区人口','地区 范围 所属国 总人口 平民人口 人力估值 顺从度 抵抗度 上次轰炸',districts)
    add('人口汇总','范围 地区数 总人口 平民人口 人力估值',([z,len(rows),*[sum(x[i] or 0 for x in rows) for i in range(3,6)]] for z in ('核心','非核心') for rows in [[x for x in districts if x[1]==z]]))

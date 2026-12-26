"""Read base and module attributes from the local installation, without simulating combat."""
from functools import lru_cache
from pathlib import Path
import re

# Binary identifiers in the regiment and support slots of HOI4 1.20 templates.
# Do not remap these tokens in unrelated save blocks.
UNIT_TOKENS={
    '$2780':'cavalry','$2781':'infantry','$2782':'artillery',
    '$2f86':'anti_air','$2f87':'anti_tank','$2f89':'mechanized','$2f8a':'motorized',
    '$2fa4':'recon','$35ee':'mountaineers','$3772':'marine',
}
UNIT_NAMES={
    'cavalry':('骑兵','Cavalry'),'infantry':('步兵','Infantry'),
    'artillery':('火炮支援连','Support Artillery'),'anti_air':('防空炮支援连','Support Anti-Air'),
    'anti_tank':('反坦克炮支援连','Support Anti-Tank'),'mechanized':('机械化步兵','Mechanized Infantry'),
    'motorized':('摩托化步兵','Motorized Infantry'),'recon':('骑兵侦察分队','Cavalry Recon Detachment'),
    'mountaineers':('山地步兵','Mountaineers'),'marine':('海军陆战队','Marines'),
    'bus':('移动总部巴士','Mobile headquarters bus'),
}

def unit_keys(entries):
    return (UNIT_TOKENS.get(k,k) for k,_ in entries)

def unit_label(key,names,lang):
    if key in names:return names[key]
    if key in UNIT_NAMES:return UNIT_NAMES[key][lang=='en']
    if str(key).startswith('$'):return 'Unidentified unit' if lang=='en' else '未识别营连'
    return key

STATS=dict(year='年份',manpower='人力',maximum_speed='最大速度',max_strength='强度',max_organisation='组织度',
    naval_speed='航速',naval_range='航程',reliability='可靠性',build_cost_ic='生产成本',armor_value='装甲',
    air_attack='对空攻击',air_defence='空中防御',air_range='航程',air_agility='机动',air_bombing='轰炸',
    naval_strike_attack='对舰攻击',air_ground_attack='对地攻击',defense='防御',breakthrough='突破',
    hard_attack='硬攻',soft_attack='软攻',ap_attack='穿甲',sub_detection='对潜探测',surface_detection='水面探测',
    lg_attack='轻炮攻击',hg_attack='重炮攻击',torpedo_attack='鱼雷攻击',anti_air_attack='防空攻击',
    supply_consumption='补给消耗',training_time='训练时间',combat_width='战斗宽度')
BLOCKS={'add_stats':'增加','multiply_stats':'倍率修正','add_average_stats':'平均修正','dismantle_cost_ic':'拆解'}
LEX=re.compile(r'#[^\r\n]*|"(?:\\.|[^"\\])*"|[\w.+-]+|[{}=]')

def parse(text,out):
    levels=[];before=last=''
    for m in LEX.finditer(text):
        t=m[0]
        if t.startswith('#'):continue
        key=before if last=='=' else ''
        if t=='{':levels.append(key)
        elif t=='}':
            if levels:levels.pop()
        elif key and (len(levels)==2 or len(levels)==3 and levels[-1] in BLOCKS):
            try:value=float(t)
            except ValueError:pass
            else:
                if key in STATS or len(levels)==3:
                    label=STATS.get(key,key)
                    if len(levels)==3:label=BLOCKS[levels[-1]]+'·'+label
                    out.setdefault(levels[1],{})[label]=value
        before,last=last,t

@lru_cache(maxsize=3)
def definitions(game):
    out={}
    if game:
        base=Path(game)/'common/units'
        for p in [base,base/'equipment',base/'equipment/modules']:
            for f in sorted(p.glob('*.txt')):
                parse(f.read_text(encoding='utf-8-sig',errors='replace'),out)
    return out

def summary(values):
    return ' · '.join(f'{k} {v:g}' for k,v in values.items())

def design_tables(game,add,tables,models,builds,get,val,loc,unit_name):
    stats=definitions(game)
    seen=set();battalions=[]
    for r in tables['陆军编制'][1]:
        v=builds[r[-1]]
        for slot in (0x2fa3,0x2f9c):
            for k in unit_keys(get(v,slot)):
                if (r[-1],k) in seen:continue
                seen.add((r[-1],k));s=stats.get(k,{})
                battalions.append([r[0],unit_name(k),s.get('人力'),s.get('战斗宽度'),s.get('组织度'),s.get('补给消耗'),summary(s),k])
    add('营连参数','编制 营连 单位人力 宽度 组织度 补给消耗 基础属性 代码',battalions)
    for name,kind in [('舰船参数','海军'),('飞机参数','空军')]:
        rows=[]
        for r in tables['装备型号'][1]:
            if r[0]!=kind or r[-2]=='convoy_1':continue
            k,v=models[r[-1]];s=stats.get(k,{})
            modules=[]
            for slot,part in get(v,0x3b6b):
                if not isinstance(part,str):continue
                modules.append(f'{loc(part)} [{slot}] '+summary(stats.get(part,{})))
            rows.append([r[3],s.get('年份'),s.get('生产成本'),s.get('航程'),s.get('可靠性'),summary(s),'\n'.join(modules),k,r[-1]])
        add(name,'型号 年份 基础成本 基础航程 可靠性 基础属性 模块参数 装备代码 型号ID',rows)

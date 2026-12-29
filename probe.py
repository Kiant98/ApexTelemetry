"""Single field dictionary drives the HOI4 probe, SQLite columns and labels."""
from pathlib import Path
import re

FIELDS = {}
def group(section, lines):
    for line in lines.strip().splitlines():
        key, label, var = line.split()
        FIELDS[key] = (section, label, var)

group("国情", """
AI AI控制 $ai
MAJOR 主要国家 $major
WAR 参战 $war
CAP 已投降 $cap
STAB 稳定度% stability
SUP 战争支持度% has_war_support
SURRENDER 投降进度% surrender_progress
PP 政治点数 political_power
CP 指挥点数 command_power
SLOTS 科研槽 amount_research_slots
TECH 已研究科技 num_researched_technologies
STATES 控制地区 num_of_controlled_states
""")
group("工业与资源", """
CIV 民用工厂数量 num_of_civilian_factories
MIL 军用工厂数量 num_of_military_factories
DOCK 海军船坞数量 num_of_naval_factories
CIV_AV 可用民用工厂数量 num_of_available_civilian_factories
MIL_AV 可用军用工厂数量 num_of_available_military_factories
DOCK_AV 可用海军船坞数量 num_of_available_naval_factories
INFRA 累计基建等级 $infra
ENERGY 能源满足率% energy_ratio
STEEL 钢余量 resource@steel
OIL 石油余量 resource@oil
RUBBER 橡胶余量 resource@rubber
ALU 铝余量 resource@aluminium
TUNG 钨余量 resource@tungsten
CHROME 铬余量 resource@chromium
""")
group("军力与目标", """
DIV 部队数量（师） num_divisions
WANT AI目标部队数量（师） $want
IRR AI非理性值 $irr
MP 全部人力（k） manpower_k
MP_AV 可用人力（k） max_available_manpower_k
MP_MAX 人力上限（k） max_manpower_k
DEPLOY 已部署人力（k） deployed_total_manpower_k
LAND 陆军人力（k） deployed_army_manpower_k
AIR 空军人力（k） deployed_airforce_manpower_k
NAVY 海军人力（k） deployed_navy_manpower_k
QUEUE 训练队列人力 amount_manpower_in_deployment_queue
LOSS 战争伤亡（k） casualties_k
ALL_PLANES 部署飞机 num_deployed_planes
SHIPS 舰船 num_ships
SUBS 潜艇 num_ships_with_type@submarine
CARRIERS 航母 num_ships_with_type@carrier
AXP 陆军经验 army_experience
NXP 海军经验 navy_experience
FXP 空军经验 air_experience
""")
group("燃油与运输", """
FUEL 燃油比例% fuel_ratio
FUEL_K 燃油（k） fuel_k
MAX_FUEL_K 燃油容量（k） max_fuel_k
CONVOY 运输船库存 num_equipment@convoy
THREAT 运输威胁% convoy_threat
TRAINS 火车库存 num_equipment@train_equipment
TRAIN_NEED 火车需求 $train
TRUCK_NEED 卡车需求 $truck
HUBS 补给节点 num_of_supply_nodes
""")
for prefix, label, archetype in [
    ('INF','步兵装备','infantry_equipment'), ('ART','火炮','artillery_equipment'),
    ('MOT','卡车','motorized_equipment'), ('SUPPORT','支援装备','support_equipment'),
    ('AA','防空炮','anti_air_equipment'), ('AT','反坦克炮','anti_tank_equipment'),
    ('MECH','机械化装备','mechanized_equipment'),('AC','装甲车','armored_car_equipment'),
    ('AMPH','两栖机械化装备','amphibious_mechanized_equipment'),
    ('ROCKET','火箭炮','rocket_artillery_equipment'),('MRL','自行火箭炮','motorized_rocket_equipment'),
    ('LT','轻型坦克底盘','light_tank_chassis'),('MT','中型坦克底盘','medium_tank_chassis'),
    ('HT','重型坦克底盘','heavy_tank_chassis'),('MODERN','现代坦克底盘','modern_tank_chassis'),
    ('SH','超重坦克底盘','super_heavy_tank_chassis'),('AMT','两栖坦克底盘','amphibious_tank_chassis'),
    ('HELI','直升机','helicopter_equipment')]:
    for suffix, kind, var in [('', '库存', 'num_equipment'), ('_USED','现役','num_equipment_in_armies'),
                              ('_NEED','应配','num_target_equipment_in_armies')]:
        FIELDS[prefix+suffix] = ('装备',label+kind,var+'@'+archetype)
for key,label,token in [
    ('SMALL','小型机身','small_plane_airframe'),('MEDIUM','中型机身','medium_plane_airframe'),
    ('LARGE','大型机身','large_plane_airframe'),('TRANSPORT','运输机','transport_plane_equipment'),
    ('RAILGUN','列车炮','railway_gun_equipment'),('MISSILE','制导导弹','guided_missile_equipment')]:
    FIELDS[key]=('装备',label+'库存','num_equipment@'+token)
# These two values only appear in historical Apex Phase 1 calibration records.
FIELDS['TANK'] = ('旧版校准','中坦库存',None)
FIELDS['TANK_USED'] = ('旧版校准','中坦现役',None)
from save_reader import METRICS
from catalog import augment,category
augment(FIELDS)
FIELDS.update(LAND_DOCTRINE=('军力与目标','陆军学说等级','land_doctrine_level'),FOREIGN_MP=('人力','外援驻军人力','foreign_manpower'),BOMB_STATES=('工业','近30日遭战略轰炸地区数','$bombed'))
SAVE_KEYS={k:(k if k in ('DIV','SHIPS','STATES') else 'SAVE_'+k) for k in METRICS}
for raw,key in SAVE_KEYS.items():
    if key not in FIELDS:FIELDS[key]=('存档',{'MIL':'辖区军用工厂数量','CIV':'辖区民用工厂数量'}.get(raw,METRICS[raw]),None)
NET_KEYS=[k[:-5] for k in FIELDS if k.endswith('_NEED') and k[:-5]+'_USED' in FIELDS and k[:-5] in FIELDS]
for key in NET_KEYS:
    FIELDS[key+'_NET']=('装备',FIELDS[key][1][:-2]+'余缺',None)
FIELDS['ARMY_EQUIP_RATE']=('军力与目标','陆军师齐装率%',None)
def balances(d):
    from army_equipment import probe_coverage
    pair=probe_coverage(d,NET_KEYS)
    if pair:d['ARMY_EQUIP_RATE']=pair[0]/pair[1]
    for k in NET_KEYS:
        stock,used,need=d.get(k),d.get(k+'_USED'),d.get(k+'_NEED')
        if None not in (stock,used,need):d[k+'_NET']=round(stock+used-need,8)
    return d
# Probe logs and saves may contain signed fractional equipment. Keep those
# values in storage and convert only a country snapshot, never an aggregate.
COUNT_KEYS=set("""DIV WANT SHIPS SUBS CARRIERS ALL_PLANES BATTALIONS FOES
    CIV MIL DOCK CIV_AV MIL_AV DOCK_AV STATES INFRA HUBS TECH SLOTS BOMB_STATES
    TRAINS CONVOY TRAIN_NEED TRUCK_NEED TANK TANK_USED""".split())
COUNT_KEYS.update(k for k,(group,_,_) in FIELDS.items()
                  if group=='装备' or k.startswith(('OUT_','BUILT_')))


def whole_count(value):
    """Nearest whole unit, halves away from zero (also SQLite round)."""
    if not isinstance(value,float):return value
    return int(value+0.5) if value>=0 else -int(-value+0.5)


def count_sample(d,retain_raw=False,metrics=None):
    """Prepare a decoded snapshot. Compute fractional rates before rounding."""
    # Fast path for long multi-country comparisons requesting just a few
    # independent counters. Net and coverage depend on other fields.
    if metrics is not None and not retain_raw and not any(k=='ARMY_EQUIP_RATE' or k.endswith('_NET') for k in metrics):
        for key in metrics:
            if key in COUNT_KEYS and key in d:d[key]=whole_count(d[key])
        return d
    balances(d)
    raw={}
    for key in COUNT_KEYS.intersection(d):
        value=d[key]
        if isinstance(value,float):
            d[key]=whole_count(value)
            if retain_raw and value!=d[key]:raw[key]=value
    # A displayed balance must equal the sum of its displayed components.
    for k in NET_KEYS:
        net=k+'_NET'
        if net not in d:continue
        stock,used,need=d.get(k),d.get(k+'_USED'),d.get(k+'_NEED')
        if None in (stock,used,need):continue
        value=stock+used-need
        if retain_raw and value!=d[net]:raw.setdefault(net,d[net])
        d[net]=value
    if raw:d['raw_counts']=raw
    return d


CATEGORIES={k:category(k,g,l) for k,(g,l,v) in FIELDS.items()}
DIP = dict(prepare_for_war='备战',declare_war='宣战',conquer='征服',invade='登陆',
           antagonize='敌对',befriend='交好',protect='保护',alliance='结盟',contain='遏制',
           support='支持',send_volunteers_desire='志愿军')
BASE_DIP=tuple(DIP)
EXTRA_DIP=dict(consider_weak='视为弱国',ignore='忽视',ignore_claim='忽视宣称',influence='施加影响',
               occupation_policy='占领政策',dont_defend_ally_borders='不防守盟国边界',
               force_defend_ally_borders='强制防守盟国边界',activate_crypto='启用破译',decrypt_target='破译目标')
ATTITUDES=dict(allied='盟友权重',friendly='友善权重',hostile='敌对权重',neutral='中立权重',
               outraged='愤怒权重',protective='保护权重',threatened='受威胁权重')
DIP.update(EXTRA_DIP)
DIP.update({f'attitude_{k}_weight':name for k,name in ATTITUDES.items()})
# Compact fixed wire keys keep both log records below the engine's line budget.
EXTRA_WIRE=dict(zip('ABCDEFGHIJKLMNOP',(*EXTRA_DIP,*(f'attitude_{k}_weight' for k in ATTITUDES)),strict=True))
TARGETS = 'GER SOV ENG USA JAP ITA FRA CHI'
NAME = 'apex_telemetry'
DESCRIPTOR = '''version="1.6.0"
tags={ "Utilities" }
name="Apex Telemetry - Observer"
supported_version="1.20.*"
'''

def make_probe(targets=TARGETS, interval='daily', diplomacy='weekly'):
    tags = list(dict.fromkeys(targets.upper().split()))
    if len(tags)>30 or any(not re.fullmatch('[A-Z][A-Z0-9]{2}',t) for t in tags):
        raise ValueError('目标请用空格分隔的三位国家代码，最多 30 个')
    if interval not in ('daily','weekly','monthly') or diplomacy not in ('daily','weekly','monthly'):
        raise ValueError('Invalid sample rate')
    flags = dict(ai='is_ai',major='is_major',war='has_war',cap='has_capitulated')
    body=['set_temp_variable = { axt_infra = 0 }',
          'set_temp_variable = { axt_bombed = 0 }',
          'every_controlled_state = { add_to_temp_variable = { axt_infra = building_level@infrastructure } if = { limit = { days_since_last_strategic_bombing < 30 } add_to_temp_variable = { axt_bombed = 1 } } }',
          'set_temp_variable = { axt_foes = 0 }',
          'if = { limit = { has_war = yes } every_enemy_country = { add_to_temp_variable = { axt_foes = 1 } log = "AXT1 E TAG=[PREV.GetTag] TO=[This.GetTag] |END" } }']
    for k,t in flags.items():
        body += [f'set_temp_variable = {{ axt_{k} = 0 }}',
                 f'if = {{ limit = {{ {t} = yes }} set_temp_variable = {{ axt_{k} = 1 }} }}']
    for k in ('truck','train'):
        body.append(f'get_supply_vehicles_temp = {{ var = axt_{k} type = {k} need = yes }}')
    body += ['set_temp_variable = { axt_want = -1 }','set_temp_variable = { axt_irr = -1 }',
             'if = { limit = { is_ai = yes } set_temp_variable = { axt_want = ai_wants_divisions } set_temp_variable = { axt_irr = ai_irrationality } }']
    groups={}
    for k,(group_name,_,v) in FIELDS.items():
        if v: groups.setdefault(group_name,[]).append(f'{k}=[?{v.replace("$","axt_")}]')
    packets=[]
    for items in groups.values():
        part=[]
        for field in items:
            if part and (len(part)>=9 or len(' '.join(part+[field]))>560):
                packets.append(part);part=[]
            part.append(field)
        if part:packets.append(part)
    for i,parts in enumerate(packets,1):
        suffix=' |[This.GetName]|[This.GetRulingIdeology]|[This.GetFactionName]' if i==len(packets) else ''
        body.append(f'log = "AXT1 S TAG=[This.GetTag] PART={i}/{len(packets)} '+ ' '.join(parts)+suffix+'|END"')
    rel=[]
    for t in tags:
        data=' '.join(f'{k}=[?ai_strategy_{k}@{t}]' for k in BASE_DIP)
        extra=' '.join(f'{short}=[?ai_{"" if k.startswith("attitude_") else "strategy_"}{k}@{t}]' for short,k in EXTRA_WIRE.items())
        rel.extend([f'if = {{ limit = {{ NOT = {{ tag = {t} }} country_exists = {t} }}',
                    f'    log = "AXT1 X TAG=[This.GetTag] TO={t} {extra} |END"',
                    f'    log = "AXT1 D TAG=[This.GetTag] TO={t} {data} |END"', '}'])
    hooks={interval:body}
    if rel:
        hooks.setdefault(diplomacy,[]).extend(['if = { limit = { is_ai = yes }']+['    '+x for x in rel]+['}'])
    # on_daily/weekly/monthly already execute at country scope. No world loop.
    out=['# Apex Telemetry 1.6.0 | country scope | observer only','on_actions = {']
    for hook,code in [('on_declare_war','DECLARE'),('on_war_relation_added','JOIN'),('on_capitulation','CAPITULATE'),('on_peaceconference_ended','CONFERENCE')]:
        target='' if code=='CONFERENCE' else ' TO=[From.GetTag]'
        out.append(f'    {hook} = {{ effect = {{ log = "AXT1 W TAG=[Root.GetTag] ACTION={code}{target} |END" }} }}')
    for freq,lines in hooks.items():
        out += [f'    on_{freq} = {{','        effect = {','            if = {','                limit = { exists = yes }']
        out += ['                '+x for x in lines]
        out += ['            }','        }','    }']
    return '\n'.join(out+['}',''])

def install(folder,targets=TARGETS,interval='daily',diplomacy='weekly',register=True):
    code=make_probe(targets,interval,diplomacy)
    root=Path(folder)/NAME
    path=root/'common'/'on_actions'/'apex_telemetry.txt'
    desc=root/'descriptor.mod'
    reg=root.with_suffix('.mod')
    if (desc.exists() and 'Apex Telemetry - Observer' not in desc.read_text(encoding='utf-8-sig')) or (path.exists() and not path.read_text(encoding='utf-8-sig').startswith('# Apex Telemetry ')):
        raise FileExistsError('同名目录已有其他内容，请先检查 '+str(root))
    if register and reg.exists() and 'Apex Telemetry - Observer' not in reg.read_text(encoding='utf-8-sig'):
        raise FileExistsError(reg)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(code,encoding='utf-8')
    tokens=root/'common'/'synchronized_dynamic_tokens'/'apex_telemetry.txt'
    tokens.parent.mkdir(parents=True,exist_ok=True)
    tokens.write_text("amphibious_mechanized_equipment amphibious_tank_chassis guided_missile_equipment helicopter_equipment large_plane_airframe modern_tank_chassis motorized_rocket_equipment railway_gun_equipment rocket_artillery_equipment super_heavy_tank_chassis train_equipment transport_plane_equipment".replace(" ","\n")+"\n",encoding="utf8")
    desc.write_text(DESCRIPTOR, encoding='utf-8')
    if register:
        reg.write_text(DESCRIPTOR+f'path="{root.resolve().as_posix()}"\n',encoding='utf-8')
    return path

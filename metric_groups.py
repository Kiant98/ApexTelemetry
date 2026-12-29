"""Display paths for long selectors. Item values stay in the original combo model."""
import re
from catalog import PRODUCTION
from probe import FIELDS


def equipment_group(code):
    if code in ('fighter','heavy_fighter','cas','naval_bomber','tactical_bomber','strategic_bomber',
                'air_transport','interceptor','maritime_patrol_plane','scout_plane'):
        return '空军装备'
    if code in ('convoy','submarine','capital_ship','carrier','screen_ship','floating_harbor','support_ship'):
        return '海军装备'
    if 'missile' in code or code=='rocket':
        return '火箭与导弹'
    if code in ('infantry','support','armor','artillery','anti_air','anti_tank','motorized','mechanized',
                'train','railway_gun','amphibious','emplacement_gun_ammo','flame','land_cruiser'):
        return '陆军装备'
    return '其他装备'


def building_group(name):
    if name in ('民用工厂','军用工厂','船坞','海军船坞','工厂'):return '工厂与船坞'
    if name in ('储油罐','燃油储备库','合成炼油厂','炼油厂'):return '燃油与炼油'
    if name in ('基础设施','铁路','补给节点','补给中心','海军补给中心','港口','海军基地','空军基地'):
        return '基建与基地'
    if any(word in name for word in ('要塞','防空','雷达')):return '防御设施'
    return '其他建筑'


def industry(key):
    if not key or key=='plants':return ()
    code=key.removeprefix('rate:')
    if code.startswith('OUT_'):
        name=code[4:].lower()
        return (equipment_group(name),PRODUCTION.get(name,name))
    if code.startswith('BUILT_'):
        name=FIELDS[code][1].removeprefix('累计建造')
        return (building_group(name),name)
    if code.startswith('MOD_'):
        if code in ('MOD_PRODUCTION_SPEED_BUILDINGS_FACTOR','MOD_REPAIR_SPEED_FACTOR',
                    'MOD_GLOBAL_BUILDING_SLOTS_FACTOR','MOD_CONSUMER_GOODS_FACTOR'):
            return ('建造加成',)
        if 'EFFICIENCY' in code:return ('生产加成','生产效率')
        return ('生产加成','产出与消耗')
    if code in ('CIV','MIL','DOCK','CIV_AV','MIL_AV','DOCK_AV'):return ('工业现状','工厂与船坞')
    if code in ('INFRA','BOMB_STATES'):return ('工业现状','基建与轰炸')
    return ('资源与能源',)


def industry_filters(mode,rows):
    if mode in ('科技加成','建造加成'):
        groups={}
        for row in rows:
            code=row[-1].removeprefix('MOD_').upper()
            if code.startswith('PRODUCTION_SPEED_') or code=='REPAIR_SPEED_FACTOR':
                path=('建造与修复',)
            elif 'EFFICIENCY' in code:path=('生产效率',)
            elif 'INDUSTRIAL_CAPACITY' in code:path=('工厂与船坞',)
            else:path=('其他加成',)
            groups[row[1]]=path
        return groups.get
    if mode=='生产线':
        plants={r[6] for r in rows}
        return lambda name:('工厂类型' if name in plants else '装备类别',)
    if mode=='类别汇总':return lambda name:()
    return lambda name:(building_group(name),)


def detail(key):
    if key in ('联队数','部署飞机','飞机总数','估算满编率%'):return ('三军总览','空军')
    if key in ('舰队数','特遣舰队数','舰船数','舰员','舰员满编率%'):return ('三军总览','海军')
    if key in ('现役师数','全国陆军师齐装率（估算）%'):return ('三军总览','陆军')
    if key in ('分配军工','分配民工','目标工厂','分配工厂','槽位数','船坞分配','产线数','队列数'):
        return ('工厂分配',)
    if 'IC' in key or '进度' in key or '效率' in key or '日产' in key or '投入' in key:return ('产出与进度',)
    if '损' in key or '完好' in key:return ('建筑状况',)
    if '员' in key or key in ('应有','实员','人力'):return ('人员与编制',)
    if any(x in key for x in ('装备','实装','应配','齐装','库存')):return ('装备保障',)
    return ('基本数据',)


def country(tag):
    if not tag or tag.startswith('*'):return ()
    return ('TAG  ·  '+tag[:1].upper(),)


def calendar(title):
    match=re.match(r'^(\d{4})[.\-/](\d{1,2})',title)
    return (match[1],match[1]+'.'+match[2].zfill(2)) if match else ()


def series_groups(names):
    from i18n import choose
    def group(i):
        name=names[i]
        if name.startswith(('A · ','B · ')):return (name[0],)
        first=i//10*10
        return (choose('系列','Series')+f'  {first+1}–{min(first+10,len(names))}',)
    return group

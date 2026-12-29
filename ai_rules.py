"""Static AI script browser. Parse repeated Clausewitz keys, never execute triggers."""
import re
from pathlib import Path
from functools import lru_cache
from ai_intent import ROLES
from catalog import PRODUCTION

TOKEN=re.compile(r'#[^\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}="#]+')
TYPES={
    'role_ratio':'角色权重','unit_ratio':'单位权重','template_prio':'编制优先级',
    'equipment_production_factor':'装备生产修正','equipment_production_min_factories':'最低工厂数',
    'equipment_production_min_factories_archetype':'原型最低工厂数',
    'equipment_variant_production_factor':'型号生产修正','equipment_production_surplus_management':'生产盈余管理',
    'factory_build_score_factor':'建造评分修正','added_military_to_civilian_factory_ratio':'军民工厂比例',
    'dockyard_to_military_factory_ratio':'船坞与军工比例','air_factory_balance':'空军工厂平衡',
    'build_army':'陆军建设','build_airplane':'飞机需求','build_ship':'舰艇需求',
    'build_building':'建造需求','research_tech':'科研倾向','research_weight_factor':'科研权重',
    'force_build_armies':'强制扩军','save_equipment':'装备储备','production_upgrade_desire_offset':'换代倾向'}
HEADERS={
    '编制候选':'角色 候选编制 基础优先级 作战营构成 支援连构成 团级支援 角色代码 编制组 条件与修正 来源文件',
    '装备设计候选':'军种 候选设计 装备原型 基础优先级 用途 模块 设计组 条件与修正 来源文件',
    '生产规则':'策略类型 目标 设定值 策略组 策略代码 目标代码 条件与修正 来源文件',
    '全部策略':'策略类型 目标 设定值 策略组 策略代码 目标代码 条件与修正 来源文件',
    '战略计划':'计划代码 计划名称 国策顺序 科研偏好 理念 权重 条件与修正 来源文件'}


def parse(text):
    tokens=[m[0] for m in TOKEN.finditer(text) if not m[0].startswith('#')]
    i=0
    def group(depth):
        nonlocal i
        if depth>90:raise ValueError('nesting')
        items=[]
        while i<len(tokens):
            word=tokens[i];i+=1
            if word=='}':
                if depth:return items
                raise ValueError('unexpected brace')
            key=''
            if i<len(tokens) and tokens[i]=='=':
                key=word.strip('"');i+=1
                if i>=len(tokens):raise ValueError('missing value')
                word=tokens[i];i+=1
            items.append((key,group(depth+1) if word=='{' else word.strip('"')))
        if depth:raise ValueError('unclosed group')
        return items
    return group(0)


def get(node,key,default=''):
    if not isinstance(node,list):return default
    return next((v for k,v in node if k==key),default)


def text(node):
    if not isinstance(node,list):return node
    return ' '.join((k+' = ' if k else '')+('{ '+text(v)+' }' if isinstance(v,list) else v) for k,v in node)


def applicable(node,tag):
    if not tag:return True
    allowed=text(get(node,'available_for')).split()
    blocked=text(get(node,'blocked_for')).split()
    if tag in blocked or (allowed and tag not in allowed):return False
    for key in ('allowed','enable'):
        for field in ('original_tag','tag'):
            code=get(get(node,key),field)
            if isinstance(code,str) and re.fullmatch('[A-Z0-9]{3}',code) and code!=tag:return False
    return True


def conditions(node):
    return text([(k,v) for k,v in node if k in ('allowed','available_for','blocked_for','enable','abort',
        'abort_when_not_enabled','upgrade_prio','priority','prio','replace_with','target_min_match',
        'replace_at_match','front_role_override')])


def priority(node):
    for key in ('upgrade_prio','priority','prio'):
        v=get(node,key)
        if v:return get(v,'base',get(v,'factor')) if isinstance(v,list) else v
    return ''


def entries(root,tag,mode,file,unit):
    for group,node in root:
        if not isinstance(node,list) or not applicable(node,tag):continue
        if mode=='战略计划':
            yield [group,*[text(get(node,k)) for k in ('name','ai_national_focuses','research','ideas','weight')],conditions(node),file]
            continue
        for key,item in node:
            if not isinstance(item,list):continue
            if mode=='编制候选':
                target=get(item,'target_template')
                if not isinstance(target,list) or not applicable(item,tag):continue
                role=text(get(node,'role'))
                def composition(slot):
                    return ' · '.join(f'{unit(k)} × {text(v)}' for k,v in get(target,slot,[]) if k)
                yield [ROLES.get(role,role),key,text(priority(item)),composition('regiments'),composition('support'),
                       composition('regimental_support'),role,group,conditions(node)+' '+conditions(item),file]
            elif mode=='装备设计候选':
                target=get(item,'target_variant')
                if not isinstance(target,list) or not applicable(item,tag):continue
                yield [text(get(node,'category')),key,text(get(target,'type')),text(priority(item)),
                       text(get(node,'roles')),text(get(target,'modules')),group,conditions(node)+' '+conditions(item),file]
            elif key=='ai_strategy':
                code=text(get(item,'type'))
                if mode=='生产规则' and code not in TYPES and not code.startswith(('production_','equipment_','build_','building_')):continue
                target=text(get(item,'id',get(item,'target')))
                value=text(get(item,'value'))
                info=text([(k,v) for k,v in item if k not in ('type','target','id','value')])
                yield [TYPES.get(code,code),PRODUCTION.get(target,ROLES.get(target,target)),value,group,
                       code,target,conditions(node)+' '+info,file]


@lru_cache(maxsize=256)
def read_file(path,mtime,size):
    if size>8*1024*1024:raise ValueError('file size')
    return parse(path.read_text(encoding='utf-8-sig',errors='replace'))


def collect(base,tag,mode,unit):
    folders={'编制候选':['ai_templates'],'装备设计候选':['ai_equipment'],'战略计划':['ai_strategy_plans']}
    rows=[];bad=[]
    for folder in folders.get(mode,['ai_strategy','ai_strategy_plans']):
        for path in sorted((Path(base)/'common'/folder).glob('*.txt')):
            prefix=path.stem.split('_')[0]
            if tag and re.fullmatch('[A-Z]{3}',prefix) and prefix!=tag:continue
            try:
                stat=path.stat()
                root=read_file(path,stat.st_mtime_ns,stat.st_size)
                rows.extend(entries(root,tag,mode,folder+'/'+path.name,unit))
            except (OSError,ValueError,TypeError,RecursionError):bad.append(path.name)
    return rows,bad

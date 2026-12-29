"""Read-only HOI4 save inspection. Binary mappings are scoped to the 1.20 family."""
import calendar, datetime, re, struct, zipfile, json, statistics, os, uuid
from collections import defaultdict, Counter
from pathlib import Path

METRICS={'DIV':'师数','SHIPS':'舰船','FLEETS':'舰队','TASK':'特遣舰队','TEMPLATES':'师模板',
         'STATES':'控制地区','OWNED':'拥有地区','CIV':'辖区民工','MIL':'辖区军工',
         'REF':'辖区炼油厂','RADAR':'雷达等级','AA':'防空等级','TECH':'科技条目',
         'FOCUS':'已完成国策','HOSTILE':'敌对态度数','FLAGS':'Apex 标志数'}
BUILDINGS={'industrial_complex':'CIV','arms_factory':'MIL','synthetic_refinery':'REF','radar_station':'RADAR','anti_air_building':'AA'}
LIMIT=512*1024*1024
SCHEMA=5
METRICS['ARMY_EQUIP_RATE']='陆军师齐装率（估算）%'
import formation_data as formation
from army_equipment import definition_key
METRICS.update(ARMY_PEOPLE='实有人员',ARMY_REQUIRED='编制应有人数',ARMY_FULL='人员满编师数',ARMY_SHORTAGE='人员缺额')
U16=struct.Struct('<H').unpack_from
I32=struct.Struct('<i').unpack_from
COUNTRY=re.compile(rb'\x0f\x00\x03\x00([A-Z0-9]{3})\x01\x00\x03\x00\xb0\x30\x01\x00')
STR=re.compile(rb'[\x0f\x17]\x00(..)',re.S)
REGION=re.compile(rb'\x0c\x00(..)\x00\x00\x01\x00\x03\x00(?=Y/\x01\x00\x03\x00|>\x28\x01\x00|\x1b\x00\x01\x00\x0f\x00)',re.S)
ATT=re.compile(rb'\xd9\x2d\x01\x00\x0f\x00..attitude_([a-z_]+)',re.S)
REL=re.compile(rb'\x0f\x00\x03\x00([A-Z0-9]{3})\x01\x00\x03\x00')
LEVEL=re.compile(rb'\x17\x00.\x00(industrial_complex|arms_factory|synthetic_refinery|radar_station|anti_air_building)\x01\x00\x03\x00l\x28\x01\x00\x0c\x00(....)',re.S)
def atom(token):return struct.pack('<H',token)+b'\1\0'
def obj(token):return atom(token)+b'\3\0'
def string(b,i):
    if i<0 or b[i:i+2] not in (b'\x0f\0',b'\x17\0'):return ''
    n=U16(b,i+2)[0]
    return b[i+4:i+4+n].decode('utf8','replace')
def named(b,t):
    i=b.find(atom(t))
    return string(b,i+4) if i>=0 else ''
def game_date(n):
    days,h=divmod(n,24);year,day=divmod(days,365)
    d=datetime.date(2001,1,1)+datetime.timedelta(days=day)
    return f'{year-5000:04}.{d.month:02}.{d.day:02}.{h+1:02}'
def header(b):
    h=b[:65536]
    result={'player':'','date':'','version':'','mods':[],'campaign':'','difficulty':'','ideology':''}
    if h.startswith(b'HOI4bin'):
        result.update(format='HOI4bin',player=named(h,0x2a35),ideology=named(h,0x2e3e),version=named(h,0xee),
                      difficulty=named(h,0x299f),campaign=named(h,0x3b80))
        i=h.find(atom(0x284a)+b'\x0c\0')
        if i>=0 and i+10<=len(h):result['date']=game_date(I32(h,i+6)[0])
        i=h.find(obj(0x3769))
        if i>=0:
            i+=6
            while h[i:i+2] in (b'\x0f\0',b'\x17\0') and i+4<len(h):
                result['mods'].append(string(h,i));i+=4+U16(h,i+2)[0]
    elif h.lstrip(b'\xef\xbb\xbf \r\n\t').startswith(b'HOI4txt') or re.search(rb'(?m)^\s*(date|player|countries)\s*=',h):
        result['format']='HOI4txt'
        for k in ('player','date','version','difficulty','ideology','campaign_id'):
            m=re.search(rb'(?m)^\s*'+k.encode()+rb'\s*=\s*(?:"([^"]*)"|([^\s}]+))',h)
            if m:result['campaign' if k=='campaign_id' else k]=(m[1] or m[2] or b'').decode('utf8','replace')
        m=re.search(rb'(?m)^\s*mods(_enabled)?\s*=\s*\{([^}]*)',h)
        if m:result['mods']=[a.decode('utf8','replace') for a in re.findall(rb'"([^"]+)"',m[2])]
        if re.fullmatch(r'\d+(\.\d+){2,3}',result['date']):
            result['date']='.'.join(f'{int(v):02}' for v in result['date'].split('.'))
    else:raise ValueError('不是已支持的 HOI4 存档格式')
    return result

def payload(path,short=False):
    f=Path(path)
    size=f.stat().st_size
    if not short and size>LIMIT: raise ValueError('文件超过 512 MiB 分析限制，原档仍保留')
    with f.open('rb') as src:
        if src.read(2)!=b'PK':
            src.seek(0)
            raw=src.read(65536 if short else size+1)
            if not short and len(raw)!=size:raise ValueError('存档正在变化')
            return raw,b'',False
    with zipfile.ZipFile(f) as z:
        entries={Path(i.filename).name.lower():i for i in z.infolist() if not i.is_dir()}
        game=entries.get('gamestate') or next((v for k,v in entries.items() if k.endswith('.hoi4')),None)
        if not game: raise ValueError('压缩包没有 gamestate 或 .hoi4 文件')
        if not short and game.file_size>LIMIT:raise ValueError('解压后超过 512 MiB 分析限制')
        meta=b''
        if 'meta' in entries:
            with z.open(entries['meta']) as fp:meta=fp.read(65536)
        with z.open(game) as fp:return fp.read(65536 if short else game.file_size+1),meta,True

def info(b,meta,packed):
    out=header(b)
    if meta:
        try:
            for k,v in header(meta).items():
                if v and not out.get(k):out[k]=v
        except ValueError:pass
    out['archive']=packed
    return out
def peek(path):return info(*payload(path,True))
def transaction(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)

def bin_states(b,end):
    start=b.find(obj(0x2e3b)+b'\x0c\x00\x01\x00\x00\x00',0,end)
    if start<0:return {},0
    stop=b.find(b'\4\0\4\0'+obj(0x2f5a),start,end)
    if stop<0:return {},0
    blocks=list(REGION.finditer(b,start,stop))
    tally=defaultdict(Counter);seen=set()
    for i,m in enumerate(blocks):
        state=U16(m[1])[0]
        area=b[m.end():blocks[i+1].start() if i+1<len(blocks) else stop]
        owner=named(area,0x283e);controller=named(area,0x283f) or owner
        if not re.fullmatch('[A-Z0-9]{3}',owner) or state in seen:continue
        seen.add(state)
        tally[owner]['OWNED']+=1;tally[controller]['STATES']+=1
        for key,v in LEVEL.findall(area):tally[controller][BUILDINGS[key.decode()]]+=I32(v)[0]
    return tally,len(seen)

def bin_country(v,t,states,has_states):
    row={k:0 for k in METRICS}
    if has_states:row.update(states.get(t,{}))
    else:
        for k in ['STATES','OWNED',*BUILDINGS.values()]:row[k]=None
    for k,token in [('DIV',0x1d7),('SHIPS',0x28a0),('FLEETS',0x3b34),('TASK',0x3b35)]:
        row[k]=v.count(obj(token)+obj(11))
    row['ideology']=named(v,0x3008)
    row['apex']=sorted(set(s.decode() for s in re.findall(rb'\x0f\x00.\x00apex_flag_([a-zA-Z0-9_]+)',v,re.S)))
    row['FLAGS']=len(row['apex'])
    focus=v.find(obj(0x33b7))
    if focus>=0:
        segment=v[focus:v.find(b'\4\0'+atom(0x3495),focus) if b'\4\0'+atom(0x3495) in v[focus:] else focus+30000]
        row['FOCUS']=segment.count(atom(0x3127)+b'\x0f\0')
        row['focus']=named(segment,0x2b75)
    else:row['FOCUS']=None
    start=v.find(obj(0x2e5d))
    if start>=0:
        end=v.find(obj(0x2e67),start)
        section=v[start:end if end>=0 else start+100000]
        row['TECH']=section.count(b'\1\0\3\0'+atom(0x286c)+b'\x0c\0')
    else:row['TECH']=None
    rel=v.find(obj(0x2e43))
    attitudes={}
    if rel>=0:
        end=v.find(b'\4\0'+atom(0x2883),rel)
        rc=v[rel:end if end>=0 else rel+150000]
        tags=list(REL.finditer(rc))
        for i,x in enumerate(tags):
            att=ATT.search(rc,x.end(),tags[i+1].start() if i+1<len(tags) else len(rc))
            if att and x[1].decode()!=t:attitudes[x[1].decode()]=att[1].decode()
    row['HOSTILE']=sum(x=='hostile' for x in attitudes.values()) if attitudes else None
    row['hostile']=[k for k,a in attitudes.items() if a=='hostile']
    if attitudes or row['DIV'] or row['SHIPS'] or row['STATES'] or row['OWNED'] or row['FOCUS'] or row['FLAGS']:return row

def binary(b,res,game=''):
    warn=res['warnings']
    if '1.20.' not in res['version']:
        warn.append('版本不在 1.20 映射范围，仅读取头部');return
    if not re.search(rb'\x79\x01\x01\x00\x0f\x00\x20\x00[0-9a-fA-F]{32}\s*$',b[-120:]):
        warn.append('缺少预期文件尾，可能存档未写完或结构不同。未计入统计');return
    found=list(COUNTRY.finditer(b))
    if not found or len(found)>4096:
        warn.append('未识别国家区段，仅提供元数据');return
    states,nstates=bin_states(b,found[0].start())
    templates=formation.catalogue(b,found[0].start())
    from army_equipment import save_index
    equipment=save_index(b,found[0].start(),game)
    res['state_count']=nstates
    if not nstates:warn.append('地区结构未识别，工业列留空')
    for i,m in enumerate(found):
        tag=m[1].decode()
        end=found[i+1].start() if i+1<len(found) else b.find(b'\4\0\4\0'+obj(0x2a7d),m.end())
        if end<0:continue
        block=b[m.start()+11:end]
        row=bin_country(block,tag,states,nstates)
        if row:
            formation.attach(row,formation.extract(block,tag,templates,equipment))
            if not templates[0]:row['TEMPLATES']=None
            res['countries'][tag]=row
    if nstates and sum(row['STATES'] or 0 for row in res['countries'].values())!=nstates:warn.append('部分地区未能分配到可识别国家，辖区数据不完整')

TOKEN=re.compile(rb'#[^\r\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}="#]+')
def text_save(b,res):
    countries=res['countries'];stack=[];last=None;key=None
    units=defaultdict(dict);active=None
    states=defaultdict(dict);saw_states=False
    numeric={'num_divisions':'DIV','num_ships':'SHIPS','num_of_civilian_factories':'CIV','num_of_military_factories':'MIL','num_researched_technologies':'TECH'}
    objects={'division':'DIV','ship':'SHIPS','fleet':'FLEETS','task_force':'TASK','division_template':'TEMPLATES'}
    for match in TOKEN.finditer(b):
        a=match[0]
        if a.startswith(b'#'):continue
        if a==b'=':key=last;last=None;continue
        if a==b'}':
            if not stack:raise ValueError('文本存档括号不匹配')
            if active and len(stack)==active['depth']:
                t=stack[1];name=active.get('division_template') or active.get('template') or '未识别编制'
                r=units[t].setdefault(name,formation.blank(name,name,t))
                formation.add(r,active.get('manpower'),active.get('max_manpower'))
                active=None
            stack.pop();last=key=None;continue
        new=a==b'{'
        value='' if new else a.strip(b'"').decode('utf8','replace')
        if len(stack)>=2 and stack[0]=='countries' and stack[1] in countries:
            r=countries[stack[1]]
            if new and key in objects and (len(stack)==2 or 'units' in stack or 'division_templates' in stack):
                k=objects[key];r[k]=(r.get(k) or 0)+1
                if key=='division':active={'depth':len(stack)+1}
            if active and len(stack)==active['depth'] and not new:
                if key in ('division_template','template'):active[key]=value
                if key in ('manpower','max_manpower') and value.isdigit():active[key]=int(value)
            if new and stack[-1] in ('technologies','technology') and key:r['TECH']=(r.get('TECH') or 0)+1
            if key in ('completed_focus','completed_national_focus') or (not new and stack[-1]=='completed_focus'):
                if value:r['FOCUS']=(r.get('FOCUS') or 0)+1
            if key in ('current_focus','active_focus'):r['focus']=value
            if key in ('ruling_party','ruling_ideology'):r['ideology']=value
            if key and key.startswith('apex_flag_'):r['apex'].append(key[10:]);r['FLAGS']=len(r['apex'])
            if key in numeric and value.isdigit():r[numeric[key]]=int(value)
        if new and stack==['countries'] and key and re.fullmatch('[A-Z0-9]{3}',key):
            countries[key]={**dict.fromkeys(METRICS),'apex':[]}
        if len(stack)>=2 and stack[0]=='states' and stack[1].isdigit():
            state=states[stack[1]]
            if key in ('owner','controller') and re.fullmatch('[A-Z0-9]{3}',value):state[key]=value;saw_states=True
            bk=key if key in BUILDINGS else stack[-1] if key=='level' else ''
            if bk in BUILDINGS and value.isdigit():state[BUILDINGS[bk]]=int(value)
        if new:
            stack.append(key or '');key=last=None
            if len(stack)>256:raise ValueError('文本存档层级过深')
        else:last=value;key=None
    if stack:raise ValueError('文本存档不完整，仍有未闭合区段')
    for tag,items in units.items():
        r=countries[tag]
        if sum(v['count'] for v in items.values())==r['DIV']:
            count=r['TEMPLATES'];formation.attach(r,[formation.finish(v) for v in items.values()])
            if count:r['TEMPLATES']=max(count,r['TEMPLATES'])
    if saw_states:
        res['state_count']=len(states)
        for s in states.values():
            o=countries.get(s.get('owner'));c=countries.get(s.get('controller') or s.get('owner'))
            if o:o['OWNED']=(o['OWNED'] or 0)+1
            if c:
                c['STATES']=(c['STATES'] or 0)+1
                for k in BUILDINGS.values():c[k]=(c[k] or 0)+s.get(k,0)
    res['warnings'].append('文本存档仅提取可识别字段，未出现的项目留空')

def analyze(path,game=''):
    path=Path(path)
    before=path.stat()
    b,m,z=payload(path)
    result=info(b,m,z)
    result.update(schema=SCHEMA,name=path.name,bytes=before.st_size,mtime=before.st_mtime_ns,countries={},warnings=[])
    if not result['date']:result['warnings'].append('未读取到游戏日期')
    if len(b)>LIMIT:raise ValueError('解压后超过读取限制')
    result['unit_source']=definition_key(game)
    if result['format']=='HOI4bin':binary(b,result,game)
    else:text_save(b,result)
    if not result['countries']:result['warnings'].append('无可汇总的国家明细')
    if before.st_mtime_ns!=path.stat().st_mtime_ns:raise ValueError('存档正在变化，请稍后重新分析')
    return result

def cached(path,report,game=''):
    p=Path(path);report=Path(report);st=p.stat()
    if report.exists():
        try:
            d=json.loads(report.read_text(encoding='utf8'))
            if d.get('schema')==SCHEMA and d.get('unit_source')==definition_key(game) and d['mtime']==st.st_mtime_ns and d['bytes']==st.st_size:return d
        except (ValueError,OSError,KeyError):pass
    d=analyze(p,game);transaction(report,d);return d

def compare(items,tag,metric,latest=True):
    """Take at most one date per campaign within each experiment when requested."""
    groups=defaultdict(list);chosen={};missing=0
    for record in items:
        d=record['report']
        if not d.get('countries'):continue
        group=record['space']
        ident=record.get('run') or d.get('campaign') or record['path']
        key=(group,ident if latest else record['path'])
        if key not in chosen or d.get('date','')>chosen[key]['report'].get('date',''):chosen[key]=record
    selected=[]
    for r in chosen.values():
        d=r['report']
        if tag=='*':
            values=[v[metric] for v in d['countries'].values() if v.get(metric) is not None]
            if metric=='ARMY_EQUIP_RATE':
                totals=[v.get('formation_summary',{}) for v in d['countries'].values() if v.get(metric) is not None]
                required=sum(r.get('equipment_need') or 0 for r in totals)
                value=sum(r.get('equipment_ready') or 0 for r in totals)/required if required else None
            else:value=sum(values) if values else None
        else:value=d['countries'].get(tag,{}).get(metric)
        if value is not None:groups[r['space']].append(value)
        else:missing+=1
        selected.append((r,value))
    summary=[]
    for group,values in groups.items():
        summary.append((group,len(values),statistics.mean(values),statistics.median(values),min(values),max(values),statistics.pstdev(values)))
    return selected,summary,missing

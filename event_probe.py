"""Optional local event instrumentation. Never distribute the user's game files."""
from pathlib import Path
import re
from probe import DESCRIPTOR

LEX=re.compile(r'#[^\r\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}="#]+')
CODE=re.compile(r'[\w.-]+')
def instrument(src):
    # Preserve encoding, comments, game expressions and line numbers.
    edits=[];stack=[];previous='';before='';n=choices=0
    for m in LEX.finditer(src):
        token=m[0]
        if token.startswith('#'):continue
        key=before if previous=='=' else ''
        if token=='{':
            stack.append(dict(kind=key,pos=m.end(),children=[]))
        elif token=='}':
            if not stack:raise ValueError('多余闭括号')
            node=stack.pop()
            if len(stack)==1 and node['kind'] in ('immediate','option'):stack[0]['children'].append(node)
            if not stack and node['kind'] in ('country_event','news_event'):
                code=node.get('id')
                if not code or not CODE.fullmatch(code):continue
                n+=1
                def log(extra=''):
                    return ' log = "AXT1 EVENT TAG=[Root.GetTag] ID='+code+extra+' |END" '
                immediate=next((c for c in node['children'] if c['kind']=='immediate'),None)
                if immediate:edits.append((immediate['pos'],log()))
                else:edits.append((m.start(),' immediate = {'+log()+'} '))
                for i,c in enumerate([x for x in node['children'] if x['kind']=='option'],1):
                    name=c.get('name','')
                    edits.append((c['pos'],log(' OPTION='+(name if CODE.fullmatch(name) else 'option_'+str(i))+' INDEX='+str(i))))
                    choices+=1
        elif stack and key in ('id','name'):stack[-1][key]=token.strip('"')
        before,previous=previous,token
    if stack:raise ValueError('缺少闭括号')
    chunks=[];start=0
    for i,x in sorted(edits):chunks.extend((src[start:i],x));start=i
    chunks.append(src[start:])
    return ''.join(chunks),n,choices

def generate(game,folder):
    events=Path(game)/'events'
    if not game or not events.is_dir():raise ValueError('请先检测游戏路径')
    name='apex_telemetry_event_log'
    target=Path(folder)/name
    if target.exists() or target.with_suffix('.mod').exists():raise FileExistsError('已有同名事件模组。请先备份并移走旧版本。')
    files=[];total=choices=0;skipped=[]
    for f in events.glob('*.txt'):
        try:
            raw=f.read_bytes()
            # latin1 round trip preserves all original bytes, including a possible BOM.
            content,count,options=instrument(raw.decode('latin1'))
            if count:
                files.append((f.name,content.encode('latin1')));total+=count;choices+=options
        except (UnicodeError,ValueError):skipped.append(f.name)
    if not files:raise ValueError('没有可插入记录的事件文件')
    (target/'events').mkdir(parents=True)
    for filename,content in files:(target/'events'/filename).write_bytes(content)
    desc=DESCRIPTOR.replace('Observer','Event Log (local)')
    (target/'descriptor.mod').write_text(desc,encoding='utf8')
    target.with_suffix('.mod').write_text(desc+f'path="{target.resolve().as_posix()}"\n',encoding='utf8')
    return total,choices,skipped

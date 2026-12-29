"""Single read-only contract used by HTTP, OpenAPI and MCP."""
import json
from pathlib import Path
import sys

VERSION='1.6.0'
ROOT=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
PORT=18764
PREFIX='/api/v1/'
KEY=ROOT/'data'/'api.key'

def api_marker(keyfile,port):
    """Local restart notification only. Never supplies an address or a credential."""
    key=Path(keyfile)
    return key.with_name(f'.{key.name}.{port}.state')

TAG={'type':'string','pattern':'^[A-Za-z0-9]{3}$','description':'国家代码，如 GER、SOV、D01'}
RUN={'type':'integer','minimum':0,'maximum':9223372036854775807,'default':0,'description':'对局编号，0 取最新'}
LIMIT={'type':'integer','minimum':1,'maximum':200,'default':30}
AFTER={'type':'integer','minimum':0,'maximum':9223372036854775807,'default':0,'description':'只取 id 大于该值的记录'}
FIELD={'type':'string','pattern':'^[A-Z_]{1,80}$','default':'DIV','description':'指标代码，参见 apex_fields'}
OPS={
    'formations':('读取本局某国最近归档的各编制实有人数、应有人数、师数及相邻存档变化。',{'tag':TAG,'run':RUN,'limit':LIMIT},['tag']),
    'series':('取单局多指标同日数值。metrics 使用逗号分隔，wartime=1 只返回参战样本。',{'tag':TAG,'run':RUN,'metrics':{'type':'string','pattern':'^[A-Z_]{1,80}(,[A-Z_]{1,80}){0,31}$'},'wartime':{'type':'integer','minimum':0,'maximum':1},'limit':LIMIT},['tag','metrics']),
    'wars':('战争事件和各国实际观测到的参战区间，peace 为空表示尚未观察到和平。',{'run':RUN,'tag':TAG,'limit':LIMIT},[]),
    'compare':('按国家与指标汇总当前工作区各局，返回各局末值、变化与同日相关系数。archive=1 读取存档。',{'tag':TAG,'field':FIELD,'other':dict(FIELD,default='MIL'),'archive':{'type':'integer','minimum':0,'maximum':1,'default':0}},['tag']),
    'status':('查询采集状态、全局最大记录 ID 和最新对局。',{},[]),
    'runs':('列出最近的历史对局。',{'limit':LIMIT},[]),
    'saves':('列出当前工作区指定对局的自动存档，按转存时间倒序。',{'run':RUN,'limit':LIMIT,'offset':{'type':'integer','minimum':0,'maximum':1000000}},[]),
    'dossier':('按国家读取三军、装备、生产、人口、学说、军工机构、事件及 AI 部队目标、编制角色、产线目标、外交态度和战略原值。存档推定类别保留编号，计划记录不能证明启用。',{'run':RUN,'tag':TAG,'save_id':{'type':'integer','minimum':1,'maximum':9223372036854775807}},['tag']),
    'save_country':('按归档编号和国家代码读取存档分析。省略编号取本局最新归档。',{'run':RUN,'tag':TAG,'save_id':{'type':'integer','minimum':1,'maximum':9223372036854775807}},['tag']),
    'fields':('查看国家数值字段、单位与外交战略字段。比例为 0–1。',{},[]),
    'countries':('列出本局观察到的国家与摘要。时间为各国最后记录，缺少快照的字段为 null。',{'run':RUN,'limit':LIMIT,'offset':{'type':'integer','minimum':0,'maximum':1000000}},[]),
    'country':('读取某国最近一次快照、建设记录与 Apex 标志。包含时间与来源。',{'tag':TAG,'run':RUN},['tag']),
    'history':('查询一国单项指标最近的时间序列，按游戏日期升序。',{'tag':TAG,'run':RUN,'field':FIELD,'limit':LIMIT},['tag']),
    'diplomacy':('查询 AI 对指定目标国最后采样的战略值和态度权重。缺少扩展探针时部分值不可用，权重不代表行动概率。',{'tag':TAG,'run':RUN,'target':TAG},['tag']),
    'events':('最近的建设、占领法和 Apex 标志事件，时间倒序。',{'tag':TAG,'run':RUN,'limit':LIMIT},[]),
    'changes':('按记录 ID 递增读取新数据。后续调用将 next_after 传入 after。',{'run':RUN,'tag':TAG,'after':AFTER,'limit':LIMIT},[])
}
def tools():
    return [dict(name='apex_'+k,description=d,inputSchema={'type':'object','properties':p,'required':r,'additionalProperties':False},
                 annotations={'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False})
            for k,(d,p,r) in OPS.items()]

def openapi(port=PORT):
    paths={}
    for name,(desc,props,req) in OPS.items():
        params=[{'name':k,'in':'query','required':k in req,'schema':v} for k,v in props.items()]
        paths[PREFIX+name]={'get':{'operationId':'apex_'+name,'summary':desc,'parameters':params,
            'responses':{'200':{'description':'JSON telemetry','content':{'application/json':{'schema':{'type':'object','additionalProperties':True}}}},
                         '400':{'description':'Invalid input'},'401':{'description':'Missing or invalid token'},'404':{'description':'No such run or country'}}}}
    return {'openapi':'3.1.0','info':{'title':'Apex Telemetry','version':VERSION},'servers':[{'url':f'http://127.0.0.1:{port}'}],
            'security':[{'localKey':[]}],'components':{'securitySchemes':{'localKey':{'type':'http','scheme':'bearer'}}},'paths':paths}

def mcp_config(port=PORT,keyfile=KEY):
    exe=ROOT/'ApexTelemetryMCP.exe'
    cmd=[str(exe)] if exe.exists() else [sys.executable,str(ROOT/'bridge.py')]
    return json.dumps({'mcpServers':{'apex-telemetry':{'command':cmd[0],'args':cmd[1:]+['--port',str(port),'--key-file',str(keyfile)]}}},
                      ensure_ascii=False,indent=2)

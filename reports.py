"""Stream multi-run reports to one local ZIP. SQL uses a stable per-workspace snapshot."""
import csv,contextlib,io,json,zipfile,os,uuid
from pathlib import Path
from collections import defaultdict
from app import safe
from i18n import display
from local_api import reader
from probe import FIELDS,DIP,SAVE_KEYS,count_sample
from labels import NAMES
from analysis_core import desc
from collector import recent_runs

@contextlib.contextmanager
def sheet(z,name,head):
    with z.open(display(name)+'.csv','w',force_zip64=True) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(display(head))
        yield lambda row:w.writerow([safe(v) for v in row])

def bundle(dest,groups,params,stop=lambda:False):
    dest=Path(dest);temp=dest.parent/('.'+uuid.uuid4().hex+'.part')
    archive=params['source']=='save'
    fields=list(SAVE_KEYS.values()) if archive else [k for k,v in FIELDS.items() if v[0]!='存档']
    window='';bounds=[]
    if params['start']:window+=' AND stamp>=?';bounds.append(params['start'])
    if params['end']:window+=' AND stamp<?';bounds.append(params['end']+'~')
    source,where,idx=('save_samples','','aid') if archive else ('records'," AND kind='sample'",'id')
    stats=defaultdict(list);index=[];dip=[];events=[];wars=[]
    try:
        with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED) as z:
            with sheet(z,'01 各国末次快照',['工作区','局号','国家代码','国家名称','末次日期','来源',*[FIELDS[k][1]+' '+k for k in fields]]) as add:
                for ws,file,runs in groups:
                    with contextlib.closing(reader(file)) as c:
                        c.set_progress_handler(lambda:int(stop()),10000);c.execute('BEGIN')
                        run_names={r['id']:r['name'] for r in recent_runs(c)}
                        for run in runs:
                            if stop():raise InterruptedError()
                            sql=f"""WITH ranked AS (SELECT tag,stamp,{idx} key,row_number() OVER(PARTITION BY tag ORDER BY stamp DESC,{idx} DESC) rn
                                FROM {source} WHERE run=? {where} {window})
                                SELECT t.tag,t.stamp,t.data,{'1' if archive else 't.code'} FROM ranked x JOIN {source} t ON t.{idx}=x.key
                                AND t.tag=x.tag AND t.run=? WHERE x.rn=1 ORDER BY t.tag"""
                            n=0
                            for tag,date,data,code in c.execute(sql,[run,*bounds,run]):
                                v=count_sample(json.loads(data));n+=1
                                add([ws,run,tag,v.get('name') or NAMES.get(tag,''),date,'save' if archive else code,*[v.get(k) for k in fields]])
                                for k in fields:
                                    if v.get(k) is not None:stats[ws,tag,k].append((date,v[k]))
                            t0,t1,count=c.execute(f'SELECT min(stamp),max(stamp),count(*) FROM {source} WHERE run=? {where} {window}',[run,*bounds]).fetchone()
                            start,reason,bad=c.execute('SELECT started,reason,bad FROM runs WHERE id=?',(run,)).fetchone()
                            index.append([ws,run,reason,start,params['source'],t0,t1,count,n,bad,run_names.get(run,'')])
                            if archive:continue
                            for t,tag,action,to in c.execute(f"SELECT stamp,tag,code,json_extract(data,'$.target') FROM records WHERE run=? AND kind='war' {window} ORDER BY id",[run,*bounds]):
                                wars.append([ws,run,t,tag,action,to])
                            events.extend([ws,run,*r] for r in c.execute(f"""SELECT tag,kind,code,count(*) FROM records WHERE run=?
                                AND kind IN ('flag','law','build') {window} GROUP BY tag,kind,code""",[run,*bounds]))
                            for tag,code,date,data in c.execute(f"""WITH ranked AS (SELECT id,row_number() OVER(PARTITION BY tag,code ORDER BY stamp DESC,id DESC) n
                                 FROM records WHERE run=? AND kind='dip' {window}) SELECT tag,code,stamp,data FROM ranked JOIN records USING(id) WHERE n=1""",[run,*bounds]):
                                v=json.loads(data);dip.append([ws,run,tag,code,date,*[v.get(k) for k in DIP]])
            with sheet(z,'02 工作区分国统计',['工作区','国家','代码','指标','最早末次日期','最晚末次日期','有效局数','均值','中位数','最小值','最大值','总体标准差']) as add:
                for (ws,tag,k),pairs in sorted(stats.items()):
                    ds,values=zip(*pairs);s=desc(values)
                    add([ws,tag,k,FIELDS[k][1],min(ds),max(ds),*[s[f] for f in ('n','mean','median','low','high','sd')]])
            with sheet(z,'03 对局目录',['工作区','局号','备注','建局时间','来源','首个样本','最后样本','快照数','国家数','全局异常数','对局名称']) as add:
                for r in index:add(r)
            if not archive:
                with sheet(z,'04 各国最后外交战略',['工作区','局号','来源国','目标国','日期',*DIP.values()]) as add:
                    for r in dip:add(r)
                with sheet(z,'05 事件频次',['工作区','局号','国家','类型','代码','日志条数']) as add:
                    for r in events:add(r)
                with sheet(z,'06 战争事件',['工作区','局号','日期','国家','事件','对方']) as add:
                    for r in wars:add(r)
            from probe import CATEGORIES
            with sheet(z,'指标字典',['代码','指标','一级类别','二级类别','三级类别','原生变量或临时值']) as add:
                for k in fields:add([k,FIELDS[k][1],*CATEGORIES[k],FIELDS[k][2]])
            z.writestr('统计口径.txt',f"日期范围  {params['start'] or '开局'} 至 {params['end'] or '结束'}\n全国家与全指标。各国每局取范围内最后快照，日期可能不同，缺失不填零。比例字段为 0–1。事件频次按日志条数计算。")
        if stop():raise InterruptedError()
        os.replace(temp,dest)
    finally:temp.unlink(missing_ok=True)

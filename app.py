"""Desktop launcher and CSV export."""
from i18n import display
import argparse, csv, ctypes, io, json, os, sys, re
from pathlib import Path
from collector import Collector
from probe import FIELDS, DIP, TARGETS, install

from contract import ROOT, PORT

def home():
    docs=Path.home()/'Documents'
    if os.name=='nt':
        b=ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,b)==0: docs=Path(b.value)
    return docs/'Paradox Interactive'/'Hearts of Iron IV'

def safe(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v

def record_rows(c,run,kind,tag):
    fields=['run','stamp','tag','kind','code']
    if kind=='sample': fields+=['name','ideology','faction','enemies',*FIELDS]
    elif kind=='dip': fields+=list(DIP)
    else: fields+=['action','option','index','count','requested','raw','data']
    yield fields
    sql='SELECT * FROM records WHERE run=? AND '+("kind=?" if kind!='events' else "kind NOT IN ('sample','dip')")
    args=[run]+([kind] if kind!='events' else [])
    if tag: sql+=' AND tag=?'; args+=[tag]
    for row in c.execute(sql+' ORDER BY id',args):
        data=dict(row)
        data.update(json.loads(row['data']))
        if kind=='sample':
            from probe import count_sample
            count_sample(data)
        yield [data.get(k) for k in fields]

def export(c,run,kind,tag,stream):
    buf=io.StringIO()
    w=csv.writer(buf)
    stream.write(b'\xef\xbb\xbf')
    for values in record_rows(c,run,kind,tag):
        w.writerow([safe(x) for x in values])
        if buf.tell()>65536:
            stream.write(buf.getvalue().encode()); buf.seek(0); buf.truncate()
    stream.write(buf.getvalue().encode())

def restore_probe(a,probe):
    code=probe.read_text(encoding='utf-8-sig')
    a.targets=' '.join(dict.fromkeys(re.findall(r' TO=([A-Z0-9]{3}) ',code)))
    for period,body in re.findall(r'on_(daily|weekly|monthly)\s*=(.*?)(?=\bon_(?:daily|weekly|monthly)\s*=|\Z)',code,re.S):
        if 'AXT1 S' in body: a.interval=period
        if 'AXT1 D' in body: a.diplomacy=period

def api_options(opts,cfg):
    if opts.port is None:
        saved=cfg.get('api_port')
        opts.port=saved if type(saved) is int and 1<=saved<=65535 else PORT
    opts.no_api=opts.no_api or not cfg.get('api_autostart',True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--logs',type=Path,default=home()/'logs')
    p.add_argument('--db',type=Path,default=ROOT/'data'/'apex.sqlite3')
    p.add_argument('--port',type=int)
    p.add_argument('--no-api',action='store_true')
    p.add_argument('--lang',choices=('zh','en'))
    p.add_argument('--configure',action='store_true')
    p.add_argument('--workshop',action='store_true')
    p.add_argument('--install',action='store_true')
    p.add_argument('--mod-dir',type=Path,default=home()/'mod')
    p.add_argument('--targets',default=TARGETS)
    p.add_argument('--interval',default='weekly')
    p.add_argument('--diplomacy',default='weekly')
    p.add_argument('--import-only',action='store_true')
    a=p.parse_args()
    from PySide6.QtWidgets import QApplication,QMessageBox
    from PySide6.QtCore import QLockFile
    from desktop import Window, theme
    import i18n
    i18n.use(a.lang or 'zh')
    application=QApplication([sys.argv[0]])
    application.setApplicationName('Apex Telemetry')
    theme(application)
    try:
        if a.install and not a.configure:
            old=a.mod_dir/'apex_telemetry'/'common'/'on_actions'/'apex_telemetry.txt'
            if old.is_file():restore_probe(a,old)
            path=install(a.mod_dir,a.targets,a.interval,a.diplomacy)
            QMessageBox.information(None,display('采集模组已安装'),display('请在测试播放集中启用 Apex Telemetry - Observer，重启游戏后推进一天。\n\n'+str(path)))
            return 0
        a.db=a.db.resolve()
        a.db.parent.mkdir(parents=True,exist_ok=True)
        lock=QLockFile(str(a.db.parent/'apex-telemetry.lock'))
        lock.setStaleLockTime(0)
        if not lock.tryLock(100):
            QMessageBox.information(None,'Apex Telemetry',display('此记录库已有采集窗口在运行，或目录不可写。'))
            return 1
        if a.import_only:
            worker=Collector(a.logs,a.db)
            try:
                while True:
                    before=worker.state()
                    if not worker.poll() and before==worker.state(): break
            finally: worker.close()
            return 0
        from workspaces import Library
        lib=Library(a.db,home())
        if '--logs' in sys.argv: lib.cfg['paths']['logs']=str(a.logs.resolve())
        if '--mod-dir' in sys.argv: lib.cfg['paths']['mods']=str(a.mod_dir.resolve())
        if a.lang:lib.cfg['language']=a.lang
        if a.configure and (a.install or a.workshop):lib.cfg['workshop']=bool(a.workshop)
        if a.configure or a.lang:lib.store()
        i18n.use(lib.cfg.get('language','zh'))
        lib.apply(a)
        theme(application,lib.cfg.get('light',False))
        probe=a.mod_dir/'apex_telemetry'/'common'/'on_actions'/'apex_telemetry.txt'
        if probe.exists() and not lib.cfg.get('workshop'):restore_probe(a,probe)
        if a.configure:
            if a.install:install(a.mod_dir,a.targets,a.interval if probe.exists() else 'weekly',a.diplomacy)
            return 0
        api_options(a,lib.cfg)
        window=Window(a,export)
        application.main_window=window
        window.show()
        application.aboutToQuit.connect(window.stop)
        return application.exec()
    except Exception as e:
        QMessageBox.critical(None,display('启动失败'),display(str(e)))
        return 1

if __name__=='__main__': sys.exit(main())


"""Workspace lifecycle, HOI4 location discovery and non-destructive save capture."""
import contextlib, datetime, hashlib, json, os, re, shutil, sqlite3, string, time, uuid
from pathlib import Path
from collector import Collector,connect,recent_runs
from log_archive import LogArchive,baseline as log_baseline
from probe import SAVE_KEYS
from save_reader import peek,cached,transaction
from i18n import choose
MAX_RUNS=20
def checked_name(name,limit):
    name=name.strip()
    if not name or len(name)>limit or not name.replace('\u3000',' ').isprintable():
        raise ValueError(choose(f'请输入 1–{limit} 个可显示字符。',f'Enter 1–{limit} printable characters.'))
    return name

def set_run_name(c,run,name):
    key=f'run_name:{run}'
    if name is None:
        c.execute('DELETE FROM state WHERE key=?',(key,))
    else:
        c.execute('INSERT OR REPLACE INTO state(key,val) VALUES(?,?)',(key,json.dumps(checked_name(name,100))))

def next_run_number(c,folder):
    """Reuse the lowest free number without claiming an existing directory."""
    occupied={row[0] for row in c.execute('SELECT id FROM runs')}
    number=1
    while number in occupied or os.path.lexists(folder/f'第 {number:02} 局'):
        number+=1
    return number

def save_run_order(c,ids):
    c.execute("INSERT OR REPLACE INTO state VALUES('run_order',?)",(json.dumps(ids),))

def now():return datetime.datetime.now().isoformat(timespec='seconds')
def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default

def discover(home,known=None):
    docs=Path(home)
    roots=[]
    if os.name=='nt':
        import winreg
        for hive,key,name in [(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam','SteamPath'),
                              (winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\WOW6432Node\Valve\Steam','InstallPath')]:
            try:
                with winreg.OpenKey(hive,key) as k:roots.append(Path(winreg.QueryValueEx(k,name)[0]))
            except OSError:pass
    for env in ('ProgramFiles(x86)','ProgramFiles'):
        if os.getenv(env):roots.append(Path(os.environ[env])/'Steam')
    for base in list(roots):
        vdf=base/'steamapps'/'libraryfolders.vdf'
        try:
            for s in re.findall(r'"path"\s*"([^"]+)"',vdf.read_text(encoding='utf8',errors='ignore')):
                roots.append(Path(s.replace('\\\\','\\')))
        except OSError:pass
    if os.name=='nt':
        import ctypes
        for drive in string.ascii_uppercase:
            p=drive+':/'
            if ctypes.windll.kernel32.GetDriveTypeW(p)==3:
                roots.extend(Path(p)/d for d in ('Steam','SteamLibrary','Games/Steam','Games/SteamLibrary'))
    games=[]
    if known:games.append(Path(known))
    if os.environ.get('HOI4_GAME'):games.append(Path(os.environ['HOI4_GAME']))
    for base in dict.fromkeys(roots):
        apps=base/'steamapps'
        games.append(apps/'common'/'Hearts of Iron IV')
        try:
            m=re.search(r'"installdir"\s*"([^"]+)"',(apps/'appmanifest_394360.acf').read_text(encoding='utf8'))
            if m:games.append(apps/'common'/m[1])
        except OSError:pass
    game=next((p for p in games if (p/'hoi4.exe').is_file()),None)
    candidates=[docs,Path.home()/'Documents'/'Paradox Interactive'/'Hearts of Iron IV']
    if os.getenv('OneDrive'):candidates.append(Path(os.environ['OneDrive'])/'Documents'/'Paradox Interactive'/'Hearts of Iron IV')
    docs=next((p for p in candidates if (p/'settings.txt').exists() or (p/'logs').is_dir()),docs)
    return paths(game,docs)
def paths(game,docs):
    game=Path(game) if game else None;docs=Path(docs)
    return {'game':str(game or ''),'user':str(docs),'logs':str(docs/'logs'),'saves':str(docs/'save games'),
            'mods':str(docs/'mod'),'workshop':str(game.parent.parent/'workshop'/'content'/'394360') if game else ''}
def valid_path(k,p):
    if not p:return False
    if k=='game':return (Path(p)/'hoi4.exe').is_file()
    return Path(p).is_dir()
def tree(run_dir):
    for name in ('自动存档','存档报告','导出'):(run_dir/name).mkdir(exist_ok=True,parents=True)
def signature(f):
    s=f.stat()
    return [s.st_size,s.st_mtime_ns]
def autosaves(folder):
    result={}
    if not Path(folder).is_dir():return result
    for p in Path(folder).glob('autosave*.hoi4',case_sensitive=False):
        if not re.match(r'^autosave(?:[ _.-]?\d+)?$',p.stem,re.I):continue
        try:result[p.name]=signature(p)
        except FileNotFoundError:pass
    return result
def record_paths(folder):return sorted(folder.glob('第 * 局/自动存档/*.hoi4'))
def seed(logs,run):
    state=dict(root=str(Path(logs).resolve()),run=run,active=False,last='',partial={})
    for name in ('game','ai'):
        try:
            with (Path(logs)/(name+'.log')).open('rb') as f:
                n=f.seek(0,2);f.seek(max(0,n-96))
                state[name]=dict(pos=n,anchor=f.read().hex())
        except FileNotFoundError:pass
    return state
def index_save(c,run,aid,report):
    date=report.get('date','')
    if not re.fullmatch(r'\d{4}\.\d{2}\.\d{2}(?:\.\d{2})?',date):return
    rows=[(run,aid,date,t,json.dumps({key:v.get(raw) for raw,key in SAVE_KEYS.items()}))
          for t,v in report['countries'].items()]
    c.executemany('INSERT OR REPLACE INTO save_samples VALUES(?,?,?,?,?)',rows)
    c.executemany('INSERT OR REPLACE INTO forces VALUES(?,?,?,?)',[
        (run,t,aid,json.dumps(v['formations'],ensure_ascii=False,separators=(',',':')))
        for t,v in report['countries'].items() if 'formations' in v])
    if report.get('schema',0)>=4:c.execute('INSERT OR REPLACE INTO force_index VALUES(?)',(aid,))
def force_schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS forces(run INTEGER,tag TEXT,aid INTEGER,data TEXT,PRIMARY KEY(run,tag,aid));
    CREATE TABLE IF NOT EXISTS force_index(aid INTEGER PRIMARY KEY);
    """)
def create_schema(db,logs):
    worker=Collector(logs,db,managed=True)
    worker.c.executescript("""
    CREATE TABLE IF NOT EXISTS sessions(run INTEGER PRIMARY KEY, ended TEXT, campaign TEXT, note TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS archives(id INTEGER PRIMARY KEY, run INTEGER, file TEXT, original TEXT, stamp TEXT, campaign TEXT, bytes INTEGER, digest TEXT, captured TEXT, UNIQUE(run,digest));
    CREATE TABLE IF NOT EXISTS save_samples(run INTEGER,aid INTEGER,stamp TEXT,tag TEXT,data TEXT,PRIMARY KEY(run,aid,tag));
    CREATE INDEX IF NOT EXISTS archive_tags ON save_samples(run,tag,stamp);
    CREATE TRIGGER IF NOT EXISTS max_runs BEFORE INSERT ON runs WHEN (SELECT count(*) FROM runs)>=20 BEGIN SELECT RAISE(ABORT,'工作区已达 20 局上限'); END;
    """)
    force_schema(worker.c);worker.close()

class Library:
    def __init__(self,legacy,home):
        self.legacy=Path(legacy); self.base=self.legacy.parent
        self.root=(self.base.parent if self.base.name=='data' else self.base)/'工作区'
        self.root.mkdir(parents=True,exist_ok=True)
        self.config=self.base/'desktop.json'
        self.cfg=read(self.config) or {'light':False,'paths':discover(home),'current':''}
        self.space=self.cfg.get('current','')
        self.migrate()
        if self.space not in self.list():
            if self.list():self.select(next(iter(self.list())))
            else:
                prior=self.legacy.exists() and self.legacy.stat().st_size>0
                ids=[]
                if prior:
                    with contextlib.closing(connect(self.legacy)) as src:
                        ids=[r[0] for r in src.execute('SELECT id FROM runs ORDER BY id')]
                if not ids:self.create('原版基线','原版')
                for start in range(0,len(ids),MAX_RUNS):
                    name='历史记录' if len(ids)<=MAX_RUNS else f'历史记录 {1+start//MAX_RUNS}'
                    self.create(name,'旧版导入',legacy=ids[start:start+MAX_RUNS])
    def new_path(self,name):
        slug=re.sub(r'[<>:"/\\|?*\x00-\x1f]+','_',name).strip(' .')[:56].rstrip(' .') or '测试'
        n=max([int(m[1]) for f in self.root.iterdir() if (m:=re.match(r'^(\d+) ',f.name))]+[0])+1
        return self.root/f'{n:02} {slug}'
    def migrate(self):
        """Publish a complete v1.2 copy by one rename. The legacy tree stays intact."""
        old=self.base/'workspaces'
        if not old.exists() or self.cfg.get('layout',0)>=2:return
        mapping={v.get('imported_from'):k for k,v in self.list().items()}
        for f in sorted(old.glob('ws-*/workspace.json')):
            source=f.parent
            if source.name in mapping:continue
            data=read(f);dest=self.new_path(data['name'])
            temp=self.root/('.迁移中-'+uuid.uuid4().hex[:8]);temp.mkdir()
            db=source/'telemetry.sqlite3'
            if not db.exists():raise ValueError('旧工作区缺少遥测库 '+source.name)
            with contextlib.closing(connect(db)) as src,contextlib.closing(connect(temp/'遥测.sqlite3')) as target:
                src.backup(target)
                if target.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('旧库检查失败')
            for child in source.iterdir():
                if child.name in ('workspace.json','telemetry.sqlite3','telemetry.sqlite3-wal','telemetry.sqlite3-shm'):continue
                if re.fullmatch(r'run-\d+',child.name):
                    out=temp/f'第 {int(child.name[4:]):02} 局';out.mkdir()
                    for item in child.iterdir():
                        new={'saves':'自动存档','reports':'存档报告','exports':'导出','run.json':'对局信息.json'}.get(item.name,item.name)
                        if item.is_dir():shutil.copytree(item,out/new)
                        else:shutil.copy2(item,out/new)
                    tree(out)
                elif child.is_dir():shutil.copytree(child,temp/('导出' if child.name=='exports' else child.name))
                else:shutil.copy2(child,temp/child.name)
            (temp/'导出').mkdir(exist_ok=True)
            create_schema(temp/'遥测.sqlite3',self.cfg['paths']['logs'])
            with contextlib.closing(connect(temp/'遥测.sqlite3')) as conn,conn:
                for aid,run,file in conn.execute('SELECT id,run,file FROM archives'):
                    report=temp/f'第 {run:02} 局'/'存档报告'/(Path(file).stem+'.json')
                    if report.exists():
                        try:index_save(conn,run,aid,read(report))
                        except (ValueError,KeyError):pass
            data.update(imported_from=source.name,id=dest.name)
            transaction(temp/'工作区信息.json',data)
            temp.rename(dest);mapping[source.name]=dest.name
        self.space=mapping.get(self.space,self.space)
        self.cfg.update(layout=2,current=self.space);self.store()
    @property
    def path(self):return self.root/self.space
    @property
    def db(self):return self.path/'遥测.sqlite3'
    @property
    def meta(self):return read(self.path/'工作区信息.json')
    def list(self):
        return {p.parent.name:read(p) for p in sorted(self.root.glob('[0-9]* */工作区信息.json'))}
    def store(self):transaction(self.config,self.cfg)
    def select(self,ident):
        if ident not in self.list():raise ValueError('未知工作区')
        self.space=ident; self.cfg['current']=ident;self.store()
    def create(self,name,profile='',version='',notes='',legacy=False):
        name=name.strip()
        if not name or len(name)>64:raise ValueError('工作区名称需要 1–64 个字符')
        if name.casefold() in [v['name'].casefold() for v in self.list().values()]:raise ValueError('已有同名工作区')
        folder=self.new_path(name);folder.mkdir()
        db=folder/'遥测.sqlite3';(folder/'导出').mkdir()
        create_schema(db,self.cfg['paths']['logs'])
        data=dict(name=name,profile=profile,version=version,notes=notes,created=now(),id=folder.name)
        if legacy:
            with contextlib.closing(connect(db)) as c,c:
                c.execute('ATTACH DATABASE ? AS old',(str(self.legacy),))
                for table,key in [('runs','id'),('records','run'),('latest','run')]:
                    c.execute(f'INSERT INTO main.{table} SELECT * FROM old.{table} WHERE {key} BETWEEN ? AND ?', (legacy[0],legacy[-1]))
                c.execute("DELETE FROM state WHERE key='war_index'")
                for id_,started,reason in c.execute('SELECT id,started,reason FROM runs'):
                    root=folder/f'第 {id_:02} 局';tree(root)
                    transaction(root/'对局信息.json',dict(run=id_,started=started,reason=reason,legacy=True))
                    c.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?,?,'legacy')",(id_,now(),'',reason))
        transaction(folder/'工作区信息.json',data);self.select(folder.name)
    def rename(self,ident,name,run=None):
        """Rename in place. Keep path IDs, recorded notes and session order stable."""
        spaces=self.list()
        if ident!=self.space or ident not in spaces or spaces[ident].get('id')!=ident:
            raise ValueError(choose('工作区已变更。','The selected workspace changed.'))
        if run is None:
            name=checked_name(name,64)
            if any(k!=ident and v['name'].casefold()==name.casefold() for k,v in spaces.items()):
                raise ValueError(choose('已有同名工作区。','A workspace with that name already exists.'))
            transaction(self.path/'工作区信息.json',dict(spaces[ident],name=name))
            return
        with contextlib.closing(sqlite3.connect(self.db.resolve().as_uri()+'?mode=rw',uri=True,timeout=2)) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if type(run)!=int or not c.execute('SELECT 1 FROM runs WHERE id=?',(run,)).fetchone():
                raise ValueError(choose('找不到所选对局。','The selected run no longer exists.'))
            set_run_name(c,run,name)
    def apply(self,opts):
        opts.db=self.db;opts.logs=Path(self.cfg['paths']['logs']);opts.mod_dir=Path(self.cfg['paths']['mods'])
        opts.saves=Path(self.cfg['paths']['saves']);opts.lib=self
    def remove(self,ident,run=None):
        """Called only after the UI's writers and readers have been stopped."""
        if ident!=self.space or ident not in self.list():raise ValueError('Workspace changed')
        folder=self.path
        def real_child(path,parent):
            if (path.is_symlink() or path.is_junction() or path.resolve().parent!=parent.resolve()
                    or not path.is_dir()):raise ValueError('Unsafe workspace path: '+str(path))
        real_child(folder,self.root)
        if self.meta.get('id')!=ident or not self.db.is_file() or self.db.resolve()!=folder.resolve()/self.db.name:
            raise ValueError('Invalid workspace metadata')
        if run is not None and (type(run)!=int or run<=0):raise ValueError('Invalid run')
        target=folder if run is None else folder/f'第 {run:02} 局'
        staged=target.with_name('.pending-delete-'+uuid.uuid4().hex)
        moved=False
        try:
            with contextlib.closing(connect(self.db)) as c,c:
                c.execute('BEGIN IMMEDIATE')
                row=c.execute("SELECT val FROM state WHERE key='recording'").fetchone()
                if row and json.loads(row[0]).get('id'):raise ValueError('Stop recording first')
                if run is not None:
                    if not c.execute('SELECT 1 FROM runs WHERE id=?',(run,)).fetchone():raise ValueError('Unknown run')
                    if target.exists() or target.is_symlink() or target.is_junction():
                        real_child(target,folder)
                        if read(target/'对局信息.json',{}).get('run')!=run:raise ValueError('Run metadata mismatch')
                        target.rename(staged);moved=True
                    c.execute("DELETE FROM state WHERE key='next_run'")
                    c.execute('DELETE FROM force_index WHERE aid IN (SELECT id FROM archives WHERE run=?)',(run,))
                    for name in ('forces','save_samples','archives','sessions','war_periods','latest','records'):
                        c.execute(f'DELETE FROM {name} WHERE run=?',(run,))
                    c.execute("DELETE FROM state WHERE key='offsets' AND json_extract(val,'$.run')=?",(run,))
                    c.execute("DELETE FROM state WHERE key='log_archive' AND json_extract(val,'$.run')=?",(run,))
                    c.execute('DELETE FROM runs WHERE id=?',(run,))
                    set_run_name(c,run,None)
                    save_run_order(c,[r[0] for r in recent_runs(c)][::-1])
            if run is None:
                folder.rename(staged);moved=True
                remaining=self.list()
                if remaining:self.select(next(iter(remaining)))
                else:self.create('原版基线','原版')
        except Exception:
            if moved and not target.exists():staged.rename(target)
            if run is None and folder.exists():self.select(ident)
            raise
        if moved:
            try:shutil.rmtree(staged)
            except OSError as e:raise OSError(f'Deleted from library. Check remaining files in {staged}: {e}') from e

class Full(Exception):pass
class Recorder:
    def __init__(self,opts):
        self.opts=opts;self.folder=opts.db.parent;self.saves=opts.saves
        self.worker=Collector(opts.logs,opts.db,managed=True);self.c=self.worker.c
        force_schema(self.c)
        self.backlog=list(self.c.execute('SELECT id,run,file FROM archives WHERE id NOT IN (SELECT aid FROM force_index) ORDER BY id'))
        self.pending={};self.warning=''
        self.session=self.get('recording',{});self.active=self.session.get('id',0)
        self.saved=self.count_saves()
        self.continuous=bool(self.session.get('continuous',True))
        self.logs=None;self.closed=False
        if self.active and self.session.get('archive_logs',True):
            state=self.get('log_archive',{})
            if state.get('run')!=self.active or state.get('root')!=str(self.opts.logs.resolve()):
                state=self.new_log_state(self.active,self.worker.state())
                with self.c:self.put('log_archive',state)
            self.logs=LogArchive(self.opts.logs,self.folder/f'第 {self.active:02} 局',state)
    def new_log_state(self,run,offsets,auto=False):
        files={};waiting=False
        if auto and self.logs:
            waiting=self.logs.state.get('waiting',False)
            for k,v in self.logs.state['files'].items():
                files[k]={field:v[field] for field in ('pos','anchor','identity','waiting') if field in v}
        else:
            try:files=log_baseline(self.opts.logs,offsets)
            except OSError:
                self.warning='无法读取游戏日志目录'
                waiting=True
        return dict(run=run,root=str(self.opts.logs.resolve()),files=files,count=0,bytes=0,waiting=waiting)
    def poll_logs(self):
        n=self.worker.poll(self.boundary)
        if self.active and self.logs:
            previous=json.dumps(self.logs.state)
            self.logs.sync(self.worker.log_limits,self.worker.more)
            if previous!=json.dumps(self.logs.state):
                with self.c:self.put('log_archive',self.logs.state)
        return n
    def get(self,key,default):
        r=self.c.execute('SELECT val FROM state WHERE key=?',(key,)).fetchone()
        return json.loads(r[0]) if r else default
    def put(self,key,val):
        self.c.execute('INSERT OR REPLACE INTO state VALUES (?,?)',(key,json.dumps(val,ensure_ascii=False)))
    def count_saves(self):
        return self.c.execute('SELECT count(*) FROM archives WHERE run=?',(self.active,)).fetchone()[0]
    def count(self):return self.c.execute('SELECT count(*) FROM runs').fetchone()[0]
    def close(self):
        if self.closed:return
        self.closed=True
        try:
            if self.active and self.logs:
                self.poll_logs()
                while self.worker.more:self.poll_logs()
        except (Full,OSError,sqlite3.Error,ValueError):
            # The saved cursors allow an active session to resume at next launch.
            pass
        finally:self.worker.close()
    def start(self,note='',continuous=True,auto=False,archive_logs=True,name=''):
        if self.active:raise ValueError('已有正在记录的测试')
        if self.count()>=MAX_RUNS:raise Full('当前工作区已满 20 局。请新建工作区，历史记录不会被覆盖。')
        if auto:archive_logs=self.session.get('archive_logs',True)
        self.warning=''
        try:mods=read(self.opts.logs.parent/'dlc_load.json',{}).get('enabled_mods',[])
        except (ValueError,OSError):mods=[]
        try:version=read(Path(self.opts.lib.cfg['paths']['game'])/'launcher-settings.json',{}).get('rawVersion','')
        except (ValueError,OSError):version=''
        with self.c:
            # Retire the old high-water mark and acquire a write lock before choosing a slot.
            self.c.execute("DELETE FROM state WHERE key='next_run'")
            order=[r[0] for r in recent_runs(self.c)][::-1]
            run=self.worker.start(note.strip()[:100] or '游戏测试',next_run_number(self.c,self.folder))
            set_run_name(self.c,run,name if name.strip() else None)
            save_run_order(self.c,order+[run])
            root=self.folder/f'第 {run:02} 局'
            root.mkdir()
            tree(root)
            transaction(root/'对局信息.json',dict(run=run,started=now(),note=note,workspace=self.opts.lib.meta,
                        launcher_mods=mods,game_version=version,continuous=continuous,archive_logs=archive_logs))
            self.c.execute("INSERT INTO sessions VALUES (?,NULL,'',?,'live')",(run,note))
            state=self.worker.state() if auto else seed(self.opts.logs,run)
            state.update(run=run,active=False,last='',partial={},opponents={})
            self.put('offsets',state)
            baseline=self.session.get('seen',{}) if auto else autosaves(self.saves)
            self.session=dict(id=run,seen=baseline,continuous=continuous,launch=False,campaign='',archive_logs=archive_logs)
            if archive_logs:
                log_state=self.new_log_state(run,state,auto)
                self.put('log_archive',log_state)
            self.put('recording',self.session)
        self.logs=LogArchive(self.opts.logs,root,log_state) if archive_logs else None
        self.active=run;self.saved=0;self.continuous=continuous
        self.pending.clear()
        return run
    def finish(self,drain=True):
        if not self.active:return
        if drain:
            for _ in range(200):
                old=self.worker.state();self.poll_logs()
                if self.worker.state()==old:break
            self.capture(force=True)
            if self.pending:raise ValueError('自动存档仍在写入，稍后再结束本局')
            if not self.active:return
        end=now();info=self.folder/f'第 {self.active:02} 局'/'对局信息.json'
        data=read(info,{});data.update(ended=end,saves=self.saved,campaign=self.session.get('campaign'))
        if self.logs:
            data.update(archive_logs=True,log_files=self.logs.state['count'],log_bytes=self.logs.state['bytes'],
                        log_warning=self.logs.warning)
        transaction(info,data)
        with self.c:
            self.c.execute('UPDATE sessions SET ended=? WHERE run=?',(end,self.active))
            self.session['id']=0;self.put('recording',self.session)
        self.active=0;self.pending.clear()
    def advance(self,reason):
        self.finish(False)
        self.start(reason,True,auto=True)
    def boundary(self,state):
        if self.continuous and (self.session.get('launch') or self.saved or state.get('active')):
            previous=self.active
            if self.pending:self.capture(force=True)
            if self.active==previous:self.advance('检测到新开局或读档')
        self.session['launch']=True
        with self.c:self.put('recording',self.session)
    def poll(self):
        if not self.active:
            if self.backlog:
                aid,run,name=self.backlog.pop()
                root=self.folder/f'第 {run:02} 局'
                try:
                    src=root/'自动存档'/Path(name).name
                    report=cached(src,root/'存档报告'/(src.stem+'.json'),self.opts.lib.cfg['paths'].get('game',''))
                    with self.c:index_save(self.c,run,aid,report)
                except Exception as ex:self.warning='旧存档编制索引未更新 · '+str(ex)
            return 0
        n=self.poll_logs()
        while self.worker.more:n+=self.poll_logs()
        self.capture()
        return n
    def capture(self,force=False):
        if not self.saves.is_dir():
            self.warning='未找到自动存档目录';return
        current=autosaves(self.saves);clock=time.monotonic()
        for prev in list(self.pending):
            if prev not in current:self.pending.pop(prev)
        for name,sig in sorted(current.items(),key=lambda p:p[1][1]):
            if sig==self.session['seen'].get(name):
                self.pending.pop(name,None);continue
            if self.pending.get(name,(None,))[0]!=sig:self.pending[name]=(sig,clock)
            if not force and clock-self.pending[name][1]<1.3:continue
            if not sig[0]:
                if clock-self.pending[name][1]>10:
                    self.pending.pop(name,None);self.warning='发现空自动存档，等待下次写入'
                continue
            if force and time.time_ns()-sig[1]<1200000000:continue
            src=self.saves/name
            try:
                if self.archive(src,sig):
                    self.session['seen'][name]=sig;self.pending.pop(name,None)
                    with self.c:self.put('recording',self.session)
            except (PermissionError,FileNotFoundError) as e:self.warning='等待存档写完 · '+str(e)
    def archive(self,src,sig):
        try:meta=peek(src)
        except Exception:meta={}
        campaign=meta.get('campaign','')
        if self.continuous and campaign and self.session.get('campaign') and campaign!=self.session['campaign']:
            self.advance('存档的对局标识变化')
        root=self.folder/f'第 {self.active:02} 局'
        if shutil.disk_usage(root).free<sig[0]+128*1024*1024:raise OSError('磁盘空间不足，已暂停存档复制')
        temp=root/'自动存档'/('.'+uuid.uuid4().hex+'.part')
        try:
            h=hashlib.sha256()
            with src.open('rb') as f,temp.open('xb') as out:
                for chunk in iter(lambda:f.read(1024*1024),b''):
                    h.update(chunk);out.write(chunk)
            if signature(src)!=sig or temp.stat().st_size!=sig[0]:return False
            digest=h.hexdigest()
            if self.c.execute('SELECT 1 FROM archives WHERE run=? AND digest=?',(self.active,digest)).fetchone():return True
            stamp=re.sub(r'[^0-9.]','',meta.get('date',''))[:20] or 'unknown'
            dest=temp.parent/f'{self.saved+1:04} - {stamp} - 自动存档.hoi4'
            if dest.exists():
                dest=dest.with_name(dest.stem+' - '+uuid.uuid4().hex[:6]+dest.suffix)
            temp.rename(dest)
            with self.c:
                aid=self.c.execute('INSERT INTO archives(run,file,original,stamp,campaign,bytes,digest,captured) VALUES(?,?,?,?,?,?,?,?)',
                               (self.active,dest.name,src.name,stamp,campaign,sig[0],digest,now())).lastrowid
                if campaign:
                    self.session['campaign']=campaign
                    self.c.execute('UPDATE sessions SET campaign=? WHERE run=?',(campaign,self.active))
                self.put('recording',self.session)
            self.saved+=1
            try:
                report=cached(dest,root/'存档报告'/(dest.stem+'.json'),self.opts.lib.cfg['paths'].get('game',''))
                with self.c:index_save(self.c,self.active,aid,report)
                self.warning='；'.join(report.get('warnings',[]))
            except Exception as e:self.warning='已转存，解析失败 · '+str(e)
            return True
        finally:temp.unlink(missing_ok=True)

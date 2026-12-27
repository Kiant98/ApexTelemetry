"""Incremental local copies of HOI4 logs, independent of the parsed telemetry."""
import hashlib
import os
import shutil
from pathlib import Path

CHUNK=1024*1024
RESERVE=128*CHUNK

def fingerprint(f,end):
    f.seek(max(0,end-96))
    return hashlib.sha256(f.read(min(96,end))).hexdigest()

def sources(folder):
    for p in folder.iterdir():
        if p.suffix.lower()=='.log' and not p.is_symlink() and p.is_file():
            yield p

def baseline(folder,offsets):
    """Seed existing files at EOF, aligned with the collector for game and ai."""
    files={}
    if folder.is_dir():
        for path in sources(folder):
            key=path.name.lower()
            try:
                with path.open('rb') as f:
                    st=os.fstat(f.fileno())
                    seed=offsets.get(path.stem.lower()) if key in ('game.log','ai.log') else None
                    pos=seed['pos'] if seed else st.st_size
                    anchor=hashlib.sha256(bytes.fromhex(seed['anchor'])).hexdigest() if seed else fingerprint(f,pos)
                    files[key]=dict(pos=pos,anchor=anchor,identity=st.st_ino)
            except FileNotFoundError:continue
            except OSError:
                # A sharing violation on one log must not discard every other baseline.
                files[key]={'waiting':True}
    return files

class LogArchive:
    def __init__(self,source,run_dir,state):
        self.source=Path(source)
        self.folder=run_dir/'游戏日志'
        self.state=state
        self.warning=''

    def next_file(self,name):
        dest=self.folder/name
        n=1
        while dest.exists() or dest.is_symlink():
            n+=1
            dest=self.folder/f'{Path(name).stem}.{n:03}.log'
        return dest

    def append(self,path,limit):
        files=self.state['files']
        key=path.name.lower()
        old=files.get(key,{})
        with path.open('rb') as f:
            st=os.fstat(f.fileno())
            end=min(st.st_size,limit) if limit is not None else st.st_size
            if old.get('waiting'):
                files[key]=dict(pos=st.st_size,anchor=fingerprint(f,st.st_size),identity=st.st_ino)
                return
            pos=old.get('pos',0)
            if old and (st.st_ino!=old['identity'] or st.st_size<pos or fingerprint(f,pos)!=old['anchor']):
                old={};pos=0
                files.pop(key,None)
            if end<=pos:return
            if shutil.disk_usage(self.folder).free<RESERVE+end-pos:
                raise OSError('磁盘空间不足')
            dest=None
            name=old.get('name')
            if name and Path(name).name==name and name.lower().endswith('.log'):
                p=self.folder/name
                if p.is_file() and not p.is_symlink():
                    stat=p.stat()
                    if stat.st_nlink==1 and stat.st_size==old['size'] and stat.st_ino==old['output']:
                        dest=p
            created=dest is None
            if created:dest=self.next_file(path.name)
            f.seek(pos)
            with dest.open('xb' if created else 'ab',buffering=0) as out:
                if created:self.state['count']+=1
                try:
                    while pos<end:
                        data=f.read(min(CHUNK,end-pos))
                        if not data:break
                        written=out.write(data)
                        if not written:raise OSError('日志写入失败')
                        pos+=written
                        self.state['bytes']+=written
                        if written!=len(data):raise OSError('日志写入不完整')
                finally:
                    info=os.fstat(out.fileno())
                    files[key]=dict(pos=pos,anchor=fingerprint(f,pos),identity=st.st_ino,
                                    name=dest.name,size=info.st_size,output=info.st_ino)

    def sync(self,limits,split_pending=False):
        self.warning=''
        try:
            if not self.source.is_dir():
                self.warning='未找到日志目录'
                return
            if self.folder.is_symlink() or self.folder.is_junction() or self.folder.parent.is_symlink() or self.folder.parent.is_junction():
                raise OSError('无效的归档目录')
            self.folder.mkdir(exist_ok=True)
            if self.folder.resolve()==self.source.resolve():raise OSError('日志目录与归档目录相同')
            if self.state.get('waiting'):
                self.state['files']=baseline(self.source,{})
                self.state.pop('waiting')
                return
            for path in sources(self.source):
                key=path.name.lower()
                if key in ('game.log','ai.log'):
                    if key not in limits:continue
                elif split_pending:continue
                try:self.append(path,limits.get(key))
                except FileNotFoundError:continue
                except OSError as e:self.warning='游戏日志转存失败 · '+path.name+' · '+str(e.strerror or e)
        except OSError as e:self.warning='游戏日志转存失败 · '+str(e.strerror or e)

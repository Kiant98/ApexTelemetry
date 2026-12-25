"""Manual GitHub Releases check. No startup requests, uploads, credentials or unattended execution."""
import hashlib,json,os,re,subprocess,tempfile
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit
from contract import ROOT,VERSION
from release_policy import channel,version
from i18n import choose
DEFAULT_REPOSITORY='Kiant98/ApexTelemetry'
MAX=256*1024*1024

def repository(text):
    s=re.sub(r'^https://github\.com/','',text.strip(),flags=re.I).rstrip('/').removesuffix('.git')
    if not re.fullmatch(r'[a-zA-Z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}',s):
        raise ValueError(choose('请填写 GitHub 的 owner/repo。','Enter a GitHub owner/repo.'))
    return s
def stable(info):
    return not (info.get('draft') or info.get('prerelease')) and channel(info['tag_name'])=='stable'
def asset(repo,info):
    tag=info['tag_name']
    if not stable(info) or version(tag)<=version(VERSION):return None
    name='ApexTelemetry-'+tag.removeprefix('v')+'-Setup-Windows-x64.exe'
    expected=f'https://github.com/{repository(repo)}/releases/download/{tag}/{name}'
    for a in info['assets']:
        if a.get('name')!=name:continue
        if (a.get('browser_download_url')!=expected or not 0<a.get('size',0)<=MAX or
            not re.fullmatch('sha256:[0-9a-f]{64}',a.get('digest') or '')):
            raise ValueError(choose('安装包地址、大小或 SHA-256 信息无效。','Invalid URL, size or SHA-256 digest.'))
        return dict(name=name,tag=tag,url=expected,digest=a['digest'][7:],size=a['size'])
    raise ValueError(choose('发布页缺少对应安装包 ','Missing installer ')+name)
def check_host(response):
    final=urlsplit(response.geturl())
    if final.scheme!='https' or final.netloc not in ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'):
        raise ValueError('Unexpected download host')

def public_release(repo,source):
    """Read the stable tag from GitHub's public redirect when the API is limited."""
    base=f'https://github.com/{repo}/releases/'
    headers={'User-Agent':'ApexTelemetry/'+VERSION}
    with source(Request(base+'latest',headers=headers),timeout=12) as f:
        final=urlsplit(f.geturl())
        match=re.fullmatch('/'+re.escape(repo)+r'/releases/tag/(v?[0-9]+\.[0-9]+\.[0-9]+)',final.path,re.I)
        if final.scheme!='https' or final.netloc!='github.com' or not match:
            raise ValueError(choose('无法确认 GitHub 最新稳定版标签。','Could not verify the latest GitHub release tag.'))
        tag=match[1]
    info=dict(tag_name=tag,assets=[])
    if version(tag)<=version(VERSION):return info
    # Only offer an installer if its checksum and exact size are available.
    stem='ApexTelemetry-'+tag.removeprefix('v')
    name=stem+'-Setup-Windows-x64.exe'
    folder=base+'download/'+tag+'/'
    with source(Request(folder+stem+'-SHA256.txt',headers=headers),timeout=12) as f:
        check_host(f)
        data=f.read(32769)
    matches=re.findall(r'^([a-fA-F0-9]{64})[ \t]+\*?'+re.escape(name)+r'\r?$',data.decode('utf-8-sig'),re.M)
    if len(data)>32768 or len(matches)!=1:raise ValueError('Invalid SHA-256 manifest')
    with source(Request(folder+name,headers=headers,method='HEAD'),timeout=12) as f:
        check_host(f)
        size=int(f.headers.get('Content-Length','0'))
    info['assets'].append(dict(name=name,size=size,browser_download_url=folder+name,digest='sha256:'+matches[0].lower()))
    return info

def fetch(repo,source=urlopen):
    repo=repository(repo)
    url=f'https://api.github.com/repos/{repo}/releases/latest'
    try:
        with source(Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'ApexTelemetry/'+VERSION}),timeout=12) as f:
            info=json.loads(f.read(2097152))
    except HTTPError as ex:
        if ex.code not in (403,429):raise
        ex.close()
        try:info=public_release(repo,source)
        except (OSError,ValueError) as err:
            page=f'https://github.com/{repo}/releases/latest'
            raise ValueError(choose('GitHub API 已限流，暂时无法从发布页验证更新。请稍后重试或查看 ',
                                    'GitHub API rate limit reached. Could not verify the release. Retry later or visit ')+page) from err
    if not stable(info):
        raise ValueError(choose('未找到可验证的正式版。','No verified stable release found.'))
    return info['tag_name'],asset(repo,info)
def download(item,source=urlopen):
    h=hashlib.sha256();count=0
    with tempfile.TemporaryDirectory(prefix='ApexUpdate-') as stage:
        file=Path(stage)/item['name']
        with source(item['url'],timeout=25) as f,file.open('xb') as out:
            check_host(f)
            while chunk:=f.read(262144):
                count+=len(chunk)
                if count>item['size']:raise ValueError('Size mismatch')
                out.write(chunk);h.update(chunk)
        if count!=item['size'] or h.hexdigest()!=item['digest']:raise ValueError('SHA-256 mismatch')
        dest=Path(tempfile.mkdtemp(prefix='ApexInstaller-'))/file.name
        os.replace(file,dest);return dest

def updates(w):
    from PySide6.QtCore import QThread,Signal
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QMessageBox,QLabel,QPushButton
    class Task(QThread):
        result=Signal(object)
        def __init__(self,fn):super().__init__(w);self.fn=fn
        def run(self):
            try:self.result.emit(self.fn())
            except Exception as ex:self.result.emit(ex)
    d=QDialog(w);d.setWindowTitle(choose('检查更新','Check for updates'));d.resize(530,210)
    l=QVBoxLayout(d);l.addWidget(QLabel('Apex Telemetry   v'+VERSION+'   /   GitHub Releases'))
    field=QLineEdit(w.lib.cfg.get('release_repo') or DEFAULT_REPOSITORY);field.setPlaceholderText('owner/repo');l.addWidget(field)
    note=QLabel(choose('官方仓库为 Kiant98/ApexTelemetry。检查时会连接 GitHub，请仅使用可信仓库。','Official repository: Kiant98/ApexTelemetry. Checking connects to GitHub. Use trusted repositories only.'))
    note.setWordWrap(True);l.addWidget(note)
    check=QPushButton(choose('保存并检查','Save and check'));l.addWidget(check)
    def work(fn,done):
        field.setEnabled(False);check.setEnabled(False)
        job=Task(fn)
        def receive(value):
            field.setEnabled(True);check.setEnabled(True)
            if not d.isVisible():return
            if isinstance(value,Exception):note.setText(str(value));return
            done(value)
        job.result.connect(receive);job.finished.connect(job.deleteLater);job.start()
    def launch(path):
        note.setText(choose('校验通过。','SHA-256 verified. ')+str(path))
        if w.feed.active:
            note.setText(choose('采集期间不重启。结束本局后运行已校验的安装包 ','Capture active. Run the verified installer after capture ends. ')+str(path));return
        if QMessageBox.question(d,'Apex Telemetry',choose('已校验下载文件。关闭程序并打开安装向导？','Verified download. Close the app and run setup?'))!=QMessageBox.StandardButton.Yes:return
        try:subprocess.Popen([str(path),'--target',str(ROOT),'--lang',w.lib.cfg.get('language','zh')],cwd=str(path.parent))
        except OSError as ex:note.setText(str(ex));return
        d.accept();w.closing.exit_app()
    def offer(result):
        tag,item=result
        if not item:
            newer=version(VERSION)>version(tag)
            note.setText(choose('本机版本高于 GitHub 最新正式版 ','Local version is newer than the latest stable release ') + tag
                         if newer else choose('当前版本已是最新稳定版。','Already up to date.'))
            return
        name=field.text()+'   '+item['tag']+'   '+str(round(item['size']/1048576,1))+' MiB'
        note.setText(name)
        if QMessageBox.question(d,name,choose('从此仓库下载安装包并校验 SHA-256？','Download setup from this repository and verify SHA-256?'))==QMessageBox.StandardButton.Yes:
            note.setText(choose('下载中…','Downloading…'));work(lambda:download(item),launch)
    def start():
        try:repo=repository(field.text())
        except ValueError as ex:note.setText(str(ex));return
        w.lib.cfg['release_repo']=repo;w.lib.store();note.setText(choose('检查中…','Checking…'))
        work(lambda:fetch(repo),offer)
    check.clicked.connect(start);d.exec()
    for t in w.findChildren(Task):t.wait()
    d.deleteLater()

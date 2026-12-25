"""Build the Windows installer and the portable release from a source checkout."""
from pathlib import Path
import os,sys,tempfile,subprocess,zipfile,shutil,json
from contract import VERSION,openapi
from release_policy import require_stable,channel
from probe import install

BASE=Path(__file__).resolve().parent
NAME=f'ApexTelemetry-{VERSION}'
CSC=Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
BUILD=Path(os.getenv('APEX_BUILD',str(Path(tempfile.gettempdir())/'apex-release-1.5'))).resolve()
OUT=BUILD/'out'
def freeze():
    for entry,exe,kind in [('bridge','ApexTelemetryMCP','--console'),('app','ApexTelemetry','--windowed')]:
        cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--log-level','WARN','--onefile',kind,
             '--distpath',str(OUT),'--workpath',str(BUILD/'work'),'--specpath',str(BUILD),
             '--icon',str(BASE/'ApexTelemetry.ico'),'--name',exe,str(BASE/(entry+'.py'))]
        subprocess.run(cmd,check=True)
def package(test=False,workshop=False):
    if workshop:require_stable(VERSION)
    else:channel(VERSION)
    install(BASE,interval='weekly',register=False)
    (BASE/'openapi.json').write_text(json.dumps(openapi(),ensure_ascii=False,indent=2),encoding='utf8')
    # Only explicit source and documentation files. Exclude user event overrides, data and secrets.
    files=[x for x in BASE.glob('*.py')]+[BASE/x for x in (
        'README.md','RELEASING.md','intro-zh.svg',f'Apex Telemetry v{VERSION} 完整功能介绍.md','openapi.json','ApexTelemetry.ico','Setup.cs','COPYING.txt','NOTICE.md','UserGuide.md',
        'ReleaseNotes.md','使用说明.md','功能介绍与发布说明.md','AI接口.md','版本记录.md','安装采集模组.cmd',
        'English.cmd','apex_telemetry/descriptor.mod','apex_telemetry/common/on_actions/apex_telemetry.txt',
        'apex_telemetry/common/synchronized_dynamic_tokens/apex_telemetry.txt')]
    files+=list((BASE/'licenses').glob('*.txt'))
    payload=BUILD/'payload.zip'
    with zipfile.ZipFile(payload,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for p in files:z.write(p,p.relative_to(BASE))
        for file in ('ApexTelemetry.exe','ApexTelemetryMCP.exe'):z.write(OUT/file,file)
    with zipfile.ZipFile(payload) as z:
        assert z.testzip() is None
        assert not any(n.startswith(('data/','工作区/')) or n.endswith('.key') for n in z.namelist())
    exe=BASE.parent/(NAME+'-Setup-Windows-x64.exe') if not test else BUILD/'Setup-Test.exe'
    if workshop:exe=BUILD/('Workshop-Test.exe' if test else NAME+'-Workshop-Setup-x64.exe')
    cmd=[str(CSC),'/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001',
         '/win32icon:ApexTelemetry.ico','/out:'+str(exe),'/resource:'+str(payload)+',bundle',
         '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll',
         '/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll','/reference:Microsoft.CSharp.dll','Setup.cs']
    if test:cmd.insert(1,'/define:TESTING')
    if workshop:cmd.insert(1,'/define:WORKSHOP')
    subprocess.run(cmd,cwd=BASE,check=True)
    subprocess.run([str(exe),'--test-install' if test else '--verify-payload'],check=True,timeout=100)
    if not test and not workshop:shutil.copyfile(payload,BASE.parent/(NAME+'-Portable-Windows-x64.zip'))
    print(exe,exe.stat().st_size)
if __name__=='__main__':
    if '--workshop' in sys.argv:require_stable(VERSION)
    os.chdir(BASE);BUILD.mkdir(exist_ok=True,parents=True)
    if '--package-only' not in sys.argv:freeze()
    if '--freeze-only' not in sys.argv:package('--test' in sys.argv,'--workshop' in sys.argv)

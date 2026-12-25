"""Run with an isolated data folder, never writes to a campaign."""
import os,sys,time,tempfile,ctypes,statistics
from pathlib import Path
from types import SimpleNamespace
from app import home,export
from collector import Collector
from workspaces import Library
from desktop import Window,theme,QApplication,Qt
from dossier import extract
from probe import TARGETS
from save_reader import analyze
from PySide6.QtCore import QEventLoop,QTimer

def memory():
    m=(ctypes.c_uint64*10)()
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(m),ctypes.sizeof(m))
    return tuple(round(m[i]/1048576,1) for i in [2,1])
def wait(sec):
    loop=QEventLoop();QTimer.singleShot(int(sec*1000),loop.quit);loop.exec()

if __name__=='__main__':
    q=QApplication([]);theme(q)
    with tempfile.TemporaryDirectory() as p:
        base=Path(p);logs=base/'logs';logs.mkdir()
        o=SimpleNamespace(db=base/'data'/'apex.sqlite3',no_api=True,port=0,interval='weekly',diplomacy='weekly',targets=TARGETS)
        lib=Library(o.db,home());lib.apply(o);o.logs=logs;o.saves=base/'saves';o.saves.mkdir()
        log=home()/'logs/game.log';file=logs/'game.log'
        with log.open('rb') as f:
            block=f.read(16*1024*1024)
            sample=block[:block.rfind(b'\n')+1]
        file.write_bytes(sample)
        print('read bytes, probe lines',len(sample),sample.count(b'AXT1 '))
        worker=Collector(logs,base/'bench.sqlite3')
        start=time.perf_counter();cpu=time.process_time();n=0
        while True:
            pos=worker.state();n+=worker.poll()
            if worker.state()==pos:break
        print('replay',n,round(time.perf_counter()-start,3),round(time.process_time()-cpu,3),memory())
        worker.close()
        w=Window(o,export);w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen);w.show();wait(1.2)
        w.feed.submit('start','test',False);wait(1.5)
        assert w.feed.active,w.feed.error
        with file.open('ab') as f:f.write(sample)
        wait(5)
        print('GUI',w.feed.rev,len(w.world['rows']),memory())
        cpu=time.process_time();start=time.monotonic();wait(10)
        t=time.monotonic()-start;print('idle cpu seconds',time.process_time()-cpu,'seconds',round(t,1),'logical cpus',os.cpu_count(),memory())
        w.stop();w.close()
        if len(sys.argv)>1:
            files=sorted(Path(sys.argv[1]).glob('*.hoi4'))
            print('archives',len(files),sum(x.stat().st_size for x in files)/1073741824)
            for i in [0,len(files)//2,-1]:
                start=time.perf_counter();d=analyze(files[i]);t=time.perf_counter()
                r=extract(files[i],'GER',lib.cfg['paths']['game'])
                print('save',r['date'],round(files[i].stat().st_size/1048576,2),round(t-start,3),round(time.perf_counter()-t,3),memory())

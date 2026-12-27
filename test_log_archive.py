"""Run-local raw logs, using private test folders only."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from workspaces import Library,Recorder,read


class LogArchiveTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        self.lib=Library(base/'db.sqlite3',base)
        self.opts=SimpleNamespace()
        for name in ('logs','saves'):
            (base/name).mkdir()
            self.lib.cfg['paths'][name]=str(base/name)
        self.lib.apply(self.opts)
        self.source=self.opts.logs/'game.log'
        self.logs=self.lib.path/'第 01 局'/'游戏日志'
        self.open()

    def open(self):
        self.rec=Recorder(self.opts)
        self.addCleanup(self.rec.close)

    def append(self,data,path=None):
        with (path or self.source).open('ab') as f:f.write(data)

    def test_initial_offset_new_files_and_close(self):
        self.append(b'old game\n')
        err=self.opts.logs/'error.log'
        self.append(b'old errors\n',err)
        self.rec.start()
        self.rec.poll()
        self.assertFalse(list(self.logs.glob('*')))
        self.append(b'one\r\n')
        self.append(b'\xfferror\r\n',err)
        self.append(b'ai sample\n',self.opts.logs/'ai.log')
        self.append(b'debug',self.opts.logs/'system_debug.LOG')
        self.append(b'exclude',self.opts.logs/'not.log.txt')
        self.rec.poll()
        self.rec.poll()
        self.append(b'unfinished')
        self.rec.close()
        self.assertEqual((self.logs/'game.log').read_bytes(),b'one\r\nunfinished')
        self.append(b' tail\n')
        self.open()
        self.rec.poll()
        self.append(b'late error',err)
        self.rec.finish()
        outputs={p.name:p.read_bytes() for p in self.logs.iterdir()}
        self.assertEqual(outputs,{'game.log':b'one\r\nunfinished tail\n','ai.log':b'ai sample\n',
                                  'error.log':b'\xfferror\r\nlate error','system_debug.LOG':b'debug'})
        info=read(self.logs.parent/'对局信息.json',{})
        self.assertEqual(info['log_files'],4)
        self.assertEqual(info['log_bytes'],sum(map(len,outputs.values())))
        self.append(b'after end\n')
        self.rec.poll()
        self.rec.close()
        self.lib.remove(self.lib.space,1)
        self.assertFalse(self.logs.exists())
        self.assertTrue(self.source.read_bytes().endswith(b'after end\n'))

    def test_rotation_rewrite_and_deleted_destination(self):
        self.rec.start(continuous=False)
        self.append(b'aaa\n');self.rec.poll()
        self.source.write_bytes(b'bbb\n');self.rec.poll()
        self.source.write_bytes(b'');self.rec.poll()
        self.append(b'ccc\n');self.rec.poll()
        self.assertEqual((self.logs/'game.log').read_bytes(),b'aaa\n')
        self.assertEqual((self.logs/'game.002.log').read_bytes(),b'bbb\n')
        self.assertEqual((self.logs/'game.003.log').read_bytes(),b'ccc\n')
        (self.logs/'game.003.log').write_bytes(b'custom')
        self.append(b'ddd\n');self.rec.finish()
        self.assertEqual((self.logs/'game.003.log').read_bytes(),b'custom')
        self.assertEqual((self.logs/'game.004.log').read_bytes(),b'ddd\n')

    def test_multiple_launches_same_chunk(self):
        self.rec.start()
        pieces=[f'[[ Launching {n} ]]\nrun {n}\n'.encode() for n in range(3)]
        self.append(b''.join(pieces))
        self.rec.poll()
        self.assertEqual(self.rec.active,3)
        self.rec.finish()
        for i,data in enumerate(pieces,1):
            self.assertEqual((self.lib.path/f'第 {i:02} 局/游戏日志/game.log').read_bytes(),data)

    def test_disabled_survives_split_and_restart(self):
        self.rec.start(archive_logs=False)
        self.append(b'[[ Launching a ]]\n[[ Launching b ]]\n')
        self.rec.poll()
        self.rec.close();self.open()
        self.assertEqual(self.rec.active,2)
        self.assertIsNone(self.rec.logs)
        self.rec.finish()
        self.assertFalse(list(self.lib.path.glob('第 * 局/游戏日志')))

    def test_low_space_retry(self):
        self.rec.start()
        self.append(b'original\n')
        with patch('log_archive.shutil.disk_usage',return_value=SimpleNamespace(free=0)):
            self.rec.poll()
        self.assertIn('磁盘空间不足',self.rec.logs.warning)
        self.rec.poll()
        self.assertFalse(self.rec.logs.warning)
        self.assertEqual((self.logs/'game.log').read_bytes(),b'original\n')

    def test_chunked_capture(self):
        self.rec.start()
        block=b'x'*4095+b'\n'
        self.append(block*1100)
        self.rec.finish()
        self.assertEqual((self.logs/'game.log').read_bytes(),block*1100)

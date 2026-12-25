import hashlib,io,unittest,os
from pathlib import Path
import i18n
from updater import asset,repository,download,version
from probe import FIELDS,make_probe
from contract import VERSION
class ReleaseTests(unittest.TestCase):
    def tearDown(self):i18n.use('zh')
    def test_language(self):
        i18n.use('en')
        self.assertEqual(i18n.tr('陆军建设'),'Army')
        self.assertEqual(i18n.tr('第 02 局'),'Run 02')
        self.assertFalse([k for k,v in FIELDS.items() if i18n.han.search(i18n.tr(v[1]))])
        self.assertEqual(i18n.tr('C:/临时/文件'),'C:/临时/文件')
        i18n.use('zh')
        self.assertEqual(i18n.tr('补给节点'),'补给中心')
    def test_probe(self):
        code=make_probe(interval='weekly')
        self.assertEqual(code.count('AXT1 S '),31)
        self.assertEqual(sum(bool(v[2]) for v in FIELDS.values()),222)
    def test_update(self):
        repo=repository('https://github.com/example/test/')
        self.assertEqual(repo,'example/test')
        with self.assertRaises(ValueError):repository('../not/trusted')
        with self.assertRaises(ValueError):repository('https://example.com/name/repo')
        self.assertGreater(version('v1.10.0'),version('v1.9.0'))
        self.assertIsNone(asset(repo,dict(tag_name=VERSION)))
        name='ApexTelemetry-9.9.0-Setup-Windows-x64.exe'
        raw=b'not executable'
        url='https://github.com/example/test/releases/download/v9.9.0/'+name
        a=dict(name=name,digest='sha256:'+hashlib.sha256(raw).hexdigest(),size=len(raw),browser_download_url=url)
        release=dict(tag_name='v9.9.0',assets=[a])
        result=asset(repo,release)
        def source(*args,**kwargs):
            f=io.BytesIO(raw);f.geturl=lambda:url;return f
        path=download(result,source)
        try:self.assertEqual(path.read_bytes(),raw)
        finally:path.unlink();path.parent.rmdir()
        result['digest']='0'*64
        with self.assertRaises(ValueError):download(result,source)
        a['browser_download_url']='https://invalid.example/test'
        with self.assertRaises(ValueError):asset(repo,release)
        a['browser_download_url']=url;a['digest']=None
        with self.assertRaises(ValueError):asset(repo,release)

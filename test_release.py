import hashlib,io,unittest,os
from pathlib import Path
import i18n
from updater import asset,repository,download,version,fetch
from urllib.error import HTTPError
from unittest.mock import patch
from release_policy import channel,require_stable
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
    def test_channels(self):
        tags=['v1.5.0','1.5.1-beta.2','1.5.1-beta.10','1.5.1-rc.1','1.5.1','1.6.0-beta.1']
        self.assertEqual(sorted(reversed(tags),key=version),tags)
        self.assertEqual([channel(t) for t in tags],['stable','beta','beta','rc','stable','beta'])
        require_stable('1.5.1')
        for tag in ('1.6.0-beta.1','1.6.0-rc.1','1.5.1-rc.0','1.5.1-preview','1.5.1-beta.01'):
            with self.assertRaises(ValueError):require_stable(tag)
        for info in [dict(tag_name='v9.0.0',draft=True),dict(tag_name='v9.0.0',prerelease=True),
                     dict(tag_name='v9.0.0-beta.1'),dict(tag_name='v9.0.0-rc.1')]:
            self.assertIsNone(asset('example/test',info))
        with patch('build_release.VERSION','1.6.0-beta.1'):
            from build_release import package
            with self.assertRaisesRegex(ValueError,'Steam Workshop'):package(workshop=True)

    @patch('updater.VERSION','1.5.0')
    def test_rate_limit(self):
        repo='example/test'
        base='https://github.com/'+repo+'/releases/'
        name='ApexTelemetry-9.9.0-Setup-Windows-x64.exe'
        def check(code=403,tag='v9.9.0',root=base,manifest=None):
            calls=[]
            def source(req,timeout):
                url=req.full_url
                calls.append(url)
                if len(calls)==1:raise HTTPError(url,code,'error',{},io.BytesIO())
                if len(calls)==2:
                    self.assertEqual(url,base+'latest')
                    f=io.BytesIO();url=root+'tag/'+tag
                elif len(calls)==3:
                    self.assertEqual(url,base+'download/'+tag+'/ApexTelemetry-9.9.0-SHA256.txt')
                    f=io.BytesIO(manifest if manifest is not None else ('a'*64+'  '+name+'\r\n').encode())
                else:
                    self.assertEqual(url,base+'download/'+tag+'/'+name)
                    self.assertEqual(req.get_method(),'HEAD')
                    f=io.BytesIO();f.headers={'Content-Length':'44000'}
                f.geturl=lambda:url
                return f
            return fetch(repo,source)
        self.assertEqual(check(tag='v1.4.0'),('v1.4.0',None))
        self.assertEqual(check(429,tag='v1.5.0'),('v1.5.0',None))
        with self.assertRaises(ValueError):check(tag='v9.9.0-rc.1')
        tag,item=check()
        self.assertEqual((tag,item['digest'],item['size']),('v9.9.0','a'*64,44000))
        with self.assertRaises(ValueError):check(root='https://github.com/other/project/releases/')
        with self.assertRaises(ValueError):check(root='https://example.org/example/test/releases/')
        with self.assertRaises(ValueError):check(manifest=b'invalid')
        with self.assertRaises(HTTPError) as caught:check(404)
        caught.exception.close()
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
        for stage in ('beta','rc'):
            with patch('updater.VERSION','9.9.0-'+stage+'.2'):
                self.assertEqual(asset(repo,release),result)
                self.assertIsNone(asset(repo,dict(tag_name='v9.8.0')))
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

import isolation
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os,stat,tempfile,unittest
from unda import ports,preferences as prefs,ugs,core
from unda.i18n import tr

class SettingsTests(unittest.TestCase):
    def test_system_language(self):
        with patch.dict(prefs.current,language='system'),patch.dict(os.environ,{'LANG':'fr_CD.UTF-8'},clear=True):
            self.assertEqual(prefs.language(),'fr')
            os.environ['LANGUAGE']='en_GB'
            self.assertEqual(tr('Réglages'),'Settings')
            os.environ['LANGUAGE']='es'
            os.environ['LANG']='es_ES'
            self.assertEqual(prefs.language(),'en')

    def test_english_desktop(self):
        with patch.dict(prefs.current,language='system'),patch.dict(os.environ,{'LANG':'en_US.UTF-8'},clear=True):
            self.assertEqual(tr('Réglages'),'Settings')
            os.environ.update(LC_MESSAGES='en_US.UTF-8', LANGUAGE='fr')
            self.assertEqual(tr('Réglages'),'Settings')
            os.environ['LC_ALL']='fr_FR.UTF-8'
            self.assertEqual(tr('Réglages'),'Réglages')

    def test_overrides(self):
        with patch.dict(prefs.current,language='fr'),patch.dict(os.environ,LANGUAGE='en'):
            self.assertEqual(tr('Réglages'),'Réglages')

    def test_settings(self):
        with tempfile.TemporaryDirectory() as d,patch.object(prefs,'PATH',Path(d)/'s.json'),patch.dict(prefs.current):
            self.assertEqual(prefs.load(),(prefs.DEFAULTS,False))
            prefs.persist({'theme':'light','language':'en','history':45})
            self.assertEqual(prefs.load()[0]['history'],45)
            self.assertEqual(prefs.PATH.stat().st_mode&0o777,0o600)
            prefs.PATH.write_text('{')
            self.assertEqual(prefs.load(),(prefs.DEFAULTS,True))

    def test_limits(self):
        for bad in ({'port':'/dev/sda'},{'history':101},{'timeout':20},{'theme':'pink'},{'language':'xx'},{'prompt':1},{'controls':1}):
            with self.assertRaises(ValueError):prefs.validate(bad)

    def test_guard_invalid_settings(self):
        with self.assertRaises(ValueError):ugs.validate_profile({'schema_version':1,'autoLevelSettings':{}},Path('.'))

class Ports(unittest.TestCase):
    path='/dev/ttyUSB0'
    def test_discovery(self):
        for names,state in [([], 'absent'),([self.path,'/dev/ttyACM0'],'multiple')]:
            with patch.object(ports,'devices',return_value=names):
                self.assertEqual(ports.inspect().state,state)

    def test_only_real_nodes(self):
        with self.assertRaises(ValueError):ports.inspect('/dev/ttyUSB0;bad')
        with patch('os.lstat',return_value=SimpleNamespace(st_mode=stat.S_IFLNK)):
            self.assertEqual(ports.inspect(self.path).state,'invalid')

    def test_access(self):
        node=SimpleNamespace(st_mode=stat.S_IFCHR,st_uid=0,st_rdev=os.makedev(188,0),st_dev=1,st_ino=2)
        with patch('os.lstat',return_value=node),patch('os.access') as access,patch('subprocess.run') as run:
            access.return_value=False
            self.assertEqual(ports.inspect(self.path).state,'denied')
            run.assert_not_called()
            access.return_value=True
            for code,state in [(0,'busy'),(1,'ready')]:
                run.return_value=SimpleNamespace(returncode=code,stderr=b'')
                self.assertEqual(ports.inspect(self.path).state,state)
            run.side_effect=OSError()
            self.assertEqual(ports.inspect(self.path).state,'unknown')

    def test_denied_change(self):
        with patch.object(ports,'inspect',return_value=ports.Device(self.path,'absent')),patch('subprocess.run') as run:
            with self.assertRaises(ValueError):ports.grant(ports.Device(self.path,'denied',(1,2,3)))
            run.assert_not_called()

    def test_targeted_grant(self):
        denied=ports.Device(self.path,'denied',(1,2,3))
        ready=ports.Device(self.path,'ready',(1,2,3))
        with patch.object(ports,'inspect',side_effect=[denied,ready]),patch('subprocess.run') as run,patch('builtins.open',unittest.mock.mock_open(read_data='NoNewPrivs: 0')):
            run.return_value.returncode=0
            self.assertEqual(ports.grant(denied),ready)
            self.assertEqual(run.call_args.args[0],['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/setfacl','-m',f'u:{os.getuid()}:rw','--',self.path])

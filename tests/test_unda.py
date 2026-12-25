import isolation
import tempfile,os,unittest,zipfile,threading,json,hashlib,subprocess,sys,io
from pathlib import Path
from unittest.mock import patch,Mock
from unda import core,bridge,session

class Cases(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.data=self.root/'données'
        self.z=self.root/'lot.zip'
        self.s=dict(autoLevelProbeOffset=dict(units='MM',x=0,y=0,z=0,a=None,b=None,c=None),
            autoLevelProbeZeroHeight=0,autoLevelArcSliceLength=.01,probeScanFeedRate=600,
            probeSpeed=10,stepResolution=10,minX=0,maxX=9,minY=0,maxY=8,minZ=-1,maxZ=1,
            zRetract=1,zSurface=0,applyToGcode=True)
        self.record=dict(raw='test_RAW.ngc',settings=self.s,points=4,orientation='dessus',origin='coin',
                         sha256=hashlib.sha256(b'(fixture)').hexdigest())
        self.settings=self.s.copy()
        self.settings.pop('autoLevelProbeZeroHeight')
        self.settings['touchPlateThickness']=0
        self.config=self.root/'pref.json'
        core.save(self.config,dict(autoLevelSettings=self.settings,untouched=42))
        self.log=self.root/'ugs.log'
        self.log.touch()
        for change in [patch.object(core,'DATA',self.data),patch.object(bridge,'CONFIG',self.config),
            patch.object(bridge,'LOG',self.log),patch.object(bridge,'LOCK',self.root/'lock'),
            patch.object(bridge,'launcher',return_value=Path('/nonexistent/unda-test')),
            patch.object(bridge.profiles,'ugs_process_running',return_value=False)]:
            change.start()
            self.addCleanup(change.stop)
    def kit(self):
        with zipfile.ZipFile(self.z,'w') as z:
            z.writestr('unda.json',json.dumps(dict(schema='unda.v1',revision='Prototype',units='mm',
                       mode='capture',boards={'Exemple':{'a':self.record}})))
            z.writestr('test_RAW.ngc','(fixture)')
            z.writestr('payload.py','raise RuntimeError()')
    def test_steps(self):
        from unda import workflow
        self.record['steps']=['00 Check','09 Inspect']
        self.kit()
        pin,_,boards=core.load(self.z)
        self.assertEqual(workflow.stages(pin,'Exemple','a',boards['Exemple']['a'][0]),self.record['steps'])
        for invalid in [['a','a'],[''],['x'*97],['a\nb'],{},[42]]:
            self.record['steps']=invalid
            self.kit()
            with self.assertRaises(ValueError):
                core.load(self.z)

    def test_signed_capture_and_return(self):
        self.kit()
        self.data.mkdir()
        private=self.root/'private.pem'
        def run(*args,**kw):
            subprocess.run(['openssl',*args],capture_output=True,check=True,**kw)
        run('genrsa','-out',private,'2048')
        run('rsa','-in',private,'-pubout','-out',self.data/'exporteur.pem')
        run('dgst','-sha256','-sign',private,'-out',self.z.with_suffix('.zip.sig'),
            input=(core.digest(self.z)+'\n').encode())
        pin=core.load(self.z)[0]
        self.assertTrue(core.trusted(pin))
        class Fake:
            def __init__(self,args,**kw):
                self.active=args[1]
                with bridge.LOG.open('a') as f:
                    print('INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file.',self.active,file=f)
                    for x,y in [(0,0),(9,0),(9,8),(0,8)]:
                        print(f'INFO [SurfaceScanner]: Record ({x}, {y}, 0)',file=f)
                    print(bridge.scans.FINISH_MARKER,file=f)
            def poll(self):return 0
        with patch('subprocess.Popen',Fake):
            folder,status,ok=session.execute(pin,'Exemple','a',lambda x:None,threading.Event())
        self.assertTrue(ok,status)
        self.assertEqual(core.read(self.config)['untouched'],42)
        self.assertFalse((folder/'payload.py').exists())
        self.assertEqual(core.load(self.z)[0],pin)
        self.assertNotEqual(core.attempt(pin,'Exemple','a')[0],folder)
        with zipfile.ZipFile(next((self.data/'retours').glob('*.zip'))) as z:
            self.assertIn('mesures/releve.xyz',z.namelist())
            self.assertNotIn('preparation.json',z.namelist())
            self.assertIsNone(z.testzip())
    def test_unsigned(self):
        self.kit()
        pin=core.load(self.z)[0]
        with self.assertRaises(ValueError):core.attempt(pin,'Exemple','a')
    def test_wrong_hash(self):
        self.record['sha256']='0'*64
        self.kit()
        with self.assertRaises(ValueError):core.load(self.z)
    def test_cancel(self):
        self.kit()
        with self.assertRaises(ValueError):core.load(self.z,lambda:True)
    def test_invalid_paths(self):
        for name in ('../f','/abs','C:/file','a//b','a/./f','a\\..\\b'):
            with self.subTest(name=name),self.assertRaises(ValueError):core.safe(name)
    def test_zip_links(self):
        info=zipfile.ZipInfo('link')
        info.external_attr=0o120777<<16
        with zipfile.ZipFile(self.z,'w') as z:z.writestr(info,'other')
        with self.assertRaises(ValueError):core.unpack(self.z,self.root)
    def test_collision(self):
        with zipfile.ZipFile(self.z,'w') as z:
            z.writestr('A','')
            z.writestr('a','')
        with self.assertRaises(ValueError):core.unpack(self.z,self.root)
    def test_full(self):
        self.kit()
        with patch('shutil.disk_usage',return_value=Mock(free=0)),self.assertRaises(ValueError):
            core.load(self.z)
    def test_bad_grid(self):
        p=bridge.scans.Point
        for pts in [[p(0,0,0)]*4,[],[p(0,0,0),p(9,0,0),p(0,8,0),p(9,7,0)],
                    [p(0,0,float('nan'))]*4]:
            with self.assertRaises(ValueError):bridge.grid_check(pts,self.s)
    def test_configuration_restore(self):
        before=core.digest(self.config)
        with self.assertRaises(FileNotFoundError):
            bridge.run(self.root,self.z,self.s,print,threading.Event())
        self.assertEqual(before,core.digest(self.config))
    def test_lock(self):
        bridge.LOCK.symlink_to('dead')
        with self.assertRaises(ValueError):bridge.preflight(self.s)
        self.assertTrue(bridge.LOCK.is_symlink())
    def test_watcher(self):
        with bridge.start.log_guard(self.log),self.assertRaises(ValueError):
            with bridge.start.log_guard(self.log):pass
    def test_wrong_face(self):
        self.log.write_text(''.join('INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. '+str(p)+'\n' for p in [self.z,self.config]))
        with self.log.open('rb') as stream,self.assertRaisesRegex(ValueError,'changé'):
            bridge.follow(Mock(),self.root,self.z,self.s,lambda x:None,threading.Event(),stream)
    def test_thickness(self):
        obj=core.read(self.config)
        obj['autoLevelSettings']['touchPlateThickness']=2
        core.save(self.config,obj)
        with self.assertRaises(ValueError):bridge.preflight(self.s)

    def test_legacy_zero_height_profile(self):
        obj=core.read(self.config)
        obj['autoLevelSettings']['autoLevelProbeZeroHeight']=0.0
        core.save(self.config,obj)
        before=core.digest(self.config)
        _,_,conf=bridge.preflight(self.s)
        self.assertNotIn('autoLevelProbeZeroHeight',conf['autoLevelSettings'])
        self.assertEqual(conf['autoLevelSettings']['touchPlateThickness'],0.0)
        self.assertEqual(conf['untouched'],42)
        self.assertEqual(core.digest(self.config),before)

    def test_legacy_nonzero_height_refused(self):
        obj=core.read(self.config)
        obj['autoLevelSettings']['autoLevelProbeZeroHeight']=1.0
        core.save(self.config,obj)
        with self.assertRaisesRegex(ValueError,'Sonde sur outil'):
            bridge.preflight(self.s)
    def test_missing_profile(self):
        core.save(self.config,{})
        with self.assertRaisesRegex(ValueError,'AutoLevel incomplet'):
            bridge.preflight(self.s)
        self.assertEqual(core.read(self.config),{})

    def test_apply_off_for_corrected_kits(self):
        """FIKA files carry the height: UGS must not add it again."""
        self.assertTrue(self.s['applyToGcode'])
        self.assertTrue(bridge.preflight(self.s)[2]['autoLevelSettings']['applyToGcode'])
        self.assertFalse(bridge.preflight(self.s,corrected=True)[2]['autoLevelSettings']['applyToGcode'])
        self.assertTrue(self.s['applyToGcode'])
        with patch.object(bridge,'identity',object()):
            for pin,expected in ((next(iter(core.PINS)),True),('0'*64,False)):
                core.save(self.root/'session.json',dict(pin=pin))
                self.assertEqual(bridge.fika_correction(self.root),expected)
        (self.root/'session.json').unlink()
        self.assertFalse(bridge.fika_correction(self.root))
    def test_preflight_no_write(self):
        before=core.digest(self.config)
        _,_,conf=bridge.preflight(self.s)
        self.assertEqual(conf['autoLevelSettings']['touchPlateThickness'],0)
        self.assertEqual(core.digest(self.config),before)
    def test_concurrent_update(self):
        orig=bridge.profiles.backup_config
        def edit(path):
            backup=orig(path)
            core.save(path,{'concurrent':True})
            return backup
        with patch.object(bridge.profiles,'backup_config',edit),self.assertRaisesRegex(ValueError,'parallèle'):
            bridge.run(self.root,self.z,self.s,print,threading.Event())
        self.assertTrue(core.read(self.config)['concurrent'])
    def test_invalid_signature(self):
        self.kit()
        self.data.mkdir()
        (self.data/'exporteur.pem').write_text('test')
        self.z.with_suffix('.zip.sig').write_text('test')
        with self.assertRaisesRegex(ValueError,'Signature'):core.load(self.z)
        self.assertFalse(core.trusted(core.digest(self.z)))
    def test_corrupt_archive(self):
        self.z.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'illisible'):core.load(self.z)
    def test_incomplete_kept_no_correction(self):
        with self.assertRaises(ValueError):
            bridge.process(self.root,self.z,self.s,[bridge.scans.Point(0,0,0)])
        self.assertTrue((self.root/'mesures/releve.xyz').exists())
        self.assertFalse(list(self.root.rglob('*.gcode')))
    def test_interruption_history(self):
        folder=self.data/'sessions'/'run'
        folder.mkdir(parents=True)
        core.save(folder/'session.json',dict(board='Essai',face='a',pin='a'*64))
        info=list(session.recent())
        self.assertFalse(info[0][2]['ok'])
    def test_unexpected_program(self):
        self.log.write_text('INFO [SurfaceScanner]: Record (0, 0, 0)\n')
        with self.log.open('rb') as stream,self.assertRaisesRegex(ValueError,'non confirmée'):
            bridge.follow(Mock(),self.root,self.z,self.s,lambda x:None,threading.Event(),stream)

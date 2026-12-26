import isolation
import time,unittest
from unittest.mock import patch
from unda import control,power

class TestTransport(unittest.TestCase):
    def setUp(self):
        self.link=control.Link()
        self.link.received=time.monotonic()
        self.link.snapshot='RUN 4'
        self.link.status='RUN'
        self.on=power.Supply(39,'Discharging',True)
        self.off=power.Supply(59,'Discharging',False)

    def test_only_confirmed_offline(self):
        for supply in (self.on,power.Supply(59,'Discharging',None),
                power.Supply(60,'Discharging',False),power.Supply(24,'Charging',False)):
            self.link.automatic.since=time.monotonic()-8
            self.assertEqual(self.link.command(supply),'STATE')
            self.assertIsNone(self.link.automatic.since)
        self.assertEqual(self.link.command(self.off),'STATE')
        self.link.automatic.since-=6
        self.assertEqual(self.link.command(self.off),'PAUSE 4')
        self.link.status='HELD'
        self.assertEqual(self.link.command(self.on),'STATE')

    def test_manual_single_use(self):
        self.assertFalse(self.link.request('PLAY','RUN 4'))
        self.assertTrue(self.link.request('PAUSE','RUN 4'))
        self.assertFalse(self.link.request('PAUSE','RUN 4'))
        self.assertEqual(self.link.command(self.on),'PAUSE 4')
        self.assertEqual(self.link.command(self.on),'STATE')

    def test_resume(self):
        self.link.snapshot='HELD 4 XYZ'
        self.link.status='HELD'
        self.assertFalse(self.link.request('PLAY',self.link.snapshot))
        self.assertEqual(self.link.command(self.on),'STATE')

    def test_play_planned_only(self):
        self.link.status='PARKED'
        self.link.saved=True
        self.link.snapshot='PARKED 4 MM 1 2 5 / MM 1 2 5'
        self.assertTrue(self.link.request('PLAY',self.link.snapshot))
        self.assertEqual(self.link.command(self.off),'STATE')
        self.link.status='PARKED'
        self.assertTrue(self.link.request('PLAY',self.link.snapshot))
        self.assertEqual(self.link.command(self.on),'PLAY 4')

    def test_stale(self):
        self.link.received-=2
        self.assertEqual(self.link.state(),'STALE')
        self.assertFalse(self.link.request('PAUSE','RUN 4'))
        self.link.automatic.since=time.monotonic()-20
        self.assertEqual(self.link.command(self.off),'STATE')

    def test_live_dialogue(self):
        import tempfile,socket,threading
        from pathlib import Path
        from unittest.mock import Mock
        from unda import core
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            proc=Mock()
            proc.poll.return_value=None
            self.link.owner=proc
            self.link.status='START'
            server=socket.socket(socket.AF_UNIX)
            addr=tmp+'/test'
            server.bind(addr)
            server.listen()
            with patch.object(power,'inspect',return_value=self.on):
                thread=threading.Thread(target=self.link.monitor,
                    args=(proc,server,tempfile.TemporaryDirectory(),folder),daemon=True)
                thread.start()
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(3)
                    peer.connect(addr)
                    for expected,reply in [('STATE','RUN 4'),('PAUSE 4','STOPPING'),
                            ('STATE','SPINDLE'),('STATE','HELD 4 MM 1 2 3 / MM 1 2 3'),
                            ('STATE','HELD 4 MM 1 2 3 / MM 1 2 3')]:
                        self.assertEqual(peer.recv(64).decode().strip(),expected)
                        peer.sendall((reply+'\n').encode())
                        for i in range(100):
                            if self.link.status==reply.split()[0]:break
                            time.sleep(.001)
                        if reply.startswith('RUN'):
                            self.assertTrue(self.link.request('PAUSE',reply))
                        if reply.startswith('HELD'):
                            # Written by another thread: Play waits for it, so does this test.
                            for i in range(3000):
                                if (folder/'ugs-HELD.json').exists():break
                                time.sleep(.001)
                            saved=core.read(folder/'ugs-HELD.json')
                            self.assertFalse(saved['restart_from_disk'])
                            self.assertTrue(saved['pause']['power']['ac'])
                            self.assertFalse(self.link.request('PLAY',reply))
                thread.join(2)
                self.assertEqual(self.link.state(),'LOST')
                self.assertFalse(core.read(folder/'ugs-LOST.json')['resume_permitted'])
                self.assertTrue((folder/'ugs-STOPPING.json').is_file())
                self.assertTrue((folder/'ugs-SPINDLE.json').is_file())

    def dialogue(self,replies,save,check=lambda reply:None):
        """Joue une suite d'états UGS et rend les commandes reçues par l'agent."""
        import tempfile,socket,threading
        from pathlib import Path
        from unittest.mock import Mock
        from unda import core
        received=[]
        with tempfile.TemporaryDirectory() as tmp:
            proc=Mock()
            proc.poll.return_value=None
            self.link.owner=proc
            self.link.status='START'
            server=socket.socket(socket.AF_UNIX)
            server.bind(tmp+'/test')
            server.listen()
            with patch.object(power,'inspect',return_value=self.on),patch.object(core,'save',save):
                thread=threading.Thread(target=self.link.monitor,
                    args=(proc,server,tempfile.TemporaryDirectory(),Path(tmp)),daemon=True)
                thread.start()
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(1)
                    peer.connect(tmp+'/test')
                    for reply in replies:
                        received.append(peer.recv(64).decode().strip())
                        peer.sendall((reply+'\n').encode())
                        for _ in range(500):
                            if self.link.snapshot==reply:break
                            time.sleep(.002)
                        self.assertEqual(self.link.snapshot,reply)
                        check(reply)
                    received.append(peer.recv(64).decode().strip())
                thread.join(3)
                self.assertFalse(thread.is_alive())
        return received

    def test_height_alert(self):
        """A second height correction is reported, recorded, then cleared."""
        import threading,tempfile,socket
        from pathlib import Path
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            proc=Mock();proc.poll.return_value=None
            self.link.owner=proc
            server=socket.socket(socket.AF_UNIX);server.bind(tmp+'/test');server.listen()
            with patch.object(power,'inspect',return_value=self.on):
                thread=threading.Thread(target=self.link.monitor,args=(proc,server,tempfile.TemporaryDirectory(),Path(tmp)),daemon=True)
                thread.start()
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(3);peer.connect(tmp+'/test')
                    for sent,alert in (('IDLE\t\t',''),('RUN 4\t\tTWICE','TWICE'),('RUN 4\t\tRAW','RAW'),('RUN 4\t\tinconnu',''),('RUN 4','')):
                        peer.recv(64);self.link.snapshot='?'
                        peer.sendall((sent+'\n').encode())
                        for _ in range(500):
                            if self.link.snapshot==sent.split('\t')[0]:break
                            time.sleep(.002)
                        self.assertEqual((self.link.snapshot,self.link.alert),(sent.split('\t')[0],alert))
                thread.join(3)
            self.assertEqual(self.link.alert,'')
            self.assertTrue((Path(tmp)/'ugs-ALERTE-TWICE.json').is_file())
            self.assertTrue((Path(tmp)/'ugs-ALERTE-RAW.json').is_file())

    STOP=['STOPPING 4 MM 1 2 3 / MM 1 2 3','SPINDLE 4 MM 1 2 3 / MM 1 2 3',
          'HELD 4 MM 1 2 3 / MM 1 2 3']
    PARK='PARKED 4 MM 1 2 5 / MM 1 2 5'

    def wait_state(self,expected):
        for _ in range(500):
            if self.link.state()==expected:break
            time.sleep(.002)
        self.assertEqual(self.link.state(),expected)

    def test_unsupported_controller_closes_without_alarm(self):
        saved=[]
        self.dialogue(['UNSUPPORTED'],lambda path,data:saved.append(path.name))
        self.assertEqual(self.link.state(),'OFF')
        self.assertEqual(saved,[])

    def test_closing_during_motion_is_a_lost_link(self):
        saved=[]
        self.dialogue(['RUN 4 MM 1 2 3 / MM 1 2 3'],lambda path,data:saved.append(path.name))
        self.assertEqual(self.link.state(),'LOST')
        self.assertEqual(saved,['ugs-LOST.json'])

    def test_full_disk_never_interrupts_spindle_stop(self):
        def full(path,obj):raise OSError(28,'No space left on device')
        def check(reply):
            if reply.startswith('HELD'):self.wait_state('SAVE_ERROR')
        self.assertEqual(self.dialogue(self.STOP,full,check),['STATE']*4)
        self.assertEqual(self.link.state(),'SAVE_ERROR')

    def test_blocked_disk_never_delays_spindle_stop(self):
        import threading
        release=threading.Event()
        def blocked(path,obj):release.wait(5)
        began=time.monotonic()
        def check(reply):
            if reply.startswith('HELD'):
                self.assertLess(time.monotonic()-began,1.5)
                release.set()
        self.assertEqual(self.dialogue(self.STOP,blocked,check),['STATE']*4)

    def test_play_waits_for_durable_record(self):
        import threading
        release=threading.Event()
        def blocked(path,obj):release.wait(5)
        def check(reply):
            if not release.is_set():
                self.assertEqual(self.link.state(),'WAIT')
                self.assertFalse(self.link.request('PLAY',reply))
                release.set()
                self.wait_state('PARKED')
                self.assertTrue(self.link.request('PLAY',reply))
        self.assertEqual(self.dialogue([self.PARK],blocked,check),['STATE','PLAY 4'])

    def test_failed_record_blocks_play(self):
        def full(path,obj):raise OSError(28,'No space left on device')
        def check(reply):
            self.wait_state('SAVE_ERROR')
            self.assertFalse(self.link.request('PLAY',reply))
        self.assertEqual(self.dialogue([self.PARK],full,check),['STATE','STATE'])

    def test_low_battery_pause_survives_failed_record(self):
        self.link.saved=False
        self.assertEqual(self.link.state(),'RUN')
        self.link.automatic.since=time.monotonic()-8
        self.assertEqual(self.link.command(self.off),'PAUSE 4')

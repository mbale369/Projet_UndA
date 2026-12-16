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
        for supply,expected in [(self.off,'STATE'),(self.on,'PLAY 4')]:
            self.link.status='HELD'
            self.assertFalse(self.link.request('PLAY','HELD 3 XYZ'))
            self.assertTrue(self.link.request('PLAY',self.link.snapshot))
            self.assertEqual(self.link.command(supply),expected)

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
                            ('PLAY 4','RESUMING')]:
                        self.assertEqual(peer.recv(64).decode().strip(),expected)
                        peer.sendall((reply+'\n').encode())
                        for i in range(100):
                            if self.link.status==reply.split()[0]:break
                            time.sleep(.001)
                        if reply.startswith('RUN'):
                            self.assertTrue(self.link.request('PAUSE',reply))
                        if reply.startswith('HELD'):
                            saved=core.read(folder/'ugs-HELD.json')
                            self.assertFalse(saved['restart_from_disk'])
                            self.assertTrue(saved['pause']['power']['ac'])
                            self.assertTrue(self.link.request('PLAY',reply))
                thread.join(2)
                self.assertEqual(self.link.state(),'LOST')

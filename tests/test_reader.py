"""Reading the CNC through a pseudo port: nothing but questions may leave."""
import ast
import os
import re
import threading
import time
import unittest
from pathlib import Path
import isolation
from fake_port import FakePort
from unda import grbl, reader
from unda.virtual_cnc import VirtualCNC


class ReaderTest(unittest.TestCase):
    def read(self, port, seconds=6, until='complete', during=lambda: None):
        self.addCleanup(port.close)
        said, end = [], time.monotonic()+seconds
        fd = reader.open_port(port.path)
        stop = lambda: time.monotonic() > end or any(m['kind'] == until for m in said) and said[-1]['kind'] == 'status'
        try:
            threading.Timer(1.2, during).start()
            reader.session(fd, said.append, stop)
        finally:
            os.close(fd)
        time.sleep(.05)
        self.assertRegex(port.got, rb'\A(\?|\$I\n|\$\$\n|\$#\n|\$G\n)*\Z')
        return said

    def of(self, said, kind):
        return [m for m in said if m['kind'] == kind]

    def test_position_and_settings(self):
        port = FakePort()
        before = port.cnc.machine, port.cnc.offset
        said = self.read(port)
        self.assertTrue(self.of(said, 'boot') and self.of(said, 'complete'))
        status = self.of(said, 'status')[-1]
        self.assertEqual(status['state'], 'Idle')
        self.assertEqual([round(v, 3) for v in status['machine']], [round(v, 3) for v in port.cnc.machine])
        values = self.of(said, 'settings')[0]['values']
        self.assertEqual({k: values[k] for k in grbl.PROFILE}, grbl.PROFILE)
        self.assertEqual((port.cnc.machine, port.cnc.offset), before)

    def test_board_that_does_not_restart(self):
        said = self.read(FakePort(restart=False), 8)
        self.assertFalse(self.of(said, 'boot'))
        self.assertTrue(self.of(said, 'complete'))

    def test_moving_machine_is_only_watched(self):
        cnc = VirtualCNC()
        cnc.advance(.1)
        cnc.write(b'G21 G90 G54\nM3 S180\nG1 X60 F100\n')
        for _ in range(50):
            cnc.advance(.01)
        port = FakePort(restart=False, cnc=cnc)
        said = self.read(port, 5)
        self.assertEqual(port.got.strip(b'?'), b'')
        self.assertEqual((port.cnc.spinning, self.of(said, 'status')[-1]['state']), (True, 'Run'))

    def test_alarm_is_never_unlocked(self):
        cnc = VirtualCNC()
        cnc.state = 'Alarm'
        said = self.read(FakePort(cnc=cnc))
        self.assertEqual((self.of(said, 'status')[-1]['state'], cnc.state), ('Alarm', 'Alarm'))

    def test_silence_and_restart(self):
        port = FakePort(restart=False)
        port.mute = True
        self.assertIn('Aucune réponse', self.of(self.read(port, 9), 'fault')[0]['reason'])
        port = FakePort()
        self.assertTrue(self.of(self.read(port, 4, 'never', port.cnc.reboot), 'restart'))

    def test_link_refuses_everything_else(self):
        port = FakePort()
        self.addCleanup(port.close)
        link = reader.ReadOnly(port.slave)
        for text in (b'!', b'~', b'\x18', b'$X\n', b'$H\n', b'G0 X1\n', b'M3 S180\n', b'$100=1\n', b'$J=G91X1F10\n', b'$$\nG0X1\n', b'\n', b''):
            with self.assertRaises(PermissionError):
                link.ask(text)

    def test_only_one_place_writes(self):
        tree = ast.parse(Path(reader.__file__).read_text())
        writes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and re.search(r'write|tcsendbreak|ioctl', ast.unparse(n.func))]
        self.assertEqual(sorted(ast.unparse(n.func) for n in writes), ['fcntl.ioctl', 'fcntl.ioctl', 'os.write'])

    def test_real_entry_refuses_a_port_that_is_not_usb(self):
        port = FakePort()
        self.addCleanup(port.close)
        process = reader.start(port.path)
        self.assertIn(b'Port non disponible', process.communicate(timeout=20)[0])
        self.assertEqual(port.got, b'')


if __name__ == '__main__':
    unittest.main()

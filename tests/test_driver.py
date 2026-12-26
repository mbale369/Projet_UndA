"""The real engine, in its own process, on a pseudo port: orders, faults, and a window that dies."""
import json
import math
import subprocess
import sys
import time
import unittest
import isolation
from fake_port import FakePort
from unda import driver, grbl
from unda.gcode import Program
from unda.remote import Remote
from unda.virtual_cnc import VirtualCNC

SPEED = 5
# The pseudo port is not a USB device: only this check is replaced. The clock follows the fast CNC.
CODE = '''import sys,time;sys.path.insert(0,sys.argv[1])
from unda import ports,driver
ports.inspect=lambda path:ports.Device(path,'ready',())
shown=driver.Driver.picture
if len(sys.argv)>5:driver.Driver.picture=lambda self:1/0 if self.station.state=='RUN' and self.station.confirmed>7 else shown(self)
driver.main(sys.argv[2],sys.argv[3],lambda:time.monotonic()*float(sys.argv[4]))'''
CUT = ('G21\nG90\nG54\nG0 Z10\nM3 S180\nG4 P3\nG0 X5 Y-5\nG1 Z-0.2 F100\n'
       + ''.join(f'G1 X{5+k*2} Y-5 F200\n' for k in range(1, 20))+'G0 Z10\nM5\nG4 P3\nG0 X0 Y0\nM2\n')


def launch(path, profile=None, speed=SPEED, *more):
    return subprocess.Popen([sys.executable, '-B', '-c', CODE, str(driver.ROOT), path, json.dumps(profile or {}), str(speed), *more],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)


class DriverTest(unittest.TestCase):
    def open(self, port=None, profile=None, until=('READY',), more=()):
        self.port = port or FakePort(speed=SPEED)
        self.addCleanup(self.port.close)
        self.said = []
        r = self.r = Remote()
        r.refused = self.said.append
        process = launch(self.port.path, profile, self.port.speed, *more)
        self.process = process
        self.addCleanup(self.finish)
        r.connect(process)
        self.wait(lambda: r.state in until, 12)
        return r

    def finish(self):
        self.r.close()
        self.process.wait(20)

    def wait(self, ready, seconds=15, beat=True):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            if beat:
                self.r.poll()
            if ready():
                return
            time.sleep(.005)
        self.fail((self.r.state, self.r.task, self.r.notice, self.r.fault, self.said, self.port.cnc.state))

    def rest(self, seconds=15):
        self.wait(lambda: not self.r.busy, seconds)

    def zeros(self):
        """Origin made by hand in the air, 10 mm above the virtual copper."""
        self.r.zero('XYZ')
        self.rest()
        self.assertTrue(all(self.r.zeroed.values()))
        self.r.lift()
        self.rest()

    def cut(self, program=CUT):
        self.r = self.open()
        self.zeros()
        self.r.start(Program(program), True)
        self.wait(lambda: self.port.cnc.spinning and self.port.cnc.work[2] < 0)

    def test_axes_zero_and_home(self):
        r = self.open()
        self.assertFalse(any(r.zeroed.values()))
        x, y, z = self.port.cnc.machine
        r.jog(1, 0, 0)
        r.jog(1, 0, 0)
        self.rest()
        self.assertAlmostEqual(self.port.cnc.machine[0], x+2, 2)
        self.zeros()
        r.jog(5, -5, 0)
        self.rest()
        r.go_home()
        self.rest()
        self.assertLess(math.dist(self.port.cnc.work, (0, 0, 10)), .01)
        self.assertLess(math.dist(r.position, (0, 0, 10)), .01)

    def test_rules_apply_to_the_real_port(self):
        r = self.open()
        r.spindle(True, 180, False)
        self.rest()
        self.wait(lambda: 'Confirmer' in r.notice)
        r.command('G1 X500 F9000')
        self.wait(lambda: self.said)
        r.order('kill_everything')
        self.wait(lambda: 'Ordre inconnu' in self.said)
        r.start(Program(CUT), True)
        self.wait(lambda: any('zéro' in s for s in self.said))
        self.assertFalse(self.port.cnc.spinning)

    def test_probe(self):
        r = self.open(FakePort(speed=SPEED, cnc=VirtualCNC(start=(0, 0, 5))))
        r.zero('XY')
        self.rest()
        r.probe_zero()
        self.rest()
        self.wait(lambda: 'pince' in r.notice)
        self.port.cnc.touching = True
        self.wait(lambda: r.clip_seen)
        self.port.cnc.touching = False
        self.wait(lambda: not r.contact)
        r.probe_zero()
        self.rest()
        self.assertTrue(r.zeroed['Z'], r.notice)
        self.assertGreater(r.contacts, 1)
        self.assertAlmostEqual(self.port.cnc.work[2], 10, 1)

    def test_whole_program_then_pause_and_play(self):
        self.cut()
        self.r.pause()
        self.wait(lambda: self.r.state == 'PARKED')
        self.assertFalse(self.port.cnc.spinning)
        self.assertAlmostEqual(self.port.cnc.work[2], 10, 2)
        self.r.play()
        self.wait(lambda: self.r.state == 'DONE', 30)
        self.assertEqual((self.port.cnc.unsafe, self.port.cnc.overflow), ([], 0))
        self.assertLess(math.dist(self.port.cnc.work, (0, 0, 10)), .01)

    def test_stop_raises_the_tool(self):
        self.cut()
        self.r.stop()
        self.wait(lambda: self.r.state == 'STOPPED')
        self.assertTrue(self.r.raised and not self.port.cnc.spinning and not self.port.cnc.lost_position)

    def safe(self):
        self.assertEqual(self.process.wait(25), 0)
        c = self.port.cnc
        self.assertFalse(c.spinning)
        self.assertAlmostEqual(c.work[2], 10, 2)
        self.assertFalse(c.lost_position)

    def test_window_killed_during_a_cut(self):
        self.cut()
        self.r.close()          # Both pipes closed, as when the window dies.
        self.safe()

    def test_session_closed_during_a_cut(self):
        self.cut()
        self.process.terminate()
        self.safe()

    def test_frozen_window_parks_the_tool(self):
        self.cut(CUT.replace('F200', 'F20'))
        self.wait(lambda: not self.port.cnc.spinning and self.port.cnc.work[2] > 9.99, 25, beat=False)
        self.wait(lambda: self.r.state in ('PARKED', 'DONE'))
        self.assertEqual(self.r.state, 'PARKED', 'Programme fini avant la pause')

    def test_frozen_window_ends_a_held_move(self):
        r = self.open(FakePort(speed=1))
        r.hold(1, 0, 0)
        x = self.port.cnc.machine[0]
        time.sleep(1.5)
        self.assertEqual(self.port.cnc.state, 'Idle')
        self.assertLess(self.port.cnc.machine[0]-x, 12)

    def test_unplugged_cable(self):
        self.cut()
        self.port.unplug()
        self.wait(lambda: self.r.state == 'FAULT')
        self.assertIn(self.r.fault.kind, ('CABLE', 'SILENT'))

    def test_silent_board_receives_an_emergency_stop(self):
        self.cut()
        self.port.mute = True
        self.wait(lambda: self.r.state == 'FAULT' and self.r.quenched)
        self.assertEqual(self.r.fault.kind, 'SILENT')
        self.wait(lambda: not self.port.cnc.spinning)

    def test_error_in_the_engine_stops_the_spindle(self):
        r = self.open(more=('broken',))
        self.zeros()
        r.start(Program(CUT), True)
        self.wait(lambda: r.state == 'FAULT')
        self.assertEqual(r.fault.kind, 'ENGINE')
        self.process.wait(10)
        self.assertFalse(self.port.cnc.spinning)

    def test_other_settings_are_refused_or_adopted(self):
        cnc = VirtualCNC()
        cnc.settings[120] = 50
        r = self.open(FakePort(speed=SPEED, cnc=cnc), until=('FAULT',))
        self.assertEqual((r.fault.kind, r.differences), ('SETTINGS', {120: [30, 50]}))
        self.assertNotIn(b'\x18', self.port.got)
        cnc = VirtualCNC()
        cnc.settings[120] = 50
        self.assertEqual(self.open(FakePort(speed=SPEED, cnc=cnc), {**grbl.PROFILE, 120: 50}).state, 'READY')

    def test_second_connection_and_the_reason_of_a_refusal(self):
        self.open()
        first = self.process
        second = Remote()
        second.connect(launch(self.port.path))
        end = time.monotonic()+10
        while second.state != 'FAULT' and time.monotonic() < end:
            time.sleep(.3)          # Slow window: the engine has already left.
            second.poll()
        self.assertEqual(second.fault.kind, 'PORT')
        self.r.close()
        first.wait(10)
        self.open(self.port)

    def test_nothing_is_written_while_the_board_starts(self):
        self.open(FakePort(speed=1, boot=1.8))
        self.assertFalse(self.port.early)

    def test_board_that_does_not_restart(self):
        self.open(FakePort(restart=False, speed=1))

    def test_real_entry_refuses_a_port_that_is_not_usb(self):
        port = FakePort()
        self.addCleanup(port.close)
        process = driver.start(port.path, {})
        self.assertIn(b'PORT', process.communicate(timeout=20)[0])
        self.assertEqual(port.got, b'')


if __name__ == '__main__':
    unittest.main()

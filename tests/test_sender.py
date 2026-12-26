"""Sending engine against the virtual CNC only. Hours of machining run in seconds."""
import ast
import math
from pathlib import Path
import random
import unittest
import isolation
from unda import sender as module
from unda.gcode import Program
from unda.sender import Sender, simulate
from unda.virtual_cnc import VirtualCNC

HEAD = 'G21\nG90\nG17\nG94\nG54\nG0 S180\nG1 Z10 F100\nM5\n(Verifier la pince)\nM0\nM3\nG4 P3\n'
SQUARE = 'G0 X5 Y-5\nG1 Z1 F100\nG1 Z-0.2 F20\nG1 X45 F60\nG1 Y-45\nG1 X5\nG1 Y-5\nG1 Z10 F100\n'
TAIL = 'M5\nG4 P3\nG0 X0 Y0\nM2\n'


def bench(text=HEAD+SQUARE+TAIL, **options):
    cnc = VirtualCNC(**options)
    engine = Sender(cnc)
    simulate(engine, cnc, 4)
    if engine.state == 'READY':
        engine.start(Program(text))
    return cnc, engine


def until(cnc, engine, *states, limit=600):
    end = cnc.time+limit
    while engine.state not in states:
        simulate(engine, cnc, .05)
        if cnc.time > end:
            raise AssertionError((engine.state, states))


def cutting(cnc, engine, seconds=20):
    until(cnc, engine, 'OPERATOR')
    engine.play()
    simulate(engine, cnc, seconds)


class SenderTest(unittest.TestCase):
    def healthy(self, cnc):
        self.assertEqual((cnc.unsafe, cnc.overflow, cnc.lost_position), ([], 0, False))

    def test_whole_program(self):
        cnc, s = bench()
        until(cnc, s, 'OPERATOR')
        self.assertEqual(s.message, 'Verifier la pince')
        self.assertFalse(cnc.spinning)
        s.play()
        until(cnc, s, 'DONE')
        self.assertEqual((s.confirmed, cnc.work, cnc.spinning), (len(s.program.lines), (0, 0, 10), False))
        self.healthy(cnc)

    def test_pause_raises_stops_and_returns_to_the_same_point(self):
        for delay in range(8, 130, 9):
            with self.subTest(delay):
                cnc, s = bench()
                cutting(cnc, s, delay)
                s.pause()
                asked = cnc.time
                while s.state != 'RAISE':
                    simulate(s, cnc, .01)
                left = cnc.work     # Before the lift starts.
                until(cnc, s, 'PARKED')
                self.assertLess(cnc.time-asked, 16)
                self.assertEqual(cnc.work[:2], left[:2])
                self.assertAlmostEqual(cnc.work[2], 10, places=6)
                self.assertFalse(cnc.spinning)
                simulate(s, cnc, 30)
                self.assertEqual((s.state, cnc.work[:2]), ('PARKED', left[:2]))
                s.play()
                nearest = 99
                while s.state != 'RUN':
                    simulate(s, cnc, .01)
                    nearest = min(nearest, math.dist(cnc.work, left))
                    if s.state == 'RETURN':
                        self.assertEqual(cnc.work[:2], left[:2])
                self.assertTrue(cnc.spinning)
                self.assertLess(nearest, .0011)
                until(cnc, s, 'DONE')
                self.healthy(cnc)

    def test_pause_does_not_change_the_cut(self):
        def trace(pauses):
            cnc, s = bench()
            until(cnc, s, 'OPERATOR')
            s.play()
            deepest, seen = {}, set()
            while s.state != 'DONE':
                simulate(s, cnc, .05)
                x, y, z = cnc.work
                if z < -.15:
                    seen.add((round(x), round(y)))
                    deepest[round(x), round(y)] = min(z, deepest.get((round(x), round(y)), 0))
                if pauses and s.state == 'RUN' and s.spinning and cnc.time > pauses[0]:
                    pauses.pop(0)
                    s.pause()
                if s.state == 'PARKED':
                    s.play()
            return seen, min(deepest.values())
        self.assertEqual(trace([]), trace([40, 90, 150]))

    def test_pause_on_an_arc_and_double_clicks(self):
        arc = 'G0 X20 Y-20\nG1 Z-0.2 F20\nG2 X20 Y-20 I10 J0 F60\nG1 X10 F60\nG1 Z10 F100\n'
        cnc, s = bench(HEAD+arc+TAIL)
        cutting(cnc, s, 60)
        radius = set()
        for _ in range(3):
            s.pause()
        asked = cnc.time
        until(cnc, s, 'PARKED')
        self.assertLess(cnc.time-asked, 16)
        s.play()
        s.play()
        while s.state != 'DONE':
            simulate(s, cnc, .05)
            x, y, z = cnc.work
            if z < -.199 and x > 20.01:
                radius.add(round(math.hypot(x-30, y+20), 3))
        self.assertGreater(len(radius), 1)
        self.assertGreater(min(radius), 9.99)
        self.assertLess(max(radius), 10.01)
        self.healthy(cnc)

    def test_wrong_buttons_do_nothing(self):
        cnc, s = bench()
        until(cnc, s, 'OPERATOR')
        s.pause()
        simulate(s, cnc, 2)
        self.assertEqual(s.state, 'OPERATOR')
        with self.assertRaises(ValueError):
            s.start(s.program)

    def test_stop_keeps_the_position_and_raises(self):
        for delay in (2, 9, 25, 60):
            with self.subTest(delay):
                cnc, s = bench()
                cutting(cnc, s, delay)
                s.stop()
                until(cnc, s, 'STOPPED', limit=60)
                self.assertGreaterEqual(cnc.work[2], 9.999)
                self.assertFalse(cnc.spinning)
                self.assertTrue(s.raised)
                self.assertFalse(cnc.lost_position)
                s.start(s.program)
                cutting(cnc, s, 1)
                until(cnc, s, 'DONE')

    def test_stop_at_every_stage(self):
        for state in ('OPERATOR', 'DRAIN', 'RAISE', 'PARKED', 'RETURN'):
            with self.subTest(state):
                cnc, s = bench()
                until(cnc, s, 'OPERATOR')
                if state != 'OPERATOR':
                    s.play()
                    simulate(s, cnc, 20)
                    s.pause()
                    until(cnc, s, 'PARKED' if state == 'RETURN' else state)
                    if state == 'RETURN':
                        s.play()
                        simulate(s, cnc, 1)
                s.stop()
                until(cnc, s, 'STOPPED', 'FAULT', limit=60)
                self.assertEqual((s.state, cnc.spinning, cnc.lost_position), ('STOPPED', False, False))

    def fault(self, action, kind, seconds=25):
        cnc, s = bench()
        cutting(cnc, s, seconds)
        action(cnc)
        until(cnc, s, 'FAULT', limit=90)
        self.assertEqual(s.fault.kind, kind)
        count = len(s.journal)
        simulate(s, cnc, 10)
        self.assertEqual(len(s.journal), count, 'rien ne doit partir après une panne')
        return cnc, s

    def test_cable_silence_reboot_power(self):
        self.fault(lambda c: c.unplug(), 'CABLE')
        self.fault(lambda c: setattr(c, 'frozen', True), 'SILENT')
        self.fault(lambda c: c.cut_power(), 'SILENT')
        self.fault(lambda c: c.reboot(), 'REBOOT')
        self.fault(lambda c: c.write(b'\x18'), 'ALARM')

    def test_damaged_line_or_lost_answer_leaves_the_copper(self):
        for name, kind in (('damage', 'REFUSED'), ('lose_ok', 'LOST_OK')):
            with self.subTest(name):
                cnc, s = self.fault(lambda c: setattr(c, name, True), kind, 15)
                self.assertGreaterEqual(cnc.work[2], 9.999)
                self.assertFalse(cnc.spinning)
                self.assertFalse(cnc.lost_position)

    def test_unknown_settings_and_alarm_block_everything(self):
        cnc = VirtualCNC()
        cnc.settings[100] = 250
        s = Sender(cnc)
        simulate(s, cnc, 6)
        self.assertEqual((s.state, s.fault.kind, s.fault.detail), ('FAULT', 'SETTINGS', '$100'))
        self.assertFalse([t for _, t in s.journal if t.startswith(('G', 'M'))])
        cnc = VirtualCNC()
        cnc.state = 'Alarm'
        s = Sender(cnc)
        simulate(s, cnc, 6)
        self.assertEqual(s.fault.kind, 'NOT_READY')

    def test_random_buttons(self):
        for seed in range(12):
            dice = random.Random(seed)
            cnc, s = bench()
            while s.state not in ('DONE', 'STOPPED', 'FAULT') and cnc.time < 900:
                simulate(s, cnc, dice.uniform(.1, 9))
                dice.choices((s.pause, s.play, s.stop), (5, 9, .4))[0]()
            until(cnc, s, 'DONE', 'STOPPED', 'FAULT')
            self.assertNotEqual(s.state, 'FAULT', (seed, s.fault and s.fault.kind))
            self.healthy(cnc)

    def test_slow_computer(self):
        """Ticks up to 0.3 s apart: slower, never wrong."""
        cnc, s = bench()
        dice = random.Random(3)
        while s.state != 'DONE' and cnc.time < 900:
            cnc.advance(dice.uniform(.01, .3))
            s.tick(cnc.time)
            s.play()
        self.assertEqual(s.state, 'DONE')
        self.healthy(cnc)

    def test_no_port_code_in_the_engine(self):
        root = Path(module.__file__).parent
        for name in ('sender', 'virtual_cnc', 'grbl', 'gcode', 'toolpath', 'simulator'):
            tree = ast.parse((root/(name+'.py')).read_text())
            used = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            used |= {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and not n.level}
            self.assertFalse(used & {'serial', 'termios', 'socket', 'os', 'subprocess', 'fcntl', 'pty'}, name)
            self.assertNotIn('/dev/', (root/(name+'.py')).read_text())


if __name__ == '__main__':
    unittest.main()

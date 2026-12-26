"""Control desk on the virtual CNC: every button, wrong moments and failures."""
import math
import random
import unittest
import isolation
from unda import station as module
from unda.gcode import Program
from unda.sender import simulate
from unda.station import Station, grid
from unda.virtual_cnc import VirtualCNC

SETTINGS = dict(minX=5.0, maxX=45.0, minY=-35.0, maxY=-5.0, minZ=-1.0, maxZ=1.0, stepResolution=10.0, probeSpeed=60.0)
CUT = ('G21\nG90\nG54\nM5\nG1 Z10 F100\nM3 S180\nG4 P3\nG0 X5 Y-5\nG1 Z-0.2 F60\nG1 X45 F60\nG1 Y-35\nG1 Z10 F100\nM5\nG4 P3\nG0 X0 Y0\nM2')


def bow(x, y):
    """Board raised by 0.25 mm in the middle, as seen in the workshop."""
    return .25*math.sin(math.pi*min(max(x, 0), 50)/50)*math.sin(math.pi*min(max(-y, 0), 40)/40)


class Desk(unittest.TestCase):
    def setUp(self):
        self.cnc = VirtualCNC(start=(0, 0, 6), copper=bow)
        self.cnc.margin = .02
        self.open()

    def open(self):
        self.s = Station(self.cnc)
        simulate(self.s, self.cnc, 5)

    def do(self, action, *args, limit=60, **options):
        action(*args, **options)
        end = self.cnc.time+limit
        while self.s.busy:
            simulate(self.s, self.cnc, .05)
            self.assertLess(self.cnc.time, end, (self.s.state, self.s.task))
        self.assertNotEqual(self.s.state, 'FAULT', self.s.fault and (self.s.fault.kind, self.s.fault.detail))
        return self.s.notice

    def clip(self):
        self.cnc.touching = True
        simulate(self.s, self.cnc, .6)
        self.cnc.touching = False
        simulate(self.s, self.cnc, .6)

    def zeros(self):
        self.do(self.s.zero, 'XY')
        self.clip()
        self.do(self.s.probe_zero)

    def safe(self):
        self.assertEqual((self.cnc.unsafe, self.cnc.lost_position, self.cnc.overflow), ([], False, 0))


class AxesTest(Desk):
    def test_each_button_moves_only_its_axis(self):
        for k, step in enumerate(((1, 0, 0), (0, -1, 0), (0, 0, 1), (.1, 0, 0), (0, .01, 0), (0, 0, -.1), (0, 0, -1))):
            before = self.cnc.machine
            self.do(self.s.jog, *step)
            for a, b, d in zip(before, self.cnc.machine, step):
                self.assertAlmostEqual(b-a, d, delta=.0011, msg=step)
        self.safe()

    def test_quick_clicks_are_all_done_then_limited(self):
        x = self.cnc.machine[0]
        for _ in range(4):
            self.s.jog(1)
        self.do(lambda: None)
        self.assertAlmostEqual(self.cnc.machine[0]-x, 4, delta=.002)
        refused = 0
        for _ in range(40):
            try:
                self.s.jog(1)
            except ValueError as told:
                refused += 1
                self.assertIn('attendent', str(told))
        self.do(lambda: None)
        # Every click is either done or refused aloud, never lost.
        self.assertAlmostEqual(self.cnc.machine[0]-x, 4+40-refused, delta=.002)
        self.assertLessEqual(self.cnc.machine[0]-x, 11)

    def test_reason_shown_beside_the_arrows_and_way_out(self):
        self.assertEqual(self.s.blocked, '')
        self.do(self.s.jog, 0, 0, -1)
        self.assertEqual(self.s.blocked, module.NEED_RISE)
        x = self.cnc.machine[0]
        self.assertEqual(self.do(self.s.jog, 1), module.NEED_RISE)
        self.assertEqual(self.cnc.machine[0], x)
        self.assertIn('!', [way for _, way, _ in self.s.traffic])
        self.do(self.s.free_rise)
        self.assertEqual(self.s.blocked, '')
        self.do(self.s.jog, 1)
        self.assertAlmostEqual(self.cnc.machine[0]-x, 1, delta=.002)
        self.zeros()
        self.do(self.s.jog, 0, 0, .3-self.cnc.work[2])
        self.assertEqual(self.s.blocked, module.NEED_LIFT)
        self.do(self.s.free_rise)
        self.assertEqual(self.s.blocked, '')
        self.safe()

    def test_any_step_length(self):
        for step in (2, 3, 4, 2.5, .37, 25):
            for way in (1, -1):
                before = self.cnc.machine[0]
                self.do(self.s.jog, way*step)
                self.assertAlmostEqual(self.cnc.machine[0]-before, way*step, delta=.0011)
        self.safe()

    def test_held_button_stops_when_released(self):
        x = self.cnc.machine[0]
        self.s.hold(1)
        simulate(self.s, self.cnc, 2)
        self.s.release()
        at = self.cnc.machine[0]
        simulate(self.s, self.cnc, 2)
        self.assertEqual(self.s.state, 'READY')
        self.assertGreater(self.cnc.machine[0]-x, 10)
        self.assertLess(self.cnc.machine[0]-at, 2.1)
        self.s.hold(1)
        self.s.release()        # Shorter than one tick.
        simulate(self.s, self.cnc, 2)
        self.assertEqual(self.s.state, 'READY')
        with self.assertRaises(ValueError):
            self.s.hold(0, 0, -1)
        self.safe()

    def test_descent_stops_on_the_copper(self):
        self.zeros()
        self.assertIn('Contact', self.do(self.s.jog, 0, 0, -10))
        self.assertGreater(self.cnc.work[2], -.02)
        self.assertEqual(self.do(self.s.jog, 1), module.CONTACT)
        self.assertEqual(self.do(self.s.jog, 0, 0, -1), module.CONTACT)
        self.do(self.s.jog, 0, 0, 1)
        self.do(self.s.jog, 1)
        self.safe()

    def test_no_sideways_move_at_low_height(self):
        self.zeros()
        self.do(self.s.jog, 0, 0, -9.5)
        x = self.cnc.machine
        self.assertEqual(self.do(self.s.jog, 10), module.NEED_LIFT)
        self.assertEqual(self.cnc.machine, x)
        self.do(self.s.go_home)
        self.assertEqual([round(v, 3)+0 for v in self.cnc.work], [0, 0, 10])

    def test_unknown_z_needs_a_rise_after_a_descent(self):
        self.do(self.s.jog, 1)
        self.do(self.s.jog, 0, 0, -1)
        self.assertEqual(self.do(self.s.jog, 1), module.NEED_RISE)
        self.assertEqual(self.do(self.s.command, 'G0 X10'), module.NO_ZERO)
        self.do(self.s.jog, 0, 0, 1)
        self.assertEqual(self.do(self.s.jog, 1), '')

    def test_limits(self):
        self.zeros()
        for _ in range(30):
            self.do(self.s.jog, 10)
        self.assertLessEqual(self.cnc.work[0], 200.01)
        for _ in range(4):
            self.do(self.s.jog, 0, 0, 10)
        self.assertLessEqual(self.cnc.work[2], 30.01)


class ZeroTest(Desk):
    def test_probed_zero_is_the_copper(self):
        self.zeros()
        self.assertTrue(all(self.s.zeroed.values()))
        self.assertAlmostEqual(self.cnc.offset[2], self.cnc.surface(*self.cnc.machine[:2]), delta=.002)
        self.assertAlmostEqual(self.cnc.work[2], 10, delta=.002)
        self.safe()

    def test_clip_must_be_seen_first(self):
        contacts = self.cnc.contacts
        self.assertEqual(self.do(self.s.probe_zero), module.NO_CLIP)
        self.clip()
        self.cnc.clip = False
        z = self.cnc.machine[2]
        self.do(self.s.probe_zero, reach=3)
        self.assertIn('Aucun contact', self.s.notice)
        self.assertFalse(self.s.zeroed['Z'])
        self.assertGreaterEqual(self.cnc.machine[2], z-3.01)
        self.assertEqual(self.cnc.contacts, contacts)

    def test_unstable_contacts_keep_the_old_zero(self):
        self.clip()
        dice = random.Random(1)
        self.cnc.false_contact = lambda x, y: dice.choice((0, .1, .2, .3))
        old = self.cnc.offset
        values = iter((0, .1, .2, .3, .1))
        last = [0, None]
        def noise(x, y):
            if last[1] != self.cnc.contacts:
                last[:] = next(values, 0), self.cnc.contacts
            return last[0]
        self.cnc.false_contact = noise
        self.assertIn('Contacts différents', self.do(self.s.probe_zero))
        self.assertEqual(self.cnc.offset, old)

    def test_actions_need_zeros(self):
        self.assertEqual(self.do(self.s.go_home), module.NO_ZERO)
        self.assertIn('Z inconnu', self.do(self.s.lift))
        with self.assertRaisesRegex(ValueError, 'zéro'):
            self.s.start(Program(CUT))

    def test_tool_change_forgets_z_only(self):
        self.zeros()
        self.s.forget('Z')
        self.assertEqual(self.s.zeroed, dict(X=True, Y=True, Z=False))
        with self.assertRaises(ValueError):
            self.s.start(Program(CUT))


class SpindleTest(Desk):
    def test_start_stop(self):
        self.assertIn('Confirmer', self.do(self.s.spindle, True))
        self.do(self.s.spindle, True, 180, True)
        self.assertTrue(self.cnc.spinning)
        self.assertIn('Arrêter la broche', self.do(self.s.jog, 0, 0, -1))
        self.assertIn('Arrêter la broche', self.do(self.s.probe_zero) or self.s.notice)
        self.do(self.s.spindle, False)
        self.assertFalse(self.cnc.spinning)

    def test_never_with_the_clip_in_contact(self):
        self.cnc.touching = True
        simulate(self.s, self.cnc, .6)
        self.assertIn('pince', self.do(self.s.spindle, True, 180, True))
        self.assertFalse(self.cnc.spinning)

    def test_never_in_the_copper(self):
        self.zeros()
        self.do(self.s.jog, 0, 0, -9.9)
        self.do(self.s.spindle, True, 180, True)
        self.assertFalse(self.cnc.spinning)

    def test_probe_needs_the_clip_again_after_the_spindle(self):
        self.clip()
        self.do(self.s.spindle, True, 180, True)
        self.do(self.s.spindle, False)
        self.assertEqual(self.do(self.s.probe_zero), module.NO_CLIP)


class AutolevelTest(Desk):
    def expected(self, node):
        x, y = (a+b for a, b in zip(node, self.cnc.offset))
        return self.cnc.surface(x, y)-self.cnc.offset[2]

    def close(self, tolerance=.002):
        for node, z in self.s.scan['points'].items():
            self.assertAlmostEqual(z, self.expected(node), delta=tolerance, msg=node)

    def test_grid_is_the_one_of_ugs(self):
        self.assertEqual(len(grid(SETTINGS)), 20)
        nodes = grid(dict(SETTINGS, minX=6.0, maxX=107.0, minY=-93.5, maxY=-1.0))
        self.assertEqual((len(set(nodes)), nodes[0], nodes[-1][0]), (132, (6, -93.5), 107))

    def test_map_matches_the_board(self):
        self.zeros()
        self.assertEqual(self.do(self.s.autolevel, SETTINGS, limit=900), 'Palpage accepté')
        self.assertEqual(len(self.s.scan['points']), 20)
        self.close()
        self.assertGreater(max(self.s.scan['points'].values()), .15)
        self.assertGreaterEqual(self.cnc.work[2], 9.99)
        self.safe()

    def test_false_contact_is_measured_again(self):
        self.zeros()
        bad, seen = (25, -15), []
        def noise(x, y):
            here = round(x-self.cnc.offset[0]), round(y-self.cnc.offset[1])
            if here == bad and self.cnc.contacts not in seen and len(seen) < 1:
                seen.append(self.cnc.contacts)
            return .15 if here == bad and self.cnc.contacts in seen else 0
        self.cnc.false_contact = noise
        self.assertEqual(self.do(self.s.autolevel, SETTINGS, limit=900), 'Palpage accepté')
        self.assertIn(bad, self.s.scan['again'])
        self.close()

    def test_real_dust_stays_refused(self):
        self.zeros()
        self.cnc.false_contact = lambda x, y: .2 if (round(x-self.cnc.offset[0]), round(y-self.cnc.offset[1])) == (15, -25) else 0
        self.assertIn('douteux', self.do(self.s.autolevel, SETTINGS, limit=900))
        self.assertEqual((self.s.scan['status'], list(self.s.scan['doubtful'])), ('DOUBT', [(15, -25)]))

    def test_moving_board_or_tool_is_seen(self):
        self.zeros()
        begin = self.cnc.contacts
        self.cnc.false_contact = lambda x, y: -.08 if self.cnc.contacts-begin > 19 else 0
        self.assertIn('changé pendant', self.do(self.s.autolevel, SETTINGS, limit=900))
        self.assertEqual(self.s.scan['status'], 'DRIFT')

    def test_stop_then_resume(self):
        self.zeros()
        self.s.autolevel(SETTINGS)
        while len(self.s.scan['points']) < 7:
            simulate(self.s, self.cnc, .1)
        self.s.stop()
        while self.s.busy:
            simulate(self.s, self.cnc, .1)
        self.assertEqual(self.s.state, 'STOPPED')
        self.assertGreaterEqual(self.cnc.work[2], 9.99)
        kept, contacts = dict(self.s.scan['points']), self.cnc.contacts
        self.assertEqual(self.do(self.s.autolevel, SETTINGS, resume=True, limit=900), 'Palpage accepté')
        self.assertTrue(kept.items() <= self.s.scan['points'].items())
        self.assertLessEqual(self.cnc.contacts-contacts, 20-len(kept)+2)
        self.close()
        self.safe()

    def test_resume_refused_when_the_board_moved(self):
        self.zeros()
        self.s.autolevel(SETTINGS)
        while len(self.s.scan['points']) < 4:
            simulate(self.s, self.cnc, .1)
        self.s.stop()
        while self.s.busy:
            simulate(self.s, self.cnc, .1)
        self.cnc.false_contact = lambda x, y: .1
        self.assertIn('a bougé', self.do(self.s.autolevel, SETTINGS, resume=True, limit=100))

    def test_new_zero_drops_the_map(self):
        self.zeros()
        self.do(self.s.autolevel, SETTINGS, limit=900)
        self.do(self.s.zero, 'X')
        self.assertIsNone(self.s.scan)


    def test_three_points_after_a_tool_change(self):
        self.zeros()
        self.do(self.s.autolevel, SETTINGS, limit=900)
        self.s.forget('Z')
        self.clip()
        self.do(self.s.go_home)
        self.assertEqual(self.s.notice, module.NO_ZERO)
        self.do(self.s.probe_zero)
        self.assertEqual(self.s.scan['status'], 'CHECK')
        with self.assertRaisesRegex(ValueError, 'trois points'):
            self.s.start(Program(CUT), True, mapped=True)
        self.assertEqual(self.do(self.s.check, limit=200), 'Relevé toujours valable')
        self.cnc.false_contact = lambda x, y: .06
        self.assertIn('Même écart', self.do(self.s.check, limit=200))
        self.cnc.false_contact = lambda x, y: .1 if x > -20 else 0
        self.assertIn('plaque a bougé', self.do(self.s.check, limit=200))
        self.assertEqual(self.s.scan['status'], 'CHECK')

    def test_program_needs_the_confirmation(self):
        self.zeros()
        with self.assertRaisesRegex(ValueError, 'Confirmer'):
            self.s.start(Program(CUT))


class ConsoleTest(Desk):
    def test_reading(self):
        self.do(self.s.command, '$$')
        self.do(self.s.command, ' $g ')
        got = [t for _, way, t in self.s.traffic if way == '<']
        self.assertTrue(any(t.startswith('$100=800') for t in got) and any(t.startswith('[GC:') for t in got))

    def test_dangerous_text_never_leaves(self):
        for text in ('$100=250', '$RST=*', '$H', 'G92 X0', 'G10 L2 P1 X0', 'G38.2 Z-5 F10', 'G91', 'G1 X5', 'G1 X5 F9000',
                     'G2 X1 I1 F10', '!', '~', '\x18', 'G0 X1\nM3 S900', 'M3', 'M30', '', 'G53 G0 Z0', 'G0 X1 X2'):
            count = len(self.s.journal)
            with self.assertRaises(ValueError, msg=repr(text)):
                self.s.command(text)
            simulate(self.s, self.cnc, .2)
            self.assertEqual(len(self.s.journal), count, repr(text))

    def test_typed_moves_follow_the_same_rules(self):
        self.zeros()
        self.do(self.s.command, 'g0 x5 y-5')
        self.assertEqual([round(v, 2) for v in self.cnc.work[:2]], [5, -5])
        self.assertIn('biais', self.do(self.s.command, 'G0 X8 Z1'))
        self.do(self.s.command, 'G1 Z-0.4 F60')
        self.assertIn('Contact', self.s.notice)
        self.assertEqual(self.do(self.s.command, 'G0 X20'), module.CONTACT)
        self.do(self.s.command, 'M3 S180')
        self.assertFalse(self.cnc.spinning)
        self.safe()


class WholeTest(Desk):
    def test_outline_and_cut(self):
        self.zeros()
        program = Program(CUT)
        self.assertIn('Tour', self.do(self.s.outline, program, limit=120))
        self.cnc.touching = True
        simulate(self.s, self.cnc, .5)
        with self.assertRaisesRegex(ValueError, 'pince'):
            self.s.start(program, True)
        self.cnc.touching = False
        self.cnc.clip = False
        simulate(self.s, self.cnc, .5)
        self.do(self.s.start, program, True, limit=400)
        self.assertEqual(self.s.state, 'DONE')
        self.do(self.s.jog, 1)
        self.safe()

    def test_slower_never_faster(self):
        def timed(slow):
            self.setUp()
            self.zeros()
            self.cnc.clip = False
            simulate(self.s, self.cnc, .5)
            self.s.start(Program(CUT), True)
            simulate(self.s, self.cnc, 15)
            for _ in range(slow):
                self.s.feed(-1)
                simulate(self.s, self.cnc, 3)
            self.s.feed(1) if not slow else None
            low = self.s.factor
            while self.s.busy:
                simulate(self.s, self.cnc, .1)
            self.assertEqual(self.s.state, 'DONE')
            return low, self.cnc.time
        normal, slow = timed(0), timed(9)
        self.assertEqual(normal[0], 1)
        self.assertAlmostEqual(slow[0], .5)
        self.assertGreater(slow[1], normal[1]+30)

    def test_stop_during_every_action(self):
        actions = (lambda s: s.jog(10), lambda s: s.hold(0, 1), lambda s: s.jog(0, 0, -5), lambda s: s.go_home(),
                   lambda s: s.probe_zero(), lambda s: s.autolevel(SETTINGS), lambda s: s.spindle(True, 180, True),
                   lambda s: s.outline(Program(CUT)), lambda s: s.command('G1 X30 F300'))
        for k, action in enumerate(actions):
            for delay in (.05, .6, 1.7):
                with self.subTest(k, delay=delay):
                    self.setUp()
                    self.zeros()
                    action(self.s)
                    simulate(self.s, self.cnc, delay)
                    self.s.stop()
                    end = self.cnc.time+40
                    while self.s.busy and self.cnc.time < end:
                        simulate(self.s, self.cnc, .05)
                    self.assertIn(self.s.state, ('STOPPED', 'READY'), self.s.fault and self.s.fault.kind)
                    self.assertFalse(self.cnc.spinning and self.s.state == 'STOPPED')
                    self.safe()

    def test_stop_without_zero_does_not_rise(self):
        self.s.hold(1)
        simulate(self.s, self.cnc, 1)
        z = self.cnc.machine[2]
        self.s.stop()
        simulate(self.s, self.cnc, 8)
        self.assertEqual((self.s.state, self.cnc.machine[2]), ('STOPPED', z))

    def test_alarm_then_unlock(self):
        self.cnc.state = 'Alarm'
        self.open()
        self.assertEqual(self.s.state, 'LOCKED')
        with self.assertRaises(ValueError):
            self.s.jog(1)
        self.s.unlock()
        simulate(self.s, self.cnc, 5)
        self.assertEqual((self.s.state, any(self.s.zeroed.values())), ('READY', False))

    def test_failures_during_probing(self):
        for name, kind in (('unplug', 'CABLE'), ('reboot', 'REBOOT'), ('cut_power', 'SILENT')):
            self.setUp()
            self.zeros()
            self.s.autolevel(SETTINGS)
            simulate(self.s, self.cnc, 12)
            getattr(self.cnc, name)()
            simulate(self.s, self.cnc, 5)
            self.assertEqual((self.s.state, self.s.fault.kind), ('FAULT', kind))

    def test_random_buttons(self):
        """Any order, any moment: never a move in the copper, never a lost position."""
        program = Program(CUT)
        for seed in range(150):
            dice = random.Random(seed)
            self.setUp()
            if seed % 5:
                self.zeros()
            s, c = self.s, self.cnc
            def step():
                d = [0, 0, 0]
                d[dice.randrange(3)] = dice.choice((-10, -1, -.1, .1, 1, 10))
                return d
            actions = (lambda: s.jog(*step()), lambda: s.jog(*step()), lambda: s.jog(*step()), lambda: s.hold(dice.choice((-1, 1))),
                       s.release, s.stop, s.pause, s.play, s.go_home, s.lift, lambda: s.spindle(True, 180, True),
                       lambda: s.spindle(False), s.probe_zero, lambda: s.zero('XY'), lambda: s.outline(program),
                       lambda: s.autolevel(SETTINGS), s.check, lambda: s.forget('Z'), lambda: s.start(program, True), lambda: s.command('G0 X10 Y-10'),
                       lambda: s.command('G1 Z0.2 F60'), lambda: setattr(c, 'touching', dice.random() < .3))
            for _ in range(60):
                try:
                    dice.choice(actions)()
                except ValueError:
                    pass
                simulate(s, c, dice.choice((.05, .5, 3)))
            # Holding the clip on the board at the very start of a descent is an alarm of
            # GRBL itself: the CNC stops, which is the safe end.
            if s.state == 'FAULT':
                self.assertEqual((s.fault.kind, s.fault.detail), ('ALARM', 'sonde déjà en contact'), seed)
            self.safe()


if __name__ == '__main__':
    unittest.main()

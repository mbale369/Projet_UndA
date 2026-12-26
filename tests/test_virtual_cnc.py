"""The virtual CNC must behave like GRBL, otherwise the sender tests prove nothing."""
import math
import unittest
import isolation
from unda import grbl
from unda.gcode import Program
from unda.virtual_cnc import Unplugged, VirtualCNC


def run(cnc, text, seconds=0):
    cnc.write(text)
    cnc.advance(seconds)
    return cnc.read().decode()


class VirtualCncTest(unittest.TestCase):
    def setUp(self):
        self.cnc = VirtualCNC(offset=(0, 0, 0))
        self.cnc.read()
        run(self.cnc, b'G21 G90 G54\n')

    def test_acceleration_makes_a_move_longer(self):
        # 10 mm at 600 mm/min: 1 s, plus v/a = 10/30 s for the ramps.
        self.assertIn('ok', run(self.cnc, b'G1 X10 F600\n', 1.32))
        self.assertLess(self.cnc.work[0], 10)
        self.cnc.advance(.02)
        self.assertEqual(self.cnc.work[0], 10)

    def test_straight_moves_chain_and_corners_slow_down(self):
        run(self.cnc, b'G1 X5 F600\nG1 X10\n', 1.34)
        self.assertEqual(self.cnc.work[0], 10)
        corner = VirtualCNC(offset=(0, 0, 0))
        run(corner, b'G21 G90 G54\nG1 X5 F600\nG1 Y5\n', 1.34)
        self.assertLess(corner.work[1], 5)

    def test_sixteenth_move_waits_for_room(self):
        got = run(self.cnc, b''.join(b'G1 X%d F60\n' % n for n in range(1, 13)), 0)
        self.assertEqual(got.count('ok'), 12)
        got = run(self.cnc, b''.join(b'G1 X%d F60\n' % n for n in range(13, 18)), 0)
        self.assertEqual(got.count('ok'), 3)

    def test_receive_buffer_overflows_like_the_real_one(self):
        run(self.cnc, b'G4 P5\n')
        self.cnc.write(b'(' + b'x'*200)
        self.assertEqual(self.cnc.overflow, 201-127)

    def test_hold_keeps_the_spindle_and_the_position(self):
        run(self.cnc, b'M3 S180\nG1 X50 F600\n', 2)
        self.cnc.write(grbl.HOLD)
        self.cnc.advance(1)
        where = self.cnc.work
        self.assertTrue(self.cnc.spinning)
        self.assertIn('<Hold:0', run(self.cnc, b'?'))
        self.cnc.write(grbl.SPINDLE_STOP)
        self.assertFalse(self.cnc.spinning)
        self.cnc.write(grbl.RESET)
        self.assertEqual((self.cnc.work, self.cnc.lost_position, self.cnc.state), (where, False, 'Idle'))

    def test_reset_while_moving_loses_the_position(self):
        run(self.cnc, b'G1 X50 F600\n', 2)
        self.assertIn('ALARM:3', run(self.cnc, grbl.RESET))
        self.assertTrue(self.cnc.lost_position)
        self.assertIn('error:9', run(self.cnc, b'G0 X0\n'))
        self.assertIn('ok', run(self.cnc, b'$X\nG21\n'))

    def test_errors(self):
        for line, code in ((b'G1 X5\n', 22), (b'G91\n', 20), (b'G1 X#5\n', 2), (b'$H\n', 3)):
            self.assertIn(f'error:{code}', run(self.cnc, line), line)

    def test_dwell_answers_after_the_moves(self):
        self.assertNotIn('ok\r\nok', run(self.cnc, b'G1 X1 F60\nG4 P1\n', 1.5))
        self.assertIn('ok', run(self.cnc, b'', 1))

    def test_m0_waits_and_restarts(self):
        self.assertNotIn('ok', run(self.cnc, b'M0\n', 5))
        self.assertIn('ok', run(self.cnc, b'~', .1))

    def test_unplugged_cable_does_not_stop_the_machine(self):
        run(self.cnc, b'M3 S180\nG1 X5 F600\n', .1)
        self.cnc.unplug()
        with self.assertRaises(Unplugged):
            self.cnc.write(b'!')
        self.cnc.advance(3)
        self.assertEqual(self.cnc.work[0], 5)
        self.assertTrue(self.cnc.spinning)


class ProgramTest(unittest.TestCase):
    HEAD = 'G21\nG90\nG54\nG0 X0 Y0\nG1 Z5 F100\n'

    def test_arcs_in_every_direction(self):
        for degrees in range(0, 360, 15):
            c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            x, y = 20+5*c, 20+5*s
            for code, end, share in ((2, (x, y), 1), (3, (x, y), 1), (3, (20-5*s, 20+5*c), .25), (2, (20-5*s, 20+5*c), .75)):
                p = Program(f'G21\nG90\nG54\nG0 X{x:.4f} Y{y:.4f}\nG1 Z5 F100\n'
                            f'G{code} X{end[0]:.4f} Y{end[1]:.4f} I{20-x:.4f} J{20-y:.4f} F60\nM2')
                path = p.lines[-2].path
                self.assertAlmostEqual(sum(map(math.dist, path, path[1:])), share*10*math.pi, delta=.05)

    def test_unsafe_or_unknown_text_is_refused(self):
        bad = {'G20': 'non prise', 'G91': 'non prise', 'G10 L20 P1 X0': 'refusé', 'G38.2 Z-1 F10': 'non prise',
               'G1 X500': 'hors limites', 'G1 Z-20': 'hors limites', 'G1 X1 F9000': 'vitesse', '$H': 'non reconnu',
               'G1 X1!': 'non reconnu', 'G1 X1 X2': 'refusé', 'M3 S0': 'broche', 'M30': 'non prise',
               'G1 X1 M5': 'même ligne', 'G2 X9 Y0 I1 J0': 'arc', 'G92 X0': 'non prise', 'X1e5': 'refusé'}
        for line, word in bad.items():
            with self.subTest(line), self.assertRaisesRegex(ValueError, word):
                Program(self.HEAD+line+'\nM2')

    def test_missing_end_or_units(self):
        with self.assertRaisesRegex(ValueError, 'coupé'):
            Program(self.HEAD+'G1 X5')
        with self.assertRaisesRegex(ValueError, 'avant G21'):
            Program('G0 X0 Y0\nM2')
        with self.assertRaisesRegex(ValueError, 'après la fin'):
            Program(self.HEAD+'M2\nG0 X50')


if __name__ == '__main__':
    unittest.main()

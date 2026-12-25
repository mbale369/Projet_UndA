"""Lot compact 0,15–0,33 S180 : empreintes, profil et consigne broche reconnus."""
import isolation
import unittest
from unda import core, kits


class Compact015S180Tests(unittest.TestCase):
    PINS = {
        '22341aee4b2122babd67dfe27f2ac9f980158a5f4ef4a7fade0695aaf4e4f62a': 'V2',
        '121d1c083d1b740095194df47eeb651d205327b6f836b3936fbe5d18c1ff29d7': 'V3',
    }

    def test_pins_are_registered_for_both_revisions(self):
        for pin, revision in self.PINS.items():
            self.assertEqual(kits.pins('COMPACT_015_CAP033_S180')[pin], revision)
            self.assertIn(pin, core.PINS)
            self.assertEqual(core.PINS[pin], revision)
            self.assertIn(pin, core.COMPACT_ALL)
            self.assertTrue(core.trusted(pin))

    def test_compact_profile_bounds_are_explicit(self):
        for pin in self.PINS:
            self.assertEqual(core.compact_profile(pin), (.15, .18, '0,15–0,33 · S180'))
        # Le lot S200 0,15 reste reconnu avec son propre libellé.
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_015_CAP033_S200')))),
                         (.15, .18, '0,15–0,33 · S200'))

    def test_unknown_pin_has_no_compact_profile(self):
        self.assertIsNone(core.compact_profile('0' * 64))


if __name__ == '__main__':
    unittest.main()

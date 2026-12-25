"""Lot compact 0,15–0,33 S200 : empreintes, profil et bornes reconnus."""
import isolation
import unittest
from unda import core, kits


class Compact015Cap033S200Tests(unittest.TestCase):
    PINS = {
        '07d1142d61823a2743d695ddea527b5a524d107021bfc2dcb2a61be4b1a48c50': 'V2',
        '238a5a13a20ebd139451067514179d0ea43bbed3e1f28aa26f805334ec0d3356': 'V3',
    }

    def test_pins_are_registered_for_both_revisions(self):
        for pin, revision in self.PINS.items():
            self.assertEqual(kits.pins('COMPACT_015_CAP033_S200')[pin], revision)
            self.assertIn(pin, core.PINS)
            self.assertEqual(core.PINS[pin], revision)
            self.assertIn(pin, core.COMPACT_ALL)
            self.assertTrue(core.trusted(pin))

    def test_compact_profile_bounds_are_explicit(self):
        for pin in self.PINS:
            self.assertEqual(core.compact_profile(pin), (.15, .18, '0,15–0,33 · S200'))
        # Le lot 0,18 garde son propre couple et son libellé.
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_018_CAP033_S200')))),
                         (.18, .15, '0,18–0,33 · S200'))
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_S200')))),
                         (.12, .12, '0,12–0,24 · S200'))

    def test_unknown_pin_has_no_compact_profile(self):
        self.assertIsNone(core.compact_profile('0' * 64))


if __name__ == '__main__':
    unittest.main()

"""Lot compact 0,15–0,41 bosses renforcées S180 : empreintes et bornes."""
import isolation
import unittest
from unda import core, kits


class Compact015BossS180Tests(unittest.TestCase):
    PINS = {
        '747fcbe61a00b8edea812428fafb2319982b2f81a931f44ca9adef8c382dc2b5': 'V2',
        '810e0dd7b033c685c79fa2f259a8bd45cbf0f462cc99ca76078f13d4e2fedea1': 'V3',
    }

    def test_pins_are_registered_for_both_revisions(self):
        for pin, revision in self.PINS.items():
            self.assertEqual(kits.pins('COMPACT_015_CAP041_BOSS_S180')[pin], revision)
            self.assertIn(pin, core.PINS)
            self.assertEqual(core.PINS[pin], revision)
            self.assertIn(pin, core.COMPACT_ALL)
            self.assertTrue(core.trusted(pin))

    def test_compact_profile_bounds_are_explicit(self):
        for pin in self.PINS:
            self.assertEqual(core.compact_profile(pin), (.15, .26, '0,15–0,41 bosses · S180'))
        # Les lots précédents gardent leur couple et leur libellé.
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_015_CAP033_S180')))),
                         (.15, .18, '0,15–0,33 · S180'))
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_015_CAP033_S200')))),
                         (.15, .18, '0,15–0,33 · S200'))

    def test_unknown_pin_has_no_compact_profile(self):
        self.assertIsNone(core.compact_profile('0' * 64))


if __name__ == '__main__':
    unittest.main()

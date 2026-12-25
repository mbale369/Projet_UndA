"""Lot compact 0,18–0,33 S200 : empreintes, profil et bornes reconnus."""
import isolation
import unittest
from unda import core, kits


class Compact018Cap033S200Tests(unittest.TestCase):
    PINS = {
        'bdd12c7a126588b43a140716dd8594275ce61dc6cedd73654f242e63b72bb8b8': 'V2',
        '77c6d886d146a5a797b1386b060a350a3fc5e989aabd044b0e53fa959deb0734': 'V3',
    }

    def test_pins_are_registered_for_both_revisions(self):
        for pin, revision in self.PINS.items():
            self.assertEqual(kits.pins('COMPACT_018_CAP033_S200')[pin], revision)
            self.assertIn(pin, core.PINS)
            self.assertEqual(core.PINS[pin], revision)
            self.assertIn(pin, core.COMPACT_ALL)
            self.assertTrue(core.trusted(pin))

    def test_compact_profile_bounds_are_explicit(self):
        for pin in self.PINS:
            self.assertEqual(core.compact_profile(pin), (.18, .15, '0,18–0,33 · S200'))
        # Les lots précédents gardent leur couple et leur libellé.
        self.assertEqual(core.compact_profile(next(iter(kits.pins('COMPACT_S200')))),
                         (.12, .12, '0,12–0,24 · S200'))

    def test_unknown_pin_has_no_compact_profile(self):
        self.assertIsNone(core.compact_profile('0' * 64))


if __name__ == '__main__':
    unittest.main()

"""Lot 13 « plaque bombée » : empreintes, bornes et formule du moteur."""
import isolation
import unittest
from unda import core, kits


class Compact015BombeTests(unittest.TestCase):
    def test_pins_and_label(self):
        for pin in kits.pins('COMPACT_015_CAP041_BOMBE_S180_2PASSES'):
            self.assertTrue(core.trusted(pin))
            self.assertEqual(core.compact_profile(pin),
                             (.15, .26, '0,15–0,41 plaque bombée · S180 · 2 passes'))

    def test_bounds(self):
        lot = next(l for l in kits.LOTS if l.name == 'COMPACT_015_CAP041_BOMBE_S180_2PASSES')
        self.assertEqual((lot.adaptive['bow_floor_mm'], lot.adaptive['bow_full_mm']), (.10, .20))
        self.assertEqual(lot.context['formula_revision'], 'V2_BOW_015_CAP041')
        self.assertEqual(lot.spindle, 180)


    def test_decoupe_2mm(self):
        old, new = (next(l for l in kits.LOTS if l.name == 'COMPACT_015_CAP041_BOMBE_S180_2PASSES'+s)
                    for s in ('', '_DECOUPE_2MM'))
        self.assertEqual((new.context['outline_depth_mm'], new.context['outline_release_depth_mm']), (2., 2.))
        self.assertNotIn('outline_depth_mm', old.context)
        self.assertEqual(new.adaptive, old.adaptive)
        for pin in (new.v2, new.v3):
            self.assertTrue(core.trusted(pin))
            self.assertIn('découpe 2 mm', core.compact_profile(pin)[2])
        self.assertFalse({old.v2, old.v3} & {new.v2, new.v3})


if __name__ == '__main__':
    unittest.main()

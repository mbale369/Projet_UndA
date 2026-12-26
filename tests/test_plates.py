"""Plates and archives: nothing lost, several copies of the same board, damaged file."""
import csv
import tempfile
import unittest
from pathlib import Path
import isolation
from unda import core, preferences as prefs
from unda.plates import Plates

INFO = dict(board='BUS READER V3', plate=1, face='a', work='Gravure face A', pin='x')


class PlatesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Plates(Path(self.tmp.name)/'poste')

    def names(self):
        return sorted(d.name for d in self.p.archives.iterdir() if d.is_dir())

    def test_new_file_sends_the_previous_one_to_the_archives(self):
        self.p.open(b'one', dict(points=[]), INFO)
        self.assertFalse(self.p.archives.exists())
        self.p.open(b'two', dict(points=[]), INFO)
        self.assertEqual(len(self.names()), 1)
        self.assertEqual((self.p.archives/self.names()[0]/'gravure-corrigee.gcode').read_bytes(), b'one')
        self.assertEqual((self.p.current/'gravure-corrigee.gcode').read_bytes(), b'two')
        target = self.p.close('terminé')
        self.assertFalse(self.p.current.exists())
        self.assertEqual(core.read(target/'fiche.json')['result'], 'terminé')
        self.assertIsNone(self.p.close('terminé'))

    def test_same_second_never_overwrites(self):
        for k in range(5):
            self.p.open(str(k).encode(), {}, INFO)
            self.p.close('terminé')
        found = {(self.p.archives/n/'gravure-corrigee.gcode').read_bytes() for n in self.names()}
        self.assertEqual(found, {b'0', b'1', b'2', b'3', b'4'})

    def test_plates_are_counted_and_survive_a_restart(self):
        self.p.finish('pin', 'V3', '02/corrected', '/x')
        again = Plates(self.p.folder)
        self.assertIn('02/corrected', again.plate('pin', 'V3')['done'])
        self.assertEqual(again.plate('pin', 'V2')['done'], {})
        again.new('pin', 'V3')
        self.assertEqual(Plates(self.p.folder).plate('pin', 'V3'), dict(number=2, done={}))

    def test_damaged_register_starts_empty(self):
        self.p.folder.mkdir()
        for text in ('', '[1]', '{"a": 3}', '{"a": {"number": 1}}'):
            (self.p.folder/'plaques.json').write_text(text)
            self.assertEqual(Plates(self.p.folder).known, {})

    def test_history_and_names(self):
        self.p.write('fichier; bizarre\n.gcode', 'terminé', INFO)
        self.p.write('b.gcode', 'arrêté', INFO)
        with (self.p.archives/'historique.csv').open(encoding='utf-8') as f:
            rows = list(csv.reader(f, delimiter=';'))
        self.assertEqual([len(r) for r in rows], [7, 7, 7])
        self.assertEqual(rows[2][6], 'arrêté')
        source = Path(self.tmp.name)/'a b.gcode'
        source.write_bytes(b'G21')
        target = self.p.keep(source, dict(INFO, work='../../échap'), 'terminé')
        self.assertEqual(target.parent, self.p.archives)
        self.assertEqual((target/'a-b.gcode').read_bytes(), b'G21')

    def test_custom_step_is_checked(self):
        good = {**prefs.DEFAULTS, **prefs.DESK}
        for other, right in ((3, True), (.37, True), (50, True), (0, False), (51, False), ('2', False), (True, False), (float('nan'), False)):
            with self.subTest(other=other):
                try:
                    prefs.validate_desk({**good, 'step': 'other', 'other': other})
                    self.assertTrue(right)
                except ValueError:
                    self.assertFalse(right)


if __name__ == '__main__':
    unittest.main()

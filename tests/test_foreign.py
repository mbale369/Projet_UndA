"""G-code of other programs: rewritten in the strict words, or refused with its line."""
import isolation
import tempfile
import unittest
import zipfile
from pathlib import Path
from unda import files, foreign, preferences as prefs
from unda.gcode import Program
from unda.sender import simulate
from unda.station import Station
from unda.virtual_cnc import VirtualCNC

HEAD = 'G21\nG90\nG0 Z2\n'
FLATCAM = ('(G-CODE)\nG21\nG90\nG94\nG01 F120.00\nG00 Z2.0000\nM03 S12000\nG4 P1\nG00 X5 Y5\nG01 Z-0.1500 F60\nG01 X45 F120\nG02 X50 Y10 I0 J5\n'
           'G00 Z2\nM05\nT2 M6 (drill 1 mm)\nM0\nM03\nG81 X10 Y10 Z-1.8 R1 F60\nX20\nG80\nM30\n')


def jobs(text, spindle=180):
    return foreign.adapt(text, 'f', spindle)


def moves(job):
    return [line.path[-1] for line in Program(job.text).lines if line.path]


class ForeignTest(unittest.TestCase):
    def refused(self, text, reason):
        with self.assertRaisesRegex(ValueError, reason):
            jobs(text)

    def test_strict_file_is_untouched(self):
        text = 'G21\nG90\nG54\nM3 S800\nG0 Z5\nG0 X1 Y1\nG1 Z-0.1 F60\nM5\nM2\n'
        self.assertEqual(jobs(text)[0].text, text)

    def test_inches_and_modal_words(self):
        end = moves(jobs('n10 g20 g90\ng0 z.1\ng0 x1 y1\ng1 z-.01 f2\nx2\nm30')[0])
        self.assertEqual(end[-2], (50.8, 25.4, -.254))
        self.assertIn('F50.8', jobs('G20\nG0X0Y0\nG1Z-.01F2\nM2')[0].text)

    def test_relative_moves(self):
        end = moves(jobs(HEAD+'G0 X10 Y10\nG91\nG1 X5 F100\nY-3\nG90\nM2')[0])
        self.assertEqual(end[-2][:2], (15, 7))
        self.refused('G21\nG91\nG0 X5\nM2', 'Ligne 3 : déplacement relatif')

    def test_radius_arc_is_the_same_as_centre(self):
        for g, r, i, j in ((2, 5, 5, 0), (3, 5, 0, 5), (2, -5, 0, 5), (3, -5, 5, 0)):
            line = [x for x in Program(jobs(HEAD+f'G0 X0 Y0\nG1 Z-.1 F60\nG{g} X5 Y5 R{r}\nM2')[0].text).lines if x.motion == g][0]
            self.assertIn(f'I{i}J{j}', line.code)

    def test_tool_change_ends_the_job(self):
        first, second = jobs(FLATCAM)
        self.assertEqual((first.tool, second.tool), ('1', '2'))
        for job in (first, second):
            self.assertEqual(moves(job)[0][2], 10)
            self.assertEqual(moves(job)[-1][2], 10)
            self.assertFalse(Program(job.text).lines[-1].spindle)
        self.assertNotIn('Z-1.8', first.text)
        self.assertEqual(second.text.count('Z-1.8'), 2)

    def test_pecks_never_plunge_fast(self):
        job = jobs(HEAD+'G83 X1 Y1 Z-2 R.5 Q.8 F60\nX5\nG80\nM2')[0]
        self.assertFalse([n for n in job.notes if 'rapide' in n])
        depths = sorted({p[2] for p in moves(job) if p[2] < 0})
        self.assertEqual(depths, [-2, -1.9, -1.1, -.3])

    def test_spindle_level_not_turns(self):
        self.assertIn('M3 S180', jobs(HEAD+'M3 S12000\nG0X0Y0\nM2')[0].text)
        self.assertIn('M3 S500', jobs(HEAD+'M3 S500\nG0X0Y0\nM2')[0].text)
        self.assertIn('M3 S180', jobs(HEAD+'M3\nG0X0Y0\nM2')[0].text)

    def test_machine_origin_becomes_a_lift(self):
        job = jobs(HEAD+'G0 X9 Y9\nG1 Z-.1 F60\nG91 G28 Z0\nG28 X0 Y0\nM30')[0]
        self.assertEqual(moves(job)[-1], (9, 9, 10))
        self.refused(HEAD+'G0 X9 Y9\nG28 X0 Y0\nG1 Z-.1 F60\nM30', 'sans position X et Y')
        self.refused('G21\nG0 Z1\nG1 Z-1 F60\nM2', 'sans position X et Y')

    def test_refusals(self):
        for line, reason in (('G1 X5 E2 F100', 'imprimante 3D'), ('G0 X#1', 'variables'), ('O100 SUB', 'variables'), ('G55', 'une seule origine'),
                             ('M4 S100', 'inverse'), ('G18', 'non prise'), ('G92 X0', 'non prise'), ('G41 D1', 'non prise'), ('/G0 X1', 'facultative'),
                             ('G1 X5', 'avance absente'), ('G0 X500', 'hors limites'), ('bonjour', 'texte'), ('M98 P1', 'non prise'),
                             ('G10 L2 P1 X0', 'non prise'), ('$X', 'texte'), ('G0 X1 X2', 'mot refusé'), ('G2 X9 Y9 R1 F60', 'arc')):
            with self.subTest(line):
                self.refused(HEAD+'G0 X0 Y0\n'+line+'\nM2', reason)
        self.refused('\0\1', 'pas du G-code')
        self.refused('', 'Aucun mouvement')
        self.refused(HEAD+'G0 X0 Y0\nM2\nG0 X1', 'après la fin')

    def test_cautions(self):
        notes = ' '.join(jobs('G0 X1 Y1\nG0 Z-1')[0].notes)
        for word in ('Fin de programme', 'Unité', 'rapide', 'broche'):
            self.assertIn(word, notes)
        self.assertIn('jamais sous Z0', ' '.join(jobs(HEAD+'G0X0Y0\nM2')[0].notes))

    def test_runs_on_the_virtual_cnc(self):
        for job in jobs(FLATCAM):
            cnc = VirtualCNC(start=(0, 0, 10))
            s = Station(cnc)
            simulate(s, cnc, 5)
            s.zero('XY')
            simulate(s, cnc, 1)
            s.zeroed['Z'] = s.known_z = True
            s.start(Program(job.text), True)
            for _ in range(400):
                simulate(s, cnc, 1)
                if s.state == 'OPERATOR':
                    s.play()
                if s.state in ('DONE', 'FAULT'):
                    break
            self.assertEqual(s.state, 'DONE', s.fault)
            self.assertFalse(cnc.spinning or cnc.unsafe)


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name)
        self.room = self.root/'room'
        self.room.mkdir()

    def write(self, name, text=FLATCAM):
        path = self.root/'src'/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_folder_order_and_refusal_last(self):
        for name in ('10_b.nc', '2_a.NGC', '.cache/x.nc', 'notes.txt', 'sous/c.tap'):
            self.write(name, HEAD+'G0X1Y1\nM2')
        self.write('1_bad.gcode', 'G1 E1')
        found = files.gather([self.root/'src'], self.room, 180)
        self.assertEqual([i.title for i in found], ['2_a', '10_b', 'sous/c', '1_bad'])
        self.assertTrue(found[-1].error and not found[0].error)

    def test_zip_and_copy_survive_the_stick(self):
        source = self.write('a.nc')
        archive = self.root/'exports.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.write(source, 'cam/a.nc')
        found = files.gather([archive], self.room, 180)
        archive.unlink()
        self.assertEqual([i.title for i in found], ['cam/a · 1/2 · T1', 'cam/a · 2/2 · T2'])
        self.assertTrue(all(Program.load(i.path) for i in found))

    def test_refused_sources(self):
        with zipfile.ZipFile(self.root/'evil.zip', 'w') as z:
            z.writestr('../a.nc', FLATCAM)
        self.write('fake.zip', 'x')
        for path, reason in ((self.root/'evil.zip', 'interdit'), (self.root/'src/fake.zip', 'illisible'), (self.root/'no.zip', 'introuvable'), (self.room, 'Aucun')):
            with self.subTest(path.name), self.assertRaisesRegex(ValueError, reason):
                files.gather([path], self.room, 180)
        self.assertIn('introuvable', files.gather([self.root/'no.nc'], self.room, 180)[0].error)
        for n in range(101):
            self.write(f'{n}.nc')
        with self.assertRaisesRegex(ValueError, '100'):
            files.gather([self.root/'src'], self.room, 180)

    def test_preferences_are_bounded(self):
        good = dict(files=['/a.nc'], recent=['/b'], folder='/c')
        self.assertEqual(prefs.validate_desk(good)['recent'], ['/b'])
        for bad in (dict(files=['a.nc']), dict(recent=[3]), dict(recent=['/'+'x'*13000]), dict(files=['/a']*21), dict(folder=2)):
            with self.subTest(str(bad)[:30]), self.assertRaises(ValueError):
                prefs.validate_desk(bad)

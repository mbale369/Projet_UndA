"""Diagnostic : clé factice, clé pleine, clé retirée, lecture seule."""
import isolation
import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from unda import bridge, core, diagnostic


def fingerprint(root):
    return {str(p): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in root.rglob('*') if p.is_file()}


class Diagnostic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.stick, self.data = root/'CLE', root/'data'
        self.stick.mkdir()
        self.session = self.data/'sessions'/'20261225-101010-abcdef0123'
        self.session.mkdir(parents=True)
        core.save(self.session/'session.json', dict(pin='0'*64, board='CARTE', face='a'))
        core.save(self.session/'etat.json', dict(phase='Points suspects', ok=False))
        core.save(self.session/'palpage-controle-1.json',
                  dict(outcome='suspect', suspects=[dict(x=6, y=-88, ecart_mm=-.5)]))
        (self.session/'mesures').mkdir()
        (self.session/'mesures'/'releve.xyz').write_text('6 -88 -0.5\n')
        (self.session/'secret.key').write_text('non copié')
        (self.session/'lien.json').symlink_to('/etc/hostname')
        self.config, self.log = root/'ugs.json', root/'messages.log'
        core.save(self.config, dict(autoLevelSettings=dict(applyToGcode=True, stepResolution=10),
                                    motDePasse='interdit'))
        self.log.write_text('journal UGS '+str(Path.home())+'\n')
        for target, name, value in ((core, 'DATA', self.data), (bridge, 'CONFIG', self.config),
                                    (bridge, 'LOG', self.log)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_complete_readable_and_read_only(self):
        before = fingerprint(self.data), fingerprint(self.config.parent)
        path, on_stick = diagnostic.export(self.stick)
        self.assertTrue(on_stick)
        self.assertEqual(path.parent, self.stick/diagnostic.FOLDER)
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            report = archive.read('RAPPORT.txt').decode()
            self.assertNotIn('interdit', ''.join(archive.read(n).decode('utf8', 'replace') for n in names))
        self.assertIn('X6 Y-88 · écart -0.500 mm', report)
        self.assertIn('Apply est actif', report)
        self.assertNotIn(str(Path.home()), report)
        prefix = f'sessions/{self.session.name}/'
        self.assertIn(prefix+'mesures/releve.xyz', names)
        self.assertIn('ugs/messages.log', names)
        self.assertNotIn(prefix+'secret.key', names)
        self.assertNotIn(prefix+'lien.json', names)
        self.assertEqual(before[0], fingerprint(self.data))
        self.assertEqual({k: v for k, v in fingerprint(self.config.parent).items() if 'CLE' not in k}, before[1])

    def test_never_overwrites(self):
        with patch.object(diagnostic.time, 'strftime', return_value='20261225-000000'):
            first, _ = diagnostic.export(self.stick)
            second, _ = diagnostic.export(self.stick)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file())

    def test_full_or_removed_stick_keeps_a_local_copy(self):
        real = os.fsync
        def full(fd):
            if str(self.stick) in os.readlink(f'/proc/self/fd/{fd}'):
                raise OSError(28, 'No space left on device')
            real(fd)
        with patch.object(diagnostic.os, 'fsync', side_effect=full):
            path, on_stick = diagnostic.export(self.stick)
        self.assertFalse(on_stick)
        self.assertTrue(zipfile.is_zipfile(path))
        self.assertEqual(list((self.stick/diagnostic.FOLDER).iterdir()), [])
        path, on_stick = diagnostic.export(self.stick/'retirée')
        self.assertFalse(on_stick)

    def test_unreadable_file_does_not_stop_the_rest(self):
        (self.session/'mesures'/'releve.xyz').chmod(0)
        path, _ = diagnostic.export(self.stick)
        with zipfile.ZipFile(path) as archive:
            self.assertIn('Non copié', archive.read('RAPPORT.txt').decode())

    def test_sent_file_and_observation(self):
        """Le fichier préparé par UGS est comparé au fichier corrigé puis copié."""
        name = 'UndA-x_CONTROLE_OPERATEUR.gcode'
        cut = 'G1 X1 Y1 Z0.10 F60\nG1 X2 Y1 Z0.12\n'
        (self.session/name).write_text('(corrigé)\n'+cut)
        temp = self.stick.parent/'tmp'
        for number, text in (('111', cut), ('222', cut.replace('Z0.12', 'Z0.40')), ('333', cut.replace('X2', 'X9'))):
            (temp/number).mkdir(parents=True)
            (temp/number/(name+'_ugs_'+number)).write_text(text)
        (temp/'autre').mkdir()
        (temp/'autre'/(name+'_ugs_9')).write_text(cut)
        (temp/'111'/'lien_ugs_1').symlink_to('/etc/hostname')
        self.log.write_text('INFO [a.GUIBackend]: Sending gcode command: G10 L20 P1 Z0\n'
                            'INFO [a.GUIBackend]: Setting gcode file. /home/quelqu/un/f.gcode\nINFO [x]: rien\n')
        with patch.object(diagnostic, 'UGS_TEMP', temp):
            path, _ = diagnostic.export(self.stick, observation=dict(rendu='Trop légère partout', note='centre'))
        with zipfile.ZipFile(path) as archive:
            report, names = archive.read('RAPPORT.txt').decode(), archive.namelist()
        self.assertEqual(sum(n.startswith('envoyes/') for n in names), 3)
        self.assertIn('une seule correction', report)
        self.assertIn('hauteur changée par UGS, jusqu’à 0.280 mm', report)
        self.assertIn('parcours différent', report)
        self.assertIn('Trop légère partout\ncentre', report)
        self.assertIn('G10 L20 P1 Z0', report)
        self.assertIn('Setting gcode file. f.gcode', report)
        self.assertIn('observation.json', names)

    def test_depth_by_zone(self):
        folder = self.session/'GRAVURE_ADAPTATIVE'
        folder.mkdir()
        core.save(folder/'x_REPORT.json', dict(formula_revision='F', nodes=[
            dict(smoothed_relief_mm=i/10, programmed_depth_mm=.2+i/100) for i in range(9)]))
        self.assertIn('zones basses 0.21, milieu 0.24, sommet 0.27', diagnostic.relief(self.session)[0])

    def test_empty_computer(self):
        with patch.object(core, 'DATA', self.data/'neuf'), patch.object(bridge, 'CONFIG', self.data/'absent'):
            path, on_stick = diagnostic.export(self.stick)
        self.assertTrue(on_stick)

    def test_stick_choice(self):
        root = self.stick.parent/'media'
        for name in ('CLE USB', 'CARTE', 'PROTEGEE'):
            (root/name).mkdir(parents=True)
        blocks = self.stick.parent/'block'
        for name, value in (('sda', '1'), ('mmcblk0', '0'), ('sdb', '1')):
            (blocks/name).mkdir(parents=True)
            (blocks/name/'removable').write_text(value)
        (blocks/'sda'/'sda1').mkdir()
        mounts = self.stick.parent/'mounts'
        place = str(root)
        mounts.write_text(f'/dev/mmcblk0 {place}/CARTE exfat rw 0 0\n/dev/sdb {place}/PROTEGEE vfat ro 0 0\n'
                          f'/dev/sda {place}/CLE\\040USB vfat rw 0 0\n/dev/nvme0n1p2 / ext4 rw 0 0\n')
        found = diagnostic.sticks(mounts, blocks, [root])
        self.assertEqual([(s.name, s.usb) for s in found], [('CLE USB', True), ('CARTE', False)])

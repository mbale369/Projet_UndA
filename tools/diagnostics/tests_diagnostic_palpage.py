#!/usr/bin/env python3
"""Test isolé du collecteur complet (HOME temporaire, aucun matériel)."""
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / 'diagnostic-palpage-complet.sh'


def write_session(home, folder, board, phase, ok, old_name):
    path = home / '.local/share/unda/sessions' / folder
    (path / 'mesures').mkdir(parents=True, exist_ok=True)
    (path / 'session.json').write_text(
        '{"board":"%s","face":"a","pin":"p","title":"%s","settings":{"stepResolution":10}}' % (board, board))
    (path / 'etat.json').write_text('{"phase":"%s","ok":%s}' % (phase, 'true' if ok else 'false'))
    (path / 'mesures' / 'releve.xyz').write_text('6 -88 0\n')
    return path


class CollectorTests(unittest.TestCase):
    def run_collector(self, home, base):
        env = dict(os.environ, HOME=str(home))
        out = subprocess.run(['sh', str(base / 'diagnostic-palpage-complet.sh')],
                             capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        report = sorted(base.glob('diagnostic-palpage-*.txt'))[-1]
        archive = sorted(base.glob('traces-cnc-*.zip'))[-1]
        self.assertIsNone(zipfile.ZipFile(archive).testzip())
        return report.read_text(), archive

    def test_recent_session_survives_old_clock_name_and_documents_are_collected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, base = root / 'home', root / 'base' / 'UndA-diagnostic'
            home.mkdir(parents=True)
            base.mkdir(parents=True)
            (base / 'diagnostic-palpage-complet.sh').write_bytes(SCRIPT.read_bytes())
            # 8 anciennes sessions nommées plus récemment que la nouvelle
            for i in range(8):
                p = write_session(home, f'20261003-10000{i}-aaaa', f'OLD{i}', 'old', False, True)
                os.utime(p, (1_790_000_000, 1_790_000_000))
            recent = write_session(home, '20261002-235900-new', 'NEW', 'Audit cuivre réussi', True, False)
            future = 1_800_000_000
            for f in recent.rglob('*'):
                os.utime(f, (future, future))
            recent_touch = home / '.local/share/unda/retours'
            recent_touch.mkdir(parents=True)
            newest = recent_touch / 'UndA_20261002-235900-new_abc.zip'
            with zipfile.ZipFile(newest, 'w') as z:
                z.writestr('mesures/releve.xyz', '0 0 0')
            os.utime(newest, (future, future))
            for i in range(7):
                old = recent_touch / f'UndA_20261003-10000{i}-old.zip'
                with zipfile.ZipFile(old, 'w') as z:
                    z.writestr('x', 'y')
            kit = home / 'Documents' / 'kit' / 'FIKA_CNC_PORTABLE' / 'fika_pcb_production' / 'cnc' / 'WF'
            grav = kit / 'BUS_READER_V3_FINAL' / '02_FACE_A_FCU' / 'GRAVURE_ADAPTATIVE' / 'V2_RENFORCEMENT_CIBLE'
            grav.mkdir(parents=True)
            (grav / 'UndA-x_REPORT.json').write_text('{"status":"EXPERIMENTAL"}')
            (grav / 'UndA-x_CONTROLE_OPERATEUR.gcode').write_text('(NOMINAL DEPTH 0.150 MM)\n')
            (kit / 'WORKFLOW_CONTEXT.json').write_text('{"schema":"fika.cnc.final.v1","boards":{}}')
            (kit / 'BUS_READER_V3_FINAL' / '02_FACE_A_FCU' / 'PALPAGES').mkdir(parents=True)
            (kit / 'BUS_READER_V3_FINAL' / '02_FACE_A_FCU' / 'PALPAGES' / 'p.xyz').write_text('6 -88 0\n')
            text, archive = self.run_collector(home, base)
            self.assertIn('20261002-235900-new', text)
            self.assertIn('Audit cuivre réussi', text)
            self.assertIn('tri par dernière activité', text)
            names = zipfile.ZipFile(archive).namelist()
            self.assertTrue(any('235900' in n and n.startswith('retours/') for n in names))
            self.assertTrue(any('sessions/20261002-235900-new/mesures/releve.xyz' == n for n in names))
            self.assertTrue(any(n.startswith('documents/') and 'GRAVURE_ADAPTATIVE' in n for n in names))
            self.assertTrue(any(n.startswith('documents/') and 'WORKFLOW_CONTEXT.json' in n for n in names))
            self.assertIn('Dossiers GRAVURE_ADAPTATIVE 1', text)

    def test_read_only_target_falls_back_to_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, base = root / 'home', root / 'ro'
            home.mkdir()
            base.mkdir()
            target = base / 'diagnostic-palpage-complet.sh'
            target.write_bytes(SCRIPT.read_bytes())
            base.chmod(0o555)
            try:
                env = dict(os.environ, HOME=str(home))
                out = subprocess.run(['sh', str(target)], capture_output=True, text=True,
                                     env=env, timeout=120)
                self.assertEqual(out.returncode, 0, out.stderr[-600:])
                fallback = home / 'unda-diagnostic'
                self.assertTrue(list(fallback.glob('diagnostic-palpage-*.txt')))
                self.assertTrue(list(fallback.glob('traces-cnc-*.zip')))
            finally:
                base.chmod(0o755)


if __name__ == '__main__':
    unittest.main()

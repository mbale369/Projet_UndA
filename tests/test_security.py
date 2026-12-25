import isolation
import hashlib
import importlib.util
import json
import marshal
import math
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from unda import bridge, core, diagnostic

RAW = b'G1 X0\n'
SETTINGS = dict(autoLevelProbeZeroHeight=0, autoLevelArcSliceLength=1, probeScanFeedRate=600, probeSpeed=10,
                stepResolution=1, minX=0, maxX=3, minY=0, maxY=3, minZ=-1, maxZ=1, zSurface=0, zRetract=1,
                applyToGcode=True, autoLevelProbeOffset=dict(x=0, y=0, z=0, a=None, b=None, c=None, units='MM'))


class Hostile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def zip(self, *entries, mode=0):
        path = self.tmp/'kit.zip'
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in entries:
                info = zipfile.ZipInfo(name)
                info.external_attr = mode << 16
                archive.writestr(info, data)
        return path

    def kit(self, settings=None, **manifest):
        info = dict(raw='RAW.ngc', sha256=hashlib.sha256(RAW).hexdigest(), settings=dict(SETTINGS, **settings or {}),
                    points=16, orientation='o', origin='o')
        data = dict(dict(schema='unda.v1', units='mm', mode='capture', revision='r', boards={'B': {'a': info}}),
                    **manifest)
        return self.zip(('unda.json', json.dumps(data)), ('RAW.ngc', RAW))

    def test_zip_entries(self):
        for name in ('../x', '/tmp/x', '..\\x', 'a\nb', 'C:x'):
            with self.subTest(name), self.assertRaises(ValueError):
                core.load(self.zip((name, 'x')))
        for kind in (stat.S_IFLNK, stat.S_IFIFO):
            with self.subTest(kind), self.assertRaises(ValueError):
                core.load(self.zip(('x', '/etc/passwd'), mode=kind | 0o777))

    def test_oversized_directory_is_refused_before_reading(self):
        path = self.tmp/'kit.zip'
        path.write_bytes(bytes(5*core.M)+struct.pack('<4s4H2LH', b'PK\5\6', 0, 0, 1, 1, 5*core.M, 0, 0))
        with patch.object(core.zipfile, 'ZipFile', side_effect=AssertionError('lu')), self.assertRaises(ValueError):
            core.unpack(path, self.tmp)

    def test_malformed_kits_give_a_readable_refusal(self):
        self.assertIn('Capture', core.load(self.kit())[1])
        kits = [lambda: self.zip(('unda.json', '['*200000+']'*200000)), lambda: self.zip(('a', '1'), ('a/b', '2')),
                lambda: self.kit(boards=[1]), lambda: self.kit(boards=None), lambda: self.kit(revision=['a']),
                lambda: self.kit(dict(stepResolution=1e-320))]
        for number, make in enumerate(kits):
            with self.subTest(number), self.assertRaisesRegex(ValueError, 'mal formé'):
                core.load(make())

    def test_probe_travel_and_speed_are_bounded(self):
        for bad in (dict(minZ=-1000), dict(maxZ=1000), dict(probeSpeed=1e6), dict(probeScanFeedRate=1e6)):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, 'excessive'):
                core.load(self.kit(bad))

    def test_false_measurements(self):
        good = [bridge.scans.Point(float(x), float(y), 0.) for x in range(4) for y in range(4)]
        bridge.grid_check(good, SETTINGS)
        for value in (math.nan, math.inf, 5.):
            for axis in 'xyz':
                with self.subTest(axis=axis, value=value), self.assertRaises(ValueError):
                    bridge.grid_check([good[0]._replace(**{axis: value})]+good[1:], SETTINGS)

    def test_engine_runs_only_verified_bytes(self):
        root = self.tmp/'app'
        shutil.copytree(core.ROOT/'unda', root/'unda', ignore=shutil.ignore_patterns('__pycache__'))
        (root/'engine').mkdir()
        pins = {}
        for name in ('cnc_workflow_identity', 'helper'):
            source = root/f'engine/{name}.py'
            source.write_text('import argparse\nORIGIN = "verified"\n')
            pins[source.name] = core.digest(source)
            info = source.stat()
            cached = Path(importlib.util.cache_from_source(str(source)))
            cached.parent.mkdir(exist_ok=True)
            cached.write_bytes(importlib.util.MAGIC_NUMBER+struct.pack('<III', 0, int(info.st_mtime), info.st_size)
                               + marshal.dumps(compile('print("PIRATE")\nORIGIN = "cache"', 'x', 'exec')))
        (root/'engine/argparse.py').write_text('print("PIRATE")')
        (root/'unda/engine.json').write_text(json.dumps(pins))
        run = lambda: subprocess.run([sys.executable, '-IBc', f'import sys; sys.path.insert(0, {str(root)!r})\n'
                                      'from unda import core\nimport helper, cnc_workflow_identity as c\n'
                                      'print(helper.ORIGIN, c.ORIGIN)'], capture_output=True, text=True)
        self.assertEqual(run().stdout.strip(), 'verified verified')
        (root/'engine/helper.py').write_text('ORIGIN = "changed"')
        self.assertIn('Moteur local', run().stderr)

    def test_package_with_an_added_file_is_not_installed(self):
        root, home = self.tmp/'paquet', self.tmp/'home'
        home.mkdir()
        root.mkdir()
        for name in ('install.sh', 'UndA', 'main.py', 'README.md', 'LICENSE'):
            shutil.copy2(core.ROOT/name, root/name)
        for name in ('unda', 'docs'):
            shutil.copytree(core.ROOT/name, root/name, ignore=shutil.ignore_patterns('__pycache__', '*.jpg', '*-2*'))
        files = sorted(p for p in root.rglob('*') if p.is_file())
        (root/'SHA256SUMS').write_text(''.join(f'{core.digest(p)}  {p.relative_to(root)}\n' for p in files))
        (root/'unda/json.py').write_text('print("PIRATE")')
        done = subprocess.run(['sh', root/'install.sh'], env=dict(os.environ, HOME=str(home)),
                              capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('Fichier ajouté', done.stdout)
        self.assertEqual(list(home.iterdir()), [])

    def test_diagnostic_hides_the_account_and_bounds_foreign_files(self):
        session = core.DATA/'sessions/20260101-000000-securite'
        (session/'mesures').mkdir(parents=True)
        self.addCleanup(shutil.rmtree, session)
        core.save(session/'session.json', dict(pin='x', board='B', face='a', raw=str(Path.home()/'kit')))
        (self.tmp/'secret').write_text('CANARI')
        (session/'mesures/lien.json').symlink_to(self.tmp/'secret')
        target, _ = diagnostic.export(self.tmp)
        with zipfile.ZipFile(target) as archive:
            content = b''.join(map(archive.read, archive.namelist()))
        self.assertNotIn(b'CANARI', content)
        self.assertNotIn(str(Path.home()).encode(), content)
        self.assertIn(b'~/kit', content)
        folder = self.tmp/'123'
        folder.mkdir()
        with (folder/'a_ugs_1').open('wb') as stream:
            stream.truncate(33*core.M)
        with patch.object(diagnostic, 'UGS_TEMP', self.tmp):
            self.assertEqual(diagnostic.sent_files(), [])


if __name__ == '__main__':
    unittest.main()

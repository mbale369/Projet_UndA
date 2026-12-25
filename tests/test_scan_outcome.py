"""Outcome de la revue continue : suspect refuse, accepted/confirmed calculent.

Bug corrigé : la condition était inversée et le enregistrement d'un refus
n'exécutait pas `continue`, si bien qu'un relevé suspect déclenchait quand même
la gravure adaptative (premier palpage réel) et qu'un relevé accepted levait
KeyError('accepted') avant la génération (deuxième palpage réel).
"""
import isolation
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from unda import bridge, core


def flat_points():
    return [bridge.scans.Point(float(x), float(y), 0.0)
            for x in range(5) for y in range(5)]


def spike_points():
    pts = flat_points()
    return [bridge.scans.Point(p.x, p.y, p.z - 0.15)
            if (p.x, p.y) == (2.0, 2.0) else p for p in pts]


class ScanOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)/'session'
        self.folder.mkdir()
        self.raw = self.folder/'RAW.ngc'
        self.s = dict(autoLevelProbeZeroHeight=0.0, stepResolution=1.0,
                      minX=0.0, maxX=4.0, minY=0.0, maxY=4.0,
                      minZ=-1.0, maxZ=1.0, zSurface=0.0, zRetract=1.0)
        core.save(self.folder/'session.json',
                  dict(pin=next(iter(core.PINS)), board='PCB', face='a',
                       workflow_board=str(self.folder)))
        for change in (
            patch.object(core, 'describe', return_value=('', {'PCB': {'a': (self.raw, self.s)}})),
            patch.object(bridge, 'shape', return_value=(5, 5)),
            patch.object(bridge, 'closed', return_value=True),
            patch.object(bridge, 'LOG', self.folder/'ugs.log'),
        ):
            change.start()
            self.addCleanup(change.stop)

    def log_for(self, points):
        lines = [f'INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. {self.raw}']
        lines.append(f'INFO [SurfaceScanner]: Record ({points[0].x}, {points[0].y}, {points[0].z})')
        for p in points[1:]:
            lines.append(f'INFO [SurfaceScanner]: Record ({p.x}, {p.y}, {p.z})')
        lines.append(bridge.scans.FINISH_MARKER)
        return ('\n'.join(lines) + '\n').encode()

    def run_follow(self, points, process):
        proc = Mock()
        proc.poll.return_value = 0
        proc.unda_reason = None
        with patch.object(bridge, 'process', process):
            try:
                return bridge.follow(proc, self.folder, self.raw, self.s,
                                     lambda _: None, threading.Event(),
                                     io.BytesIO(self.log_for(points)), live=True)
            except ValueError as exc:
                return {'refused': str(exc)}

    @unittest.skipUnless(core.identity, 'moteur FIKA requis')
    def test_first_clean_scan_is_accepted_and_called(self):
        """Un relevé propre (accepted) doit appeler process, sans KeyError."""
        calls = []
        def process(folder, raw, s, points, board=None):
            calls.append(list(points))
            return 'Audit cuivre réussi · contrôle opérateur requis'
        result = self.run_follow(flat_points(), process)
        self.assertEqual(calls, [flat_points()])
        self.assertIn('Audit cuivre réussi', result)
        self.assertTrue(core.read(self.folder/'etat.json')['ok'])
        self.assertEqual(len(list(self.folder.glob('palpage-controle-*.json'))), 1)

    @unittest.skipUnless(core.identity, 'moteur FIKA requis')
    def test_suspect_scan_is_refused_and_never_calls_process(self):
        """Un relevé suspect ne doit pas générer de gravure adaptative."""
        calls = []
        def process(folder, raw, s, points, board=None):
            calls.append(list(points))
            return 'Audit cuivre réussi · contrôle opérateur requis'
        self.run_follow(spike_points(), process)
        self.assertEqual(calls, [])
        etat = core.read(self.folder/'etat.json')
        self.assertFalse(etat['ok'])
        self.assertTrue(any(w in etat['phase'].lower() for w in ('refusé', 'refused')))
        self.assertTrue(list(self.folder.glob('palpage-controle-*.json')))
        self.assertTrue(list(self.folder.glob('mesures/refuse-*/releve-brut.xyz')))

    @unittest.skipUnless(core.identity, 'moteur FIKA requis')
    def test_suspect_then_clean_requires_confirmation_before_process(self):
        """suspect -> repeat (refusé) -> confirmed (calcul autorisé), même suivi."""
        calls = []
        def process(folder, raw, s, points, board=None):
            calls.append(list(points))
            return 'ok'
        def record(p):
            return f'INFO [SurfaceScanner]: Record ({p.x}, {p.y}, {p.z})'
        lines = [f'INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. {self.raw}']
        for block in (spike_points(), flat_points(), flat_points()):
            lines += [record(p) for p in block]
            lines.append(bridge.scans.FINISH_MARKER)
        proc = Mock(); proc.poll.return_value = 0; proc.unda_reason = None
        with patch.object(bridge, 'process', process):
            result = bridge.follow(proc, self.folder, self.raw, self.s,
                                   lambda _: None, threading.Event(),
                                   io.BytesIO(('\n'.join(lines) + '\n').encode()), live=True)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result, 'ok')
        self.assertTrue(core.read(self.folder/'etat.json')['ok'])


if __name__ == '__main__':
    unittest.main()

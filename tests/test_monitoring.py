"""Pannes pendant le suivi : aucune ne doit l'arrêter."""
import isolation
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from unda import bridge, checkpoints, core, kits, results

SELECT = 'INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. '
RECORD = 'INFO [SurfaceScanner]: Record ({}, {}, 0)'


class Slow(io.RawIOBase):
    """UGS writes its log in arbitrary pieces."""
    def __init__(self, pieces):
        self.pieces, self.data, self.place = list(pieces), b'', 0

    def readline(self, size=-1):
        end = self.data.find(b'\n', self.place)+1 or len(self.data)
        end = min(end, self.place+size) if size > 0 else end
        part, self.place = self.data[self.place:end], end
        if not part and self.pieces:
            self.data += self.pieces.pop(0)
        return part


class Monitoring(unittest.TestCase):
    def follow(self, pieces, process='ok', snapshot=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        raw = folder/'02_FACE_A'/'A_RAW.ngc'
        core.save(folder/'session.json', dict(pin=next(iter(core.PINS)), board='PCB', workflow_board='x'))
        log = (SELECT+str(raw)+'\n').encode()
        stream = Slow([log]+pieces)
        seen, self.sizes = [], []
        poll = lambda: None if stream.pieces or stream.place < len(stream.data) else 0
        with patch.object(core, 'describe', return_value=('', {'PCB': {'a': (raw, {})}})), \
                patch.object(bridge, 'shape', return_value=(2, 1)), patch.object(bridge, 'identity', None), \
                patch.object(bridge, 'closed', return_value=True), patch.object(bridge, 'LOG', folder/'absent'), \
                patch.object(bridge.time, 'sleep'), \
                patch.object(bridge, 'snapshot', side_effect=snapshot or (lambda f: Path('retour.zip'))), \
                patch.object(bridge, 'process') as run:
            answers = iter(process if isinstance(process, list) else [process]*9)
            def calculate(folder, raw, settings, points, board):
                self.sizes.append(len(points))
                answer = next(answers)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            run.side_effect = calculate
            try:
                result = bridge.follow(Mock(poll=poll), folder, raw, {}, seen.append, threading.Event(), stream)
            except ValueError as error:
                result = error
        return result, run, seen

    def lines(self, *text):
        return ('\n'.join(text)+'\n').encode()

    scan = property(lambda self: self.lines(RECORD.format(0, 0), RECORD.format(1, 0), bridge.scans.FINISH_MARKER))

    def test_line_read_while_ugs_writes_it(self):
        for cut in range(5, len(self.scan), 17):
            result, run, _ = self.follow([self.scan[:cut], self.scan[cut:]])
            self.assertEqual(result, 'ok')
            self.assertEqual(self.sizes, [2])

    def test_failed_return_zip_keeps_monitoring(self):
        result, run, seen = self.follow([self.scan, self.scan], snapshot=OSError(28, 'plein'))
        self.assertEqual((result, run.call_count), ('ok', 2))
        self.assertTrue(any('Retour ZIP non créé' in s for s in seen))

    def test_refused_calculation_keeps_monitoring(self):
        result, run, _ = self.follow([self.scan, self.scan], process=[RuntimeError('panne'), 'ok'])
        self.assertEqual((result, run.call_count), ('ok', 2))

    def test_unreadable_record_refuses_only_its_scan(self):
        bad = self.lines(RECORD.format(0, 0), 'INFO [SurfaceScanner]: Record (?, 0, 0)', bridge.scans.FINISH_MARKER)
        result, run, seen = self.follow([bad, self.scan])
        self.assertEqual((result, run.call_count), ('ok', 1))
        self.assertTrue(any('Mesure illisible' in s for s in seen))

    def test_too_many_points_never_reach_the_calculation(self):
        extra = self.lines(*(RECORD.format(n, 0) for n in range(4)), bridge.scans.FINISH_MARKER)
        result, run, _ = self.follow([extra, self.scan])
        self.assertEqual((result, run.call_count), ('ok', 1))

    def test_restarted_scan_replaces_the_first(self):
        result, run, _ = self.follow([self.lines(RECORD.format(0, 0), RECORD.format(1, 0)), self.scan])
        self.assertEqual((result, self.sizes), ('ok', [2]))

    def test_very_long_line_is_skipped(self):
        result, _, _ = self.follow([b'x'*200000+b'\n', self.scan])
        self.assertEqual(result, 'ok')


class PlannedArchive(unittest.TestCase):
    def test_planned_variant_is_archived_and_an_edited_one_is_not(self):
        source = 'G21\nG90\nG54\nG0 S180\nM3\nG1 Z5 F100\n'+''.join(
            f'G0 X{i%50} Y0\nG1 Z-0.1 F20\nG1 X{i%50} Y1\nG0 Z5\n' for i in range(3000))+'M5\nM2\n'
        for edited in (False, True):
            with tempfile.TemporaryDirectory() as directory:
                face = Path(directory)
                current = face/'GRAVURE_ADAPTATIVE'
                current.mkdir()
                copper = current/'A_CONTROLE_OPERATEUR.gcode'
                copper.write_text(source)
                core.save(current/'A_REPORT.json', dict(output_sha256=core.digest(copper),
                          depth_audit=dict(verification=dict(status='PASS'))))
                core.save(current/'unda-publication.json', dict(session='s', copper_file=copper.name,
                          copper_sha256=core.digest(copper)))
                planned, count = checkpoints.prepare(copper)
                self.assertGreater(count, 0)
                self.assertEqual(copper.read_text(), source)
                if edited:
                    planned.write_text(planned.read_text()+'G1 Z-3\n')
                    with self.assertRaises(ValueError):
                        results.archive_current(face, 's', completed=planned)
                    self.assertTrue(current.is_dir())
                else:
                    self.assertTrue(results.archive_current(face, 's', completed=planned).is_dir())


class Lots(unittest.TestCase):
    def test_one_card_per_lot(self):
        pins = [p for lot in kits.LOTS for p in (lot.v2, lot.v3)]
        self.assertEqual(len(pins), len(set(pins)))
        self.assertEqual(len({lot.name for lot in kits.LOTS}), len(kits.LOTS))
        self.assertFalse(set(pins) & set(kits.ORIGINAL))
        self.assertTrue(all(len(p) == 64 for p in [*pins, *kits.ORIGINAL]))
        self.assertEqual(core.compact_profile(next(iter(p for p, r in kits.pins('COMPACT_015_CAP041_BOSS_S180_2PASSES').items() if r == 'V3'))), (.15, .26, '0,15–0,41 bosses · S180 · 2 passes'))

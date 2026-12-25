import isolation
import tempfile
import unittest
from pathlib import Path
from unda import core, local_probe, ugs

class LocalProbe(unittest.TestCase):
    def test_local_evidence_and_validation(self):
        points=[ugs.Point(x,y,-.1) for x,y in sorted(local_probe.NODES)]
        cfg={'minZ':-2,'maxZ':1}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=root/'BUS_READER_V3_FINAL/02_FACE_A_FCU/02_FACE_A_FCU_RAW.ngc'
            raw.parent.mkdir(parents=True)
            raw.write_text('fixture')
            pin=next(pin for pin, version in core.PINS.items() if version=='V3')
            self.assertTrue(local_probe.eligible(raw,pin))
            self.assertFalse(local_probe.eligible(raw.with_name('wrong.ngc'),pin))
            target=local_probe.capture(root,raw,raw,points,cfg)
            self.assertEqual(len((target/'releve.xyz').read_text().splitlines()),20)
            self.assertFalse(core.read(target/'releve.json')['usable_for_machining'])
            for invalid in (points[:-1],points[:-1]+points[:1],
                            points[:-1]+[ugs.Point(102,-44,-9)]):
                with self.assertRaises(ValueError):
                    local_probe.validate(invalid,cfg)

    def test_local_scan_through_ugs_log(self):
        import io
        import threading
        from unittest.mock import Mock, patch
        from unda import bridge
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            raw=folder/'BUS_READER_V3_FINAL/02_FACE_A_FCU/02_FACE_A_FCU_RAW.ngc'
            raw.parent.mkdir(parents=True)
            raw.write_text('fixture')
            pin=next(pin for pin,version in core.PINS.items() if version=='V3')
            core.save(folder/'session.json',dict(pin=pin,board='BUS_READER_V3_FINAL'))
            cfg={'minZ':-2,'maxZ':1}
            log=['INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. '+str(raw)]
            log.extend(f'INFO [SurfaceScanner]: Record ({x}, {y}, -0.1)' for x,y in sorted(local_probe.NODES))
            log.append(ugs.FINISH_MARKER)
            stop=threading.Event()
            def notify(message):
                if message.startswith('Palpage local enregistré'):
                    stop.set()
            with patch.object(core,'describe',return_value=('',{'BUS_READER_V3_FINAL':{'a':(raw,cfg)}})), patch.object(bridge,'shape',return_value=(11,10)), patch.object(bridge,'snapshot') as snapshot, patch.object(bridge,'process') as process:
                with self.assertRaisesRegex(ValueError,'Suivi interrompu'):
                    bridge.follow(Mock(),folder,raw,cfg,notify,stop,io.BytesIO('\n'.join(log).encode()),live=True)
                snapshot.assert_called_once_with(folder)
                process.assert_not_called()
            self.assertEqual(len(list(folder.glob('mesures-locales/*/releve.xyz'))),1)

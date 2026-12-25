import isolation
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from unda import bridge, core

class WorkflowCapture(unittest.TestCase):
    def test_setup_then_opposite_side_without_mixing_points(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            a = folder/'02_FACE_A'/'A_RAW.ngc'
            b = folder/'04_FACE_B'/'B_RAW.ngc'
            core.save(folder/'session.json',dict(pin=next(iter(core.PINS)),board='PCB'))
            grid = {}
            def select(path):
                return f'INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file. {path}'
            log = '\n'.join([select(a),'INFO [SurfaceScanner]: Record (1, 2, 3)',
                select(folder/'00_SETUP.ngc'),'INFO [SurfaceScanner]: Record (9, 9, 9)',
                select(b),'INFO [SurfaceScanner]: Record (4, 5, 6)',bridge.scans.FINISH_MARKER])
            with patch.object(core,'describe',return_value=('',{'PCB':{'a':(a,grid),'b':(b,grid)}})), patch.object(bridge,'shape',return_value=(1,1)), patch.object(bridge,'process',return_value='ok') as process:
                self.assertEqual(bridge.follow(Mock(),folder,a,grid,lambda _:None,threading.Event(),io.BytesIO(log.encode())),'ok')
                self.assertEqual(process.call_args.args[1],b)
                self.assertEqual(process.call_args.args[3],[(4,5,6)])
            self.assertEqual(core.read(folder/'palpage-source.json')['face'],'b')
            self.assertEqual(len(list(folder.glob('palpage-incomplet-*.json'))),1)

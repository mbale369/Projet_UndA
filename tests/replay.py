"""Rejeu de journaux synthétiques. Aucun lancement d’UGS ni accès série."""
import os,tempfile,math
from pathlib import Path
import sys,threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ['HOME']=tmp.name
from unda import core,bridge
from unittest.mock import Mock

def replay(source):
    pin,title,boards=core.load(source)
    assert core.load(source)[0]==pin
    for board,faces in boards.items():
        for face in faces:
            folder,raw,s=core.attempt(pin,board,face)
            nx,ny=core.shape(s)
            log=folder/'sim.log'
            bridge.LOG=log
            def axis(a,i):
                return min(s['max'+a],s['min'+a]+i*s['stepResolution'])
            with log.open('w') as f:
                print('INFO [com.willwinder.universalgcodesender.model.GUIBackend]: Setting gcode file.',raw,file=f)
                for i in range(nx):
                    for j in range(ny):
                        print(f"INFO [SurfaceScanner]: Record ({axis('X',i)}, {axis('Y',j)}, {0.05*math.sin(math.pi*i/(nx-1))*math.sin(math.pi*j/(ny-1)):.6f})",file=f)
                print(bridge.scans.FINISH_MARKER,file=f)
            with log.open('rb') as stream:
                status=bridge.follow(Mock(),folder,raw,s,lambda _:None,threading.Event(),stream)
            print(board,face,status,flush=True)
            assert ('Capture' if core.identity is None else 'Audit') in status
if __name__=='__main__':
    assert len(sys.argv)>1
    for p in sys.argv[1:]:replay(Path(p))

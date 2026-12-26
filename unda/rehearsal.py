"""FIKA correction of a simulated map, in its own process and a temporary folder.

The engine keeps global paths: a separate process cannot disturb a real session,
and nothing simulated reaches the sessions, the measures or the FIKA folders.
"""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def correct(pin, board, face, points, folder):
    """Start the calculation. Read the answer with result()."""
    order = Path(folder)/'demande.json'
    order.write_text(json.dumps(dict(pin=pin, board=board, face=face, points=[[*n, z] for n, z in points.items()])))
    code = 'import sys;sys.path.insert(0,sys.argv[1]);from unda.rehearsal import main;main(sys.argv[2])'
    return subprocess.Popen([sys.executable, '-B', '-c', code, str(ROOT), str(order)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)


def result(process):
    """(corrected file, '') or (None, reason)."""
    out = process.communicate()[0].strip().splitlines()
    try:
        answer = json.loads(out[-1])
        return (Path(answer['file']), '') if answer.get('file') else (None, answer['reason'])
    except (IndexError, ValueError, KeyError):
        return None, 'Correction impossible'


def main(order):
    from . import bridge, checkpoints, core
    order = Path(order)
    try:
        asked = json.loads(order.read_text())
        pin, folder = asked['pin'], order.parent/'kit'
        core.require(core.identity is not None, 'Moteur de correction absent')
        source = core.DATA/'kits'/pin/'source.zip'
        core.require(core.trusted(pin) and core.digest(source) == pin, 'Archive modifiée')
        folder.mkdir()
        core.unpack(source, folder)
        raw, settings = core.describe(folder, pin)[1][asked['board']][asked['face']]
        core.save(folder/'session.json', dict(pin=pin))
        bridge.process(folder, raw, settings, [SimpleNamespace(x=x, y=y, z=round(z, 4)) for x, y, z in asked['points']])
        found = checkpoints.corrected(folder)
        core.require(found, 'Correction impossible')
        print(json.dumps(dict(file=str(found))))
    except (ValueError, OSError) as exc:
        print(json.dumps(dict(reason=str(exc))))

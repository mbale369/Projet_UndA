"""Assemble un moteur local depuis les modules audités, jamais depuis un ZIP."""
import hashlib, json, sys, shutil
from pathlib import Path
root = Path(__file__).resolve().parent
src = Path(sys.argv[1]) / 'fika_pcb_production/tools'
dest = root / 'engine'
dest.mkdir(exist_ok=True)
for name, digest in json.loads((root/'unda/engine.json').read_text()).items():
    path = src/name
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Module de référence modifié : {name}')
    shutil.copyfile(path, dest/name)

"""Assemble le moteur à partir des sources de confiance vérifiées."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
source = Path(sys.argv[1]) / 'fika_pcb_production/tools'
contents = {}
for name, digest in json.loads((ROOT/'unda/engine.json').read_text()).items():
    content = (source/name).read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f'Module de référence modifié : {name}')
    contents[name] = content
dest = ROOT/'engine'
dest.mkdir(exist_ok=True)
for name, content in contents.items():
    (dest/name).write_bytes(content)

#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/bin/python3 -I -B - "$base" "$@" <<'PY'
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

base = Path(sys.argv[1])
home = Path.home()
roots = [base.parent, *(Path(p).expanduser() for p in sys.argv[2:])]
data = home / '.local/share/unda'
now = datetime.now().astimezone()
lines = [f'Diagnostic du palpage UndA — {now.isoformat()}']

def read(path):
    try:
        if not path.is_file() or path.stat().st_size > 4_194_304:
            return {}
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def add(*parts):
    lines.append(' '.join(map(str, parts)))

def inventory(root):
    if not root.is_dir():
        return
    count = 0
    for path in root.rglob('*'):
        if path.is_symlink():
            continue
        name = path.name.lower()
        if name in ('gravure_adaptative', 'palpages', 'unda-publication.json') or name.endswith(
                ('_controle_operateur.gcode', '-autoleveled.gcode', '.xyz')):
            add(' ', path)
            count += 1
            if count >= 100:
                add('  Liste limitée à 100 chemins.')
                break

def scan_log(log):
    if not log.is_file():
        return
    add('Journal', log)
    events = []
    active = '(inconnu au début de l’extrait)'
    points = finishes = 0
    with log.open('rb') as stream:
        start = max(0, log.stat().st_size - 8_388_608)
        stream.seek(start)
        if start:
            stream.readline()
        for raw in stream:
            line = raw.decode('utf-8', 'replace').strip()
            if 'Setting gcode file. ' in line:
                if points or finishes:
                    events.append(f'{active} · {points} points, {finishes} signaux de fin')
                active = line.split('Setting gcode file. ', 1)[1][:450]
                points = finishes = 0
            elif '[SurfaceScanner]' in line:
                points += 'Record (' in line
                finishes += 'Move to start height' in line
        events.append(f'{active} · {points} points, {finishes} signaux de fin')
    for event in events[-24:]:
        add(' ', event)
    add('  Comptage sur les 8 derniers Mio au maximum.')

active = (home / '.local/bin/unda').resolve()
add('Lanceur', active)
version = active.parent / 'unda/__init__.py'
if version.is_file():
    match = re.search(r'__version__\s*=\s*["\x27]([^"\x27]+)', version.read_text())
    add('Version', match.group(1) if match else '?')
add('Moteur FIKA présent', (active.parent / 'engine/experimental_relief_depth.py').is_file())
cfg = read(home / '.ugs/UniversalGcodeSender.json').get('autoLevelSettings', {})
if isinstance(cfg, dict):
    add('UGS Apply to G-code', cfg.get('applyToGcode'))

sessions = sorted((data/'sessions').glob('*/session.json'), reverse=True)[:8]
for path in sessions:
    folder = path.parent
    info = read(path)
    state = read(folder/'etat.json')
    source = read(folder/'palpage-source.json')
    pub = read(folder/'publication.json').get('path')
    add('\nSession', folder)
    add('Carte', info.get('board'), '· face demandée', info.get('face'), '· face relevée', source.get('face'))
    add('État', state.get('phase'), '· succès', state.get('ok'))
    add('Workflow choisi', info.get('workflow_board') or '(session seule)')
    add('Publication', pub or '(aucune trace)', '· existe', bool(pub and Path(pub).is_dir()))
    add('Relevés partiels', sum(1 for _ in folder.glob('palpage-incomplet-*.json')))
    for report in (folder/'mesures').rglob('*.json'):
        result = read(report).get('experimental_relief')
        if isinstance(result, dict):
            add('Audit adaptatif', report, result.get('status'), result.get('reason', ''))
    inventory(folder)
    scan_log(folder/'suivi.log')
if not sessions:
    add('Aucune session UndA trouvée dans ce compte.')

for archive in sorted((data/'retours').glob('*.zip'), key=lambda p:p.stat().st_mtime, reverse=True)[:8]:
    try:
        with zipfile.ZipFile(archive) as z:
            names = [n for n in z.namelist() if n.endswith('.xyz') or 'GRAVURE_ADAPTATIVE/' in n]
        add('Retour ZIP', archive, '· fichiers relevé/adaptatif', len(names))
    except (OSError, zipfile.BadZipFile):
        add('Retour ZIP illisible', archive)

for log in sorted((home/'.ugsplatform/var/log').glob('messages.log*'),
                  key=lambda p:p.stat().st_mtime, reverse=True)[:3]:
    scan_log(log)
for root in dict.fromkeys(roots):
    add('\nWorkflow / clé', root)
    inventory(root)

output = base / now.strftime('diagnostic-palpage-%Y%m%d-%H%M%S-%f.txt')
with output.open('x', encoding='utf-8') as stream:
    stream.write('\n'.join(lines) + '\n')
print(f'Rapport écrit sur la clé : {output}')
PY

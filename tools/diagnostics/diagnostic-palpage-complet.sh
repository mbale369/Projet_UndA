#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/bin/python3 -I -B - "$base" "$@" <<'PY2'
import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

base = Path(sys.argv[1])
home = Path.home()
parser = argparse.ArgumentParser(description='Collecte locale des traces CNC vers PINOS.')
parser.add_argument('workflow', nargs='*', type=Path)
parser.add_argument('--console', type=Path, help='Copie texte de la console détaillée UGS')
args = parser.parse_args()
roots = [base.parent, *(p.expanduser() for p in args.workflow)]
data = home / '.local/share/unda'
now = datetime.now().astimezone()
lines = [f'Diagnostic du palpage UndA — {now.isoformat()}']

def read(path):
    try:
        if not path.is_file() or path.stat().st_size > 4_194_304:
            return {}
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}

def add(*parts):
    lines.append(' '.join(map(str, parts)))

def sha(path):
    try:
        h = hashlib.sha256()
        with Path(path).open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return '?'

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
    last_gcode = None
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
                last_gcode = active
                points = finishes = 0
            elif '[SurfaceScanner]' in line:
                points += 'Record (' in line
                finishes += 'Move to start height' in line
        events.append(f'{active} · {points} points, {finishes} signaux de fin')
    for event in events[-24:]:
        add(' ', event)
    if last_gcode:
        add('Dernier fichier chargé dans UGS (extrait)', last_gcode)
    add('  Comptage sur les 8 derniers Mio au maximum.')

def read_xyz(path):
    points = {}
    try:
        with Path(path).open(encoding='utf-8', errors='replace') as stream:
            for line in stream:
                parts = line.split()
                if len(parts) >= 3:
                    try:
                        points[(float(parts[0]), float(parts[1]))] = float(parts[2])
                    except ValueError:
                        continue
    except OSError:
        return {}
    return points

def surface_at(points, x, y):
    if not points:
        return None
    xs = sorted({p[0] for p in points})
    ys = sorted({p[1] for p in points})
    if not xs or not ys or x < xs[0] - 1e-6 or x > xs[-1] + 1e-6 or y < ys[0] - 1e-6 or y > ys[-1] + 1e-6:
        return None
    ix = min(len(xs) - 2, max(0, bisect_right(xs, x) - 1))
    iy = min(len(ys) - 2, max(0, bisect_right(ys, y) - 1))
    x0, x1, y0, y1 = xs[ix], xs[ix + 1], ys[iy], ys[iy + 1]
    tx = 0.0 if x1 == x0 else min(1.0, max(0.0, (x - x0) / (x1 - x0)))
    ty = 0.0 if y1 == y0 else min(1.0, max(0.0, (y - y0) / (y1 - y0)))
    return ((points[(x0, y0)] * (1 - tx) + points[(x1, y0)] * tx) * (1 - ty)
            + (points[(x0, y1)] * (1 - tx) + points[(x1, y1)] * tx) * ty)

def parse_gcode(path, limit=8):
    state = {'X': None, 'Y': None, 'Z': None}
    cuts = []
    header = []
    try:
        with Path(path).open(encoding='ascii', errors='replace') as stream:
            for number, line in enumerate(stream):
                if number < 8:
                    header.append(line.strip())
                code = re.sub(r'\([^)]*\)', '', line)
                words = {}
                for axis, value in re.findall(r'([XYZ])\s*(-?\d+(?:\.\d+)?)', code, re.IGNORECASE):
                    words[axis.upper()] = float(value)
                state.update(words)
                motion = re.search(r'(?<![A-Z0-9])G0*([01])(?![0-9.])', code, re.IGNORECASE)
                if (motion and motion.group(1) == '1' and state['Z'] is not None and state['Z'] <= 0.001
                        and state['X'] is not None and state['Y'] is not None and ('X' in words or 'Y' in words)):
                    cuts.append((state['X'], state['Y'], state['Z']))
                    if len(cuts) >= limit:
                        break
    except OSError:
        return [], []
    return cuts, header

def number(value, digits=5):
    try:
        return f'{float(value):.+{digits}f}'
    except (TypeError, ValueError):
        return str(value)

def describe_report(path):
    info = read(path)
    result = info.get('experimental_relief') if isinstance(info.get('experimental_relief'), dict) else info
    if not isinstance(result, dict) or not result:
        return
    add('Rapport adaptatif', path)
    for key in ('status', 'algorithm', 'formula_revision', 'nominal_depth_mm', 'max_extra_mm',
                'maximum_extra_depth_mm', 'maximum_programmed_depth_mm', 'source_raw',
                'original_measured_map', 'measured_map', 'output_gcode', 'output_sha256'):
        if key in result:
            add('  ', key, result.get(key))
    audit = result.get('depth_audit', {}).get('verification', {})
    if isinstance(audit, dict):
        add('  audit cuivre', audit.get('status'), '· min', audit.get('minimum_programmed_depth_mm'),
            '· max', audit.get('maximum_programmed_depth_mm'),
            '· max autorisée', audit.get('maximum_allowed_depth_mm'))
    reference = result.get('surface_reference')
    if isinstance(reference, dict):
        add('  surface de référence', 'refaite', reference.get('repaired'),
            '· seuils inchangés', reference.get('no_threshold_lowered'))
    repair = result.get('conservative_repair')
    if isinstance(repair, dict):
        add('  correction prudente', repair.get('status'), repair.get('reason', ''))
        for node in repair.get('nodes', [])[:6]:
            add('    ', node.get('x'), node.get('y'), 'mesuré', node.get('measured_z_mm'),
                'référence', node.get('reference_z_mm'), 'delta', node.get('delta_mm'))
    raw_quality = result.get('raw_quality')
    if isinstance(raw_quality, dict):
        add('  qualité brute', raw_quality.get('status'), raw_quality.get('blockers', []))
    profile = result.get('profile')
    if isinstance(profile, dict):
        add('  profil', json.dumps(profile, ensure_ascii=False, sort_keys=True))

def inspect_gcode_depths(gcode, report_info):
    if not report_info:
        for candidate in sorted(gcode.parent.glob('*_REPORT.json'))[:1]:
            payload = read(candidate)
            report_info = payload.get('experimental_relief') if isinstance(payload.get('experimental_relief'), dict) else payload
            if report_info:
                add('Rapport associé au G-code', candidate)
                break
    cuts, header = parse_gcode(gcode)
    add('G-code inspecté', gcode, '· taille', gcode.stat().st_size, '· sha', sha(gcode))
    for line in header:
        if line.startswith('(') and ('NOMINAL' in line or 'GRAVURE ADAPTATIVE' in line or 'PROFONDEUR' in line):
            add('  en-tête', line[:200])
    if not cuts:
        add('  aucune coupe G1 sous Z0 trouvée dans les premières lignes')
        return
    add('  première coupe', ' / '.join(f'X{x:g} Y{y:g} Z{z:.5f}' for x, y, z in cuts[:4]))
    maps = []
    for label, key in (('référence prudente', 'surface_reference'), ('carte mesurée', 'measured_map')):
        value = report_info.get(key)
        if isinstance(value, dict):
            value = value.get('reference_map') or value.get('measured_map')
        if value:
            maps.append((label, Path(value)))
    original = report_info.get('original_measured_map')
    if original:
        maps.append(('carte brute', Path(original)))
    measured = report_info.get('measured_map')
    if measured:
        maps.append(('carte utilisée', Path(measured)))
    seen = set()
    for label, path in maps:
        if str(path) in seen:
            continue
        seen.add(str(path))
        points = read_xyz(path)
        if not points:
            continue
        add('  carte', label, path, '· points', len(points),
            '· Z min/max', f'{min(points.values()):.5f}', f'{max(points.values()):.5f}')
        for x, y, z in cuts[:4]:
            surface = surface_at(points, x, y)
            if surface is not None:
                add('   ', f'X{x:g} Y{y:g} Z{z:.5f}', 'surface', f'{surface:.5f}',
                    'profondeur', f'{surface - z:.5f}')
            else:
                add('   ', f'X{x:g} Y{y:g} Z{z:.5f}', 'hors carte')
        break

add('Date du palpage', now.isoformat())
add('Dossier de transfert', base)
add('Arguments', sys.argv[2:] or '(aucun)')

active = (home / '.local/bin/unda').resolve()
add('\n## UndA')
add('Lanceur', active)
version = active.parent / 'unda/__init__.py'
if version.is_file():
    match = re.search(r'__version__\s*=\s*["\x27]([^"\x27]+)', version.read_text())
    add('Version', match.group(1) if match else '?')
if (active.parent / 'engine/experimental_relief_depth.py').is_file():
    match = re.search(r'__version__\s*=\s*["\x27]([^"\x27]+)', version.read_text()) if version.is_file() else None
    add('Moteur FIKA présent', True)
    add('Empreinte moteur', sha(active.parent / 'engine/experimental_relief_depth.py'))
else:
    add('Moteur FIKA présent', False)

add('\n## Configuration UGS et système')
cfg_path = home / '.ugs/UniversalGcodeSender.json'
cfg = read(cfg_path)
settings = cfg.get('autoLevelSettings', {}) if isinstance(cfg, dict) else {}
if isinstance(settings, dict):
    for key in ('applyToGcode', 'touchPlateThickness', 'autoLevelProbeZeroHeight',
                'stepResolution', 'minX', 'maxX', 'minY', 'maxY', 'minZ', 'maxZ',
                'zSurface', 'zRetract', 'probeSpeed', 'probeScanFeedRate'):
        add(f'UGS {key}', settings.get(key, '(absent)'))
verrou = home / '.ugsplatform/lock'
add('Verrou UGS présent', os.path.lexists(verrou))
try:
    processes = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            name = (proc / 'comm').read_text().strip()
            cmdline = (proc / 'cmdline').read_bytes().decode('utf8', 'replace').replace('\x00', ' ').lower()
        except (OSError, ProcessLookupError):
            continue
        if name in ('java', 'ugsplatform') or 'ugsplatform' in cmdline or 'universalgcodesender' in cmdline:
            processes.append(f'PID {proc.name} {name}')
    add('Processus Java/UGS', ', '.join(processes) or 'aucun')
except OSError:
    add('Processus Java/UGS', 'indéterminé')
try:
    usage = os.statvfs(home)
    add('Espace libre HOME (Mio)', round(usage.f_bavail * usage.f_frsize / (1024 * 1024)))
except OSError:
    pass

add('\n## Sessions UndA')
def activity(path):
    stamps = []
    for candidate in (path, path.parent / 'etat.json', path.parent / 'session.json'):
        try:
            stamps.append(candidate.stat().st_mtime)
        except OSError:
            pass
    try:
        stamps.append(path.parent.stat().st_mtime)
    except OSError:
        pass
    return max(stamps) if stamps else 0.0

def mtime_of(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0

sessions = sorted((data / 'sessions').glob('*/session.json'), key=activity, reverse=True)[:50]
add('Sessions retenues', len(sessions), '· tri par dernière activité (mtime), plafond 50')
for path in sessions:
    folder = path.parent
    info = read(path)
    state = read(folder / 'etat.json')
    source = read(folder / 'palpage-source.json')
    publication = read(folder / 'publication.json')
    if not publication:
        publication = read(folder / 'session-result.json')
    add('\nSession', folder)
    add('Titre kit', info.get('title'), '· empreinte', info.get('pin'))
    add('Carte', info.get('board'), '· face demandée', info.get('face'), '· face relevée', source.get('face'))
    add('État', state.get('phase'), '· succès', state.get('ok'))
    add('Workflow choisi', info.get('workflow_board') or '(reconnaissance automatique par le RAW ouvert)')
    raw_used = source.get('loaded')
    add('RAW reconnu', raw_used or '(aucun)')
    session_settings = info.get('settings') if isinstance(info.get('settings'), dict) else {}
    add('Réglages de session', 'pas', session_settings.get('stepResolution'),
        'fenêtre', [session_settings.get(k) for k in ('minX', 'maxX', 'minY', 'maxY')],
        'zSurface', session_settings.get('zSurface'), 'zRetract', session_settings.get('zRetract'))
    if raw_used:
        profile_path = Path(raw_used).parent / 'PROFIL_GRAVURE_ADAPTATIVE.json'
        profile = read(profile_path)
        if profile:
            add('Profil du workflow utilisé', profile_path)
            add('  enabled', profile.get('enabled'), '· nominal', profile.get('nominal_depth_mm'),
                '· ajout max', profile.get('max_extra_mm'), '· plafond',
                round(profile.get('nominal_depth_mm', 0) + profile.get('max_extra_mm', 0), 3),
                '· algorithme', profile.get('algorithm'), '· révision', profile.get('formula_revision'))
    pub = publication.get('path')
    archive = publication.get('archive')
    add('Publication')
    add('  chemin', pub or '(aucune trace)')
    if pub:
        destination = Path(publication.get('destination') or pub)
        current = Path(archive) if archive else destination
        add('  destination', destination)
        add('  destination existe', destination.is_dir())
        add('  emplacement courant existe', current.is_dir())
        marker = read(current / 'unda-publication.json')
        if not marker and current.is_dir():
            found = next(iter(sorted(current.rglob('unda-publication.json'))), None)
            marker = read(found) if found else {}
        add('  session publiée', marker.get('session') or '(absent)')
        add('  fichier cuivre', marker.get('copper_file') or '(aucun)')
    add('  archive', archive or '(non archivée)')
    if archive:
        add('  archive existe', Path(archive).is_dir())
    add('  session seule', bool(publication.get('session_only')))
    add('Relevés partiels', sum(1 for _ in folder.glob('palpage-incomplet-*.json')))
    controls = sorted(folder.glob('palpage-controle-*.json'))
    if controls:
        last = read(controls[-1])
        add('Dernier contrôle qualité')
        add('  résultat', last.get('outcome') or '?')
        quality = last.get('raw_quality') if isinstance(last.get('raw_quality'), dict) else last.get('quality', {})
        if isinstance(quality, dict):
            add('  qualité brute', quality.get('status'), quality.get('blockers', []))
            for node in quality.get('worst_nodes', [])[:4]:
                add('   ', node.get('x'), node.get('y'), node.get('residual_mm'))
        repair = last.get('conservative_repair')
        if isinstance(repair, dict):
            add('  correction prudente', repair.get('status'), repair.get('reason', ''))
            for node in repair.get('nodes', [])[:4]:
                add('   ', node.get('x'), node.get('y'), number(node.get('delta_mm')))
        for suspect in last.get('suspects', [])[:6]:
            add('  suspect', suspect.get('x'), suspect.get('y'), suspect.get('ecart_mm'))
    for xyz in sorted(folder.rglob('*.xyz')):
        count = '?'
        try:
            with xyz.open(encoding='utf8', errors='replace') as stream:
                count = sum(1 for line in stream if line.strip())
        except OSError:
            pass
        add('Relevé XYZ', xyz.relative_to(folder), '· points', count, '· sha', sha(xyz))
    report_files = sorted(folder.rglob('*_REPORT.json'))
    for report in report_files[:2]:
        describe_report(report)
    if not report_files:
        for report in sorted((folder / 'mesures').rglob('*.json')):
            describe_report(report)
    gcode_files = []
    if pub:
        destination = Path(archive) if archive else Path(publication.get('destination') or pub)
        gcode_files.extend(sorted(destination.rglob('*_CONTROLE_OPERATEUR.gcode'))[:2])
        marker = read(destination / 'unda-publication.json')
        if not marker and destination.is_dir():
            found = next(iter(sorted(destination.rglob('unda-publication.json'))), None)
            marker = read(found) if found else {}
        if marker.get('copper_file'):
            candidate = next(iter(destination.rglob(marker['copper_file'])), destination / marker['copper_file'])
            gcode_files.append(candidate)
    if raw_used and Path(raw_used).is_file():
        gcode_files.append(Path(raw_used))
    report_info = {}
    measure_report = next((r for r in sorted(folder.rglob('*_REPORT.json'))), None)
    if measure_report:
        payload = read(measure_report)
        report_info = payload.get('experimental_relief') if isinstance(payload.get('experimental_relief'), dict) else payload
    for gcode in dict.fromkeys(c for c in gcode_files if c and c.is_file()):
        per_report = report_info
        if gcode.name.endswith('_CONTROLE_OPERATEUR.gcode'):
            for candidate in sorted(gcode.parent.glob('*_REPORT.json'))[:1]:
                payload = read(candidate)
                value = payload.get('experimental_relief') if isinstance(payload.get('experimental_relief'), dict) else payload
                if isinstance(value, dict) and value:
                    per_report = value
                    break
        inspect_gcode_depths(gcode, per_report)
    inventory(folder)
    scan_log(folder / 'suivi.log')
if not sessions:
    add('Aucune session UndA trouvée dans ce compte.')

stamp = now.strftime('%Y%m%d-%H%M%S-%f')
target = base
try:
    probe = base / '.unda-write-test'
    probe.write_text('ok', encoding='ascii')
    probe.unlink()
except OSError:
    target = home / 'unda-diagnostic'
    target.mkdir(parents=True, exist_ok=True)
    add('Écriture impossible sur la clé, repli dans', target)
bundle = target / f'traces-cnc-{stamp}.zip'
partial = bundle.with_suffix('.part')
trace_number = rb'[+-]?(?:\d+(?:\.\d*)?|\.\d+)'
axis_word = re.compile(rb'([XYZ])\s*(' + trace_number + rb')', re.I)
tx_line = re.compile(rb'(?:^|\s)(?:>>>\s*|(?:TX|Sending command)\s*:\s*)(.+)', re.I)
controller_line = re.compile(rb'<(?:Idle|Run|Hold|Jog|Alarm|Door|Check|Home|Sleep)\b[^<>]*>|\[(?:GC|G54|G92|TLO|PRB):[^\]]*\]|\b(?:error|ALARM):\d+', re.I)
MiB = 1024 * 1024
sent_file = re.compile(
    rb'Sending gcode file \((/tmp/[0-9]+/[^/\r\n]+\.(?:gcode|ngc|nc)_ugs_[0-9]+)\)\.',
    re.I,
)
prepared_paths = {}
trace_samples = []
counts = dict(tx_xyz=0, controller=0, first_point=0)

def trace_summary(name, raw):
    match = tx_line.search(raw)
    if match:
        command = match[1].split(b';', 1)[0].split(b'(', 1)[0]
        if re.match(rb'^\s*(?:N\d+\s*)?[GXYZ]\s*[+\-.\d]', command, re.I):
            axes = {word.upper(): float(value) for word, value in axis_word.findall(command)}
            if axes:
                counts['tx_xyz'] += 1
            if all(axis in axes for axis in (b'X', b'Y', b'Z')) and (
                    abs(axes[b'X'] - 32.5752) <= 0.0005 and abs(axes[b'Y'] + 13.1624) <= 0.0005):
                counts['first_point'] += 1
                if len(trace_samples) < 20:
                    trace_samples.append(f'{name} · {raw[:300].decode("utf-8", "replace").strip()}')
    if controller_line.search(raw):
        counts['controller'] += 1

def remember_preprocessed(raw):
    match = sent_file.search(raw)
    if match:
        path = Path(os.fsdecode(match[1]))
        if len(prepared_paths) < 40 or path in prepared_paths:
            prepared_paths[path] = None

def first_plunge(payload):
    axes = {}
    motion = None
    absolute = millimetres = None
    for line_number, raw in enumerate(payload.splitlines(), 1):
        code = re.sub(rb'\([^)]*\)', b'', raw.split(b';', 1)[0]).upper()
        gcodes = {float(value) for value in re.findall(rb'G\s*(' + trace_number + rb')', code)}
        if 90 in gcodes or 91 in gcodes:
            absolute = 90 in gcodes and 91 not in gcodes
        if 20 in gcodes or 21 in gcodes:
            millimetres = 21 in gcodes and 20 not in gcodes
        if gcodes & {10, 28, 30, 43.1, 53, 92, 92.1}:
            axes.clear()
            continue
        if gcodes & {0, 1, 2, 3}:
            motion = min(gcodes & {0, 1, 2, 3})
        words = {axis: float(value) for axis, value in axis_word.findall(code)}
        if absolute is not True or millimetres is not True:
            if words:
                axes.clear()
            continue
        previous_z = axes.get(b'Z')
        axes.update(words)
        if (motion == 1 and previous_z is not None and previous_z > 0
                and words.get(b'Z', 1) < 0 and all(axis in axes for axis in (b'X', b'Y', b'Z'))):
            return line_number, axes[b'X'], axes[b'Y'], axes[b'Z']
    return None

def collect_workflows(z):
    add('\n## Kits extraits et résultats dans Documents')
    search = [home / 'Documents', home / 'Bureau', home / 'Desktop', home / 'Téléchargements']
    kits = []
    visited = 0
    for root_dir in search:
        if not root_dir.is_dir():
            continue
        for current, dirs, files in os.walk(root_dir):
            visited += 1
            if visited > 20000:
                add('Recherche de kits limitée à 20 000 dossiers visités')
                break
            dirs[:] = [d for d in dirs
                       if not d.startswith('.')
                       and not (Path(current) / d).is_symlink()
                       and d not in {'node_modules', '__pycache__'}]
            if Path(current).name == 'FIKA_CNC_PORTABLE':
                kits.append(Path(current))
                dirs[:] = []
    for kit in sorted(set(kits)):
        add('Kit extrait', kit)
        try:
            relative = kit.relative_to(home).as_posix()
        except ValueError:
            relative = kit.name
        # Profils, contexte, profils adaptatifs : petits fichiers utiles.
        patterns = ('fika_pcb_production/cnc/*/WORKFLOW_CONTEXT.json',
                    'fika_pcb_production/cnc/*/*/02_FACE_A_FCU/PROFIL_GRAVURE_ADAPTATIVE.json',
                    'fika_pcb_production/cnc/*/*/04_FACE_B_BCU/PROFIL_GRAVURE_ADAPTATIVE.json',
                    'fika_pcb_production/cnc/*/PROFILS_AUTOLEVEL/*.json')
        for pattern in patterns:
            for path in sorted(kit.glob(pattern))[:40]:
                if path.is_file() and not path.is_symlink():
                    transfer(z, path, f'documents/{relative}/{path.relative_to(kit).as_posix()}', 512 * 1024)
        gravures = [d for d in kit.rglob('GRAVURE_ADAPTATIVE') if d.is_dir() and not d.is_symlink()]
        add('  Dossiers GRAVURE_ADAPTATIVE', len(gravures))
        for gravure in sorted(gravures):
            add('   ', gravure.relative_to(kit))
            reports = sorted(gravure.rglob('*_REPORT.json'))[-2:]
            for report in reports:
                describe_report(report)
            count = 0
            for path in sorted(gravure.rglob('*')):
                if not path.is_file() or path.is_symlink():
                    continue
                if path.suffix.lower() in ('.json', '.xyz', '.gcode', '.log'):
                    transfer(z, path, f'documents/{relative}/{path.relative_to(kit).as_posix()}', 16 * MiB)
                    count += 1
                    if count >= 60:
                        add('  Collecte GRAVURE limitée à 60 fichiers', gravure)
                        break
        palpages = [d for d in kit.rglob('PALPAGES') if d.is_dir() and not d.is_symlink()]
        add('  Dossiers PALPAGES', len(palpages))
        n = 0
        for folder in sorted(palpages):
            for path in sorted(folder.rglob('*.xyz')):
                if path.is_file() and not path.is_symlink() and n < 60:
                    transfer(z, path, f'documents/{relative}/{path.relative_to(kit).as_posix()}', 16 * MiB)
                    n += 1
    if not kits:
        add('Aucun kit FIKA_CNC_PORTABLE trouvé dans Documents, Bureau, Desktop ou Téléchargements.')
    add('Budget ZIP restant', budget['left'], 'octets')

def collect_preprocessed(z):
    add('\n## Fichiers prétraités dont UGS a lancé l’envoi')
    if not prepared_paths:
        add('Aucun chemin temporaire UGS trouvé dans les journaux consultés.')
    for path in prepared_paths:
        try:
            if path.parent.is_symlink() or path.resolve(strict=True) != path:
                add('Chemin temporaire ignoré, lien ou redirection', path)
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                    add('Fichier temporaire ignoré, type ou propriétaire inattendu', path)
                    continue
                limit = 8 * MiB
                if info.st_size > limit:
                    add('Fichier temporaire omis, limite de 8 Mio', path)
                    continue
                payload = stream.read(limit + 1)
                if len(payload) != info.st_size or os.fstat(stream.fileno()).st_mtime_ns != info.st_mtime_ns:
                    add('Fichier temporaire modifié durant la lecture', path)
                    continue
            name = f'ugs/pretraites/{path.parent.name}/{path.name}'
            z.writestr(name, payload)
            add('Prétraité récupéré', name, '· SHA-256', hashlib.sha256(payload).hexdigest())
            plunge = first_plunge(payload)
            if plunge is None:
                add('  Première plongée absolue en millimètres : non déterminée.')
            else:
                line, x, y, depth = plunge
                add(f'  Première plongée ligne {line} · X{x:.5f} Y{y:.5f} Z{depth:.5f}')
                if abs(x - 32.57515) <= 0.0005 and abs(y + 13.16245) <= 0.0005:
                    add(f'  Écart au Z FIKA attendu −0,27640 mm : {depth + 0.2764:+.5f} mm')
        except FileNotFoundError:
            add('Fichier temporaire absent', path)
        except (OSError, RuntimeError) as error:
            add('Lecture temporaire impossible', path, error)
    add('Un fichier prétraité montre la consigne préparée par UGS. La transmission et la position physique demandent leurs propres traces.')

budget = {'left': 160 * MiB, 'files': 0}

def transfer(z, path, name, limit, *, tail=False, trace=False, check_zip=False):
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return
        if budget['left'] <= 0:
            add('Budget ZIP atteint, fichier omis', path)
            return
        with path.open('rb') as source:
            before = os.fstat(source.fileno())
            size = before.st_size
            if size > limit and not tail:
                add('Fichier omis, taille au-delà de la limite', path)
                return
            if not tail and size > budget['left']:
                add('Fichier omis, budget ZIP insuffisant', path)
                return
            if check_zip:
                with zipfile.ZipFile(source) as archive:
                    entries = archive.infolist()
                    if len(entries) > 2000 or sum(i.file_size for i in entries) > 128 * MiB:
                        add('Retour omis, contenu au-delà de la limite', path)
                        return
                    bad = archive.testzip()
                    if bad is not None:
                        add('Retour omis, échec CRC', path, bad)
                        return
                source.seek(0)
            start = max(0, size - limit)
            if start:
                source.seek(start)
                source.readline(min(limit, 65536))
            remaining = size - source.tell()
            digest = hashlib.sha256()
            with z.open(name, 'w') as dest:
                while remaining > 0:
                    block = source.readline(min(remaining, 65536)) if trace else source.read(min(remaining, MiB))
                    if not block:
                        break
                    dest.write(block)
                    digest.update(block)
                    budget['left'] -= len(block)
                    budget['files'] += 1
                    remaining -= len(block)
                    if trace:
                        trace_summary(name, block)
                        if name.startswith("ugs/messages.log"):
                            remember_preprocessed(block)
            after = os.fstat(source.fileno())
            if remaining or before.st_mtime_ns != after.st_mtime_ns:
                add('Source modifiée pendant la collecte, instantané à confirmer', name)
            add('Collecté', name, '· SHA-256', digest.hexdigest(),
                '· derniers octets seulement' if start else '')
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        add('Collecte incomplète', path, error)

add('\n## Pièces jointes et traces CNC')
with partial.open('xb') as staging:
    try:
        with zipfile.ZipFile(staging, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            returns = sorted((data / 'retours').glob('UndA_*.zip'), key=mtime_of, reverse=True)
            # Le nom commence par l’identifiant chronologique de session, pas la date de copie.
            for archive in returns[:30]:
                transfer(z, archive, f'retours/{archive.name}', 32 * MiB, check_zip=True)
            if not returns:
                add('Aucun ZIP de retour UndA trouvé.')
            for session in sessions[:20]:
                folder = session.parent
                for name in ('session.json', 'etat.json', 'palpage-source.json',
                             'publication.json', 'session-result.json', 'suivi.log'):
                    path = folder / name
                    if path.is_file():
                        transfer(z, path, f'sessions/{folder.name}/{name}', 4 * MiB,
                                 tail=name.endswith('.log'), trace=name.endswith('.log'))
                for path in sorted(folder.glob('ugs-*.json'))[:24]:
                    transfer(z, path, f'sessions/{folder.name}/{path.name}', 256 * 1024)
                for path in sorted(folder.glob('palpage-controle-*.json'))[-10:]:
                    transfer(z, path, f'sessions/{folder.name}/{path.name}', 1 * MiB)
                for path in sorted(folder.glob('palpage-incomplet-*.json'))[-10:]:
                    transfer(z, path, f'sessions/{folder.name}/{path.name}', 1 * MiB)
                for base_name in ('mesures', 'mesures-locales'):
                    for path in sorted((folder / base_name).rglob('*'))[:200] if (folder / base_name).is_dir() else []:
                        if path.is_file() and not path.is_symlink():
                            transfer(z, path, f'sessions/{folder.name}/{base_name}/{path.relative_to(folder / base_name)}', 16 * MiB)
                for gravure in sorted(folder.rglob('GRAVURE_ADAPTATIVE')):
                    if not gravure.is_dir() or gravure.is_symlink():
                        continue
                    for path in sorted(gravure.rglob('*'))[:200]:
                        if path.is_file() and not path.is_symlink():
                            transfer(z, path, f'sessions/{folder.name}/{path.relative_to(folder)}', 16 * MiB)
            logs = [p for p in (home / '.ugsplatform/var/log').glob('messages.log*')
                    if re.fullmatch(r'messages\.log(?:\.\d+)?', p.name) and not p.is_symlink()]
            for log in sorted(logs, key=lambda p: int(p.suffix[1:]) if p.suffix[1:].isdigit() else 0)[:8]:
                transfer(z, log, f'ugs/{log.name}', 16 * MiB, tail=True, trace=True)
                scan_log(log)
            console = args.console.expanduser() if args.console else base / 'console-ugs.txt'
            if console.is_file():
                transfer(z, console, 'ugs/console-ugs.txt', 32 * MiB, tail=True, trace=True)
            else:
                add('Console UGS non fournie. Utiliser --console CHEMIN si les journaux ne contiennent pas les envois.')
            previous = next(iter(sorted(base.glob('traces-cnc-*.zip'), reverse=True)), None)
            if previous is not None and previous.is_file() and not previous.is_symlink():
                try:
                    with zipfile.ZipFile(previous) as older:
                        for member in older.infolist():
                            if (re.fullmatch(r'ugs/messages\.log(?:\.\d+)?', member.filename)
                                    and member.file_size <= 16 * MiB):
                                with older.open(member) as stream:
                                    for raw in stream:
                                        remember_preprocessed(raw)
                except (OSError, RuntimeError, zipfile.BadZipFile) as error:
                    add('Journaux du précédent ZIP illisibles', previous.name, error)
            collect_preprocessed(z)
            collect_workflows(z)
            add('Lignes XYZ avec marqueur sortant', counts['tx_xyz'],
                '· états et réponses du contrôleur', counts['controller'])
            add('Blocs sortants candidats à X32,5752 Y−13,1624', counts['first_point'])
            for sample in trace_samples:
                add(' ', sample)
            if not counts['first_point']:
                add('Z transmis à ce point : NON VÉRIFIÉ. Une coordonnée modale peut être répartie sur plusieurs lignes.')
            add('Les extraits peuvent recouper le même événement. Un marqueur sortant ne prouve ni réception ni position physique.')
            z.writestr('INDEX.txt', '\n'.join(lines) + '\n')
        staging.flush()
        os.fsync(staging.fileno())
        partial.replace(bundle)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
add('Archive de collecte', bundle.name, '· SHA-256', sha(bundle))

add('\n## Workflow et clé')
for root in dict.fromkeys(roots):
    add('Racine', root)
    inventory(root)

add('\n## Note de lecture')
add('Diagnostic en lecture seule : aucun palpage, aucune coupe, aucune modification du profil UGS.')
add('Si UGS Apply to G-code est True, ne pas charger un fichier déjà compensé (*_CONTROLE_OPERATEUR.gcode) sans avoir effacé la carte de hauteur et désactivé Apply.')

output = target / now.strftime('diagnostic-palpage-%Y%m%d-%H%M%S-%f.txt')
with output.open('x', encoding='utf-8') as stream:
    stream.write('\n'.join(lines) + '\n')
print(f'Rapport écrit sur la clé : {output}')
print(f'Archive écrite sur la clé : {bundle}')
PY2

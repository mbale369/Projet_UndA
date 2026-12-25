#!/bin/sh
# Diagnostic de gravure : lecture seule. Lance d'abord l'ancien diagnostic, inchangé.
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "${1:-}" != --seul ] && [ -f "$base/diagnostic-palpage-complet.sh" ]; then
  echo "1/2 Diagnostic de palpage habituel…"
  sh "$base/diagnostic-palpage-complet.sh" || echo "Ancien diagnostic incomplet, la suite continue."
fi
echo "2/2 Diagnostic de gravure…"
exec /usr/bin/python3 -I -B - "$base" <<'PY'
import hashlib, json, os, re, stat, sys, zipfile
from datetime import datetime
from pathlib import Path

BASE, HOME, MIB = Path(sys.argv[1]), Path.home(), 1024*1024
DATA = HOME/'.local/share/unda'
TMP = Path(os.environ.get('UNDA_TEST_TMP', '/tmp'))
SETTINGS = ('applyToGcode', 'touchPlateThickness', 'autoLevelProbeZeroHeight', 'autoLevelProbeOffset',
            'stepResolution', 'minX', 'maxX', 'minY', 'maxY', 'minZ', 'maxZ', 'zSurface', 'zRetract',
            'probeSpeed', 'probeScanFeedRate')
lines, left, stored = [], [220*MIB], set()

def say(text, screen=False):
    lines.append(text)
    if screen:
        print(text)

def payload(path, limit=24*MIB, tail=False):
    """Regular file of this account only. Never follows a link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise OSError('type ou propriétaire inattendu')
        if info.st_size > limit:
            if not tail:
                raise OSError('fichier trop grand')
            stream.seek(info.st_size-limit)
        return stream.read(limit)

def store(z, path, name, **options):
    if name in stored:
        return None
    try:
        data = payload(path, **options)
        if len(data) > left[0]:
            say(f'Omis, limite totale atteinte : {name}')
            return None
        z.writestr(name, data)
        left[0] -= len(data)
        stored.add(name)
        return data
    except OSError as error:
        say(f'Illisible : {name} · {error}')
        return None

def age(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0

def when(path):
    return datetime.fromtimestamp(age(path)).strftime('%d/%m %H:%M')

def cuts(data):
    """Absolute XY to Z of each low move."""
    position, result = {}, {}
    for raw in data.decode('ascii', 'replace').splitlines():
        words = re.findall(r'([XYZ])\s*([+-]?(?:\d+\.?\d*|\.\d+))', re.sub(r'\([^)]*\)|;.*', '', raw).upper())
        for axis, value in words:
            position[axis] = float(value)
        if words and len(position) == 3 and position['Z'] < 1:
            result.setdefault((round(position['X'], 3), round(position['Y'], 3)), position['Z'])
    return result

def corrected():
    roots = [DATA/'sessions', HOME/'Documents', HOME/'Bureau', HOME/'Desktop', HOME/'Téléchargements', HOME/'Downloads']
    found, visited = {}, 0
    for root in roots:
        for current, folders, files in os.walk(root):
            visited += 1
            if visited > 30000:
                say('Recherche limitée à 30 000 dossiers.')
                return found
            folders[:] = [f for f in folders if not f.startswith('.')]
            for name in files:
                if name.endswith(('_CONTROLE_OPERATEUR.gcode', '_PAUSES_UNDA.gcode')):
                    found.setdefault(name, Path(current)/name)
    return found

def verdict(sent, source):
    a, b = cuts(sent), cuts(source)
    gaps = [a[p]-b[p] for p in a.keys() & b.keys()]
    if len(gaps) < 50:
        return 'COMPARAISON IMPOSSIBLE, trop peu de points communs'
    low, high, mean = min(gaps), max(gaps), sum(gaps)/len(gaps)
    detail = f'{len(gaps)} points, écart Z de {low:+.3f} à {high:+.3f} mm, moyenne {mean:+.3f}'
    if max(abs(low), abs(high)) <= .002:
        return 'UNE SEULE CORRECTION, envoi identique au fichier · '+detail
    return 'Z MODIFIÉ PAR UGS, double correction probable · '+detail

def collect(z):
    say('## Réglages UGS')
    for path in [HOME/'.ugs/UniversalGcodeSender.json']:
        try:
            config = json.loads(payload(path))
        except (OSError, ValueError):
            continue
        profile = config.get('autoLevelSettings') or {}
        chosen = {k: (profile if k in profile else config).get(k) for k in SETTINGS}
        z.writestr(f'ugs/autolevel-{len(stored)}.json', json.dumps(chosen, indent=1))
        stored.add(str(path))
        say(f"Apply to G-code : {chosen['applyToGcode']} · épaisseur sonde : {chosen['touchPlateThickness']}", True)
    say('\n## Sessions UndA')
    sessions = sorted((DATA/'sessions').glob('*/session.json'), key=lambda p: max([age(p.parent)]+[age(q) for q in p.parent.glob('*')]), reverse=True)[:10]
    for path in sessions:
        folder = path.parent
        try:
            info = json.loads(payload(path))
        except (OSError, ValueError):
            info = {}
        say(f"{folder.name} · {when(folder)} · {info.get('title')} · {info.get('board')} · face {info.get('face')}")
        wanted = [p for p in folder.iterdir() if p.suffix in ('.json', '.log')]
        for sub in [folder/'mesures', *folder.rglob('GRAVURE_ADAPTATIVE')]:
            wanted += [p for p in sub.rglob('*') if p.suffix in ('.json', '.xyz', '.gcode', '.log')]
        for item in sorted(set(wanted)):
            store(z, item, f'sessions/{folder.name}/{item.relative_to(folder)}')
    say('\n## Fichiers réellement préparés pour l’envoi par UGS')
    sources = corrected()
    sent = []
    for folder in TMP.iterdir():
        if folder.name.isdigit() and folder.is_dir() and not folder.is_symlink():
            try:
                sent += [p for p in folder.iterdir() if '_ugs_' in p.name]
            except OSError:
                pass
    sent.sort(key=age, reverse=True)
    copper = [p for p in sent if 'CONTROLE_OPERATEUR' in p.name or 'PAUSES_UNDA' in p.name or 'RAW' in p.name]
    if not copper:
        say('AUCUN fichier de gravure envoyé trouvé. Le PC a peut-être été redémarré.', True)
    for path in copper[:12]:
        name = path.name.split('_ugs_')[0]
        data = store(z, path, f'envoyes/{path.parent.name}/{path.name}')
        if data is None:
            continue
        face = '?'
        origin = sources.get(name)
        if origin:
            face = 'B' if 'FACE_B' in str(origin) else 'A' if 'FACE_A' in str(origin) else '?'
            source = store(z, origin, f'corriges/{name}') or payload(origin)
            report = origin.with_name(name.replace('_CONTROLE_OPERATEUR.gcode', '_REPORT.json'))
            if report.is_file():
                store(z, report, f'corriges/{report.name}')
            result = verdict(data, source)
        else:
            result = 'FICHIER BRUT, sans correction FIKA' if 'RAW' in name else 'fichier corrigé d’origine introuvable'
        say(f'{when(path)} · face {face} · {name[:14]}… · {result}', True)
    for path in sent:
        say(f'  {when(path)} {path}')
    say('\n## Journaux UGS')
    for log in sorted((HOME/'.ugsplatform/var/log').glob('messages.log*')):
        if store(z, log, f'ugs/{log.name}', limit=16*MIB, tail=True) is not None:
            say(log.name)
    if (BASE/'console-ugs.txt').is_file():
        store(z, BASE/'console-ugs.txt', 'ugs/console-ugs.txt', limit=32*MIB, tail=True)

stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
target = BASE/f'gravure-{stamp}.zip'
part = target.with_suffix('.part')
try:
    with part.open('xb') as raw:
        with zipfile.ZipFile(raw, 'w', zipfile.ZIP_DEFLATED) as z:
            try:
                collect(z)
            except Exception as error:  # Keep what was already collected.
                say(f'Collecte interrompue : {type(error).__name__} {error}', True)
            z.writestr('RAPPORT.txt', '\n'.join(lines)+'\n')
        raw.flush()
        os.fsync(raw.fileno())
    with zipfile.ZipFile(part) as z:
        if z.testzip() is not None:
            raise OSError('relecture incorrecte')
    part.replace(target)
except BaseException:
    part.unlink(missing_ok=True)
    raise
(BASE/f'gravure-{stamp}.txt').write_text('\n'.join(lines)+'\n', encoding='utf-8')
print(f'\nTERMINÉ. Copie vérifiée : {target.name} ({target.stat().st_size/1e6:.1f} Mo). Éjecter la clé avant de la retirer.')
PY

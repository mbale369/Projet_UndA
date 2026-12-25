"""Diagnostic à emporter : lecture seule, un ZIP vérifié sur la clé USB.

Aucune commande machine, aucun port ouvert, aucun réglage UGS modifié.
Remplace, pour l'opérateur, les scripts historiques de tools/diagnostics/.
"""
import json
import os
import platform
import re
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from . import __version__, core, kits, ports, power, preferences

FOLDER = 'UndA-diagnostic'
SESSIONS = 20
BUDGET = 160*core.M
LOG_TAIL = 8*core.M
UGS_TEMP = Path('/tmp')     # UGS y garde, jusqu'au redémarrage, le fichier vraiment envoyé
SENT = 6
EVENTS = re.compile(r'G10 L20|G92|Sending gcode file|Setting gcode file|Pause/Resume|Move to start position'
                    r'|Connecting to|Applying settings|(?i:alarm|disconnect|soft.?reset)')
UGS_KEYS = ('applyToGcode', 'touchPlateThickness', 'autoLevelProbeZeroHeight', 'stepResolution',
            'minX', 'maxX', 'minY', 'maxY', 'minZ', 'maxZ', 'zSurface', 'zRetract',
            'probeSpeed', 'probeScanFeedRate')


@dataclass(frozen=True)
class Stick:
    path: Path
    name: str
    free: int
    usb: bool


def sticks(mounts=Path('/proc/self/mounts'), blocks=Path('/sys/class/block'), roots=None):
    """Writable media mounted by the desktop, removable USB sticks first."""
    user = Path.home().name
    roots = roots or [Path('/run/media')/user, Path('/media')/user, Path('/media')]
    found = {}
    for line in mounts.read_text().splitlines():
        device, target, _, options = line.split()[:4]
        path = Path(re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), target)
                    .encode('latin-1', 'replace').decode('utf8', 'replace'))
        if path.parent not in roots or 'ro' in options.split(',') or not os.access(path, os.W_OK):
            continue
        try:
            block = (blocks/Path(device).name).resolve()
            removable = next((p/'removable' for p in (block, block.parent) if (p/'removable').is_file()), None)
            usb = bool(removable) and removable.read_text().strip() == '1'
            info = os.statvfs(path)
        except OSError:
            continue
        found[path] = Stick(path, path.name, info.f_bavail*info.f_frsize, usb)
    return sorted(found.values(), key=lambda s: (not s.usb, s.name))


def short(text):
    """The report travels: do not expose the account name."""
    return str(text).replace(str(Path.home()), '~')


class Collector:
    def __init__(self, archive):
        self.zip, self.left, self.count, self.skipped = archive, BUDGET, 0, []

    def add(self, path, name, tail=0):
        """Copy one plain file. A missing or busy file never stops the diagnostic."""
        try:
            if path.is_symlink() or not path.is_file():
                return
            size = path.stat().st_size
            start = max(0, size-tail) if tail else 0
            private = path.suffix in ('.json', '.log') or tail
            if size-start > (min(self.left, 16*core.M) if private else self.left):
                self.skipped.append(name+' · budget de taille atteint')
                return
            source = path.open('rb')
        except OSError as error:
            self.skipped.append(f'{name} · {error.strerror}')
            return
        with source:
            source.seek(start)
            if private:
                # Text only: these files hold paths, so the account name.
                try:
                    data = source.read(size-start)
                except OSError as error:
                    self.skipped.append(f'{name} · {error.strerror}')
                    return
                self.zip.writestr(name, data.replace(str(Path.home()).encode(), b'~'),
                                  zipfile.ZIP_DEFLATED, 3)
                self.left -= len(data)
                self.count += 1
                return
            remaining = size-start
            # A write error belongs to the stick and goes up to export().
            with self.zip.open(name, 'w') as target:
                while remaining > 0:
                    try:
                        block = source.read(min(core.M, remaining))
                    except OSError as error:
                        self.skipped.append(f'{name} · {error.strerror}')
                        break
                    if not block:
                        break
                    target.write(block)
                    remaining -= len(block)
            self.left -= size-start-remaining
            self.count += 1


def activity(folder):
    stamps = [0]
    for path in (folder, folder/'etat.json', folder/'session.json'):
        try:
            stamps.append(path.stat().st_mtime)
        except OSError:
            pass
    return max(stamps)


def document(path):
    try:
        value = core.read(path)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def machine():
    """Facts about this computer and the UGS profile. Nothing is opened for writing."""
    from . import bridge
    supply, device = power.inspect(), ports.inspect('auto')
    lines = [f'UndA {__version__} · moteur de correction FIKA '
             + ('présent' if core.identity is not None else 'absent'),
             f'Extension Pause/Play : {core.digest(core.ROOT/"unda/unda-link.jar")[:16]}'
             if (core.ROOT/'unda/unda-link.jar').is_file() else 'Extension Pause/Play : absente',
             f'Système {platform.system()} {platform.release()} · Python {platform.python_version()}',
             f'Horloge de ce PC : {datetime.now().astimezone():%d/%m/%Y %H:%M:%S %z}',
             f'Batterie {supply.percent} % · {supply.state} · secteur {supply.ac}',
             f'Port USB de la CNC : {device.path or "aucun"} · {device.state}']
    try:
        lines.append('UGS : '+short(bridge.launcher()))
    except (OSError, ValueError) as error:
        lines.append(f'UGS : {error}')
    lines.append(f'UGS ouvert : {"non" if bridge.closed() else "oui"}')
    profile = document(bridge.CONFIG).get('autoLevelSettings')
    if isinstance(profile, dict):
        lines += [f'  {key} = {profile[key]}' for key in UGS_KEYS if key in profile]
        if profile.get('applyToGcode') is True:
            lines.append('  ⚠ Apply est actif : ne pas ouvrir un fichier déjà corrigé.')
    else:
        lines.append('  Profil de palpage UGS introuvable.')
    return lines


def summary(folder):
    info, state = document(folder/'session.json'), document(folder/'etat.json')
    lot = kits.BY_PIN.get(info.get('pin'))
    controls = sorted(folder.glob('palpage-controle-*.json'), key=lambda p: p.stat().st_mtime)
    lines = [f'{folder.name} · {info.get("board", "?")} · face {str(info.get("face", "?")).upper()}'
             + (f' · {lot.label}' if lot else ''),
             f'  {"✓" if state.get("ok") else "✕"} {state.get("phase", "Interrompue")}',
             f'  Relevés contrôlés {len(controls)} · incomplets '
             f'{len(list(folder.glob("palpage-incomplet-*.json")))} · dernière activité '
             f'{datetime.fromtimestamp(activity(folder)):%d/%m/%Y %H:%M}']
    if controls:
        last = document(controls[-1])
        for node in last.get('suspects', [])[:6]:
            lines.append(f'  Point suspect X{node["x"]:g} Y{node["y"]:g} · écart {node["ecart_mm"]:+.3f} mm')
    for name in ('FAULT', 'LOST'):
        record = document(folder/f'ugs-{name}.json')
        if record:
            lines.append(f'  Pilotage {name} · {record.get("state", "")}')
    return lines


def relief(folder):
    """Programmed depth near the clamps, in between and on top of the bow."""
    reports = [p for p in folder.rglob('*_REPORT.json') if 'GRAVURE_ADAPTATIVE' in p.parts and not p.is_symlink()]
    if not reports:
        return []
    data = document(max(reports, key=lambda p: p.stat().st_mtime))
    nodes = sorted(data.get('nodes') or [], key=lambda n: n['smoothed_relief_mm'])
    if len(nodes) < 9:
        return []
    third = len(nodes)//3
    groups = nodes[:third], nodes[third:-third], nodes[-third:]
    depth = [sum(n['programmed_depth_mm'] for n in g)/len(g) for g in groups]
    return [f'  Formule {data.get("formula_revision", "?")} · bombé {nodes[-1]["smoothed_relief_mm"]:.2f} mm'
            ' · profondeur demandée : zones basses {:.2f}, milieu {:.2f}, sommet {:.2f} mm'.format(*depth)]


def track(path):
    """Successive X Y Z positions of a G-code file, repeated positions merged."""
    at, points = {}, []
    with path.open(encoding='utf8', errors='replace') as stream:
        # Bounded lines: a damaged file must not freeze the diagnostic.
        while line := stream.readline(1024):
            words = re.findall(r'([XYZ])\s*(-?\d*\.?\d+)', re.sub(r'\([^)]*\)|;.*', '', line))
            if words:
                at.update((axis, float(value)) for axis, value in words)
                point = at.get('X'), at.get('Y'), at.get('Z')
                if not points or points[-1] != point:
                    points.append(point)
    return points


def same_cut(sent, corrected):
    """Did UGS send exactly the corrected file? Answers in one sentence."""
    a, b = track(sent), track(corrected)
    if len(a) != len(b) or any(None in p+q or abs(p[0]-q[0]) > .002 or abs(p[1]-q[1]) > .002
                               for p, q in zip(a, b) if p != q):
        return 'parcours différent du fichier corrigé, à analyser'
    gap = max((abs(p[2]-q[2]) for p, q in zip(a, b) if p != q), default=0.)
    return ('identique au fichier corrigé, une seule correction' if gap <= .002
            else f'⚠ hauteur changée par UGS, jusqu’à {gap:.3f} mm')


def sent_files():
    """Files UGS prepared for the machine, newest first. Only this account's plain files."""
    found = []
    try:
        folders = [p for p in UGS_TEMP.iterdir() if p.name.isdigit() and not p.is_symlink()]
    except OSError:
        return []
    for folder in folders:
        try:
            if folder.stat().st_uid == os.getuid():
                found += [(p.stat().st_mtime, p) for p in folder.iterdir()
                          if '_ugs_' in p.name and p.is_file() and not p.is_symlink()
                          and p.stat().st_size <= 32*core.M]
        except OSError:
            continue
    return [p for _, p in sorted(found, reverse=True) if 'MONTER_Z10' not in p.name][:SENT]


def timeline(log):
    """Zero, probing, sending and pause orders, in order. UGS writes no clock time."""
    try:
        with log.open('rb') as stream:
            stream.seek(max(0, log.stat().st_size-LOG_TAIL))
            lines = stream.read().decode('utf8', 'replace').splitlines()
    except OSError:
        return []
    kept = [re.sub(r'/\S*/', '', line.split(']: ', 1)[-1])[:160] for line in lines
            if line.startswith(('INFO', 'WARNING', 'SEVERE')) and EVENTS.search(line)]
    return ['  '+line for line in kept[-60:]]


def write(archive, notify, cancelled, observation=None):
    from . import bridge, checkpoints
    collector = Collector(archive)
    base = core.DATA/'sessions'
    folders = sorted((p.parent for p in base.glob('*/session.json')), key=activity, reverse=True)
    report = ['DIAGNOSTIC UndA', '', 'Lecture seule : aucune commande machine, aucun réglage modifié.', '']
    report.append('== Ordinateur et UGS')
    try:
        report += machine()
    except Exception as error:
        report.append(f'Lecture impossible : {error}')
    if observation:
        archive.writestr('observation.json', json.dumps(observation, ensure_ascii=False, indent=2))
        report += ['', '== Résultat vu par l’opérateur', observation.get('rendu', ''), observation.get('note', '')]
    report += ['', f'== Sessions ({min(len(folders), SESSIONS)} sur {len(folders)}, la plus récente en premier)']
    for number, folder in enumerate(folders[:SESSIONS], 1):
        core.require(not cancelled(), 'Diagnostic annulé')
        notify(f'Diagnostic · session {number} / {min(len(folders), SESSIONS)}')
        try:
            report += summary(folder)+relief(folder)
        except Exception as error:
            report.append(f'{folder.name} · résumé impossible : {error}')
        for path in sorted(folder.rglob('*')):
            inner = path.relative_to(folder)
            if (path.suffix in ('.json', '.xyz', '.log') or path.name.endswith('_CONTROLE_OPERATEUR.gcode')) and (
                    len(inner.parts) == 1 or inner.parts[0] in ('mesures', 'mesures-locales')
                    or 'GRAVURE_ADAPTATIVE' in inner.parts):
                collector.add(path, f'sessions/{folder.name}/{inner.as_posix()}')
        copper = checkpoints.corrected(folder)
        if copper is not None and not copper.is_relative_to(folder):
            for path in sorted(copper.parent.iterdir()):
                if path.suffix in ('.json', '.xyz', '.gcode'):
                    collector.add(path, f'publie/{folder.name}/{path.name}')
    notify('Diagnostic · fichiers envoyés par UGS')
    report += ['', '== Fichiers préparés par UGS pour la machine']
    known = {}
    for path in base.rglob('*_CONTROLE_OPERATEUR*.gcode'):
        known[path.name] = path
    for folder in folders[:SESSIONS]:
        copper = checkpoints.corrected(folder)
        if copper is not None:
            known.setdefault(copper.name, copper)
    sent = sent_files()
    for path in sent:
        core.require(not cancelled(), 'Diagnostic annulé')
        name = path.name.split('_ugs_')[0]
        try:
            verdict = same_cut(path, known[name]) if name in known else 'aucun fichier corrigé du même nom'
        except (OSError, ValueError) as error:
            verdict = f'comparaison impossible : {error}'
        report.append(f'{name}\n  {verdict}')
        collector.add(path, f'envoyes/{path.parent.name}/{path.name}')
    if not sent:
        report.append('Aucun : UGS les efface au redémarrage du PC. Faire le diagnostic avant d’éteindre.')
    report += ['', '== Dernières actions dans UGS'] + (timeline(bridge.LOG) or ['Journal UGS absent.'])
    notify('Diagnostic · journaux UGS')
    for path in [bridge.LOG, *(bridge.LOG.with_name(f'{bridge.LOG.name}.{n}') for n in (1, 2))]:
        collector.add(path, f'ugs/{path.name}', tail=LOG_TAIL)
    archive.writestr('reglages-unda.json', short(json.dumps(preferences.current, ensure_ascii=False, indent=2)))
    report += ['', f'== Contenu : {collector.count} fichiers']
    report += ['Non copié : '+text for text in collector.skipped[:50]]
    archive.writestr('RAPPORT.txt', short('\n'.join(report))+'\n')


def settle(path):
    """Force the bytes out, then read them back from the medium."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def collect(destination, notify=lambda text: None, cancelled=lambda: False, observation=None):
    """Create one new verified ZIP in destination. Existing files are never touched."""
    folder = Path(destination)/FOLDER
    core.require(not folder.is_symlink(), 'Dossier de diagnostic invalide sur la clé.')
    folder.mkdir(exist_ok=True)
    name = f'{FOLDER}-{time.strftime("%Y%m%d-%H%M%S")}-{uuid4().hex[:6]}.zip'
    part, target = folder/(name+'.part'), folder/name
    try:
        with part.open('xb') as stream:
            with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
                write(archive, notify, cancelled, observation)
            stream.flush()
            os.fsync(stream.fileno())
        notify('Diagnostic · vérification de la copie')
        settle(part)
        with zipfile.ZipFile(part) as archive:
            core.require(archive.testzip() is None, 'Copie illisible sur la clé')
        part.rename(target)
        fd = os.open(folder, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except BaseException:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return target


def export(destination, notify=lambda text: None, cancelled=lambda: False, observation=None):
    """(file, True) where asked, or (file, False) in the UndA folder when that failed."""
    if destination is not None:
        try:
            return collect(destination, notify, cancelled, observation), True
        except (OSError, zipfile.BadZipFile):
            notify('Clé pleine, retirée ou protégée · copie sur ce PC')
    core.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    return collect(core.DATA, notify, cancelled, observation), False

"""Standalone Linux UGS protocol. No controller or serial connection."""
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple
import fcntl
import math
import os
import re
import stat
import uuid

GCODE_RE = re.compile(r'INFO \[com\.willwinder\.universalgcodesender\.model\.GUIBackend\]: Setting gcode file\. (.+)$')
FINISH_MARKER = 'INFO [SurfaceScanner]: Move to start height'
RECORD = re.compile(r'INFO \[SurfaceScanner\]: Record \(([^,]+), ([^,]+), ([^)]+)\)')


class Point(NamedTuple):
    x: float
    y: float
    z: float


def parse_point(line):
    found = RECORD.search(line)
    return Point(*map(float, found.groups())) if found else None


def ugs_process_running():
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if (proc/'comm').read_text().strip() in ('java', 'ugsplatform'):
                cmd = (proc/'cmdline').read_bytes().lower()
                if b'ugsplatform' in cmd or b'universalgcodesender' in cmd:
                    return True
        except OSError:
            continue
    return False


def check_closed(lock):
    if ugs_process_running():
        raise ValueError('UGS est déjà ouvert. Attendre la fin de toute opération, fermer UGS normalement puis réessayer. UndA doit charger le profil avant de démarrer UGS.')
    if os.path.lexists(lock):
        raise ValueError('Verrou UGS détecté dans ~/.ugsplatform/lock. Attendre la fermeture complète. Si le verrou persiste, vérifier les autres sessions. Ne pas supprimer le verrou.')


def check_recoverable_lock(lock):
    """Conservative check based on the original FIKA terminal workflow."""
    if ugs_process_running():
        check_closed(lock)
    try:
        info = lock.lstat()
    except FileNotFoundError:
        return None
    if (lock.parent.is_symlink() or info.st_uid != os.getuid()
            or not (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))):
        check_closed(lock)
    for process in Path('/proc').iterdir():
        if not process.name.isdigit():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            name = (process/'comm').read_text().strip().lower()
        except (FileNotFoundError, ProcessLookupError):
            continue
        if name.startswith('java') or 'ugs' in name:
            raise ValueError('Un processus Java ou UGS est actif. Fermer UGS normalement puis réessayer.')
    return info


def archive_stale_lock(lock):
    before = check_recoverable_lock(lock)
    if before is None:
        return None
    backup = lock.with_name('lock.orphelin_' + uuid.uuid4().hex)
    now = check_recoverable_lock(lock)
    if now is None:
        return None
    if (before.st_dev, before.st_ino, before.st_ctime_ns) != (now.st_dev, now.st_ino, now.st_ctime_ns):
        raise ValueError('Le verrou UGS a changé pendant la vérification. Réessayer.')
    lock.rename(backup)
    return backup


@contextmanager
def log_guard(log):
    # Same lock as the original operator menu, including across installed versions.
    fd = os.open(log.parent/'fika_autolevel_watch.lock',
                 os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Journal déjà surveillé.') from exc
        yield
    finally:
        os.close(fd)


def backup_config(path):
    folder = path.parent/'backups/UndA'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest = folder/(uuid.uuid4().hex+'.json')
    with dest.open('xb') as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(path.read_bytes())
        stream.flush()
        os.fsync(stream.fileno())
    return dest


def validate_profile(profile, path):
    fields = set('autoLevelProbeZeroHeight autoLevelArcSliceLength probeScanFeedRate probeSpeed stepResolution minX maxX minY maxY minZ maxZ zSurface zRetract'.split())
    s = profile['autoLevelSettings']
    if profile['schema_version'] != 1 or set(s) != fields | {'autoLevelProbeOffset','applyToGcode'}:
        raise ValueError('Schéma AutoLevel UGS incompatible')
    if not all(type(s[k]) in (int,float) and math.isfinite(s[k]) for k in fields):
        raise ValueError('Mesure hors limites')
    offsets = s['autoLevelProbeOffset']
    if (set(offsets) != set('xyzabc') | {'units'} or offsets['units']!='MM'
            or any(offsets[a]!=0 for a in 'xyz') or any(offsets[a] is not None for a in 'abc')
            or s['autoLevelProbeZeroHeight']!=0 or s['applyToGcode'] is not True
            or not s['minZ']<s['zSurface']<s['maxZ'] or s['zRetract']!=1
            or any(s['min'+a]>=s['max'+a] for a in 'XY')
            or min(s[k] for k in ('stepResolution','probeSpeed','probeScanFeedRate','autoLevelArcSliceLength'))<=0):
        raise ValueError('Réglages de sonde incompatibles')
    for side in ('face_a','face_b'):
        p = path.parent/profile['gcode_files'][side]
        if not p.is_file() or p.suffix!='.ngc' or 'RAW' not in p.name:
            raise ValueError('Parcours invalide')
    return s

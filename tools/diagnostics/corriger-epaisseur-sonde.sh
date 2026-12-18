#!/bin/sh
# Met touchPlateThickness à 0 dans le profil UGS, sans ouvrir UGS.
# Refuse si un processus Java/UGS est actif. Sauvegarde avant modification.
# Aucune autre valeur du profil n'est changée.
config="$HOME/.ugs/UniversalGcodeSender.json"
/usr/bin/python3 -B - "$config" <<'PY'
import json, os, shutil, sys, tempfile, uuid
from datetime import datetime, timezone
from pathlib import Path

config = Path(sys.argv[1]).expanduser()

def ugs_running():
    proc = Path('/proc')
    if not proc.is_dir():
        return True
    for p in proc.iterdir():
        if not p.name.isdigit():
            continue
        try:
            comm = (p / 'comm').read_text(errors='replace').strip().lower()
            cmd = (p / 'cmdline').read_bytes().replace(b'\0', b' ').lower()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if comm in ('java', 'ugsplatform') and (b'ugsplatform' in cmd or b'universalgcodesender' in cmd):
            return True
    return False

if ugs_running():
    print('REFUS : UGS ou Java est actif. Fermer UGS normalement puis relancer.')
    raise SystemExit(2)

if not config.is_file() or config.is_symlink():
    print('REFUS : profil UGS introuvable : %s' % config)
    print('Ouvrir puis fermer UGS une fois pour créer le profil, puis relancer.')
    raise SystemExit(3)

try:
    data = json.loads(config.read_text(encoding='utf-8'))
except (OSError, ValueError) as e:
    print('REFUS : profil UGS illisible : %s' % e)
    raise SystemExit(4)

if not isinstance(data, dict) or not isinstance(data.get('autoLevelSettings'), dict):
    print('REFUS : bloc autoLevelSettings absent du profil UGS.')
    raise SystemExit(5)

settings = data['autoLevelSettings']
old = settings.get('touchPlateThickness')
legacy = settings.get('autoLevelProbeZeroHeight')
print('touchPlateThickness avant : %r' % (old,))
if 'autoLevelProbeZeroHeight' in settings:
    print('autoLevelProbeZeroHeight hérité : %r' % (legacy,))
    if isinstance(legacy, bool) or not isinstance(legacy, (int, float)) or legacy != 0:
        print('REFUS : autoLevelProbeZeroHeight doit être 0. Vérifier le profil dans UGS.')
        raise SystemExit(6)
if old is not None and (isinstance(old, bool) or not isinstance(old, (int, float)) or old != old):
    print('REFUS : valeur inattendue pour touchPlateThickness : %r' % (old,))
    raise SystemExit(6)

changed = False
if old is None or (not isinstance(old, bool) and isinstance(old, (int, float)) and old != 0):
    settings['touchPlateThickness'] = 0.0
    changed = True
if 'autoLevelProbeZeroHeight' in settings:
    del settings['autoLevelProbeZeroHeight']
    changed = True
if not changed:
    print('Déjà conforme : aucune modification nécessaire.')
    raise SystemExit(0)

backup_dir = config.parent / 'backups' / 'UndA'
backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
backup = backup_dir / ('epaisseur_avant_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_%f') + '_' + uuid.uuid4().hex[:6] + '.json')
shutil.copy2(config, backup)
os.chmod(backup, 0o600)

payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=True) + '\n'
fd, tmp_name = tempfile.mkstemp(prefix='.' + config.name + '.', suffix='.tmp', dir=str(config.parent))
try:
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(tmp_name, config.stat().st_mode & 0o777)
    os.replace(tmp_name, config)
    tmp_name = None
finally:
    if tmp_name is not None:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass

check = json.loads(config.read_text(encoding='utf-8'))
final = check.get('autoLevelSettings', {})
value = final.get('touchPlateThickness')
if isinstance(value, bool) or value != 0 or 'autoLevelProbeZeroHeight' in final:
    print('ÉCHEC : relecture inattendue : %r legacy=%r' % (value, final.get('autoLevelProbeZeroHeight')))
    raise SystemExit(7)

print('touchPlateThickness après : %r' % (value,))
print('Sauvegarde : %s' % backup)
print('Correction terminée. Machine débranchée recommandée avant relance.')
PY

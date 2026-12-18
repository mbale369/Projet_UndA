#!/bin/sh
# Diagnostic UndA — à lancer sur le PC HP (machine débranchée, UndA et UGS fermés).
# Aucun fichier du système n'est modifié. Résultat: unda-diagnostic.txt à côté de ce script.
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out="$base/unda-diagnostic.txt"
tmp="${TMPDIR:-/tmp}/unda-diagnostic.$$.txt"
trap 'rm -f "$tmp"' 0

collect() {
  echo "== date : $(date)"
  echo "== compte : $(id)"
  echo "== lanceur :"
  readlink -f "$HOME/.local/bin/unda" 2>&1
  ls -l "$HOME/.local/bin/unda" 2>&1
  echo "== versions :"
  ls -l "$HOME/.local/lib/unda/" 2>&1
  echo "== modules :"
  for d in "$HOME"/.local/lib/unda/*/; do
    [ -f "$d/unda/bridge.py" ] || continue
    echo "-- $d"
    grep -nE "archive_stale_lock|check_recoverable_lock|check_installation" "$d/unda/bridge.py" "$d/unda/ugs.py" 2>/dev/null
    sha256sum "$d/unda/bridge.py" "$d/unda/ugs.py" "$d/unda/__init__.py" 2>/dev/null
  done
  echo "== menu :"
  cat "$HOME/.local/share/applications/unda.desktop" 2>/dev/null
  echo "== lanceurs qui citent unda :"
  grep -rIl -i unda "$HOME/.local/share/applications" "$HOME/.local/bin" 2>/dev/null
  echo "== fichier qui contient le message :"
  grep -rIl "Le lancement a échoué" "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.config" "$HOME/Bureau" "$HOME/Desktop" 2>/dev/null
  find "$HOME" -maxdepth 3 -type f \( -name '*.sh' -o -name '*.py' -o -name '*.desktop' \) -print 2>/dev/null |
    while IFS= read -r f; do grep -Il "Le lancement a échoué" "$f" 2>/dev/null; done
  echo "== processus Java/UGS du compte :"
  ps -u "$(id -u)" -o pid=,comm= 2>/dev/null | awk 'tolower($2) ~ /java/ || tolower($2) ~ /ugs/ {print}'
  echo "== verrou UGS :"
  ls -ld "$HOME/.ugsplatform" 2>&1
  ls -la "$HOME/.ugsplatform/lock" 2>&1
  readlink "$HOME/.ugsplatform/lock" 2>&1
  stat -c 'type=%F uid=%u taille=%s' "$HOME/.ugsplatform/lock" 2>&1
  active=$(dirname "$(readlink -f "$HOME/.local/bin/unda" 2>/dev/null)" 2>/dev/null)
  [ -d "$active/unda" ] || active="$HOME/.local/lib/unda/1.3.4"
  [ -d "$active/unda" ] || active="$HOME/.local/lib/unda/1.3.3"
  echo "active=$active"
  echo "== réglages AutoLevel UGS (champs utiles seulement) :"
  PYTHONPATH="$active" /usr/bin/python3 -B - <<'PY' 2>&1
import json
from pathlib import Path
p = Path.home()/'.ugs/UniversalGcodeSender.json'
try:
    s = json.loads(p.read_text()).get('autoLevelSettings', {})
    for k in ('touchPlateThickness','autoLevelProbeZeroHeight','applyToGcode','stepResolution',
              'minX','maxX','minY','maxY','minZ','maxZ','zSurface','zRetract',
              'probeSpeed','probeScanFeedRate','autoLevelArcSliceLength'):
        print('%s = %r' % (k, s.get(k)))
except Exception as e:
    print('lecture impossible : %s: %s' % (type(e).__name__, e))
PY
  echo "== correction de l'épaisseur de sonde :"
  sh "$base/corriger-epaisseur-sonde.sh" 2>&1
  echo "== test lecture seule de la préparation (version active) :"
  PYTHONPATH="$active" /usr/bin/python3 -B - <<'PY' 2>&1
import json
from pathlib import Path
from unda import bridge
sessions = sorted(Path.home().glob('.local/share/unda/sessions/*/session.json'))
if not sessions:
    print('aucune session pour tester le profil')
    raise SystemExit
settings = json.loads(sessions[-1].read_text())['settings']
for recover in (False, True):
    try:
        bridge.preflight(settings, recover=recover)
        print('preflight recover=%s : OK' % recover)
    except Exception as e:
        print('preflight recover=%s : %s: %s' % (recover, type(e).__name__, e))
PY
  echo "== doctor :"
  "$HOME/.local/bin/unda" --doctor 2>&1
  echo "== dernières sessions :"
  for f in $(ls -t "$HOME"/.local/share/unda/sessions/*/etat.json 2>/dev/null | head -2); do
    echo "-- $f"
    cat "$f"
    echo
  done
}

if collect > "$tmp" 2>&1; then
  if cp "$tmp" "$out" 2>/dev/null; then
    sync 2>/dev/null || true
  else
    out="$HOME/unda-diagnostic.txt"
    cp "$tmp" "$out" || { echo "Écriture impossible. Vérifier la clé USB." >&2; exit 1; }
  fi
else
  echo "Échec de la collecte du diagnostic." >&2
  exit 1
fi
echo "Diagnostic écrit dans : $out"

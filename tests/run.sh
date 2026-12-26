#!/bin/sh
# Tous les contrôles hors machine, en parallèle, dans un dossier personnel temporaire.
# Usage : sh tests/run.sh [cheminV2.zip cheminV3.zip]
# Le test UGS réel (tests/ugs.sh) reste volontairement séparé.
set -eu
[ "$#" = 0 ] || [ "$#" = 2 ] || { echo "Aucun ou deux chemins ZIP R4"; exit 2; }
for kit in "$@"; do [ -f "$kit" ] || { echo "Kit introuvable : $kit"; exit 2; }; done
if [ "$#" = 2 ]; then v2=$(readlink -f "$1"); v3=$(readlink -f "$2"); fi
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir "$out/home" "$out/log"
export HOME="$out/home" PYTHONDONTWRITEBYTECODE=1
unset XDG_CONFIG_HOME
names=
start() {
  name=$1; shift
  names="$names $name"
  ( if "$@" >"$out/log/$name" 2>&1; then echo 0; else echo 1; fi >"$out/log/$name.rc" ) &
}
# Un écran numéroté par travail : deux xvfb-run -a simultanés peuvent choisir le même.
# x11 : sous Wayland, les fenêtres s'ouvriraient sur le vrai bureau.
screen() { n=$1; shift; env GDK_BACKEND=x11 xvfb-run -n "$n" -s "-screen 0 1366x768x24" /usr/bin/python3 -B "$@"; }
# Le moteur réel suit l'horloge : ses essais tournent à part, sur de faux ports.
start unitaires env PYTHONPATH=tests:. /usr/bin/python3 -B -m unittest $(cd tests; ls test_*.py | grep -v test_driver | sed 's/\.py$//')
start moteur-coupe env PYTHONPATH=tests:. /usr/bin/python3 -B -m unittest test_driver -k window -k session -k whole
start moteur-ordres env PYTHONPATH=tests:. /usr/bin/python3 -B -m unittest test_driver -k axes -k rules -k probe -k stop_raises -k unplugged -k silent -k error -k settings -k starts -k restart -k refus
start lanceurs sh tests/launchers.sh
start diagnostics /usr/bin/python3 -B tools/diagnostics/tests_diagnostic_palpage.py
if command -v javac >/dev/null && [ -n "${UGS_ROOT:-}" ]; then
  start extension sh tests/test_link.sh
else echo "NON LANCÉ  extension : javac et UGS_ROOT requis"; fi
if [ "$#" = 2 ]; then
  start rejeu-v2 /usr/bin/python3 -B tests/replay.py "$v2"
  start rejeu-v3 /usr/bin/python3 -B tests/replay.py "$v3"
  if command -v xvfb-run >/dev/null; then
    start interface screen 231 tests/ui.py "$v2" "$v3"
    start reglages env GTK_THEME=Yaru-dark GDK_BACKEND=x11 xvfb-run -n 234 -s "-screen 0 1366x768x24" /usr/bin/python3 -B tests/ui_settings.py "$v3"
    start simulation screen 235 tests/ui_simulation.py "$v3"
    start lecture screen 236 tests/ui_machine.py
    start accueil screen 237 tests/ui_home.py "$v3"
    start archives screen 239 tests/ui_archive.py "$v3"
    start fichiers screen 238 tests/ui_files.py "$v3"
    start poste screen 232 tests/ui_desk.py "$v3"; start operations screen 233 tests/ui_works.py "$v3"; start themes env GDK_BACKEND=x11 /usr/bin/python3 -B tests/ui_theme.py
  else echo "NON LANCÉ  interface : xvfb-run requis"; fi
else echo "NON LANCÉ  rejeux et interface : deux kits R4 requis"; fi
wait
failed=0
for name in $names; do
  if [ "$(cat "$out/log/$name.rc")" = 0 ]; then echo "OK         $name"
  else failed=1; echo "ÉCHEC      $name"; tail -25 "$out/log/$name"; fi
done
exit $failed

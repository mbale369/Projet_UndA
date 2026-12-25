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
# Un seul travail graphique : deux xvfb-run -a simultanés peuvent choisir le même écran.
graphical() {
  xvfb-run -a /usr/bin/python3 -B tests/ui.py "$v2" "$v3" &&
    GDK_BACKEND=x11 GTK_THEME=Yaru-dark xvfb-run -a /usr/bin/python3 -B tests/ui_settings.py "$v3"
}
start unitaires /usr/bin/python3 -B -m unittest discover -s tests
start lanceurs sh tests/launchers.sh
start diagnostics /usr/bin/python3 -B tools/diagnostics/tests_diagnostic_palpage.py
if command -v javac >/dev/null && [ -n "${UGS_ROOT:-}" ]; then
  start extension sh tests/test_link.sh
else echo "NON LANCÉ  extension : javac et UGS_ROOT requis"; fi
if [ "$#" = 2 ]; then
  start rejeu-v2 /usr/bin/python3 -B tests/replay.py "$v2"
  start rejeu-v3 /usr/bin/python3 -B tests/replay.py "$v3"
  if command -v xvfb-run >/dev/null; then start interface graphical
  else echo "NON LANCÉ  interface : xvfb-run requis"; fi
else echo "NON LANCÉ  rejeux et interface : deux kits R4 requis"; fi
wait
failed=0
for name in $names; do
  if [ "$(cat "$out/log/$name.rc")" = 0 ]; then echo "OK         $name"
  else failed=1; echo "ÉCHEC      $name"; tail -25 "$out/log/$name"; fi
done
exit $failed

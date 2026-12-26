#!/bin/sh
set -eu
umask 077
cd "$(dirname "$(readlink -f "$0")")"
[ "$(id -u)" != 0 ] || { echo "Lancer comme utilisateur ordinaire."; exit 1; }
if test -f SHA256SUMS; then
  sha256sum -c --quiet SHA256SUMS
  # An added file has no checksum: refuse it instead of installing it.
  listed=$(cut -c67- SHA256SUMS | LC_ALL=C sort)
  present=$(find . ! -type d ! -path ./SHA256SUMS | cut -c3- | LC_ALL=C sort)
  [ "$listed" = "$present" ] || { echo "Fichier ajouté ou manquant dans le paquet. Extraire de nouveau le ZIP."; exit 1; }
fi
/usr/bin/python3 -IB - <<'PY'
import sys,gi
if sys.version_info < (3,10): raise SystemExit('Python système 3.10+ requis')
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,GdkPixbuf
if not any(f.get_name()=='svg' for f in GdkPixbuf.Pixbuf.get_formats()): raise SystemExit('Lecteur SVG manquant')
PY
version=$(/usr/bin/python3 -IB -c 'import runpy; print(runpy.run_path("unda/__init__.py")["__version__"])')
dest="$HOME/.local/lib/unda/$version"
bin="$HOME/.local/bin/unda"
entry="$HOME/.local/share/applications/unda.desktop"
classic="$HOME/.local/share/applications/unda-classique.desktop"
# GNOME may keep the original versioned Exec in its running application grid.
# Only redirect unmodified, inactive launchers. Never alter the active target.
redirect_legacy() {
  current=$(readlink -f "$bin")
  for version in 1.0.0 1.1.0 1.1.1 1.1.2 1.2.0 1.2.1 1.3.0 1.3.1 1.3.2 1.3.3 1.3.4 1.3.5 1.3.6 1.3.7 1.3.8 1.3.8-controle-palpage 1.3.9-palpage-local 1.4.0 1.4.1 1.4.2 1.5.0 1.5.1 1.5.2 1.6.0 1.6.1 1.6.2 1.6.3 1.6.4 1.6.5 1.6.6 1.6.7 1.6.8 1.6.9 1.6.10 1.7.0 1.7.1 1.8.0; do
    folder="$HOME/.local/lib/unda/$version"
    legacy="$folder/UndA"
    [ ! -L "$folder" ] && [ -f "$legacy" ] && [ ! -L "$legacy" ] || continue
    [ "$legacy" != "$current" ] && cmp -s "$legacy" "$current" || continue
    backup="$folder/UndA-original"
    if [ ! -e "$backup" ] && [ ! -L "$backup" ]; then
      ln "$legacy" "$backup"
    fi
    [ ! -L "$backup" ] && cmp -s "$legacy" "$backup" || continue
    link="$folder/.unda-link-$$"
    ln -s "$bin" "$link"
    mv -Tf "$link" "$legacy"
  done
}

if [ "${1:-}" = --repair-launchers ]; then
  [ "$(readlink "$bin")" = "$dest/UndA" ] && cmp -s "$dest/UndA" ./UndA &&
    cmp -s "$entry" "$dest/unda.desktop" || { echo "Installation non reconnue"; exit 1; }
  redirect_legacy
  exit 0
fi
upgrade=no
if [ "${1:-}" = --upgrade ]; then
  case "$(readlink "$bin")" in
    "$HOME/.local/lib/unda/1.0.0/UndA"|"$HOME/.local/lib/unda/1.1.0/UndA"|"$HOME/.local/lib/unda/1.1.1/UndA"|"$HOME/.local/lib/unda/1.1.2/UndA"|"$HOME/.local/lib/unda/1.2.0/UndA"|"$HOME/.local/lib/unda/1.2.1/UndA"|"$HOME/.local/lib/unda/1.3.0/UndA"|"$HOME/.local/lib/unda/1.3.1/UndA"|"$HOME/.local/lib/unda/1.3.2/UndA"|"$HOME/.local/lib/unda/1.3.3/UndA"|"$HOME/.local/lib/unda/1.3.4/UndA"|"$HOME/.local/lib/unda/1.3.5/UndA"|"$HOME/.local/lib/unda/1.3.6/UndA"|"$HOME/.local/lib/unda/1.3.7/UndA"|"$HOME/.local/lib/unda/1.3.8/UndA"|"$HOME/.local/lib/unda/1.3.8-controle-palpage/UndA"|"$HOME/.local/lib/unda/1.3.9-palpage-local/UndA"|"$HOME/.local/lib/unda/1.4.0/UndA"|"$HOME/.local/lib/unda/1.4.1/UndA"|"$HOME/.local/lib/unda/1.4.2/UndA"|"$HOME/.local/lib/unda/1.5.0/UndA"|"$HOME/.local/lib/unda/1.5.1/UndA"|"$HOME/.local/lib/unda/1.5.2/UndA"|"$HOME/.local/lib/unda/1.6.0/UndA"|"$HOME/.local/lib/unda/1.6.1/UndA"|"$HOME/.local/lib/unda/1.6.2/UndA"|"$HOME/.local/lib/unda/1.6.3/UndA"|"$HOME/.local/lib/unda/1.6.4/UndA"|"$HOME/.local/lib/unda/1.6.5/UndA"|"$HOME/.local/lib/unda/1.6.6/UndA"|"$HOME/.local/lib/unda/1.6.7/UndA"|"$HOME/.local/lib/unda/1.6.8/UndA"|"$HOME/.local/lib/unda/1.6.9/UndA"|"$HOME/.local/lib/unda/1.6.10/UndA"|"$HOME/.local/lib/unda/1.7.0/UndA"|"$HOME/.local/lib/unda/1.7.1/UndA"|"$HOME/.local/lib/unda/1.8.0/UndA"|"$HOME/.local/lib/unda/1.8.1/UndA"|"$HOME/.local/lib/unda/2.0.0/UndA"|"$HOME/.local/lib/unda/2.1.0/UndA")
      old=$(dirname "$(readlink "$bin")");;
    *) echo "Lanceur non reconnu"; exit 1;;
  esac
  for lock in unda.lock poste.lock; do
    if [ -f "$HOME/.local/share/unda/$lock" ]; then
      flock -n "$HOME/.local/share/unda/$lock" true || { echo "Close UndA before updating"; exit 1; }
    fi
  done
  [ "$(readlink "$bin")" = "$old/UndA" ] && [ -f "$entry" ] && [ ! -L "$entry" ] &&
    cmp -s "$entry" "$old/unda.desktop" || { echo "Installation personnalisée ou introuvable"; exit 1; }
  if [ -d "$old/engine" ] && [ ! -d engine ]; then
    echo "Version FIKA déjà installée. Utiliser le paquet avec extension pour conserver la correction."
    exit 1
  fi
  upgrade=yes
else
  for f in "$entry" "$bin"; do
    if test -e "$f" || test -L "$f"; then echo "Déjà présent : $f"; exit 1; fi
  done
fi
if test -e "$dest" || test -L "$dest"; then echo "Version déjà présente"; exit 1; fi
mkdir -p "$(dirname "$dest")" "$(dirname "$bin")" "$(dirname "$entry")"
stage=$(mktemp -d "$(dirname "$dest")/.installation.XXXXXX")
cp -R unda docs main.py UndA README.md LICENSE "$stage/"
if test -d engine; then cp -R engine "$stage/"; fi
/usr/bin/python3 -IB "$stage/main.py" --doctor
chmod +x "$stage/UndA"
cat >"$stage/unda.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=UndA
Comment=Drive the CNC: probe, engrave, drill and cut boards
Comment[fr]=Piloter la CNC : palper, graver, percer et découper les cartes
Exec="$bin" %f
StartupWMClass=unda
Icon=$dest/unda/icon.svg
Terminal=false
Categories=Utility;Engineering;
StartupNotify=false
EOF
# The classic version, with UGS, keeps its own menu entry, settings and history.
sed -e 's/^Name=.*/Name=UndA classique (UGS)/' -e 's/^StartupWMClass=.*/StartupWMClass=unda-classique/' \
    -e 's/^Comment=.*/Comment=Prepare UGS and save probe measurements/' -e 's/^Comment\[fr\]=.*/Comment[fr]=Préparer le palpage et conserver les relevés UGS/' \
    -e 's/^Exec=\(.*\) %f$/Exec=\1 --classique %f/' "$stage/unda.desktop" >"$stage/unda-classique.desktop"
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$stage/unda.desktop" "$stage/unda-classique.desktop"; fi
mv -T "$stage" "$dest"
if [ "$upgrade" = yes ]; then
  ln -s "$dest/UndA" "$dest/new-link"
  cp "$dest/unda.desktop" "$dest/new-entry"
  mv -Tf "$dest/new-link" "$bin"
  mv -Tf "$dest/new-entry" "$entry"
  redirect_legacy
else
  ln -s "$dest/UndA" "$bin"
  cp -n "$dest/unda.desktop" "$entry"
fi
if [ ! -L "$classic" ]; then cp "$dest/unda-classique.desktop" "$classic"; fi
echo "UndA est installé dans $dest. Lancer depuis le menu ou ~/.local/bin/unda"
"$bin" --doctor || echo "Diagnostic incomplet. Vérifier le guide avant de préparer UGS."

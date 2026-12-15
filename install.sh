#!/bin/sh
set -eu
umask 077
cd "$(dirname "$(readlink -f "$0")")"
[ "$(id -u)" != 0 ] || { echo "Lancer comme utilisateur ordinaire."; exit 1; }
if test -f SHA256SUMS; then sha256sum -c --quiet SHA256SUMS; fi
/usr/bin/python3 -IB - <<'PY'
import sys,gi
if sys.version_info < (3,10): raise SystemExit('Python système 3.10+ requis')
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,GdkPixbuf
if not any(f.get_name()=='svg' for f in GdkPixbuf.Pixbuf.get_formats()): raise SystemExit('Lecteur SVG manquant')
PY
dest="$HOME/.local/lib/unda/1.0.0"
bin="$HOME/.local/bin/unda"
entry="$HOME/.local/share/applications/unda.desktop"
for f in "$dest" "$bin" "$entry"; do
  if test -e "$f" || test -L "$f"; then echo "Déjà présent, aucun remplacement : $f"; exit 1; fi
done
mkdir -p "$(dirname "$dest")" "$(dirname "$bin")" "$(dirname "$entry")"
stage=$(mktemp -d "$(dirname "$dest")/.installation.XXXXXX")
cp -R unda engine docs main.py UndA README.md "$stage/"
chmod +x "$stage/UndA"
cat >"$stage/unda.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=UndA
Comment=Préparer le palpage et conserver les relevés UGS
Exec="$dest/UndA" %f
Icon=$dest/unda/icon.svg
Terminal=false
Categories=Utility;Engineering;
StartupNotify=false
EOF
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$stage/unda.desktop"; fi
mv -T "$stage" "$dest"
ln -s "$dest/UndA" "$bin"
cp -n "$dest/unda.desktop" "$entry"
echo "UndA est installé dans $dest. Lancer depuis le menu ou ~/.local/bin/unda"
"$bin" --doctor || echo "Diagnostic incomplet. Vérifier le guide avant de préparer UGS."

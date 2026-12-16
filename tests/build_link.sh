#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -f "$work/UndaLink.class" "$work/manifest"; rmdir "$work"' EXIT
javac --release 17 -d "$work" unda/UndaLink.java
printf 'Premain-Class: UndaLink\n' > "$work/manifest"
jar --create --file unda/unda-link.jar --manifest "$work/manifest" -C "$work" UndaLink.class

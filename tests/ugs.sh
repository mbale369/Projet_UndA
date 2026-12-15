#!/bin/sh
set -eu
[ "$#" = 2 ] || { echo "Deux chemins ZIP R4 requis"; exit 1; }
for node in /dev/ttyUSB* /dev/ttyACM*; do
  if [ -e "$node" ]; then echo "Débrancher la machine avant les essais."; exit 1; fi
done
: "${UNDA_UGS:?Indiquer le chemin absolu du lanceur natif UGS 2.1.27}"
export UNDA_TEST_XVFB=isolated
exec xvfb-run -a /usr/bin/python3 -IB "$(dirname "$0")/real.py" "$@"

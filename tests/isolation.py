"""Stockage temporaire des tests. À importer avant tout module unda.

core, bridge et preferences calculent leurs chemins à l'import : sans cet
ordre, un test pourrait écrire dans les vraies données de l'opérateur.
"""
import atexit
import os
import sys
import tempfile
from pathlib import Path

if any(name == 'unda' or name.startswith('unda.') for name in sys.modules):
    raise RuntimeError('Importer isolation avant unda')
_home = tempfile.TemporaryDirectory(prefix='unda-tests-')
atexit.register(_home.cleanup)
HOME = Path(_home.name)
os.environ['HOME'] = str(HOME)
os.environ['XDG_CONFIG_HOME'] = str(HOME/'.config')
os.environ.pop('UNDA_UGS', None)
(HOME/'.local/share/unda').mkdir(parents=True, mode=0o700)

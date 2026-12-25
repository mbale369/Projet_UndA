"""Offline program preparation. Preserve each original cutting block.

Each stop raises the tool to Z10 before the spindle stops. Play restarts the
spindle at Z10, then returns to the original height before the next block.
"""
import hashlib
import math
import re
from pathlib import Path
from . import core

WORD = re.compile(r'([A-Z])([+-]?(?:\d+(?:\.\d*)?|\.\d+))')
SUFFIX = '_PAUSES_UNDA.gcode'
NAME = '_Z10' + SUFFIX
INTERVAL = 2000
CLEARANCE = 4.0  # An original retract, tool out of the copper.
PARK_Z = 10.0    # Height already commanded by the kits before M0 and M3.


def program(text, interval=INTERVAL):
    if not 1 <= interval <= 10000:
        raise ValueError('Intervalle invalide')
    pos, motion, speed = {}, None, None
    absolute = metric = frame = active = False
    count = 0
    result, points = [], []
    for line in text.splitlines():
        code = re.sub(r'\([^()]*\)', '', line).split(';', 1)[0].upper()
        code = re.sub(r'\s+', '', code)
        words = WORD.findall(code)
        if ''.join(a+b for a,b in words) != code:
            raise ValueError('Bloc G-code incompatible avec les pauses')
        values = {}
        for axis, value in words:
            if axis in values or axis not in 'GMXYZFSPT':
                raise ValueError('Bloc G-code non pris en charge')
            values[axis] = float(value)
            if not math.isfinite(values[axis]):
                raise ValueError('Coordonnée invalide')
        g, m = values.get('G'), values.get('M')
        if g not in (None, 0, 1, 4, 17, 21, 54, 90, 94) or m not in (None, 0, 2, 3, 5, 9):
            raise ValueError('Mode incompatible avec les pauses')
        if g == 21: metric = True
        if g == 90: absolute = True
        if g == 54: frame = True
        if 'S' in values: speed = values['S']
        if m == 3: active = True
        if m in (2, 5): active = False
        if g in (0, 1): motion = int(g)
        axes = {a:v for a,v in values.items() if a in 'XYZ'}
        if axes and (not absolute or not metric or not frame or motion not in (0,1) or g not in (None,0,1)):
            raise ValueError('Repère ou mouvement incompatible')
        old_z = pos.get('Z')
        pos.update(axes)
        result.append(line)
        if active and axes and pos.get('Z', 100) < CLEARANCE and motion == 1:
            count += 1
        # Only after the original vertical retract. Feed, distance and motion
        # modes are the same after the insertion as before it.
        if (count >= interval and active and axes.keys() == {'Z'}
                and old_z is not None and old_z < CLEARANCE <= pos['Z']
                and 'X' in pos and 'Y' in pos and speed is not None and speed > 0):
            park = dict(pos, Z=max(PARK_Z, pos['Z']))
            marker = 'UNDA_CHECKPOINT ' + ' '.join(f'{a}{park[a]:.5f}' for a in 'XYZ')
            stop = ['M5', 'G4 P3', f'M0 ({marker})', 'M3', 'G4 P3']
            if park['Z'] > pos['Z']:
                stop = [f'G0 Z{park["Z"]:.5f}', *stop, f'G{motion} Z{pos["Z"]:.5f}']
            result.extend(stop)
            points.append(park)
            count = 0
    if not points:
        raise ValueError('Aucun point de pause compatible dans ce parcours')
    return '\n'.join(result)+'\n', points


def corrected(folder):
    """Latest audited copper file of a finished session, or None."""
    roots = [folder]
    for name in ('publication.json', 'session-result.json'):
        try:
            roots.insert(0, Path(core.read(folder/name)['path']))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    for root in roots:
        found = [p for p in root.rglob('*_CONTROLE_OPERATEUR.gcode') if not p.is_symlink()]
        if found:
            return max(found, key=lambda p: p.stat().st_mtime)
    return None


def prepare(source):
    source = Path(source)
    if not source.name.endswith('_CONTROLE_OPERATEUR.gcode') or source.is_symlink():
        raise ValueError('Choisir le fichier cuivre corrigé CONTROLE_OPERATEUR.gcode')
    report = source.with_name(source.name.replace('_CONTROLE_OPERATEUR.gcode', '_REPORT.json'))
    data = core.read(report)
    if data.get('output_sha256') != core.digest(source) or data.get('depth_audit', {}).get('verification', {}).get('status') != 'PASS':
        raise ValueError('Audit cuivre ou empreinte invalide')
    text, points = program(source.read_text(encoding='ascii'))
    dest = source.with_name(source.stem + NAME)
    payload = text.encode('ascii')
    if dest.exists() and (dest.is_symlink() or dest.read_bytes() != payload):
        raise ValueError('Un autre fichier de pauses existe déjà')
    if not dest.exists():
        core.atomic(dest, payload)
    core.save(dest.with_suffix('.json'), dict(schema='unda.checkpoints.v1', source=source.name,
        source_sha256=data['output_sha256'], output_sha256=hashlib.sha256(payload).hexdigest(),
        points=points, clearance_mm=PARK_Z))
    return dest, len(points)

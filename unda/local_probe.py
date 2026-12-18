"""Targeted surface measurements for Bus Reader V3 side A."""
import math
from uuid import uuid4

from . import core

X = (96, 98, 100, 102)
Y = (-52, -50, -48, -46, -44)
NODES = frozenset((x, y) for x in X for y in Y)
XY_TOLERANCE_MM = 0.001


def eligible(raw, pin):
    return (core.PINS.get(pin) == 'V3' and tuple(raw.parts[-3:]) ==
            ('BUS_READER_V3_FINAL', '02_FACE_A_FCU', '02_FACE_A_FCU_RAW.ngc'))


def within_window(points):
    return bool(points) and all(
        X[0]-XY_TOLERANCE_MM <= p.x <= X[-1]+XY_TOLERANCE_MM
        and Y[0]-XY_TOLERANCE_MM <= p.y <= Y[-1]+XY_TOLERANCE_MM
        for p in points)


def validate(points, settings):
    nodes = set()
    for p in points:
        x = min(X, key=lambda v: abs(p.x-v))
        y = min(Y, key=lambda v: abs(p.y-v))
        core.require(math.isfinite(p.z) and
                     settings['minZ'] <= p.z <= settings['maxZ'],
                     'Palpage local · hauteur hors limites.')
        core.require(abs(p.x-x) <= XY_TOLERANCE_MM and abs(p.y-y) <= XY_TOLERANCE_MM
                     and (x,y) not in nodes, 'Palpage local · nœud invalide ou doublon.')
        nodes.add((x,y))
    core.require(nodes == NODES, 'Palpage local · grille incomplète.')


def capture(folder, loaded, raw, points, settings):
    validate(points, settings)
    target = folder/'mesures-locales'/uuid4().hex
    target.mkdir(parents=True)
    core.atomic(target/'releve.xyz',''.join(f'{p.x} {p.y} {p.z}\n' for p in points).encode())
    core.save(target/'releve.json',dict(
        source=str(loaded), raw_sha256=core.digest(raw), face='a',
        z_min_mm=min(p.z for p in points), z_max_mm=max(p.z for p in points),
        point_count=len(points), x_mm=X, y_mm=Y,
        status='capture_locale', usable_for_machining=False))
    return target

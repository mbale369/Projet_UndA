"""Read a machining program before anything is sent. Unknown words are refused.

Only the vocabulary of the FIKA kits is accepted: absolute millimetres, G54,
straight moves, arcs with I and J, dwells, spindle and program stops.
"""
import math
import re
from pathlib import Path
from typing import NamedTuple

WORD = re.compile(r'([A-Z])([+-]?(?:\d+(?:\.\d*)?|\.\d+))')
COMMENT = re.compile(r'\([^()]*\)|;.*')
G_CODES = {0, 1, 2, 3, 4, 17, 21, 40, 54, 90, 91.1, 94}
M_CODES = {0, 2, 3, 5, 9}
LINE_LIMIT = 70          # GRBL 1.1 refuses longer lines.
SPAN = 200.0             # Travel stored in the controller, mm.
Z_RANGE = (-10.0, 30.0)
MAX_FEED, MAX_SPEED, MAX_BYTES = 1000.0, 1000.0, 16*1024*1024
RAPID = (1000.0, 1000.0, 600.0)
AXES = 'XYZ'


class Line(NamedTuple):
    number: int          # In the original file, for messages.
    code: str            # Exact text sent, without comment or space.
    motion: object       # 0, 1, 2, 3 or None when nothing moves.
    path: tuple          # Points (x, y, z), start included. None = not yet known.
    feed: float
    speed: float
    spindle: bool        # Requested state after this line.
    dwell: float
    stop: bool           # M0, waits for the operator.
    note: str
    seconds: float       # Without acceleration.


def arc(start, end, i, j, clockwise, tolerance=.002):
    """Same chord rule as GRBL. Chords are used for display, limits and simulation."""
    cx, cy = start[0]+i, start[1]+j
    radius = math.hypot(i, j)
    if radius < .001 or abs(math.hypot(end[0]-cx, end[1]-cy)-radius) > .005+.001*radius:
        raise ValueError('arc incohérent')
    ex, ey = end[0]-cx, end[1]-cy
    a = math.atan2(-j, -i)
    # Same formula as GRBL: two separate angles would make a full circle vanish at 180 degrees.
    turn = math.atan2(-i*ey+j*ex, -i*ex-j*ey)
    if clockwise and turn >= -1e-6:
        turn -= 2*math.pi
    if not clockwise and turn <= 1e-6:
        turn += 2*math.pi
    count = max(1, int(abs(.5*turn*radius)/math.sqrt(tolerance*(2*radius-tolerance)))) if radius > tolerance else 1
    points = [start]
    for k in range(1, count):
        t = k/count
        points.append((cx+radius*math.cos(a+turn*t), cy+radius*math.sin(a+turn*t),
                       start[2]+(end[2]-start[2])*t))
    return tuple(points+[end])


def move_seconds(path, motion, feed):
    total = 0
    for a, b in zip(path, path[1:]):
        if None in a:
            continue
        d = [abs(q-p) for p, q in zip(a, b)]
        total += max(x/r for x, r in zip(d, RAPID))*60 if motion == 0 else math.hypot(*d)/feed*60
    return total


class Program:
    def __init__(self, text, name=''):
        self.name, self.text, self.lines = name, text, []
        if len(text) > MAX_BYTES:
            raise ValueError('Parcours trop volumineux')
        self._metric = self._absolute = self._frame = False
        pos, motion, feed, speed, spindle = (None, None, None), None, 0.0, 0.0, False
        note, ended = '', False
        for number, raw in enumerate(text.splitlines(), 1):
            for found in re.findall(r'\(([^()]*)\)', raw):
                note = found.removeprefix('MSG,').strip() or note
            code = re.sub(r'\s+', '', COMMENT.sub('', raw)).upper()
            if not code or code == '%':
                continue
            try:
                if ended:
                    raise ValueError('commande après la fin du programme')
                words = WORD.findall(code)
                if ''.join(a+b for a, b in words) != code:
                    raise ValueError('texte non reconnu')
                if len(code) > LINE_LIMIT:
                    raise ValueError('ligne trop longue')
                values, gs, ms = {}, [], []
                for letter, value in words:
                    value = float(value)
                    if letter == 'G':
                        gs.append(value)
                    elif letter == 'M':
                        ms.append(value)
                    elif letter not in 'XYZFSPIJT' or letter in values:
                        raise ValueError('mot refusé')
                    else:
                        values[letter] = value
                if set(gs)-G_CODES or set(ms)-M_CODES or len(ms) > 1:
                    raise ValueError('commande non prise en charge')
                moves = [g for g in gs if g in (0, 1, 2, 3)]
                if len(moves) > 1 or (4 in gs and (moves or set(values) & set(AXES))):
                    raise ValueError('commandes incompatibles')
                self._metric |= 21 in gs
                self._absolute |= 90 in gs
                self._frame |= 54 in gs
                feed, speed = values.get('F', feed), values.get('S', speed)
                if not 0 <= feed <= MAX_FEED or not 0 <= speed <= MAX_SPEED:
                    raise ValueError('vitesse hors limites')
                if moves:
                    motion = int(moves[0])
                dwell = values.get('P', 0.0) if 4 in gs else 0.0
                if ('P' in values) != (4 in gs) or not 0 <= dwell <= 60:
                    raise ValueError('temporisation refusée')
                if 3 in ms:
                    if speed <= 0:
                        raise ValueError('broche sans vitesse')
                    spindle = True
                if ms and ms[0] in (2, 5):
                    spindle = False
                path, used = (), None
                if set(values) & set(AXES):
                    if not (self._metric and self._absolute and self._frame):
                        raise ValueError('mouvement avant G21, G90 et G54')
                    # Explicit arcs only: a pause restores G0 or G1, never a modal arc.
                    if motion is None or (motion in (2, 3) and not moves):
                        raise ValueError('mouvement ambigu')
                    if motion and feed <= 0:
                        raise ValueError('avance absente')
                    if ms:
                        raise ValueError('mouvement et commande M sur la même ligne')
                    end = tuple(values.get(a, p) for a, p in zip(AXES, pos))
                    for axis, value in zip(AXES, end):
                        low, high = Z_RANGE if axis == 'Z' else (-SPAN, SPAN)
                        if value is not None and not low <= value <= high:
                            raise ValueError('hors limites')
                    if motion in (2, 3):
                        if None in pos:
                            raise ValueError('arc sans départ connu')
                        path = arc(pos, end, values.get('I', 0.0), values.get('J', 0.0), motion == 2)
                    else:
                        path = (pos, end)
                    pos, used = end, motion
                elif {'I', 'J'} & set(values):
                    raise ValueError('arc sans destination')
                if 2 in ms:
                    ended = True
                self.lines.append(Line(number, code, used, path, feed, speed, spindle, dwell,
                                       0 in ms, note if 0 in ms else '',
                                       dwell+(move_seconds(path, used, feed) if path else 0)))
            except ValueError as exc:
                raise ValueError(f'Ligne {number} : {exc}') from None
        known = [p for line in self.lines for p in line.path if None not in p]
        if not known:
            raise ValueError('Aucun mouvement dans ce parcours')
        if not ended:
            raise ValueError('Fin de programme M2 absente, fichier peut-être coupé')
        self.low = tuple(map(min, zip(*known)))
        self.high = tuple(map(max, zip(*known)))
        if max(self.high[k]-self.low[k] for k in (0, 1)) > SPAN:
            raise ValueError('Parcours plus grand que la course de la CNC')
        self.seconds = sum(line.seconds for line in self.lines)

    @classmethod
    def load(cls, path):
        path = Path(path)
        if path.stat().st_size > MAX_BYTES:
            raise ValueError('Parcours trop volumineux')
        return cls(path.read_text(encoding='ascii', errors='replace'), path.name)

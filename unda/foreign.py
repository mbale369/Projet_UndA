"""G-code of other programs (FlatCAM, pcb2gcode, Fusion, Candle…) rewritten in the strict words of gcode.py.

Nothing is guessed: what cannot be rewritten without doubt is refused with its line.
A change of tool ends a job, because Z must be made again with the new tool.
A file already strict is returned as it is, byte for byte.
"""
import math
import re
from typing import NamedTuple
from .gcode import AXES, MAX_BYTES, MAX_FEED, MAX_SPEED, WORD, Program

SAFE = 10.0
COMMENT = re.compile(r'\([^()]*\)|;.*')
# No effect here, or handled by the zero made for every tool.
IGNORED_G = {17, 40, 43, 49, 54, 61, 64, 91.1, 94}
IGNORED_M = {7, 8, 9, 48, 49}
CYCLES = {73, 81, 82, 83}


class Job(NamedTuple):
    title: str
    text: str
    tool: str
    notes: tuple        # French sentences, shown before the first launch.
    detail: str


def number(value):
    return '0' if abs(value) < 5e-5 else f'{value:.4f}'.rstrip('0').rstrip('.')


def summary(program):
    """Size, depth and time, to compare with the board on the machine."""
    cuts = [p for line in program.lines if line.motion for p in line.path if None not in p and p[2] < 1]
    points = cuts or [p for line in program.lines for p in line.path if None not in p]
    size = [max(p[k] for p in points)-min(p[k] for p in points) for k in (0, 1)]
    speed = max((line.speed for line in program.lines if line.spindle), default=0)
    parts = [f'{size[0]:.0f} × {size[1]:.0f} mm', f'Z {program.low[2]:.2f}', f'{max(1, math.ceil(program.seconds/60))} min']
    return ' · '.join(parts+[f'S{speed:.0f}'] if speed else parts)


def adapt(text, name='', spindle=180):
    """List of jobs. spindle: S used when the file has none, or one in turns per minute."""
    if len(text) > MAX_BYTES:
        raise ValueError('Parcours trop volumineux')
    if '\0' in text:
        raise ValueError('Ce fichier n’est pas du G-code')
    try:
        strict = Program(text)
        return [Job(name, text, '', cautions(strict), summary(strict))]
    except ValueError:
        pass
    writer = Writer(spindle)
    for n, raw in enumerate(text.lstrip('\ufeff').splitlines(), 1):
        try:
            writer.read(raw)
        except ValueError as exc:
            raise ValueError(f'Ligne {n} : {exc}') from None
    return writer.jobs(name)


def cautions(program):
    notes = []
    if program.low[2] >= 0:
        notes.append('Ce fichier ne descend jamais sous Z0 : il ne coupera rien si le zéro est sur la plaque.')
    if any(line.motion == 0 and line.path[-1][2] is not None and line.path[-1][2] < 0 for line in program.lines if line.path):
        notes.append('Déplacement rapide sous la surface : la fraise peut casser.')
    if not any(line.spindle for line in program.lines):
        notes.append('Ce fichier ne démarre pas la broche.')
    return tuple(notes)


class Writer:
    def __init__(self, spindle):
        self.default = spindle
        self.unit, self.absolute, self.motion, self.cycle = 1.0, True, None, None
        self.initial = True         # G98: back to the starting height after a hole.
        self.at = [None, None, SAFE]
        self.lost = False           # X and Y unknown after a return to the machine origin.
        self.feed, self.speed, self.spinning = 0.0, 0.0, False
        self.tool, self.label, self.ended = '', '', False
        self.units_seen, self.notes, self.parts = False, [], []
        self.open()

    def open(self):
        self.out, self.moved, self.written = ['G21', 'G90', 'G54', 'G17', 'G94', f'G0 Z{SAFE:g}'], False, 0.0
        self.at[2] = SAFE

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    # Lines.
    def read(self, raw):
        for found in re.findall(r'\(([^()]*)\)|;(.*)', raw):
            words = re.sub(r'[^\w ,.+-]', ' ', found[0] or found[1]).removeprefix('MSG,').strip()
            self.label = words[:60] or self.label
        code = re.sub(r'\s+', '', COMMENT.sub('', raw)).upper()
        if not code or code == '%':
            return
        if self.ended:
            raise ValueError('commande après la fin du programme')
        if re.search(r'[#\[\]=]', code) or code.startswith('O'):
            raise ValueError('programme avec variables, à exporter en G-code simple')
        if code.startswith('/'):
            raise ValueError('ligne facultative non prise en charge')
        words = WORD.findall(code)
        if ''.join(a+b for a, b in words) != code:
            raise ValueError('texte non reconnu')
        gs, ms, values = [], [], {}
        for letter, value in words:
            if letter in 'GM':
                (gs if letter == 'G' else ms).append(float(value))
            elif letter == 'N':
                continue
            elif letter == 'E':
                raise ValueError('fichier d’imprimante 3D')
            elif letter not in 'XYZFSPIJRTQDHL' or letter in values:
                raise ValueError('mot refusé')
            else:
                values[letter] = float(value)
        self.modes(gs, values)
        self.machine_words(ms, values)
        self.moves(gs, values)
        for m in ms:
            if m in (0, 1):
                self.out.append(f'M0 (MSG,{self.label})' if self.label else 'M0')
            elif m in (2, 30):
                self.ended = True

    def modes(self, gs, values):
        for g in gs:
            if g in (20, 21):
                self.unit, self.units_seen = 25.4 if g == 20 else 1.0, True
            elif g in (90, 91):
                self.absolute = g == 90
            elif g in (98, 99):
                self.initial = g == 98
            elif g in (0, 1, 2, 3):
                self.motion, self.cycle = int(g), None
            elif g in CYCLES:
                self.cycle = dict(kind=int(g))
            elif g == 80:
                self.cycle = self.motion = None
            elif 55 <= g < 60:
                raise ValueError('une seule origine de travail est acceptée (G54)')
            elif g not in IGNORED_G and g not in (4, 28, 30, 53):
                raise ValueError('commande non prise en charge')
        if len([g for g in gs if g in (0, 1, 2, 3) or g in CYCLES]) > 1:
            raise ValueError('commandes incompatibles')
        if 'F' in values:
            self.feed = values['F']*self.unit
            if self.feed > MAX_FEED:
                self.feed = MAX_FEED
                self.note('Avance ramenée à 1000 mm/min, le maximum de la CNC.')
        if 'T' in values:
            self.tool = f'{values["T"]:g}'

    def machine_words(self, ms, values):
        if set(ms)-IGNORED_M-{0, 1, 2, 3, 5, 6, 30}:
            raise ValueError('rotation inverse refusée' if 4 in ms else 'commande non prise en charge')
        if {7, 8} & set(ms):
            self.note('Arrosage demandé dans le fichier : UndA ne le commande pas.')
        if 'S' in values:
            self.speed = values['S']
            if self.spinning and 3 not in ms:
                self.out.append(f'M3 S{self.power()}')
        if 6 in ms:
            self.change()
        if 3 in ms:
            self.out.append(f'M3 S{self.power()}')
            if not self.spinning:
                self.out.append('G4 P3')
            self.spinning = True
        if 5 in ms:
            self.out.append('M5')
            self.spinning = False

    def power(self):
        """S is a level from 1 to 1000 on this CNC, not a number of turns."""
        if 0 < self.speed <= MAX_SPEED:
            return number(self.speed)
        self.note('Consigne S absente ou hors de 1 à 1000 : remplacée par votre réglage de broche.')
        return str(self.default)

    def change(self):
        if self.moved:
            self.close()
            self.open()
        self.out = [line for line in self.out if not line.startswith(('M3', 'M5', 'G4'))]
        self.spinning = False

    def close(self):
        if self.moved:
            self.parts.append(('\n'.join([*self.out, f'G0 Z{number(max(SAFE, self.at[2]))}', 'M5', 'M2'])+'\n', self.tool_used))

    # Moves.
    def moves(self, gs, values):
        axes = [a for a in AXES if a in values]
        if 4 in gs:
            if axes or 'P' not in values:
                raise ValueError('temporisation refusée')
            self.out.append(f'G4 P{number(values["P"])}')
            return
        if {28, 30, 53} & set(gs):
            self.leave(gs, axes)
            return
        if self.cycle is not None:
            self.drill(values, bool(CYCLES & set(gs)))
            return
        turning = self.motion in (2, 3) and {'I', 'J', 'R'} & set(values)
        if not axes and not turning:
            return
        if self.motion is None:
            raise ValueError('mouvement ambigu')
        end = self.target(values)
        self.go(self.motion, end, values, axes)

    def target(self, values):
        end = list(self.at)
        for k, a in enumerate(AXES):
            if a in values:
                if not self.absolute and self.at[k] is None:
                    raise ValueError('déplacement relatif sans position connue')
                end[k] = values[a]*self.unit+(0 if self.absolute else self.at[k])
        return end

    def go(self, motion, end, values=(), axes=AXES):
        if motion and self.feed <= 0:
            raise ValueError('avance absente')
        if self.lost and None not in end[:2]:
            self.lost = False
        if end[2] < 1 and (self.lost or motion and None in end[:2]):
            raise ValueError('descente sans position X et Y connue')
        text = f'G{motion}'
        if motion in (2, 3):
            if None in self.at[:2]:
                raise ValueError('arc sans départ connu')
            i, j = self.centre(motion, end, values)
            text += f' X{number(end[0])} Y{number(end[1])} Z{number(end[2])} I{number(i)} J{number(j)}'
        else:
            text += ''.join(f' {a}{number(end[k])}' for k, a in enumerate(AXES) if a in axes and end[k] is not None)
        if motion and self.written != self.feed:
            self.written = self.feed
            text += f' F{number(self.feed)}'
        self.out.append(text)
        self.at, self.moved, self.tool_used = end, True, self.tool

    def centre(self, motion, end, values):
        if 'R' not in values:
            return values.get('I', 0.0)*self.unit, values.get('J', 0.0)*self.unit
        r, x, y = values['R']*self.unit, end[0]-self.at[0], end[1]-self.at[1]
        d = math.hypot(x, y)
        if d < .001 or 2*abs(r) < d-.01:
            raise ValueError('arc incohérent')
        h = -math.sqrt(max(0.0, 4*r*r-d*d))/d
        if (motion == 3) != (r < 0):
            h = -h
        return .5*(x-y*h), .5*(y+x*h)

    def leave(self, gs, axes):
        """Machine origin: unknown here without limit switches. The tool goes up instead."""
        if 53 in gs and not axes:
            raise ValueError('commande non prise en charge')
        self.note('Retour à l’origine machine remplacé par une montée à Z10.')
        self.out.append(f'G0 Z{number(max(SAFE, self.at[2]))}')
        self.at[2] = max(SAFE, self.at[2])
        if not axes or 'X' in axes or 'Y' in axes:
            self.at[:2], self.lost = [None, None], True

    def drill(self, values, first):
        c = self.cycle
        c.update({k: values[k] for k in 'ZRQP' if k in values})
        if not self.absolute or 'L' in values or 'Z' not in c or 'R' not in c or c['kind'] in (73, 83) and c.get('Q', 0) <= 0:
            raise ValueError('cycle de perçage non pris en charge')
        if not first and not {'X', 'Y', 'Z'} & set(values):
            return
        deep, near = c['Z']*self.unit, c['R']*self.unit
        x, y, start = self.target({k: v for k, v in values.items() if k in 'XY'})
        if None in (x, y) or deep >= near:
            raise ValueError('cycle de perçage incohérent')
        start = max(start, near)
        self.go(0, [*self.at[:2], start], axes='Z')
        self.go(0, [x, y, start], axes='XY')
        self.go(0, [x, y, near], axes='Z')
        depth, step = near, c['Q']*self.unit if c['kind'] in (73, 83) else near-deep
        while depth > deep+1e-6:
            if depth < near:
                self.go(0, [x, y, near], axes='Z')
            depth = max(deep, depth-step)
            self.go(1, [x, y, depth], axes='Z')
        if c['kind'] == 82 and c.get('P'):
            self.out.append(f'G4 P{number(c["P"])}')
        self.go(0, [x, y, start if self.initial else near], axes='Z')

    def jobs(self, name):
        if not self.ended:
            self.note('Fin de programme absente : vérifier que le fichier est complet.')
        if not self.units_seen:
            self.note('Unité non écrite dans le fichier : millimètres supposés.')
        self.close()
        if not self.parts:
            raise ValueError('Aucun mouvement dans ce parcours')
        found = []
        for k, (text, tool) in enumerate(self.parts, 1):
            program = Program(text)         # Same checks as the kits: limits, arcs, speeds.
            title = name if len(self.parts) == 1 else f'{name} · {k}/{len(self.parts)} · T{tool or k}'
            found.append(Job(title, text, tool or (str(k) if len(self.parts) > 1 else ''), tuple(self.notes)+cautions(program), summary(program)))
        return found

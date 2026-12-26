"""GRBL 1.1 answers. Pure text, no port."""
import re
from typing import NamedTuple

HOLD, RESUME, STATUS, RESET, SPINDLE_STOP = b'!', b'~', b'?', b'\x18', b'\x9e'
JOG_CANCEL, FEED_100, FEED_UP, FEED_DOWN = b'\x85', b'\x90', b'\x91', b'\x92'
REALTIME = {0x18, 0x21, 0x3f, 0x7e} | set(range(0x80, 0x100))
RX_SIZE = 128
PLANNER = 15
# Settings that change where the tool goes. Read from the workshop controller
# backup of 23 December 2026. Any difference blocks the job.
PROFILE = {13: 0, 20: 0, 21: 0, 22: 0, 30: 1000, 32: 0, 100: 800, 101: 800, 102: 800,
           110: 1000, 111: 1000, 112: 600, 120: 30, 121: 30, 122: 30}
ERRORS = {1: 'mot sans lettre', 2: 'nombre invalide', 3: 'commande $ inconnue', 9: 'CNC verrouillée',
          11: 'ligne trop longue', 20: 'commande inconnue', 22: 'avance absente', 25: 'mot répété',
          33: 'arc impossible', 36: 'mot inutilisé'}
ALARMS = {1: 'butée touchée', 2: 'déplacement hors course', 3: 'arrêt pendant un mouvement, position perdue',
          4: 'sonde déjà en contact', 5: 'sonde sans contact'}


class Status(NamedTuple):
    state: str
    detail: str
    machine: tuple
    offset: object
    feed: float
    speed: float
    accessories: object
    contact: bool = False      # Probe circuit closed.
    override: object = None    # Feed, percent.


def status(line):
    """None for anything damaged: a truncated report must never look valid."""
    if not (line.startswith('<') and line.endswith('>')):
        return None
    head, *fields = line[1:-1].split('|')
    state, _, detail = head.partition(':')
    values = {}
    try:
        for field in fields:
            key, _, value = field.partition(':')
            values[key] = value
        def xyz(key):
            found = tuple(map(float, values[key].split(',')))
            if len(found) != 3:
                raise ValueError
            return found
        offset = xyz('WCO') if 'WCO' in values else None
        feed, speed = map(float, values['FS'].split(',')) if 'FS' in values else (0.0, 0.0)
        # Accessories are only reported together with overrides.
        extra = values.get('A', '') if 'Ov' in values else None
        override = int(values['Ov'].split(',')[0]) if 'Ov' in values else None
        return Status(state, detail, xyz('MPos'), offset, feed, speed, extra, 'P' in values.get('Pn', ''), override)
    except (KeyError, ValueError):
        return None


def code(line):
    found = re.fullmatch(r'(error|ALARM):(\d+)', line)
    return (found[1], int(found[2])) if found else None


def probe(line):
    """Machine position of the contact and success. The report always ends with 0 or 1."""
    found = re.fullmatch(r'\[PRB:(-?\d+\.\d+),(-?\d+\.\d+),(-?\d+\.\d+):([01])\]', line)
    return (tuple(float(found[k]) for k in (1, 2, 3)), found[4] == '1') if found else None


def setting(line):
    found = re.fullmatch(r'\$(\d+)=(-?\d+(?:\.\d+)?)', line)
    return (int(found[1]), float(found[2])) if found else None

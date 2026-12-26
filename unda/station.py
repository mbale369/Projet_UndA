"""Control desk: axes, zero, spindle, probe, height map and console.

Same single-line engine as a program. Every order goes through the checks below
before it is sent, wherever it comes from: button, keyboard or console. As in
sender.py, no port is opened here.

Read in Universal Gcode Sender 2.1.27: jog sizes, probing in two touches, zigzag
grid. Changed after what happened in the workshop: a descent stops on contact, a
doubtful point is measured again, the first point is checked again at the end.
"""
import math
import re
from statistics import median
from . import grbl
from .gcode import SPAN, WORD
from .probe_review import CONFIRMATION_TOLERANCE_MM as SAME, suspects
from .sender import NEAR, PARK_Z, SPIN, Refused, Sender

LIFT = 1.0             # XY moves only above this height, once Z is known.
LOW, TOP = -.5, 30.0   # Manual Z range.
SIZES = (.01, .1, 1.0, 10.0)
LONG = 50.0            # Longest move while a button is held.
XY_FEED, UP_FEED, DOWN_FEED = 600, 300, 60
QUEUE = 5              # Clicks kept while the previous move ends.
SEEK, TOUCH = 60, 20   # Fast then slow probing, mm/min.
RETRIES = 2            # New measures of a doubtful point.
READ = ('$$', '$#', '$G', '$I', '$N')

NEED_RISE = 'Z inconnu après une descente : remonter de 1 mm avant X ou Y'
NEED_LIFT = 'Monter Z au-dessus de 1 mm avant un déplacement en X ou Y'
CONTACT = 'La sonde est en contact. Remonter Z.'
NO_CLIP = 'Toucher d’abord la plaque avec la pince : UndA doit voir le contact une fois'
CHECK = 'Contrôler trois points du relevé avant de graver'
NO_ZERO = 'Faire d’abord le zéro X, Y et Z'


class Station(Sender):
    def __init__(self, link, profile=None):
        super().__init__(link, profile)
        self.contacts = 0           # Contacts found by the probe.
        self.zeroed = dict.fromkeys('XYZ', False)
        self.known_z = False
        self.clip_seen = False      # The clip closed the circuit at least once since the last cut.
        self.task = ''
        self.locked = False
        self.scan = None            # See autolevel.
        self.floor = None           # Machine Z of the latest descent while Z is unknown.
        self._clicks, self._held = [], None

    # Safety rules, shared by all orders.
    @property
    def contact(self):
        return bool(self.status and self.status.contact)

    def _line(self, line):
        super()._line(line)
        found = grbl.probe(line)
        if found and found[1]:
            self.contacts += 1
        if self.contact:
            self.clip_seen = True

    def _allowed(self, target):
        """target: work position asked. Raises Refused with the thing to do."""
        here = self.position
        sideways = math.dist(here[:2], target[:2]) > NEAR
        rise = target[2]-here[2]
        if self.contact and (sideways or rise <= 0):
            raise Refused(CONTACT)
        if sideways and self.zeroed['Z'] and min(here[2], target[2]) < LIFT-NEAR:
            raise Refused(NEED_LIFT)
        if sideways and not self.zeroed['Z'] and self.floor is not None and self.status.machine[2] < self.floor+LIFT-NEAR:
            raise Refused(NEED_RISE)
        if self.spinning and rise < -NEAR:
            raise Refused('Arrêter la broche avant de descendre à la main')
        if self.spinning and sideways and not self.zeroed['Z']:
            raise Refused('Broche en marche et Z inconnu : arrêter la broche')
        for k, axis in enumerate('XY'):
            if self.zeroed[axis] and abs(target[k]) > SPAN and abs(target[k]) > abs(here[k]):
                raise Refused('Déplacement hors de la course')
        if self.zeroed['Z'] and (target[2] > TOP and rise > 0 or target[2] < LOW and rise < 0):
            raise Refused('Hauteur Z hors limites')

    @property
    def blocked(self):
        """Why X and Y would be refused now, '' when they are free. Shown beside the arrows."""
        if self.busy or self.position is None or self.status is None or self.state in ('FAULT', 'CONNECTING'):
            return ''
        try:
            self._allowed((self.position[0]+(1 if self.position[0] < 0 else -1), *self.position[1:]))
        except Refused as refused:
            return str(refused)
        return ''

    def free_rise(self):
        """Shortest rise that gives X and Y back."""
        rise = 1.0
        if self.position is not None and self.zeroed['Z']:
            rise = max(rise, round(LIFT-self.position[2]+.01, 3))
        self.jog(0, 0, rise)

    def _ask(self, name, work):
        if self.state not in ('READY', 'DONE', 'STOPPED'):
            raise ValueError('CNC occupée')
        self.task, self.notice = name, ''
        self._next, self.state = work, 'STARTING'

    def start(self, program, checked=False, mapped=False):
        """A program needs the three zeros, and the clip must be off.
        checked: confirmed by the operator. mapped: the file follows the height map."""
        if not all(self.zeroed.values()):
            raise ValueError(NO_ZERO)
        if self.contact:
            raise ValueError('Retirer la pince de sonde avant de lancer')
        if not checked:
            raise ValueError('Confirmer que la pince est retirée et la fraise libre')
        if mapped and not (self.scan and self.scan['status'] == 'DONE'):
            raise ValueError(CHECK)
        super().start(program)
        self.task = ''
        self.clip_seen = False

    # Axes.
    def jog(self, dx=0.0, dy=0.0, dz=0.0):
        """One click, one step. Quick clicks are kept, five at most."""
        if self.state in ('STARTING', 'TASK') and self.task == 'JOG':
            if len(self._clicks) >= QUEUE:
                raise ValueError('Cinq déplacements attendent déjà : ce clic n’est pas compté')
            self._clicks.append((dx, dy, dz))
            return
        self._clicks = [(dx, dy, dz)]
        self._ask('JOG', self._jog)

    def hold(self, dx=0, dy=0, dz=0):
        """Move while the button is held, 50 mm at most. Never downwards."""
        if dz < 0:
            raise ValueError('Descente continue interdite : utiliser les pas')
        self._held = True
        self._clicks = [(dx*LONG, dy*LONG, dz*LONG)]
        self._ask('JOG', self._jog)

    def release(self):
        if self._held:
            self._held = False

    def _jog(self):
        self.state = 'TASK'
        while self._clicks:
            step = self._clicks.pop(0)
            target = [round(p+d, 3) for p, d in zip(self.position, step)]
            if self._held is not None and step[2] > 0 and self.zeroed['Z']:
                target[2] = min(target[2], max(TOP, self.position[2]))
            if self._held is not None:
                for k, axis in enumerate('XY'):
                    if self.zeroed[axis] and step[k]:
                        target[k] = max(-SPAN, min(SPAN, target[k]))
            self._allowed(target)
            if step[2] < 0:
                # A probing move: the controller itself stops on contact, without alarm.
                yield from self._send(f'G38.3 Z{target[2]:.3f} F{DOWN_FEED if step[2] < -.05 else TOUCH}')
                yield from self._still()
                self.floor = self.status.machine[2]
                if self.probed and self.probed[1]:
                    self._clicks.clear()
                    self.notice = 'Contact : descente arrêtée'
                continue
            words = ''.join(f' {a}{v:.3f}' for a, v, d in zip('XYZ', target, step) if d)
            yield from self._send(f'$J=G90 G21{words} F{UP_FEED if step[2] else XY_FEED}')
            seen, cancelled = self._fresh, False
            while self._fresh < seen+2 or self.status.state != 'Idle':
                if self._held is False and not cancelled:
                    self.link.write(grbl.JOG_CANCEL)
                    seen, cancelled = self._fresh, True
                yield
        self._held = None

    def _still(self):
        """Two fresh reports: the last one was asked after the end of the move."""
        seen = self._fresh
        while self._fresh < seen+2 or self.status.state != 'Idle':
            yield

    def _move(self, x=None, y=None, z=None, feed=None):
        target = [p if v is None else v for p, v in zip(self.position, (x, y, z))]
        self._allowed(target)
        words = ''.join(f' {a}{v:.3f}' for a, v in zip('XYZ', (x, y, z)) if v is not None)
        yield from self._send(('G0' if feed is None else 'G1')+words+(f' F{feed:g}' if feed else ''))
        yield from self._settle()
        self._expect(target)

    # Zero.
    def zero(self, axes):
        self._ask('ZERO', lambda: self._zero(axes))

    def _zero(self, axes, height=0.0):
        self.state = 'TASK'
        yield from self._send('G21 G90 G54')
        yield from self._send('G10 L20 P1'+''.join(f' {a}{height if a == "Z" else 0:.3f}' for a in axes))
        self._offset, seen = None, self._fresh
        while self._offset is None or self._fresh < seen+2:
            yield
        for a in axes:
            if abs(self.position['XYZ'.index(a)]-(height if a == 'Z' else 0)) > NEAR:
                raise Refused('Zéro non confirmé par la CNC')
            self.zeroed[a] = True
        self.known_z = self.zeroed['Z']
        self._stale(axes)
        self.notice = 'Zéro enregistré'

    def _stale(self, axes):
        """Another X or Y drops the map. Another Z keeps it, to be checked on three points."""
        if set(axes) & set('XY'):
            self.scan = None
        elif self.scan and self.scan['status'] == 'DONE':
            self.scan['status'] = 'CHECK'

    def forget(self, axes='Z'):
        """Tool or board changed: the zero must be made again."""
        if self.busy:
            raise ValueError('CNC occupée')
        if 'Z' in axes and self.zeroed['Z'] and self.position[2] < LIFT:
            self.floor = self.status.machine[2]
        for a in axes:
            self.zeroed[a] = False
        self._stale(axes)
        self.known_z, self.clip_seen = self.zeroed['Z'], False

    def go_home(self):
        self._ask('HOME', self._home)

    def _home(self):
        """UGS may cross the board at low height. Here Z10 always comes first."""
        self.state = 'TASK'
        if not all(self.zeroed.values()):
            raise Refused(NO_ZERO)
        yield from self._lift()
        yield from self._move(x=0, y=0)
        self.notice = 'Au-dessus du zéro, à Z10'

    def lift(self):
        self._ask('LIFT', self._raise_only)

    def _raise_only(self):
        self.state = 'TASK'
        if not self.zeroed['Z']:
            raise Refused('Z inconnu : monter par pas, puis faire le zéro Z')
        yield from self._lift()

    def _lift(self):
        if self.position[2] < PARK_Z-NEAR:
            yield from self._move(z=PARK_Z)

    # Spindle.
    def spindle(self, on, speed=180, checked=False):
        """checked: the operator confirmed that the clip is off and the tool free."""
        self._ask('SPINDLE', lambda: self._spindle(on, speed, checked))

    def _spindle(self, on, speed, checked):
        self.state = 'TASK'
        if not on:
            yield from self._send('M5')
            self.spinning = False
            self.notice = 'Broche arrêtée'
            return
        if self.contact:
            raise Refused('Retirer la pince de sonde avant de lancer la broche')
        if not checked:
            raise Refused('Confirmer que la pince est retirée et la fraise libre')
        if not 1 <= speed <= 1000:
            raise Refused('Consigne de broche entre 1 et 1000')
        if self.zeroed['Z'] and self.position[2] < LIFT-NEAR:
            raise Refused('Monter Z au-dessus de 1 mm avant de lancer la broche')
        yield from self._send(f'M3 S{speed:g}')
        self.spinning, self.clip_seen = True, False
        yield from self._send(f'G4 P{SPIN:g}', SPIN)
        self.notice = 'Broche en marche'

    def feed(self, way):
        """Slower or back to normal during a cut. Never faster than the program."""
        if self.state in ('RUN', 'DRAIN') and (way < 0 and self.factor > .5 or way > 0 and self.factor < 1 or way == 0):
            self.link.write({-1: grbl.FEED_DOWN, 0: grbl.FEED_100, 1: grbl.FEED_UP}[way])

    # Probe.
    def _ready_to_probe(self):
        if self.spinning:
            raise Refused('Arrêter la broche avant de palper')
        if self.contact:
            raise Refused(CONTACT)
        if not self.clip_seen:
            raise Refused(NO_CLIP)

    def _touch(self, low, feed):
        """Work height of the contact. G38.3 raises no alarm when nothing is found."""
        self.probed = None
        yield from self._send(f'G38.3 Z{low:.3f} F{feed:g}')
        yield from self._still()
        self.floor = self.status.machine[2]
        if self.probed is None:
            raise Refused('Réponse de sonde absente')
        where, found = self.probed
        if not found:
            raise Refused('Aucun contact trouvé. Contrôler la pince et la hauteur.')
        return where[2]-self._offset[2]

    def _up(self, z):
        """Straight up from a contact."""
        yield from self._send(f'G0 Z{z:.3f}')
        yield from self._settle()
        if self.contact:
            raise Refused('Contact toujours fermé après la remontée. Contrôler la pince.')

    def probe_zero(self, reach=12.0):
        """Z zero by two touches, like UGS, but refused when they disagree."""
        self._ask('PROBE_Z', lambda: self._probe_zero(reach))

    def _probe_zero(self, reach):
        self.state = 'TASK'
        self._ready_to_probe()
        yield from self._send('G21 G90 G54')
        first = yield from self._touch(self.position[2]-reach, SEEK)
        yield from self._up(first+1)
        slow = []
        for _ in range(3):
            slow.append((yield from self._touch(first-.5, TOUCH)))
            yield from self._up(slow[-1]+1)
            if len(slow) > 1 and abs(slow[-1]-slow[-2]) <= .02:
                break
        else:
            raise Refused('Contacts différents : fraise, pince ou plaque instable. Zéro non modifié.')
        level = (slow[-1]+slow[-2])/2
        yield from self._zero('Z', self.position[2]-level)
        yield from self._move(z=PARK_Z)
        self.notice = 'Zéro Z fait par deux contacts concordants'

    def autolevel(self, settings, resume=False):
        """Height map with the grid of the kit. settings: autoLevelSettings of the kit."""
        if resume and not (self.scan and self.scan['points']):
            raise ValueError('Aucun relevé à reprendre')
        if not resume:
            self.scan = dict(settings=settings, order=grid(settings), points={}, doubtful={}, again=[], status='')
        self._ask('SCAN', lambda: self._autolevel(resume))

    def _autolevel(self, resume):
        self.state = 'TASK'
        scan = self.scan
        s = scan['settings']
        scan['status'] = 'RUN'
        if not all(self.zeroed.values()):
            raise Refused(NO_ZERO)
        self._ready_to_probe()
        yield from self._send('G21 G90 G54')
        measure = self._measure
        yield from self._lift()
        order = scan['order']
        control = order[0]
        if resume:
            again = yield from measure(*control)
            if abs(again-scan['points'][control]) > SAME:
                raise Refused('Le premier point a bougé : refaire le zéro et tout le palpage')
        for node in order:
            if node not in scan['points']:
                scan['points'][node] = yield from measure(*node)
        # A lonely spike is nearly always a false contact: measure it again, keep the median.
        tries = {}
        while True:
            left = {n: d for n, d in suspects(scan['points']).items() if len(tries.get(n, ())) < RETRIES+1}
            if not left:
                break
            for node in left:
                tries.setdefault(node, [scan['points'][node]]).append((yield from measure(*node)))
                if node not in scan['again']:
                    scan['again'].append(node)
                scan['points'][node] = median(tries[node])
        # Worn or slipping tool, lost steps, board moving: the first point tells.
        last = yield from measure(*control)
        yield from self._up(PARK_Z)
        scan['drift'] = last-scan['points'][control]
        scan['doubtful'] = suspects(scan['points'])
        if abs(scan['drift']) > SAME:
            scan['status'] = 'DRIFT'
            raise Refused('Le premier point a changé pendant le palpage. Contrôler la fraise, la pince et les brides.')
        if scan['doubtful']:
            scan['status'] = 'DOUBT'
            raise Refused('Points toujours douteux après nouvelles mesures. Nettoyer la plaque et la pince.')
        scan['status'] = 'DONE'
        self.notice = 'Palpage accepté'

    def _measure(self, x, y):
        s = self.scan['settings']
        travel = max(LIFT, s['maxZ'])
        if self.position[2] < travel-NEAR:
            yield from self._up(travel)
        yield from self._send(f'G0 X{x:.3f} Y{y:.3f}')
        z = yield from self._touch(s['minZ'], min(max(s['probeSpeed'], 1), SEEK))
        if not s['minZ'] <= z <= s['maxZ']:
            raise Refused('Mesure hors limites')
        yield from self._send(f'G0 Z{travel:.3f}')
        return z

    def check(self):
        """New tool or new Z zero: three points tell whether the map still holds."""
        if not (self.scan and self.scan['status'] in ('DONE', 'CHECK')):
            raise ValueError('Aucun relevé à contrôler')
        self._ask('CHECK', self._check)

    def _check(self):
        self.state = 'TASK'
        if not all(self.zeroed.values()):
            raise Refused(NO_ZERO)
        self._ready_to_probe()
        self.scan['status'] = 'CHECK'
        yield from self._send('G21 G90 G54')
        yield from self._lift()
        order = self.scan['order']
        gaps = []
        for node in (order[0], order[len(order)//2], order[-1]):
            gaps.append((yield from self._measure(*node))-self.scan['points'][node])
        yield from self._up(PARK_Z)
        self.scan['gaps'] = gaps
        if max(map(abs, gaps)) <= .03:
            self.scan['status'] = 'DONE'
            self.notice = 'Relevé toujours valable'
        elif max(gaps)-min(gaps) <= .03:
            raise Refused('Même écart sur les trois points : refaire seulement le zéro Z')
        else:
            raise Refused('Écarts différents : la plaque a bougé, refaire le zéro et le palpage')

    # Outline of the program, in the air.
    def outline(self, program):
        self._ask('OUTLINE', lambda: self._outline(program))

    def _outline(self, program):
        self.state = 'TASK'
        if not all(self.zeroed.values()):
            raise Refused(NO_ZERO)
        if self.spinning:
            raise Refused('Arrêter la broche avant le tour de la carte')
        yield from self._lift()
        (x0, y0), (x1, y1) = program.low[:2], program.high[:2]
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)):
            yield from self._move(x=x, y=y, feed=XY_FEED)
        self.notice = 'Tour terminé à Z10 : la zone est libre si rien n’a touché'

    # Console.
    def command(self, text, checked=False):
        """Reading is free. Moves and spindle follow the same rules as the buttons."""
        code = re.sub(r'\s+', '', text).upper()
        if code in READ:
            self._ask('CONSOLE', lambda: self._plain(code))
            return
        if code == 'M5':
            return self.spindle(False)
        words = WORD.findall(code)
        values = dict(words)
        if code and ''.join(a+b for a, b in words) == code and len(values) == len(words):
            values = {a: float(b) for a, b in values.items()}
            if values.get('M') == 3 and set(values) == {'M', 'S'}:
                return self.spindle(True, values['S'], checked)
            if values.get('G') in (0, 1) and set(values) <= set('GXYZF') and set(values) & set('XYZ'):
                if values['G'] == 1 and not 0 < values.get('F', 0) <= 1000:
                    raise ValueError('Ajouter une avance F entre 1 et 1000')
                return self._ask('CONSOLE', lambda: self._typed(values))
        raise ValueError('Commande refusée. Permis : $$, $#, $G, $I, $N, G0, G1, M3 S…, M5.')

    def _plain(self, text):
        self.state = 'TASK'
        yield from self._send(text)

    def _typed(self, v):
        self.state = 'TASK'
        z = v.get('Z')
        if set(v) & set('XY') and not all(self.zeroed.values()):
            raise Refused(NO_ZERO)
        if z is not None and z < self.position[2] and set(v) & set('XY'):
            raise Refused('Descente en biais refusée : X et Y d’abord, Z ensuite')
        yield from self._send('G21 G90 G54')
        if z is not None and z < self.position[2]:
            self._allowed((*self.position[:2], z))
            yield from self._send(f'G38.3 Z{z:.3f} F{min(v.get("F", DOWN_FEED), DOWN_FEED):g}')
            yield from self._still()
            self.floor = self.status.machine[2]
            if self.probed and self.probed[1]:
                self.notice = 'Contact : descente arrêtée'
        else:
            yield from self._move(v.get('X'), v.get('Y'), z, v.get('F') if v['G'] else None)

    # Alarm.
    def _alarm(self):
        """An alarm at the connection waits for the operator instead of ending."""
        self.state, self.locked = 'LOCKED', True
        while not self._unlocking:
            yield
        self._unlocking = False
        yield from self._send('$X')
        yield from self._still()
        self.state, self.locked = 'CONNECTING', False

    _unlocking = False

    def unlock(self):
        """Zeros stay unknown after an alarm: they must be made again."""
        if self.state == 'LOCKED':
            self._unlocking = True


def axis(low, high, step):
    count = math.ceil((high-low)/step-1e-9)+1
    return [round(min(high, low+k*step), 4) for k in range(count)]


def grid(s):
    """Zigzag, same nodes as UGS and FIKA."""
    ys = axis(s['minY'], s['maxY'], s['stepResolution'])
    return [(x, y) for k, x in enumerate(axis(s['minX'], s['maxX'], s['stepResolution']))
            for y in (ys if k % 2 == 0 else ys[::-1])]

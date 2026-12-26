"""Send a program to GRBL, one confirmed line at a time.

No port is opened here: the caller gives an object with write(bytes) and
read(): the virtual CNC, or the real port held by driver.py. Nothing blocks and nothing
sleeps: tick(now) does the work which is due, so a test can run hours of
machining in seconds.

Design taken from the Sender and Workflow split of cncjs (MIT, Cheton Wu), the
send-response method recommended by GRBL, and the rules read in Universal
Gcode Sender 2.1.27 (GPL-3.0-or-later, Will Winder). Written for UndA.
"""
from collections import deque
import math
from . import grbl
from .gcode import WORD, move_seconds

POLL = .2          # Seconds between status requests.
SILENCE = 2.0      # No answer at all.
LOST_OK = 3.0      # Idle, but the line was never confirmed.
SPIN = 3.0         # Same dwell as the kits.
PARK_Z = 10.0
NEAR = .005        # mm. One step is 0.00125 mm, reports have three decimals.
LEAD = 3.0         # Seconds of moves given in advance: a pause stays short, the cut stays smooth.
RETURN_FEED, FINAL_FEED, FINAL_GAP = 100, 20, 1.0

FAULTS = {
    'CABLE': ('Liaison USB perdue', 'La CNC finit les mouvements déjà reçus et la broche peut tourner. Utiliser l’arrêt d’urgence. Le zéro doit être contrôlé avant toute reprise.'),
    'SILENT': ('La CNC ne répond plus', 'La broche peut encore tourner. Utiliser l’arrêt d’urgence, puis contrôler le zéro.'),
    'LOST_OK': ('Une ligne n’a pas été confirmée', 'Envoi arrêté. Ne pas relancer ce fichier avant d’avoir compris la cause.'),
    'REFUSED': ('La CNC a refusé une ligne', 'Le reste du parcours n’a pas été envoyé.'),
    'ALARM': ('Alarme de la CNC', 'Position à considérer comme perdue. Refaire le zéro et le palpage.'),
    'REBOOT': ('La CNC a redémarré', 'Position perdue. Refaire le zéro et le palpage.'),
    'POSITION': ('Position inattendue', 'La fraise n’est pas là où le parcours la prévoit. Contrôler le zéro.'),
    'SETTINGS': ('Réglages de CNC différents', 'Ce ne sont pas les réglages connus de l’atelier. Rien n’a été envoyé.'),
    'VERSION': ('Programme de CNC non reconnu', 'UndA attend GRBL 1.1. Rien n’a été envoyé.'),
    'LOCKED': ('CNC verrouillée', 'Une alarme est en cours. Chercher la cause, déverrouiller, puis refaire le zéro.'),
    'ENGINE': ('Le moteur d’UndA s’est arrêté', 'La broche peut encore tourner. Utiliser l’arrêt d’urgence, puis refaire le zéro.'),
    'PORT': ('Port non disponible', 'Contrôler le câble USB et fermer UGS. Rien n’a été envoyé.'),
    'NOT_READY': ('CNC non prête', 'Elle doit être immobile et sans alarme.'),
}


class Track:
    """Where the tool is among the moves already sent, from the reported position."""

    def __init__(self):
        self.moves = deque()        # [line index, start, end, seconds]
        self.done = 0.0             # Share of the first move.
        self.index = 0              # Line under the tool.
        self.seen = None

    def add(self, index, path, motion, feed):
        for a, b in zip(path, path[1:]):
            if None not in a and None not in b:
                self.moves.append((index, a, b, move_seconds((a, b), motion, feed)))

    def follow(self, position, now, idle):
        if idle:
            if self.moves:
                self.index = self.moves[-1][0]
            self.moves.clear()
            self.done, self.seen = 0.0, now
            return
        if self.seen is None:
            self.seen = now
        # The tool cannot be further than the elapsed time allows. This keeps
        # the right pass when two passes follow the same line.
        budget, spent, best = (now-self.seen)*1.2+.1, 0.0, None
        for n, (_, a, b, seconds) in enumerate(self.moves):
            d = [q-p for p, q in zip(a, b)]
            size = sum(x*x for x in d)
            s = sum((v-p)*x for v, p, x in zip(position, a, d))/size if size else 1.0
            s = min(1.0, max(self.done if n == 0 else 0.0, s))
            reach = spent+(s-(self.done if n == 0 else 0.0))*seconds
            if reach > budget and best is not None:
                break
            if math.dist(position, [p+x*s for p, x in zip(a, d)]) < .02 and reach <= budget:
                best = n, s
            spent += seconds*(1-(self.done if n == 0 else 0.0))
            if spent > budget:
                break
        if best:
            for _ in range(best[0]):
                self.moves.popleft()
            self.done, self.seen = best[1], now
            self.index = self.moves[0][0]

    @property
    def seconds(self):
        return sum(m[3] for m in self.moves)-(self.done*self.moves[0][3] if self.moves else 0)


class Fault(Exception):
    def __init__(self, kind, detail=''):
        super().__init__(kind)
        self.kind, self.detail = kind, detail


class Stop(Exception):
    pass


class Refused(Exception):
    """An action that ends safely: the message is for the operator, the CNC stays ready."""


class Sender:
    """States: CONNECTING READY RUN OPERATOR DRAIN RAISE PARKED RETURN STOPPING STOPPED DONE FAULT
    TASK is a short action of the control desk, see station.py."""

    def __init__(self, link, profile=None):
        self.link = link
        self.profile = profile or grbl.PROFILE
        self.differences = {}       # Setting: (expected, read), when the connection refuses them.
        self._talk = False          # Nothing is written while the board may be starting.
        self.state, self.fault = 'CONNECTING', None
        self.program = None
        self.confirmed = 0          # Lines accepted by the controller.
        self.position = None        # Work coordinates.
        self.status = None
        self.spinning = False       # Last state requested or reported off.
        self.message = ''
        self.raised = False         # Tool known to be up after a stop or a fault.
        self.journal = []           # (time, sent text), latest thousand.
        self.traffic = deque(maxlen=400)   # (time, '>' or '<', text) for the console.
        self.known_z = True         # False: Z10 has no meaning yet.
        self.probed = None          # Latest contact, machine coordinates, and success.
        self.factor = 1.0           # Feed override read back from the controller.
        self.notice = ''            # Result of the latest short action.
        self._next = None
        self.track = Track()
        self._offset = None
        self._settings, self._version = {}, ''
        self._buffer = b''
        self._reply = self._waiting = None
        self._sent_at = self._allow = 0.0
        self._quiet = None
        self._pause = self._play = self._booted = False
        self._expect_boot = True
        self._fresh = 0
        self._now = self._heard = self._asked = None
        self._work = self._main()

    # Operator requests.
    def start(self, program):
        if self.state not in ('READY', 'DONE', 'STOPPED'):
            raise ValueError('CNC non prête')
        self.program, self.confirmed, self.raised = program, 0, False
        self._pause = self._play = False
        self._next, self.state = self._job, 'STARTING'

    def pause(self):
        """Finish the planned moves, raise the tool, then stop the spindle."""
        if self.state == 'RUN':
            self._pause = True

    def play(self):
        if self.state in ('PARKED', 'OPERATOR'):
            self._play = True

    def stop(self):
        """End of this job. Fast hold, then the tool is raised if the position is still known."""
        if self.state in ('RUN', 'OPERATOR', 'DRAIN', 'RAISE', 'PARKED', 'RETURN', 'TASK'):
            self._throw(Stop())

    @property
    def busy(self):
        return self.state not in ('CONNECTING', 'READY', 'DONE', 'STOPPED', 'FAULT')

    # Clock.
    def tick(self, now):
        if self._now is None:
            self._heard, self._asked = now, now-POLL
        self._now = now
        if self.state == 'FAULT':
            return
        try:
            self._receive()
            if self._talk and now-self._asked >= POLL-1e-9:
                self._asked = now
                self.link.write(grbl.STATUS)
        except (OSError, ConnectionError):
            self._throw(Fault('CABLE'))
            return
        if self._talk and now-self._heard > SILENCE:
            self._throw(Fault('SILENT'))
            return
        self._step(lambda: next(self._work))

    def _throw(self, error):
        self._step(lambda: self._work.throw(error))

    def _step(self, resume):
        if self.state == 'FAULT':   # The first cause stays displayed.
            return
        try:
            resume()
        except StopIteration:
            pass
        except (Fault, OSError, ConnectionError) as exc:
            self.fault = exc if isinstance(exc, Fault) else Fault('CABLE')
            self.state = 'FAULT'

    def _receive(self):
        data = self.link.read()
        if not data:
            return
        self._heard = self._now
        *lines, self._buffer = (self._buffer+data).split(b'\n')
        if len(self._buffer) > 4096:
            raise ConnectionError('données illisibles')
        for raw in lines:
            self._line(raw.decode('ascii', 'replace').strip())

    def _line(self, line):
        if line == 'ok':
            if self._waiting is not None:
                self._reply = 'ok'
            return
        if line.startswith('<'):
            report = grbl.status(line)
            if report:
                self._offset = report.offset or self._offset
                self.factor = report.override/100 if report.override else self.factor
                self.status = report
                self._fresh += 1
                if self._offset:
                    self.position = tuple(a-b for a, b in zip(report.machine, self._offset))
                    # Idle with a line still on its way means it has not started yet.
                    self.track.follow(self.position, self._now, report.state == 'Idle' and self._waiting is None)
                if report.state != 'Idle':
                    self._quiet = None
                elif self._quiet is None:
                    self._quiet = self._now
            return
        if line:
            self.traffic.append((self._now, '<', line))
        self.probed = grbl.probe(line) or self.probed
        found = grbl.code(line)
        if found and found[0] == 'error':
            if self._waiting is not None:
                self._reply = found[1]
        elif found:
            self._throw(Fault('ALARM', grbl.ALARMS.get(found[1], str(found[1]))))
        elif line.startswith('[VER:'):
            self._version = line[5:].split('.20')[0].split(':')[0]
        elif line.startswith('Grbl '):
            self._version = line.split()[1]
            self._booted = True
            if not self._expect_boot:
                self._throw(Fault('REBOOT'))
        elif grbl.setting(line):
            key, value = grbl.setting(line)
            self._settings[key] = value

    # Sequences. Each yield gives the hand back until the next tick.
    def _send(self, text, allow=0.0):
        """One line in flight, never more. Returns once the controller confirmed it."""
        self._reply, self._waiting = None, text
        self._sent_at, self._allow, self._quiet = self._now, allow, None
        self.journal.append((self._now, text))
        self.traffic.append((self._now, '>', text))
        del self.journal[:-1000]
        self.link.write(text.encode('ascii')+b'\n')
        while self._reply is None:
            yield
            if self._reply is None and self._quiet is not None and self._now-self._quiet > allow+LOST_OK:
                raise Fault('LOST_OK', text)
        reply, self._reply, self._waiting = self._reply, None, None
        if reply != 'ok':
            raise Fault('REFUSED', f'{text} · {grbl.ERRORS.get(reply, "erreur "+str(reply))}')

    def _settle(self):
        """The short dwell is confirmed only when every planned move is finished."""
        yield from self._send('G4 P0.01')
        seen = self._fresh
        while self._fresh < seen+2 or self.status.state != 'Idle':
            yield

    def _expect(self, target):
        if any(b is not None and abs(a-b) > NEAR for a, b in zip(self.position, target)):
            raise Fault('POSITION', ' '.join(f'{v:.3f}' for v in self.position))

    def _wait_boot(self, seconds):
        limit = self._now+seconds
        while not self._booted and self._now < limit:
            yield
        return self._booted

    def _connect(self):
        # A character received by the loader of the board could delay its start.
        if not (yield from self._wait_boot(2.5)):
            self.link.write(b'\r\n')
            self._version = ''
        self._talk, self._heard, self._asked = True, self._now, self._now-POLL
        self._reply = self._waiting = None
        self._expect_boot = False
        limit = self._now+10
        while self.status is None or self._offset is None:
            if self._now > limit:   # Work position reported instead of machine position.
                raise Fault('SETTINGS', '$10')
            yield
        if self.status.state == 'Alarm':
            yield from self._alarm()
        if self.status.state != 'Idle':
            raise Fault('NOT_READY', self.status.state)
        if not self._version:       # The board did not restart when the port was opened.
            yield from self._send('$I')
        if not self._version.startswith('1.1'):
            raise Fault('VERSION', self._version)
        yield from self._send('$$')
        self.differences = {k: (v, self._settings.get(k)) for k, v in self.profile.items() if self._settings.get(k) != v}
        if self.differences:
            raise Fault('SETTINGS', ' '.join(f'${k}' for k in self.differences))

    def _alarm(self):
        raise Fault('NOT_READY', 'Alarm')
        yield

    def _main(self):
        yield from self._connect()
        self.state = 'READY'
        while True:
            while self.state != 'STARTING':
                yield
            try:
                work, self._next = self._next, None
                yield from work()
                self.state = 'DONE' if work == self._job else 'READY'
            except Refused as refused:
                self.notice, self.state = str(refused), 'READY'
                self.traffic.append((self._now, '!', str(refused)))
            except Stop:
                yield from self._halt()
                self.state = 'STOPPED'
            except Fault as fault:
                if fault.kind in ('REFUSED', 'LOST_OK'):
                    # The controller still answers and did not move further: leave the copper.
                    self.state = 'STOPPING'
                    self._waiting = self._reply = None
                    try:
                        yield from self._halt()
                    except Fault as other:
                        fault.detail += ' · '+FAULTS[other.kind][0]
                raise fault

    def _job(self):
        if self.status.state != 'Idle':
            raise Fault('NOT_READY', self.status.state)
        self.state = 'RUN'
        where = [None, None, None]
        motion, feed, speed, spindle = None, 0.0, 0.0, False
        self.track = Track()
        for index, line in enumerate(self.program.lines):
            for code, path in self._pieces(line):
                while path and not self._pause and self.track.seconds > LEAD*self.factor:
                    yield
                if self._pause:
                    yield from self._park(where, motion, feed, speed, spindle)
                if line.stop:
                    yield from self._operator(line)
                else:
                    self.track.add(index, path, line.motion, line.feed)
                    yield from self._send(code, line.dwell)
                if path:
                    where, motion, feed = list(path[-1]), line.motion, line.feed
            self.confirmed = index+1
            feed, speed = line.feed, line.speed
            spindle = self.spinning = line.spindle
        self._pause = False
        yield from self._settle()
        self._expect(where)

    def _pieces(self, line):
        """Cut long feeds in parts, same geometry, so that a pause can act between them."""
        count = math.ceil(line.seconds/LEAD) if line.motion and None not in line.path[0] else 1
        if line.motion in (2, 3):
            count = min(count, len(line.path)-1)
        if count < 2:
            return [(line.code, line.path)]
        words = {n: float(v) for n, v in WORD.findall(line.code) if n in 'IJ'}
        tail = f' F{line.feed:g}'+(f' S{line.speed:g}' if 'S' in line.code else '')
        path, pieces = line.path, []
        if line.motion == 1:
            a, b = path
            path = [a]+[tuple(round(p+(q-p)*k/count, 4) for p, q in zip(a, b)) for k in range(1, count)]+[b]
            cuts = range(count+1)
        else:
            centre = path[0][0]+words.get('I', 0.0), path[0][1]+words.get('J', 0.0)
            cuts = [round(k*(len(path)-1)/count) for k in range(count+1)]
        for m, n in zip(cuts, cuts[1:]):
            text = f'G{line.motion}'+''.join(f' {a}{v:.4f}' for a, v in zip('XYZ', path[n]))
            if line.motion != 1:
                # Start as the controller knows it, four decimals.
                x, y = (round(v, 4) for v in path[m][:2])
                text += f' I{centre[0]-x:.4f} J{centre[1]-y:.4f}'
            pieces.append((text+tail, tuple(path[m:n+1])))
        return pieces

    def _operator(self, line):
        """M0 of the kit: the controller waits, spindle state unchanged, until Play."""
        self._reply, self._waiting = None, line.code
        self.journal.append((self._now, line.code))
        self._play = self._pause = False
        self.link.write(line.code.encode()+b'\n')
        while not (self.status.state == 'Hold' and self.status.detail == '0'):
            yield
        self.message, self.state = line.note, 'OPERATOR'
        while not self._play:
            yield
        self._play, self.state, self._quiet = False, 'RUN', None
        self.link.write(grbl.RESUME)
        began = self._now
        while self._reply is None:
            yield
            if self._reply is None and self._now-began > LOST_OK:
                raise Fault('LOST_OK', line.code)
        reply, self._reply, self._waiting = self._reply, None, None
        if reply != 'ok':
            raise Fault('REFUSED', line.code)

    def _park(self, where, motion, feed, speed, spindle):
        self._pause = self._play = False
        self.state = 'DRAIN'
        yield from self._settle()
        self._expect(where)
        home = self.position
        self.state = 'RAISE'
        if home[2] < PARK_Z:
            yield from self._send(f'G0 Z{PARK_Z:.3f}')
        if spindle:
            yield from self._send('M5')
            self.spinning = False
            yield from self._send(f'G4 P{SPIN:g}', SPIN)
        yield from self._settle()
        park = (home[0], home[1], max(home[2], PARK_Z))
        self._expect(park)
        self.raised, self.state = True, 'PARKED'
        while not self._play:
            yield
        self._play, self.state = False, 'RETURN'
        self._expect(park)
        if spindle:
            yield from self._send(f'M3 S{speed:g}')
            self.spinning = True
            yield from self._send(f'G4 P{SPIN:g}', SPIN)
        self.raised = False
        if home[2] < PARK_Z:
            z = home[2] if where[2] is None else where[2]
            if z+FINAL_GAP < PARK_Z:
                yield from self._send(f'G1 Z{z+FINAL_GAP:.4f} F{RETURN_FEED}')
            yield from self._send(f'G1 Z{z:.4f} F{FINAL_FEED}')
        # Exact modes of the program before the pause. Arcs are always explicit.
        yield from self._send(('G0' if motion == 0 else 'G1')+f' F{feed or RETURN_FEED:g}')
        yield from self._settle()
        self._expect(where)
        self.state = 'RUN'

    def _halt(self):
        """Hold, reset once immobile, then raise. A reset while moving would lose the position."""
        self.state = 'STOPPING'
        self.link.write(grbl.HOLD)
        limit = self._now+5
        seen = self._fresh
        # A hold ends a jog by itself: the CNC is then simply still.
        while self._fresh < seen+2 or (self.status.state, self.status.detail) not in (('Hold', '0'), ('Idle', '')):
            yield
            if self._now > limit:
                raise Fault('SILENT')
        self._waiting = self._reply = None
        self._booted, self._expect_boot = False, True
        self.link.write(grbl.RESET)
        self.spinning = False
        if not (yield from self._wait_boot(3)):
            raise Fault('SILENT')
        self._expect_boot = False
        seen = self._fresh
        while self._fresh < seen+2:
            yield
        if self.status.state != 'Idle':
            raise Fault('ALARM', self.status.state)
        here = self.position
        yield from self._send('G21 G90 G54')
        if not self.known_z:
            return
        if here[2] < PARK_Z:
            yield from self._send(f'G0 Z{PARK_Z:.3f}')
        yield from self._settle()
        self._expect((here[0], here[1], max(here[2], PARK_Z)))
        self.raised = True


def simulate(sender, cnc, seconds, step=.01):
    """Advance both by the same virtual time."""
    for _ in range(round(seconds/step)):
        cnc.advance(step)
        sender.tick(cnc.time)

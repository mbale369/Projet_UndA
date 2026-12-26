"""Virtual GRBL 1.1f. Same rules as the controller, in memory, no port.

Behaviour follows the public GRBL sources: 128-byte receive buffer, 15 planned
moves, trapezoidal speeds, junction speed, feed hold, and position lost when a
reset interrupts a move. Not modelled: missed steps, cutting forces, electrical
noise on the probe, except the false contacts asked by a test.
"""
from collections import deque
import math
from .gcode import WORD, RAPID, arc
from .grbl import REALTIME, RX_SIZE, PLANNER, PROFILE

ACCELERATION, JUNCTION = 30.0, .01
WELCOME = "\r\nGrbl 1.1f ['$' for help]\r\n"


class Unplugged(ConnectionError):
    pass


class Block:
    __slots__ = ('start', 'end', 'unit', 'length', 'speed', 'accel', 'entry', 'probe', 'feed', 'limit')

    def __init__(self, start, end, speed, previous, probe=False):
        self.probe = probe
        d = [b-a for a, b in zip(start, end)]
        self.start, self.end = start, end
        self.length = math.hypot(*d)
        self.unit = [x/self.length for x in d]
        top = max(map(abs, self.unit))
        self.limit = min(r/60/abs(u) for r, u in zip(RAPID, self.unit) if abs(u) > 1e-9)
        self.feed = bool(speed)
        self.speed = min(speed, self.limit) if speed else self.limit
        self.accel = ACCELERATION/top
        self.entry = 0.0
        if previous:
            cos = -sum(a*b for a, b in zip(previous.unit, self.unit))
            if cos < -.999999:
                limit = math.inf
            elif cos > .999999:
                limit = 0.0
            else:
                half = math.sqrt(.5*(1-cos))
                limit = math.sqrt(ACCELERATION*JUNCTION*half/(1-half))
            self.entry = min(limit, previous.speed, self.speed)

    def at(self, s):
        return tuple(a+u*s for a, u in zip(self.start, self.unit)) if s < self.length else self.end


class VirtualCNC:
    def __init__(self, offset=(-40.0, 15.0, -16.0), start=(0.0, 0.0, 10.0), copper=None):
        self.settings = {0: 10, 1: 25, 2: 0, 3: 2, 4: 0, 5: 0, 6: 0, 10: 1, 11: .01, 12: .002,
                         23: 0, 24: 25, 25: 500, 26: 250, 27: 1, 31: 0, 130: 200, 131: 200, 132: 200, **PROFILE}
        self.offset = offset
        self.machine = tuple(a+b for a, b in zip(start, offset))
        self.time = 0.0
        self.plugged, self.frozen, self.powered = True, False, True
        self.lose_ok = self.damage = False
        self.overflow = 0
        self.lost_position = False
        self.unsafe = []          # Moves in the material while the spindle is off.
        zero = tuple(offset)
        # Copper height in work coordinates of the first zero, then fixed to the machine.
        self.surface = (lambda x, y: copper(x-zero[0], y-zero[1])+zero[2]) if copper else (lambda x, y: zero[2])
        self.clip = True          # Probe clip on the tool.
        self.touching = False     # Clip held on the copper by hand.
        self.false_contact = lambda x, y: 0.0   # Extra height seen by the probe.
        self.contacts = 0
        self.margin = .5          # Below this height, moving without the spindle is a fault.
        self.out = bytearray()
        self._boot()

    # What really happens, for tests and drawing. The sender never reads this.
    @property
    def work(self):
        return tuple(a-b for a, b in zip(self.machine, self.offset))

    @property
    def spinning(self):
        return self.powered and self.spindle and not self.spindle_stopped

    @property
    def contact(self):
        return self.clip and (self.touching or self.machine[2] <= self.surface(*self.machine[:2])+1e-9)

    # Cable side.
    def write(self, data):
        if not self.plugged:
            raise Unplugged('câble USB débranché')
        if not self.powered:
            return
        for byte in data:
            if byte in REALTIME:
                self._realtime(byte)
            elif len(self.rx) >= RX_SIZE-1:
                self.overflow += 1
            else:
                self.rx.append(byte)

    def read(self):
        if not self.plugged:
            raise Unplugged('câble USB débranché')
        data = bytes(self.out)
        self.out.clear()
        return b'' if self.frozen else data

    # Failures.
    def unplug(self):
        """The controller keeps running what it already received."""
        self.plugged = False

    def cut_power(self):
        self.powered = False
        self.queue.clear()
        self.motion = self.task = None
        self.spindle = False
        self.lost_position = True

    def reboot(self):
        """Opening the port usually restarts this kind of board: origin forgotten."""
        self.lost_position = True
        self.machine = (0.0, 0.0, 0.0)
        self._boot()

    def _say(self, text):
        self.out += (text+'\r\n').encode()

    def _boot(self, alarm=False):
        self.rx = bytearray()
        self.queue = deque()
        self.motion = self.task = None
        self.condition = None
        self.state = 'Alarm' if alarm else 'Idle'
        self.hold = None
        self.spindle = self.spindle_stopped = False
        self.speed, self.feed, self.modal = 0.0, 0.0, 0
        self.velocity = 0.0
        self.factor = 1.0
        self.found = None
        self.planned = self.machine
        self.reports = 0
        self.last = None
        self.out += WELCOME.encode()
        if alarm:
            self._say("[MSG:'$H'|'$X' to unlock]")

    def _realtime(self, byte):
        if byte == 0x3f:
            self._report()
        elif byte == 0x18:
            moving = self.motion is not None and self.hold != 0
            if moving:
                self.lost_position = True
                self._say('ALARM:3')
            self._boot(moving or self.state == 'Alarm')
        elif byte == 0x21 and self.state == 'Jog':
            self._cancel()
        elif byte == 0x21 and self.state in ('Idle', 'Run'):
            self.state, self.hold = 'Hold', 0
            if self.motion:
                self._brake()
        elif byte == 0x7e and self.state == 'Hold' and self.hold == 0:
            self.state, self.hold = 'Idle', None
            self.spindle_stopped = False
            if self.motion:
                self._launch(self.motion['block'], self.motion['s'], 0.0)
        elif byte == 0x85 and self.state == 'Jog':
            self._cancel()
        elif byte in (0x90, 0x91, 0x92):
            percent = 100 if byte == 0x90 else round(self.factor*100)+(10 if byte == 0x91 else -10)
            self.factor = max(10, min(200, percent))/100
            if self.motion and self.hold is None and not self.motion['braking']:
                self._launch(self.motion['block'], self.motion['s'], self.velocity)
        elif byte == 0x9e and self.state == 'Hold' and self.hold == 0 and self.spindle:
            self.spindle_stopped = not self.spindle_stopped

    def _report(self):
        state = 'Run' if self.state == 'Idle' and self.motion else self.state
        text = f'<{state}'+(f':{self.hold}' if state == 'Hold' else '')
        text += '|MPos:'+','.join(f'{v:.3f}' for v in self.machine)
        text += f'|FS:{self.velocity*60:.0f},{self.speed if self.spinning else 0:.0f}'
        text += '|Pn:P' if self.contact else ''
        turn = self.reports % 10
        if turn == 0:
            text += '|WCO:'+','.join(f'{v:.3f}' for v in self.offset)
        elif turn == 1:
            text += f'|Ov:{self.factor*100:.0f},100,100'+('|A:S' if self.spinning else '')
        self.reports += 1
        self._say(text+'>')

    # Motion.
    def _launch(self, block, s, speed):
        """Entry, cruise and exit speeds, with the look-ahead of the planned moves."""
        leave = 0.0
        for later in list(self.queue)[:0:-1]:
            leave = min(later.entry, math.sqrt(leave*leave+2*later.accel*later.length))
        rest, a = block.length-s, block.accel
        top = block.speed if block.probe or not block.feed else min(block.speed*self.factor, block.limit)
        leave = min(leave, top, math.sqrt(speed*speed+2*a*rest))
        peak = min(top, math.sqrt(max(0, (2*a*rest+speed*speed+leave*leave)/2)))
        peak = max(peak, speed, leave)
        up, down = (peak*peak-speed*speed)/(2*a), (peak*peak-leave*leave)/(2*a)
        cruise = max(0.0, rest-up-down)
        t1, t3 = (peak-speed)/a, (peak-leave)/a
        t2 = cruise/peak if peak > 0 else 0.0
        self.motion = dict(block=block, s0=s, s=s, v0=speed, v1=leave, peak=peak, up=up, t1=t1, t2=t2,
                           total=max(t1+t2+t3, 1e-6), t=0.0, braking=False)

    def _cancel(self):
        """Jog or probe interrupted: brake, then forget the rest without losing the position."""
        if self.motion and not self.motion['braking']:
            self._brake()
            self.motion['cancel'] = True

    def _brake(self):
        m = self.motion
        a, v = m['block'].accel, self.velocity
        reach = min(m['block'].length, m['s']+v*v/(2*a))
        self.hold = 1
        self.motion = dict(block=m['block'], s0=m['s'], s=m['s'], v0=v, reach=reach,
                           total=max(v/a, 1e-6), t=0.0, braking=True)

    def _travel(self, dt):
        m, before = self.motion, self.machine
        m['t'] += dt
        t, a = m['t'], m['block'].accel
        ended = t >= m['total']-1e-9
        if m['braking']:
            m['s'] = m['reach'] if ended else min(m['reach'], m['s0']+m['v0']*t-.5*a*t*t)
            self.velocity = 0.0 if ended else m['v0']-a*t
        elif ended:
            m['s'], self.velocity = m['block'].length, m['v1']
        elif t < m['t1']:
            m['s'], self.velocity = m['s0']+m['v0']*t+.5*a*t*t, m['v0']+a*t
        elif t < m['t1']+m['t2']:
            m['s'], self.velocity = m['s0']+m['up']+m['peak']*(t-m['t1']), m['peak']
        else:
            left = m['total']-t
            m['s'] = m['block'].length-m['v1']*left-.5*a*left*left
            self.velocity = m['v1']+a*left
        self.machine = m['block'].at(m['s'])
        if m['block'].probe and not m['braking'] and self.clip:
            x, y, z = self.machine
            level = self.surface(x, y)+self.false_contact(x, y)
            if z <= level:
                self.found = (x, y, min(before[2], level))
                self.contacts += 1
                self._cancel()
                return
        if not self.spinning and not m['block'].probe:
            x, y = self.machine[:2]
            z0, z1 = before[2]-self.surface(*before[:2]), self.machine[2]-self.surface(x, y)
            if min(z0, z1) < self.margin and (z1 < z0-1e-6 or math.dist(before[:2], self.machine[:2]) > 1e-6):
                self.unsafe.append(self.work)
        if not ended:
            return
        if m['braking']:
            if m.get('cancel'):
                self.queue.clear()
                self.motion, self.hold, self.last = None, None, None
                self.velocity = 0.0
                self.planned = self.machine
                self.state = 'Idle' if self.state == 'Jog' else self.state
                return
            self.hold = 0
            return
        self.queue.popleft()
        self.motion = None
        if self.queue:
            self._launch(self.queue[0], 0.0, self.velocity)
        else:
            self.velocity = 0.0
            if self.state == 'Jog':
                self.state = 'Idle'

    def advance(self, dt):
        self.time += dt
        if not self.powered:
            return
        for _ in range(10000):
            self._work()
            moving = self.motion and self.hold != 0
            if moving:
                step = min(dt, self.motion['total']-self.motion['t'])
            else:
                step = dt
            if isinstance(self.condition, float) and self.hold is None:
                step = min(step, self.condition)
                self.condition = self.condition-step
            if moving:
                self._travel(max(step, 0.0))
            dt -= step
            if dt <= 1e-9:
                self._work()
                return
        raise RuntimeError('simulation bloquée')

    # One line at a time, exactly when the controller would accept it.
    def _ready(self):
        c = self.condition
        if c == 'room':
            return len(self.queue) < PLANNER
        if c == 'empty':
            return not self.queue
        if c == 'resume':
            return self.hold is None
        return c is None or c <= 1e-9

    def _work(self):
        while True:
            if self.task is None:
                end = self.rx.find(b'\n')
                if end < 0 or self.hold is not None:
                    return
                line = bytes(self.rx[:end]).decode('ascii', 'replace').strip()
                del self.rx[:end+1]
                if self.damage and line:
                    line, self.damage = line[:1]+'#'+line[1:], False
                self.task, self.condition = self._execute(line), None
            if not self._ready():
                return
            try:
                self.condition = next(self.task)
                if isinstance(self.condition, (int, float)):
                    self.condition = float(self.condition)
            except StopIteration as stop:
                self.task = self.condition = None
                if self.lose_ok:
                    self.lose_ok = False
                else:
                    self._say(stop.value or 'ok')

    def _plan(self, target, speed, probe=False):
        yield 'room'
        if math.dist(self.planned, target) < 1e-6:
            return
        block = Block(self.planned, target, speed, self.last if self.queue else None, probe)
        self.last = block
        self.planned = target
        self.queue.append(block)
        if not self.motion:
            self._launch(block, 0.0, 0.0)
        elif self.hold is None:
            # A new move raises the possible exit speed of the current one.
            self._launch(self.motion['block'], self.motion['s'], self.velocity)

    def _execute(self, line):
        if line.startswith('$'):
            if line == '$$':
                for key, value in sorted(self.settings.items()):
                    self._say(f'${key}={value:.3f}' if key in (11, 12) or key >= 24 and key not in (26, 30, 31, 32)
                              else f'${key}={value:.0f}')
            elif line == '$I':
                self._say('[VER:1.1f.20170801:]')
                self._say('[OPT:V,15,128]')
            elif line == '$#':
                for n in range(6):
                    self._say(f'[G{54+n}:'+','.join(f'{v:.3f}' for v in (self.offset if not n else (0, 0, 0)))+']')
            elif line == '$G':
                self._say(f'[GC:G{self.modal} G54 G17 G21 G90 G94 M{3 if self.spindle else 5} M9 T0 F{self.feed:.0f} S{self.speed:.0f}]')
            elif line.startswith('$J='):
                if self.state not in ('Idle', 'Jog') or (self.motion and self.state != 'Jog'):
                    return 'error:8'
                words = WORD.findall(line[3:].replace(' ', ''))
                v = dict(words)
                if {a+b for a, b in words if a == 'G'} != {'G90', 'G21'} or float(v.get('F', 0)) <= 0 or not set(v) & set('XYZ'):
                    return 'error:16'
                target = tuple(float(v[a])+o if a in v else p for a, o, p in zip('XYZ', self.offset, self.planned))
                yield from self._plan(target, float(v['F'])/60)
                if self.queue:
                    self.state = 'Jog'
            elif line == '$X':
                if self.state == 'Alarm':
                    self.state = 'Idle'
                    self._say('[MSG:Caution: Unlocked]')
            else:
                return 'error:3'
            return
        if self.state in ('Alarm', 'Jog'):
            return 'error:9'
        code = line.replace(' ', '').upper()
        words = WORD.findall(code)
        if ''.join(a+b for a, b in words) != code:
            return 'error:2'
        if len(code) > 79:
            return 'error:11'
        v = {a: float(b) for a, b in words if a not in 'GM'}
        if code.startswith('G10L20P1') and set(v) <= set('LPXYZ'):
            yield 'empty'
            self.offset = tuple(m-v[a] if a in v else o for a, m, o in zip('XYZ', self.machine, self.offset))
            self.reports = 0
            return
        if code.startswith(('G38.2', 'G38.3')) and set(v) == set('ZF'):
            yield 'empty'
            if self.contact:
                self.state = 'Alarm'
                self._say('ALARM:4')
                return
            self.found = None
            yield from self._plan((*self.planned[:2], v['Z']+self.offset[2]), v['F']/60, True)
            yield 'empty'
            if not self.found and code.startswith('G38.2'):
                self.state = 'Alarm'
                self._say('ALARM:5')
            self._say('[PRB:'+','.join(f'{c:.3f}' for c in self.found or self.machine)+f':{int(bool(self.found))}]')
            return
        gs = [float(b) for a, b in words if a == 'G']
        ms = [float(b) for a, b in words if a == 'M']
        if set(gs)-{0, 1, 2, 3, 4, 17, 21, 40, 54, 90, 91.1, 94} or set(ms)-{0, 2, 3, 5, 9}:
            return 'error:20'
        motion = next((int(g) for g in gs if g in (0, 1, 2, 3)), self.modal)
        feed, speed = v.get('F', self.feed), v.get('S', self.speed)
        axes = set(v) & set('XYZ')
        if motion and (axes or motion in gs) and feed <= 0:
            return 'error:22'
        if motion in (2, 3) and motion in gs and not axes:
            return 'error:26'
        # Controller order: feed, speed, spindle, coolant, dwell, motion, stop.
        self.feed = feed
        if speed != self.speed or 3 in ms or 5 in ms:
            yield 'empty'
            self.speed = speed
            if ms:
                self.spindle = 3 in ms
                self.spindle_stopped = False
        if 4 in gs:
            yield 'empty'
            yield v.get('P', 0.0)
        self.modal = motion
        if axes:
            start = self.planned
            end = tuple(v[a]+o if a in v else p for a, o, p in zip('XYZ', self.offset, start))
            if motion in (2, 3):
                try:
                    points = arc(start, end, v.get('I', 0.0), v.get('J', 0.0), motion == 2)
                except ValueError:
                    return 'error:33'
            else:
                points = (start, end)
            for point in points[1:]:
                yield from self._plan(point, feed/60 if motion else 0)
        if 0 in ms:
            yield 'empty'
            self.state, self.hold = 'Hold', 0
            yield 'resume'
        if 2 in ms:
            yield 'empty'
            self.spindle = False
            self.modal = 1
            self._say('[MSG:Pgm End]')

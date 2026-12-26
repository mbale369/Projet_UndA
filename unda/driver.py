"""Drive the real CNC, in its own process: the only file of UndA which commands a port.

Every order goes through station.py, exactly like on the virtual CNC. The window
sends orders as JSON lines and receives snapshots. It may freeze or die: this
process then ends the planned moves, raises the tool, stops the spindle and leaves.
"""
from collections import deque
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import termios
import time
from pathlib import Path
from . import grbl
from .gcode import Program
from .reader import open_port
from .station import Station

ROOT = Path(__file__).resolve().parents[1]
SHOW = .05             # Seconds between snapshots.
HOLD_BEAT, CUT_BEAT = .4, 10.0     # Silence of the window: end of a held move, pause of a cut.
LEAVE = 60.0           # Longest time to park once the window is gone.
ORDERS = {'jog', 'free_rise', 'hold', 'release', 'zero', 'forget', 'go_home', 'lift', 'spindle', 'feed', 'probe_zero', 'autolevel',
          'check', 'outline', 'command', 'unlock', 'pause', 'play', 'stop', 'start'}


class Port:
    def __init__(self, fd):
        self.fd = fd

    def read(self):
        if not select.select([self.fd], [], [], 0)[0]:
            return b''
        try:
            data = os.read(self.fd, 4096)
        except BlockingIOError:
            return b''
        if not data:
            raise OSError('Port fermé')
        return data

    def write(self, data):
        # One short line at a time: the system buffer is never full on a healthy port.
        if os.write(self.fd, data) != len(data):
            raise OSError('Écriture incomplète')


class Log(deque):
    """Same as the console list, plus what the window has not seen yet."""
    def __init__(self):
        super().__init__(maxlen=400)
        self.fresh = deque(maxlen=5000)

    def append(self, item):
        super().append(item)
        self.fresh.append(item)


class Driver:
    def __init__(self, fd, source, sink, profile=None, clock=time.monotonic):
        self.port, self.source, self.sink, self.clock = Port(fd), source, sink, clock
        self.station = Station(self.port, profile)
        self.station.traffic = Log()
        self.alone = False              # Window closed or dead.
        self.used = False               # Ready at least once: orders may have been sent.
        self.quench = None              # Time of the emergency hold after a fault.
        self.quenched = False
        self.dead = False               # Port unplugged.
        self.order, self.refusal = 0, ''
        self.scan_seen = self.scan_id = None
        self.scans = 0
        self.input, self.output = b'', b''
        self.beat = time.monotonic()
        self.shown = 0.0
        os.set_blocking(source, False)
        os.set_blocking(sink, False)

    # Window side.
    def listen(self):
        try:
            data = os.read(self.source, 1 << 16)
        except BlockingIOError:
            return
        if not data:
            self.alone = True
            return
        self.beat = time.monotonic()
        *lines, self.input = (self.input+data).split(b'\n')
        for line in lines:
            self.obey(json.loads(line))

    def obey(self, message):
        name, args = message['do'], message.get('with', [])
        if name == 'beat':
            return
        self.order = message['n']
        s = self.station
        try:
            if name not in ORDERS:
                raise ValueError('Ordre inconnu')
            if name == 'start':
                s.start(Program(args[0]), args[1], args[2])
            elif name == 'outline':
                s.outline(Program(args[0]))
            else:
                getattr(s, name)(*args)
        except ValueError as refused:
            self.refusal = str(refused)
            s.traffic.append((self.clock(), '!', self.refusal))

    def picture(self):
        s = self.station
        lines = [list(x) for x in s.traffic.fresh]
        s.traffic.fresh.clear()
        shown = dict(n=self.order, state=s.state, task=s.task, notice=s.notice, message=s.message, position=s.position,
                     contact=s.contact, contacts=s.contacts, clip_seen=s.clip_seen, spinning=s.spinning, zeroed=s.zeroed,
                     blocked=s.blocked, confirmed=s.confirmed, index=s.track.index, factor=s.factor, version=s._version, raised=s.raised, lines=lines)
        if self.refusal:
            shown['refused'], self.refusal = self.refusal, ''
        if s.fault:
            shown.update(fault=[s.fault.kind, s.fault.detail], differences=s.differences, quenched=self.quenched)
        scan = s.scan
        if scan is not self.scan_id:
            self.scan_id, self.scans, self.scan_seen = scan, self.scans+1, None
        key = scan and (len(scan['points']), sum(scan['points'].values()), len(scan['again']), len(scan['doubtful']), scan['status'])
        if key != self.scan_seen or self.scans and scan is None:
            self.scan_seen = key
            shown['scan'] = scan and dict(id=self.scans, status=scan['status'], again=scan['again'],
                                          points=[[*n, z] for n, z in scan['points'].items()],
                                          doubtful=[[*n, z] for n, z in scan['doubtful'].items()])
        return shown

    def show(self):
        """Never waits for the window: a full pipe only delays the display."""
        if not self.output:
            if time.monotonic()-self.shown < SHOW:
                return
            self.shown = time.monotonic()
            self.output = json.dumps(self.picture()).encode()+b'\n'
        try:
            self.output = self.output[os.write(self.sink, self.output):]
        except BlockingIOError:
            pass
        except OSError:
            self.alone, self.output = True, b''

    # Safety.
    def watch(self):
        s, silent = self.station, time.monotonic()-self.beat
        if s._held and silent > HOLD_BEAT:
            s.release()
        if s.state == 'RUN' and silent > CUT_BEAT:
            s.pause()

    def calm(self):
        """After a fault nobody knows where the tool is: hold, then reset, which stops the spindle."""
        s = self.station
        if s.state != 'FAULT' or not self.used or self.quenched:
            return
        try:
            if self.quench is None:
                self.quench = self.clock()
                self.port.write(grbl.HOLD)
            elif self.clock()-self.quench >= 1:
                self.port.write(grbl.RESET)
                self.quenched = True
        except OSError:         # Cable unplugged: only the emergency button remains.
            self.quenched = True

    def drain(self):
        """Nothing is read any more after a fault: keep the port empty, or leave it when unplugged."""
        if not self.dead:
            try:
                self.port.read()
            except OSError:
                self.dead = True

    def leave(self):
        """True once the machine is safe without a window."""
        s = self.station
        if s.state == 'FAULT':
            return not self.used or self.quenched
        if s.state in ('CONNECTING', 'LOCKED', 'PARKED'):
            return True
        if s.state == 'RUN':
            s.pause()
        elif s.state in ('OPERATOR', 'TASK'):
            s.stop()
        elif not s.busy:
            if not s.spinning:
                return True
            s.spindle(False)
        return False

    def run(self):
        limit = None
        while True:
            ready = [] if self.dead else [self.port.fd]
            found = select.select(ready if self.alone else ready+[self.source], [], [], .01)[0]
            if self.source in found:
                self.listen()
            self.station.tick(self.clock())
            if self.station.state == 'FAULT':
                self.drain()
            self.used = self.used or self.station.state == 'READY'
            self.calm()
            if self.alone:
                limit = limit or time.monotonic()+LEAVE
                if self.leave():
                    return
                if time.monotonic() > limit:
                    raise TimeoutError
                continue
            self.watch()
            self.show()

    def emergency(self):
        """Last resort, after an error in this file: stop everything, the position is lost."""
        try:
            self.port.write(grbl.HOLD)
            time.sleep(1)
            self.port.write(grbl.RESET)
            time.sleep(.1)
        except OSError:
            pass


def say(kind, detail=''):
    try:
        print(json.dumps(dict(n=0, state='FAULT', fault=[kind, detail])), flush=True)
    except OSError:
        pass


def main(path, profile, clock=time.monotonic):
    from . import ports
    try:
        device = ports.inspect(path)
        if device.state != 'ready':
            return say('PORT', device.state)
        fd = open_port(device.path, device.identity)
    except (OSError, ValueError):
        return say('PORT')
    driver = Driver(fd, 0, 1, {int(k): float(v) for k, v in json.loads(profile).items()} or None, clock)
    def left(*_):
        driver.alone = True
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, left)
    try:
        driver.run()
    except BaseException:
        if driver.used:
            driver.emergency()
        say('ENGINE')
        raise
    finally:
        try:
            fcntl.ioctl(fd, termios.TIOCNXCL)
        except OSError:         # Cable already unplugged.
            pass
        os.close(fd)


def start(path, profile):
    """Own session: closing a terminal or the window never cuts a move in two."""
    code = 'import sys;sys.path.insert(0,sys.argv[1]);from unda.driver import main;main(sys.argv[2],sys.argv[3])'
    return subprocess.Popen([sys.executable, '-B', '-c', code, str(ROOT), path, json.dumps(profile)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)

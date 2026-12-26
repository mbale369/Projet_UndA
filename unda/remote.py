"""The engine of driver.py seen from the window, with the names used by station.py."""
from collections import deque
from types import SimpleNamespace
import json
import os
from .station import grid

RESTING = ('OFF', 'CONNECTING', 'READY', 'DONE', 'STOPPED', 'FAULT')


class Remote:
    def __init__(self):
        self.process = None
        self.state, self.task, self.fault = 'OFF', '', None
        self.position, self.contact, self.contacts = None, False, 0
        self.clip_seen = self.spinning = self.raised = self.quenched = False
        self.zeroed = dict.fromkeys('XYZ', False)
        self.scan, self.scan_id = None, None
        self.confirmed, self.factor = 0, 1.0
        self.track = SimpleNamespace(index=0)
        self.message = self.notice = self.version = self.blocked = ''
        self.differences = {}
        self.traffic = deque(maxlen=400)
        self.refused = lambda text: None    # Set by the window.
        self.heard = lambda lines: None     # Same, for the journal.
        self.settings = None                # Grid of the latest height map asked.
        self.sent, self.input = 0, b''

    @property
    def busy(self):
        return self.state not in RESTING

    def connect(self, process):
        self.process, self.state = process, 'CONNECTING'
        os.set_blocking(process.stdout.fileno(), False)

    def write(self, message):
        if self.process is None:
            return False
        try:
            self.process.stdin.write(json.dumps(message).encode()+b'\n')
            self.process.stdin.flush()
            return True
        except OSError:     # Ended: poll() reads its last words first, then declares it lost.
            return False

    def order(self, name, *args, state=None, task=''):
        """state: shown at once, until the engine has read this order."""
        self.sent += 1
        if self.write(dict(do=name, n=self.sent, **{'with': args})) and state:
            self.state, self.task, self.notice = state, task, ''

    def lost(self):
        if self.state != 'FAULT':
            self.state, self.fault = 'FAULT', SimpleNamespace(kind='ENGINE', detail='')
        self.close()

    def poll(self):
        """Every frame. The engine takes the silence of the window as a freeze."""
        if self.process is None:
            return
        self.write(dict(do='beat'))
        while True:
            try:
                data = os.read(self.process.stdout.fileno(), 1 << 16)
            except BlockingIOError:
                return
            if not data:
                return self.lost()
            *lines, self.input = (self.input+data).split(b'\n')
            for line in lines:
                self.receive(json.loads(line))

    def receive(self, m):
        lines = m.get('lines', ())
        if lines:
            self.traffic.extend(map(tuple, lines))
            self.heard(lines)
        if m.get('refused'):
            self.refused(m['refused'])
        if 'scan' in m:
            self.receive_scan(m['scan'])
        if 'fault' in m:
            kind, detail = m['fault']
            self.state, self.fault = 'FAULT', SimpleNamespace(kind=kind, detail=detail)
            self.differences = {int(k): v for k, v in m.get('differences', {}).items()}
            self.quenched = m.get('quenched', False)
        for name in ('contact', 'contacts', 'clip_seen', 'spinning', 'zeroed', 'confirmed', 'factor', 'version', 'raised', 'message', 'blocked'):
            if name in m:
                setattr(self, name, m[name])
        if m.get('position'):
            self.position = tuple(m['position'])
        if 'index' in m:
            self.track.index = m['index']
        # A picture taken before our latest order says nothing about it.
        if m['n'] == self.sent and 'fault' not in m:
            self.state, self.task, self.notice = m['state'], m['task'], m['notice']

    def receive_scan(self, scan):
        if scan is None:
            self.scan = self.scan_id = None
            return
        if scan['id'] != self.scan_id:      # Same object as long as it is the same map.
            self.scan_id, self.scan = scan['id'], dict(settings=self.settings, order=grid(self.settings))
        self.scan.update(status=scan['status'], again=[tuple(n) for n in scan['again']],
                         points={(x, y): z for x, y, z in scan['points']}, doubtful={(x, y): z for x, y, z in scan['doubtful']})

    def close(self):
        """The engine parks and leaves by itself. It is never killed: it may be raising the tool."""
        process, self.process = self.process, None
        if process:
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
        return process

    # Orders, same names as Station.
    def jog(self, *step):
        self.order('jog', *step, state='STARTING', task='JOG')

    def free_rise(self):
        self.order('free_rise', state='STARTING', task='JOG')

    def hold(self, *way):
        self.order('hold', *way, state='STARTING', task='JOG')

    def release(self):
        if self.task == 'JOG':
            self.order('release')

    def zero(self, axes):
        self.order('zero', axes, state='STARTING', task='ZERO')

    def forget(self, axes='Z'):
        self.order('forget', axes)

    def go_home(self):
        self.order('go_home', state='STARTING', task='HOME')

    def lift(self):
        self.order('lift', state='STARTING', task='LIFT')

    def spindle(self, on, speed=180, checked=False):
        self.order('spindle', on, speed, checked, state='STARTING', task='SPINDLE')

    def feed(self, way):
        self.order('feed', way)

    def probe_zero(self):
        self.order('probe_zero', state='STARTING', task='PROBE_Z')

    def autolevel(self, settings, resume=False):
        self.settings = settings
        self.order('autolevel', settings, resume, state='STARTING', task='SCAN')

    def check(self):
        self.order('check', state='STARTING', task='CHECK')

    def outline(self, program):
        self.order('outline', program.text, state='STARTING', task='OUTLINE')

    def command(self, text, checked=False):
        self.order('command', text, checked, state='STARTING', task='CONSOLE')

    def start(self, program, checked=False, mapped=False):
        self.order('start', program.text, checked, mapped, state='STARTING')

    def unlock(self):
        self.order('unlock')

    def pause(self):
        self.order('pause')

    def play(self):
        self.order('play')

    def stop(self):
        self.order('stop')

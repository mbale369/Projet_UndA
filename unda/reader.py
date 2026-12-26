"""Read the real CNC, never drive it. Runs in its own process, without a window.

The only bytes that can leave are the five questions of ASK. They do not move an
axis, start the spindle or change a setting. Answers go out as JSON lines.

Opening the port raises the DTR wire: many boards restart at that moment, and GRBL
then forgets its position. Nothing here can prevent it, so it is detected and said.
"""
import fcntl
import json
import os
import select
import subprocess
import sys
import termios
import time
from pathlib import Path
from . import grbl

ROOT = Path(__file__).resolve().parents[1]
ASK = (b'?', b'$I\n', b'$$\n', b'$#\n', b'$G\n')
BOOT, POLL, SILENCE, ANSWER = 2.5, .25, 3.0, 4.0


class ReadOnly:
    def __init__(self, fd):
        self.fd = fd

    def ask(self, question):
        if question not in ASK:
            raise PermissionError('Écriture interdite')
        if os.write(self.fd, question) != len(question):
            raise OSError('Écriture incomplète')

    def read(self, wait):
        if not select.select([self.fd], [], [], wait)[0]:
            return b''
        try:
            data = os.read(self.fd, 4096)
        except BlockingIOError:
            return b''
        if not data:
            raise OSError('Port fermé')
        return data


def open_port(path, identity=None):
    """115200 8N1, no flow control. identity: the device seen by ports.inspect."""
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        meta = os.fstat(fd)
        if identity and (meta.st_dev, meta.st_ino, meta.st_rdev) != tuple(identity):
            raise OSError('Port changé')
        fcntl.ioctl(fd, termios.TIOCEXCL)
        mode = termios.tcgetattr(fd)
        mode[0] = mode[1] = mode[3] = 0
        # Without HUPCL, closing the port does not restart the board a second time.
        mode[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        mode[4] = mode[5] = termios.B115200
        mode[6][termios.VMIN], mode[6][termios.VTIME] = 0, 0
        termios.tcsetattr(fd, termios.TCSANOW, mode)
    except BaseException:
        os.close(fd)
        raise
    return fd


def session(fd, emit, stopped=lambda: False, clock=time.monotonic):
    """Until stopped or a failure. emit receives dictionaries."""
    link, buffer = ReadOnly(fd), b''
    begin = heard = clock()
    asked, last = 0.0, None
    waiting, todo = None, [b'$I\n', b'$$\n', b'$#\n', b'$G\n']
    settings, boot, talking = {}, False, False
    emit(dict(kind='opened'))
    while not stopped():
        now = clock()
        if not talking and (boot or now-begin > BOOT):
            talking, heard = True, now
        if talking and now-asked >= POLL:
            link.ask(b'?')
            asked = now
        if talking and now-heard > SILENCE:
            return emit(dict(kind='fault', reason='Aucune réponse de la CNC'))
        if waiting and now-waiting[1] > ANSWER:
            return emit(dict(kind='fault', reason='Réponse incomplète de la CNC'))
        # Settings are only asked to a controller at rest.
        if todo and not waiting and last in ('Idle', 'Alarm'):
            waiting = todo.pop(0), now
            link.ask(waiting[0])
        data = link.read(.05)
        if not data:
            continue
        heard = clock()
        *lines, buffer = (buffer+data).split(b'\n')
        if len(buffer) > 4096:
            return emit(dict(kind='fault', reason='Données illisibles : ce n’est peut-être pas la CNC'))
        for raw in lines:
            line = raw.decode('ascii', 'replace').strip()
            if line.startswith('Grbl '):
                if boot or talking:
                    emit(dict(kind='restart'))
                    waiting, todo, settings = None, [b'$I\n', b'$$\n', b'$#\n', b'$G\n'], {}
                else:
                    emit(dict(kind='boot'))
                boot, last = True, None
            elif line.startswith('<'):
                report = grbl.status(line)
                if report:
                    last = report.state
                    emit(dict(kind='status', **report._asdict()))
                elif line.endswith('>') and 'MPos:' not in line:
                    return emit(dict(kind='fault', reason='Position machine absente du rapport ($10)'))
            elif line == 'ok' or line.startswith('error:'):
                if waiting:
                    if waiting[0] == b'$$\n' and line == 'ok':
                        emit(dict(kind='settings', values=settings))
                    waiting = None
                    if not todo:
                        emit(dict(kind='complete'))
            elif grbl.setting(line):
                key, value = grbl.setting(line)
                settings[key] = value
            elif line.startswith('ALARM:'):
                emit(dict(kind='alarm', reason=grbl.ALARMS.get((grbl.code(line) or (0, 0))[1], line)))
            elif line.startswith('['):
                emit(dict(kind='info', text=line))


def main(path):
    from . import ports
    def emit(message):
        print(json.dumps(message), flush=True)

    def stopped():
        """The window closes this pipe, or dies with it."""
        return bool(select.select([sys.stdin], [], [], 0)[0])
    try:
        device = ports.inspect(path)
        if device.state != 'ready':
            return emit(dict(kind='fault', reason='Port non disponible'))
        fd = open_port(device.path, device.identity)
    except (OSError, ValueError):
        return emit(dict(kind='fault', reason='Port non disponible'))
    try:
        session(fd, emit, stopped)
    except OSError:
        emit(dict(kind='fault', reason='Liaison USB perdue'))
    finally:
        try:
            fcntl.ioctl(fd, termios.TIOCNXCL)
        except OSError:         # Cable already unplugged.
            pass
        os.close(fd)


def start(path):
    code = 'import sys;sys.path.insert(0,sys.argv[1]);from unda.reader import main;main(sys.argv[2])'
    return subprocess.Popen([sys.executable, '-B', '-c', code, str(ROOT), path],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

"""Real CNC window on a private screen, with a pseudo port: python3 -B tests/ui_machine.py"""
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402,F401
os.environ['LANG'] = 'fr_FR.UTF-8'
from fake_port import FakePort  # noqa: E402
from unda import machine, reader  # noqa: E402
from unda.app import App, Gdk, Gtk  # noqa: E402

CODE = '''import sys;sys.path.insert(0,sys.argv[1])
from unda import ports,reader
ports.inspect=lambda path:ports.Device(path,'ready',())
reader.main(sys.argv[2])'''
app = App()


def spin(seconds, ready=lambda: False):
    end = time.time()+seconds
    while time.time() < end and not ready():
        Gtk.main_iteration_do(False)
        time.sleep(.002)
    return ready()


def shot(window, name):
    folder = os.getenv('UNDA_PREVIEW')
    if folder:
        spin(.3)
        w = window.get_window()
        Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()).savev(f'{folder}/{name}.png', 'png', [], [])


app.open_machine()
m = app.machine
assert not m.go.get_sensitive()
m.open()
assert m.process is None, 'Ouvert sans les deux confirmations'
port = FakePort()
m.start = lambda path: subprocess.Popen([sys.executable, '-B', '-c', CODE, str(reader.ROOT), path],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
m.device = lambda: port.path


def launch():
    for c in m.checks:
        c.set_active(True)
    m.go.clicked()
    assert m.process


launch()
assert spin(12, lambda: m.settings and m.state.get_text() == 'Au repos'), m.state.get_text()
assert 'redémarré' in m.note.get_text() and 'atelier' in m.verdict.get_text()
assert m.figures['work', 0].get_text() == 'X 3.000' and m.figures['work', 2].get_text() == 'Z 10.000'
shot(m, 'cnc-lecture')
child = m.process
m.end.clicked()
assert child.poll() is not None and m.process is None and not any(c.get_active() for c in m.checks)
quiet = port.got
spin(.6)
assert port.got == quiet
launch()
assert spin(12, lambda: m.state.get_text() == 'Au repos')
port.mute = True
assert spin(9, lambda: m.process is None) and 'Aucune réponse' in m.state.get_text(), m.state.get_text()
port.mute = False
launch()
assert spin(12, lambda: m.state.get_text() == 'Au repos')
child = m.process
m.destroy()
spin(.3)
assert child.poll() is not None
port.close()
print('Machine UI OK')

"""Simulation window on a private screen: python3 -B tests/ui_simulation.py kitV3.zip"""
import os
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402
os.environ['LANG'] = 'fr_FR.UTF-8'
from unda import simulator  # noqa: E402
from unda.app import App, Gdk, Gtk, prefs  # noqa: E402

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


app.simulate()
empty = app.simulation
assert not empty.play.get_sensitive() and not empty.failures.get_sensitive()
empty.destroy()
app.import_file(Path(sys.argv[1]))
assert spin(20, lambda: app.pin and not app.busy)
app.simulate()
view = app.simulation
board = app.board.get_active_id()
assert len(view.paths) >= 7 and all(board in str(p) or '_FINAL' not in str(p) for p in view.paths), view.paths
state = lambda: view.sender.state
for index in range(len(view.paths)):
    view.choice.set_active(index)
    assert view.program and spin(5, lambda: state() == 'READY'), view.paths[index]
copper = next(i for i, p in enumerate(view.paths) if 'BCU' in p.name)
view.choice.set_active(copper)
view.speed.set_active_id('100')
assert spin(5, lambda: state() == 'READY')
view.play.clicked()
assert spin(8, lambda: state() == 'OPERATOR') and view.play.get_label() == 'Play'
view.play.clicked()
assert spin(15, lambda: view.drawn > 60)
shot(view, 'simulation')
view.play.clicked()
assert spin(20, lambda: state() == 'PARKED')
assert view.cnc.work[2] >= 9.999 and not view.cnc.spinning and '10.000' in view.detail.get_text()
shot(view, 'simulation-pause')
prefs.current['theme'] = 'light'
app.appearance()
spin(.3)
assert view.colours is app.tokens
shot(view, 'simulation-claire')
view.play.clicked()
assert spin(20, lambda: state() == 'RUN')
view.fail('unplug')
assert spin(8, lambda: state() == 'FAULT') and 'USB' in view.state.get_text() and not view.play.get_sensitive()
shot(view, 'simulation-panne')
view.again.clicked()
assert spin(8, lambda: state() == 'READY') and view.drawn == 0
broken = isolation.HOME/'coupe.ngc'
broken.write_text('G21\nG90\nG54\nG0 X0 Y0\nG1 Z-50 F10\nM2')
view.paths.insert(0, broken)
view.list_paths()
assert 'Ligne 5' in view.state.get_text() and not view.play.get_sensitive(), view.state.get_text()
view.destroy()
spin(.2)
print('Simulation UI OK')

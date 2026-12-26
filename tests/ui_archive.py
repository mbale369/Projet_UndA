"""Finished files, plates, wrong file and custom step: python3 -B tests/ui_archive.py kitV3.zip"""
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402,F401
os.environ['LANG'] = 'fr_FR.UTF-8'
from fake_port import FakePort  # noqa: E402
from test_driver import launch  # noqa: E402
from unda import __version__, core, preferences as prefs  # noqa: E402
from unda.virtual_cnc import VirtualCNC  # noqa: E402

prefs.use_desk()
from unda.home import FOLDER, Gdk, Gtk, Home, Setup  # noqa: E402
SPEED = 5
answers, asked = [], []


def question(self, title, text, accept=None, optional=False):
    asked.append((title, text, accept))
    return answers.pop(0) if answers else True, False


Home.question = question
Home.launch_engine = staticmethod(lambda path, profile: launch(path, profile, SPEED))
Home.stay_awake = lambda self: None
home = Home([Path(sys.argv[1]).resolve()])
s = lambda: home.cnc_do


def spin(seconds, ready=lambda: False):
    end = time.time()+seconds
    while time.time() < end and not ready():
        Gtk.main_iteration_do(False)
        time.sleep(.001)
    return ready()


def until(ready, seconds=25):
    assert spin(seconds, ready), (s().state, s().task, s().notice, home.said, home.advise()[0], s().fault)


def shot(name, window=None):
    folder = os.getenv('UNDA_PREVIEW')
    if folder:
        spin(.4)
        w = (window or home).get_window()
        Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()).savev(f'{folder}/{name}.png', 'png', [], [])


def go():
    home.go()
    spin(.05)
    until(lambda: not s().busy or s().state == 'OPERATOR')



from unda.desk import OTHER  # noqa: E402
from unda.gcode import Program  # noqa: E402

LONG = '\n'.join(f'G1 X{x} F200' for x in (30, 5, 30, 5))
CUT = 'G21\nG90\nG54\nM5\nG0 Z10\nM3 S180\nG4 P3\nG0 X5 Y-5\nG1 Z-0.2 F60\nG1 X9 F600\nG1 Z10 F600\nM5\nG4 P3\nG0 X0 Y0\nM2\n'
until(lambda: home.pin and not home.importing)
port = FakePort(speed=SPEED, cnc=VirtualCNC(start=(-4, 5, 8), copper=lambda x, y: 0.0))
home.device = lambda: port.path
home.go()
until(lambda: s().state == 'READY')

# Custom step, then the reason of a refusal beside the arrows.
home.size.set_active_id(OTHER)
assert home.other_row.get_visible()
home.other.set_value(3)
home.pad[(1, 0, 0)].clicked()
until(lambda: not s().busy and abs(s().position[0]+1) < .01)
home.other.set_value(2)
home.pad[(0, 0, -1)].clicked()
until(lambda: not s().busy and abs(s().position[2]-6) < .01 and s().blocked)
spin(.2)
assert home.hint.get_visible() and '1 mm' in home.hint_text.get_text() and not home.pad[(1, 0, 0)].get_sensitive()
assert home.pad[(0, 0, 1)].get_sensitive()
shot('refus-explique')
home.rise.clicked()
until(lambda: not s().busy and not s().blocked)
spin(.2)
assert not home.hint.get_visible() and home.pad[(1, 0, 0)].get_sensitive()
assert json.loads(prefs.PATH.read_text())['other'] == 2

# Zeros by hand, clip off.
s().zero('XYZ')
until(lambda: not s().busy and all(s().zeroed.values()))
if home.prompt:
    home.close_prompt()


def engrave(text=CUT):
    """A corrected file, as the calculation gives it, really sent to the pseudo port."""
    path = Path(os.environ['HOME'])/'correction_CONTROLE_OPERATEUR.gcode'
    path.write_text(text)
    home.corrected = path
    home.plates.open(path.read_bytes(), dict(points=[]), home.info(home.work_of(path)))
    home.fill('corrected')
    home.load()
    s().scan = dict(status='DONE', points={}, again=[], doubtful={}, order=[])
    home.free.set_active(True)


def started():
    return s().state in ('STARTING', 'RUN')


from unda import station  # noqa: E402
real = station.Station.start
# The map is not the subject here: the engine receives the file as a plain one.
send = type(s()).start
type(s()).start = lambda self, program, checked=False, mapped=False: send(self, program, checked, False)

# Not the expected step: asked, and nothing leaves when refused.
assert home.following_work() == '01'
engrave()
answers.append(False)
count = len(asked)
home.start()
assert len(asked) == count+1 and 'attendue' in asked[-1][0] and not started(), (home.said, home.choice.get_active_id(), asked[count:])

# Turnover holes said to be done: the engraving is now expected, no question.
for key in home.files('01'):
    home.finished['01', key] = Program(CUT), 3, True
    home.plates.finish(home.pin, home.board, '01/'+key)
count = len(asked)
home.start()
assert len(asked) == count and started(), home.said
until(lambda: s().state == 'DONE', 40)
spin(.4)
archives = FOLDER/'archives'
folders = [d for d in archives.iterdir() if d.is_dir()]
assert len(folders) == 1 and 'plaque1-face-a' in folders[0].name and (folders[0]/'gravure-corrigee.gcode').read_text() == CUT
assert not (FOLDER/'en-cours').exists() and home.corrected is None and home.is_done('02')
assert home.choice.get_active_id() != 'corrected' and 'archivé' in home.said, home.said
assert home.following_work() == '04' and not port.cnc.unsafe

# The same side again by mistake.
engrave()
answers.append(False)
home.start()
assert 'Déjà usiné' in asked[-1][0] and not started()

# A stopped file is written in the history but stays the current one.
engrave(CUT.replace('G1 X9 F600', LONG))
home.start()
until(lambda: s().state == 'RUN' and port.cnc.work[2] < 0 and home.drawn > 5)
home.stop()
until(lambda: s().state == 'STOPPED')
spin(.3)
rows = list(csv.reader((archives/'historique.csv').open(encoding='utf-8'), delimiter=';'))
assert [r[6] for r in rows[1:]] == ['terminé', 'arrêté'], rows
assert (FOLDER/'en-cours').is_dir() and home.corrected
shot('archives')

# New copy of the same board: refused, then accepted.
answers.append(False)
home.new_plate()
assert home.is_done('02')
home.new_plate()
assert home.following_work() == '01' and not any(home.is_done(n) for n in ('01', '02')) and home.corrected is None
assert home.plates.plate(home.pin, home.board)['number'] == 2 and not (FOLDER/'en-cours').exists()
assert len([d for d in archives.iterdir() if d.is_dir()]) == 3
until(lambda: not any(s().zeroed.values()), 3)

# Closed and opened again: what is done on this plate is still known.
key = home.files('01')[0]
home.plates.finish(home.pin, home.board, '01/'+key)
home.unplug()
spin(.3)
port.close()
Gtk.main_quit = lambda: None
home.destroy()
again = Home()
end = time.time()+20
while not again.pin and time.time() < end:
    Gtk.main_iteration_do(False)
assert ('01', key) in again.finished and not again.is_done('02')
print('Archive UI OK')

"""Main window on a private screen, driving a pseudo port: python3 -B tests/ui_home.py kitV3.zip"""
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

classic = prefs.PATH
prefs.persist({**prefs.current, 'theme': 'light', 'history': 40})
kept = classic.read_bytes()
prefs.use_desk()
assert prefs.current['theme'] == 'light' and prefs.PATH.name == 'poste.json'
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


# Opens on the desk, nothing connected, nothing can move.
until(lambda: home.pin and not home.importing)
assert s().state == 'OFF' and not any(b.get_sensitive() for b in home.pad.values()) and not home.launch.get_sensitive()
assert 'Rien ne peut bouger' in home.link_note.get_text()
assert home.book.get_n_pages() == 4, 'Les essais de la simulation sont visibles'
least = home.get_preferred_size()[0]     # 1024 x 600 without the bars of the desktop.
assert least.width <= 960 and least.height <= 530, (least.width, least.height)
shot('accueil-deconnecte')

# Refused question, then no adapter: no process at all.
port = FakePort(speed=SPEED, cnc=VirtualCNC(start=(-4, 5, 8), copper=lambda x, y: .1*x/100))
home.device = lambda: None
home.go()
assert s().state == 'OFF'
home.device = lambda: port.path
answers.append(False)
home.go()
assert s().state == 'OFF' and port.got == b'' and 'redémarrer' in asked[-1][1]
home.go()
until(lambda: s().state == 'READY')
assert port.path in home.link_note.get_text() and not any(s().zeroed.values())
shot('accueil-connecte')

# Axes, zero, probe, origin.
home.pad[(1, 0, 0)].clicked()
until(lambda: not s().busy and s().position and abs(s().position[0]+3) < .01)
go()
assert s().zeroed == dict(X=True, Y=True, Z=False)
assert home.advise()[2] is None and 'pince' in home.advise()[0]
home.free.set_active(True)
port.cnc.touching = True
until(lambda: s().clip_seen)
until(lambda: not home.free.get_active(), 2)
port.cnc.touching = False
until(lambda: not s().contact)
go()
assert s().zeroed['Z'], s().notice
until(lambda: not home.prompt or home.prompt.yes, 1)

# Turnover holes: refused with the clip, then done through the amber button.
assert home.following_work() == '01'
home.start()
until(lambda: 'pince' in home.said, 3)
assert not port.cnc.spinning
home.go()
assert home.free.get_active()
home.go()
end = time.time()+30
while not (s().state == 'RUN' and port.cnc.spinning and port.cnc.work[2] < 0):
    assert time.time() < end, (s().state, s().confirmed)
    if s().state == 'OPERATOR':     # Stops written in the file: the operator answers Play.
        home.go()
    spin(.05)
shot('accueil-usinage')
s().pause()
until(lambda: s().state == 'PARKED')
assert not port.cnc.spinning and abs(port.cnc.work[2]-10) < .01
home.go()
until(lambda: s().state == 'RUN' and port.cnc.spinning)
home.stop()
until(lambda: s().state == 'STOPPED')
assert not port.cnc.spinning and not port.cnc.unsafe and port.cnc.overflow == 0 and not home.is_done('01')

# Closing is refused during a move; a map stopped half way is kept on the disk.
home.tool_changed()
until(lambda: not s().zeroed['Z'])
port.cnc.touching = True
until(lambda: s().clip_seen)
port.cnc.touching = False
until(lambda: not s().contact)
go()
assert s().zeroed['Z'], s().notice
home.scan(False)
until(lambda: s().scan and len(s().scan['points']) > 3)
assert home.leaving() and 'avant de fermer' in home.said
shot('accueil-palpage')
home.stop()
until(lambda: s().state == 'STOPPED')
found = list((FOLDER/'releves').glob('*.json'))
assert len(found) == 1 and len(json.loads(found[0].read_text())['points']) > 3
log = next((FOLDER/'journaux').glob('*.log')).read_text()
assert '> M3 S' in log and '< [PRB:' in log

# Other settings: shown, accepted once, kept in the file of the desk only.
home.plug()
assert s().state == 'OFF' and home.journal is None
spin(.3)
port.close()
cnc = VirtualCNC()
cnc.settings[120] = 50
port = FakePort(speed=SPEED, cnc=cnc)
home.go()
until(lambda: s().state == 'FAULT')
assert 'différences' in home.advise()[1]
home.go()
assert '$120' in asked[-2][1] and prefs.current['machine'] == {'120': 50}
until(lambda: s().state == 'READY')
home.unplug()
spin(.3)
port.close()
cnc = VirtualCNC()
cnc.settings[30] = 255
port = FakePort(speed=SPEED, cnc=cnc)
home.restart()
until(lambda: s().state == 'FAULT')
home.go()
assert asked[-1][2] is None and '30' not in prefs.current['machine']
assert classic.read_bytes() == kept, 'Réglages de la version classique modifiés'

# Practice window: virtual, separate from the real port.
got = port.got
home.train()
assert home.practice.virtual and home.practice.pin == home.pin
home.practice.speed.set_active_id('100')
spin(2, lambda: home.practice.cnc_do.state == 'READY')
home.practice.pad[(1, 0, 0)].clicked()
spin(.5)
assert port.got == got
home.practice.destroy()

# Settings of the desk, then the last kit comes back by itself.
dialog = Setup(home)
spin(.2)
shot('reglages-poste', dialog)
dialog.step.set_active_id('0.1')
dialog.run = lambda: Gtk.ResponseType.OK
assert dialog.edit() and prefs.current['step'] == '0.1'
pin = home.pin
home.unplug()
port.close()
Gtk.main_quit = lambda: None
home.destroy()
again = Home()
end = time.time()+20
while not again.pin and time.time() < end:
    Gtk.main_iteration_do(False)
assert again.pin == pin and again.size.get_active_id() == '0.1' and again.cnc_do.state == 'OFF'
again.destroy()
print('Home UI OK', __version__)

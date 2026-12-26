"""Files of any origin in the main window, on a pseudo port, and the window on several screens.
python3 -B tests/ui_files.py kitV3.zip"""
import os
import shutil
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402,F401
os.environ['LANG'] = 'fr_FR.UTF-8'
from fake_port import FakePort  # noqa: E402
from test_driver import launch  # noqa: E402
from test_foreign import FLATCAM  # noqa: E402
from unda import core, preferences as prefs  # noqa: E402
from unda.virtual_cnc import VirtualCNC  # noqa: E402

prefs.use_desk()
from unda.home import Gtk, Home  # noqa: E402
SPEED, asked, answers = 8, [], []
Gtk.main_quit = lambda: None


def question(self, title, text, accept=None, optional=False):
    asked.append((title, text))
    return answers.pop(0) if answers else True, False


Home.question = question
Home.launch_engine = staticmethod(lambda path, profile: launch(path, profile, SPEED))
Home.stay_awake = lambda self: None


def spin(seconds, ready=lambda: False):
    end = time.time()+seconds
    while time.time() < end and not ready():
        Gtk.main_iteration_do(False)
        time.sleep(.001)
    return ready()


def until(ready, seconds=40):
    assert spin(seconds, ready), (home.cnc_do.state, home.cnc_do.task, home.said, home.advise()[:2], home.cnc_do.fault)


# A folder of another program: checked, refused files last, nothing started.
source = Path(os.environ['HOME'])/'clé'
source.mkdir()
(source/'carte capteur.nc').write_text(FLATCAM)
(source/'support.gcode').write_text('G21\nG90\nG1 X5 E2 F100\n')
home = Home([source])
s = lambda: home.cnc_do
until(lambda: home.items)
assert [bool(i.error) for i in home.items] == [False, False, True]
assert prefs.current['files'] == [str(source)] and prefs.current['folder'] == str(source.parent)
assert home.advise()[1] == 'Connecter la CNC' and 'refusé' in home.said

# The window follows the size of the screen, smallest first.
seen = []
for size in ((960, 530), (1300, 699), (1366, 768)):
    home.resize(*size)
    spin(.8)
    assert home.get_size() == size, (home.get_size(), size)
    assert abs(home.scale-home.wanted) <= .015
    seen.append(home.scale)
    for widget in (home.halt, home.next, home.pause):        # Always reachable without scrolling.
        x, y = widget.translate_coordinates(home, 0, 0)
        place = widget.get_allocation()
        assert x+place.width <= size[0] and y+place.height <= size[1], (size, widget.get_label())
assert seen[0] < seen[1] <= seen[2], seen

# A refused file can never be started, neither can a blank window.
port = FakePort(speed=SPEED, cnc=VirtualCNC(start=(-4, 5, 8)))
home.device = lambda: port.path
home.go()
until(lambda: s().state == 'READY')
home.cnc_do.zero('XY')
until(lambda: s().zeroed['Y'] and not s().busy)
home.cnc_do.zero('Z')
until(lambda: s().zeroed['Z'] and not s().busy)
home.choice.set_active_id('2')
spin(.2)
home.free.set_active(True)
before = port.got
home.start()
home.go_around()
spin(.3)
assert 'G1' not in port.got[len(before):].decode() and b'M3' not in port.got and not home.advise()[2] and 'accepté' in home.said

# The stick is removed: the checked copy is used. The size is agreed once.
shutil.rmtree(source)
home.choice.set_active_id('0')
spin(.1)
assert 'mm' in home.advise()[0]
answers.append(False)
home.go()
assert 'Lancer' in asked[-1][0] and '180' in asked[-1][1] and not s().busy and b'M3' not in port.got
home.go()
until(lambda: s().state == 'DONE')
until(lambda: '0' in home.cut)
assert not port.cnc.spinning and not port.cnc.unsafe
home.close_prompt()

# Other tool: Z must be made again before the second part.
assert home.advise()[1] == 'Fraise changée' and home.choice.rows['0'].mark.get_text() == '✓'
home.go()
until(lambda: not s().zeroed['Z'])
assert home.choice.get_active_id() == '1' and s().zeroed['X']
home.start()
until(lambda: 'zéro' in home.said, 3)
assert not port.cnc.spinning
home.unplug()
spin(.3)
port.close()

# A known kit that fails its checks is refused, never opened as plain files.
kit = Path(sys.argv[1]).resolve()
home.open([kit])
until(lambda: home.pin and not home.importing)
assert home.boards and not home.items and prefs.current['kit'] == home.pin and prefs.current['files'] == []
until(lambda: any('mm' in v for v in home.details.values()))
saved = core.DATA/'kits'/home.pin/'source.zip'
data = saved.read_bytes()
saved.write_bytes(data[:-1]+b'x')
home.open([kit])
until(lambda: not home.importing)
assert 'altérée' in home.said and not home.items and home.boards, home.said
saved.write_bytes(data)

# Same ZIP with one more byte: unknown, so plain files with a warning.
other = Path(os.environ['HOME'])/'copie.zip'
shutil.copyfile(kit, other)
with core.zipfile.ZipFile(other, 'a') as z:
    z.writestr('note.txt', 'x')
home.open([other])
until(lambda: home.items and not home.importing)
assert 'sans kit reconnu' in home.said and home.settings is None and not home.boards
home.scan(False)
assert 'kit FIKA' in home.said and home.cnc_do.state == 'OFF'

# Missing recent file, then the last files come back by themselves.
home.open([source/'carte capteur.nc'])
until(lambda: not home.importing and home.items and home.items[0].error)
assert not home.ready
home.open([other])
until(lambda: not home.importing and not home.items[0].error)
home.destroy()
home = Home()
until(lambda: home.items)
assert home.title_of_kit == 'copie.zip' and home.cnc_do.state == 'OFF'
home.train()
spin(.5)
assert home.practice.virtual and home.practice.items == home.items
home.destroy()
print('Files UI OK')

"""Every operation of a board leaves its colour, on both faces: python3 -B tests/ui_works.py kitV3.zip

The two engravings are marked as done (ui_desk.py cuts one for real); the holes and the
cut-out run on the virtual CNC, only through the amber button.
"""
import os
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402,F401
os.environ['LANG'] = 'fr_FR.UTF-8'
from unda.app import App, Gdk, Gtk  # noqa: E402
from unda.desk import WORKS  # noqa: E402

app = App()


def spin(seconds, ready=lambda: False):
    end = time.time()+seconds
    while time.time() < end and not ready():
        Gtk.main_iteration_do(False)
        time.sleep(.001)
    return ready()


def shot(name):
    folder = os.getenv('UNDA_PREVIEW')
    if folder:
        spin(.4)
        w = d.get_window()
        Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()).savev(f'{folder}/{name}.png', 'png', [], [])


def drawn(colour):
    """Pixels of this colour in the picture of the board."""
    want = [int(d.colours[colour][k:k+2], 16) for k in (1, 3, 5)]
    p = d.plate
    data, n, row = p.get_pixels(), p.get_n_channels(), p.get_rowstride()
    return sum(all(abs(data[y*row+x*n+k]-want[k]) < 26 for k in range(3))
               for y in range(int(p.get_height()*.9)) for x in range(p.get_width()))


def engraved(number):
    """A finished engraving, without spending its two hours."""
    d.choice.set_active_id(str(next(i for i, p in enumerate(d.paths) if d.work_of(p) == number)))
    d.finished[number, 'corrected'] = d.program, len(d.program.lines), True
    d.tool_used = True
    d.fill()
    d.load()


def follow(until, seconds=100):
    """Press the amber button until this sentence or condition."""
    end = time.time()+seconds
    while not until():
        assert time.time() < end, (d.cnc_do.state, d.advise()[0], d.said)
        assert d.cnc_do.state != 'FAULT', d.cnc_do.fault
        if d.prompt:
            d.prompt.yes.clicked()
        elif d.advise()[2]:
            touching = d.advise()[2] == d.touch_plate
            d.speed.set_active_id('1' if touching else '100')
            d.go()
            if touching:
                assert spin(5, lambda: d.cnc_do.clip_seen and not d.cnc_do.contact)
        spin(.12)


app.import_file(Path(sys.argv[1]))
assert spin(20, lambda: app.pin and not app.busy)
app.open_desk()
d = app.station
spin(2, lambda: d.cnc_do.state != 'CONNECTING')
assert d.following_work() == '01' and not drawn('flip')
follow(lambda: d.is_done('01'))
assert drawn('flip') > 10
engraved('02')
assert drawn('flip') > 10 and drawn('ok') > 500
assert 'Retourner' in d.advise()[0]
d.go()
assert d.face == 'b' and not any(d.cnc_do.zeroed.values()), 'Zéros gardés après retournement'
assert drawn('flip') > 10 and drawn('ok') < 20, 'La gravure A ne se voit pas depuis la face B'
engraved('04')
follow(lambda: d.is_done('06'))
assert drawn('drill') > 200 and drawn('ok') > 500
follow(lambda: d.is_done('07'))
follow(lambda: d.is_done('09'))
shot('poste-fini')
assert 'finies' in d.advise()[0], d.advise()[0]
assert drawn('strong') > 500 and drawn('drill') > 200 and drawn('flip') > 10
assert d.works.get_text().count('✓') == len(WORKS)
d.destroy()
print('Works UI OK')

"""Control desk on a private screen, from the first jog to the engraved copper.
python3 -B tests/ui_desk.py kitV3.zip"""
import os
import sys
import time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402
os.environ['LANG'] = 'fr_FR.UTF-8'
from unda import __version__, core  # noqa: E402
from unda.app import App, Gdk, Gtk, prefs  # noqa: E402

app = App()


def spin(seconds, ready=lambda: False):
    end = time.time()+seconds
    while time.time() < end and not ready():
        Gtk.main_iteration_do(False)
        time.sleep(.001)
    return ready()


def shot(window, name):
    folder = os.getenv('UNDA_PREVIEW')
    if folder:
        spin(.4)
        w = window.get_window()
        Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()).savev(f'{folder}/{name}.png', 'png', [], [])


def idle(d, seconds=30):
    assert spin(seconds, lambda: not d.cnc_do.busy and d.cnc_do.state != 'CONNECTING'), (d.cnc_do.state, d.cnc_do.task)


# Without a kit: axes, zero and console still work, nothing crashes.
app.open_desk()
d = app.station
d.speed.set_active_id('100')
idle(d)
d.pad[(1, 0, 0)].clicked()
idle(d)
assert abs(d.cnc.work[0]+3) < .002
d.destroy()

app.import_file(Path(sys.argv[1]))
assert spin(20, lambda: app.pin and not app.busy)
before = sorted(str(p) for p in core.DATA.rglob('*'))
app.desk_button.clicked()
d = app.station
app.desk_button.clicked()
assert app.station is d, 'Le second clic a perdu le poste ouvert'
assert app.version.get_text() == __version__
s = lambda: d.cnc_do
idle(d)
shot(d, 'poste-depart')
w, h = d.get_size()
assert w <= 1366 and h <= 768, (w, h)

# Axes: one click, held button, keyboard.
d.speed.set_active_id('10')
for way in ((1, 0, 0), (1, 0, 0), (1, 0, 0), (1, 0, 0), (0, -1, 0)):
    d.pad[way].clicked()
idle(d)
assert abs(d.cnc.work[0]) < .003 and abs(d.cnc.work[1]-4) < .003, d.cnc.work
d.size.set_active_id('hold')
d.press((0, -1, 0))
assert spin(3, lambda: d.cnc.work[1] < 3.4)
d.let_go()
idle(d)
assert -20 < d.cnc.work[1] < 3.5, d.cnc.work
d.pad[(0, 0, -1)].clicked()
assert 'Descente' in d.said
d.size.set_active_id('1.0')
event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
event.keyval = Gdk.KEY_Right
x = d.cnc.work[0]
assert not d.key(d, event)
d.keyboard.set_active(True)
d.set_focus(None)
d.key(d, event)
d.key(d, event)        # Repeat sent by the keyboard.
idle(d)
d.key_up(d, event)
assert abs(d.cnc.work[0]-x-1) < .003
s().jog(-(d.cnc.work[0]), -(d.cnc.work[1]))
idle(d)

# Z found before X and Y: the small window asks about the origin.
d.speed.set_active_id('1')
d.touch_plate()
assert spin(5, lambda: s().clip_seen and not s().contact)
d.speed.set_active_id('100')
d.ask(s().probe_zero)
idle(d)
assert spin(3, lambda: d.prompt) and s().zeroed == dict(X=False, Y=False, Z=True)
d.prompt.yes.clicked()
idle(d)
assert all(s().zeroed.values()) and [round(v, 2)+0 for v in s().position] == [0, 0, 10]
s().jog(7)
idle(d)
d.restart()
idle(d)
s().jog(-(d.cnc.work[0]), -(d.cnc.work[1]))
idle(d)

# The amber button alone goes through the whole preparation.
d.speed.set_active_id('100')
d.go()
idle(d)
assert s().zeroed == dict(X=True, Y=True, Z=False)
assert 'pince' in d.advise()[0]
d.speed.set_active_id('1')
d.go()
assert spin(5, lambda: s().clip_seen and not s().contact)
d.speed.set_active_id('100')
d.go()
idle(d)
assert s().zeroed['Z']
# Turnover holes first, then their colour stays on the board.
if d.following_work() == '01':
    d.go()
    d.go()
    assert spin(40, lambda: s().state == 'OPERATOR' or d.is_done('01')), (s().state, d.said)
    while not d.is_done('01'):
        d.go()
        spin(.2)
        assert spin(40, lambda: s().state == 'OPERATOR' or d.is_done('01')), (s().state, s().fault)
    assert 'Opération suivante' in d.advise()[0] and '✓' in d.works.get_text()
    shot(d, 'poste-trous')
    d.go()
    d.speed.set_active_id('1')
    d.go()
    assert spin(5, lambda: s().clip_seen and not s().contact)
    d.speed.set_active_id('100')
    d.go()
    idle(d)
assert s().zeroed['Z']
d.gesture('false')
d.go()
assert spin(60, lambda: len(s().scan['points']) > 64)
d.speed.set_active_id('1')
spin(1.2)
d.book.set_current_page(1)
shot(d, 'poste-palpage')
d.speed.set_active_id('100')
spin(1)
d.stop()
idle(d)
d.show_state()
assert s().state == 'STOPPED' and 'incomplet' in d.advise()[0]
kept = len(s().scan['points'])
d.go()
idle(d, 90)
assert s().scan['status'] == 'DONE' and len(s().scan['again']) >= 1 and kept < len(s().scan['points']), (s().notice, s().scan['status'])
assert spin(3, lambda: d.prompt)
shot(d.prompt, 'poste-origine')
d.prompt.yes.clicked()
idle(d)
assert not d.prompt and [round(v, 2)+0 for v in d.cnc.work] == [0, 0, 10]
print('relevé', len(s().scan['points']), 'repris', len(s().scan['again']))
raw = next(i for i, p in enumerate(d.paths) if 'RAW' in p.name and p.parent.name.startswith('02_'))
d.choice.set_active_id(str(raw))
d.start()
assert 'brut' in d.said, d.said
d.go()
assert spin(60, lambda: not d.work) and d.corrected, d.said
assert str(d.corrected).startswith(d.folder.name)

assert d.depth_view
spin(1.2)
shot(d, 'poste-profondeur')
# The corrected file follows the bent copper: real depth, not the displayed Z.
lot = core.compact_profile(d.pin)
low, high = (lot[0], lot[0]+lot[1]) if lot else (.08, .14)
depths = [d.cnc.surface(p[0]+d.cnc.offset[0], p[1]+d.cnc.offset[1])-d.cnc.offset[2]-p[2]
          for line in d.program.lines if line.motion == 1 and line.path for p in line.path if None not in p and p[2] < .6]
print(f'profondeur réelle {min(depths):.3f} à {max(depths):.3f} mm, attendue {low} à {high}')
assert low-.03 < min(depths) and max(depths) < high+.03

d.start()
assert 'pince' in d.said
d.go()
d.choice.set_active_id('corrected')
d.book.set_current_page(2)
d.go()
assert spin(20, lambda: s().state == 'OPERATOR'), (s().state, d.said)
d.go()
assert spin(20, lambda: d.drawn > 60), (s().state, s().fault and (s().fault.kind, s().fault.detail), d.drawn, s().confirmed, s().track.index, d.said, d.cnc.work)
shot(d, 'poste-gravure')
d.pause.clicked()
assert spin(20, lambda: s().state == 'PARKED') and d.cnc.work[2] >= 9.999 and not d.cnc.spinning
d.stop()
idle(d)
assert not d.cnc.unsafe and not d.cnc.lost_position

# Console, spindle, light theme, refused orders.
d.book.set_current_page(3)
d.entry.set_text('$100=5')
d.type()
assert 'refusée' in d.said
d.entry.set_text('$$')
d.type()
idle(d)
spin(.2)
assert '$100=800' in d.text.get_buffer().get_property('text')
prefs.current['theme'] = 'dark'
app.appearance()
shot(d, 'poste-console-sombre')
prefs.current['theme'] = 'light'
app.appearance()
spin(.3)
assert d.colours is app.tokens
shot(d, 'poste-console-clair')
d.book.set_current_page(0)
d.spindle()
idle(d)
assert d.cnc.spinning
d.spindle()
idle(d)
d.tool_changed()
assert s().scan['status'] == 'CHECK' and 'pince' in d.advise()[0]
d.gesture('unplug')
assert spin(9, lambda: s().state == 'FAULT')
assert '✓' not in ''.join(m.get_text() for m in d.marks) and 'inconnu' in d.spin_label.get_text()
shot(d, 'poste-panne')
d.go()
idle(d)
assert not any(s().zeroed.values()) and d.corrected is None
kept = d.folder.name
d.destroy()
spin(.2)
assert not Path(kept).exists()
assert before == sorted(str(p) for p in core.DATA.rglob('*')), 'Simulation écrite dans les vraies données'
print('Desk UI OK')

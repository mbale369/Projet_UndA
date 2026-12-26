"""UndA looks the same whatever the theme of the PC: python3 -B tests/ui_theme.py

Each window is drawn under several PC themes, in light and in dark, then compared
pixel by pixel. Every text must also stay readable on its own background.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import isolation  # noqa: E402,F401

PCS = ('Adwaita', 'Adwaita:dark', 'HighContrast', 'Yaru-dark', 'Yaru')
NAMES = ('principale', 'poste', 'simulation', 'cnc', 'origine', 'reglages', 'question', 'fichier', 'message')


def draw(mode, out):
    import time
    from unda import app as module
    from unda.app import App, Gdk, GLib, Gtk, prefs
    prefs.current['theme'] = mode
    GLib.idle_add(lambda: True)

    Gtk.Settings.get_default().set_property('gtk-cursor-blink', False)

    def picture(window):
        w = window.get_window()
        return Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height())

    def save(window, name):
        picture(window).savev(f'{out}/{name}.png', 'png', [], [])

    def spin(seconds):
        end = time.time()+seconds
        while time.time() < end:
            Gtk.main_iteration_do(False)
            time.sleep(.002)

    def grab(name, action):
        seen = []

        def look():
            for w in Gtk.Window.list_toplevels():
                if isinstance(w, Gtk.Dialog) and w.get_visible():
                    # The list of files is filled in several times: wait for three equal pictures.
                    seen.append(picture(w).get_pixels())
                    if len(seen) < 3 or not seen[-1] == seen[-2] == seen[-3]:
                        return True
                    save(w, name)
                    w.response(Gtk.ResponseType.CANCEL)
                    return False
            return True
        GLib.timeout_add(400, look)
        action()
    grab('message', lambda: module.notice('Essai'))
    app = App()
    spin(.6)
    save(app, 'principale')
    app.open_desk()
    GLib.source_remove(app.station.timer)
    app.station.timer = GLib.timeout_add(10**6, lambda: True)
    spin(.5)
    save(app.station, 'poste')
    app.station.propose('Aller à l’origine ?', 'Texte', 'Aller', 'Rester', lambda: None)
    spin(.4)
    save(app.station.prompt, 'origine')
    app.station.destroy()
    app.open_machine()
    app.machine.show_settings({100: 700.0, 101: 800.0})
    spin(.4)
    save(app.machine, 'cnc')
    app.machine.destroy()
    app.simulate()
    spin(.4)
    save(app.simulation, 'simulation')
    app.simulation.destroy()
    grab('question', lambda: app.question('Essai', 'Texte', 'Confirmer', True))
    grab('reglages', app.configure)
    grab('fichier', app.prepare_checkpoints)


def pixels(path):
    import gi
    gi.require_version('GdkPixbuf', '2.0')
    from gi.repository import GdkPixbuf
    p = GdkPixbuf.Pixbuf.new_from_file(str(path))
    return p.get_width(), p.get_height(), p.get_pixels()


def contrast(a, b):
    def light(c):
        v = [int(c[k:k+2], 16)/255 for k in (1, 3, 5)]
        v = [x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in v]
        return .2126*v[0]+.7152*v[1]+.0722*v[2]
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high+.05)/(low+.05)


if len(sys.argv) == 3:
    draw(*sys.argv[1:])
    sys.exit()
with tempfile.TemporaryDirectory() as folder:
    jobs = []
    for mode in ('light', 'dark'):
        for n, pc in enumerate(PCS):
            # One screen each: on a shared one, the windows steal the focus from each other.
            out = Path(folder)/mode/pc
            out.mkdir(parents=True)
            jobs.append(subprocess.Popen(['xvfb-run', '-n', str(240+n), '-s', '-screen 0 1366x900x24', sys.executable, '-B', __file__, mode, str(out)], stderr=subprocess.PIPE,
                                         env=dict(os.environ, GTK_THEME=pc, LANG='fr_FR.UTF-8')))
        for job in jobs:    # Five windows at a time.
            error = job.communicate()[1].decode()
            assert job.returncode == 0, error[-1500:]
        jobs = []
        for name in NAMES:
            first = pixels(Path(folder)/mode/PCS[0]/(name+'.png'))
            for pc in PCS[1:]:
                assert pixels(Path(folder)/mode/pc/(name+'.png')) == first, f'{name} change avec le thème {pc} du PC ({mode})'
from unda import style  # noqa: E402
for t in (style.DARK, style.LIGHT):
    for text in ('text', 'muted', 'strong', 'ok', 'warn', 'bad', 'titanium', 'flip', 'drill'):
        for ground in ('bg', 'surface', 'alt', 'raised'):
            assert contrast(t[text], t[ground]) >= 4.5, (text, ground, contrast(t[text], t[ground]))
    assert all(contrast(t['ink'], t[k]) >= 4.5 for k in ('action', 'hover', 'bad'))
print('Theme UI OK')

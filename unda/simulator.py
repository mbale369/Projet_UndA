"""Simulation window: the real sender, a virtual CNC, no port."""
import math
import time
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib, GdkPixbuf
from .gcode import Program
from .i18n import tr
from .sender import FAULTS, Sender, simulate
from .toolpath import HEIGHT, WIDTH, Scene
from .virtual_cnc import VirtualCNC

PERIOD = 40                       # ms
SPEEDS = (('1', '×1'), ('10', '×10'), ('100', '×100'))
SLOW = {'DRAIN': 2, 'RAISE': 1, 'RETURN': 2, 'STOPPING': 1}   # The pause must stay visible.
PAUSE = (('DRAIN', 'Finir les mouvements déjà reçus'), ('RAISE', 'Monter à Z10, arrêter la broche'),
         ('PARKED', 'Attendre Play'), ('RETURN', 'Revenir au même point'))
STATES = {'CONNECTING': 'Connexion à la CNC virtuelle', 'READY': 'Prêt', 'STARTING': 'Départ', 'RUN': 'Usinage simulé',
          'OPERATOR': 'Arrêt prévu dans le fichier', 'DRAIN': 'Pause demandée', 'RAISE': 'Pause demandée',
          'PARKED': 'En pause à Z10, broche arrêtée', 'RETURN': 'Reprise au même point', 'STOPPING': 'Arrêt en cours',
          'STOPPED': 'Arrêté, fraise levée', 'DONE': 'Parcours terminé', 'FAULT': 'Panne'}
FAILURES = (('unplug', 'Débrancher le câble USB'), ('damage', 'Abîmer une ligne pendant l’envoi'),
            ('lose_ok', 'Perdre une réponse de la CNC'), ('reboot', 'Redémarrer la CNC'))


def steps(folder, board, corrected=None):
    """Programs of the selected board, in the order of the kit."""
    found = [corrected] if corrected else []
    if folder and folder.is_dir():
        for path in sorted(folder.rglob('*.ngc')):
            others = [p for p in path.parts if p.endswith('_FINAL') and p != board]
            if not path.is_symlink() and not others:
                found.append(path)
    return found


def words(text):
    """Translate each part of a composed message."""
    parts = []
    for part in text.split(' · '):
        head, mark, tail = part.partition(' : ')
        number = head.removeprefix('Ligne ')
        parts.append(f'{tr("Ligne")} {number} : {tr(tail)}' if mark and number.isdigit() else tr(part))
    return ' · '.join(parts)


def pixbuf(svg):
    loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()


class Simulator(Gtk.Window):
    def __init__(self, app, paths):
        from .app import Segments, box, button, label, tone
        super().__init__(title=tr('Simulation')+' · UndA', transient_for=app)
        self.app, self.tone, self.paths = app, tone, list(paths)
        self.program = self.scene = self.sender = None
        self.scale = 1.0
        screen = self.get_screen()
        area = screen.get_display().get_monitor_at_point(0, 0).get_workarea()
        if area.height < 760 or area.width < 900:
            self.scale = max(.6, min((area.height-330)/HEIGHT, (area.width-50)/WIDTH, 1))
        outer = box(gap=9)
        outer.set_border_width(14)
        self.add(outer)
        head = box(True)
        self.choice = Gtk.ComboBoxText(hexpand=True)
        self.choice.get_accessible().set_name(tr('Étape à simuler'))
        self.choice.connect('changed', lambda *_: self.load())
        head.pack_start(self.choice, True, True, 0)
        head.add(button(tr('Autre fichier…'), self.browse))
        outer.add(head)
        note = label(tr('Simulation seulement : aucun port ouvert, aucune machine commandée.'), 'warning')
        note.set_max_width_chars(100)
        outer.add(note)
        self.image = Gtk.Image()
        self.image.set_size_request(int(WIDTH*self.scale), int(HEIGHT*self.scale))
        outer.add(self.image)
        self.state = label('', 'title')
        self.state.set_max_width_chars(80)
        outer.add(self.state)
        self.detail = label()
        self.detail.set_max_width_chars(100)
        outer.add(self.detail)
        trail = box(True, 14)
        self.trail = []
        for _, text in PAUSE:
            item = label('○ '+tr(text))
            item.set_line_wrap(False)
            trail.add(item)
            self.trail.append(item)
        outer.add(trail)
        self.gauge = Gtk.ProgressBar()
        outer.add(self.gauge)
        row = box(True)
        self.play = button('', self.toggle, 'action')
        self.halt = button(tr('Arrêter'), lambda: self.sender.stop())
        self.again = button(tr('Recommencer'), self.restart)
        self.speed = Segments()
        for key, text in SPEEDS:
            self.speed.append(key, text)
        self.speed.set_active_id('10')
        self.speed.get_accessible().set_name(tr('Vitesse de la simulation'))
        more = Gtk.MenuButton(label=tr('Essayer une panne'))
        menu = Gtk.Menu()
        for key, text in FAILURES:
            item = Gtk.MenuItem(label=tr(text))
            item.connect('activate', lambda _, k=key: self.fail(k))
            menu.append(item)
        menu.show_all()
        more.set_popup(menu)
        self.failures = more
        for widget in (self.play, self.halt, self.again, self.speed, more):
            row.add(widget)
        outer.add(row)
        self.timer = GLib.timeout_add(PERIOD, self.frame)
        self.connect('destroy', lambda *_: GLib.source_remove(self.timer))
        self.list_paths()
        self.show_all()

    def list_paths(self):
        self.choice.remove_all()
        for i, path in enumerate(self.paths):
            self.choice.append(str(i), path.stem.replace('_', ' ')[:70])
        self.choice.set_sensitive(bool(self.paths))
        if self.paths:
            self.choice.set_active(0)
        else:
            self.clear(tr('Ouvrir un kit dans UndA ou choisir un fichier.'))

    def browse(self):
        dialog = Gtk.FileChooserNative.new(tr('Choisir un parcours'), self, Gtk.FileChooserAction.OPEN, tr('Ouvrir'), tr('Annuler'))
        kind = Gtk.FileFilter()
        kind.set_name('G-code')
        for pattern in ('*.ngc', '*.gcode', '*.nc'):
            kind.add_pattern(pattern)
        dialog.add_filter(kind)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if path:
            self.paths.insert(0, Path(path))
            self.list_paths()

    def clear(self, text, name=''):
        self.program = self.scene = self.sender = None
        self.image.clear()
        self.state.set_text(text)
        self.tone(self.state, name)
        self.detail.set_text('')
        self.buttons()

    def load(self):
        key = self.choice.get_active_id()
        if key is None:
            return
        try:
            self.program = Program.load(self.paths[int(key)])
        except (OSError, ValueError) as exc:
            self.clear(tr('Parcours refusé')+' · '+words(str(exc)), 'bad')
            return
        self.scene = Scene(self.program)
        self.restart()

    def restart(self):
        self.cnc = VirtualCNC()
        self.sender = Sender(self.cnc)
        self.drawn, self.turn, self.clock = 0, 0.0, time.monotonic()
        self.repaint()
        self.show_state()

    def repaint(self):
        """Theme or program changed: whole scene again."""
        self.colours = self.app.tokens
        legend = [tr('À usiner'), tr('Déjà fait'), tr('Fraise et suite'), tr('Cuivre')]
        self.plate = pixbuf(self.scene.base(self.colours, legend, self.scale))
        if self.drawn:
            self.over(self.plate, self.scene.done(self.colours, self.program.lines[:self.drawn], self.scale))

    @staticmethod
    def over(target, svg):
        layer = pixbuf(svg)
        layer.composite(target, 0, 0, target.get_width(), target.get_height(), 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)

    def toggle(self):
        state = self.sender.state
        if state == 'READY':
            self.sender.start(self.program)
        elif state == 'RUN':
            self.sender.pause()
        elif state in ('PARKED', 'OPERATOR'):
            self.sender.play()
        self.show_state()

    def fail(self, kind):
        if not self.sender or not self.sender.busy:
            return
        if kind in ('damage', 'lose_ok'):
            setattr(self.cnc, kind, True)
        else:
            getattr(self.cnc, kind)()

    def frame(self):
        if not self.sender:
            return True
        now = time.monotonic()
        real, self.clock = min(now-self.clock, .12), now
        speed = int(self.speed.get_active_id())
        speed = min(speed, SLOW.get(self.sender.state, speed))
        before = self.sender.state
        # Short slices, so that a pause asked at ×100 is slowed as soon as it starts.
        left = real*speed
        while left > 0:
            simulate(self.sender, self.cnc, min(left, .2))
            left -= .2
            if self.sender.state != before:
                break
        self.turn = (self.turn+real*1.6) % 1
        self.draw()
        self.show_state()
        return True

    def draw(self):
        if self.colours is not self.app.tokens:
            self.repaint()
        lines, sender = self.program.lines, self.sender
        index = len(lines) if sender.state == 'DONE' else min(sender.track.index, sender.confirmed)
        if index > self.drawn:
            self.over(self.plate, self.scene.done(self.colours, lines[self.drawn:index], self.scale))
            self.drawn = index
        moving = Gtk.Settings.get_default().get_property('gtk-enable-animations')
        current = lines[index] if index < len(lines) and sender.busy else None
        following = lines[index+1:max(sender.confirmed, index+4)] if sender.state == 'RUN' else ()
        view = self.plate.copy()
        self.over(view, self.scene.tool(self.colours, self.cnc.work, self.cnc.spinning, self.turn if moving else .25,
                                       current, following, self.scale))
        self.image.set_from_pixbuf(view)

    def buttons(self):
        state = self.sender.state if self.sender else ''
        self.play.set_label(tr('Pause') if state in ('RUN', 'DRAIN', 'RAISE') else tr('Play') if state != 'READY' else tr('Lancer la simulation'))
        self.play.set_sensitive(state in ('READY', 'RUN', 'PARKED', 'OPERATOR'))
        self.halt.set_sensitive(state in ('RUN', 'OPERATOR', 'DRAIN', 'RAISE', 'PARKED', 'RETURN'))
        self.again.set_sensitive(bool(self.sender))
        self.failures.set_sensitive(bool(self.sender and self.sender.busy))

    def show_state(self):
        s = self.sender
        text, tint = tr(STATES[s.state]), {'DONE': 'ok', 'PARKED': 'ok', 'STOPPED': 'warn', 'OPERATOR': 'warn', 'FAULT': 'bad'}.get(s.state, '')
        x, y, z = self.cnc.work
        extra = f'X {x:.2f}   Y {y:.2f}   Z {z:.3f} mm   ·   '+(tr('broche en marche') if self.cnc.spinning else tr('broche arrêtée'))
        lines = self.program.lines
        if s.state == 'FAULT':
            title, advice = FAULTS[s.fault.kind]
            text = tr(title)
            extra = tr(advice)+(' · '+words(s.fault.detail) if s.fault.detail else '')
        else:
            if s.state == 'OPERATOR' and s.message:
                text += ' · '+s.message
            left = sum(line.seconds for line in lines[self.drawn:]) if s.busy else self.program.seconds
            if s.state != 'DONE':
                extra += '   ·   '+tr('reste environ {} min').format(math.ceil(left/60))
        self.state.set_text(text)
        self.tone(self.state, tint)
        self.detail.set_text(extra)
        self.gauge.set_fraction(self.drawn/len(lines))
        names = [name for name, _ in PAUSE]
        at = names.index(s.state) if s.state in names else -1
        for i, (item, (_, word)) in enumerate(zip(self.trail, PAUSE)):
            item.set_text(('● ' if i == at else '✓ ' if i < at else '○ ')+tr(word))
            self.tone(item, 'warn' if i == at else 'ok' if i < at else '')
        self.buttons()

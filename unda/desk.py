"""Control desk window: axes, zero, spindle, probe, map, program and console.

Every order goes to station.py, which checks it. This window drives the virtual CNC
itself; home.py extends it to the real one, held by driver.py. No port code here.
"""
import math
import tempfile
import threading
import time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, GLib, Gtk
from . import core, foreign, rehearsal
from .files import Files
from .gcode import Program
from .i18n import tr
from .relief import Relief
from .sender import FAULTS, simulate
from .simulator import PERIOD, SPEEDS, STATES, Simulator, pixbuf, steps, words
from .station import CHECK, SIZES, Station, grid
from .toolpath import HEIGHT, WIDTH, Scene
from .virtual_cnc import VirtualCNC

BLANK = 'G21\nG90\nG54\nG1 Z10 F100\nG0 X0 Y0\nG0 X100 Y-80\nM2'
HOLD, OTHER = 'hold', 'other'
DEEPEST = 10.0     # One click never goes further down.
TASKS = {'JOG': 'Déplacement', 'ZERO': 'Zéro', 'HOME': 'Retour au zéro', 'LIFT': 'Montée à Z10', 'SPINDLE': 'Broche',
         'PROBE_Z': 'Palpage du zéro Z', 'SCAN': 'Palpage de la plaque', 'CHECK': 'Contrôle de trois points',
         'OUTLINE': 'Tour de la carte à Z10', 'CONSOLE': 'Commande'}
KEYS = {'Left': (-1, 0, 0), 'Right': (1, 0, 0), 'Up': (0, 1, 0), 'Down': (0, -1, 0), 'Page_Up': (0, 0, 1), 'Page_Down': (0, 0, -1)}
# Order of the workshop. File folder number: name, colour on the board, face where it is done.
WORKS = {'01': ('Trous de retournement', 'flip', 'a'), '02': ('Gravure A', 'ok', 'a'), '04': ('Gravure B', 'ok', 'b'),
         '06': ('Perçages 1 mm', 'drill', 'b'), '07': ('Perçages 3 mm', 'drill', 'b'), '09': ('Découpe', 'strong', 'b')}
COPPER = {'02': 'a', '04': 'b'}
PULSE, REVEAL = .6, .9     # Seconds.
GESTURES = (('false', 'Faux contact sur un point'), ('dirt', 'Saleté sur un point'), ('shift', 'Plaque déplacée'),
            ('unplug', 'Débrancher le câble USB'), ('reboot', 'Redémarrer la CNC'))


def bent(x, y):
    """Board raised in the middle, away from the clamps."""
    u, v = min(max(x, 0), 110)/110, min(max(-y, 0), 95)/95
    return .3*math.sin(math.pi*u)*math.sin(math.pi*v)


class Desk(Gtk.Window):
    virtual = True
    states = STATES
    again = 'Reconnecter la CNC virtuelle'

    def __init__(self, app, pin=None, board=None, face='a', faces=None, items=()):
        from .app import Segments, box, button, label, tone
        super().__init__(title=tr('Poste CNC')+' · UndA', transient_for=app if isinstance(app, Gtk.Window) else None)
        self.app, self.tone = app, tone
        self.pin, self.board, self.face, self.faces = pin, board, face, faces or {}
        self.settings = self.faces.get(face)
        self.prompt = None
        self.folder = tempfile.TemporaryDirectory(prefix='unda-poste-')
        self.corrected = self.work = None
        self.closed, self.shown = False, None
        self.said, self.tint, self.shown_line, self.pressed = '', '', None, set()
        folder = core.DATA/'kits'/pin if pin else None
        self.items, self.cut = list(items), set()   # Files of any origin, and those finished.
        self.finished = {}
        self.paths = steps(folder, board) if folder else [i.path for i in self.items]
        self.details = {}
        self.program, self.ready = Program(BLANK), False
        self.scale = self.wanted = .6
        self.fit()

        outer = box(gap=10)
        outer.set_border_width(12)
        self.add(outer)
        top = box(True)
        self.state = label('', 'title')
        self.state.set_line_wrap(False)
        self.state.set_ellipsize(3)
        self.state.set_width_chars(12)
        names = box(gap=0)
        names.set_valign(Gtk.Align.CENTER)
        names.add(self.state)
        self.line(names)
        top.pack_start(names, True, True, 0)
        self.speed = Segments()
        for key, text in SPEEDS:
            self.speed.append(key, text)
        self.speed.set_active_id('1')
        self.speed.get_accessible().set_name(tr('Vitesse de la simulation'))
        self.speed.set_tooltip_text(tr('Vitesse de la simulation'))
        self.head(top)
        self.halt = button(tr('ARRÊTER')+'  ('+tr('Échap')+')', self.stop, 'stop')
        top.add(self.halt)
        outer.add(top)

        # The drawing takes the space left. The buttons on the right scroll on a small
        # screen; stop, pause and next step never do.
        columns = box(True, 14)
        outer.pack_start(columns, True, True, 0)
        left, right = box(gap=8), box(gap=8)
        columns.pack_start(left, True, True, 0)
        side = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, overlay_scrolling=False, min_content_height=200)
        side.add(right)
        columns.add(side)
        self.image = Gtk.Image()
        room = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL, vscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                  min_content_width=375, min_content_height=110)
        room.add(self.image)
        room.connect('size-allocate', self.resized)
        left.pack_start(room, True, True, 0)
        self.works = label()
        self.works.set_max_width_chars(95)
        left.add(self.works)

        readout = box(True, 10)
        readout.set_homogeneous(True)
        self.figures, self.marks = [], []
        for name in 'XYZ':
            cell = box(gap=2)
            figure, mark = label('', 'figure'), label()
            cell.add(figure)
            cell.add(mark)
            readout.add(cell)
            self.figures.append(figure)
            self.marks.append(mark)
        left.add(readout)
        self.detail = label()
        self.detail.set_max_width_chars(90)
        left.add(self.detail)

        card = box(gap=6)
        for name in ('card', 'tight'):
            card.get_style_context().add_class(name)
        self.advice = label('', 'step')
        self.advice.set_max_width_chars(80)
        card.add(self.advice)
        row = box(True)
        self.next = button('', self.go, 'action')
        row.pack_start(self.next, True, True, 0)
        self.pause = button(tr('Pause'), self.toggle)
        row.add(self.pause)
        card.add(row)
        self.gauge = Gtk.ProgressBar()
        card.add(self.gauge)
        left.add(card)

        self._axes(right, Segments, box, button, label)
        self._tabs(right, box, button, label)
        self.connect('key-press-event', self.key)
        self.connect('key-release-event', self.key_up)
        self.connect('focus-out-event', self.let_go)
        self.timer = GLib.timeout_add(PERIOD, self.beat)
        self.connect('destroy', self.close_all)
        self.restart()
        self.show_all()

    # Size.
    def fit(self):
        """Small screen: the whole of it, panels of the desktop excluded. Else a window that can be resized."""
        display = self.get_screen().get_display()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        self.set_default_size(min(1280, area.width-40), min(800, area.height-80))
        if area.width < 1500 or area.height < 900:
            self.maximize()

    def resized(self, _, area):
        self.wanted = round(min(1.6, max(.3, min(area.width/WIDTH, area.height/HEIGHT))), 2)

    # Building.
    def head(self, top):
        top.add(self.speed)

    def line(self, outer):
        from .app import label
        note = label(tr('CNC virtuelle : aucun port ouvert, aucune machine commandée.'), 'warning')
        note.set_max_width_chars(70)
        outer.add(note)

    def _axes(self, parent, Segments, box, button, label):
        self.size = Segments()
        for size in SIZES:
            self.size.append(str(size), f'{size:g}'.replace('.', ','))
        self.size.append(OTHER, tr('Autre'))
        self.size.append(HOLD, tr('Maintenir'))
        self.size.set_homogeneous(False)
        for choice in self.size.get_children():
            self.size.child_set_property(choice, 'expand', True)
        self.size.set_active_id('1.0')
        self.size.get_accessible().set_name(tr('Pas du déplacement'))
        self.size.set_tooltip_text(tr('Pas du déplacement. Maintenir : la fraise avance tant que le bouton est enfoncé.'))
        parent.add(self.size)
        self.other_row = box(True, 6)
        self.other = Gtk.SpinButton.new_with_range(.01, 50, 1)
        self.other.set_digits(2)
        self.other.set_value(2)
        self.other.get_accessible().set_name(tr('Pas personnalisé en mm'))
        self.other_row.pack_start(label(tr('Mon pas, en mm'), 'step'), True, True, 0)
        self.other_row.add(self.other)
        self.other_row.show_all()
        self.other_row.set_no_show_all(True)
        self.other_row.hide()
        self.size.connect('changed', lambda *_: self.other_row.set_visible(self.size.get_active_id() == OTHER))
        parent.add(self.other_row)
        pad = Gtk.Grid(row_spacing=6, column_spacing=6, halign=Gtk.Align.CENTER)
        self.pad = {}
        for text, name, column, line, way in (('▲\nY+', 'Y plus', 1, 0, (0, 1, 0)), ('◀ X−', 'X moins', 0, 1, (-1, 0, 0)),
                                              ('X+ ▶', 'X plus', 2, 1, (1, 0, 0)), ('Y−\n▼', 'Y moins', 1, 2, (0, -1, 0)),
                                              ('▲\nZ+', 'Z plus', 4, 0, (0, 0, 1)), ('Z−\n▼', 'Z moins', 4, 2, (0, 0, -1))):
            b = Gtk.Button(label=text)
            b.set_name('axis')
            b.get_child().set_justify(Gtk.Justification.CENTER)
            b.get_accessible().set_name(name)
            b.connect('clicked', lambda _, w=way: self.step(w))
            b.connect('button-press-event', lambda _, e, w=way: self.press(w))
            b.connect('button-release-event', lambda *_: self.let_go())
            b.connect('leave-notify-event', lambda *_: self.let_go())
            pad.attach(b, column, line, 1, 1)
            self.pad[way] = b
        home = button(tr('Aller\nau zéro'), lambda: self.ask(self.cnc_do.go_home), 'axis')
        home.get_child().set_justify(Gtk.Justification.CENTER)
        home.set_tooltip_text(tr('Monter à Z10, puis revenir au-dessus du zéro'))
        lift = button('Z10', lambda: self.ask(self.cnc_do.lift), 'axis')
        lift.set_tooltip_text(tr('Monter à Z10'))
        pad.attach(home, 1, 1, 1, 1)
        pad.attach(lift, 4, 1, 1, 1)
        self.home, self.up = home, lift
        parent.add(pad)
        # The reason stays beside the arrows as long as X and Y are refused.
        self.hint = box(gap=4)
        self.hint_text = label('', 'warning')
        self.hint_text.set_max_width_chars(40)
        self.hint_text.set_justify(Gtk.Justification.LEFT)
        self.rise = button(tr('Remonter et libérer X et Y'), lambda: self.ask(self.cnc_do.free_rise), 'small')
        self.hint.add(self.hint_text)
        self.hint.add(self.rise)
        self.hint.show_all()
        self.hint.set_no_show_all(True)
        self.hint.hide()
        parent.add(self.hint)
        self.keyboard = Gtk.CheckButton(label=tr('Clavier'), valign=Gtk.Align.CENTER)
        self.keyboard.get_accessible().set_name(tr('Flèches du clavier'))
        self.keyboard.set_tooltip_text(tr('Flèches : X et Y. Page haut et Page bas : Z. Une pression, un pas.'))
        pad.attach(self.keyboard, 5, 1, 1, 1)

        card = box(gap=4)
        for name in ('card', 'tight'):
            card.get_style_context().add_class(name)
        row = box(True)
        self.spin_label = label('', 'step')
        row.pack_start(self.spin_label, True, True, 0)
        self.power = Gtk.SpinButton.new_with_range(1, 1000, 10)
        self.power.set_value(180)
        self.power.get_accessible().set_name(tr('Consigne de broche S'))
        self.power.set_tooltip_text(tr('Consigne de broche S'))
        row.add(self.power)
        self.spin = button('', self.spindle, 'small')
        row.add(self.spin)
        card.add(row)
        self.free = Gtk.CheckButton(label=tr('Pince retirée, fraise libre'))
        self.free.connect('toggled', self.clip_moved)
        card.add(self.free)
        parent.add(card)

    def _tabs(self, parent, box, button, label):
        book = self.book = Gtk.Notebook()
        book.set_name('tabs')
        def page(title):
            content = box(gap=8)
            content.set_border_width(8)
            book.append_page(content, Gtk.Label(label=title))
            return content
        zero = page(tr('Zéro'))
        row = box(True, 6)
        self.zeros = []
        for text, axes in (('X', 'X'), ('Y', 'Y'), ('X Y', 'XY'), ('Z', 'Z')):
            b = button(tr('Zéro')+' '+text, lambda a=axes: self.ask(self.cnc_do.zero, a), 'small')
            row.pack_start(b, True, True, 0)
            self.zeros.append(b)
        zero.add(row)
        self.touch = button(tr('Toucher la plaque avec la pince'), self.touch_plate, 'small')
        self.probe_z = button(tr('Palper le zéro Z'), lambda: self.ask(self.cnc_do.probe_zero), 'small')
        self.changed = button(tr('Fraise changée'), self.tool_changed, 'small')
        self.changed.set_tooltip_text(tr('Oublie le zéro Z. X, Y et le relevé sont gardés, puis contrôlés sur trois points.'))
        for b in (self.touch, self.probe_z, self.changed) if self.virtual else (self.probe_z, self.changed):
            zero.add(b)
        probe = page(tr('Palpage'))
        self.map_label = label()
        self.map_label.set_max_width_chars(44)
        probe.add(self.map_label)
        self.scan_new = button(tr('Palper toute la plaque'), lambda: self.scan(False), 'small')
        self.scan_on = button(tr('Reprendre le palpage'), lambda: self.scan(True), 'small')
        self.scan_check = button(tr('Contrôler trois points'), lambda: self.ask(self.cnc_do.check), 'small')
        self.turnover = button(tr('Plaque retournée'), self.flip, 'small')
        self.turnover.set_tooltip_text(tr('Passe à l’autre face. Le zéro et le relevé sont à refaire, les trous de retournement restent visibles.'))
        for b in (self.scan_new, self.scan_on, self.scan_check, self.turnover):
            probe.add(b)
        job = page(tr('Fichiers'))
        self.choice = Files()
        self.choice.get_accessible().set_name(tr('Étape à simuler') if self.virtual else tr('Étape'))
        self.fill()
        self.choice.connect('changed', lambda *_: self.load())
        job.pack_start(self.choice, True, True, 0)
        row = box(True, 6)
        job.add(row)
        self.around = button(tr('Tour de la carte à Z10'), self.go_around, 'small')
        row.pack_start(self.around, True, True, 0)
        self.launch = button(tr('Lancer'), self.start, 'small')
        row.pack_start(self.launch, True, True, 0)
        row = box(True, 6)
        self.slow = button(tr('Ralentir'), lambda: self.cnc_do.feed(-1), 'small')
        self.normal = button(tr('Vitesse normale'), lambda: self.cnc_do.feed(0), 'small')
        self.rate = label()
        for b in (self.slow, self.normal, self.rate):
            row.add(b)
        job.add(row)
        talk = page(tr('Console'))
        self.text = Gtk.TextView(editable=False, cursor_visible=False)
        self.text.set_name('console')
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_size_request(-1, 110)
        self.scroll.add(self.text)
        talk.pack_start(self.scroll, True, True, 0)
        self.entry = Gtk.Entry(placeholder_text=tr('$$ ou G0 X10 Y-10'))
        self.entry.get_accessible().set_name(tr('Commande'))
        self.entry.connect('activate', lambda *_: self.type())
        talk.add(self.entry)
        parent.pack_start(book, True, True, 0)
        if not self.virtual:
            return
        trial = page(tr('Essais'))
        trial.add(label(tr('Provoquer un problème sur la CNC virtuelle')))
        grid = Gtk.Grid(row_spacing=6, column_spacing=6, column_homogeneous=True)
        for n, (key, text) in enumerate(GESTURES):
            grid.attach(button(tr(text), lambda k=key: self.gesture(k), 'small'), 0, n, 2, 1) if n == 4 else \
                grid.attach(button(tr(text), lambda k=key: self.gesture(k), 'small'), n % 2, n//2, 1, 1)
        trial.add(grid)
        trial.add(button(tr('Recommencer à zéro'), self.restart, 'small'))

    # Virtual CNC.
    def machine(self):
        self.cnc = VirtualCNC(start=(-4, 5, 12), copper=bent)
        self.cnc.margin = .02
        self.cnc_do = Station(self.cnc)

    def restart(self):
        self.machine()
        self.relief = Relief(grid(self.settings)) if self.settings else None
        self.finished, self.tool_used, self.was = {}, False, ''
        self.cut = set()
        self.drawn_map = self.depth_view = self.layer = None
        self.pulse, self.contacts, self.reveal = 1.0, 0, 0.0
        self.close_prompt()
        self.corrected, self.shown_line, self.turn, self.clock = None, None, 0.0, time.monotonic()
        self.free.set_active(False)
        self.say('')
        self.fill()
        self.load()

    def gesture(self, kind):
        c = self.cnc
        if kind in ('unplug', 'reboot'):
            getattr(c, kind)()
            return
        if kind == 'shift':
            old = c.surface
            c.surface = lambda x, y: old(x, y)+.0025*(x-c.offset[0])
            self.say(tr('Plaque déplacée'), 'warn')
            return
        nodes = self.settings and [n for n in self.nodes() if n not in (self.cnc_do.scan or {}).get('points', {})]
        if not nodes:
            self.say(tr('Ouvrir un kit dans UndA pour palper une carte.'), 'warn')
            return
        bad, first = nodes[len(nodes)//2], []
        def noise(x, y):
            near = math.dist((x-c.offset[0], y-c.offset[1]), bad) < .1
            if near and not first:
                first.append(c.contacts)
            return .15 if near and (kind == 'dirt' or c.contacts == first[0]) else 0
        c.false_contact = noise
        self.say(tr('Problème préparé : lancer le palpage'), 'warn')

    def nodes(self):
        return grid(self.settings)

    def touch_plate(self):
        """What the operator does by hand on the real machine."""
        self.free.set_active(False)
        self.cnc.clip = self.cnc.touching = True
        GLib.timeout_add(700, self.untouch, self.cnc)

    @staticmethod
    def untouch(cnc):
        cnc.touching = False
        return False

    def clip_moved(self, *_):
        if self.virtual:
            self.cnc.clip = not self.free.get_active()

    # Orders.
    def say(self, text, tint=''):
        self.said, self.tint = text, tint

    def ask(self, action, *args, **options):
        """Send an order; a refusal is written, never a dialog."""
        try:
            action(*args, **options)
            self.say('')
        except ValueError as exc:
            self.say(tr(str(exc)), 'warn')
        self.show_state()

    def stop(self):
        self.cnc_do.stop()

    def step(self, way):
        if self.size.get_active_id() != HOLD:
            self.other.update()
            size = self.other.get_value() if self.size.get_active_id() == OTHER else float(self.size.get_active_id())
            down = way[2] < 0
            if down:
                size = min(size, DEEPEST)
            self.ask(self.cnc_do.jog, *(round(d*size, 3) for d in way))
            if down and size >= 2 and not self.tint:
                self.say(tr('Descente lente de {} mm, environ {} s. Elle s’arrête au contact de la sonde.').format(f'{size:g}', math.ceil(size)))
        elif way[2] < 0:
            self.say(tr('Descente continue interdite : utiliser les pas'), 'warn')

    def press(self, way):
        if self.size.get_active_id() == HOLD and way[2] >= 0:
            self.ask(self.cnc_do.hold, *way)
        return False

    def let_go(self, *_):
        self.cnc_do.release()
        return False

    def key(self, _, event):
        name = Gdk.keyval_name(event.keyval)
        if name == 'Escape':
            self.stop()
            return True
        way = KEYS.get((name or '').replace('KP_', ''))
        if not way or not self.keyboard.get_active() or isinstance(self.get_focus(), (Gtk.Entry, Gtk.TextView)):
            return False
        if name not in self.pressed:    # Key repeat must not pile up moves.
            self.pressed.add(name)
            self.press(way)
            self.step(way)
        return True

    def key_up(self, _, event):
        self.pressed.discard(Gdk.keyval_name(event.keyval))
        self.let_go()
        return False

    def spindle(self):
        on = not self.cnc_do.spinning
        self.ask(self.cnc_do.spindle, on, self.power.get_value(), self.free.get_active())

    def tool_changed(self):
        self.free.set_active(False)
        self.tool_used = False
        self.ask(self.cnc_do.forget, 'Z')

    def flip(self):
        """Other face: every origin is new, the finished work stays drawn."""
        other = 'b' if self.face == 'a' else 'a'
        if self.cnc_do.busy or other not in self.faces:
            return
        self.face, self.settings = other, self.faces[other]
        self.relief = Relief(grid(self.settings))
        self.corrected = self.depth_view = self.drawn_map = None
        self.free.set_active(False)
        self.tool_used = False
        self.cnc_do.forget('XYZ')
        self.fill()
        self.load()
        self.say(tr('Face B : refaire les zéros') if other == 'b' else tr('Face A : refaire les zéros'), 'warn')

    # Finished work.
    def work_of(self, path):
        """Number of the operation of a file, '' when it does not cut."""
        if path is None or self.items:
            return ''
        if path == self.corrected:
            return next(n for n, face in COPPER.items() if face == self.face)
        number = path.parent.name[:2]
        return number if number in WORKS and 'SANS_BROCHE' not in path.name else ''

    def files(self, number):
        return ['corrected'] if number in COPPER else [str(i) for i, p in enumerate(self.paths) if self.work_of(p) == number]

    def is_done(self, number):
        return all(self.finished.get((number, key), (0, 0, False))[2] for key in self.files(number))

    def following_work(self):
        """First operation not finished, in the order of the workshop."""
        return next((n for n in WORKS if self.files(n) and WORKS[n][2] in self.faces and not self.is_done(n)), None)

    def keep_work(self, complete):
        number = self.work_of(self.selected())
        if number and self.drawn:
            key = 'corrected' if number in COPPER else self.choice.get_active_id()
            if complete or not self.finished.get((number, key), (0, 0, False))[2]:
                self.finished[number, key] = self.program, self.drawn, complete
                self.tool_used = True
        elif self.items and self.drawn:
            self.tool_used = True
            if complete:
                self.cut.add(self.choice.get_active_id())
        self.marks_done()

    def marks_done(self):
        done = {key for (_, key), found in self.finished.items() if found[2]} | self.cut
        for key in self.choice.rows:
            self.choice.mark(key, key in done)

    def before(self):
        """Work already on this face, except the program on screen. Turnover holes cross the board."""
        here = self.work_of(self.selected()), 'corrected' if self.choice.get_active_id() == 'corrected' else self.choice.get_active_id()
        return [(k, v) for k, v in self.finished.items() if v[1] and k != here and (WORKS[k[0]][2] == self.face or k[0] == '01')]

    # Origin.
    def close_prompt(self):
        window, self.prompt = self.prompt, None
        if window:
            window.destroy()

    def origin(self):
        """After a probe or a program: the small window that proposes the work origin."""
        s = self.cnc_do
        self.close_prompt()
        if not s.zeroed['Z']:
            return
        if not (s.zeroed['X'] and s.zeroed['Y']):
            self.propose(tr('Z est trouvé. Fixer aussi X et Y ici ?'),
                         tr('La position actuelle deviendra X0 Y0. Le zéro Z reste sur le cuivre et la fraise attend à Z10.'),
                         tr('Oui, X0 Y0 est ici'), tr('Non, je place la fraise'), lambda: self.ask(s.zero, 'XY'))
        elif math.dist(s.position, (0, 0, 10)) > .01:
            self.propose(tr('Aller à l’origine de travail X0 Y0 Z10 ?'),
                         tr('La fraise monte d’abord à Z10, 10 mm au-dessus du cuivre, puis va à X0 Y0.'),
                         tr('Aller à X0 Y0 Z10'), tr('Rester ici'), lambda: self.ask(s.go_home))

    def propose(self, title, text, yes, no, action):
        from .app import box, button, label
        window = self.prompt = Gtk.Window(title=tr('Origine de travail')+' · UndA', transient_for=self, resizable=False,
                                          type_hint=Gdk.WindowTypeHint.DIALOG, window_position=Gtk.WindowPosition.CENTER_ON_PARENT)
        content = box(gap=12)
        content.set_border_width(18)
        content.add(label(title, 'title'))
        content.add(label(text))
        row = box(True)
        row.set_halign(Gtk.Align.END)
        def accept():
            self.close_prompt()
            action()
        window.no, window.yes = button(no, self.close_prompt), button(yes, accept, 'action')
        row.add(window.no)
        row.add(window.yes)
        content.add(row)
        window.add(content)
        window.connect('key-press-event', self.key)
        window.connect('delete-event', lambda *_: self.close_prompt() or True)
        window.show_all()
        window.yes.grab_focus()

    def scan(self, resume):
        if not self.settings:
            self.say(tr('Ouvrir un kit dans UndA pour palper une carte.') if not self.items else tr('Le relevé de la plaque demande un kit FIKA. Ces fichiers sont usinés tels quels.'), 'warn')
            return
        self.free.set_active(False)
        if not resume:
            self.corrected = self.depth_view = None
            self.fill()
        self.ask(self.cnc_do.autolevel, self.settings, resume)

    def type(self):
        self.ask(self.cnc_do.command, self.entry.get_text(), self.free.get_active())
        if not self.tint:
            self.entry.set_text('')

    def go_around(self):
        if self.ready:
            self.ask(self.cnc_do.outline, self.program)
        else:
            self.say(tr('Choisir d’abord un fichier accepté'), 'warn')

    def confirm(self, title, text, yes):
        """Real machine: a question. Virtual one: nothing to lose."""
        return True

    def in_order(self):
        """False when the operator gives up a file already cut, or not expected now."""
        key, number = self.choice.get_active_id(), self.work_of(self.selected())
        name = tr(WORKS[number][0]) if number else self.items[int(key)].title if self.items else ''
        kept = 'corrected' if number in COPPER else key
        if key in self.cut or number and self.finished.get((number, kept), (0, 0, False))[2]:
            return self.confirm(tr('Déjà usiné sur cette plaque : {}').format(name),
                                tr('Le relancer coupe une deuxième fois au même endroit. Pour une autre carte, choisir d’abord Nouvelle plaque dans le menu de la carte.'),
                                tr('Relancer quand même'))
        expected = self.following_work() if number else None
        if number and expected and number != expected:
            return self.confirm(tr('Ce n’est pas l’étape attendue'),
                                tr('Fichier choisi : {}. Étape attendue : {}.').format(name, tr(WORKS[expected][0]))+'\n\n'+tr('Un fichier lancé au mauvais moment peut perdre la carte.'),
                                tr('Lancer ce fichier quand même'))
        return True

    def start(self):
        if not self.ready:      # Never the blank path shown when nothing can be read.
            self.say(tr('Choisir d’abord un fichier accepté'), 'warn')
            return
        mapped = self.choice.get_active_id() == 'corrected'
        name = '' if mapped or not self.selected() else self.selected().parent.name
        side = WORKS.get('' if self.items else name[:2], ('', '', self.face))[2]
        if self.faces and side != self.face and not mapped:
            self.say(tr('Cette opération se fait sur l’autre face : retourner la plaque'), 'warn')
            return
        if not self.items and name.startswith(('02_', '04_')) and 'RAW' in self.selected().name:
            self.say(tr('Fichier brut : palper, puis graver le fichier corrigé'), 'warn')
            return
        if not self.in_order():
            return
        self.depth_view = None
        self.ask(self.cnc_do.start, self.program, self.free.get_active(), mapped)

    def toggle(self):
        state = self.cnc_do.state
        self.cnc_do.pause() if state == 'RUN' else self.cnc_do.play()

    def correct(self):
        """FIKA formula on the simulated map, in a temporary folder."""
        if self.work:
            return
        folder = tempfile.mkdtemp(dir=self.folder.name)
        self.work = rehearsal.correct(self.pin, self.board, self.face, self.cnc_do.scan['points'], folder), self.cnc_do.scan

    def poll_correction(self):
        if not self.work or self.work[0].poll() is None:
            return
        (process, scan), self.work = self.work, None
        found, reason = rehearsal.result(process)
        if scan is not self.cnc_do.scan:    # Zero or map changed meanwhile.
            return
        if found:
            self.corrected = found
            self.fill('corrected')
            self.show_depth()
            self.say(tr('Fichier corrigé prêt, hauteur appliquée une seule fois'), 'ok')
        else:
            self.say(words(reason), 'bad')

    # Guide.
    def advise(self):
        """One next step: (sentence, button, action or None)."""
        s = self.cnc_do
        if s.state == 'FAULT':
            return tr(FAULTS[s.fault.kind][1]), tr(self.again), self.restart
        if s.state == 'LOCKED':
            return tr(FAULTS['LOCKED'][1]), tr('Déverrouiller'), s.unlock
        if s.state == 'OPERATOR':
            return s.message or tr(STATES['OPERATOR']), tr('Play'), s.play
        if s.state == 'PARKED':
            return tr(STATES['PARKED']), tr('Play'), s.play
        if s.busy or s.state == 'CONNECTING':
            return '', '', None
        work = self.following_work() if self.settings else None
        if self.settings and work is None and self.finished:
            return self.all_done()
        if self.tool_used and work and not any(k[0] == work for k in self.finished):
            if WORKS[work][2] != self.face:
                return tr('Cette face est finie. Retourner la plaque sur ses deux trous.'), tr('Plaque retournée'), self.flip
            return tr('Opération suivante : {}. Monter la bonne fraise.').format(tr(WORKS[work][0])), tr('Fraise changée'), self.tool_changed
        if not (s.zeroed['X'] and s.zeroed['Y']):
            return (tr('1. Amener la fraise au-dessus du coin de la plaque.') if not self.items else tr('1. Amener la fraise au-dessus du point X0 Y0 du fichier : la croix sur le dessin.')), tr('C’est ici : zéro X et Y'), lambda: self.ask(s.zero, 'XY')
        probing = not s.zeroed['Z'] or work in COPPER and (not s.scan or s.scan['status'] != 'DONE')
        if self.settings and probing and not s.clip_seen or not s.zeroed['Z'] and not s.clip_seen:
            return tr('2. Brancher la pince, puis toucher la plaque avec elle : UndA vérifie la sonde.'), *self.clip_step()
        if not s.zeroed['Z']:
            return tr('3. Placer la fraise à moins de 12 mm du cuivre. Le zéro Z se fait par deux contacts concordants.'), tr('Palper le zéro Z'), lambda: self.ask(s.probe_zero)
        if self.items:
            return self.advise_file()
        if not self.settings:
            return tr('Ouvrir un kit dans UndA pour palper une carte.'), '', None
        if work and WORKS[work][2] != self.face:
            return tr('Cette face est finie. Retourner la plaque sur ses deux trous.'), tr('Plaque retournée'), self.flip
        if work and work not in COPPER:
            if not self.free.get_active():
                return tr('Retirer la pince de la fraise.'), tr('Pince retirée, fraise libre'), lambda: self.free.set_active(True)
            return tr('Tout est prêt pour : {}').format(tr(WORKS[work][0])), tr('Lancer cette opération'), lambda: self.run_work(work)
        if not s.scan:
            return tr('4. Mesurer la plaque. Les points douteux sont repris tout seuls.'), tr('Palper toute la plaque'), lambda: self.scan(False)
        if s.scan['status'] == 'CHECK':
            return tr(CHECK), tr('Contrôler trois points'), lambda: self.ask(s.check)
        if s.scan['status'] == 'DRIFT':
            return tr('Contrôler la fraise et les brides, puis recommencer.'), tr('Palper toute la plaque'), lambda: self.scan(False)
        if s.scan['status'] != 'DONE':
            return tr('Le relevé est incomplet : les points déjà mesurés sont gardés.'), tr('Reprendre le palpage'), lambda: self.scan(True)
        if not self.corrected:
            text = tr('5. Calculer la profondeur avec la formule adaptative FIKA.')
            return (text, tr('Calcul en cours…'), None) if self.work else (text, tr('Calculer la gravure'), self.correct)
        if not self.free.get_active():
            return tr('6. Retirer la pince de la fraise.'), tr('Pince retirée, fraise libre'), lambda: self.free.set_active(True)
        return tr('7. Tout est prêt. Le fichier choisi est affiché dans Parcours.'), tr('Lancer ce parcours'), self.start

    def all_done(self):
        return tr('Toutes les opérations sont finies.'), '', None

    def advise_file(self):
        """Files without a kit: one after the other, a new Z zero when the tool changes."""
        key = self.choice.get_active_id()
        if not self.ready:
            return tr('Choisir dans Fichiers un fichier accepté.'), '', None
        item = self.items[int(key)]
        if key in self.cut:
            left = [k for k in self.choice.rows if k not in self.cut and not self.items[int(k)].error]
            if not left:
                return tr('Tous les fichiers sont finis.'), '', None
            after = next((k for k in left if int(k) > int(key)), left[0])
            other = self.items[int(after)]
            if other.tool != item.tool:
                return (tr('Fichier suivant : {}. Monter la bonne fraise.').format(other.title), tr('Fraise changée'),
                        lambda: (self.tool_changed(), self.choice.set_active_id(after)))
            return tr('Fichier suivant : {}').format(other.title), tr('Fichier suivant'), lambda: self.choice.set_active_id(after)
        if not self.free.get_active():
            return tr('Retirer la pince de la fraise.'), tr('Pince retirée, fraise libre'), lambda: self.free.set_active(True)
        return tr('Vérifier la fraise et le fichier : {}').format(item.detail), tr('Lancer ce fichier'), self.start

    def clip_step(self):
        return tr('Simuler ce contact'), self.touch_plate

    def run_work(self, number):
        key = next(k for k in self.files(number) if not self.finished.get((number, k), (0, 0, False))[2])
        self.choice.set_active_id(key)
        self.start()

    def go(self):
        action = self.advise()[2]
        if action:
            action()
        self.show_state()

    # Program.
    def selected(self):
        key = self.choice.get_active_id()
        return self.corrected if key == 'corrected' else self.paths[int(key)] if key else None

    def fill(self, wanted='0'):
        self.choice.remove_all()
        if self.corrected:
            self.choice.append('corrected', tr('Gravure corrigée'))
        for i, path in enumerate(self.paths):
            item = self.items[i] if self.items else None
            self.choice.append(str(i), item.title if item else path.stem.replace('_', ' '))
            if item:
                self.choice.describe(str(i), tr('Refusé')+' · '+words(item.error) if item.error else item.detail, bool(item.error))
            elif path in self.details:
                self.choice.describe(str(i), self.details[path])
        self.marks_done()
        self.choice.set_active_id(wanted)
        missing = [p for p in self.paths if p not in self.details]
        if missing and not self.items:
            self.details.update(dict.fromkeys(missing, ''))
            threading.Thread(target=self.measure, args=(missing,), daemon=True).start()

    def measure(self, paths):
        """Size, depth and time of the kit files, read apart so that the window stays quick."""
        for path in paths:
            try:
                text = foreign.summary(Program.load(path))
            except (OSError, ValueError):
                continue
            GLib.idle_add(self.measured, path, text)

    def measured(self, path, text):
        self.details[path] = text
        if not self.closed and path in self.paths:
            self.choice.describe(str(self.paths.index(path)), text)
        return False

    def load(self):
        path = self.selected()
        self.ready = False
        try:
            key = self.choice.get_active_id()
            if self.items and key and self.items[int(key)].error:
                raise ValueError(self.items[int(key)].error)
            self.program = Program.load(path) if path else Program(BLANK)
            self.ready = bool(path)
        except (OSError, ValueError) as exc:
            self.program = Program(BLANK)
            self.say(tr('Parcours refusé')+' · '+words(str(exc)), 'bad')
        self.scene, self.drawn = Scene(self.program, [v[0] for _, v in self.before()]), 0
        self.colour = WORKS.get(self.work_of(path), ('', 'ok'))[1]
        self.repaint()

    # Drawing.
    def repaint(self):
        self.colours = self.app.tokens
        legend = [tr('À usiner'), tr('Déjà fait'), tr('Fraise et suite'), tr('Cuivre')]
        self.plate = pixbuf(self.scene.base(self.colours, legend, self.scale, self.colour))
        for (number, _), (program, count, _) in self.before():
            Simulator.over(self.plate, self.scene.done(self.colours, program.lines[:count], self.scale, WORKS[number][1]))
        if self.drawn:
            Simulator.over(self.plate, self.scene.done(self.colours, self.program.lines[:self.drawn], self.scale, self.colour))
        self.drawn_map = None
        if self.depth_view:
            self.show_depth()

    def show_depth(self):
        """Relief and asked depth, from the measured map and the corrected file."""
        points = self.cnc_do.scan['points']
        cuts = self.relief.depths(points, self.program)
        if not cuts:
            return
        words = [tr('À mesurer'), tr('Mesuré'), tr('Mesuré deux fois'), tr('Douteux'), tr('Hauteur')]
        ground = pixbuf(self.relief.ground(self.colours, points, {}, (), words, self.scale, True))
        full = ground.copy()
        Simulator.over(full, self.relief.depth(self.colours, points, cuts, tr('Profondeur demandée'), self.scale))
        if not self.depth_view:
            self.reveal = 0.0
        self.depth_view = ground, full

    def beat(self):
        """Clicks and the display go first, finished tasks take turns with this clock: a slow PC never freezes."""
        start = time.monotonic()
        try:
            self.frame()
        finally:
            spent = int((time.monotonic()-start)*1000)
            if not self.closed:
                self.timer = GLib.timeout_add(max(15, PERIOD-spent), self.beat, priority=GLib.PRIORITY_DEFAULT_IDLE)
        return False

    def frame(self):
        now = time.monotonic()
        real, self.clock = min(now-self.clock, .12), now
        self.advance(real)
        self.turn = (self.turn+real*1.6) % 1
        self.poll_correction()
        self.follow_state()
        self.pulse, self.reveal = self.pulse+real/PULSE, self.reveal+real/REVEAL
        self.draw()
        self.show_state()

    def advance(self, real):
        left = real*int(self.speed.get_active_id())
        while left > 0:
            simulate(self.cnc_do, self.cnc, min(left, .2))
            left -= .2

    def follow_state(self):
        """What the end of an action brings: colour on the board, question about the origin."""
        s, was = self.cnc_do, self.was
        self.was = s.state
        if s.busy:
            self.close_prompt()
        running = ('RUN', 'OPERATOR', 'DRAIN', 'RAISE', 'PARKED', 'RETURN', 'STOPPING')
        if was in running and s.state in ('DONE', 'STOPPED') and not s.task:
            if s.state == 'DONE':
                self.drawn = len(self.program.lines)
            self.keep_work(s.state == 'DONE')
            self.repaint()
            self.origin()
        elif was in ('TASK', 'STARTING') and s.state == 'READY' and s.task in ('PROBE_Z', 'SCAN', 'CHECK'):
            self.origin()

    def place(self):
        """Tool in work coordinates: exact on the virtual CNC, last report on the real one."""
        return self.cnc.work if self.virtual else self.cnc_do.position or (0.0, 0.0, 10.0)

    def draw_map(self):
        """Probing: surface growing from the measures, needle at its real place."""
        s, scan = self.cnc_do, self.cnc_do.scan
        points = scan['points']
        words = [tr('À mesurer'), tr('Mesuré'), tr('Mesuré deux fois'), tr('Douteux'), tr('Hauteur')]
        key = len(points), sum(points.values()), len(scan['again']), len(scan['doubtful'])
        if key != self.drawn_map:
            self.drawn_map = key
            self.layer = pixbuf(self.relief.ground(self.colours, points, scan['doubtful'], scan['again'], words, self.scale))
        if s.contacts != self.contacts:
            self.contacts, self.pulse = s.contacts, 0.0
        left = [n for n in scan['order'] if n not in points][:4]
        moving = Gtk.Settings.get_default().get_property('gtk-enable-animations')
        view = self.layer.copy()
        Simulator.over(view, self.relief.probe(self.colours, points, self.place(), left if s.task == 'SCAN' else (),
                                               self.pulse if moving else .3 if s.contact else None, s.contact, self.scale))
        self.image.set_from_pixbuf(view)

    def draw(self):
        if self.colours is not self.app.tokens or abs(self.wanted-self.scale) > .015:
            self.scale, self.shown = self.wanted, None
            self.repaint()
        s = self.cnc_do
        if s.task in ('SCAN', 'CHECK') and s.scan and (s.busy or s.scan['status'] != 'DONE'):
            self.shown = None
            self.draw_map()
            return
        if self.depth_view and not s.busy:
            self.shown = None
            ground, full = self.depth_view
            share = min(1.0, self.reveal) if Gtk.Settings.get_default().get_property('gtk-enable-animations') else 1.0
            view = ground.copy()
            wide = int(full.get_width()*(1-(1-share)**2))
            if wide:
                full.copy_area(0, 0, wide, full.get_height(), view, 0, 0)
            self.image.set_from_pixbuf(view)
            return
        lines, running = self.program.lines, s.state in ('RUN', 'OPERATOR', 'DRAIN', 'RAISE', 'PARKED', 'RETURN')
        index = min(s.track.index, s.confirmed) if running else self.drawn
        if index < self.drawn:
            self.drawn = 0
            self.repaint()
        if index > self.drawn:
            Simulator.over(self.plate, self.scene.done(self.colours, lines[self.drawn:index], self.scale, self.colour))
            self.drawn = index
        moving = Gtk.Settings.get_default().get_property('gtk-enable-animations')
        current = lines[index] if running and index < len(lines) else None
        following = lines[index+1:max(s.confirmed, index+4)] if s.state == 'RUN' else ()
        x, y, z = self.place()
        c = self.scene
        inside = min(max(x, c.x0-3), c.x0+c.w+3), min(max(y, c.y0-3), c.y0+c.h), min(z, 10)
        turn = self.turn if moving and s.spinning else .25
        scene = (self.plate, inside, s.spinning, turn, index, s.confirmed, s.state)
        if scene == self.shown:     # Nothing moved: no new picture.
            return
        self.shown = scene
        view = self.plate.copy()
        Simulator.over(view, c.tool(self.colours, inside, s.spinning, turn, current, following, self.scale, self.colour))
        self.image.set_from_pixbuf(view)

    def show_state(self):
        s = self.cnc_do
        text = tr(TASKS[s.task]) if s.state in ('TASK', 'STARTING') and s.task else tr(self.states.get(s.state, 'CNC verrouillée'))
        tint = {'FAULT': 'bad', 'LOCKED': 'bad', 'STOPPED': 'warn', 'PARKED': 'ok', 'DONE': 'ok'}.get(s.state, '')
        if s.state == 'FAULT':
            text = tr(FAULTS[s.fault.kind][0])
        self.state.set_text(text)
        self.tone(self.state, tint)
        for k, name in enumerate('XYZ'):
            self.figures[k].set_text(f'{name} {s.position[k]:.3f}' if s.position else f'{name} –')
            sure = s.zeroed[name] and s.state != 'FAULT'
            self.marks[k].set_text(tr('✓ zéro fait') if sure else tr('○ zéro à faire'))
            self.tone(self.marks[k], 'ok' if sure else 'warn')
        contact = tr('sonde en contact') if s.contact else ''
        detail = self.said or (tr(s.notice) if s.notice and not s.busy else '') or contact
        if s.state == 'FAULT':      # Nothing is certain any more, the spindle included.
            detail = tr('Position et broche inconnues')
        self.detail.set_text(detail or ' ')
        good = s.notice in ('Palpage accepté', 'Relevé toujours valable', 'Zéro enregistré', 'Broche en marche', 'Broche arrêtée',
                            'Au-dessus du zéro, à Z10', 'Zéro Z fait par deux contacts concordants')
        self.tone(self.detail, 'bad' if s.state == 'FAULT' else self.tint if self.said else 'ok' if good else 'warn' if detail else '')
        sentence, title, action = self.advise()
        scanning = s.task == 'SCAN' and s.scan and s.busy
        part = len(s.scan['points'])/len(s.scan['order']) if scanning else self.drawn/len(self.program.lines)
        if scanning:
            sentence = tr('{} points sur {}').format(len(s.scan['points']), len(s.scan['order']))
            if s.scan['again']:
                sentence += ' · '+tr('{} point(s) mesuré(s) de nouveau').format(len(s.scan['again']))
        elif s.state in ('RUN', 'DRAIN', 'RAISE', 'RETURN'):
            left = sum(line.seconds for line in self.program.lines[self.drawn:])
            sentence = tr('reste environ {} min').format(math.ceil(left/60/max(s.factor, .1)))
        self.advice.set_text(sentence or text)
        self.show_works()
        self.next.set_label(title or (tr('En cours…') if self.cnc_do.busy or not text else tr('Terminé') if self.finished and self.following_work() is None else '…'))
        self.next.set_sensitive(bool(action))
        self.gauge.set_fraction(min(1, part))
        idle = s.state in ('READY', 'DONE', 'STOPPED')
        jogging = idle or s.state in ('TASK', 'STARTING') and s.task == 'JOG'
        why = s.blocked if idle else ''
        for way, b in self.pad.items():
            b.set_sensitive(jogging and not (why and (way[0] or way[1])))
        if self.hint_text.get_text() != tr(why):
            self.hint_text.set_text(tr(why))
        self.hint.set_visible(bool(why))
        self.rise.set_visible(not s.spinning)
        for b in (*self.zeros, self.touch, self.probe_z, self.changed, self.scan_new, self.around, self.launch, self.entry,
                  self.home, self.up, self.spin, self.choice, self.free, self.turnover):
            b.set_sensitive(idle)
        self.turnover.set_sensitive(idle and len(self.faces) > 1)
        points = s.scan and s.scan['points']
        self.scan_on.set_sensitive(bool(idle and points and s.scan['status'] not in ('DONE', 'CHECK', 'DRIFT')))
        self.scan_check.set_sensitive(bool(idle and points and s.scan['status'] in ('DONE', 'CHECK')))
        self.halt.set_sensitive(s.busy)
        self.pause.set_label(tr('Play') if s.state in ('PARKED', 'OPERATOR') else tr('Pause'))
        self.pause.set_sensitive(s.state in ('RUN', 'PARKED', 'OPERATOR'))
        self.spin.set_label(tr('Arrêter') if s.spinning else tr('Démarrer'))
        self.spin_label.set_text(tr('Broche : état inconnu') if s.state == 'FAULT' else tr('Broche en marche') if s.spinning else tr('Broche arrêtée'))
        self.tone(self.spin_label, 'bad' if s.state == 'FAULT' else 'warn' if s.spinning else '')
        self.power.set_sensitive(idle and not s.spinning)
        self.slow.set_sensitive(s.state == 'RUN' and s.factor > .5)
        self.normal.set_sensitive(s.state == 'RUN' and s.factor < 1)
        self.rate.set_text(f'{s.factor*100:.0f} %')
        if points:
            low, high = min(points.values()), max(points.values())
            self.map_label.set_text(tr('{} points sur {}').format(len(points), len(s.scan['order']))
                                    + ' · '+tr('plaque de {:.2f} à {:.2f} mm').format(low, high))
        else:
            self.map_label.set_text(tr('Aucun relevé pour ce zéro'))
        self.show_console()

    def show_works(self):
        """Sign and word first, colour second."""
        parts = []
        for number, (name, colour, side) in WORKS.items():
            if side in self.faces and self.files(number):
                done, begun = self.is_done(number), any(k[0] == number for k in self.finished)
                sign = '✓' if done else '◐' if begun else '○'
                parts.append(f'<span foreground="{self.colours[colour if begun else "muted"]}">{sign}\u00a0{GLib.markup_escape_text(tr(name)).replace(chr(32), chr(160))}</span>')
        self.works.set_markup('   '.join(parts))

    def show_console(self):
        last = self.cnc_do.traffic[-1] if self.cnc_do.traffic else None
        if last is self.shown_line or self.book.get_current_page() != 3:
            return
        self.shown_line = last
        self.text.get_buffer().set_text('\n'.join(f'{way} {text}' for _, way, text in list(self.cnc_do.traffic)[-150:]))
        GLib.idle_add(self.bottom)

    def bottom(self):
        if not self.closed:
            a = self.scroll.get_vadjustment()
            a.set_value(a.get_upper())
        return False

    def close_all(self, *_):
        self.closed = True
        self.close_prompt()
        GLib.source_remove(self.timer)
        if self.work:
            self.work[0].kill()
            self.work[0].wait()
        self.folder.cleanup()

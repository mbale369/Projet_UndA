"""Real CNC window: position and settings, read only. The port lives in reader.py."""
import json
import os
import subprocess
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk
from . import bridge, grbl, ports, reader
from .i18n import tr
from .preferences import current

STATES = {'Idle': 'Au repos', 'Run': 'En mouvement', 'Hold': 'En pause', 'Jog': 'Déplacement manuel', 'Alarm': 'Alarme',
          'Door': 'Porte ouverte', 'Check': 'Mode contrôle', 'Home': 'Prise d’origine', 'Sleep': 'En veille'}
PORTS = {'absent': 'Aucune CNC branchée en USB', 'multiple': 'Plusieurs ports USB : choisir la CNC dans Réglages, Connexion',
         'busy': 'Port utilisé par un autre programme', 'denied': 'Accès au port refusé : voir Réglages, Connexion'}
NAMES = {13: 'Unité des rapports', 20: 'Limites logicielles', 21: 'Butées', 22: 'Prise d’origine', 30: 'Broche au maximum (S)',
         32: 'Mode laser', 100: 'Pas par mm, X', 101: 'Pas par mm, Y', 102: 'Pas par mm, Z', 110: 'Vitesse maximale X',
         111: 'Vitesse maximale Y', 112: 'Vitesse maximale Z', 120: 'Accélération X', 121: 'Accélération Y', 122: 'Accélération Z'}


class Machine(Gtk.Window):
    start = staticmethod(reader.start)

    def __init__(self, app):
        from .app import box, button, label, tone
        super().__init__(title=tr('Vraie CNC · lecture seule')+' · UndA', transient_for=app)
        self.tone, self.process, self.watch, self.offset = tone, None, None, None
        self.buffer, self.settings = b'', {}
        outer = box(gap=10)
        outer.set_border_width(16)
        self.add(outer)
        self.state = label('', 'title')
        outer.add(self.state)
        self.note = label()
        self.note.set_max_width_chars(80)
        outer.add(self.note)
        card = box(gap=8)
        card.get_style_context().add_class('card')
        warning = label(tr('Ouvrir le port peut redémarrer la CNC et effacer sa position. Il faudra alors refaire le zéro.'), 'warning')
        warning.set_max_width_chars(80)
        card.add(warning)
        self.checks = [Gtk.CheckButton(label=tr(t)) for t in ('Aucune gravure en cours, UGS fermé', 'Broche coupée à son interrupteur')]
        for check in self.checks:
            check.connect('toggled', lambda *_: self.buttons())
            card.add(check)
        row = box(True)
        self.go = button(tr('Lire la CNC'), self.open, 'action')
        self.end = button(tr('Fermer le port'), self.close_port)
        row.add(self.go)
        row.add(self.end)
        card.add(row)
        outer.add(card)
        grid = Gtk.Grid(row_spacing=4, column_spacing=24)
        self.figures = {}
        for line, (key, title) in enumerate((('work', 'Position de travail'), ('machine', 'Position machine'))):
            grid.attach(label(tr(title), 'step'), 0, line, 1, 1)
            for k, axis in enumerate('XYZ'):
                self.figures[key, k] = label(axis+' –', 'figure')
                grid.attach(self.figures[key, k], k+1, line, 1, 1)
        outer.add(grid)
        self.extra = label()
        outer.add(self.extra)
        self.verdict = label('', 'step')
        self.verdict.set_max_width_chars(80)
        outer.add(self.verdict)
        self.rows = Gtk.Grid(row_spacing=3, column_spacing=18)
        scroll = Gtk.ScrolledWindow()
        scroll.set_size_request(620, 230)
        scroll.add(self.rows)
        outer.pack_start(scroll, True, True, 0)
        self.connect('destroy', lambda *_: self.close_port())
        self.say(tr('Port fermé'), tr('UndA pose seulement des questions : position, réglages et version. Aucun mouvement, aucune broche.'))
        self.buttons()
        self.show_all()

    def say(self, title, note='', tint=''):
        self.state.set_text(title)
        self.tone(self.state, tint)
        self.note.set_text(note)

    def buttons(self):
        self.go.set_sensitive(self.process is None and all(c.get_active() for c in self.checks))
        self.end.set_sensitive(self.process is not None)
        for c in self.checks:
            c.set_sensitive(self.process is None)

    def device(self):
        """Path of the port, or None with the reason on screen."""
        if not bridge.closed():
            self.say(tr('UGS est ouvert'), tr('Fermer UGS : un seul programme peut parler à la CNC.'), 'warn')
            return None
        found = ports.inspect(current['port'])
        if found.state != 'ready':
            self.say(tr(PORTS.get(found.state, 'Port non disponible')), tint='warn')
            return None
        return found.path

    def open(self):
        if self.process is not None or not all(c.get_active() for c in self.checks):
            return
        path = self.device()
        if not path:
            return
        self.buffer, self.settings, self.offset = b'', {}, None
        self.clear()
        self.process = self.start(path)
        os.set_blocking(self.process.stdout.fileno(), False)
        self.watch = GLib.io_add_watch(self.process.stdout.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IOCondition.IN | GLib.IOCondition.HUP, self.receive)
        self.say(tr('Ouverture du port…'))
        self.buttons()

    def clear(self):
        for child in self.rows.get_children():
            child.destroy()
        self.verdict.set_text('')
        self.extra.set_text('')
        for (_, k), figure in self.figures.items():
            figure.set_text('XYZ'[k]+' –')

    def receive(self, *_):
        try:
            data = os.read(self.process.stdout.fileno(), 65536)
        except BlockingIOError:
            return True
        *lines, self.buffer = (self.buffer+data).split(b'\n')
        for line in lines:
            self.show_message(json.loads(line))
        if data:
            return True
        self.watch = None
        self.close_port(said=self.state.get_text() != tr('Ouverture du port…'))
        return False

    def show_message(self, m):
        kind = m['kind']
        if kind == 'boot':
            self.note.set_text(tr('La CNC a redémarré à l’ouverture : sa position est perdue. Refaire le zéro avant toute gravure.'))
            self.tone(self.note, 'warn')
        elif kind == 'restart':
            self.note.set_text(tr('La CNC vient de redémarrer pendant la lecture : contrôler l’alimentation et le câble USB.'))
            self.tone(self.note, 'bad')
        elif kind == 'status':
            self.offset = m['offset'] or self.offset
            for k, axis in enumerate('XYZ'):
                self.figures['machine', k].set_text(f'{axis} {m["machine"][k]:.3f}')
                if self.offset:
                    self.figures['work', k].set_text(f'{axis} {m["machine"][k]-self.offset[k]:.3f}')
            self.state.set_text(tr(STATES.get(m['state'], 'État inconnu')))
            self.tone(self.state, {'Idle': 'ok', 'Alarm': 'bad'}.get(m['state'], 'warn'))
            self.extra.set_text(tr('Sonde en contact') if m['contact'] else tr('Sonde ouverte'))
        elif kind == 'settings':
            self.show_settings({int(k): v for k, v in m['values'].items()})
        elif kind == 'alarm':
            self.verdict.set_text(tr('Alarme')+' · '+tr(m['reason']))
        elif kind == 'fault':
            self.say(tr(m['reason']), tr('Port refermé. Aucun ordre n’a été envoyé.'), 'bad')

    def show_settings(self, values):
        from .app import label, tone
        self.settings = values
        wrong = [k for k, v in grbl.PROFILE.items() if values.get(k) != v]
        self.verdict.set_text(tr('{} réglage(s) différent(s) de l’atelier : ne pas graver avant contrôle').format(len(wrong)) if wrong
                              else tr('Les réglages importants sont ceux de l’atelier'))
        self.tone(self.verdict, 'bad' if wrong else 'ok')
        for child in self.rows.get_children():
            child.destroy()
        order = wrong+[k for k in grbl.PROFILE if k not in wrong]+sorted(set(values)-set(grbl.PROFILE))
        for line, key in enumerate(order):
            read = f'{values[key]:g}' if key in values else tr('absent')
            sign = '' if key not in grbl.PROFILE else tr('attendu {}').format(f'{grbl.PROFILE[key]:g}') if key in wrong else '✓'
            for column, text in enumerate((f'${key}', tr(NAMES[key]) if key in NAMES else '', read, sign)):
                cell = label(text)
                if key in wrong:
                    tone(cell, 'bad')
                self.rows.attach(cell, column, line, 1, 1)
        self.rows.show_all()

    def close_port(self, said=False):
        process, self.process = self.process, None
        if process is None:
            return
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = None
        process.stdin.close()
        try:
            process.wait(2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()
        for check in self.checks:       # Asked again before each opening.
            check.set_active(False)
        if not said:
            self.say(tr('Port fermé'), self.note.get_text())
        self.buttons()

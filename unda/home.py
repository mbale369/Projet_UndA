"""Main window of UndA: the control desk on the real CNC.

Independent from the classic version (app.py): own settings, own lock, own folder.
The kits already imported are shared, they are signed and never modified.
"""
from datetime import datetime
from pathlib import Path
import subprocess
import threading
import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from . import __version__, bridge, core, driver, files, grbl, ports, power, preferences as prefs, settings, style
from .app import ICON, App, board_name, button, label, reveal
from .desk import BLANK, COPPER, WORKS, Desk
from .gcode import Program
from .i18n import tr
from .plates import Plates
from .relief import Relief
from .remote import Remote
from .simulator import STATES, steps, words
from .station import grid

FOLDER = core.DATA/'poste'
SETTINGS = {20: 'Limites logicielles', 21: 'Butées', 22: 'Prise d’origine', 13: 'Unité des rapports', 30: 'Broche au maximum (S)', 32: 'Mode laser'}
AXES = {10: 'Pas par mm', 11: 'Vitesse maximale', 12: 'Accélération'}


def setting_name(key):
    return tr(SETTINGS[key]) if key in SETTINGS else tr(AXES[key//10])+' '+'XYZ'[key % 10]


class Skin:
    """Theme of the whole program, without the classic window."""
    def __init__(self):
        self.provider, self.pc = Gtk.CssProvider(), style.PcTheme(Gtk.Settings.get_default())
        self.desktop = style.desktop()
        self.appearance()
        if self.desktop:
            self.desktop.connect('changed', self.changed)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.provider, 800)

    def changed(self, *_):
        if prefs.current['theme'] == 'system':
            self.pc.read()
            self.appearance()
        return False

    def appearance(self):
        light = style.light(self.pc, self.desktop)
        self.pc.apply(light)
        self.tokens = style.tokens(light)
        self.provider.load_from_data(style.css(light))


class Setup(settings.Preferences):
    """Settings of the desk only. Same helpers as the classic dialog."""
    advice = 'Un seul programme à la fois peut parler à la CNC : fermer UGS avant de connecter.'

    def __init__(self, app):
        Gtk.Dialog.__init__(self, title=tr('Réglages')+' · '+tr('Poste CNC'), transient_for=app, modal=True)
        self.app = app
        self.set_default_size(620, 440)
        self.add_button(tr('Réinitialiser'), 1)
        self.add_button(tr('Annuler'), Gtk.ResponseType.CANCEL)
        self.add_button(tr('Enregistrer'), Gtk.ResponseType.OK).set_name('action')
        self.set_default_response(Gtk.ResponseType.OK)
        self.book = Gtk.Notebook()
        area = self.get_content_area()
        area.set_border_width(10)
        area.set_spacing(10)
        area.pack_start(self.book, True, True, 0)

        self.page('Interface')
        self.theme = self.choices('Apparence', settings.THEMES, 'Aperçu immédiat. Annuler rétablit le thème précédent.')
        self.lang = self.choices('Langue', [('system', tr('Système')), ('fr', 'Français'), ('en', 'English')],
                                 tr('La langue change à la prochaine ouverture d’UndA.'))
        about = label('UndA '+__version__)
        about.set_selectable(True)
        self.field('Version', about)

        self.page('Commandes')
        self.step = self.choices('Pas au démarrage', [('0.01', '0,01'), ('0.1', '0,1'), ('1.0', '1'), ('10.0', '10 mm'), ('other', tr('Autre'))],
                                 'Longueur d’un déplacement quand UndA s’ouvre.')
        self.power = Gtk.SpinButton.new_with_range(1, 1000, 10)
        self.field('Consigne de broche S', self.power, 'Pour le bouton Démarrer. Les parcours gardent la consigne écrite dans leur fichier.')
        self.keys = self.toggle('Flèches du clavier', 'Déplacer X et Y avec les flèches dès l’ouverture. Désactivé, un appui par erreur ne bouge rien.')

        self.page('Connexion')
        self.port = Gtk.ComboBoxText()
        self.field('Port série', self.port)
        row = Gtk.Box(spacing=8)
        self.notice = self.help('')
        row.pack_start(self.notice, True, True, 0)
        self.grant = Gtk.Button(label=tr('Autoriser ce port'), valign=Gtk.Align.CENTER)
        self.grant.connect('clicked', self.repair)
        self.grant.set_no_show_all(True)
        refresh = Gtk.Button(label=tr('Actualiser'), valign=Gtk.Align.CENTER)
        refresh.connect('clicked', lambda *_: self.list_ports(self.port.get_active_id()))
        row.add(self.grant)
        row.add(refresh)
        self.wide(row)
        self.profile = Gtk.CheckButton(label=tr('Revenir aux réglages de CNC connus de l’atelier'))
        changed = prefs.current['machine']
        self.profile.set_sensitive(bool(changed))
        self.wide(self.profile)
        self.wide(self.help(tr('Réglages acceptés en plus : {}').format(', '.join(f'${k}={v:g}' for k, v in changed.items())) if changed
                            else tr('UndA compare la CNC aux réglages de la sauvegarde de l’atelier à chaque connexion.')))
        self.generation = 0
        self.port.connect('changed', self.probe)
        self.connect('destroy', self.invalidate)
        self.fill(prefs.current)
        self.theme.connect('changed', lambda *_: self.preview(self.theme.get_active_id()))
        self.show_all()

    def fill(self, values):
        values = {**prefs.DESK, **values}
        self.theme.set_active_id(values['theme'])
        self.lang.set_active_id(values['language'])
        self.step.set_active_id(values['step'] if values['step'] != 'hold' else '1.0')
        self.power.set_value(values['spindle'])
        self.keys.set_active(values['keyboard'])
        self.list_ports(values['port'])

    def edit(self):
        theme = prefs.current['theme']
        try:
            while True:
                answer = self.run()
                if answer == 1:
                    self.fill(prefs.DEFAULTS)
                    continue
                if answer != Gtk.ResponseType.OK:
                    return False
                try:
                    prefs.persist({**prefs.current, 'theme': self.theme.get_active_id(), 'language': self.lang.get_active_id(),
                                   'step': self.step.get_active_id(), 'spindle': self.power.get_value_as_int(),
                                   'keyboard': self.keys.get_active(), 'port': self.port.get_active_id(),
                                   'machine': {} if self.profile.get_active() else prefs.current['machine']})
                    theme = prefs.current['theme']
                    return True
                except (OSError, ValueError):
                    self.notice.set_text(tr('Enregistrement impossible'))
        finally:
            self.preview(theme)
            self.destroy()


class Home(Desk):
    virtual = False
    states = {**STATES, 'OFF': 'CNC non connectée', 'CONNECTING': 'Connexion à la CNC', 'RUN': 'Usinage en cours'}
    again = 'Reconnecter la CNC'
    launch_engine = staticmethod(driver.start)      # Replaced by the tests.
    question = App.question

    def __init__(self, paths=()):
        self.built, self.agreed = False, set()
        self.plates = Plates(FOLDER)
        self.boards, self.title_of_kit, self.importing = {}, '', False
        self.practice = None
        self.kept = None                # Latest height map written on the disk.
        self.awake = None               # Keeps the PC from sleeping while connected.
        self.journal = None
        self.guard, self.low = power.LowBattery(), False
        super().__init__(Skin())
        self.built = True
        self.set_title('UndA')
        self.set_icon_from_file(str(ICON))
        self.other.set_value(prefs.current['other'])
        self.other.connect('value-changed', self.keep_step)
        self.size.set_active_id(prefs.current['step'])
        self.power.set_value(prefs.current['spindle'])
        self.keyboard.set_active(prefs.current['keyboard'])
        self.connect('delete-event', self.leaving)
        self.connect('destroy', lambda *_: Gtk.main_quit())
        self.slow_timer = GLib.timeout_add_seconds(5, self.watch_power)
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect('drag-data-received', self.dropped)
        self.fill_menu()
        if paths:
            self.open(paths)
        else:
            self.reopen()

    # Services expected by the settings dialog.
    def appearance(self):
        self.app.appearance()

    # Building.
    def head(self, top):
        self.kit_button = Gtk.MenuButton(label=tr('Ouvrir'))
        self.kit_button.set_name('secondary')
        self.kit_menu = Gtk.Menu()
        self.kit_button.set_popup(self.kit_menu)
        self.gear = button(tr('Réglages'), self.configure)
        more = Gtk.MenuButton(label=tr('Plus'))
        menu = Gtk.Menu()
        for text, action in (('S’entraîner sans machine', self.train), ('Relevés et journaux', lambda: reveal(FOLDER)),
                             ('Ouvrir UndA classique', self.classic)):
            item = Gtk.MenuItem(label=tr(text))
            item.connect('activate', lambda _, run=action: run())
            menu.append(item)
        menu.show_all()
        more.set_popup(menu)
        self.link_button = button('', self.plug)
        for widget in (self.kit_button, self.link_button, self.gear, more):
            top.add(widget)

    def line(self, outer):
        self.link_note = label('', 'warning')
        self.link_note.set_max_width_chars(60)
        outer.add(self.link_note)

    # Kit.
    def fill_menu(self):
        for child in self.kit_menu.get_children():
            child.destroy()
        for board, faces in self.boards.items():
            for face in faces:
                here = (board, face) == (self.board, self.face)
                item = Gtk.MenuItem(label=('✓ ' if here else '    ')+board_name(board)+' · '+tr('Face')+' '+face.upper())
                item.connect('activate', lambda _, b=board, f=face: self.pick(b, f))
                self.kit_menu.append(item)
        if self.boards:
            item = Gtk.MenuItem(label=tr('Nouvelle plaque : même carte, tout à refaire'))
            item.connect('activate', lambda *_: self.new_plate())
            self.kit_menu.append(item)
            self.kit_menu.append(Gtk.SeparatorMenuItem())
        for text, folder in (('Ouvrir un fichier ou un ZIP…  (Ctrl+O)', False), ('Ouvrir un dossier…', True)):
            item = Gtk.MenuItem(label=tr(text))
            item.connect('activate', lambda _, f=folder: self.choose(f))
            self.kit_menu.append(item)
        if prefs.current['recent']:
            self.kit_menu.append(Gtk.SeparatorMenuItem())
            title = Gtk.MenuItem(label=tr('Récents'), sensitive=False)
            self.kit_menu.append(title)
        for path in map(Path, prefs.current['recent']):
            item = Gtk.MenuItem(label=path.name)
            item.get_child().set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            item.get_child().set_max_width_chars(48)
            item.set_tooltip_text(str(path))
            item.connect('activate', lambda _, p=path: self.open([p]))
            self.kit_menu.append(item)
        self.kit_menu.show_all()
        self.kit_button.set_label(board_name(self.board)+' · '+tr('Face')+' '+self.face.upper() if self.board else
                                  self.title_of_kit if self.items else tr('Ouvrir'))
        name = self.kit_button.get_child()
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        name.set_max_width_chars(26)
        self.kit_button.set_tooltip_text(self.title_of_kit)

    def reopen(self):
        """Last kit, already verified when it was imported and verified again here."""
        source = core.DATA/'kits'/prefs.current['kit']/'source.zip'
        if prefs.current['kit'] and source.is_file():
            self.open([source], (prefs.current['board'], prefs.current['face']))
        elif prefs.current['files']:
            self.open(list(map(Path, prefs.current['files'])))

    def choose(self, folder=False):
        dialog = Gtk.FileChooserNative.new(tr('Ouvrir un dossier de G-code') if folder else tr('Ouvrir un kit, un ZIP ou des fichiers G-code'), self,
                                           Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN, tr('Ouvrir'), tr('Annuler'))
        dialog.set_select_multiple(not folder)
        if Path(prefs.current['folder'] or '/nowhere').is_dir():
            dialog.set_current_folder(prefs.current['folder'])
        if not folder:
            for name, endings in (('Kits et G-code', ('.zip', *files.ENDINGS)), ('Tous les fichiers', ())):
                kind = Gtk.FileFilter()
                kind.set_name(tr(name))
                for end in endings:
                    kind.add_pattern('*'+''.join(f'[{c}{c.upper()}]' if c.isalpha() else c for c in end))
                if not endings:
                    kind.add_pattern('*')
                dialog.add_filter(kind)
        chosen = [Path(p) for p in dialog.get_filenames()] if dialog.run() == Gtk.ResponseType.ACCEPT else []
        dialog.destroy()
        if chosen:
            self.open(chosen)

    def key(self, widget, event):
        if event.state & Gdk.ModifierType.CONTROL_MASK and Gdk.keyval_name(event.keyval) in ('o', 'O'):
            if self.kit_button.get_sensitive():
                self.choose()
            return True
        return super().key(widget, event)

    def dropped(self, _, context, x, y, data, info, when):
        uris = data.get_uris()
        paths = [Path(p) for p in (Gio.File.new_for_uri(u).get_path() for u in uris) if p]
        if paths:
            self.open(paths)

    def open(self, paths, wanted=None):
        """A known kit keeps its whole guide. Anything else becomes a list of checked files."""
        if self.importing or self.cnc_do.busy:
            return
        spindle = prefs.current['spindle']
        self.importing = True
        self.say(tr('Import et vérification…'))
        def work():
            found, items, reason = None, [], ''
            if len(paths) == 1 and paths[0].suffix.lower() == '.zip':
                try:
                    found = core.load(paths[0])
                    if not core.trusted(found[0]):
                        found = None
                except (ValueError, OSError) as exc:
                    # A known kit that fails its checks is refused, never opened as plain files.
                    if wanted or paths[0].is_file() and core.trusted(core.digest(paths[0])):
                        GLib.idle_add(done, None, [], str(exc))
                        return
            if not found:
                try:
                    items = files.gather(paths, self.folder.name, spindle, lambda: self.closed)
                except ValueError as exc:
                    reason = str(exc)
                except OSError:
                    reason = 'Fichier illisible ou espace disque insuffisant'
            GLib.idle_add(done, found, items, reason)
        def done(found, items, reason):
            self.importing = False
            if self.closed:
                return False
            if reason:
                self.say(tr('Action refusée · ')+words(reason), 'bad')
                return False
            if not wanted:
                self.record(paths, bool(found))
            if not found:
                self.take(items, paths)
                return False
            self.items = []
            self.pin, self.title_of_kit, self.boards = found
            board, face = wanted if wanted and wanted[1] in self.boards.get(wanted[0], ()) else (next(iter(self.boards)), None)
            self.pick(board, face or next(iter(self.boards[board])), True)
            return False
        threading.Thread(target=work, daemon=True).start()

    def record(self, paths, kit):
        """Recent files and last folder. Never a reason to refuse a file."""
        fresh = [str(p) for p in paths][:20]
        recent = (fresh+[p for p in prefs.current['recent'] if p not in fresh])[:8]
        try:
            prefs.persist({**prefs.current, 'recent': recent, 'folder': str(paths[0].parent), 'files': [] if kit else fresh})
        except (OSError, ValueError):
            pass

    def take(self, items, paths):
        """Files without a kit. The zeros stay from one file to the next, not from a kit."""
        if self.boards and self.cnc_do.position:
            self.cnc_do.forget('XYZ')
        self.items, self.paths, self.boards = items, [i.path for i in items], {}
        self.pin, self.board, self.face, self.faces = '', '', 'a', {}
        self.title_of_kit = paths[0].name if len(paths) == 1 else tr('{} fichiers').format(len(paths))
        self.finished, self.cut, self.tool_used, self.agreed = {}, set(), False, set()
        self.new_map()
        good = [str(k) for k, i in enumerate(items) if not i.error]
        self.fill(good[0] if good else '0')
        self.load()
        self.book.set_current_page(2)
        if good:
            text = tr('{} fichier(s) prêt(s)').format(len(good))
            if len(good) < len(items):
                text += ' · '+tr('{} refusé(s), raison dans la liste').format(len(items)-len(good))
            if paths[0].suffix.lower() == '.zip':
                text += ' · '+tr('ZIP sans kit reconnu : ni palpage, ni formule adaptative')
            self.say(text, 'ok' if len(good) == len(items) else 'warn')
        self.remember()

    def start(self):
        """Files of unknown origin: size, depth and changes are agreed once before the real machine."""
        key = self.choice.get_active_id()
        if self.items and self.ready and key not in self.agreed:
            item = self.items[int(key)]
            text = '\n'.join([item.detail, '', *('• '+words(n) for n in item.notes),
                              tr('Comparer ces dimensions et cette profondeur à votre plaque. Ce fichier est usiné tel quel, sans suivre le relief.')])
            if not self.question(tr('Lancer « {} » ?').format(item.title), text, tr('Lancer'))[0]:
                return
            self.agreed.add(key)
        super().start()

    def pick(self, board, face, fresh=False):
        """Another board or side: every origin must be made again."""
        if self.cnc_do.busy:
            self.say(tr('Attendre la fin du mouvement avant de changer de carte'), 'warn')
            return
        if not fresh and board == self.board:
            if face != self.face:
                self.flip()
                self.remember()
            return
        self.board, self.face = board, face
        self.faces = {k: v[1] for k, v in self.boards[board].items()}
        self.paths = steps(core.DATA/'kits'/self.pin, board)
        self.finished, self.tool_used = self.restored(), False
        self.new_map()
        if self.cnc_do.position:
            self.cnc_do.forget('XYZ')
        self.fill()
        self.load()
        self.say(self.title_of_kit)
        self.remember()

    def keep_step(self, *_):
        try:
            prefs.persist({**prefs.current, 'other': round(self.other.get_value(), 2)})
        except (OSError, ValueError):
            pass

    # Plates and archives.
    def confirm(self, title, text, yes):
        return self.question(title, text, yes)[0]

    def info(self, work):
        plate = self.plates.plate(self.pin, self.board)['number'] if self.board else 1
        return dict(board=board_name(self.board) if self.board else self.title_of_kit, plate=plate, face=self.face if self.board else '',
                    work=WORKS[work][0] if work in WORKS else work, pin=self.pin)

    def restored(self):
        """Finished work of the plate still on the machine, after UndA was closed."""
        found = {}
        for name, record in self.plates.plate(self.pin, self.board)['done'].items():
            number, _, key = name.partition('/')
            if number not in WORKS or key != 'corrected' and not (key.isdigit() and int(key) < len(self.paths)):
                continue
            try:
                program = Program.load(record['file'] if key == 'corrected' else self.paths[int(key)])
                found[number, key] = program, len(program.lines), True
            except (OSError, ValueError, KeyError):
                found[number, key] = Program(BLANK), 0, True
        return found

    def keep_work(self, complete):
        """End of a file: written in the history, then archived so that it cannot be started again by mistake."""
        path, key, cut = self.selected(), self.choice.get_active_id(), self.drawn
        number = self.work_of(path)
        copper = path is not None and path == self.corrected
        super().keep_work(complete)
        if not cut or path is None or not (number or self.items):
            return
        result = 'terminé' if complete else 'arrêté'
        work = number or self.items[int(key)].title
        try:
            self.plates.write(path.name, result, self.info(work))
            if copper and complete:
                target = self.plates.close(result)
                self.plates.finish(self.pin, self.board, number+'/corrected', target/'gravure-corrigee.gcode' if target else '')
            elif complete:
                self.plates.keep(path, self.info(work), result)
                if number:
                    self.plates.finish(self.pin, self.board, f'{number}/{key}')
        except (OSError, ValueError):
            self.say(tr('Archivage impossible : contrôler l’espace disque. Noter cette opération comme faite.'), 'bad')
            return
        if complete:
            if copper:
                self.corrected = self.depth_view = None
                following = self.following_work()
                files = self.files(following) if following and following not in COPPER else []
                self.fill(files[0] if files else '0')
            self.say(tr('Terminé et archivé : {}').format(tr(WORKS[number][0]) if number else work), 'ok')

    def new_plate(self):
        if self.cnc_do.busy or not self.board or not self.question(
                tr('Commencer une nouvelle plaque ?'),
                tr('Toutes les étapes de {} repassent à faire et les zéros sont à refaire. Les fichiers déjà gravés restent dans les archives.').format(board_name(self.board)),
                tr('Nouvelle plaque'))[0]:
            return
        try:
            self.plates.new(self.pin, self.board)
        except (OSError, ValueError):
            self.say(tr('Enregistrement impossible'), 'bad')
            return
        self.pick(self.board, 'a' if 'a' in self.boards[self.board] else next(iter(self.boards[self.board])), True)
        self.say(tr('Plaque n° {} : tout est à faire').format(self.plates.plate(self.pin, self.board)['number']), 'ok')

    def all_done(self):
        return tr('Cette plaque est finie et archivée.'), tr('Nouvelle plaque'), self.new_plate

    def new_map(self):
        self.settings = self.faces.get(self.face)
        self.relief = Relief(grid(self.settings)) if self.settings else None
        self.corrected = self.depth_view = self.drawn_map = None
        self.free.set_active(False)

    def flip(self):
        super().flip()
        self.remember()

    def remember(self):
        self.fill_menu()
        try:
            prefs.persist({**prefs.current, 'kit': self.pin, 'board': self.board, 'face': self.face})
        except (OSError, ValueError):
            pass

    # Connection.
    def machine(self):
        self.cnc, self.cnc_do = None, Remote()
        self.cnc_do.refused = lambda text: self.say(tr(text), 'warn')
        self.cnc_do.heard = self.write_journal

    def plug(self):
        if self.cnc_do.process is None:
            self.restart()
        elif not self.cnc_do.busy:
            self.unplug()

    def unplug(self):
        self.cnc_do.close()
        self.rest()
        self.machine()
        self.was = ''
        self.say('')

    def restart(self):
        """First call: nothing is opened. Later: connect, or connect again after a fault."""
        if not self.built:
            super().restart()
            return
        old = self.cnc_do.close()
        if old:                     # It may still be parking: the port stays busy until it leaves.
            try:
                old.wait(3)
            except subprocess.TimeoutExpired:
                self.say(tr('Le moteur termine son arrêt. Réessayer dans quelques secondes.'), 'warn')
                return
        path = self.device()
        if not path or not self.question(
                tr('Connecter la vraie CNC ?'),
                tr('Aucune gravure en cours, UGS fermé, broche coupée à son interrupteur, arrêt d’urgence à portée de main.')+'\n\n'
                + tr('La CNC peut redémarrer à l’ouverture du port : les zéros X, Y et Z seront à refaire.'), tr('Connecter'))[0]:
            return
        self.unplug()
        self.new_map()
        self.fill()
        self.load()
        self.tool_used = False
        self.open_journal()
        self.stay_awake()
        self.cnc_do.connect(self.launch_engine(path, self.expected() if prefs.current['machine'] else {}))
        self.path = path

    def expected(self):
        return {**grbl.PROFILE, **{int(k): v for k, v in prefs.current['machine'].items()}}

    def device(self):
        """Path of the port, or None with the reason on screen."""
        if not bridge.closed():
            self.say(tr('Fermer UGS : un seul programme peut parler à la CNC.'), 'warn')
            return None
        try:
            found = ports.inspect(prefs.current['port'])
        except ValueError:
            found = ports.Device('', 'invalid')
        if found.state == 'denied':
            settings.request(self, found, lambda text: self.say(text))
        elif found.state != 'ready':
            self.say(settings.summary(found), 'warn')
        return found.path if found.state == 'ready' else None

    def ask(self, action, *args, **options):
        """Orders of the desk, or the yes or no question of the settings helpers."""
        if isinstance(action, str):
            return self.question('UndA', action, tr('Confirmer'))[0]
        return super().ask(action, *args, **options)

    def differences(self):
        """Settings read which are not those of the workshop."""
        found = self.cnc_do.differences
        text = '\n'.join(f'${k} · {setting_name(k)} : '+tr('attendu {}, lu {}').format(f'{a:g}', '–' if b is None else f'{b:g}')
                         for k, (a, b) in sorted(found.items()))
        allowed = bool(found) and all(str(k) in prefs.ADOPTED and b is not None for k, (_, b) in found.items())
        if not allowed:
            text += '\n\n'+tr('Les fichiers des kits dépendent de ces réglages : UndA ne peut pas les accepter. Les corriger sur la CNC.')
        else:
            text += '\n\n'+tr('Accepter seulement si vous avez changé ces réglages vous-même. De mauvais pas par mm faussent toutes les dimensions.')
        if self.question(tr('Réglages de CNC différents'), text, tr('Accepter ces réglages') if allowed else None)[0] and allowed:
            try:
                prefs.persist({**prefs.current, 'machine': {**prefs.current['machine'], **{str(k): b for k, (_, b) in found.items()}}})
            except (OSError, ValueError):
                self.say(tr('Enregistrement impossible'), 'bad')
                return
            self.restart()

    def stay_awake(self):
        """A sleeping PC would leave the tool still in the copper with the spindle on."""
        try:
            self.awake = subprocess.Popen(['systemd-inhibit', '--what=idle:sleep:handle-lid-switch', '--who=UndA', '--why=CNC', 'cat'],
                                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.awake = None

    def rest(self):
        if self.awake:
            self.awake.stdin.close()
            self.awake = None
        if self.journal:
            self.journal.close()
            self.journal = None

    # Records.
    def stamp(self, kind, end):
        folder = FOLDER/kind
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        name = f'{datetime.now():%Y%m%d-%H%M%S}-{board_name(self.board or "sans-kit").replace(" ", "-")}-{self.face}'
        return folder/(name+end)

    def open_journal(self):
        try:
            self.journal = self.stamp('journaux', '.log').open('a', encoding='utf-8')
        except OSError:
            self.say(tr('Journal impossible à écrire. Les commandes restent disponibles.'), 'warn')

    def write_journal(self, lines):
        """In the window, never in the engine: a slow disk must not delay the CNC."""
        if self.journal:
            try:
                self.journal.writelines(f'{when:.2f} {way} {text}\n' for when, way, text in lines)
                self.journal.flush()
            except OSError:
                self.journal = None

    def keep_map(self):
        scan = self.cnc_do.scan
        if scan and scan['points']:
            try:
                core.save(self.stamp('releves', '.json'), dict(pin=self.pin, board=self.board, face=self.face, status=scan['status'],
                          points=[[*n, z] for n, z in scan['points'].items()], doubtful=[list(n) for n in scan['doubtful']]))
            except (OSError, ValueError):
                self.say(tr('Relevé non enregistré : contrôler l’espace disque. Il reste utilisable dans cette fenêtre.'), 'warn')

    def poll_correction(self):
        before = self.corrected
        super().poll_correction()
        if self.corrected and self.corrected != before:
            try:
                scan = self.cnc_do.scan
                self.plates.open(self.corrected.read_bytes(), dict(points=[[*n, z] for n, z in scan['points'].items()]), self.info(self.work_of(self.corrected)))
            except (OSError, ValueError):
                self.say(tr('Copie du fichier corrigé impossible : contrôler l’espace disque.'), 'warn')

    # Clock.
    def advance(self, real):
        s = self.cnc_do
        s.poll()
        # The clip came back: the confirmation given before a cut is over.
        if self.free.get_active() and (s.contact or s.busy and s.task in ('PROBE_Z', 'SCAN', 'CHECK')):
            self.free.set_active(False)
            if s.state == 'RUN':
                self.say(tr('Sonde en contact pendant l’usinage : la pince est peut-être restée sur la fraise. Appuyer sur Pause.'), 'bad')

    def follow_state(self):
        super().follow_state()
        s = self.cnc_do
        # At rest for any reason, a stop or a fault included: what was measured is kept.
        if s.scan and not s.busy:
            seen = s.scan_id, len(s.scan['points']), s.scan['status']
            if seen != self.kept:
                self.kept = seen
                self.keep_map()

    def watch_power(self):
        if self.closed:
            return False
        self.low = self.guard.update(power.inspect())
        if self.low and self.cnc_do.state == 'RUN':
            self.cnc_do.pause()
            self.say(tr('PC sur batterie : pause demandée. Brancher le secteur avant Play.'), 'warn')
        return True

    # Guide.
    def clip_step(self):
        return tr('En attente du contact…'), None

    def advise(self):
        s = self.cnc_do
        if s.state == 'OFF':
            if self.importing:
                return tr('Import et vérification…'), '…', None
            if not self.pin and not self.items:
                return tr('Ouvrir un kit, un dossier ou des fichiers G-code.'), tr('Ouvrir'), self.choose
            return tr('Brancher la CNC en USB et l’alimenter. Garder la broche coupée à son interrupteur.'), tr('Connecter la CNC'), self.restart
        if s.state == 'FAULT' and s.fault.kind == 'SETTINGS' and s.differences:
            return tr('Ce ne sont pas les réglages connus de l’atelier. Rien n’a été envoyé.'), tr('Voir les différences'), self.differences
        return super().advise()

    def show_state(self):
        super().show_state()
        s = self.cnc_do
        off = s.state == 'OFF'
        idle = off or s.state in ('READY', 'DONE', 'STOPPED', 'FAULT')
        self.choice.set_sensitive(idle)
        self.kit_button.set_sensitive(idle and not self.importing)
        self.gear.set_sensitive(idle)
        self.link_button.set_label(tr('Connecter la CNC') if s.process is None else tr('Déconnecter'))
        self.link_button.set_sensitive(not s.busy and not self.importing)
        if self.board and not off and s.state in ('READY', 'DONE', 'STOPPED'):
            self.link_note.set_tooltip_text(tr('Plaque n° {}').format(self.plates.plate(self.pin, self.board)['number']))
        if off:
            note = tr('Aucun port ouvert. Rien ne peut bouger.')
        elif s.state == 'FAULT':
            note = tr('Arrêt de broche envoyé. Vérifier de vos yeux qu’elle ne tourne plus.') if s.quenched else tr('Vérifier la machine avant toute action.')
        elif s.state == 'CONNECTING':
            note = tr('Lecture des réglages. Aucun mouvement.')
        else:
            note = tr('Vraie CNC')+f' · {self.path} · GRBL {s.version} · '+tr('rester à côté, arrêt d’urgence à portée de main')
        self.link_note.set_text(note)

    # Other windows.
    def configure(self):
        if Setup(self).edit():
            self.power.set_value(prefs.current['spindle'])
            self.keyboard.set_active(prefs.current['keyboard'])
            self.size.set_active_id(prefs.current['step'])
            self.say(tr('Réglages enregistrés'), 'ok')

    def train(self):
        """Virtual CNC, in its own window: nothing goes to the real one."""
        if self.practice and not self.practice.closed:
            self.practice.present()
            return
        self.practice = Desk(self.app, self.pin, self.board, self.face, self.faces, self.items)
        self.practice.set_title(tr('Entraînement sans machine')+' · UndA')

    def classic(self):
        subprocess.Popen([str(core.ROOT/'UndA'), '--classique'], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def leaving(self, *_):
        if self.cnc_do.busy or self.cnc_do.spinning and self.cnc_do.state != 'FAULT':
            self.say(tr('Arrêter la CNC et la broche avant de fermer UndA'), 'warn')
            return True
        return False

    def close_all(self, *_):
        GLib.source_remove(self.slow_timer)
        self.cnc_do.close()
        self.rest()
        if self.practice and not self.practice.closed:
            self.practice.destroy()
        super().close_all()

"""Modal GTK preferences and non-blocking Linux permission request."""
import threading
from pathlib import Path
from gi.repository import Gtk,GLib,GdkPixbuf
from . import __version__, preferences as prefs, ports
from .core import ROOT
from .i18n import tr

STATES={'absent':'Aucun adaptateur USB série détecté','multiple':'Plusieurs ports · choisir dans Réglages',
        'busy':'Port occupé · vérifier UGS','denied':'Permission refusée','ready':'Accès disponible',
        'invalid':'Périphérique non reconnu','unknown':'Occupation inconnue'}


def summary(device):
    return (device.path+' · ' if device.path else '')+tr(STATES[device.state])


def request(app,device,done):
    if not app.ask(tr('Autoriser ce compte à utiliser {} pour ce branchement ? Linux demandera une authentification.').format(device.path)):
        return
    def work():
        try:
            after=ports.grant(device)
            text=summary(after)
        except ValueError:
            text=tr('Le port a changé. Actualiser.')
        except Exception:
            text=tr('Accès non accordé. Relancer UndA depuis le menu du bureau ou utiliser le guide.')
        GLib.idle_add(done,text)
    threading.Thread(target=work,daemon=True).start()


THEMES=[('system','Système'),('light','Clair'),('dark','Sombre')]


class Preferences(Gtk.Dialog):
    """Three short pages. Each setting says what it changes, in one line."""
    advice='UndA ne connecte pas la machine. Vérifier le port dans UGS.'

    def __init__(self,app):
        super().__init__(title=tr('Réglages'),transient_for=app,modal=True)
        self.app=app
        self.set_default_size(620,470)
        self.add_button(tr('Réinitialiser'),1)
        self.add_button(tr('Annuler'),Gtk.ResponseType.CANCEL)
        self.add_button(tr('Enregistrer'),Gtk.ResponseType.OK).set_name('action')
        self.set_default_response(Gtk.ResponseType.OK)
        self.book=Gtk.Notebook()
        area=self.get_content_area()
        area.set_border_width(10)
        area.set_spacing(10)
        area.pack_start(self.book,True,True,0)

        self.page('Interface')
        self.theme=self.choices('Apparence',THEMES,'Aperçu immédiat. Annuler rétablit le thème précédent.')
        detected='English' if prefs.system_language()=='en' else 'Français'
        self.lang=self.choices('Langue',[('system',tr('Système')),('fr','Français'),('en','English')],
                               tr('Langue du système détectée :')+' '+detected)
        self.limit=Gtk.SpinButton.new_with_range(5,100,1)
        self.field('Sessions affichées',self.limit,'Longueur de la liste Sessions. Aucune mesure n’est supprimée.')
        about=Gtk.Box(spacing=12)
        about.add(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ROOT/'unda/icon.svg'),40,40)))
        about.add(Gtk.Label(label='UndA '+__version__,xalign=0,selectable=True))
        self.field('Version',about)

        self.page('Palpage')
        self.controls=self.toggle('Surveillance avec Pause et Play',
            'Activée au départ de chaque ouverture d’UGS. Elle reste désactivable dans la fenêtre de confirmation. '
            'Pause automatique sous 60 % hors secteur.')
        self.timeout=Gtk.SpinButton.new_with_range(30,180,5)
        self.field('Délai de chargement (s)',self.timeout,'Attente maximale pour qu’UGS confirme le fichier. Augmenter sur un PC lent.')

        self.page('Connexion')
        self.port=Gtk.ComboBoxText()
        self.field('Port série',self.port)
        status=Gtk.Box(spacing=8)
        self.notice=self.help('')
        status.pack_start(self.notice,True,True,0)
        refresh=Gtk.Button(label=tr('Actualiser'),valign=Gtk.Align.CENTER)
        refresh.connect('clicked',lambda *_:self.list_ports(self.port.get_active_id()))
        self.grant=Gtk.Button(label=tr('Autoriser ce port'),valign=Gtk.Align.CENTER)
        self.grant.connect('clicked',self.repair)
        self.grant.set_no_show_all(True)
        status.add(self.grant)
        status.add(refresh)
        self.wide(status)
        self.prompt=self.toggle('Proposer l’autorisation du port',
            'Demande avant l’ouverture d’UGS si Linux refuse l’accès au port.')
        self.binary=Gtk.Entry()
        # GTK 3 dims native placeholders independently of the active palette.
        # Keep the hint out of the value and the entry's keyboard/pointer path.
        field=Gtk.Overlay()
        field.add(self.binary)
        self.hint=Gtk.Label(label=tr('Automatique'),halign=Gtk.Align.START,valign=Gtk.Align.CENTER)
        self.hint.set_margin_start(12)
        self.hint.set_no_show_all(True)
        field.add_overlay(self.hint)
        field.set_overlay_pass_through(self.hint,True)
        self.binary.get_accessible().set_name(tr('Lanceur UGS'))
        self.binary.get_accessible().set_description(tr('Automatique'))
        def update_hint(*_):
            self.hint.set_visible(not self.binary.get_text() and not self.binary.is_focus())
        self.binary.connect('changed',update_hint)
        self.binary.connect('notify::is-focus',update_hint)
        update_hint()
        row=Gtk.Box(spacing=6)
        row.pack_start(field,True,True,0)
        pick=Gtk.Button(label=tr('Parcourir'))
        pick.connect('clicked',self.browse)
        row.add(pick)
        self.field('Lanceur UGS',row,'Laisser vide pour la détection automatique d’UGS 2.1.27.')

        self.generation=0
        self.port.connect('changed',self.probe)
        self.connect('destroy',self.invalidate)
        self.fill(prefs.current)
        self.theme.connect('changed',lambda *_:self.preview(self.theme.get_active_id()))
        self.show_all()

    def preview(self,theme):
        prefs.current['theme']=theme
        self.app.appearance()

    def invalidate(self,*_):
        self.generation+=1

    def page(self,title):
        self.grid=Gtk.Grid(column_spacing=18,row_spacing=6)
        self.grid.set_border_width(16)
        self.book.append_page(self.grid,Gtk.Label(label=tr(title)))
        self.index=0

    def help(self,text):
        note=Gtk.Label(label=text,xalign=0)
        note.set_name('fine')
        note.set_line_wrap(True)
        note.set_max_width_chars(58)
        return note

    def wide(self,widget):
        widget.set_margin_bottom(12)
        self.grid.attach(widget,0,self.index,2,1)
        self.index+=1

    def field(self,title,widget,note=''):
        name=Gtk.Label(label=tr(title),xalign=0)
        name.set_name('step')
        self.grid.attach(name,0,self.index,1,1)
        widget.set_hexpand(True)
        self.grid.attach(widget,1,self.index,1,1)
        self.index+=1
        if note:self.wide(self.help(tr(note)))

    def choices(self,title,values,note):
        from .app import Segments
        picker=Segments()
        for key,name in values:picker.append(key,tr(name))
        self.field(title,picker,note)
        return picker

    def toggle(self,title,note):
        switch=Gtk.Switch(halign=Gtk.Align.END)
        switch.get_accessible().set_name(tr(title))
        self.field(title,switch,note)
        return switch

    def list_ports(self,selected):
        self.port.remove_all()
        self.port.append('auto',tr('Détection automatique'))
        for p in sorted(set(ports.devices()+[selected])-{'auto'}):
            self.port.append(p,p)
        self.port.set_active_id(selected)

    def fill(self,values):
        self.theme.set_active_id(values['theme'])
        self.lang.set_active_id(values['language'])
        self.limit.set_value(values['history'])
        self.timeout.set_value(values['timeout'])
        self.binary.set_text(values['ugs'])
        self.prompt.set_active(values['prompt'])
        self.controls.set_active(values['controls'])
        self.list_ports(values['port'])

    def browse(self,*_):
        picker=Gtk.FileChooserNative.new(tr('Choisir bin/ugsplatform'),self,Gtk.FileChooserAction.OPEN,tr('Ouvrir'),tr('Annuler'))
        if picker.run()==Gtk.ResponseType.ACCEPT:
            self.binary.set_text(picker.get_filename())
        picker.destroy()

    def probe(self,*_):
        self.invalidate()
        token=self.generation
        selected=self.port.get_active_id()
        self.grant.hide()
        if not selected:return
        self.notice.set_text(tr('Vérification du port…'))
        def show(device):
            if token==self.generation:
                self.device=device
                self.grant.set_visible(device.state=='denied')
                self.notice.set_text(summary(device)+'\n'+tr(self.advice))
        def check():
            GLib.idle_add(show,ports.inspect(selected))
        threading.Thread(target=check,daemon=True).start()

    def repair(self,*_):
        token=self.generation
        def done(text):
            if token==self.generation:
                self.notice.set_text(text)
                self.grant.hide()
        request(self.app,self.device,done)

    def edit(self):
        theme=prefs.current['theme']
        try:
            while True:
                answer=self.run()
                if answer==1:
                    self.fill(prefs.DEFAULTS)
                    continue
                if answer!=Gtk.ResponseType.OK:return False
                binary=self.binary.get_text().strip()
                if binary and (not Path(binary).is_file() or Path(binary).name!='ugsplatform'):
                    self.book.set_current_page(2)
                    self.notice.set_text(tr('Vérifier le lanceur UGS'))
                    continue
                try:
                    prefs.persist(dict(theme=self.theme.get_active_id(),language=self.lang.get_active_id(),
                        history=self.limit.get_value_as_int(),timeout=self.timeout.get_value_as_int(),
                        port=self.port.get_active_id(),prompt=self.prompt.get_active(),
                        controls=self.controls.get_active(),ugs=binary))
                    theme=prefs.current['theme']
                    return True
                except (OSError,ValueError):
                    self.book.set_current_page(2)
                    self.notice.set_text(tr('Enregistrement impossible'))
        finally:
            self.preview(theme)
            self.destroy()

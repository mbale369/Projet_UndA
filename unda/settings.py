"""Modal GTK preferences and non-blocking Linux permission request."""
import threading
from pathlib import Path
from gi.repository import Gtk,GLib
from . import __version__, preferences as prefs, ports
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


class Preferences(Gtk.Dialog):
    def __init__(self,app):
        super().__init__(title=tr('Réglages'),transient_for=app,modal=True)
        self.app=app
        self.set_default_size(590,420)
        self.add_button(tr('Réinitialiser'),1)
        self.add_button(tr('Annuler'),Gtk.ResponseType.CANCEL)
        self.add_button(tr('Enregistrer'),Gtk.ResponseType.OK)
        self.book=Gtk.Notebook()
        self.get_content_area().add(self.book)
        self.page('Interface')
        self.theme=self.combo('Apparence',[('system','Système'),('light','Clair'),('dark','Sombre')])
        detected='English' if prefs.system_language()=='en' else 'Français'
        self.lang=self.combo('Langue',[('system',tr('Système')+' · '+detected),('fr','Français'),('en','English')])
        self.limit=Gtk.SpinButton.new_with_range(5,100,1)
        self.field('Sessions affichées',self.limit)
        self.field('Version',Gtk.Label(label=__version__,xalign=0,selectable=True))
        self.page('Connexion')
        self.binary=Gtk.Entry()
        # GTK 3 dims native placeholders independently of the active palette.
        # Keep the hint out of the value and the entry's keyboard/pointer path.
        field=Gtk.Overlay()
        field.add(self.binary)
        self.hint=Gtk.Label(label=tr('Automatique'),xalign=0)
        self.hint.set_margin_start(10)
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
        self.field('Lanceur UGS',row)
        self.timeout=Gtk.SpinButton.new_with_range(30,180,5)
        self.field('Délai de chargement (s)',self.timeout)
        self.port=self.combo('Port série',[('auto','Détection automatique')])
        self.prompt=Gtk.CheckButton(label=tr('Proposer de corriger les permissions avant le lancement'))
        self.grid.attach(self.prompt,0,3,2,1)
        self.notice=Gtk.Label(xalign=0)
        self.notice.set_line_wrap(True)
        self.notice.set_max_width_chars(54)
        self.grid.attach(self.notice,0,4,2,1)
        self.grant=Gtk.Button(label=tr('Autoriser ce port'))
        self.grant.connect('clicked',self.repair)
        refresh=Gtk.Button(label=tr('Actualiser'))
        refresh.connect('clicked',lambda *_:self.list_ports(self.port.get_active_id()))
        self.grid.attach(refresh,0,5,1,1)
        self.grid.attach(self.grant,1,5,1,1)
        self.generation=0
        self.port.connect('changed',self.probe)
        self.connect('destroy',self.invalidate)
        self.fill(prefs.current)
        self.show_all()

    def invalidate(self,*_):
        self.generation+=1

    def page(self,title):
        self.grid=Gtk.Grid(column_spacing=14,row_spacing=12)
        self.grid.set_border_width(16)
        self.book.append_page(self.grid,Gtk.Label(label=tr(title)))
        self.index=0

    def field(self,title,widget):
        self.grid.attach(Gtk.Label(label=tr(title),xalign=0),0,self.index,1,1)
        widget.set_hexpand(True)
        self.grid.attach(widget,1,self.index,1,1)
        self.index+=1

    def combo(self,title,choices):
        c=Gtk.ComboBoxText()
        for k,name in choices:c.append(k,tr(name))
        self.field(title,c)
        return c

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
        self.grant.set_sensitive(False)
        if not selected:return
        self.notice.set_text(tr('Vérification du port…'))
        def show(device):
            if token==self.generation:
                self.device=device
                self.grant.set_sensitive(device.state=='denied')
                self.notice.set_text(summary(device)+'\n'+tr('UndA ne connecte pas la machine. Vérifier le port dans UGS.'))
        def check():
            GLib.idle_add(show,ports.inspect(selected))
        threading.Thread(target=check,daemon=True).start()

    def repair(self,*_):
        token=self.generation
        def done(text):
            if token==self.generation:
                self.notice.set_text(text)
                self.grant.set_sensitive(False)
        request(self.app,self.device,done)

    def edit(self):
        try:
            while True:
                answer=self.run()
                if answer==1:
                    self.fill(prefs.DEFAULTS)
                    continue
                if answer!=Gtk.ResponseType.OK:return False
                binary=self.binary.get_text().strip()
                if binary and (not Path(binary).is_file() or Path(binary).name!='ugsplatform'):
                    self.book.set_current_page(1)
                    self.notice.set_text(tr('Vérifier le lanceur UGS'))
                    continue
                try:
                    prefs.persist(dict(theme=self.theme.get_active_id(),language=self.lang.get_active_id(),
                        history=self.limit.get_value_as_int(),timeout=self.timeout.get_value_as_int(),
                        port=self.port.get_active_id(),prompt=self.prompt.get_active(),ugs=binary))
                    return True
                except (OSError,ValueError):
                    self.book.set_current_page(1)
                    self.notice.set_text(tr('Enregistrement impossible'))
        finally:
            self.destroy()

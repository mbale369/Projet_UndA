"""UndA · poste opérateur hors ligne, GTK 3."""
import os,sys,threading,math,subprocess,shutil
from pathlib import Path
from . import core, bridge, session, power, workflow, control
from .probe_map import ProbeMap
from . import style  # Before GTK: it reads and removes GTK_THEME.
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk,GLib,Gio,GObject,GdkPixbuf
from . import preferences as prefs, settings, ports
from . import __version__
from .i18n import tr

ICON=core.ROOT/'unda/icon.svg'

def box(horizontal=False,gap=12):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if horizontal else Gtk.Orientation.VERTICAL,spacing=gap)

def label(text='',name='fine'):
    l=Gtk.Label(label=text,xalign=0)
    l.set_name(name)
    l.set_line_wrap(True)
    l.set_max_width_chars(55)
    l.set_line_wrap_mode(2)
    return l

def button(text,fn,name='secondary'):
    b=Gtk.Button(label=text)
    b.set_name(name)
    b.connect('clicked',lambda *_:fn())
    return b

def board_name(key):
    return key.replace('_FINAL','').replace('_',' ')

def reveal(folder):
    folder.mkdir(exist_ok=True,parents=True)
    Gio.AppInfo.launch_default_for_uri(folder.as_uri(),None)

class Segments(Gtk.Box):
    """One-click choice between a few values, with the ComboBoxText calls used here."""
    __gsignals__={'changed':(GObject.SignalFlags.RUN_FIRST,None,())}

    def __init__(self):
        super().__init__(homogeneous=True)
        self.get_style_context().add_class('segments')
        self.keys,self.key=[],None

    def append(self,key,text):
        group=self.get_children()[0] if self.keys else None
        choice=Gtk.RadioButton(label=text,group=group)
        choice.set_mode(False)
        choice.connect('toggled',lambda b:b.get_active() and self.pick(key))
        self.keys.append(key)
        self.pack_start(choice,True,True,0)
        choice.show_all()

    def pick(self,key):
        if key!=self.key:
            self.key=key
            self.emit('changed')

    def remove_all(self):
        for child in self.get_children():child.destroy()
        self.keys,self.key=[],None

    def set_active(self,index):
        self.set_active_id(self.keys[index])

    def set_active_id(self,key):
        if key in self.keys:
            self.get_children()[self.keys.index(key)].set_active(True)
            self.pick(key)

    def get_active_id(self):return self.key

    def set_labels(self,texts):
        for child,text in zip(self.get_children(),texts):child.set_label(text)


def notice(text):
    """Message shown when the main window cannot open, in the UndA theme."""
    gtk,provider=Gtk.Settings.get_default(),Gtk.CssProvider()
    pc=style.PcTheme(gtk)
    light=style.light(pc,style.desktop())
    pc.apply(light)
    provider.load_from_data(style.css(light))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,800)
    dialog=Gtk.MessageDialog(text=text,buttons=Gtk.ButtonsType.OK)
    dialog.run()
    dialog.destroy()


def tone(widget,name):
    context=widget.get_style_context()
    for other in ('ok','warn','bad'):context.remove_class(other)
    if name:context.add_class(name)


CUTTING=('RUN','STOPPING','SPINDLE','WAIT_PARK','RESUMING','WAIT')
# Kept in French inside the ZIP, translated on screen.
RENDERS=(('','Non précisé'),('good','Bon partout'),('far','Trop légère loin des brides'),('light','Trop légère partout'),
         ('deep','Trop profonde'),('sudden','Devenue légère d’un coup'),('tool','Fraise cassée ou changée'))


class App(Gtk.Window):
    def __init__(self):
        super().__init__(title='UndA')
        self.set_default_size(920,700)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_from_file(str(ICON))
        self.words=[]
        self.map=ProbeMap()
        self.canvas=None
        self.scale,self.narrow=1,False
        self.provider=provider=Gtk.CssProvider()
        self.gtk=Gtk.Settings.get_default()
        self.desktop=style.desktop()
        self.pc=style.PcTheme(self.gtk)
        self.appearance()
        if self.desktop:self.desktop.connect('changed',self.pc_changed)
        # LXQt has no such notice: look again when the operator comes back to UndA.
        # It takes 0.1 s, so never on a desktop which gives the notice.
        if not self.desktop or 'lxqt' in os.environ.get('XDG_CURRENT_DESKTOP','').lower():
            self.connect('focus-in-event',self.pc_changed)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,800)
        self.busy=False
        self.pin=None
        self.folder=None
        self.last=None
        self.stop=threading.Event()
        self.connect('delete-event',self.close_request)
        self.connect('destroy',lambda *_:Gtk.main_quit())
        scroll=Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC)
        self.add(scroll)
        outer=box(gap=10)
        outer.set_border_width(14)
        scroll.add(outer)
        self.build_header(outer)
        self.build_state(outer)
        self.build_stick(outer)
        self.columns=columns=box(True,12)
        outer.pack_start(columns,True,True,0)
        self.build_map(columns)
        self.build_steps(columns)
        self.build_messages(outer)
        self.drag_dest_set(Gtk.DestDefaults.ALL,[],Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect('drag-data-received',self.dragged)
        self.show_all()
        self.offer_last()
        self.translate()
        self.connect('size-allocate',self.fit)
        if prefs.invalid:self.say(tr('Réglages invalides, valeurs par défaut utilisées.'),'warn')
        self.every(GLib.timeout_add(200,self.update_control))
        self.every(GLib.timeout_add_seconds(5,self.poll_power))
        self.every(GLib.timeout_add_seconds(5,self.poll_port))
        self.every(GLib.timeout_add_seconds(3,self.poll_sticks))
        self.poll_port()
        self.poll_sticks()

    def every(self,source):
        self.connect('destroy',lambda *_:GLib.source_remove(source))

    def word(self,setter,key):
        """Register a fixed text, so that a language change reaches all of them."""
        self.words.append((setter,key))
        setter(tr(key))

    def build_header(self,outer):
        head=box(True,10)
        logo=Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICON),44,44))
        head.add(logo)
        name=box(gap=0)
        title=box(True,8)
        title.add(label('UndA','brand'))
        self.version=label(__version__,'badge')
        self.version.set_valign(Gtk.Align.END)
        self.version.set_margin_bottom(5)
        title.add(self.version)
        name.add(title)
        motto=label()
        self.word(motto.set_text,'Palpage et gravure, pas à pas')
        name.add(motto)
        head.pack_start(name,True,True,0)
        self.history=button('Sessions',self.sessions)
        self.gear=button('',self.configure)
        self.word(self.gear.set_label,'Réglages')
        self.diagnose_button=button('',self.diagnose)
        self.word(self.diagnose_button.set_label,'Diagnostic')
        self.diagnosing=False
        more=Gtk.MenuButton()
        self.word(more.set_label,'Plus')
        menu=Gtk.Menu()
        for key,action in (('Lire la vraie CNC',self.open_machine),('Simuler un parcours',self.simulate),('Préparer les pauses à 10 mm',self.prepare_checkpoints),('Guide',self.guide)):
            item=Gtk.MenuItem(label='')
            self.word(item.set_label,key)
            item.connect('activate',lambda _,run=action:run())
            menu.append(item)
        menu.show_all()
        more.set_popup(menu)
        self.desk_button=button('',self.open_desk)
        self.word(self.desk_button.set_label,'Poste CNC virtuel')
        for widget in (self.desk_button,self.history,self.diagnose_button,self.gear,more):
            widget.set_valign(Gtk.Align.CENTER)
            head.add(widget)
        outer.add(head)

    def build_state(self,outer):
        """Computer, port and monitoring at a glance. Transport only when it can act."""
        self.supply=None
        self.power_guard=power.LowBattery()
        self.height_problem=''
        self.alert_key=None
        strip=box(True,8)
        self.battery,self.port_note,self.motion=label(),label(name='port_note'),label()
        for widget in (self.battery,self.port_note,self.motion):
            pill=box(True)
            pill.get_style_context().add_class('pill')
            pill.add(widget)
            strip.add(pill)
        self.port_note.set_selectable(True)
        self.port_busy=False
        outer.add(strip)
        self.transport=box(True,10)
        self.pause_button=button('Ⅱ   Pause',self.pause_job)
        self.play_button=button('▶   Play',self.resume_job,'action')
        for widget in (self.pause_button,self.play_button):
            self.transport.pack_start(widget,True,True,0)
            widget.show_all()
        self.transport.set_no_show_all(True)
        outer.add(self.transport)

    def build_stick(self,outer):
        self.stick_busy=False
        self.offered=set()
        self.stick_bar=box(True,10)
        self.stick_bar.get_style_context().add_class('notice')
        self.stick_text=label()
        self.stick_bar.pack_start(self.stick_text,True,True,0)
        save,later=button('',self.diagnose),button('',lambda:self.stick_bar.hide())
        self.word(save.set_label,'Choisir…')
        self.word(later.set_label,'Plus tard')
        for widget in (save,later):
            widget.set_valign(Gtk.Align.CENTER)
            self.stick_bar.add(widget)
        for widget in (self.stick_text,save,later):widget.show_all()
        self.stick_bar.set_no_show_all(True)
        outer.add(self.stick_bar)

    def build_map(self,columns):
        card=box(gap=8)
        card.get_style_context().add_class('card')
        self.kit=label('','badge')
        card.add(self.kit)
        self.grid=label('','title')
        card.add(self.grid)
        self.canvas=Gtk.Image()
        self.canvas.set_vexpand(True)
        card.pack_start(self.canvas,True,True,0)
        self.gauge=Gtk.ProgressBar()
        self.gauge.set_no_show_all(True)
        card.add(self.gauge)
        self.frame=label()
        card.add(self.frame)
        columns.pack_start(card,True,True,0)

    def build_steps(self,columns):
        self.panel=box(gap=10)
        self.panel.set_name('panel')
        self.panel.set_size_request(330,-1)
        columns.pack_start(self.panel,False,False,0)
        def step(parent,key):
            title=label(name='step')
            self.word(title.set_text,key)
            parent.add(title)
        step(self.panel,'1 · Kit')
        self.drop=button('',self.choose,'drop')
        self.panel.add(self.drop)
        self.resume=button('',self.reopen)
        self.resume.get_child().set_line_wrap(True)
        self.resume.get_child().set_max_width_chars(34)
        self.resume.set_no_show_all(True)
        self.panel.add(self.resume)
        self.controls=box(gap=10)
        self.controls.set_no_show_all(True)
        self.panel.add(self.controls)
        step(self.controls,'2 · Carte et face')
        self.board=Gtk.ComboBoxText()
        self.board.connect('changed',self.board_changed)
        self.controls.add(self.board)
        self.face=Segments()
        self.face.connect('changed',self.refresh)
        self.controls.add(self.face)
        self.steps=button('',self.show_steps,'ghost')
        self.controls.add(self.steps)
        step(self.controls,'3 · Palper dans UGS')
        self.action=button('',self.prepare,'action')
        self.controls.add(self.action)
        self.warning=label(name='warning')
        self.warning.set_max_width_chars(38)
        self.word(self.warning.set_text,'Palpage et usinage manuels dans UGS. Avant un fichier déjà corrigé, effacer la carte de hauteur et désactiver Apply.')
        self.panel.pack_end(self.warning,False,False,0)

    def build_messages(self,outer):
        self.notice=box(True,10)
        self.notice.get_style_context().add_class('notice')
        self.status=label(name='status')
        self.status.set_max_width_chars(90)
        self.status.set_selectable(True)
        self.notice.pack_start(self.status,True,True,0)
        self.cancel=button('',self.cancel_task)
        self.results=button('',self.open_results)
        self.pauses=button('',self.prepare_result_pauses)
        self.word(self.pauses.set_label,'Pauses à 10 mm')
        self.archive_result=button('',self.archive_workflow_result)
        self.word(self.archive_result.set_label,'Fin de gravure · archiver')
        for widget in (self.cancel,self.results,self.pauses,self.archive_result):
            widget.set_no_show_all(True)
            widget.set_valign(Gtk.Align.CENTER)
            self.notice.add(widget)
        outer.add(self.notice)
        self.welcome()

    def welcome(self):
        self.greeting=True
        self.say(tr('Commencer par ouvrir un kit ZIP. Les kits FIKA V2 et V3 vérifiés et le format UndA v1 sont reconnus.'))
        self.greeting=True

    def say(self,text,name=''):
        self.greeting=False
        self.status.set_text(text)
        tone(self.notice,name)

    def guide(self):
        page='guide.html' if prefs.language()=='fr' else 'guide-en.html'
        Gio.AppInfo.launch_default_for_uri((core.ROOT/'docs'/page).as_uri(),None)

    def offer_last(self):
        """One click back to the latest session's kit, board and side."""
        self.last=next((info for _,info,_ in session.recent()
                        if (core.DATA/'kits'/info['pin']/'source.zip').is_file()),None)
        self.resume.set_visible(bool(self.last) and not self.pin)
        if self.last:
            self.resume.set_label(tr('Reprendre')+' · '+board_name(self.last['board'])+' · '
                                  +tr('Face')+' '+self.last['face'].upper())

    def reopen(self):
        if self.last:self.import_file(core.DATA/'kits'/self.last['pin']/'source.zip',self.last)

    def simulate(self):
        from . import checkpoints, simulator
        folder=core.DATA/'kits'/self.pin if self.pin else None
        copper=self.folder and checkpoints.corrected(self.folder)
        self.simulation=simulator.Simulator(self,simulator.steps(folder,self.board.get_active_id(),copper))

    def open_desk(self):
        from . import desk
        board,face=self.board.get_active_id(),self.face.get_active_id() or 'a'
        faces=self.boards[board] if self.pin and board in (self.boards or {}) else {}
        # A second click brings the same desk back, with its zeros and finished work.
        open_now,wanted=getattr(self,'station',None),(self.pin,board,face)
        if open_now and not open_now.closed:
            if self.station_for==wanted:return open_now.present()
            if open_now.cnc_do.busy:
                open_now.present()
                return self.say(tr('Le poste virtuel travaille : l’arrêter avant de changer de carte.'),'warn')
            open_now.destroy()
        self.station_for=wanted
        self.station=desk.Desk(self,self.pin,board,face,{k:v[1] for k,v in faces.items()})

    def open_machine(self):
        from . import machine
        if getattr(self,'machine',None):self.machine.destroy()
        self.machine=machine.Machine(self)

    def prepare_checkpoints(self):
        from . import checkpoints
        dialog=Gtk.FileChooserDialog(title=tr('Choisir le cuivre corrigé'), transient_for=self,
            action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons(tr('Annuler'),Gtk.ResponseType.CANCEL,tr('Ouvrir'),Gtk.ResponseType.OK)
        selected=dialog.get_filename() if dialog.run()==Gtk.ResponseType.OK else None
        dialog.destroy()
        if selected:self.make_pauses(Path(selected))

    def prepare_result_pauses(self):
        from . import checkpoints
        copper=self.folder and checkpoints.corrected(self.folder)
        if copper:self.make_pauses(copper)
        else:self.say(tr('Choisir le fichier cuivre corrigé CONTROLE_OPERATEUR.gcode'),'bad')

    def make_pauses(self,copper):
        from . import checkpoints
        if not self.ask(tr('Créer une copie du cuivre corrigé avec des arrêts : fraise levée à Z10, broche arrêtée. À chaque arrêt, la gravure attend votre Play. Vérifier que Z10 est libre sur la machine et Apply désactivé dans UGS.')):
            return
        try:
            path,count=checkpoints.prepare(copper)
            self.say(tr('{} arrêts à Z10 préparés. Ouvrir ce fichier dans UGS : {}').format(count,path.name),'ok')
            reveal(path.parent)
        except (OSError,ValueError,KeyError) as error:
            self.say(tr(str(error)),'bad')
        except GLib.Error:
            pass

    def next_step(self):
        """What to do in UGS once a scan is accepted."""
        from . import checkpoints
        copper=self.folder and checkpoints.corrected(self.folder)
        self.pauses.set_visible(bool(copper) and control.AGENT.is_file())
        return '' if not copper else '\n'+tr('Dans UGS : 1 effacer la carte de hauteur · 2 décocher Apply · 3 ouvrir {}').format(copper.name)

    def diagnose(self):
        """A read-only ZIP, on a stick or on this computer. Works during monitoring."""
        if self.diagnosing:return
        if control.link.state() in CUTTING:
            self.say(tr('Coupe en cours. Lancer le diagnostic pendant une pause ou à la fin.'),'warn')
            return
        from . import diagnostic
        chosen=self.choose_stick()
        if chosen is None:return
        target,on_pc,observation=chosen
        self.stick_bar.hide()
        self.diagnosing=True
        self.diagnose_button.set_sensitive(False)
        self.say(tr('Diagnostic en cours sur ce PC.') if on_pc else tr('Diagnostic en cours. Ne pas retirer la clé.'))
        def finish(result,error):
            self.diagnosing=False
            self.diagnose_button.set_sensitive(True)
            if error:self.say(tr('Diagnostic impossible · ')+tr(error)[:200],'bad')
            else:
                path,done=result
                if done and not on_pc:text=tr('Diagnostic enregistré et vérifié sur {}. Éjecter la clé avant de la retirer.').format(target.name)
                elif on_pc:text=tr('Diagnostic enregistré sur ce PC.')
                else:text=tr('Clé pleine, retirée ou protégée. Diagnostic gardé sur ce PC.')
                self.say(text+'\n'+str(path),'ok' if done else 'warn')
            return False
        def worker():
            notify=lambda text:GLib.idle_add(self.diagnose_button.set_tooltip_text,text)
            try:result=diagnostic.export(target,notify,observation=observation)
            except Exception as exc:GLib.idle_add(finish,None,str(exc) or type(exc).__name__)
            else:GLib.idle_add(finish,result,None)
        threading.Thread(target=worker,daemon=False).start()

    def choose_stick(self):
        """(folder, on this computer, observation), or None. Sticks appear while the window is open."""
        from . import diagnostic
        dialog=Gtk.Dialog(title=tr('Diagnostic'),transient_for=self,modal=True)
        dialog.set_name('unda-dialog')
        dialog.set_default_size(470,-1)
        area=dialog.get_content_area()
        area.set_name('unda-body')
        area.set_border_width(18)
        area.set_spacing(12)
        area.add(label(tr('Comment est la gravure ? (facultatif)'),'step'))
        result=Gtk.ComboBoxText()
        for key,text in RENDERS:result.append(key,tr(text))
        result.set_active(0)
        area.add(result)
        note=Gtk.Entry()
        note.set_max_length(300)
        note.set_placeholder_text(tr('Précision : endroit, fraise changée…'))
        area.add(note)
        area.add(label(tr('Où enregistrer le diagnostic ?'),'step'))
        places=box(gap=8)
        area.add(places)
        shown=[]
        chosen={}
        def pick(path):
            chosen['path']=path
            dialog.response(1)
        def refresh(first=False):
            found=diagnostic.sticks()
            found=[s for s in found if s.usb] or found
            if not first and [s.path for s in found]==shown:return True
            shown[:]=[s.path for s in found]
            for child in places.get_children():child.destroy()
            for i,stick in enumerate(found):
                places.add(button(tr('Clé {} · {:.1f} Go libres').format(stick.name,stick.free/1e9),
                                  lambda path=stick.path:pick(path),'action' if i==0 else 'secondary'))
            if not found:places.add(label(tr('Aucune clé USB détectée. Branchez-en une : elle apparaîtra ici.')))
            places.show_all()
            return True
        refresh(True)
        watch=GLib.timeout_add(1500,refresh)
        area.add(button(tr('Sur ce PC, dans Documents'),lambda:dialog.response(100)))
        dialog.add_button(tr('Annuler'),Gtk.ResponseType.CANCEL)
        dialog.show_all()
        answer=dialog.run()
        GLib.source_remove(watch)
        key,text=result.get_active_id(),note.get_text().strip()
        dialog.destroy()
        observation=dict(rendu=dict(RENDERS)[key],note=text) if key!='' or text else None
        if answer==100:
            documents=GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
            folder=Path(documents) if documents and Path(documents).is_dir() else Path.home()
            return folder,True,observation
        return (chosen['path'],False,observation) if answer==1 and chosen else None

    def poll_sticks(self):
        """A stick just plugged in: offer once, never during a cut. Read off the UI thread."""
        if self.stick_busy:return True
        self.stick_busy=True
        def worker():
            from . import diagnostic
            try:found=[(s.path,s.name) for s in diagnostic.sticks() if s.usb]
            except OSError:found=[]
            GLib.idle_add(self.sticks_seen,found)
        threading.Thread(target=worker,daemon=True).start()
        return True

    def sticks_seen(self,found):
        self.stick_busy=False
        paths={path for path,_ in found}
        self.offered&=paths
        if self.stick_bar.get_visible() and not paths:self.stick_bar.hide()
        fresh=[(path,name) for path,name in found if path not in self.offered]
        if fresh and not self.diagnosing and control.link.state() not in CUTTING:
            self.offered|=paths
            self.stick_text.set_text(tr('Clé {} détectée. Enregistrer le diagnostic dessus ou sur ce PC ?').format(fresh[0][1]))
            self.stick_bar.show()
        return False

    def update_control(self):
        state=control.link.state()
        self.pause_button.set_sensitive(state=='RUN')
        self.play_button.set_sensitive(state=='PARKED' and not getattr(self.supply,'low',False))
        # Dead buttons only confuse. Show them once UGS answers to this session.
        self.transport.set_visible(state not in ('OFF','START','OBSERVE','UNSUPPORTED'))
        bad=state in ('FAULT','LOST','STALE','SAVE_ERROR','UNSUPPORTED')
        good=state in ('OBSERVE','IDLE','RUN')
        tone(self.motion,'bad' if bad else 'ok' if good else 'warn' if state not in ('OFF','START','OFFLINE') else '')
        self.motion.set_text(('✕ ' if bad else '● ' if good else '○ ')+tr(
            'Surveillance au prochain lancement' if state=='OFF' and prefs.current['controls'] and control.AGENT.is_file()
            else control.LABELS.get(state,'Contrôle indisponible')))
        self.height_alert(control.link.alert)
        return True

    def height_alert(self,alert):
        if alert==self.height_problem:return
        self.height_problem=alert
        if not alert:
            self.say(tr('Correction de hauteur en ordre dans UGS.'),'ok')
            return
        text=tr(control.ALERTS[alert])
        self.say('✕ '+text,'bad')
        self.set_urgency_hint(True)
        if shutil.which('notify-send'):
            try:subprocess.Popen(['notify-send','-u','critical','UndA',text])
            except OSError:pass

    def pause_job(self):
        control.link.request('PAUSE',control.link.snapshot)
        self.update_control()

    def resume_job(self):
        token=control.link.snapshot
        if self.ask(tr('Confirmer la fraise dégagée, le repère intact et la puissance machine disponible.')):
            if not control.link.request('PLAY',token):
                self.say(tr('Reprise bloquée · dégagement Z non confirmé'),'warn')
        self.update_control()

    def bookmark(self,reason,step):
        board,face=self.board.get_active_id(),self.face.get_active_id()
        raw,settings=self.selection()
        attempt=None
        if self.folder:
            data=core.read(self.folder/'session.json')
            if (data['pin'],data['board'],data['face'])==(self.pin,board,face):
                attempt=self.folder.name
        workflow.checkpoint(self.pin,board,face,settings,step,self.supply,reason,attempt)

    def poll_power(self):
        self.supply=p=power.inspect()
        self.low_power=self.power_guard.update(p)
        state={'Charging':'En charge','Discharging':'Décharge','Full':'Chargée',
               'Not charging':'Charge inactive'}.get(p.state,'État inconnu')
        text=tr('Batterie indisponible') if p.percent is None else f'{p.percent} % · '+tr(state)
        if p.ac is not None:
            text+=' · '+tr('Secteur' if p.ac else 'Hors secteur')
        else:
            text+=' · '+tr('Secteur indéterminé')
        tone(self.battery,'warn' if self.low_power else '')
        if self.low_power:
            warning=tr('Batterie faible · Vérifier immédiatement les axes et la broche dans UGS.')
            text+='   '+warning
            key=(self.pin,self.board.get_active_id(),self.face.get_active_id())
            if key!=self.alert_key:
                self.set_urgency_hint(True)
                if self.alert_key is None and shutil.which('notify-send'):
                    try:
                        subprocess.Popen(['notify-send','-u','critical','UndA',warning])
                    except OSError:
                        pass
                self.alert_key=key
                self.saved=False
                if all(key):
                    try:
                        self.bookmark('battery',self.current_step)
                        self.saved=True
                    except (OSError,ValueError,KeyError):
                        pass
            if all(key):
                text+=' '+tr('Repère enregistré' if self.saved else 'Échec de sauvegarde')
        else:
            self.set_urgency_hint(False)
            self.alert_key=None
        self.battery.set_text(text)
        return True

    def show_steps(self):
        dialog=Gtk.Dialog(title=tr('Étapes'),transient_for=self,modal=True)
        dialog.add_button(tr('Fermer'),Gtk.ResponseType.CLOSE)
        dialog.add_button(tr('Enregistrer le repère'),Gtk.ResponseType.OK)
        area=dialog.get_content_area()
        area.set_border_width(16)
        area.set_spacing(14)
        area.add(label(board_name(self.board.get_active_id())+' · '+tr('Face')+' '+self.face.get_active_id().upper(),'title'))
        area.add(label(tr('Suivi manuel uniquement. Aucune commande machine ni reprise automatique.'),'warning'))
        choices=Gtk.ComboBoxText()
        for i,value in enumerate(workflow.stages(self.pin,self.board.get_active_id(),
                                                self.face.get_active_id(),self.selection()[0])):
            choices.append_text(value)
            if value==self.current_step:
                choices.set_active(i)
        area.add(choices)
        dialog.set_response_sensitive(Gtk.ResponseType.OK,choices.get_active()>=0)
        choices.connect('changed',lambda c:dialog.set_response_sensitive(Gtk.ResponseType.OK,c.get_active()>=0))
        dialog.show_all()
        if dialog.run()==Gtk.ResponseType.OK:
            step=choices.get_active_text()
            try:
                self.bookmark('manual',step)
                self.current_step=step
                self.say(tr('Repère enregistré')+' · '+step)
            except (OSError,ValueError,KeyError):
                self.say(tr('Échec de sauvegarde'),'bad')
        dialog.destroy()

    def pc_changed(self,*_):
        if prefs.current['theme']=='system':
            self.pc.read()
            self.appearance()
        return False

    def appearance(self,*_):
        light=style.light(self.pc,self.desktop)
        self.pc.apply(light)
        self.tokens=style.tokens(light)
        self.provider.load_from_data(style.css(light))
        if self.canvas:self.draw()

    def show_port(self,device):
        good,bad=device.state=='ready',device.state in ('denied','busy','multiple','invalid')
        tone(self.port_note,'ok' if good else 'warn' if bad else '')
        self.port_note.set_text(('● ' if good else '▲ ' if bad else '○ ')+settings.summary(device))

    def poll_port(self):
        if self.port_busy:return True
        self.port_busy=True
        def show(device):
            self.port_busy=False
            self.show_port(device)
        def check():
            GLib.idle_add(show,ports.inspect(prefs.current['port']))
        threading.Thread(target=check,daemon=True).start()
        return True

    def configure(self):
        previous=prefs.language()
        if settings.Preferences(self).edit():
            self.appearance()
            self.poll_port()
            if previous!=prefs.language():
                self.translate()
            self.say(tr('Réglages enregistrés'))

    def translate(self):
        for setter,key in self.words:setter(tr(key))
        self.poll_power()
        self.update_control()
        self.steps.set_label(tr('Étapes')+' …')
        self.offer_last()
        if self.greeting:self.welcome()
        if self.pin:
            self.drop.set_label(tr('Changer de kit'))
            self.face.set_labels([tr('Face')+' '+k.upper() for k in self.face.keys])
            self.refresh()
        else:self.blank()

    def fit(self,_,size):
        """The map follows the window, down to a small laptop or a half screen."""
        narrow=size.width<800
        room=size.width-78 if narrow else size.width-464
        scale=round(max(.8,min(1.7,room/470,1.2 if narrow else (size.height-340)/340)),2)
        if narrow!=self.narrow or abs(scale-self.scale)>.03:
            self.narrow,self.scale=narrow,scale
            GLib.idle_add(self.arrange)

    def arrange(self):
        """Side by side, or steps above the map when the window is narrow."""
        self.columns.set_orientation(Gtk.Orientation.VERTICAL if self.narrow else Gtk.Orientation.HORIZONTAL)
        self.columns.reorder_child(self.panel,0 if self.narrow else 1)
        self.draw()
        return False

    def blank(self):
        self.map.load(None)
        self.kit.set_text(tr('Carte de palpage'))
        self.grid.set_text(tr('Aucun kit ouvert'))
        self.frame.set_text(tr('Chaque point mesuré s’affichera ici pendant le palpage.'))
        self.drop.set_label(tr('Déposer un ZIP ici ou cliquer pour ouvrir'))
        self.gauge.hide()
        self.draw()

    def draw(self):
        words=[tr(w) for w in ('à mesurer','mesuré','à vérifier')]
        loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.write(self.map.svg(self.tokens,words,self.scale).encode())
        loader.close()
        self.canvas.set_from_pixbuf(loader.get_pixbuf())
        self.canvas.get_accessible().set_name(self.grid.get_text())

    def progress(self,text):
        """Monitoring message. Positions, when present, update the live map."""
        kind=getattr(text,'kind',None)
        if kind and self.busy:
            if kind=='start' or self.map.settings!=text.settings:
                self.map.load(text.settings)
            nx,ny=core.shape(text.settings)
            self.gauge.set_visible(kind=='point')
            if kind=='point':
                self.map.measure(*text.nodes[0],text.count)
                self.gauge.set_fraction(min(1,text.count/(nx*ny)))
            elif kind=='refused':self.map.flag(text.nodes)
            if kind!='done':self.pauses.hide()
            elif kind=='done':self.map.last=None
            count=text.count if kind=='point' else 0 if kind=='start' else nx*ny
            self.grid.set_text(f'{count} / {nx*ny} '+tr('mesures')+self.live_side(text.source))
            self.draw()
        if text.startswith('Retour ZIP') and self.status.get_text():
            # Keep the verdict readable: the archive name only completes it.
            self.status.set_text(self.status.get_text()+'\n'+tr(text))
            return False
        low=text.lower()
        refused=kind=='refused' or 'refus' in low or 'non reconnu' in low
        self.say(tr(text)+(self.next_step() if kind=='done' else ''),'bad' if refused else 'ok' if kind=='done' else '')
        return False

    def live_side(self,raw):
        # The operator may open another side in UGS: name the one being probed.
        if self.pin not in core.PINS or raw is None:return ''
        return ' · '+tr('Face')+' '+('A' if raw.parent.name.startswith('02_') else 'B')

    def close_request(self,*_):
        if self.diagnosing:
            self.say(tr('Diagnostic en cours. Ne pas retirer la clé.'),'warn')
            return True
        if self.busy:
            self.say(tr('Tâche en cours. Terminer le suivi avant de quitter.'))
        if not self.busy and control.link.state() in ('RUN','STOPPING','SPINDLE','HELD','PARKED','WAIT_PARK','RESUMING','WAIT','SAVE_ERROR'):
            return not self.ask(tr('Quitter coupe la surveillance et les commandes UndA. UGS reste actif. Continuer ?'))
        return self.busy

    def question(self,title,text,accept=None,optional=False):
        dialog=Gtk.Dialog(title=title,transient_for=self,modal=True)
        dialog.set_name('unda-dialog')
        dialog.set_default_size(490,-1)
        area=dialog.get_content_area()
        area.set_name('unda-body')
        area.set_border_width(18)
        area.set_spacing(14)
        area.add(label(title,'title'))
        message=label(text,'message')
        message.set_width_chars(52)
        message.set_max_width_chars(60)
        area.add(message)
        choice=Gtk.Switch(active=optional and prefs.current['controls'],valign=Gtk.Align.CENTER)
        if optional:
            row=box(True)
            row.pack_start(label(tr('Surveillance avec Pause et Play'),'step'),True,True,0)
            choice.get_accessible().set_name(tr('Surveillance avec Pause et Play'))
            row.add(choice)
            area.add(row)
            area.add(label(tr('GRBL 1.1 et broche horaire pilotée requis. Pause automatique sous 60 % hors secteur. Désactiver pour le suivi du palpage seul.'),'fine'))
        dialog.add_button(tr('Annuler') if accept else tr('Fermer'),Gtk.ResponseType.CANCEL)
        if accept:
            dialog.add_button(accept,Gtk.ResponseType.OK).set_name('action')
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.show_all()
        try:
            return dialog.run()==Gtk.ResponseType.OK,choice.get_active()
        finally:
            dialog.destroy()

    def ask(self,text):
        return self.question('UndA',text,tr('Confirmer'))[0]

    def cancel_task(self):
        if self.ask(tr('Interrompre cette tâche ? Arrêter le suivi ne stoppe pas la machine. Un calcul déjà amorcé se termine.')):
            self.stop.set()

    def task(self,fn,done,caption):
        if self.busy:return
        self.busy=True
        self.stop.clear()
        self.say(tr(caption))
        self.panel.set_sensitive(False)
        self.history.set_sensitive(False)
        self.gear.set_sensitive(False)
        self.cancel.set_label(tr('Annuler l’import') if 'Import' in caption else tr('Interrompre le suivi'))
        self.cancel.set_visible(caption not in (tr('Vérification du port…'),tr('Export local…')))
        def finish(value,error):
            self.busy=False
            self.panel.set_sensitive(True)
            self.history.set_sensitive(True)
            self.gear.set_sensitive(True)
            self.cancel.hide()
            if error:
                self.say(tr('Action refusée · ')+tr(error)[:360],'bad')
            else:done(value)
            return False
        def worker():
            try: value=fn()
            except Exception as e:GLib.idle_add(finish,None,str(e) or type(e).__name__)
            else:GLib.idle_add(finish,value,None)
        threading.Thread(target=worker,daemon=False).start()

    def dragged(self,widget,ctx,x,y,data,info,ts):
        uris=data.get_uris()
        path=Gio.File.new_for_uri(uris[0]).get_path() if len(uris)==1 else None
        if path and not self.busy and Path(path).is_file():self.import_file(Path(path))
        else:self.say(tr('Choisir une seule archive locale, hors tâche active.'))

    def choose(self):
        dialog=Gtk.FileChooserNative.new(tr('Ouvrir le kit ZIP'),self,Gtk.FileChooserAction.OPEN,tr('Ouvrir'),tr('Annuler'))
        filt=Gtk.FileFilter()
        filt.set_name(tr('Archives ZIP'))
        filt.add_pattern('*.[zZ][iI][pP]')
        dialog.add_filter(filt)
        if dialog.run()==Gtk.ResponseType.ACCEPT:self.import_file(Path(dialog.get_filename()))
        dialog.destroy()

    def import_file(self,path,previous=None):
        if self.busy:return
        self.pin=None
        self.folder=None
        self.controls.hide()
        self.results.hide()
        self.pauses.hide()
        self.archive_result.hide()
        self.blank()
        self.offer_last()
        def loaded(value):
            self.pin,title,self.boards=value
            self.kit_title=title
            self.drop.set_label(tr('Changer de kit'))
            self.resume.hide()
            self.board.remove_all()
            for key in self.boards:self.board.append(key,board_name(key))
            self.board.set_active(0)
            if previous:
                self.board.set_active_id(previous['board'])
                self.face.set_active_id(previous['face'])
            self.controls.set_no_show_all(False)
            self.controls.show_all()
            self.results.hide()
            self.archive_result.hide()
            self.refresh()
        self.task(lambda:core.load(path,self.stop.is_set),loaded,tr('Import et vérification…'))

    def board_changed(self,*_):
        k=self.board.get_active_id()
        self.face.remove_all()
        if k:
            for f in self.boards[k]:self.face.append(f,tr('Face')+' '+f.upper())
            self.face.set_active(0)

    def selection(self):
        return self.boards[self.board.get_active_id()][self.face.get_active_id()]

    def refresh(self,*_):
        if not self.face.get_active_id() or not self.board.get_active_id():return
        mode=tr('Correction FIKA') if core.identity is not None and self.pin in core.PINS else tr('Mode capture')
        self.kit.set_text(self.kit_title+'  ·  '+mode)
        raw,s=self.selection()
        self.current_step=None
        try:
            base=core.DATA/'repères'/self.pin/self.board.get_active_id()/self.face.get_active_id()
            self.current_step=core.read(base/'manual.json')['step']
        except (OSError,ValueError,KeyError,TypeError):
            pass
        self.poll_power()
        x,y=core.shape(s)
        self.grid.set_text(f'{x} × {y} points   ·   {x*y} '+tr('mesures'))
        self.frame.set_text(tr('Pas')+f" {s['stepResolution']:g} mm    X {s['minX']:g} … {s['maxX']:g}    Y {s['minY']:g} … {s['maxY']:g} mm" )
        self.map.load(s)
        self.gauge.hide()
        self.draw()
        self.action.set_label(tr('Préparer la face {} et ouvrir UGS').format(self.face.get_active_id().upper()))
        ok=core.trusted(self.pin)
        if self.pin not in core.PINS:
            info=core.read(core.DATA/'kits'/self.pin/'unda.json')['boards'][self.board.get_active_id()][self.face.get_active_id()]
            self.frame.set_text(self.frame.get_text()+' · '+info['orientation']+' · '+info['origin'])
        self.action.set_sensitive(ok)
        self.say(tr('Vérifier la carte et la face. UGS doit être fermé.') if ok else tr('Aperçu uniquement · empreinte de confiance manquante.'))
        self.results.hide()
        self.pauses.hide()
        self.archive_result.hide()

    def prepare(self):
        settings_for_face=self.selection()[1]
        def inspect_launch():
            try:
                bridge.preflight(settings_for_face,recover=True)
            except (ValueError,OSError,KeyError,TypeError) as exc:
                return None,str(exc)
            return ports.inspect(prefs.current['port']),None
        def checked(result):
            device,error=result
            if error is not None:
                self.say(tr(error),'bad')
                self.question(tr('Préparation bloquée'),tr(error))
                return
            self.say(tr('Vérifier la carte et la face. UGS doit être fermé.'))
            self.show_port(device)
            if device.state=='denied' and prefs.current['prompt']:
                def after(text):
                    self.say(text)
                    self.poll_port()
                settings.request(self,device,after)
                return
            if device.state in ('denied','busy','multiple','invalid'):
                self.say(settings.summary(device),'warn')
                return
            self.launch(device)

        self.task(inspect_launch,checked,tr('Vérification du port…'))

    def launch(self,device=None):
        board,face=self.board.get_active_id(),self.face.get_active_id()
        msg=tr('Confirmer la fin de la face A, le retournement et le nouveau repère.') if face=='b' else tr('Confirmer la carte et le repère de la face A.')
        if self.pin not in core.PINS or core.identity is None:msg+=' '+tr('Capture seule, sans correction.')
        title=tr('Préparer la face {}').format(face.upper())
        details=[board_name(board)+' · '+self.grid.get_text(),
                 msg+' '+tr('Face vierge, sonde sur outil. UGS fermé. Un relevé neuf sera nécessaire.')]
        if device and device.state!='ready':
            details.append(settings.summary(device)+'. '+tr('UGS s’ouvrira hors connexion : palpage impossible pour le moment.'))
        details.append(tr('UndA va appliquer le profil et ouvrir le fichier dans UGS. Aucun palpage ni usinage ne démarre ici.'))
        confirmed,controls=self.question(title,'\n\n'.join(details),tr('Ouvrir UGS'),control.AGENT.is_file())
        if not confirmed:
            self.say(tr('Préparation annulée'))
            return
        self.poll_power()
        if self.low_power:
            self.say(tr('Préparation bloquée · batterie faible'),'warn')
            return
        self.results.hide()
        self.pauses.hide()
        self.archive_result.hide()
        self.folder=None
        def notify(text):
            GLib.idle_add(self.progress,text)
        def show_folder(folder):
            self.folder=folder
            self.results.set_label(tr('Ouvrir la session'))
            self.results.show()
        def done(result):
            self.folder,status,ok=result
            text=tr(status)+tr(' · Retour enregistré localement.')
            low=status.lower()
            if not ok and any(word in low for word in ('qualite','qualité','points suspects','refus')):
                text+=tr(' · Aucun G-code généré : relevé refusé par le contrôle qualité.')
            self.say(text,'ok' if ok else 'bad')
            self.gauge.hide()
            self.results.set_label(tr('Ouvrir les résultats') if ok else tr('Ouvrir la session'))
            self.results.show()
            self.archive_result.set_visible(ok and (self.folder/'publication.json').is_file())
            self.pauses.hide()
            if ok:self.say(text+self.next_step(),'ok')
            if not ok and not self.stop.is_set():
                self.question(tr('Session UGS interrompue'),tr(status))
        self.task(lambda:session.execute(self.pin,board,face,notify,self.stop,controls,
            lambda folder:GLib.idle_add(show_folder,folder)),done,tr('Préparation du profil et du journal…'))

    def archive_workflow_result(self):
        if not self.ask(tr('Confirmer que la gravure est terminée et archiver la correction de cette session ?')):
            return
        from . import results
        folder=self.folder
        try:
            path=Path(core.read(folder/'publication.json')['path'])
            results.archive_current(path.parent,folder.name)
            self.archive_result.hide()
            self.say(tr('Correction archivée.'))
        except (OSError,ValueError,KeyError) as exc:
            self.question(tr('Action refusée'),tr(str(exc)))

    def open_results(self):
        if not self.folder or not self.folder.is_dir():
            return
        try:
            ok=core.read(self.folder/'etat.json').get('ok')
        except (OSError,ValueError,KeyError,TypeError):
            ok=False
        target=next(self.folder.rglob('*_GRAVURE_ADAPTATIVE_*_REPORT.json'),None) if ok else None
        try:
            publication=self.folder/'publication.json'
            if ok and publication.is_file():
                info=core.read(publication)
                archive=info.get('archive')
                path=Path(archive or info.get('destination') or info['path'])
                marker=path/'unda-publication.json'
                if marker.is_file() and core.read(marker).get('session')==self.folder.name:
                    reveal(path)
                    return
            session_result=self.folder/'session-result.json'
            if ok and session_result.is_file():
                path=Path(core.read(session_result)['path'])
                if path.is_dir():
                    reveal(path)
                    return
            reveal(target.parent if target else self.folder)
        except (OSError,GLib.Error):
            self.say(tr('Ouverture du dossier refusée'))

    def sessions(self):
        d=Gtk.Dialog(title=tr('Sessions locales'),transient_for=self,modal=True)
        d.set_default_size(610,400)
        d.get_content_area().set_border_width(12)
        d.get_content_area().set_spacing(12)
        d.add_button(tr('Fermer'),Gtk.ResponseType.CLOSE)
        d.add_button(tr('Retours ZIP'),1)
        d.add_button(tr('Dossier'),2)
        d.add_button(tr('Nouvel essai'),3)
        d.add_button(tr('Réexporter'),4)
        entries=list(session.recent())
        items=Gtk.ListBox()
        for folder,info,state in entries:
            row=box(gap=4)
            row.set_border_width(10)
            row.add(label(folder.name[6:8]+'/'+folder.name[4:6]+'/'+folder.name[:4]+'  '+folder.name[9:11]+':'+folder.name[11:13]
                          +'  ·  '+board_name(info['board'])+' · '+tr('Face')+' '+info['face'].upper(),'step'))
            row.add(label(tr(state['phase'])))
            items.add(row)
        pane=Gtk.ScrolledWindow()
        pane.add(items if entries else label(tr('Aucune session enregistrée.')))
        d.get_content_area().pack_start(pane,True,True,0)
        d.show_all()
        if entries:items.select_row(items.get_row_at_index(0))
        answer=d.run()
        row=items.get_selected_row()
        pos=row.get_index() if row else None
        d.destroy()
        if answer==1:reveal(core.DATA/'retours')
        elif pos is not None:
            folder,info,_=entries[pos]
            if answer==2:reveal(folder)
            if answer==3:self.import_file(core.DATA/'kits'/info['pin']/'source.zip',info)
            if answer==4:self.task(lambda:session.archive(folder),lambda p:self.say(tr('Retour vérifié · ')+p.name),tr('Export local…'))

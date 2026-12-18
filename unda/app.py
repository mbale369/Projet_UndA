"""UndA · poste opérateur hors ligne, GTK 3."""
import os,sys,threading,math,subprocess,shutil
from pathlib import Path
from . import core, bridge, session, power, workflow, control
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk,GLib,Gio
from . import preferences as prefs, settings, ports, style
from .i18n import tr

CSS=b"""
#unda-dialog, #unda-dialog > box, #unda-body {background-color:#23282e; background-image:none;}
#unda-dialog #message, #unda-dialog #title, #unda-dialog checkbutton label {color:#f2f4f6; text-shadow:none;}
#unda-dialog #fine {color:#cfdae4;}

headerbar {background:#1b1b1d;border:none;}
window, dialog {background:linear-gradient(to bottom right,#292a2c,#101011);color:#e8e6df;}
label {color:#e8e6df;font: 16px Sans;}
#brand {font: bold 30px Sans;letter-spacing:2px;}
#badge {color:#adcaff;font:bold 12px Sans;letter-spacing:1px;}
#title {font:bold 24px Sans;}
#fine {color:#bac3cc;font:14px Sans;}
#warning {color:#ffe4b5;font:15px Sans;}
#panel {background:linear-gradient(to bottom right,rgba(55,61,70,.56),rgba(25,26,29,.78));border:1px solid #49515b;border-radius:18px;padding:20px;}
button,combobox button {background:#282b30;border:1px solid #484f58;color:#eee;border-radius:10px;padding:10px 15px;box-shadow:none;text-shadow:none;}
button:hover {background:#363f4e;}
button:focus {border-color:#c4dfff;}
button:disabled {opacity:.52;}
#action {background:linear-gradient(#bcd9ff,#83b5fa);border:1px solid #c4dfff;}
#action label {color:#101011;font-weight:bold;}
#action:hover {background:linear-gradient(#cfe4ff,#93c0ff);}
#action:focus {border-color:#ffe4b5;box-shadow:0 0 0 2px #d8a45d;}
#drop {background:rgba(100,156,240,.06);border:1px dashed #719bd4;padding:11px;}
#drop:hover {background:rgba(100,156,240,.16);}
#drop:focus {border-color:#c4dfff;box-shadow:0 0 0 2px #d8a45d;}
#status {color:#c4dfff;}
#port_note {color:#adb8c1;}
menu, menuitem, list, row, treeview, entry {background:#25272a;color:#f2f5f7;}
menuitem:hover,row:selected {background:#435671;}
scrollbar slider {background:#3a3f47;border-radius:6px;}
scrollbar slider:hover {background:#5a6470;}
"""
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

def reveal(folder):
    folder.mkdir(exist_ok=True,parents=True)
    Gio.AppInfo.launch_default_for_uri(folder.as_uri(),None)

class App(Gtk.Window):
    def __init__(self):
        super().__init__(title='UndA')
        self.set_default_size(700,670)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_from_file(str(core.ROOT/'unda/icon.svg'))
        self.provider=provider=Gtk.CssProvider()
        self.gtk=Gtk.Settings.get_default()
        self.desktop=style.desktop()
        self.gtk.connect('notify::gtk-theme-name',self.appearance)
        self.gtk.connect('notify::gtk-application-prefer-dark-theme',self.appearance)
        if self.desktop:self.desktop.connect('changed::color-scheme',self.appearance)
        self.appearance()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,800)
        self.busy=False
        self.pin=None
        self.folder=None
        self.stop=threading.Event()
        self.connect('delete-event',self.close_request)
        self.connect('destroy',lambda *_:Gtk.main_quit())
        scroll=Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        self.add(scroll)
        outer=box(gap=6)
        outer.set_border_width(12)
        scroll.add(outer)
        head=box(True)
        head.pack_start(label('UndA','brand'),True,True,0)
        self.history=button('Sessions',self.sessions)
        head.add(self.history)
        self.gear=button(tr('Réglages'),self.configure)
        head.add(self.gear)
        head.add(button(tr('Guide'),lambda:Gio.AppInfo.launch_default_for_uri((core.ROOT/'docs'/('guide.html' if prefs.language()=='fr' else 'guide-en.html')).as_uri(),None)))
        outer.add(head)
        self.supply=None
        self.power_guard=power.LowBattery()
        self.alert_key=None
        self.battery=label()
        outer.add(self.battery)
        transport=box(True,6)
        self.pause_button=button('Ⅱ  Pause',self.pause_job)
        self.play_button=button('▶  Play',self.resume_job,'action')
        self.motion=label()
        transport.add(self.pause_button)
        transport.add(self.play_button)
        transport.pack_start(self.motion,True,True,0)
        outer.add(transport)
        self.update_control()
        self.motion_timer=GLib.timeout_add(200,self.update_control)
        self.connect('destroy',lambda *_:GLib.source_remove(self.motion_timer))
        self.panel=box(gap=8)
        self.panel.set_name('panel')
        outer.pack_start(self.panel,True,True,0)
        self.kit=label(tr('01   /   IMPORT LOCAL'),'badge')
        self.panel.add(self.kit)
        self.canvas=Gtk.Image()
        self.canvas.set_size_request(140,58)
        self.draw()
        self.panel.pack_start(self.canvas,True,True,0)
        self.drop=button(tr('Déposer un ZIP ici ou cliquer pour ouvrir'),self.choose,'drop')
        self.panel.add(self.drop)
        self.controls=box(gap=7)
        self.panel.add(self.controls)
        self.controls.set_no_show_all(True)
        self.row=box(True)
        self.controls.add(self.row)
        self.board=Gtk.ComboBoxText()
        self.board.connect('changed',self.board_changed)
        self.row.pack_start(self.board,True,True,0)
        self.face=Gtk.ComboBoxText()
        self.face.connect('changed',self.refresh)
        self.row.add(self.face)
        self.steps=button(tr('Étapes'),self.show_steps)
        self.row.add(self.steps)
        self.grid=label('','title')
        self.controls.add(self.grid)
        self.frame=label()
        self.controls.add(self.frame)
        self.action=button(tr('Préparer UGS'),self.prepare,'action')
        self.controls.add(self.action)
        self.status=label(tr('Kits FIKA V2 et V3 R4 ou compacts 0,10–0,18 / 0,12–0,18 / 0,12–0,24, et format UndA v1.'))
        self.status.set_name('status')
        self.status.set_selectable(True)
        outer.add(self.status)
        self.port_note=label()
        self.port_note.set_name('port_note')
        self.port_note.set_selectable(True)
        outer.add(self.port_note)
        self.port_busy=False
        if prefs.invalid:self.status.set_text(tr('Réglages invalides, valeurs par défaut utilisées.'))
        self.cancel=button(tr('Interrompre le suivi'),self.cancel_task)
        self.cancel.set_no_show_all(True)
        outer.add(self.cancel)
        self.results=button(tr('Ouvrir les résultats'),self.open_results)
        self.results.set_no_show_all(True)
        outer.add(self.results)
        self.archive_result=button(tr('Fin de gravure · archiver'),self.archive_workflow_result)
        self.archive_result.set_no_show_all(True)
        outer.add(self.archive_result)
        self.warning=label(tr('Palpage et usinage manuels dans UGS. Avant un fichier déjà corrigé, effacer la carte de hauteur et désactiver Apply.'),'warning')
        outer.add(self.warning)
        outer.reorder_child(self.warning,2)
        self.drag_dest_set(Gtk.DestDefaults.ALL,[],Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect('drag-data-received',self.dragged)
        self.show_all()
        self.poll_port()
        self.poll_power()
        self.power_timer=GLib.timeout_add_seconds(5,self.poll_power)
        self.connect('destroy',lambda *_:GLib.source_remove(self.power_timer))
        self.timer=GLib.timeout_add_seconds(5,self.poll_port)
        self.connect('destroy',lambda *_:GLib.source_remove(self.timer))

    def update_control(self):
        state=control.link.state()
        self.pause_button.set_sensitive(state=='RUN')
        self.play_button.set_sensitive(state=='HELD' and not getattr(self.supply,'low',False))
        self.motion.set_name('warning' if state in ('FAULT','LOST','STALE','SAVE_ERROR') else 'fine')
        self.motion.set_text(tr(control.LABELS.get(state,'Contrôle indisponible')))
        return True

    def pause_job(self):
        control.link.request('PAUSE',control.link.snapshot)
        self.update_control()

    def resume_job(self):
        token=control.link.snapshot
        if self.ask(tr('Relancer la broche et les axes ? Vérifier la zone libre, le même outil et le repère inchangé.')):
            if not control.link.request('PLAY',token):
                self.status.set_text(tr('Reprise refusée · vérifier UGS'))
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
        self.battery.set_name('warning' if self.low_power else 'fine')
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
        area.add(label(self.board.get_active_id()+' · '+self.face.get_active_id().upper(),'title'))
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
                self.status.set_text(tr('Repère enregistré')+' · '+step)
            except (OSError,ValueError,KeyError):
                self.status.set_text(tr('Échec de sauvegarde'))
        dialog.destroy()

    def appearance(self,*_):
        self.provider.load_from_data(CSS+(style.LIGHT if style.light(self.gtk,self.desktop) else b''))

    def poll_port(self):
        if self.port_busy:return True
        self.port_busy=True
        def show(device):
            self.port_busy=False
            self.port_note.set_text(settings.summary(device))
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
            self.status.set_text(tr('Réglages enregistrés'))

    def translate(self):
        self.steps.set_label(tr('Étapes'))
        self.poll_power()
        self.gear.set_label(tr('Réglages'))
        self.warning.set_text(tr('Palpage et usinage manuels dans UGS. Avant un fichier déjà corrigé, effacer la carte de hauteur et désactiver Apply.'))
        if self.pin:
            self.drop.set_label(tr('Changer de kit'))
            old=self.face.get_active_id()
            self.board_changed()
            self.face.set_active_id(old)
            self.refresh()
        else:
            self.kit.set_text(tr('01   /   IMPORT LOCAL'))
            self.drop.set_label(tr('Déposer un ZIP ici ou cliquer pour ouvrir'))


    def draw(self):
        from gi.repository import GdkPixbuf
        nx,ny=11,10
        if self.pin and self.face.get_active_id():
            nx,ny=core.shape(self.selection()[1])
        nx,ny=min(nx,48),min(ny,32)
        dots=''.join(f'<circle cx="{15+210*i/(nx-1)}" cy="{12+108*j/(ny-1)}" r="{min(2.45,68/ny,102/nx)}"/>' for i in range(nx) for j in range(ny))
        svg=f"""<svg xmlns="http://www.w3.org/2000/svg" width="270" height="114" viewBox="0 0 310 130">
        <defs><linearGradient id="glass" x2=".86" y2=".76">
        <stop stop-color="#c4dfff" stop-opacity=".48"/><stop offset=".6" stop-color="#649cf0" stop-opacity=".16"/><stop offset="1" stop-color="#101820" stop-opacity=".45"/></linearGradient></defs>
        <g transform="translate(54 6) skewX(-19) scale(1 .8)">
        <rect width="240" height="133" y="12" rx="9" fill="#15191e" stroke="#9caec3"/>
        <rect width="240" height="133" y="6" rx="9" fill="url(#glass)" stroke="#649cf0"/>
        <rect width="240" height="133" rx="9" fill="url(#glass)" stroke="#c4dfff"/>
        <g fill="#c4dfff">{dots}</g></g></svg>"""
        loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(*((138,58) if self.pin else (270,114)))
        loader.write(svg.encode())
        loader.close()
        self.canvas.set_from_pixbuf(loader.get_pixbuf())

    def close_request(self,*_):
        if self.busy:
            self.status.set_text(tr('Tâche en cours. Terminer le suivi avant de quitter.'))
        if not self.busy and control.link.state() in ('RUN','STOPPING','SPINDLE','HELD','RESUMING','WAIT'):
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
        area.add(label(text,'message'))
        choice=Gtk.CheckButton(label=tr('Activer Pause et Play pour cette session'))
        if optional:
            area.add(choice)
            area.add(label(tr('GRBL 1.1 et broche horaire pilotée requis. Pause automatique sous 60 % hors secteur. Laisser décoché pour le suivi seul.'),'fine'))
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
        self.status.set_text(tr(caption))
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
                self.status.set_text(tr('Action refusée · ')+tr(error)[:360])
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
        else:self.status.set_text(tr('Choisir une seule archive locale, hors tâche active.'))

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
        self.archive_result.hide()
        self.kit.set_text(tr('01   /   IMPORT LOCAL'))
        self.drop.set_label(tr('Déposer un ZIP ici ou cliquer pour ouvrir'))
        self.draw()
        def loaded(value):
            self.pin,title,self.boards=value
            self.kit_title=title
            self.drop.set_label(tr('Changer de kit'))
            self.board.remove_all()
            for key in self.boards:self.board.append(key,key.replace('_FINAL','').replace('_',' '))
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
        self.kit.set_text(self.kit_title+'    /    '+mode)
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
        self.draw()
        self.action.set_label(tr('Préparer la face {} et ouvrir UGS').format(self.face.get_active_id().upper()))
        ok=core.trusted(self.pin)
        if self.pin not in core.PINS:
            info=core.read(core.DATA/'kits'/self.pin/'unda.json')['boards'][self.board.get_active_id()][self.face.get_active_id()]
            self.frame.set_text(self.frame.get_text()+' · '+info['orientation']+' · '+info['origin'])
        self.action.set_sensitive(ok)
        self.status.set_text(tr('Vérifier la carte et la face. UGS doit être fermé.') if ok else tr('Aperçu uniquement · empreinte de confiance manquante.'))
        self.results.hide()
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
                self.status.set_text(tr(error))
                self.question(tr('Préparation bloquée'),tr(error))
                return
            self.status.set_text(tr('Vérifier la carte et la face. UGS doit être fermé.'))
            self.port_note.set_text(settings.summary(device))
            if device.state=='denied' and prefs.current['prompt']:
                def after(text):
                    self.status.set_text(text)
                    self.poll_port()
                settings.request(self,device,after)
                return
            if device.state in ('denied','busy','multiple','invalid'):
                self.status.set_text(settings.summary(device))
                return
            if device.state!='ready' and not self.ask(settings.summary(device)+'\n'+tr('Ouvrir hors connexion, sans palpage ?')):
                return
            self.launch()

        self.task(inspect_launch,checked,tr('Vérification du port…'))

    def launch(self):
        board,face=self.board.get_active_id(),self.face.get_active_id()
        msg=tr('Confirmer la fin de la face A, le retournement et le nouveau repère.') if face=='b' else tr('Confirmer la carte et le repère de la face A.')
        if self.pin not in core.PINS or core.identity is None:msg+=' '+tr('Capture seule, sans correction.')
        title=tr('Préparer la face {}').format(face.upper())
        details=board+' · '+self.grid.get_text()+'\n\n'+msg+'\n'+tr('Face vierge, sonde sur outil. UGS fermé. Un relevé neuf sera nécessaire.')+'\n\n'+tr('UndA va appliquer le profil et ouvrir le fichier dans UGS. Aucun palpage ni usinage ne démarre ici.')
        confirmed,controls=self.question(title,details,tr('Ouvrir UGS'),control.AGENT.is_file())
        if not confirmed:
            self.status.set_text(tr('Préparation annulée'))
            return
        self.poll_power()
        if self.low_power:
            self.status.set_text(tr('Préparation bloquée · batterie faible'))
            return
        self.results.hide()
        self.archive_result.hide()
        self.folder=None
        def notify(text):
            GLib.idle_add(self.status.set_text,tr(text))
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
            self.status.set_text(text)
            self.results.set_label(tr('Ouvrir les résultats') if ok else tr('Ouvrir la session'))
            self.results.show()
            self.archive_result.set_visible(ok and (self.folder/'publication.json').is_file())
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
            self.status.set_text(tr('Correction archivée.'))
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
            self.status.set_text(tr('Ouverture du dossier refusée'))

    def sessions(self):
        d=Gtk.Dialog(title=tr('Sessions locales'),transient_for=self,modal=True)
        d.set_default_size(570,380)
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
            row.add(label(folder.name[:15]+'   '+info['board']+' / '+info['face'].upper(),'badge'))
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
            if answer==4:self.task(lambda:session.archive(folder),lambda p:self.status.set_text(tr('Retour vérifié · ')+p.name),tr('Export local…'))

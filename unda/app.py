"""UndA · poste opérateur hors ligne, GTK 3."""
import os,sys,threading,math,subprocess,shutil
from pathlib import Path
from . import core, bridge, session
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk,GLib,Gio
from . import preferences as prefs, settings, ports, style
from .i18n import tr

CSS=b"""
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
#drop {background:rgba(100,156,240,.06);border:1px dashed #719bd4;padding:11px;}
#drop:hover {background:rgba(100,156,240,.16);}
menu, menuitem, list, row, treeview, entry {background:#25272a;color:#f2f5f7;}
menuitem:hover,row:selected {background:#435671;}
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
        super().__init__(title=tr('UndA • Atelier de palpage'))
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
        outer=box(gap=10)
        outer.set_border_width(16)
        scroll.add(outer)
        head=box(True)
        head.pack_start(label('UndA','brand'),True,True,0)
        self.history=button('Sessions',self.sessions)
        head.add(self.history)
        self.gear=button(tr('Réglages'),self.configure)
        head.add(self.gear)
        head.add(button(tr('Guide'),lambda:Gio.AppInfo.launch_default_for_uri((core.ROOT/'docs'/('guide.html' if prefs.language()=='fr' else 'guide-en.html')).as_uri(),None)))
        outer.add(head)
        self.panel=box(gap=8)
        self.panel.set_name('panel')
        outer.pack_start(self.panel,True,True,0)
        self.kit=label(tr('01   /   IMPORT LOCAL'),'badge')
        self.panel.add(self.kit)
        self.canvas=Gtk.Image()
        self.canvas.set_size_request(200,114)
        self.draw()
        self.panel.pack_start(self.canvas,True,True,0)
        self.drop=button(tr('Déposer un ZIP ici ou cliquer pour ouvrir'),self.choose,'drop')
        self.panel.add(self.drop)
        self.controls=box()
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
        self.grid=label('','title')
        self.controls.add(self.grid)
        self.frame=label()
        self.controls.add(self.frame)
        self.action=button(tr('Préparer UGS'),self.prepare,'action')
        self.controls.add(self.action)
        self.status=label(tr('Kits FIKA V2 et V3 R4 ou format UndA v1. Les données restent sur ce poste.'))
        outer.add(self.status)
        self.port_note=label()
        outer.add(self.port_note)
        self.port_busy=False
        if prefs.invalid:self.status.set_text(tr('Réglages invalides, valeurs par défaut utilisées.'))
        self.cancel=button(tr('Interrompre le suivi'),self.cancel_task)
        self.cancel.set_no_show_all(True)
        outer.add(self.cancel)
        self.results=button(tr('Ouvrir les résultats'),self.open_results)
        self.results.set_no_show_all(True)
        outer.add(self.results)
        self.warning=label(tr('Palpage et usinage manuels dans UGS. Avant un fichier déjà corrigé, effacer la carte de hauteur et désactiver Apply.'),'warning')
        outer.add(self.warning)
        outer.reorder_child(self.warning,2)
        self.drag_dest_set(Gtk.DestDefaults.ALL,[],Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect('drag-data-received',self.dragged)
        self.show_all()
        self.poll_port()
        self.timer=GLib.timeout_add_seconds(5,self.poll_port)
        self.connect('destroy',lambda *_:GLib.source_remove(self.timer))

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
        self.set_title(tr('UndA • Atelier de palpage'))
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
        loader.write(svg.encode())
        loader.close()
        self.canvas.set_from_pixbuf(loader.get_pixbuf())

    def close_request(self,*_):
        if self.busy:
            self.status.set_text(tr('Tâche en cours. Terminer le suivi avant de quitter. UndA ne commande pas la machine.'))
        return self.busy

    def ask(self,text):
        dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,
                                 buttons=Gtk.ButtonsType.CANCEL,text=text)
        dialog.add_button(tr('Confirmer'),Gtk.ResponseType.OK)
        result=dialog.run()
        dialog.destroy()
        return result==Gtk.ResponseType.OK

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
        self.controls.hide()
        self.results.hide()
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

    def prepare(self):
        def checked(device):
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

        self.task(lambda:ports.inspect(prefs.current['port']),checked,tr('Vérification du port…'))

    def launch(self):
        board,face=self.board.get_active_id(),self.face.get_active_id()
        msg=tr('Confirmer la fin de la face A, le retournement et le nouveau repère.') if face=='b' else tr('Confirmer la carte et le repère de la face A.')
        if self.pin not in core.PINS or core.identity is None:msg+=' '+tr('Capture seule, sans correction.')
        if not self.ask(board+' · '+face.upper()+'\n'+msg+'\n'+tr('Face vierge, sonde sur outil. UGS fermé. Un relevé neuf sera nécessaire.')):return
        self.results.hide()
        def notify(text):
            GLib.idle_add(self.status.set_text,tr(text))
        def done(result):
            self.folder,status,ok=result
            self.status.set_text(tr(status)+tr(' · Retour enregistré localement.'))
            self.results.set_label(tr('Ouvrir les résultats') if ok else tr('Ouvrir la session'))
            self.results.show()
        self.task(lambda:session.execute(self.pin,board,face,notify,self.stop),done,tr('Préparation du profil et du journal…'))

    def open_results(self):
        target=next(self.folder.rglob('*_GRAVURE_ADAPTATIVE_*_REPORT.json'),None) if core.read(self.folder/'etat.json')['ok'] else None
        reveal(target.parent if target else self.folder)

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

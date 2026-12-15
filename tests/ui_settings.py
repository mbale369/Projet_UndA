import os,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
for key in ('LC_ALL','LC_MESSAGES','LANGUAGE'):
    os.environ.pop(key,None)
os.environ.update(HOME=tmp.name,XDG_CONFIG_HOME=tmp.name,LANG='en_US.UTF-8')
from unda.app import App,Gtk,Gdk,GLib,prefs,settings
a=App()
def wait():
    deadline=time.time()+15
    while time.time()<deadline:
        while Gtk.events_pending():Gtk.main_iteration()
        if not a.busy:
            time.sleep(.2)
            while Gtk.events_pending():Gtk.main_iteration()
            return
        time.sleep(.05)
    raise TimeoutError()
def shot(w,n):
    wait()
    win=w.get_window()
    pix=Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height())
    if os.getenv('UNDA_PREVIEW'):pix.savev(str(Path(os.environ['UNDA_PREVIEW'])/(n+'.png')),'png',[],[])
assert a.get_title()=='UndA' and a.gear.get_label()=='Settings'
assert 'Drop a ZIP' in a.drop.get_label()
if len(sys.argv)>1:
    a.import_file(Path(sys.argv[1]))
    wait()
    a.face.set_active_id('b')
def edit(theme,lang):
    def accept():
        dialog=next(w for w in Gtk.Window.list_toplevels() if isinstance(w,settings.Preferences))
        dialog.theme.set_active_id(theme)
        dialog.lang.set_active_id(lang)
        dialog.limit.set_value(55)
        dialog.timeout.set_value(120)
        dialog.response(Gtk.ResponseType.OK)
    GLib.timeout_add(250,accept)
    a.configure()
    wait()
    assert prefs.load()[0]['theme']==theme and prefs.load()[0]['history']==55
edit('light','en')
assert a.gear.get_label()=='Settings'
if len(sys.argv)>1:assert a.face.get_active_id()=='b' and 'side B' in a.action.get_label() and 'Mode capture' not in a.kit.get_text()
shot(a,'light')
d=settings.Preferences(a)
shot(d,'settings')
d.book.set_current_page(1)
shot(d,'port')
d.destroy()
edit('dark','fr')
shot(a,'dark')
assert a.gear.get_label()=='Réglages' and a.get_title()=='UndA'
edit('system','system')
assert prefs.language()=='en' and a.gear.get_label()=='Settings'
assert a.get_title()=='UndA'
print('GTK FR EN light dark system OK')

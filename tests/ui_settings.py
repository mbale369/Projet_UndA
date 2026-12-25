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
def luminance(rgb):
    def linear(c):
        v=c/255
        return v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4
    return sum(w*linear(c) for w,c in zip((0.2126,0.7152,0.0722),rgb))

def assert_contrast(widget, minimum=7):
    top=widget.get_toplevel()
    x,y=widget.translate_coordinates(top,0,0)
    w,h=widget.get_allocated_width(),widget.get_allocated_height()
    pix=Gdk.pixbuf_get_from_window(top.get_window(),x,y,w,h)
    data=pix.get_pixels()
    # Gradients have no dominant background colour: use the worst of the corners.
    at=lambda i,j:data[j*pix.get_rowstride()+i*pix.get_n_channels():][:3]
    corners=[at(i,j) for i in (0,w-1) for j in (0,h-1)]
    c=widget.get_style_context().get_color(widget.get_state_flags())
    fg=bytes(round(v*255) for v in (c.red,c.green,c.blue))
    def contrast(bg):
        low,high=sorted(map(luminance,(fg,bg)))
        return (high+.05)/(low+.05)
    bg=min(corners,key=contrast)
    ratio=contrast(bg)
    print(widget.get_name(),fg.hex(),bg.hex(),round(ratio,2))
    assert ratio>=minimum,(widget.get_name(),ratio)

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
for widget in (a.status,a.warning,a.port_note,a.kit,a.drop.get_child(),a.motion,a.battery):
    assert_contrast(widget)
if a.pin:
    for widget in (a.grid,a.frame,a.action.get_child()):
        assert_contrast(widget)
d=settings.Preferences(a)
shot(d,'settings')
def readable(page):
    d.book.set_current_page(page)
    wait()
    labels=[w for w in d.book.get_nth_page(page).get_children() if isinstance(w,Gtk.Label)]
    assert len(labels)>=2
    for widget in labels:assert_contrast(widget)
readable(0)
readable(1)
shot(d,'probing')
assert d.controls.get_active()
readable(2)
shot(d,'port')
assert_contrast(d.notice)
assert_contrast(d.hint)
d.binary.grab_focus()
wait()
assert d.binary.is_focus() and not d.hint.get_visible()
d.port.grab_focus()
wait()
assert d.hint.get_visible()
d.binary.set_text('/tmp/ugsplatform')
assert not d.hint.get_visible()
d.binary.set_text('')
assert d.hint.get_visible()
d.destroy()
edit('dark','fr')
shot(a,'dark')
assert a.gear.get_label()=='Réglages' and a.get_title()=='UndA'
edit('system','system')
assert prefs.language()=='en' and a.gear.get_label()=='Settings'
assert a.get_title()=='UndA'
# Previewing a theme then cancelling restores the previous one.
def preview_then_cancel():
    dialog=next(w for w in Gtk.Window.list_toplevels() if isinstance(w,settings.Preferences))
    dialog.theme.set_active_id('light')
    assert a.tokens['bg']=='#efede7'
    dialog.response(Gtk.ResponseType.CANCEL)
edit('dark','en')
GLib.timeout_add(250,preview_then_cancel)
a.configure()
assert prefs.current['theme']=='dark' and a.tokens['bg']=='#101011' and prefs.load()[0]['theme']=='dark'
print('GTK FR EN light dark system OK')

from unittest.mock import patch
for mode in ('dark','light'):
    edit(mode,'en')
    prefs.current['controls']=mode=='dark'
    checked=[]
    def inspect_question():
        dialog=next(w for w in Gtk.Window.list_toplevels() if w.get_name()=='unda-dialog')
        body=dialog.get_content_area()
        try:
            for widget in body.get_children():
                if isinstance(widget,Gtk.Label):
                    assert_contrast(widget)
                    checked.append(widget.get_text())
                if isinstance(widget,Gtk.Box) and any(isinstance(c,Gtk.Switch) for c in widget.get_children()):
                    # Monitoring follows the saved preference, on by default.
                    text,switch=widget.get_children()
                    assert switch.get_active()==(mode=='dark')
                    assert_contrast(text)
                    checked.append('switch')
            shot(dialog,'confirm-'+mode)
        finally:
            dialog.response(Gtk.ResponseType.CANCEL)
        return False
    GLib.timeout_add(300,inspect_question)
    with patch.object(a,'task') as task:
        a.launch()
        task.assert_not_called()
    assert len(checked)==4 and 'switch' in checked and 'Prepare side B' in checked[0] and 'UGS' in checked[1]
print('Confirmation dialogs and cancellation OK')

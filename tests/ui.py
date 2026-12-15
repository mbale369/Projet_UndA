import tempfile,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
home=tempfile.TemporaryDirectory()
os.environ['HOME']=home.name
from unda.app import App,Gtk,Gdk,GLib
a=App()
def wait():
    end=time.time()+15
    while time.time()<end:
        while Gtk.events_pending():Gtk.main_iteration()
        time.sleep(.02)
        if not a.busy:
            time.sleep(.2)
            while Gtk.events_pending():Gtk.main_iteration()
            return
    raise TimeoutError()
def shot(n):
    wait()
    win=a.get_window()
    pix=Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height())
    if os.getenv('UNDA_PREVIEW'):pix.savev(str(Path(os.environ['UNDA_PREVIEW'])/(n+'.png')),'png',[],[])
shot('initial')
for name in sys.argv[1:]:
    a.import_file(Path(name))
    wait()
    assert a.pin and a.action.get_visible(),a.status.get_text()
    for i,expected in enumerate(('110','132')):
        a.board.set_active(i)
        for j in range(2):
            a.face.set_active(j)
            assert expected in a.grid.get_text() and a.action.get_sensitive()
            print(a.kit.get_text(),a.board.get_active_id(),a.face.get_active_id(),a.grid.get_text())
    a.resize(660,610)
    shot('kit')

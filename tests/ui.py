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

if a.pin:
    from unittest.mock import patch
    from unda import core,power,workflow
    board,face=a.board.get_active_id(),a.face.get_active_id()
    stages=workflow.stages(a.pin,board,face,a.selection()[0])
    assert [s[:2] for s in stages]==[f'{i:02}' for i in range(11)]
    def save_step():
        for w in Gtk.Window.list_toplevels():
            if isinstance(w,Gtk.Dialog) and w.get_visible():
                combo=next(c for c in w.get_content_area().get_children() if isinstance(c,Gtk.ComboBoxText))
                combo.set_active(4)
                w.response(Gtk.ResponseType.OK)
                return False
        return True
    GLib.timeout_add(50,save_step)
    a.steps.clicked()
    assert a.current_step==stages[4]
    with patch.object(power,'inspect',return_value=power.Supply(59,'Discharging',False)),patch('subprocess.Popen') as alert:
        a.poll_power()
        assert not a.low_power and not alert.called
        a.power_guard.since-=6
        a.poll_power()
        a.poll_power()
        assert a.low_power and alert.call_count==1
        with patch.object(power,'inspect',return_value=power.Supply(42,'Discharging',True)):
            a.poll_power()
            assert not a.low_power and a.alert_key is None and alert.call_count==1
        data=core.read(core.DATA/'repères'/a.pin/board/face/'battery.json')
        assert data['step']==stages[4] and not data['resumable']

from unda import control,power
from unittest.mock import patch
link=control.link
assert not a.pause_button.get_sensitive() and not a.play_button.get_sensitive()
a.supply=power.Supply(65,'Charging',True)
link.received=time.monotonic()
link.status='RUN'
link.snapshot='RUN 9'
a.update_control()
assert a.pause_button.get_sensitive() and not a.play_button.get_sensitive()
a.pause_button.clicked()
assert link.command(a.supply)=='PAUSE 9'
link.status='HELD'
link.snapshot='HELD 9 XYZ'
a.update_control()
assert a.play_button.get_sensitive() and not a.pause_button.get_sensitive()
with patch.object(a,'ask',return_value=False):
    a.play_button.clicked()
    assert link.command(a.supply)=='STATE'
with patch.object(a,'ask',return_value=True):
    a.play_button.clicked()
    assert link.command(a.supply)=='PLAY 9'
print('Pause and Play UI OK')

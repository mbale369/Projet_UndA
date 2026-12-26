import tempfile,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
home=tempfile.TemporaryDirectory()
os.environ.update(HOME=home.name,XDG_CONFIG_HOME=home.name)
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
def shot(n,window=None):
    if window is None:wait()
    win=(window or a).get_window()
    pix=Gdk.pixbuf_get_from_window(win,0,0,win.get_width(),win.get_height())
    if os.getenv('UNDA_PREVIEW'):pix.savev(str(Path(os.environ['UNDA_PREVIEW'])/(n+'.png')),'png',[],[])
def turned(orientation):
    # The size change comes back from the display a little later.
    end=time.time()+5
    while a.columns.get_orientation()!=orientation and time.time()<end:
        while Gtk.events_pending():Gtk.main_iteration()
        time.sleep(.02)
    return a.columns.get_orientation()==orientation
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
            assert a.map.node(a.map.settings['maxX'],a.map.settings['maxY'])[0]>1
            print(a.kit.get_text(),a.board.get_active_id(),a.face.get_active_id(),a.grid.get_text())
    a.resize(660,610)
    wait()
    assert turned(Gtk.Orientation.VERTICAL)
    shot('kit')
    a.resize(920,700)
    wait()
    assert turned(Gtk.Orientation.HORIZONTAL)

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

from unda import control,core,power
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
assert not a.play_button.get_sensitive() and not a.pause_button.get_sensitive()
link.status='PARKED'
link.saved=None
link.snapshot='PARKED 9 XYZ'
a.update_control()
assert not a.play_button.get_sensitive()
link.saved=True
a.update_control()
assert a.play_button.get_sensitive() and not a.pause_button.get_sensitive()
with patch.object(a,'ask',return_value=False):
    a.play_button.clicked()
    assert link.command(a.supply)=='STATE'
with patch.object(a,'ask',return_value=True):
    a.play_button.clicked()
    assert link.command(a.supply)=='PLAY 9'
assert a.transport.get_visible()
link.status='OFF'
a.update_control()
assert not a.transport.get_visible()
print('Pause and Play UI OK')

if a.pin:
    # Live map: positions drive the drawing, a refused scan marks its nodes.
    from unda import bridge
    raw,s=a.selection()
    nx,ny=core.shape(s)
    grid=[(min(s['maxX'],s['minX']+i*s['stepResolution']),min(s['maxY'],s['minY']+j*s['stepResolution'])) for j in range(ny) for i in range(nx)]
    a.busy=True
    a.progress(bridge.Progress('Fichier confirmé par UGS','start',s,source=raw))
    half=len(grid)//2
    for n,point in enumerate(grid[:half],1):
        a.progress(bridge.Progress(f'Palpage · {n} / {len(grid)}','point',s,[point],n,raw))
    assert len(a.map.measured)==half and a.gauge.get_visible() and str(half) in a.grid.get_text()
    a.busy=False;shot('live');a.busy=True
    for n,point in enumerate(grid[half:],half+1):
        a.progress(bridge.Progress(f'Palpage · {n} / {len(grid)}','point',s,[point],n,raw))
    assert len(a.map.measured)==len(grid)
    a.progress(bridge.Progress('Points suspects','refused',s,[grid[nx*3+4]],source=raw))
    assert a.map.suspects=={(4,3)}
    a.busy=False;shot('refused');a.busy=True
    a.progress(bridge.Progress(f'Palpage · 1 / {len(grid)}','point',s,[grid[0]],1,raw))
    assert len(a.map.measured)==1 and not a.map.suspects
    a.busy=False
    # One click restores the latest session after a restart.
    core.attempt(a.pin,a.board.get_active_id(),'b')
    b=App()
    assert b.resume.get_visible() and 'B' in b.resume.get_label()
    b.resume.clicked()
    a,old=b,a
    wait()
    assert a.pin==old.pin and a.face.get_active_id()=='b' and not a.resume.get_visible()
    print('Live map and resume OK')

# Diagnostics: one click with a single stick, readable fallback otherwise.
import zipfile
from unda import diagnostic
stick=Path(home.name)/'CLE'
stick.mkdir()
def finished():
    end=time.time()+15
    while a.diagnosing and time.time()<end:
        while Gtk.events_pending():Gtk.main_iteration()
        time.sleep(.02)
    assert not a.diagnosing and a.diagnose_button.get_sensitive()
def answer(code):
    def reply():
        for w in Gtk.Window.list_toplevels():
            if isinstance(w,Gtk.Dialog) and w.get_visible():
                w.response(code) if isinstance(code,int) else code(w)
                return False
        return True
    GLib.timeout_add(300,reply)
def descend(w):
    yield w
    if isinstance(w,Gtk.Container):
        for c in w.get_children():yield from descend(c)
def save_on_stick(dialog):
    shot('diagnostic_choix',dialog)
    next(w for w in descend(dialog) if isinstance(w,Gtk.ComboBoxText)).set_active_id('far')
    next(w for w in descend(dialog) if isinstance(w,Gtk.Button) and 'CLE' in (w.get_label() or '')).clicked()
here=[diagnostic.Stick(stick,'CLE',9**9,True)]
with patch.object(diagnostic,'sticks',return_value=here):
    # Plugged in during a cut: silent. Afterwards: offered once, and "later" is respected.
    link.status='RUN';link.received=time.monotonic()
    a.sticks_seen([(stick,'CLE')])
    assert not a.stick_bar.get_visible()
    a.diagnose_button.clicked()
    assert not a.diagnosing and not list(stick.iterdir())
    link.status='OFF'
    a.sticks_seen([(stick,'CLE')])
    assert a.stick_bar.get_visible() and 'CLE' in a.stick_text.get_text()
    shot('cle')
    a.stick_bar.hide();a.sticks_seen([(stick,'CLE')])
    assert not a.stick_bar.get_visible()
    a.sticks_seen([]);a.sticks_seen([(stick,'CLE')])
    assert a.stick_bar.get_visible()
    a.busy=True
    answer(save_on_stick)
    a.diagnose_button.clicked()
    assert not a.stick_bar.get_visible() and a.diagnosing and a.close_request()
    finished()
    a.busy=False
    made=list(stick.rglob('*.zip'))
    assert len(made)==1 and zipfile.ZipFile(made[0]).testzip() is None and 'CLE' in a.status.get_text()
    assert 'loin des brides' in zipfile.ZipFile(made[0]).read('RAPPORT.txt').decode()
    shot('diagnostic')
    # A stick is present, yet this computer stays possible.
    answer(100)
    a.diagnose_button.clicked()
    finished()
    assert len(list(stick.rglob('*.zip')))==1 and len(list((Path.home()/'UndA-diagnostic').glob('*.zip')))==1
with patch.object(diagnostic,'sticks',return_value=[]) as found:
    answer(Gtk.ResponseType.CANCEL)
    a.diagnose_button.clicked()
    assert not a.diagnosing
    # Plugged in while the window is open: it appears by itself.
    def plug(dialog):
        found.return_value=here
        def later():
            save_on_stick(dialog);return False
        GLib.timeout_add(1900,later)
    answer(plug)
    a.diagnose_button.clicked()
    finished()
    assert len(list(stick.rglob('*.zip')))==2
print('Diagnostics UI OK')

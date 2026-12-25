import subprocess,os,threading,time,re,sys,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if os.environ.get('UNDA_TEST_XVFB')!='isolated' or len(sys.argv)!=3:
    raise SystemExit("Utiliser tests/ugs.sh sur poste hors machine")
tmp=tempfile.TemporaryDirectory()
home=Path(tmp.name)
os.environ.update(HOME=str(home),JAVA_TOOL_OPTIONS='-Duser.home='+str(home))
from unda import core,bridge,control
subprocess.run(['cc',str(Path(__file__).with_name('close.c')),'-lX11','-o',home/'close'],check=True)
pins=[core.load(Path(kit))[0] for kit in sys.argv[1:]]

def window():
    tree=subprocess.check_output(['xwininfo','-root','-tree'],text=True)
    return re.search(r'(0x[0-9a-f]+) ".*Universal Gcode Sender \(Version 2.1.27\)',tree)
proc=subprocess.Popen([bridge.launcher(),'--nosplash'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for _ in range(300):
    if window():break
    time.sleep(.2)
time.sleep(4)
subprocess.run([home/'close',window()[1]],check=True)
proc.wait(timeout=60)
for pin in pins:
    for board in core.describe(core.DATA/'kits'/pin,pin)[1]:
        for face in 'ab':
            folder,raw,s=core.attempt(pin,board,face)
            stop=threading.Event()
            confirmed=[]
            def note(text):
                print(text,flush=True)
                if 'confirmé' in text:
                    confirmed.append(True)
                    stop.set()
            try:
                bridge.run(folder,raw,s,note,stop,controls=True)
            except ValueError as e:print(str(e),flush=True)
            finally:
                title=False
                for _ in range(120):
                    w=window()
                    if w and raw.name in w[0]:
                        title=True
                        break
                    time.sleep(.25)
                print("Window", w[0] if w else "absente",flush=True)
                for _ in range(80):
                    if control.link.state()=="OFFLINE":break
                    time.sleep(.1)
                connected=control.link.state()=="OFFLINE"
                print("UndA link",control.link.state(),flush=True)
                if w: subprocess.run([home/'close',w[1]],check=True)
                for _ in range(160):
                    if bridge.closed():break
                    time.sleep(.2)
            new=core.read(bridge.CONFIG)['autoLevelSettings']
            print(board,face,'loaded',bool(confirmed),'closed',bridge.closed(),'grid',core.shape(new),'diff',[k for k in s if k not in ('autoLevelProbeOffset','autoLevelProbeZeroHeight') and s[k]!=new.get(k)],flush=True)
            assert connected and title and confirmed and bridge.closed() and all(new[k]==s[k] for k in s if k not in ('autoLevelProbeOffset','autoLevelProbeZeroHeight','applyToGcode')) and new['applyToGcode'] is False

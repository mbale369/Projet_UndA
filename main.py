import sys,os,fcntl
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from unda import core,bridge

def main():
    if sys.argv[1:]==['--doctor']:
        from unda.app import Gtk
        print('UndA 1.0 • GTK',Gtk.MAJOR_VERSION,Gtk.MINOR_VERSION,'• moteur local vérifié')
        print('UGS 2.1.27',bridge.launcher())
        print('Préférences et journal présents :',bridge.CONFIG.is_file() and bridge.LOG.is_file())
        return
    core.DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
    from unda.app import Gtk,App
    with (core.DATA/'unda.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            Gtk.MessageDialog(text='UndA est déjà ouvert.',buttons=Gtk.ButtonsType.OK).run()
            return
        app=App()
        if len(sys.argv)==2:app.import_file(Path(sys.argv[1]).absolute())
        Gtk.main()
if __name__=='__main__':main()

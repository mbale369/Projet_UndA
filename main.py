import sys,os,fcntl
from pathlib import Path
sys.pycache_prefix=os.devnull  # Never run a cached copy instead of the installed sources.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from unda import __version__,core,bridge,ports,preferences
from unda.i18n import tr

def main():
    if sys.argv[1:]==['--doctor']:
        from unda.app import Gtk
        from unda import power
        print(power.inspect())
        print('UndA',__version__,'• GTK',Gtk.MAJOR_VERSION,Gtk.MINOR_VERSION,
              tr('Correction FIKA') if core.identity else tr('Mode capture'))
        print('USB',ports.inspect(preferences.current['port']))
        print('UI',preferences.language(),preferences.current['theme'])
        try:
            bridge.check_installation()
            print(tr('Installation UndA')+' · OK')
        except ValueError as e: print(tr(str(e)))
        try:
            bridge.start.check_closed(bridge.LOCK)
            print('UGS · OK')
        except (ValueError,AttributeError) as e: print(tr(str(e)))
        try: print('UGS 2.1.27',bridge.launcher())
        except ValueError as e: print(tr(str(e)))
        print(tr('Préférences et journal présents'),bridge.CONFIG.is_file() and bridge.LOG.is_file())
        return
    core.DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
    from gi.repository import GLib
    GLib.set_prgname('unda')
    GLib.set_application_name('UndA')
    classic='--classique' in sys.argv[1:]
    files=[a for a in sys.argv[1:] if a!='--classique']
    if classic:GLib.set_prgname('unda-classique')
    else:preferences.use_desk()
    from unda.app import Gtk,App,notice
    with (core.DATA/('unda.lock' if classic else 'poste.lock')).open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            notice(tr('UndA est déjà ouvert.'))
            return
        try:
            bridge.check_installation()
        except ValueError as e:
            notice(tr(str(e)))
            return
        if classic:
            app=App()
            if len(files)==1:app.import_file(Path(files[0]).absolute())
        else:
            from unda.home import Home
            app=Home(Path(files[0]).absolute() if len(files)==1 else None)
        Gtk.main()
if __name__=='__main__':main()

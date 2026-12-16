"""Adaptateur UGS 2.1.27. Journal de palpage et liaison de pause facultative."""
import copy, threading, os, shutil, subprocess, time, math, json, zipfile
from pathlib import Path
from .core import DATA, PINS, digest, read, save, atomic, require, shape, profiles, identity, M
from . import ugs as start, ugs as scans
from .preferences import current

HOME=Path.home()
CONFIG=HOME/'.ugs/UniversalGcodeSender.json'
LOG=HOME/'.ugsplatform/var/log/messages.log'
LOCK=HOME/'.ugsplatform/lock'
HASHES={'bin/ugsplatform':'44faf4dad66562bea1b28b7510d48ecf8552e9f02657b2fc6c787706c289716c',
        'ugsplatform/modules/ext/*/*/ugs-core.jar':'a281285bd9edaa564e3fbf6161308b2404c9a81cd0ebf9e028f185ed60f03124',
        'ugsplatform/modules/com-willwinder-ugs-platform-surfacescanner.jar':'2705de24f66bb2a9aef7a3a80b0a2dc04113d284678fadb073181da37537207e'}

def launcher():
    candidates=[HOME/'Applications/UGS/ugsplatform-linux-x64',HOME/'Applications/ugsplatform-linux-x64']
    candidates.extend((HOME/'.local/share/pack-electronique').glob('ugs-platform-*/ugsplatform-linux-x64'))
    if shutil.which('ugsplatform'):
        candidates.append(Path(shutil.which('ugsplatform')).resolve().parents[1])
    override=os.getenv('UNDA_UGS') or current['ugs']
    if override:
        chosen=Path(override).resolve()
        require(chosen.name=='ugsplatform' and chosen.is_file(),'Lanceur UGS introuvable')
        candidates=[chosen.parent.parent]
    for root in candidates:
        if all(any(digest(f)==h for f in root.glob(n)) for n,h in HASHES.items()):
            binary=root/'bin/ugsplatform'
            if os.access(binary,os.X_OK):
                return binary
    raise ValueError('UGS Linux 2.1.27 non reconnu. Vérifier la version et UNDA_UGS.')

def preflight(settings):
    start.check_closed(LOCK)
    binary=launcher()
    require(CONFIG.is_file() and not CONFIG.is_symlink() and LOG.is_file() and not LOG.is_symlink(),
            'Ouvrir puis fermer UGS une fois pour créer son profil et son journal.')
    before=digest(CONFIG)
    config=read(CONFIG)
    old=config.get('autoLevelSettings') if isinstance(config,dict) else None
    require(isinstance(old,dict) and isinstance(old.get('autoLevelProbeOffset'),dict),
            'Profil AutoLevel incomplet. Ouvrir le module de palpage dans UGS 2.1.27 hors machine puis fermer UGS.')
    applied=copy.deepcopy(settings)
    require(applied.pop('autoLevelProbeZeroHeight')==0 and old.get('touchPlateThickness')==0,
            'Sonde sur outil uniquement. Vérifier l’épaisseur dans UGS.')
    applied['touchPlateThickness']=0.0
    require(set(old)==set(applied),'Schéma AutoLevel UGS incompatible')
    for axis in 'abc':
        applied['autoLevelProbeOffset'][axis]=old['autoLevelProbeOffset'].get(axis,float('nan'))
    config['autoLevelSettings']=applied
    return binary,before,config

def closed():
    return not os.path.lexists(LOCK) and not profiles.ugs_process_running()

def grid_check(points,s):
    nx,ny=shape(s)
    require(len(points)==nx*ny,'Nombre de mesures incorrect')
    nodes=set()
    for p in points:
        require(all(math.isfinite(v) for v in (p.x,p.y,p.z)) and s['minZ']<=p.z<=s['maxZ'],'Mesure hors limites')
        pair=[]
        for a,v,n in [('X',p.x,nx),('Y',p.y,ny)]:
            lo,hi=s['min'+a],s['max'+a]
            i=n-1 if abs(v-hi)<.001 else round((v-lo)/s['stepResolution'])
            require(0<=i<n and abs(v-min(hi,lo+i*s['stepResolution']))<=.001,'Nœud hors grille')
            pair.append(i)
        nodes.add(tuple(pair))
    require(len(nodes)==nx*ny,'Nœud manquant ou doublon')

def process(folder,raw,s,points):
    out=folder/'mesures'
    out.mkdir(exist_ok=False)
    atomic(out/'releve.xyz',''.join(f'{p.x} {p.y} {p.z}\n' for p in points).encode())
    grid_check(points,s)
    if identity is None or read(folder/'session.json')['pin'] not in PINS:
        return 'Capture validée · aucune correction générique'
    identity.PCB_ROOT=folder/'FIKA_CNC_PORTABLE/fika_pcb_production'
    identity.verify_final_source(raw)
    identity.verify_final_grid(raw.parent.parent.name,[(p.x,p.y) for p in points],root=raw.parents[2])
    from ugs_autolevel_autosave import save_scan
    _,_,report=save_scan(points,out,'UndA',len(points),LOG,active_gcode=raw)
    result=report.get('experimental_relief',{})
    require(result.get('depth_audit',{}).get('verification',{}).get('status')=='PASS',
            'Cuivre refusé · '+result.get('reason','audit absent'))
    output=Path(result['output_gcode'])
    require(output.is_file() and digest(output)==result['output_sha256'],'Sortie cuivre incomplète')
    if raw.parent.name.startswith('04_'):
        contour=result.get('outline_compensation',{})
        require(contour.get('status')=='PASS_LOGICIEL_HOLD_OPERATEUR','Cuivre validé · contour refusé')
        return 'Audits cuivre et contour réussis · contrôle opérateur requis'
    return 'Audit cuivre réussi · contrôle opérateur requis'

def startup_reason(line):
    # Never persist raw JVM output, which may contain private paths.
    hints=(
        (('outofmemoryerror','could not reserve enough space','insufficient memory','cannot allocate memory'),'Mémoire insuffisante pour UGS. Fermer les applications inutilisées puis réessayer.'),
        (('error opening zip file','agent library failed','processing of -javaagent failed'),'Module Pause/Play non chargé. Réessayer sans cocher le pilotage.'),
        (('permission denied','access denied'),'Exécution refusée. Vérifier les permissions du lanceur UGS et de Java.'),
        (('cannot open display','headlessexception','cannot connect to x',"can't connect to x"),'Affichage Java indisponible. Lancer UGS depuis la session graphique.'),
        (('unsupportedclassversionerror','could not create the java virtual machine','java not found'),'Échec Java. Vérifier la distribution Linux complète UGS 2.1.27.'),
    )
    for patterns,hint in hints:
        if any(fragment in line.lower() for fragment in patterns):
            return hint

def capture_startup(proc):
    stream=getattr(proc,'stderr',None)
    if stream is None:return
    def drain():
        try:
            with stream:
                while chunk:=stream.readline(4096):
                    if not getattr(proc,'unda_reason',None):
                        proc.unda_reason=startup_reason(chunk.decode('utf8','replace'))
        except OSError:
            pass
    threading.Thread(target=drain,daemon=True).start()

def follow(proc,folder,raw,s,notify,stop,stream):
    points=[]
    loaded=False
    deadline=time.monotonic()+current['timeout']
    expected=math.prod(shape(s))
    missing=None
    from contextlib import ExitStack
    with ExitStack() as files, (folder/'suivi.log').open('x') as trace:
        while True:
            if stop.is_set():
                raise ValueError('Suivi interrompu. La machine reste sous le contrôle d’UGS.')
            line=stream.readline(65537)
            require(len(line)<=65536,'Ligne de journal trop longue')
            if not line:
                if proc.poll() is not None and closed():
                    if not loaded:
                        raise ValueError(getattr(proc,'unda_reason',None) or
                            'UGS arrêté avant le chargement. Tester le lanceur seul hors machine puis vérifier le journal UGS.')
                    raise ValueError('UGS fermé avant le relevé complet.')
                if not loaded:
                    require(time.monotonic()<deadline,getattr(proc,'unda_reason',None) or 'Chargement non confirmé par UGS')
                if LOG.exists():
                    missing=None
                    if LOG.stat().st_ino!=os.fstat(stream.fileno()).st_ino or LOG.stat().st_size<stream.tell():
                        require(not points,'Rotation pendant le relevé. Recommencer.')
                        stream.close()
                        stream=files.enter_context(LOG.open('rb'))
                        loaded=False
                        deadline=time.monotonic()+current['timeout']
                else:
                    missing=missing or time.monotonic()
                    require(time.monotonic()-missing<4,'Journal UGS perdu')
                time.sleep(.15)
                continue
            line=line.decode('utf8','replace')
            if 'Do not have required permissions to open the device' in line:
                notify('Accès série refusé. Vérifier le port dans les réglages.')
            match=scans.GCODE_RE.search(line)
            if match:
                name=Path(match[1].strip())
                if name==raw:
                    loaded=True
                    notify('Fichier confirmé par UGS · vérifier le repère et palper dans UGS')
                elif loaded:
                    raise ValueError('Le fichier actif a changé. Relevé refusé.')
            if 'SurfaceScanner' not in line:
                continue
            require(loaded,'Face non confirmée par UGS')
            if trace.tell()<4*M:
                trace.write(line[:512])
                trace.flush()
            point=scans.parse_point(line)
            if 'Record ' in line and point is None:
                raise ValueError('Mesure illisible')
            if point:
                points.append(point)
                require(len(points)<=expected,'Trop de points')
                notify(f'Palpage · {len(points)} / {expected}')
            if scans.FINISH_MARKER in line and points:
                notify('Vérification et calcul en cours…')
                return process(folder,raw,s,points)

def run(folder,raw,settings,notify,stop,controls=False):
    binary,before,config=preflight(settings)
    with start.log_guard(LOG), LOG.open('rb') as stream:
        stream.seek(0,2)
        start.check_closed(LOCK)
        backup=profiles.backup_config(CONFIG)
        require(digest(backup)==before and digest(CONFIG)==before,'Configuration modifiée en parallèle')
        save(folder/'preparation.json',{'backup':str(backup),'before':before})
        save(CONFIG,config)
        written=digest(CONFIG)
        try:
            start.check_closed(LOCK)
            require(not stop.is_set() and digest(CONFIG)==written,'Annulé ou configuration modifiée')
            if controls:
                from .control import link
                proc=link.start(binary,raw,folder)
            else:
                proc=subprocess.Popen([str(binary),str(raw)],cwd=binary.parent,stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,start_new_session=True)
            capture_startup(proc)
        except BaseException:
            if closed() and digest(CONFIG)==written:
                atomic(CONFIG,backup.read_bytes())
            raise
        try:
            return follow(proc,folder,raw,settings,notify,stop,stream)
        except Exception:
            if proc.poll() not in (None,0) and closed() and digest(CONFIG)==written:
                atomic(CONFIG,backup.read_bytes())
            raise
        finally:
            if proc.poll() is None:
                threading.Thread(target=proc.wait,daemon=True).start()

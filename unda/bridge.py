"""Adaptateur UGS 2.1.27. Journal de palpage et liaison de pause facultative."""
import copy, threading, os, shutil, subprocess, time, math, json, zipfile
from pathlib import Path
from . import core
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
# A mixed copy (one module from another release) used to fail with a raw
# NameError/AttributeError during preparation. Check the contract early and
# report a readable instruction instead.
START_API=('check_closed','check_recoverable_lock','archive_stale_lock',
           'ugs_process_running','log_guard','validate_profile','parse_point')


class Progress(str):
    """Operator message carrying probe positions for the live map."""
    def __new__(cls,text,kind,settings,nodes=(),count=0,source=None):
        self=super().__new__(cls,text)
        self.kind,self.settings,self.nodes=kind,settings,tuple(nodes)
        self.count,self.source=count,source
        return self


def save_refused_evidence(folder, name, points, flag, quality, prepared):
    """Conserver un relevé complet refusé avec sa carte brute et sa référence."""
    from uuid import uuid4
    control_id=uuid4().hex
    ordered=sorted(flag, key=lambda p:-abs(flag[p]))
    control=dict(source=str(name), outcome='suspect', points=points,
        suspects=[dict(x=x,y=y,ecart_mm=flag[x,y]) for x,y in ordered],
        quality=quality, raw_quality=prepared['raw_quality'],
        conservative_repair=prepared['repair'],
        reference_quality=prepared['quality'],
        reference_points=[[x,y,z] for (x,y),z in sorted(prepared['points'].items())]
                          if prepared['repaired'] else None,
        reference_repair_independent_of_review=True)
    save(folder/f'palpage-controle-{control_id}.json', control)
    evidence=folder/'mesures'/('refuse-'+control_id)
    try:
        evidence.mkdir(parents=True)
        atomic(evidence/'releve-brut.xyz',
               ''.join(f'{p.x} {p.y} {p.z}\n' for p in points).encode())
        atomic(evidence/'releve-reference-prudente.xyz',
               ''.join(f'{x} {y} {prepared["points"][x,y]}\n'
                       for x,y in sorted(prepared['points'])).encode())
        save(evidence/'controle.json', control)
    except OSError:
        pass
    return control

def check_installation():
    missing=[name for name in START_API if not callable(getattr(start,name,None))]
    require(not missing,'Installation UndA incomplète ou mélangée. Réinstaller depuis un ZIP complet puis relancer UndA.')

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

def fika_correction(folder):
    info=folder/'session.json'
    return identity is not None and info.is_file() and read(info).get('pin') in PINS

def preflight(settings, recover=False, corrected=False):
    check_installation()
    if recover:
        start.check_recoverable_lock(LOCK)
    else:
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
    kit_zero=applied.pop('autoLevelProbeZeroHeight')
    # Certaines installations UGS 2.1.27 conservent l'ancien champ
    # autoLevelProbeZeroHeight en plus de touchPlateThickness. Le champ
    # hérité est accepté s'il vaut zéro, puis retiré du profil écrit.
    require(old.get('autoLevelProbeZeroHeight',0)==0
            and old.get('touchPlateThickness',0)==0,
            'Sonde sur outil uniquement. Vérifier l’épaisseur dans UGS.')
    clean={k:v for k,v in old.items() if k!='autoLevelProbeZeroHeight'}
    applied['touchPlateThickness']=0.0
    require(kit_zero==0 and set(clean)==set(applied),'Schéma AutoLevel UGS incompatible')
    for axis in 'abc':
        applied['autoLevelProbeOffset'][axis]=old['autoLevelProbeOffset'].get(axis,float('nan'))
    if corrected:
        # FIKA writes the height into the file. UGS must not add it a second time.
        # The UGS surface scanner itself does not read this option.
        applied['applyToGcode']=False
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

def process(folder,raw,s,points,workflow_board=None):
    from uuid import uuid4
    prefix='UndA-'+uuid4().hex
    out=folder/'mesures'
    if out.exists():
        out=out/prefix
    out.mkdir(exist_ok=False)
    atomic(out/'releve.xyz',''.join(f'{p.x} {p.y} {p.z}\n' for p in points).encode())
    grid_check(points,s)
    if identity is None or read(folder/'session.json')['pin'] not in PINS:
        return 'Capture validée · aucune correction générique'
    identity.PCB_ROOT=folder/'FIKA_CNC_PORTABLE/fika_pcb_production'
    identity.verify_final_source(raw)
    identity.verify_final_grid(raw.parent.parent.name,[(p.x,p.y) for p in points],root=raw.parents[2])
    from ugs_autolevel_autosave import save_scan
    _,_,report=save_scan(points,out,prefix,len(points),LOG,active_gcode=raw)
    result=report.get('experimental_relief',{})
    require(result.get('depth_audit',{}).get('verification',{}).get('status')=='PASS',
            'Cuivre refusé · '+result.get('reason','audit absent'))
    surface=result.get('surface_reference',{})
    repaired=bool(surface.get('repaired'))
    nodes=result.get('conservative_repair',{}).get('nodes',[])
    report_note=(' · carte de référence prudente, '
                 +str(len(nodes))+' point(s) bas isolé(s) corrigé(s), carte brute conservée'
                 if repaired else '')
    output=Path(result['output_gcode'])
    require(output.is_file() and digest(output)==result['output_sha256'],'Sortie cuivre incomplète')
    is_back = raw.parent.name.startswith('04_')
    if is_back:
        contour=result.get('outline_compensation',{})
        require(contour.get('status')=='PASS_LOGICIEL_HOLD_OPERATEUR','Cuivre validé · contour refusé')
    board=workflow_board or read(folder/'session.json').get('workflow_board')
    if board:
        from . import results
        current=results.publish(Path(board),raw,folder.name,out,result)
        publication=dict(path=str(current), destination=str(current),
                         archive=None, source=str(raw))
        save(folder/'publication.json',publication)
        save(folder/f'publication-{prefix}.json',publication)
    elif raw.resolve().is_relative_to(folder.resolve()):
        # Sortie dans la session seule : ne pas créer publication.json, qui
        # activerait l'archivage vers un workflow FIKA absent.
        result_dir=raw.parent / 'GRAVURE_ADAPTATIVE'
        save(folder/'session-result.json', dict(path=str(result_dir), destination=str(result_dir),
             archive=None, source=str(raw), session_only=True))
    return (('Audits cuivre et contour réussis · contrôle opérateur requis' if is_back
             else 'Audit cuivre réussi · contrôle opérateur requis') + report_note)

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

def archive_finished(folder, notify):
    from . import results
    changed=False
    events=list(folder.glob('fin-ugs-*.json'))
    if not events:return False
    known=set()
    for record in folder.glob('publication-*.json'):
        try:
            known.add(Path(read(record)['path']))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    for event in events:
        try:
            path=Path(read(event)['path'])
            target=next((p for p in known if path.is_relative_to(p)),None)
            destination=results.archive_current(target.parent,folder.name,completed=path) if target else None
            if destination:
                save(event,dict(path=str(path),archive=True))
                # Mettre à jour les marqueurs de publication pour pointer vers l'archive.
                for publication in folder.glob('publication*.json'):
                    info=read(publication)
                    old=Path(info.get('path','')) if info.get('path') else None
                    if old==target or (old and old.is_relative_to(target)):
                        # Conserver path = dossier publié d'origine pour que les
                        # boutons et l'archivage restent idempotents.
                        info.update(destination=str(destination), archive=str(destination))
                        save(publication,info)
                notify('Fin UGS confirmée · correction archivée.')
                changed=True
        except (OSError, ValueError, KeyError, TypeError):
            notify('Fin UGS détectée · archivage refusé, vérifier la correction courante.')
        try:
            event.rename(event.with_name('traite-'+event.name))
        except OSError:
            # Unwritable folder: stop here, the next pass retries this event.
            break
    return changed


def snapshot(folder):
    from .session import archive
    return archive(folder)


def try_snapshot(folder, notify):
    """A failed return ZIP must never end the probe monitoring."""
    try:
        notify('Retour ZIP · '+snapshot(folder).name)
    except Exception:
        notify('Retour ZIP non créé · suivi du palpage poursuivi. Vérifier l’espace disque.')


class Lines:
    """Complete lines only. UGS may still be writing the last one."""
    LIMIT=65536

    def __init__(self, stream):
        self.stream,self.part,self.skip=stream,b'',False

    def next(self):
        chunk=self.stream.readline(self.LIMIT+1)
        self.part+=chunk
        if len(self.part)>self.LIMIT:
            self.part,self.skip=b'',True
        if not chunk.endswith(b'\n'):
            return None if not chunk or not self.skip else b''
        line,self.part=self.part,b''
        if self.skip:
            line,self.skip=b'',False
        return line

    def rest(self):
        """UGS is closed: its last line may lack a newline."""
        line,self.part=self.part,b''
        return line or None


def tr_review(label, locations):
    from .i18n import tr
    coordinates=', '.join(f'X{x:g} Y{y:g}' for x,y in locations[:4])
    return tr(label)+(f' {coordinates}' if coordinates else '')


def follow(proc,folder,raw,s,notify,stop,stream,live=False):
    from .i18n import tr
    points=[]
    active=None
    active_board=None
    loaded=False
    session_path=folder/'session.json'
    session=read(session_path) if session_path.is_file() else {}
    workflow_scan=session.get('pin') in PINS
    continuous=workflow_scan and (live or bool(session.get('workflow_board')))
    last_result=None
    from .probe_review import Review
    from . import local_probe
    review=Review()
    lines=Lines(stream)
    broken=None
    review_source=None
    sources={raw: s}
    if workflow_scan:
        _,boards=core.describe(folder,session['pin'])
        sources=dict(pair for faces in boards.values() for pair in faces.values())
    def preserve(reason):
        if points:
            from uuid import uuid4
            try:
                save(folder/f'palpage-incomplet-{uuid4().hex}.json',
                     dict(reason=reason,source=str(active),points=points))
            except OSError:
                notify('Relevé incomplet non enregistré. Vérifier l’espace disque.')

    deadline=time.monotonic()+current['timeout']
    expected=math.prod(shape(s))
    missing=None
    from contextlib import ExitStack
    with ExitStack() as files, (folder/'suivi.log').open('x') as trace:
        while True:
            if continuous and archive_finished(folder,notify):
                try_snapshot(folder,notify)
            if stop.is_set():
                preserve('interruption')
                if last_result:return last_result
                raise ValueError('Suivi interrompu. La machine reste sous le contrôle d’UGS.')
            line=lines.next()
            ended=line is None and proc.poll() is not None and closed()
            if ended:line=lines.rest()
            if line is None:
                if ended:
                    if not loaded:
                        raise ValueError(getattr(proc,'unda_reason',None) or
                            'UGS arrêté avant le chargement. Tester le lanceur seul hors machine puis vérifier le journal UGS.')
                    preserve('fermeture UGS')
                    if last_result:return last_result
                    raise ValueError('UGS fermé avant le relevé complet.')
                if not loaded and not continuous:
                    require(time.monotonic()<deadline,getattr(proc,'unda_reason',None) or 'Chargement non confirmé par UGS')
                if LOG.exists():
                    missing=None
                    if LOG.stat().st_ino!=os.fstat(stream.fileno()).st_ino or LOG.stat().st_size<stream.tell():
                        if continuous:
                            preserve('rotation du journal')
                            points.clear()
                        else:
                            require(not points,'Rotation pendant le relevé. Recommencer.')
                        stream.close()
                        stream=files.enter_context(LOG.open('rb'))
                        lines=Lines(stream)
                        loaded=False
                        active=None
                        review_source=None
                        review.reset()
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
                if loaded and not workflow_scan and name!=raw:
                    raise ValueError('Le fichier actif a changé. Relevé refusé.')
                preserve('changement de fichier')
                points.clear()
                broken=None
                active=name if name in sources else None
                active_board=None
                if workflow_scan:
                    from .results import match_loaded
                    active,active_board=match_loaded(name,sources)
                    if name!=review_source:
                        review.reset()
                        review_source=name
                if workflow_scan or active:
                    loaded=True
                if active:
                    expected=math.prod(shape(sources[active]))
                    notify(active.parent.parent.name+' · '+('A' if active.parent.name.startswith('02_') else 'B'))
                    notify(Progress('Fichier confirmé par UGS · vérifier le repère et palper dans UGS',
                                    'start',sources[active],source=active))
                    if continuous and local_probe.eligible(active,session['pin']):
                        notify('Face A reconnue · grille complète ou relevé local X96 à 102 / Y−52 à −44.')
                elif workflow_scan:
                    if name.name.upper().endswith('RAW.NGC'):
                        notify('RAW ouvert non reconnu par le kit importé · vérifier le dossier carte et la révision du kit.')
                    else:
                        notify('Suivi actif · ouvrir le fichier cuivre RAW de la face avant le palpage.')
            if trace.tell()<4*M and (match or continuous or 'SurfaceScanner' in line):
                try:
                    trace.write(line[:512])
                    trace.flush()
                except OSError:
                    pass  # Copy only: UGS keeps the full log.
            if 'SurfaceScanner' not in line:
                continue
            if not workflow_scan:
                require(loaded,'Face non confirmée par UGS')
            if active is None:
                continue
            try:
                point=scans.parse_point(line)
            except ValueError:
                point=None
            if 'Record ' in line and point is None:
                if not continuous:raise ValueError('Mesure illisible')
                broken='Mesure illisible'
            if point:
                if len(points)>1 and (point.x,point.y)==(points[0].x,points[0].y):
                    # Back to the first node: the operator restarted the scan.
                    preserve('nouveau palpage')
                    points.clear()
                    broken=None
                points.append(point)
                if len(points)>expected:
                    preserve('trop de points')
                    if not continuous:raise ValueError('Trop de points')
                    broken='Trop de points'
                    points.clear()
                    points.append(point)
                notify(Progress(f'Palpage · {len(points)} / {expected}','point',sources[active],
                                [(point.x,point.y)],len(points),active))
            if scans.FINISH_MARKER in line and broken:
                text=broken+' · relevé refusé, refaire le palpage. Suivi toujours actif.'
                preserve(broken)
                points.clear()
                broken=None
                try:
                    save(folder/'etat.json',dict(phase=text,ok=False))
                except OSError:
                    pass
                notify(Progress(text,'refused',sources[active],source=active))
                continue
            if scans.FINISH_MARKER in line and points:
                if (continuous and local_probe.eligible(active,session['pin'])
                        and local_probe.within_window(points)):
                    try:
                        local_probe.capture(folder,name,active,points,sources[active])
                        message='Palpage local enregistré · 20 points · voir le retour ZIP.'
                        save(folder/'etat.json',dict(phase=message,ok=False,local_capture=True))
                        notify(message)
                    except (ValueError,OSError) as exc:
                        preserve(str(exc))
                        save(folder/'etat.json',dict(phase=str(exc),ok=False))
                        notify(str(exc))
                    finally:
                        points.clear()
                    try_snapshot(folder,notify)
                    continue
                notify('Vérification et calcul en cours…')
                if workflow_scan:
                    actual_face='a' if active.parent.name.startswith('02_') else 'b'
                    save(folder/'palpage-source.json',dict(face=actual_face,
                         raw=str(active.relative_to(folder)),loaded=str(name),settings=sources[active]))
                if not continuous:
                    return process(folder,active,sources[active],points,active_board)
                try:
                    if identity is not None:
                        from recover_partial_pcb import analyze_surface_map, prepare_reference_surface
                        from uuid import uuid4
                        grid_check(points,sources[active])
                        values={(p.x,p.y):p.z for p in points}
                        quality=analyze_surface_map(values)
                        prepared=prepare_reference_surface(values)
                        outcome, flagged=review.evaluate(prepared['points'], prepared['quality'])
                        ordered=sorted(flagged,key=lambda p:-abs(flagged[p]))
                        if outcome in ('accepted','confirmed'):
                            control=dict(source=str(name), outcome=outcome, points=points,
                                suspects=[dict(x=x,y=y,ecart_mm=flagged[x,y]) for x,y in ordered],
                                quality=quality, raw_quality=prepared['raw_quality'],
                                conservative_repair=prepared['repair'],
                                reference_quality=prepared['quality'],
                                reference_points=[[x,y,z] for (x,y),z in sorted(prepared['points'].items())]
                                  if prepared['repaired'] else None,
                                reference_repair_independent_of_review=True)
                            save(folder/f'palpage-controle-{uuid4().hex}.json', control)
                        else:
                            control=save_refused_evidence(folder,name,points,flagged,quality,prepared)
                            label={
                                'suspect':'Points suspects · vérifier et refaire le palpage sur la même face.',
                                'repeat':'Premier relevé propre · refaire pour confirmer.',
                                'unstable':'Relevés différents · refaire pour confirmer.',
                            }[outcome]
                            text=tr_review(label, ordered)+tr(' · Aucun G-code généré : relevé refusé.')
                            repair_note=''
                            if prepared['repaired']:
                                nodes=prepared['repair']['nodes']
                                repair_note=(' · pic bas isolé : '+', '.join(
                                    f'X{n["x"]:g} Y{n["y"]:g} {n["delta_mm"]:+.4f} mm' for n in nodes[:3]))
                                text+=repair_note
                            save(folder/'etat.json',dict(phase=text,ok=False,
                                 conservative_repair=prepared['repair']))
                            notify(Progress(text,'refused',sources[active],ordered,source=active))
                            try_snapshot(folder,notify)
                            continue
                    last_result=process(folder,active,sources[active],points,active_board)
                    save(folder/'etat.json',dict(phase=last_result,ok=True))
                    notify(Progress(last_result,'done',sources[active],source=active))
                except Exception as exc:
                    # Refuse this scan, keep monitoring the next ones.
                    text=str(exc) or type(exc).__name__
                    notify(Progress(text,'refused',sources[active],source=active))
                    try:
                        save(folder/'etat.json',dict(phase=text,ok=False))
                    except OSError:
                        pass
                finally:
                    points.clear()
                try_snapshot(folder,notify)

def run(folder,raw,settings,notify,stop,controls=False):
    binary,before,config=preflight(settings,recover=True,corrected=fika_correction(folder))
    with start.log_guard(LOG), LOG.open('rb') as stream:
        stream.seek(0,2)
        archived=start.archive_stale_lock(LOCK)
        if archived:
            save(folder/'verrou_ugs.json',{'archive':archived.name})
            notify('Verrou UGS résiduel archivé.')
        start.check_closed(LOCK)
        backup=profiles.backup_config(CONFIG)
        require(digest(backup)==before and digest(CONFIG)==before,'Configuration modifiée en parallèle')
        save(folder/'preparation.json',{'backup':str(backup),'before':before})
        save(CONFIG,config)
        written=digest(CONFIG)
        try:
            start.check_closed(LOCK)
            require(not stop.is_set() and digest(CONFIG)==written,'Annulé ou configuration modifiée')
            observe=(folder/'session.json').is_file() and read(folder/'session.json').get('pin') in PINS
            if controls or observe:
                from .control import link
                proc=link.start(binary,raw,folder,controls)
            else:
                proc=subprocess.Popen([str(binary),str(raw)],cwd=binary.parent,stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,start_new_session=True)
            capture_startup(proc)
        except BaseException:
            if closed() and digest(CONFIG)==written:
                atomic(CONFIG,backup.read_bytes())
            raise
        try:
            return follow(proc,folder,raw,settings,notify,stop,stream,live=True)
        except Exception:
            if proc.poll() not in (None,0) and closed() and digest(CONFIG)==written:
                atomic(CONFIG,backup.read_bytes())
            raise
        finally:
            if proc.poll() is None:
                threading.Thread(target=proc.wait,daemon=True).start()

"""Journal de session et export local vérifié, sans préférences utilisateur."""
from pathlib import Path
import os, zipfile, json, hashlib, tempfile, uuid, shutil
from . import core, bridge, preferences

def archive(folder):
    out=core.DATA/'retours'
    out.mkdir(exist_ok=True)
    dest=out/('UndA_'+folder.name+'_'+uuid.uuid4().hex[:6]+'.zip')
    files={}
    total=0
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        part=Path(tmp)/'retour.zip'
        with zipfile.ZipFile(part,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(folder.rglob('*')):
                rel=p.relative_to(folder)
                if not (str(rel) in ('session.json','etat.json','suivi.log','palpage-source.json','publication.json','session-result.json') or rel.parts[0] in ('mesures','mesures-locales')
                        or p.name.startswith(('traite-fin-ugs-','publication-','palpage-incomplet-','palpage-controle-','ugs-')) or 'GRAVURE_ADAPTATIVE' in rel.parts or '_CONTOUR_SURFACE_CONTROLE_OPERATEUR.' in p.name):
                    continue
                core.require(not p.is_symlink() and p.resolve().is_relative_to(folder.resolve()),'Lien refusé')
                if not p.is_file():
                    continue
                total+=p.stat().st_size
                core.require(total<=128*core.M,'Retour supérieur à 128 Mio')
                files[str(rel)]=core.digest(p)
                z.write(p,str(rel))
            z.writestr('RETOUR_MANIFEST.json',json.dumps({'schema':'unda.return.v1','files':files}))
        with zipfile.ZipFile(part) as z:
            for n,h in files.items():
                with z.open(n) as stream:
                    sha=hashlib.sha256()
                    for block in iter(lambda:stream.read(core.M),b''):
                        sha.update(block)
                    core.require(sha.hexdigest()==h,'Échec de vérification du retour')
        digest=core.digest(part)
        part.rename(dest)
        core.atomic(dest.with_suffix('.zip.sha256'),f'{digest}  {dest.name}\n'.encode())
        core.require(core.digest(dest)==digest,'Retour illisible')
    return dest

def execute(pin,board,face,notify,stop,controls=False,ready=lambda folder:None,workflow_board=None):
    folder,raw,s=core.attempt(pin,board,face)
    if workflow_board:
        info=core.read(folder/'session.json')
        core.save(folder/'session.json',dict(info,workflow_board=str(workflow_board)))
    state=folder/'etat.json'
    core.save(state,{'phase':'Préparation en cours','ok':False})
    ready(folder)
    try:
        status=bridge.run(folder,raw,s,notify,stop,controls)
        ok=True
    except Exception as exc:
        status=str(exc) or type(exc).__name__
        ok=False
    core.save(state,{'phase':status,'ok':ok})
    notify('Vérification du retour local…')
    try:
        name=archive(folder).name
    except Exception:
        # The verdict and the measurements stay valid without their ZIP copy.
        name=None
        notify('Retour ZIP non créé. Les mesures restent dans le dossier de session.')
    core.save(state,{'phase':status,'ok':ok,'retour':name})
    return folder,status,ok

def recent():
    import heapq
    base=core.DATA/'sessions'
    if base.exists():
        for p in heapq.nlargest(preferences.current['history'],base.glob('*/session.json')):
            try:
                info=core.read(p)
                state=p.parent/'etat.json'
                yield p.parent,info,core.read(state) if state.exists() else {'ok':False,'phase':'Interrompue'}
            except (KeyError,ValueError,OSError):
                continue

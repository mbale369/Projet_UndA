"""Import de données uniquement. Une extraction privée par tentative."""
import hashlib, json, math, os, re, shutil, stat, sys, tempfile, uuid, zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path.home()/'.local/share/unda'
PINS = {'97b08ab20378890d201d40942da02dd3bf6a47898947dc16d96f723e14890252':'V2',
        '541e38ed3880d6189f8dc6aee72f42c4bd97833f76c9a56f870bef6797a78a6a':'V3'}
COMPACT_PINS = {'bd64afc66b5658622ee2e9ae9d256f8fad1d5601f63623cb12ef194a218fe6f3': 'V2', '06a3ae9cd4c62de3e1312174da994d0e68731f4b52efb7b3b5a68f336469c090': 'V3'}
# Lot compact 0,12 mm nominal, ajout 0,06 mm, plafond 0,18 mm.
COMPACT_012_PINS = {'43bc2956b066c037cdca220c3e0e146bd4121031326eb119ef1685d4651a57be': 'V2', 'a9350ddffaa2f77379c38a8538b5434344365af38e80297451239d6fff58a0ea': 'V3'}
# Lot compact 0,12 mm nominal, ajout 0,12 mm (terme d'enfoncement borné), plafond 0,24 mm.
COMPACT_024_PINS = {'33cea7dbf7324e936d9048a0465480c60275a7a0cd4b014f2e874313cfc226fc': 'V2', '03b991e44c64f0cc1c2cb1106906f4864f22abf33d642036c532597a0fd6428f': 'V3'}
COMPACT_ALL = dict(COMPACT_PINS) | dict(COMPACT_012_PINS) | dict(COMPACT_024_PINS)
PINS.update(COMPACT_PINS)
PINS.update(COMPACT_012_PINS)
PINS.update(COMPACT_024_PINS)

def compact_profile(pin):
    """Retourne (nominal, max_extra, libellé) du lot compact reconnu."""
    if pin in COMPACT_PINS:
        return .10, .08, '0,10–0,18'
    if pin in COMPACT_012_PINS:
        return .12, .06, '0,12–0,18'
    if pin in COMPACT_024_PINS:
        return .12, .12, '0,12–0,24'
    return None
M = 1024**2

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(M), b''):
            h.update(block)
    return h.hexdigest()

def read(path):
    require(path.stat().st_size <= 16*M, 'Document trop volumineux')
    return json.loads(path.read_text(encoding='utf8'))

def atomic(path, data):
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            name = f.name
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        name = None
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        require(path.read_bytes() == data, 'Échec de relecture')
    finally:
        if name is not None:
            try:
                os.unlink(name)
            except OSError:
                pass

def save(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, indent=2).encode())

from . import ugs as profiles

# Optional, local-only correction adapter. Never import from an opened kit.
identity = None
if (ROOT/'engine').exists():
    pins = read(ROOT/'unda/engine.json')
    for name, pin in pins.items():
        require(digest(ROOT/'engine'/name)==pin, 'Moteur local à reconstruire')
    sys.path.insert(0, str(ROOT/'engine'))
    import cnc_workflow_identity as identity

def safe(name):
    require(isinstance(name,str) and len(name)<512 and '\\' not in name and ':' not in name
            and all(s not in ('','.','..') for s in name.split('/'))
            and name.isprintable(), 'Chemin ZIP interdit')
    return name

def unpack(archive, dest, cancelled=lambda:False):
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        total = sum(i.file_size for i in entries)
        require(0<len(entries)<=2500 and total<=256*M, 'Taille ou nombre de fichiers hors limite')
        require(shutil.disk_usage(dest).free>total+128*M, 'Espace disque insuffisant')
        seen = set()
        for i in entries:
            n = safe(i.filename.removesuffix('/'))
            require(n.casefold() not in seen and i.orig_filename==i.filename, 'Nom ZIP ambigu')
            seen.add(n.casefold())
            require(stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG,stat.S_IFDIR)
                    and not i.flag_bits&1 and i.file_size<=64*M
                    and i.compress_type in (0,8), 'Lien, chiffrement ou type interdit')
        for i in entries:
            if i.is_dir() or i.filename.lower().endswith(('.py','.pyc','.sh','.exe','.so','.desktop')):
                continue
            p = dest/i.filename
            p.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as source, p.open('xb') as target:
                for block in iter(lambda:source.read(128*1024),b''):
                    require(not cancelled(), 'Import annulé')
                    total -= len(block)
                    require(total>=0, 'Décompression excessive')
                    target.write(block)
            require(p.stat().st_size==i.file_size, 'Fichier incomplet')

def shape(settings):
    s = settings['stepResolution']
    require(math.isfinite(s) and s>0, 'Pas de grille invalide')
    x,y = [math.ceil((settings['max'+a]-settings['min'+a])/s)+1 for a in 'XY']
    require(min(x,y)>1 and x*y<=10000, 'Grille hors limites')
    return x,y

def describe(folder, pin):
    if pin in PINS:
        base = folder/'FIKA_CNC_PORTABLE/fika_pcb_production'
        m = read(base/'PORTABLE_MANIFEST.json')
        require(m['schema']=='fika.cnc.portable.v1','Version inconnue')
        root = base/safe(m['workflow'])
        for n,h in m['files'].items():
            if not n.endswith(('.py','.sh')):
                require(digest(base/safe(n))==h,'Fichier modifié : '+n)
        if identity is not None:
            identity.PCB_ROOT = base
        boards = {}
        entries=read(root/'WORKFLOW_CONTEXT.json')['boards']
        compact = compact_profile(pin)
        if compact is not None:
            nominal, max_extra, _ = compact
            require(len(entries)==2 and all(e.get('nominal_depth_mm')==nominal
                    and e.get('max_extra_mm')==max_extra for e in entries.values()),
                    'Profondeur du kit compact invalide')
        for key in entries:
            p = root/'PROFILS_AUTOLEVEL'/(key+'.json')
            profile = read(p)
            settings = profiles.validate_profile(profile,p)
            nx,ny = shape(settings)
            boards[key] = {}
            for face in 'ab':
                raw = (p.parent/profile['gcode_files']['face_'+face]).resolve()
                require(raw.is_relative_to(root.resolve()), 'Parcours invalide')
                if compact is not None:
                    nominal, max_extra, _ = compact
                    adaptive=read(raw.parent/'PROFIL_GRAVURE_ADAPTATIVE.json')
                    require(adaptive.get('enabled') is True
                            and adaptive.get('nominal_depth_mm')==nominal
                            and adaptive.get('max_extra_mm')==max_extra,
                            'Profil adaptatif du kit compact invalide')
                if identity is None:
                    entry = read(root/'WORKFLOW_CONTEXT.json')['boards'][key]
                    require(entry['expected_points']==profile['expected_points']==nx*ny
                            and raw.parent.parent.name==key
                            and raw.parent.name.startswith('02_' if face=='a' else '04_')
                            and entry['raw_sha256'][str(raw.relative_to(root.resolve()))]==digest(raw)
                            and entry['grid_step_mm']==settings['stepResolution'],'Profil incompatible')
                    boards[key][face]=(raw,settings)
                    continue
                entry = identity.verify_final_source(raw)
                require(raw.parent.parent.name==key and raw.parent.name.startswith('02_' if face=='a' else '04_')
                        and entry['expected_points']==profile['expected_points']==nx*ny
                        and tuple(settings[k] for k in ['minX','maxX','minY','maxY'])==identity.scan_frame(key)
                        and settings['stepResolution']==identity.workflow_step(key,root),'Profil incompatible')
                boards[key][face] = (raw,settings)
        compact = compact_profile(pin)
        return 'FIKA '+PINS[pin]+(' · '+compact[2] if compact else ' · R4'),boards
    require((folder/'unda.json').is_file(), 'Kit non reconnu. Utiliser un R4 vérifié ou un kit unda.v1.')
    m = read(folder/'unda.json')
    require(m['schema']=='unda.v1' and m['units']=='mm' and m['mode']=='capture','Format non pris en charge')
    boards = {}
    for key,faces in m['boards'].items():
        require(re.fullmatch(r'[A-Za-z0-9 _-]{1,64}',key) and set(faces) in ({'a'},{'a','b'}),'Carte invalide')
        boards[key]={}
        for face,info in faces.items():
            steps=info.get("steps",[])
            require(isinstance(steps,list) and len(steps)<=32 and all(isinstance(t,str) and
                    t.isprintable() and 0<len(t.strip())<=96 for t in steps) and
                    len(set(steps))==len(steps),"Étapes invalides")
            raw=folder/safe(info['raw'])
            require(raw.suffix=='.ngc' and 'RAW' in raw.name and digest(raw)==info['sha256'],'Parcours invalide')
            s=info['settings']
            profiles.validate_profile(dict(schema_version=1,autoLevelSettings=s,
                gcode_files={'face_a':info['raw'],'face_b':info['raw']}),folder/'unda.json')
            require(math.prod(shape(s))==info['points'] and info['orientation'] and info['origin'],'Grille ou repère invalide')
            require(s['probeScanFeedRate']>0 and s['autoLevelArcSliceLength']>0 and
                    s['autoLevelProbeZeroHeight']==0,'Réglages de sonde incompatibles')
            require(all(isinstance(info[n],str) and info[n].isprintable() and len(info[n])<120
                        for n in ('orientation','origin')),'Repère invalide')
            boards[key][face]=(raw,s)
    require(boards and 0<len(m['revision'])<60,'Kit vide')
    return 'Capture · '+m['revision'],boards

def load(path, cancelled=lambda:False):
    require(path.is_file() and path.stat().st_size<=128*M,'Archive absente ou supérieure à 128 Mio')
    kits=DATA/'kits'
    kits.mkdir(parents=True,exist_ok=True,mode=0o700)
    pin=digest(path)
    target=kits/pin
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=kits) as td:
            tmp=Path(td)/'import'
            tmp.mkdir()
            shutil.copyfile(path,tmp/'source.zip')
            require(digest(tmp/'source.zip')==pin,'ZIP modifié pendant la copie')
            unpack(tmp/'source.zip',tmp,cancelled)
            describe(tmp,pin)
            require(not cancelled(),'Import annulé')
            tmp.rename(target)
    require(digest(target/'source.zip')==pin,'Copie locale altérée')
    info=describe(target,pin)
    if not trusted(pin):signed(path,pin)
    return pin,*info

def attempt(pin,board,face):
    require(re.fullmatch('[a-f0-9]{64}',pin) and trusted(pin), 'Kit générique en aperçu. Empreinte de confiance requise.')
    folder=DATA/'sessions'/(datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:10])
    folder.mkdir(parents=True,mode=0o700)
    source=DATA/'kits'/pin/'source.zip'
    snapshot=folder/'.source.tmp'
    shutil.copyfile(source,snapshot)
    require(digest(snapshot)==pin,'Archive modifiée')
    unpack(snapshot,folder)
    snapshot.unlink()  # Copie de travail créée par cette tentative uniquement.
    title,boards=describe(folder,pin)
    raw,settings=boards[board][face]
    save(folder/'session.json',dict(pin=pin,board=board,face=face,title=title,settings=settings,raw=str(raw.relative_to(folder))))
    return folder,raw,settings

def trusted(pin):
    return pin in PINS or (DATA/'trust'/pin).is_file()

def signed(path,pin):
    """Clé publique provisionnée séparément. Signature détachée du SHA-256."""
    import subprocess
    key=DATA/'exporteur.pem'
    signature=path.with_suffix(path.suffix+'.sig')
    if not key.is_file() or not signature.is_file():
        return
    require(signature.stat().st_size<=8192 and key.stat().st_size<=16384,'Signature invalide')
    check=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(key),
                          '-signature',str(signature)],input=(pin+'\n').encode(),
                          capture_output=True,timeout=8)
    require(check.returncode==0,'Signature d’export invalide')
    (DATA/'trust').mkdir(exist_ok=True)
    atomic(DATA/'trust'/pin,(pin+'\n').encode())

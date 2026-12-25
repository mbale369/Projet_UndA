"""Build an offline user ZIP. Optional local dependencies are for private transfer."""
from pathlib import Path
import argparse, tempfile, shutil, hashlib, zipfile, json, os
from unda import __version__

# Atelier photos and internal reports stay in the project folder.
PRIVATE=('__pycache__','*.pyc','*.jpg','*.jpeg','analyse-*','production-*')

def sha(p):
    digest=hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda:stream.read(1024**2),b''):
            digest.update(block)
    return digest.hexdigest()

parser=argparse.ArgumentParser()
parser.add_argument('--with-engine',action='store_true')
parser.add_argument('--ugs',type=Path)
args=parser.parse_args()
base=Path(__file__).resolve().parent
dist=base/'dist'
dist.mkdir(exist_ok=True)
name=f'UndA-{__version__}-Lubuntu'+('-FIKA' if args.with_engine else '')
archive=dist/(name+'.zip')
with tempfile.TemporaryDirectory(dir=dist) as td:
    root=Path(td)/name
    root.mkdir()
    for n in ['LICENSE','README.md','main.py','UndA','install.sh']:
        shutil.copy2(base/n,root/n)
    for n in ['unda','docs']:
        shutil.copytree(base/n,root/n,ignore=shutil.ignore_patterns(*PRIVATE))
    shutil.copy2(base/'docs/INSTALLATION.md',root/'INSTALLATION.md')
    if args.with_engine:
        (root/'engine').mkdir()
        for n,h in json.loads((base/'unda/engine.json').read_text()).items():
            if Path(n).name!=n or sha(base/'engine'/n)!=h:
                raise ValueError('Moteur incorrect')
            shutil.copy2(base/'engine'/n,root/'engine'/n)
    if args.ugs:
        if sha(args.ugs)!='6ff34dcea206c958bbdf30425f3dc17bbaf5f631978cd8b9774022d3136ab83d':
            raise ValueError('Distribution UGS inconnue')
        shutil.copyfile(args.ugs,root/'ugs-2.1.27-linux-x64.tar.gz')
    files=sorted(p for p in root.rglob('*') if p.is_file())
    (root/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(root)}\n' for p in files))
    part=Path(td)/'bundle.zip'
    with zipfile.ZipFile(part,'x') as z:
        for p in files+[root/'SHA256SUMS']:
            z.write(p,p.relative_to(td),zipfile.ZIP_STORED if p.suffix=='.gz' else zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(part) as z:
        if z.testzip() is not None:
            raise ValueError('Archive incorrecte')
    os.replace(part,archive)
print(archive,sha(archive))

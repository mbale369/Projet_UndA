"""Paquet utilisateur sans données de session, kit ni archive FIKA."""
from pathlib import Path
import tempfile, shutil, hashlib, tarfile
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
base=Path(__file__).resolve().parent
dist=base/'dist'
dist.mkdir(exist_ok=True)
name='UndA-1.0.0-Lubuntu'
archive=dist/(name+'.tar.gz')
with tempfile.TemporaryDirectory() as td:
    root=Path(td)/name
    root.mkdir()
    for n in ['README.md','main.py','UndA','install.sh']:
        shutil.copy2(base/n,root/n)
    for n in ['unda','docs','engine']:
        shutil.copytree(base/n,root/n,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    files=sorted(p for p in root.rglob('*') if p.is_file())
    (root/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(root)}\n' for p in files))
    def anonymous(info):
        info.uid=info.gid=0
        info.uname=info.gname=''
        return info
    with tarfile.open(archive,'x:gz') as tar:
        tar.add(root,arcname=name,filter=anonymous)
archive.with_suffix('.gz.sha256').write_text(sha(archive)+'  '+archive.name+'\n')
print(archive,sha(archive))

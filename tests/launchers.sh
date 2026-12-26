#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
/usr/bin/python3 -IB - <<'PY'
import os, pathlib, shutil, subprocess, tempfile
P=pathlib.Path
with tempfile.TemporaryDirectory(prefix='UndA test ') as home:
    env=dict(os.environ,HOME=home)
    root=P(home)/'.local/lib/unda'
    for version in ('1.0.0','1.1.0','1.1.1','1.1.2','1.2.0','1.2.1','1.3.0','1.3.1','1.3.2','1.3.3'):
        (root/version).mkdir(parents=True)
        shutil.copy2('UndA',root/version/'UndA')
    subprocess.run(['sh','install.sh'],env=env,check=True)
    active=root/'2.1.0/UndA'
    old=root/'1.0.0/UndA'
    custom=root/'1.1.0/UndA'
    custom.write_text('custom')
    for _ in range(2):
        subprocess.run(['sh','install.sh','--repair-launchers'],env=env,check=True)
        assert old.resolve(strict=True)==active
        assert (root/'1.1.1/UndA').resolve(strict=True)==active
        assert active.is_file() and not active.is_symlink()
        assert old.with_name('UndA-original').read_bytes()==P('UndA').read_bytes()
        assert custom.read_text()=='custom'
        output=subprocess.check_output([old,'--doctor'],env=env,text=True)
        assert 'UndA 2.1.0' in output
    entries=P(home)/'.local/share/applications'
    assert '--classique %f' in (entries/'unda-classique.desktop').read_text()
    assert '--classique' not in (entries/'unda.desktop').read_text()
    print('Legacy launcher, rollback, custom launcher and repeat repair OK')
PY

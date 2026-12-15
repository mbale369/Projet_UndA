"""USB serial access checks by metadata only. Never open a controller."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import subprocess
from .preferences import PORT


@dataclass(frozen=True)
class Device:
    path: str
    state: str
    identity: tuple = ()


def devices():
    return sorted(str(p) for p in Path('/dev').glob('tty*')
                  if PORT.fullmatch(str(p)) and not p.is_symlink() and p.is_char_device())


def inspect(choice='auto'):
    if choice=='auto':
        found=devices()
        if len(found)!=1:
            return Device('', 'multiple' if found else 'absent')
        choice=found[0]
    if not PORT.fullmatch(choice):
        raise ValueError('Invalid port')
    try:
        meta=os.lstat(choice)
    except FileNotFoundError:
        return Device(choice,'absent')
    if not stat.S_ISCHR(meta.st_mode) or meta.st_uid!=0 or os.major(meta.st_rdev) not in (166,188):
        return Device(choice,'invalid')
    key=(meta.st_dev,meta.st_ino,meta.st_rdev)
    if not os.access(choice,os.R_OK|os.W_OK):
        return Device(choice,'denied',key)
    try:
        result=subprocess.run(['/usr/bin/fuser',choice],capture_output=True,timeout=2)
        if result.returncode==0:
            return Device(choice,'busy',key)
        if result.returncode!=1 or result.stderr.strip():
            return Device(choice,'unknown',key)
    except (OSError,subprocess.TimeoutExpired):
        return Device(choice,'unknown',key)
    return Device(choice,'ready',key)


def grant(device):
    if device.state!='denied' or not device.identity or inspect(device.path)!=device:
        raise ValueError('Device changed')
    with open('/proc/self/status') as proc:
        if any(line.startswith('NoNewPrivs:') and line.split()[-1]=='1' for line in proc):
            raise PermissionError('NoNewPrivs')
    result=subprocess.run(['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/setfacl',
                           '-m',f'u:{os.getuid()}:rw','--',device.path],
                          stdin=subprocess.DEVNULL,capture_output=True,timeout=90)
    after=inspect(device.path)
    if after.identity!=device.identity:
        raise ValueError('Device changed')
    if result.returncode or after.state=='denied':
        raise PermissionError('Permission denied')
    return after

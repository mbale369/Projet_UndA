"""User preferences, independent of UGS and immutable kit settings."""
import os
import json
import re
from pathlib import Path
from .core import save

DEFAULTS = dict(theme='system', language='system', history=25, timeout=65,
                ugs='', port='auto', prompt=True, controls=True)
PATH = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'unda/settings.json'
PORT = re.compile(r'/dev/tty(?:USB|ACM)[0-9]{1,4}')


# The control desk has its own file. It starts from the choices made in the classic version.
DESK = dict(step='1.0', other=2.0, spindle=180, keyboard=False, kit='', board='', face='a', machine={},
            files=[], recent=[], folder='')
desk = False
# Settings of the controller which may differ from the workshop after a clear agreement.
# Units, laser mode and spindle range never may: the files of the kits depend on them.
ADOPTED = {'20', '21', '22', '100', '101', '102', '110', '111', '112', '120', '121', '122'}


def validate_desk(data):
    values = {k: data.get(k, v) for k, v in DESK.items()}
    machine = values['machine']
    if (values['step'] not in ('0.01', '0.1', '1.0', '10.0', 'other', 'hold')
        or type(values['other']) not in (int, float) or not .01 <= values['other'] <= 50
        or type(values['spindle']) is not int or not 1 <= values['spindle'] <= 1000
        or type(values['keyboard']) is not bool or values['face'] not in ('a', 'b')
        or not isinstance(values['kit'], str) or not re.fullmatch('([a-f0-9]{64})?', values['kit'])
        or not isinstance(values['board'], str) or len(values['board']) > 80
        or not all(isinstance(values[k], list) and len(values[k]) <= 20 and all(isinstance(p, str) and p.startswith('/') for p in values[k])
                   for k in ('files', 'recent')) or not isinstance(values['folder'], str)
        or len(json.dumps([values['files'], values['recent'], values['folder']]).encode()) > 12000
        or not isinstance(machine, dict) or set(machine)-ADOPTED
        or not all(type(v) in (int, float) and 0 <= v <= 100000 for v in machine.values())):
        raise ValueError('Invalid preferences')
    return values


def use_desk():
    """Switch this process to the file of the desk. The classic file is only read."""
    global PATH, desk, invalid
    classic, _ = load()
    PATH, desk = PATH.with_name('poste.json'), True
    found, invalid = load()
    if not PATH.exists():
        found.update({k: classic[k] for k in ('theme', 'language', 'port', 'prompt')})
    current.clear()
    current.update(found)


def validate(data):
    if not isinstance(data,dict):
        raise ValueError('Invalid preferences')
    values = {k:data.get(k,v) for k,v in DEFAULTS.items()}
    if (values['theme'] not in ('system','light','dark')
        or values['language'] not in ('system','fr','en')
        or type(values['prompt']) is not bool or type(values['controls']) is not bool
        or type(values['history']) is not int or not 5 <= values['history'] <= 100
        or type(values['timeout']) is not int or not 30 <= values['timeout'] <= 180
        or not isinstance(values['port'],str)
        or (values['port']!='auto' and not PORT.fullmatch(values['port']))
        or not isinstance(values['ugs'],str)
        or (values['ugs'] and not Path(values['ugs']).is_absolute())):
        raise ValueError('Invalid preferences')
    return {**values, **validate_desk(data)} if desk else values


def load():
    try:
        if PATH.stat().st_size>16384:
            raise ValueError('Invalid preferences')
        return validate(json.loads(PATH.read_text())),False
    except FileNotFoundError:
        return validate({}),False
    except (OSError,ValueError,TypeError):
        return validate({}),True


def persist(data):
    result=validate(data)
    PATH.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    save(PATH,result)
    current.update(result)


def language():
    if current['language']!='system':
        return current['language']
    return system_language()


def system_language():
    for name in ('LC_ALL','LC_MESSAGES','LANGUAGE','LANG'):
        for item in os.getenv(name,'').lower().split(':'):
            if item[:2] in ('en','fr'):
                return item[:2]
        if os.getenv(name) and name!='LANGUAGE':
            break
    return 'en'


current,invalid=load()

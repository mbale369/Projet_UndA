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
    return values


def load():
    try:
        if PATH.stat().st_size>16384:
            raise ValueError('Invalid preferences')
        return validate(json.loads(PATH.read_text())),False
    except FileNotFoundError:
        return DEFAULTS.copy(),False
    except (OSError,ValueError,TypeError):
        return DEFAULTS.copy(),True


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

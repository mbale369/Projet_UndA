"""Operator bookmarks, never a machine restart file."""
from datetime import datetime, timezone
import re
from . import core

def stages(pin, board, face, raw):
    if pin in core.PINS:
        return [p.name.replace('_',' ') for p in sorted(raw.parent.parent.iterdir())
                if p.is_dir() and re.fullmatch(r'\d\d_.*',p.name)]
    folder=core.DATA/'kits'/pin
    entry=core.read(folder/'unda.json')['boards'][board][face]
    return entry.get('steps') or [face.upper()+' · '+raw.name]

def checkpoint(pin,board,face,settings,step,supply,reason,attempt=None):
    folder=core.DATA/'repères'/pin/board/face
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    destination=folder/(reason+'.json')
    core.save(destination,dict(schema='unda.bookmark.v1',utc=datetime.now(timezone.utc).isoformat(),
              pin=pin,board=board,face=face,settings=settings,step=step,
              power=vars(supply),reason=reason,session=attempt,machine_state=None,resumable=False))
    return destination

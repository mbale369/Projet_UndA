"""What was cut on the board now on the machine, and the archive of every finished file.

One board on the machine = one plate. The same kit can be made many times: a new
plate starts from nothing, and everything of the previous ones stays in archives/.
"""
import csv
from datetime import datetime
from pathlib import Path
import re
import shutil
from . import core

HEAD = ('date', 'carte', 'plaque', 'face', 'operation', 'fichier', 'resultat')


def plain(text):
    return re.sub(r'[^A-Za-z0-9._-]+', '-', text).strip('-.')[:60] or 'sans-nom'


class Plates:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.current, self.archives = self.folder/'en-cours', self.folder/'archives'
        try:
            found = core.read(self.folder/'plaques.json')
            self.known = {k: dict(number=int(v['number']), done={str(a): dict(b) for a, b in v['done'].items()}) for k, v in found.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.known = {}

    def plate(self, pin, board):
        return self.known.setdefault(f'{pin}|{board}', dict(number=1, done={}))

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        core.save(self.folder/'plaques.json', self.known)

    def new(self, pin, board):
        plate = self.plate(pin, board)
        plate.update(number=plate['number']+1, done={})
        self.close('remplacé')
        self.save()

    def write(self, text, result, info):
        """One line per run in historique.csv, readable in a spreadsheet."""
        self.archives.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.archives/'historique.csv'
        fresh = not path.exists()
        with path.open('a', newline='', encoding='utf-8') as f:
            table = csv.writer(f, delimiter=';')
            if fresh:
                table.writerow(HEAD)
            table.writerow([f'{datetime.now():%Y-%m-%d %H:%M:%S}', info['board'], info['plate'], info['face'].upper(), info['work'], text, result])

    def open(self, gcode, scan, info):
        """New corrected file: the previous one leaves for the archives first."""
        self.close('remplacé')
        self.current.mkdir(parents=True, exist_ok=True, mode=0o700)
        core.atomic(self.current/'gravure-corrigee.gcode', gcode)
        core.save(self.current/'releve.json', scan)
        core.save(self.current/'fiche.json', dict(info, sha256=core.digest(self.current/'gravure-corrigee.gcode')))

    def close(self, result):
        """Current file to the archives, under its own name. None when there is none."""
        card = self.current/'fiche.json'
        if not self.current.is_dir() or not any(self.current.iterdir()):
            return None
        info = core.read(card) if card.is_file() else dict(board='inconnue', plate=0, face='', work='gravure')
        target = self.place(info, result)
        core.save(card, dict(info, result=result, archived=f'{datetime.now():%Y-%m-%d %H:%M:%S}'))
        self.current.rename(target)
        return target

    def place(self, info, result):
        self.archives.mkdir(parents=True, exist_ok=True, mode=0o700)
        name = '-'.join(filter(None, (f'{datetime.now():%Y%m%d-%H%M%S}', plain(info['board']), f"plaque{info['plate']}",
                                      info['face'] and 'face-'+info['face'], plain(info['work']), plain(result))))
        target, n = self.archives/name, 2
        while target.exists():
            target, n = self.archives/f'{name}-{n}', n+1
        return target

    def keep(self, source, info, result):
        """Copy of any other file that has just been cut."""
        target = self.place(info, result)
        target.mkdir(mode=0o700)
        shutil.copyfile(source, target/plain(Path(source).name))
        core.save(target/'fiche.json', dict(info, result=result, sha256=core.digest(source)))
        return target

    def finish(self, pin, board, work, path=''):
        self.plate(pin, board)['done'][work] = dict(when=f'{datetime.now():%Y-%m-%d %H:%M}', file=str(path))
        self.save()

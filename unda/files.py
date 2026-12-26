"""Files of any origin: search in a folder or a ZIP, list on screen. The kits stay in core.py."""
from pathlib import Path
from typing import NamedTuple
import os
import re
import tempfile
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, GObject, Gtk, Pango
from . import core, foreign
from .gcode import MAX_BYTES

ENDINGS = ('.ngc', '.gcode', '.nc', '.tap', '.cnc', '.gc', '.g')
MOST, TOTAL, SEEN, DEEP = 100, 48*1024*1024, 5000, 4


class Item(NamedTuple):
    title: str
    path: Path          # Rewritten copy: the stick may be removed.
    detail: str
    notes: tuple = ()
    tool: str = ''
    error: str = ''


def natural(path):
    return [int(p) if p.isdigit() else p.casefold() for p in re.split(r'(\d+)', str(path))]


def inside(folder, deep=DEEP):
    """G-code of a folder and its subfolders, within limits. Links are not followed."""
    found, seen = [], 0
    for here, folders, names in os.walk(folder):
        level = len(Path(here).relative_to(folder).parts)
        folders[:] = sorted(d for d in folders if not d.startswith('.')) if level < deep else []
        seen += len(names)+len(folders)
        if seen > SEEN:
            raise ValueError('Dossier trop grand : choisir directement celui des fichiers')
        found += [Path(here)/n for n in names if n.lower().endswith(ENDINGS) and not n.startswith('.') and not (Path(here)/n).is_symlink()]
    return sorted(found, key=natural)


def gather(paths, room, spindle, cancelled=lambda: False):
    """Items of these files, folders and ZIP. room: temporary folder of the window."""
    room = Path(tempfile.mkdtemp(dir=room))
    sources = []
    for n, path in enumerate(map(Path, paths)):
        if path.is_dir():
            sources += [(p, str(p.relative_to(path).with_suffix(''))) for p in inside(path)]
        elif path.suffix.lower() == '.zip':
            if not path.is_file():
                raise ValueError('Fichier introuvable : la clé est peut-être débranchée')
            target = room/f'zip{n}'
            target.mkdir()
            try:
                core.unpack(path, target, cancelled)
            except (core.zipfile.BadZipFile, core.zlib.error, NotImplementedError, EOFError) as exc:
                raise ValueError('Archive ZIP illisible') from exc
            sources += [(p, str(p.relative_to(target).with_suffix(''))) for p in inside(target, 12)]
        else:
            sources.append((path, path.stem))
    if not sources:
        raise ValueError('Aucun fichier G-code trouvé ici')
    if len(sources) > MOST:
        raise ValueError('Plus de 100 fichiers : en choisir moins')
    items, total = [], 0
    for n, (path, title) in enumerate(sources):
        if cancelled():
            break
        try:
            size = path.stat().st_size
            total += size
            if size > MAX_BYTES:
                raise ValueError('Parcours trop volumineux')
            if total > TOTAL:
                raise ValueError('Trop de fichiers à la fois : l’ouvrir seul')
            jobs = foreign.adapt(path.read_text(encoding='utf-8', errors='replace'), title, spindle)
        except FileNotFoundError:
            items.append(Item(title, path, '', error='Fichier introuvable : la clé est peut-être débranchée'))
        except OSError:
            items.append(Item(title, path, '', error='Fichier illisible'))
        except ValueError as exc:
            items.append(Item(title, path, '', error=str(exc)))
        else:
            for k, job in enumerate(jobs):
                copy = room/f'{n:03d}-{k}.ngc'
                copy.write_text(job.text, encoding='utf-8')
                items.append(Item(job.title, copy, job.detail, job.notes, job.tool))
    return sorted(items, key=lambda i: bool(i.error))


class Files(Gtk.ScrolledWindow):
    """Visible list with the ComboBoxText calls used by the desk: name, then size, depth and time."""
    __gsignals__ = {'changed': (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=104)
        self.set_name('files')
        self.list = Gtk.ListBox(activate_on_single_click=True)
        self.list.connect('row-selected', self.selected)
        self.add(self.list)
        self.rows, self.key = {}, None

    def remove_all(self):
        self.rows, self.key = {}, None
        for row in self.list.get_children():
            row.destroy()

    def append(self, key, text):
        row, content, top = Gtk.ListBoxRow(), Gtk.Box(orientation=Gtk.Orientation.VERTICAL), Gtk.Box(spacing=6)
        row.key, row.text = key, text
        row.name = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        row.set_tooltip_text(text)
        row.mark = Gtk.Label(name='badge')
        top.pack_start(row.name, True, True, 0)
        top.add(row.mark)
        row.detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, name='badge')
        content.add(top)
        content.add(row.detail)
        row.add(content)
        self.list.add(row)
        self.rows[key] = row
        row.show_all()

    def describe(self, key, text, bad=False):
        row = self.rows.get(key)
        if row:
            row.detail.set_text(text)
            context = row.detail.get_style_context()
            (context.add_class if bad else context.remove_class)('bad')
            row.set_tooltip_text(row.text+'\n'+text)

    def mark(self, key, done):
        if key in self.rows:
            self.rows[key].mark.set_text('✓' if done else '')

    def selected(self, _, row):
        if row and row.key != self.key:
            self.key = row.key
            GLib.idle_add(self.reach, row)
            self.emit('changed')

    def reach(self, row):
        """Keeps the chosen line visible when the guide moves on by itself."""
        if self.rows.get(self.key) is row and self.get_mapped():
            place = row.get_allocation()
            self.get_vadjustment().clamp_page(place.y, place.y+place.height)
        return False

    def set_active_id(self, key):
        if key in self.rows:
            self.list.select_row(self.rows[key])

    def get_active_id(self):
        return self.key

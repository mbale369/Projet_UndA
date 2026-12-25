"""Publish audited results to an explicitly selected FIKA workflow."""
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import core
from .ugs import log_guard


def destination(board, raw):
    core.require(board.name == raw.parent.parent.name, 'Choisir le dossier de la carte FIKA sélectionnée.')
    face = board / raw.parent.name
    core.require(face.is_dir() and face.resolve().parent == board.resolve(), 'Dossier de face invalide.')
    for name in (raw.name, 'PROFIL_GRAVURE_ADAPTATIVE.json'):
        other = face / name
        core.require(other.is_file() and not other.is_symlink()
                     and core.digest(other) == core.digest(raw.parent / name),
                     'Le parcours ou le profil du workflow FIKA diffère du kit.')
    return face


def match_loaded(path, sources):
    """Map an external RAW to the validated copy and its verified workflow."""
    if path in sources:
        return path, None
    if not path.is_absolute() or path.is_symlink():
        return None, None
    for raw in sources:
        if (path.name, path.parent.name, path.parent.parent.name) != (
                raw.name, raw.parent.name, raw.parent.parent.name):
            continue
        try:
            face = destination(path.parent.parent.resolve(), raw)
            if path.resolve() == face / raw.name:
                return raw, face.parent
        except (OSError, ValueError):
            continue
    return None, None


def is_published_copper(path, marker):
    """The published file, or its variant with planned pauses."""
    from .checkpoints import SUFFIX
    name, sha = path.name, core.digest(path)
    if name.endswith(SUFFIX):
        plan = core.read(path.with_suffix('.json'))
        if plan.get('schema') != 'unda.checkpoints.v1' or plan.get('output_sha256') != sha:
            return False
        name, sha = plan.get('source'), plan.get('source_sha256')
    return bool(name) and name == marker.get('copper_file') and sha == marker.get('copper_sha256')


def archive_current(face, expected=None, completed=None):
    current = face / 'GRAVURE_ADAPTATIVE'
    with log_guard(face / 'publication.log'):
        if expected is not None:
            core.require(not current.is_symlink() and (current / 'unda-publication.json').is_file()
                         and core.read(current / 'unda-publication.json')['session'] == expected,
                         'La correction courante a changé. Archivage annulé.')
        if completed is not None:
            marker=core.read(current / 'unda-publication.json')
            core.require(completed.resolve().is_relative_to(current.resolve())
                         and completed.is_file() and is_published_copper(completed, marker),
                         'La fin UGS ne correspond pas à la correction courante.')
        destination = _archive(face, current)
        if destination is not None:
            marker_path = destination / 'unda-publication.json'
            if marker_path.is_file():
                marker = core.read(marker_path)
                marker['archived_to'] = str(destination)
                marker['archived_at_utc'] = datetime.now(timezone.utc).isoformat()
                core.save(marker_path, marker)
        return destination


def _archive(face, current):
    if not os.path.lexists(current):
        return None
    archive = face / 'archives' / 'GRAVURE_ADAPTATIVE'
    core.require(current.is_dir() and not current.is_symlink()
                 and not archive.is_symlink() and not archive.parent.is_symlink(),
                 'Emplacement d’archivage invalide.')
    archive.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    return current.rename(archive / (stamp + '-' + uuid4().hex[:12]))


def publish(board, raw, session, measures, report):
    face = destination(board, raw)
    current = face / 'GRAVURE_ADAPTATIVE'
    with log_guard(face / 'publication.log'), tempfile.TemporaryDirectory(dir=face) as tmp:
        candidate = Path(tmp) / current.name
        output=Path(report['output_gcode']) if 'output_gcode' in report else None
        if output:
            dest=candidate / output.parent.name
            dest.mkdir(parents=True)
            prefix=output.name.removesuffix('_CONTROLE_OPERATEUR.gcode')
            copied=set()
            for item in output.parent.glob(prefix+'_*'):
                shutil.copy2(item,dest/item.name); copied.add(item.name)
            reference=report.get('surface_reference',{}).get('reference_map')
            if reference:
                ref=Path(reference)
                if ref.is_file() and ref.name not in copied:
                    shutil.copy2(ref,dest/ref.name)
        else:
            shutil.copytree(raw.parent / current.name, candidate)
        shutil.copytree(measures, candidate / 'PALPAGES')
        core.save(candidate / 'unda-publication.json', dict(session=session, source=raw.name,
                  copper_sha256=report['output_sha256'], copper_file=output.name if output else None,
                  conservative_repair=report.get('conservative_repair'),
                  surface_reference=report.get('surface_reference')))
        backup = _archive(face, current)
        try:
            candidate.rename(current)
        except OSError:
            if backup and not os.path.lexists(current):
                backup.rename(current)
            raise
    return current

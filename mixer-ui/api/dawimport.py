"""dawimport.py - a .dawproject back from a DAW, as the mixer's own save (scripts/daw_import.py, docs/DAW-EXPORT.md).

  POST /api/project/<p>/dawproject/import?filename=<name>   the file as the raw body: kept in <project>/imports/, then
                                                            planned (nothing written) -> {file, report, plan}
  POST /api/project/<p>/dawproject/apply  {file, replace_lanes?, base_version?, force?}   writes that plan through
                                                            edits.save, with the same checks and backups as Save
"""
import os
import re

import daw_import
import edits
from projects import project_dir

MAX_BYTES = 2 * 1024 * 1024 * 1024                    # a .dawproject can embed its audio
NAME = re.compile(r'[^A-Za-z0-9_.-]+')


def _path(pdir, name):
    base = NAME.sub('_', os.path.basename(str(name or ''))).strip('._') or 'import'
    if not base.lower().endswith('.dawproject'):
        base += '.dawproject'
    return os.path.join(pdir, 'imports', base)


def _plan(pid, pdir, path, replace_lanes, extra=None):
    res = daw_import.import_file(pdir, path, replace_lanes=replace_lanes)
    payload = dict(res['payload'], **(extra or {}))
    return res, payload


def receive(pid, data, filename):
    pdir = project_dir(pid)
    if not data[:4] == b'PK\x03\x04':
        raise ValueError('a .dawproject is a zip file (it starts with PK); this is not one')
    path = _path(pdir, filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.part', 'wb') as fh:
        fh.write(data)
    os.replace(path + '.part', path)
    res, payload = _plan(pid, pdir, path, False)
    check = edits.save(pid, dict(payload, dry_run=True)) if payload else dict(ok=True, changes=[], problems=[])
    return dict(file=os.path.basename(path), report=res['report'], payload=payload, plan=check)


def apply(pid, body):
    pdir = project_dir(pid)
    path = _path(pdir, body.get('file'))
    if not os.path.isfile(path):
        raise KeyError(f'no imported file {os.path.basename(path)!r}: send it to dawproject/import first')
    extra = {k: body[k] for k in ('base_version', 'force') if k in body}
    res, payload = _plan(pid, pdir, path, body.get('replace_lanes') is True, extra)
    if not res['payload']:
        return dict(ok=True, changes=[], problems=[], report=res['report'], written=[])
    return dict(edits.save(pid, payload), report=res['report'])

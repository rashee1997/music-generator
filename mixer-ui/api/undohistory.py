"""undohistory.py - the mixer page's undo history, kept next to the project so it outlives a reload or a closed tab.

The page writes its unsaved edits (one snapshot) with the undo and redo stacks and the label and time of each step, and
the project version they were made against. When the project is opened again with the same version, the page puts the
edits and the history back; a different version (a save, another tab, the engine) means they no longer apply, and the
page ignores them. A save clears the history: it is written empty, which removes the file.

The file is <project>/.ui_history/undo.json. It is never part of a render or a save, only the page's memory.
"""
import json
import os
import time

from common import _write_json
from projects import project_dir

MAX_BYTES = 24 * 1024 * 1024        # the oldest undo steps go first when the history grows past this
MAX_STEPS = 200


def _path(pdir):
    return os.path.join(pdir, '.ui_history', 'undo.json')


def load(pid):
    p = _path(project_dir(pid))
    if not os.path.isfile(p):
        return dict(found=False)
    try:
        with open(p, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return dict(found=False, problem='the saved history could not be read')
    return dict(data, found=True)


def _strings(v, name):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ValueError(f'{name} is a list of snapshots (strings)')
    return v[-MAX_STEPS:]


def _metas(v, n):
    v = v if isinstance(v, list) else []
    out = []
    for m in v[-n:] if n else []:
        m = m if isinstance(m, dict) else {}
        out.append(dict(label=str(m.get('label') or 'edit')[:80], at=m.get('at') if isinstance(m.get('at'), (int, float)) else None))
    while len(out) < n:
        out.insert(0, dict(label='edit', at=None))
    return out


def save(pid, body):
    """Write the history, or remove it when nothing is left to keep (no steps and no unsaved edits)."""
    pdir = project_dir(pid)
    p = _path(pdir)
    body = body if isinstance(body, dict) else {}
    past, future = _strings(body.get('past') or [], 'past'), _strings(body.get('future') or [], 'future')
    current = body.get('current')
    if current is not None and not isinstance(current, str):
        raise ValueError('current is a snapshot (string)')
    if not past and not future and not body.get('dirty'):
        if os.path.exists(p):
            os.remove(p)
        try:
            os.rmdir(os.path.dirname(p))          # only when empty: nothing else of the page's is kept there
        except OSError:
            pass
        return dict(ok=True, removed=True)
    data = dict(base=str(body.get('base') or ''), score=body.get('score'), saved=time.time(), current=current,
                past=past, future=future, past_meta=_metas(body.get('past_meta'), len(past)),
                future_meta=_metas(body.get('future_meta'), len(future)))
    size = len(json.dumps(data))
    while size > MAX_BYTES and data['past']:
        size -= len(data['past'][0]) + 4
        data['past'].pop(0)
        data['past_meta'].pop(0)
    _write_json(p, data)
    return dict(ok=True, steps=len(data['past']), redo=len(data['future']), bytes=size)

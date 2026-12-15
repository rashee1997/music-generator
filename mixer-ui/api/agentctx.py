"""agentctx.py - the project's files, read for the agent panel (web/js/copilot.js) so it works from the whole project and
not only from what the page shows: the plan sheet the person approved, the direction documents, the research notes, the
presets the project carries, its STATUS.md and the latest quality report (reports/ci_report.json).

Read-only. Nothing here writes, renders or changes a value; the agent still changes the project only through the page's
commands, each an undo step. Only .md and .json files inside the project folder are served, and long files come in parts.

    GET /api/copilot/project/<pid>                      the overview: every section, short enough for one tool result
    GET /api/copilot/project/<pid>?part=research        one section (plan, direction, research, presets, status, gate)
    GET /api/copilot/project/<pid>?file=<rel>&offset=N  one file's text, from offset, at most MAX_TEXT characters
"""
import glob
import json
import os

from common import _load_json
from projects import project_dir

MAX_TEXT = 12000            # characters of one file sent at a time
SHORT = 2500               # characters of the plan sheet and STATUS.md in the overview (file= reads them whole)
PARTS = ('plan', 'direction', 'research', 'presets', 'status', 'gate')
GATE_ROWS = 40              # failing and warning rows listed


def _rel(pdir, path):
    return os.path.relpath(path, pdir).replace(os.sep, '/')


def _read(path, limit=None):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            text = f.read()
    except OSError:
        return None
    return text if limit is None else text[:limit]


def _headings(text):
    return [ln.lstrip('#').strip() for ln in (text or '').splitlines() if ln.startswith('#')][:30]


def _plan(pdir, short=False):
    sheet = _read(os.path.join(pdir, 'direction', 'plan_sheet.md'))
    data = _load_json(os.path.join(pdir, 'direction', 'plan.json'), None)
    status = None
    if isinstance(data, dict):
        status = (data.get('approval') or {}).get('status') if isinstance(data.get('approval'), dict) else data.get('status')
    return dict(sheet=sheet[:SHORT if short else MAX_TEXT] if sheet else None, exists=data is not None, status=status,
                note=None if sheet else 'no plan sheet yet: the plan tool shows or proposes one')


def _direction(pdir, short=False):
    out = []
    for path in sorted(glob.glob(os.path.join(pdir, 'direction', '*'))):
        if os.path.isfile(path) and path.endswith(('.json', '.md')):
            out.append(dict(file=_rel(pdir, path), bytes=os.path.getsize(path)))
    return out


def _research(pdir, short=False):
    out = []
    for path in sorted(glob.glob(os.path.join(pdir, 'reports', '*.md'))):
        name = os.path.basename(path)
        if not (name.startswith('research') or 'brief' in name):
            continue
        text = _read(path) or ''
        row = dict(file=_rel(pdir, path), headings=_headings(text)[:12 if short else 30], chars=len(text))
        if not short:
            row['head'] = '\n'.join(text.splitlines()[:40])[:2000]
        out.append(row)
    return out


def _presets(pdir, short=False):
    out = {}
    base = os.path.join(pdir, 'presets')
    for kind in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        files = sorted(_rel(pdir, p) for p in glob.glob(os.path.join(base, kind, '**', '*.json'), recursive=True))
        if files:
            out[kind] = files[:10 if short else 60] + ([f'... {len(files) - 10} more'] if short and len(files) > 10 else [])
    return out


def _status(pdir, short=False):
    text = _read(os.path.join(pdir, 'STATUS.md'))
    return text[:SHORT if short else MAX_TEXT] if text else None


def _gate(pdir, short=False):
    ci = _load_json(os.path.join(pdir, 'reports', 'ci_report.json'), None)
    if not isinstance(ci, dict):
        return dict(exists=False, note='no quality report yet: it comes with a render')
    rows = []
    for r in ci.get('ci_checks') or ci.get('rows') or []:
        if not isinstance(r, dict):
            continue
        level = str(r.get('level') or r.get('status') or '').upper()
        if level in ('FAIL', 'WARN'):
            rows.append(dict(level=level, check=str(r.get('check') or r.get('name') or r.get('id') or ''),
                             detail=str(r.get('detail') or r.get('message') or '')[:160 if short else 300]))
    rows.sort(key=lambda r: r['level'] != 'FAIL')
    return dict(exists=True, status=ci.get('status'), when=ci.get('timestamp'), summary=ci.get('ci_summary'),
                measurements={k: v for k, v in (ci.get('measurements') or {}).items()
                              if k in ('integrated_lufs', 'true_peak_dbtp', 'crest_factor_db', 'mono_loss_db')},
                rows=rows[:12 if short else GATE_ROWS], more=max(0, len(rows) - (12 if short else GATE_ROWS)))


SECTIONS = dict(plan=_plan, direction=_direction, research=_research, presets=_presets, status=_status, gate=_gate)


def _file(pdir, rel, offset):
    rel = str(rel or '').replace('\\', '/').lstrip('/')
    path = os.path.realpath(os.path.join(pdir, rel))
    root = os.path.realpath(pdir)
    if not (path == root or path.startswith(root + os.sep)) or '..' in rel.split('/'):
        raise ValueError('the file must be inside the project folder')
    if not path.endswith(('.md', '.json')):
        raise ValueError('only .md and .json files are read')
    if not os.path.isfile(path):
        raise KeyError(f'no file {rel!r} in the project')
    text = _read(path) or ''
    start = max(0, int(offset or 0))
    part = text[start:start + MAX_TEXT]
    end = start + len(part)
    return dict(file=_rel(pdir, path), offset=start, text=part, chars=len(text),
                next_offset=end if end < len(text) else None)


def project_context(pid, q=None):
    q = q or {}
    one = lambda k: (q.get(k) or [None])[0] if isinstance(q.get(k), list) else q.get(k)  # noqa: E731
    pdir = project_dir(pid)
    if one('file'):
        return _file(pdir, one('file'), one('offset'))
    part = one('part')
    if part:
        if part not in SECTIONS:
            raise ValueError(f'part must be one of {", ".join(PARTS)}')
        return {part: SECTIONS[part](pdir)}
    out = {k: SECTIONS[k](pdir, short=True) for k in PARTS}
    out['note'] = ('A short overview: part=<name> gives a section in full, file=<path> a whole file (offset for the '
                   'next part of a long one). The page commands '
                   '(list_commands) change the project; these files are read-only here.')
    return json.loads(json.dumps(out, default=str))

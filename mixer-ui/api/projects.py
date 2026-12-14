"""projects.py - where projects come from, and which folders are projects at all.

A project is a folder with a valid project manifest, project.mgproj.json (scripts/project_manifest.py; the format is
references/schemas/project.mgproj.schema.json). It need not be in this repository. A folder with scores/*.json but no
manifest is an older project: it is listed and browsed with the status `not_adopted`, and opening it asks "Old project,
adopt it?" instead of opening it silently. Once adopted, only the manifest counts. A manifest in an older format version
is upgraded when the project is opened (the old file is kept in .mgproj_backups/); a broken one is shown with its errors.

Projects are found four ways, and every one is addressed by an opaque id (a hash of its absolute path), never by a path
in a URL:
  * scan roots: folders whose child folders are projects (`--projects`, repeatable; $MIXER_UI_PROJECTS, os.pathsep
    separated; this skill's projects/ and the current directory by default);
  * opened folders: `--open <dir>` on the command line, or POST /api/open {path} from the page;
  * the folder browser: GET /api/browse?path= lists any folder's child folders with their status, so a project made
    anywhere on the drive (offline, by Claude Code or Codex) can be found and opened;
  * recent: every folder opened before, kept in the state file (~/.config/music-generator/mixer_ui.json, or
    $MIXER_UI_STATE), so a project outside the repository is listed again next time.
A film (scripts/setup_project.py --new-film) is not a project itself: wherever a film folder is found, its cues
(<film>/cues/<id>, each a project) are listed, and each entry says which film it belongs to.
"""
import hashlib
import os
import sys

from common import ROOT, SCRIPTS, _load_json, _write_json

if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import film_layout  # noqa: E402
import project_manifest  # noqa: E402

SCAN_ROOTS = []
OPENED = []
STATE_PATH = os.environ.get('MIXER_UI_STATE') or os.path.join(os.path.expanduser('~'), '.config', 'music-generator',
                                                              'mixer_ui.json')
REGISTRY = {}                           # id -> absolute project folder
ADOPT_QUESTION = 'Old project, adopt it?'


def is_project(d):
    """A folder the mixer opens: a manifest that is valid or can be upgraded (not a film folder)."""
    return project_manifest.is_project(d)


def is_film(d):
    return film_layout.is_film(d) or project_manifest.is_film_folder(d)


def project_id(d):
    return hashlib.sha1(os.path.abspath(d).encode('utf-8')).hexdigest()[:12]


def _load_state():
    st = _load_json(STATE_PATH, {}) or {}
    return dict(recent=[p for p in st.get('recent') or [] if isinstance(p, str)],
                roots=[p for p in st.get('roots') or [] if isinstance(p, str)])


def _save_state(st):
    if STATE_PATH == os.devnull:          # --no-state
        return
    try:
        _write_json(STATE_PATH, st)
    except OSError as exc:              # a read-only home must not stop the mixer: the folder stays open for this run
        print(f'[mixer-ui] could not save {STATE_PATH}: {exc}')


def _remember(d):
    st = _load_state()
    st['recent'] = [d] + [p for p in st['recent'] if os.path.abspath(p) != d][:29]
    _save_state(st)
    if d not in OPENED:
        OPENED.insert(0, d)


def _candidates(include_old=False):
    """(folder, source) for every project the server knows, first occurrence wins. With include_old, also the folders
    that look like projects but cannot open yet (not adopted, or a broken manifest)."""
    st = _load_state()
    seen, out = set(), []

    def add(d, source):
        d = os.path.abspath(os.path.expanduser(d))
        if d in seen:
            return
        if is_film(d):
            info = project_manifest.inspect(d)
            if info['status'] == 'not_adopted' and include_old:
                seen.add(d)
                out.append((d, source))
                return
            for cue in film_layout.cue_dirs(d):
                add(cue, source)
            return
        info = project_manifest.inspect(d)
        if info['status'] in ('valid', 'needs_upgrade') or (include_old and info['status'] in ('not_adopted', 'broken')):
            seen.add(d)
            out.append((d, source))

    for d in OPENED:
        add(d, 'opened')
    for d in st['recent']:
        add(d, 'recent')
    for root in SCAN_ROOTS + st['roots']:
        root = os.path.abspath(os.path.expanduser(root))
        if project_manifest.inspect(root)['type'] != 'folder':
            add(root, 'scan')
            continue
        try:
            children = sorted(os.listdir(root))
        except OSError:
            continue
        for name in children:
            if not name.startswith('.') and os.path.isdir(os.path.join(root, name)):
                add(os.path.join(root, name), 'scan')
    return out


def project_dir(pid):
    """The folder of a project id. Unknown ids refresh the registry once (a folder may have appeared). Only a folder
    with a valid manifest is a project; an older format is upgraded here, on first use."""
    if pid not in REGISTRY:
        for d, _src in _candidates(include_old=True):
            REGISTRY[project_id(d)] = d
    d = REGISTRY.get(pid)
    if not d:
        raise KeyError(f'no project with id {pid!r} (open it by path first)')
    info = project_manifest.ensure_current(d)
    if info['type'] != 'project' or info['status'] != 'valid':
        if info['status'] == 'not_adopted':
            raise KeyError(f'{d} is an older project with no project.mgproj.json: adopt it first ({ADOPT_QUESTION})')
        raise KeyError(f'{d} is not a project the mixer can open: ' + '; '.join(info['problems'] or ['no manifest']))
    return d


def _entry(d, source, info=None):
    info = info or project_manifest.inspect(d)
    title, tracks = info.get('title') or os.path.basename(d), 0
    try:
        import daw_session
        data, _sp = daw_session.newest_score(d)
        data = data or {}
        title = info.get('title') or data.get('title') or title
        tracks = len([t for t in (data.get('tracks') or []) if isinstance(t, dict)])
    except Exception:
        pass
    stems = os.path.join(d, 'stems')
    try:
        has_stems = os.path.isdir(stems) and any(f.endswith('.wav') for f in os.listdir(stems))
    except OSError:
        has_stems = False
    pid = project_id(d)
    REGISTRY[pid] = d
    fdir = film_layout.film_dir_of(d)
    film = None
    if fdir:
        fj = film_layout.load_film(fdir)
        film = dict(path=fdir, title=fj.get('title') or os.path.basename(fdir), cue=os.path.basename(d),
                    has_video=bool(film_layout.film_video(fdir, fj)))
    licence = None
    if info['status'] in ('valid', 'needs_upgrade'):
        licence = project_manifest.license_of(d)
    return dict(id=pid, name=os.path.basename(d), path=d, source=source, title=title, tracks=tracks,
                in_skill=d.startswith(ROOT + os.sep), has_stems=has_stems,
                has_telemetry=os.path.exists(os.path.join(stems, 'telemetry.json')), film=film,
                status=info['status'], type=info['type'], kind=info.get('kind'), problems=info.get('problems') or [],
                openable=info['type'] == 'project' and info['status'] in ('valid', 'needs_upgrade'), license=licence)


def opened_id():
    for d in OPENED:
        d = os.path.abspath(os.path.expanduser(d))
        if is_film(d):
            d = next((c for c in film_layout.cue_dirs(d) if is_project(c)), d)
        if is_project(d):
            return project_id(d)
    return None


def list_projects():
    """Every project the server knows; the openable ones first, then older and broken folders (with their status), so
    the page can offer to adopt them."""
    entries = [_entry(d, src) for d, src in _candidates(include_old=True)]
    return [e for e in entries if e['openable']] + [e for e in entries if not e['openable']]


def _old(d, info):
    """The answer for a folder that cannot open yet: the page asks before anything is written."""
    return dict(kind='old' if info['status'] == 'not_adopted' else 'broken', folder=_entry(d, 'opened', info),
                question=ADOPT_QUESTION if info['status'] == 'not_adopted' else None,
                problems=info.get('problems') or [])


def open_path(path, adopt=False):
    """Open a folder from the page: a project is opened and remembered; a folder of projects becomes a scan root.
    An older project (scores but no manifest) is not opened: the answer is kind "old" with the question, and the page
    calls again with adopt=True once the person says yes. A broken manifest comes back as kind "broken" with its errors."""
    if not path or not isinstance(path, str):
        raise ValueError('give the folder path')
    d = os.path.abspath(os.path.expanduser(path.strip()))
    if not os.path.isdir(d):
        raise KeyError(f'{d}: no such folder')
    info = project_manifest.inspect(d)
    if info['status'] in ('not_adopted', 'broken', 'needs_upgrade') and info['type'] != 'folder':
        if info['status'] == 'not_adopted' and adopt:
            project_manifest.adopt_tree(d)
            info = project_manifest.inspect(d)
        elif info['status'] == 'needs_upgrade':
            info = project_manifest.ensure_current(d)
        elif info['status'] == 'not_adopted' or info['status'] == 'broken':
            return _old(d, info)
    if is_film(d):                          # a film: remembered as one folder, listed as its cues
        old = [c for c in film_layout.cue_dirs(d) if project_manifest.inspect(c)['status'] == 'not_adopted']
        if old and adopt:
            fid = (project_manifest.read(d) or {}).get('id')
            for c in old:
                project_manifest.adopt(c, film_id=fid)
            old = []
        cues = [_entry(c, 'opened') for c in film_layout.cue_dirs(d) if is_project(c)]
        if old and not cues:
            return _old(old[0], project_manifest.inspect(old[0]))
        if not cues:
            raise KeyError(f'{d}: a film with no cue projects under cues/')
        _remember(d)
        return dict(kind='film', film=dict(path=d, title=film_layout.load_film(d).get('title')), projects=cues,
                    project=cues[0])
    if is_project(d):
        _remember(d)
        return dict(kind='project', project=_entry(d, 'opened'))
    try:
        names = sorted(os.listdir(d))
    except OSError as exc:
        raise KeyError(f'{d}: {exc}') from None
    found = [os.path.join(d, n) for n in names if not n.startswith('.') and os.path.isdir(os.path.join(d, n))]
    found = [(f, project_manifest.inspect(f)) for f in found]
    found = [(f, i) for f, i in found if i['type'] != 'folder']
    if not found:
        raise KeyError(f'{d}: not a project (no project.mgproj.json) and holds no project folders')
    st = _load_state()
    if d not in st['roots']:
        st['roots'] = [d] + st['roots'][:19]
        _save_state(st)
    return dict(kind='root', projects=[_entry(f, 'scan', i) for f, i in found])


def adopt(path):
    """Adopt an older project or film (the person said yes to the question), then open it."""
    d = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not os.path.isdir(d):
        raise KeyError(f'{d}: no such folder')
    results = project_manifest.adopt_tree(d)
    out = open_path(d)
    out['adopted'] = [dict(path=r['path'], notes=r['notes']) for r in results if r.get('adopted')]
    return out


def _roots():
    """The places the folder browser offers to start from."""
    out, seen = [], set()

    def add(label, p):
        p = os.path.abspath(os.path.expanduser(p))
        if p not in seen and os.path.isdir(p):
            seen.add(p)
            out.append(dict(label=label, path=p))

    add('Home', '~')
    add('This skill\'s projects', os.path.join(ROOT, 'projects'))
    for r in SCAN_ROOTS + _load_state()['roots']:
        add(os.path.basename(r) or r, r)
    if os.name == 'nt':
        import string
        for letter in string.ascii_uppercase:
            drive = f'{letter}:\\'
            if os.path.isdir(drive):
                add(drive, drive)
    else:
        add('/', '/')
    return out


def browse(path=None, show_hidden=False):
    """One folder's child folders, each with its project status (valid, needs_upgrade, not_adopted, broken, or a plain
    folder), for the page's folder browser. Reads names and manifests only; writes nothing."""
    d = os.path.abspath(os.path.expanduser(str(path or '').strip() or '~'))
    if not os.path.isdir(d):
        raise KeyError(f'{d}: no such folder')
    try:
        entries = project_manifest.scan(d, show_hidden=show_hidden)
    except PermissionError as exc:
        raise KeyError(f'{d}: {exc.strerror or "not allowed"}') from None
    here = project_manifest.inspect(d)
    parent = os.path.dirname(d)
    rows = []
    for e in entries:
        rows.append(dict(name=e['name'], path=e['path'], type=e['type'], status=e['status'], title=e.get('title'),
                         kind=e.get('kind'), problems=e.get('problems') or [],
                         id=project_id(e['path']) if e['status'] in ('valid', 'needs_upgrade') else None))
    return dict(path=d, parent=parent if parent != d else None, here=dict(type=here['type'], status=here['status'],
                title=here.get('title'), problems=here.get('problems') or []),
                entries=rows, roots=_roots())


def forget(pid):
    """Drop a project from the recent list; for a film cue, the film (its cues are listed through it)."""
    d = REGISTRY.get(pid) or project_dir(pid)
    drop = {d, film_layout.film_dir_of(d)} - {None}
    st = _load_state()
    st['recent'] = [p for p in st['recent'] if os.path.abspath(p) not in drop]
    _save_state(st)
    for x in drop:
        if x in OPENED:
            OPENED.remove(x)
    return dict(ok=True)


def scores(pdir):
    """[{file, title, tracks, notes}] for every score of a project (unreadable or track-less files are skipped)."""
    out = []
    sd = os.path.join(pdir, 'scores')
    for f in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if not f.endswith('.json'):
            continue
        data = _load_json(os.path.join(sd, f), None)
        tracks = [t for t in (data or {}).get('tracks') or [] if isinstance(t, dict)] if isinstance(data, dict) else []
        if not tracks:
            continue
        out.append(dict(file=f, title=data.get('title') or f, tracks=len(tracks),
                        notes=sum(len(t.get('notes') or []) for t in tracks)))
    return out


def pick_score(pdir, name=None):
    """(path, [scores]) of the score to open. `name` (a file in scores/) wins; else the score whose tracks match the
    rendered stems (daw_session's own rule); else the score with the most notes. File times are not used: a fresh
    clone gives every file the same time, and a scaffold placeholder must not win over the real piece."""
    lst = scores(pdir)
    files = {s['file'] for s in lst}
    if name:
        if name not in files:
            raise KeyError(f'no score {name!r} in {pdir}/scores')
        return os.path.join(pdir, 'scores', name), lst
    stems = os.path.join(pdir, 'stems')
    names = [os.path.splitext(f)[0] for f in os.listdir(stems) if f.endswith('.wav')] if os.path.isdir(stems) else []
    if names:
        try:
            import daw_session
            _data, path = daw_session.newest_score(pdir, stem_names=names)
            if path:
                return path, lst
        except Exception:
            pass
    if not lst:
        return None, lst
    best = max(lst, key=lambda s: (s['notes'], s['tracks']))
    return os.path.join(pdir, 'scores', best['file']), lst

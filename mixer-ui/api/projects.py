"""projects.py - where projects come from. A project is any folder with scores/*.json; it need not be in this repository.

Projects are found three ways, and every one is addressed by an opaque id (a hash of its absolute path), never by a path
in a URL:
  * scan roots: folders whose child folders are projects (`--projects`, repeatable; $MIXER_UI_PROJECTS, os.pathsep
    separated; this skill's projects/ and the current directory by default);
  * opened folders: `--open <dir>` on the command line, or POST /api/open {path} from the page;
  * recent: every folder opened before, kept in the state file (~/.config/music-generator/mixer_ui.json, or
    $MIXER_UI_STATE), so a project outside the repository is listed again next time.
A film (scripts/setup_project.py --new-film) is not a project itself: wherever a film folder is found, its cues
(<film>/cues/<id>, each a project) are listed, and each entry says which film it belongs to.
"""
import hashlib
import os

import film_layout
from common import ROOT, _load_json, _write_json

SCAN_ROOTS = []
OPENED = []
STATE_PATH = os.environ.get('MIXER_UI_STATE') or os.path.join(os.path.expanduser('~'), '.config', 'music-generator',
                                                              'mixer_ui.json')
REGISTRY = {}                           # id -> absolute project folder


def is_project(d):
    sd = os.path.join(d, 'scores')
    try:
        return os.path.isdir(sd) and any(f.endswith('.json') for f in os.listdir(sd))
    except OSError:
        return False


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


def _candidates():
    """(folder, source) for every project the server knows, first occurrence wins."""
    st = _load_state()
    seen, out = set(), []

    def add(d, source):
        d = os.path.abspath(os.path.expanduser(d))
        if film_layout.is_film(d):
            for cue in film_layout.cue_dirs(d):
                add(cue, source)
        elif d not in seen and is_project(d):
            seen.add(d)
            out.append((d, source))

    for d in OPENED:
        add(d, 'opened')
    for d in st['recent']:
        add(d, 'recent')
    for root in SCAN_ROOTS + st['roots']:
        root = os.path.abspath(os.path.expanduser(root))
        if is_project(root) or film_layout.is_film(root):
            add(root, 'scan')
            continue
        try:
            children = sorted(os.listdir(root))
        except OSError:
            continue
        for name in children:
            if not name.startswith('.'):
                add(os.path.join(root, name), 'scan')
    return out


def project_dir(pid):
    """The folder of a project id. Unknown ids refresh the registry once (a folder may have appeared)."""
    if pid not in REGISTRY:
        for d, _src in _candidates():
            REGISTRY[project_id(d)] = d
    d = REGISTRY.get(pid)
    if not d or not is_project(d):
        raise KeyError(f'no project with id {pid!r} (open it by path first)')
    return d


def _entry(d, source):
    title, tracks = os.path.basename(d), 0
    try:
        import daw_session
        data, _sp = daw_session.newest_score(d)
        data = data or {}
        title = data.get('title') or title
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
    return dict(id=pid, name=os.path.basename(d), path=d, source=source, title=title, tracks=tracks,
                in_skill=d.startswith(ROOT + os.sep), has_stems=has_stems,
                has_telemetry=os.path.exists(os.path.join(stems, 'telemetry.json')), film=film)


def opened_id():
    for d in OPENED:
        d = os.path.abspath(os.path.expanduser(d))
        if film_layout.is_film(d):
            d = next((c for c in film_layout.cue_dirs(d) if is_project(c)), d)
        if is_project(d):
            return project_id(d)
    return None


def list_projects():
    return [_entry(d, src) for d, src in _candidates()]


def open_path(path):
    """Open a folder from the page: a project is opened and remembered; a folder of projects becomes a scan root."""
    if not path or not isinstance(path, str):
        raise ValueError('give the folder path')
    d = os.path.abspath(os.path.expanduser(path.strip()))
    if not os.path.isdir(d):
        raise KeyError(f'{d}: no such folder')
    st = _load_state()
    if film_layout.is_film(d):              # a film: remembered as one folder, listed as its cues
        st['recent'] = [d] + [p for p in st['recent'] if os.path.abspath(p) != d][:29]
        _save_state(st)
        if d not in OPENED:
            OPENED.insert(0, d)
        cues = [_entry(c, 'opened') for c in film_layout.cue_dirs(d) if is_project(c)]
        if not cues:
            raise KeyError(f'{d}: a film with no cue projects under cues/')
        return dict(kind='film', film=dict(path=d, title=film_layout.load_film(d).get('title')), projects=cues,
                    project=cues[0])
    if is_project(d):
        st['recent'] = [d] + [p for p in st['recent'] if os.path.abspath(p) != d][:29]
        _save_state(st)
        if d not in OPENED:
            OPENED.insert(0, d)
        return dict(kind='project', project=_entry(d, 'opened'))
    found = [os.path.join(d, n) for n in sorted(os.listdir(d)) if is_project(os.path.join(d, n))]
    if not found:
        raise KeyError(f'{d}: not a project (no scores/*.json) and holds no project folders')
    if d not in st['roots']:
        st['roots'] = [d] + st['roots'][:19]
        _save_state(st)
    return dict(kind='root', projects=[_entry(p, 'scan') for p in found])


def forget(pid):
    """Drop a project from the recent list; for a film cue, the film (its cues are listed through it)."""
    d = project_dir(pid)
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

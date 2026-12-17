"""common.py - paths, the engine import path, the one engine lock and small file helpers shared by the API modules.

The API lives in mixer-ui/api/ and the page in mixer-ui/web/; neither imports the other. The engine (scripts/) is put on
sys.path here, once, so every API module imports engine modules the same way the pipeline does.
"""
import json
import os
import sys
import threading

API_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(API_DIR))          # the skill: mixer-ui/api -> mixer-ui -> root
SCRIPTS = os.path.join(ROOT, 'scripts')
WEB_DIR = os.path.join(os.path.dirname(API_DIR), 'web')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

ENGINE_LOCK = threading.Lock()          # presets.PROJECT_ROOTS and mix_context are process-global: one project at a time

# The distance law's starting values, as mix_engine/placement._place reads them when neither the mix preset's `spatial`
# section nor the space's `distance` block sets them (placement.py: ref_distance 1.5, air_damping 0.40,
# min_cutoff_hz 3200, falloff_scale 0.18).
DISTANCE_LAW_DEFAULTS = dict(air_absorption_ref_distance=1.5, air_absorption_damping=0.40,
                             min_air_cutoff_hz=3200.0, direct_falloff_scale=0.18)

# The length of a test preview (an instrument audition, an arrangement, an ambience, a hit, a preset): minimum,
# default, maximum seconds. One range for every designer, instead of each file's own literal.
TEST_SECONDS = (30.0, 90.0, 180.0)


def test_seconds(asked=None):
    """The length a preview runs for: `asked` seconds, or the default, clamped into TEST_SECONDS (never above the
    maximum, never below the minimum). None asks for the default."""
    lo, dflt, hi = TEST_SECONDS
    if asked is None:
        return dflt
    try:
        v = float(asked)
    except (TypeError, ValueError):
        return dflt
    return max(lo, min(hi, v))




def _load_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return default


def load_json_strict(path, default=None):
    """A JSON object file about to be edited: `default` when it does not exist, a ValueError (HTTP 400) when it cannot
    be parsed or does not hold an object (a `null` root included). A save must never start from None or {} because the
    file on disk is broken: it would overwrite it."""
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ValueError(f'cannot read {os.path.basename(path)} ({exc}); fix or restore the file before saving') from exc
    if not isinstance(data, dict):
        raise ValueError(f'{os.path.basename(path)} does not hold a JSON object; fix or restore the file before saving')
    return data


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write('\n')
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _show(path, pdir=None):
    """A path as the page shows it: inside the project relative to it, inside the skill relative to the skill, else absolute."""
    if not path:
        return None
    a = os.path.abspath(path)
    for base, prefix in ((pdir, ''), (ROOT, '')):
        if base and a.startswith(os.path.abspath(base) + os.sep):
            return prefix + os.path.relpath(a, base).replace('\\', '/')
    return a




_LOCKS_GUARD = threading.Lock()
_PROJECT_LOCKS = {}


def project_lock(pdir):
    """The one write lock of a project folder. Every request that reads, changes and writes a project's files holds it
    from the first read to the last write, so two saves (two tabs, the mixer and a designer) never interleave and drop
    each other's changes. Take it before ENGINE_LOCK, never inside it."""
    key = os.path.normcase(os.path.abspath(pdir))
    with _LOCKS_GUARD:
        lk = _PROJECT_LOCKS.get(key)
        if lk is None:
            lk = _PROJECT_LOCKS[key] = threading.RLock()
        return lk


def file_token(path):
    """A file's version as the page last saw it: a hash of its bytes (absent: '-'). Size and time alone miss a rewrite
    of the same length within the file system's time resolution."""
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha1(fh.read()).hexdigest()[:16]
    except OSError:
        return '-'


def project_version(pdir):
    """One token for everything a mixer save edits: every score and every preset of the project. The page sends it back
    with a save; a different token means another tab, a designer or the engine changed a file since the page loaded."""
    import hashlib
    h = hashlib.sha1()
    for sub in ('scores', 'presets'):
        root = os.path.join(pdir, sub)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for f in sorted(filenames):
                if f.endswith('.json'):
                    p = os.path.join(dirpath, f)
                    h.update(f'{os.path.relpath(p, pdir)}:{file_token(p)};'.encode('utf-8'))
    return h.hexdigest()[:16]


def backup_dir(pdir):
    """A new, empty folder <project>/.ui_backups/<time>[-n]/ that no other save shares: two saves in the same second
    each keep their own copy of the files they replace."""
    import time
    base = os.path.join(pdir, '.ui_backups', time.strftime('%Y%m%d-%H%M%S'))
    path, n = base, 1
    while True:
        try:
            os.makedirs(path)
            return path
        except FileExistsError:
            n += 1
            path = f'{base}-{n}'


def backup(pdir, paths):
    """Copy every existing file of `paths` to a new <project>/.ui_backups/<stamp>/ (relative paths kept) before a save
    replaces it. Returns the backup folder as the page shows it, or None when nothing existed."""
    import shutil
    existing = [f for f in paths if f and os.path.exists(f)]
    if not existing:
        return None
    bdir = backup_dir(pdir)
    for f in existing:
        dst = os.path.join(bdir, _backup_rel(f, pdir))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(f, dst)
    return _show(bdir, pdir)


def _backup_rel(path, pdir):
    """Where a file goes inside a backup folder: its path in the project, or `_outside/<name>` for a file elsewhere
    (a relative path with .. would land outside the backup folder)."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(pdir))
    if rel.startswith('..') or os.path.isabs(rel):
        return os.path.join('_outside', os.path.basename(path))
    return rel


def preset_root(pdir, body):
    """Where a UI save writes a preset: the project's presets/ or, with "to": "library", the user's preset library
    (presets.user_dir(), read by every project). Returns (root, label for messages)."""
    if (body or {}).get('to') == 'library':
        import presets
        return presets.user_dir(), 'your library'
    return os.path.join(pdir, 'presets'), 'this project'


def write_all(pdir, files):
    """Write several JSON files as one save: every file is backed up, then written to a temporary file next to it; only
    when all of them are written are they moved into place. If moving one fails, the ones already moved are restored from
    the backup, so a save either lands whole or not at all. `files`: {path: data}. Returns the backup folder (shown) or None."""
    import shutil
    paths = list(files)
    bshown = backup(pdir, paths)
    bdir = os.path.join(pdir, bshown) if bshown and not os.path.isabs(bshown) else bshown
    tmps = {}
    try:
        for path, data in files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.write('\n')
            tmps[path] = tmp
    except Exception:
        for tmp in tmps.values():
            if os.path.exists(tmp):
                os.remove(tmp)
        raise
    done = []
    try:
        for path in paths:
            existed = os.path.exists(path)
            os.replace(tmps[path], path)
            done.append((path, existed))
    except Exception as exc:
        stuck = []
        for path, existed in done:                 # put back what this save already replaced
            try:
                if existed and bdir:
                    shutil.copy2(os.path.join(bdir, _backup_rel(path, pdir)), path)
                elif not existed:
                    os.remove(path)
            except OSError as rexc:
                stuck.append(f'{_show(path, pdir)} ({rexc})')
        for tmp in tmps.values():
            if os.path.exists(tmp):
                os.remove(tmp)
        if stuck:                                  # never hide a half-written project behind the first error
            raise OSError(f'the save failed ({exc}) and these files could not be put back, so they hold the new version: '
                          f'{"; ".join(stuck)}. The old ones are in {bshown}') from exc
        raise
    return bshown

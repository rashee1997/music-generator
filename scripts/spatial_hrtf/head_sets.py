"""head_sets.py - which measured head a binaural render uses when the piece does not name one, and where sets live.

The primary head set is SADIE II subject H11 (University of York, Zenodo record 12092466, Apache License 2.0): an
in-the-ear HRIR set measured on a real human head over a full sphere. It is fetched on demand into the skill's
gitignored store `<skill>/libs/hrtf/` by `python scripts/hrtf_libs.py get h11` (setup_project.py does it once), so
no dataset binary is committed. When it is not on the machine, the bundled FABIAN dummy head
(`python -m spatial_hrtf.data`, CC BY 4.0) is the fallback, and the render says so once.

What `immersive.hrtf.dataset` means:

    ""  / "default"        the primary set (sadie_h11), else FABIAN with a one-time notice
    "sadie_h11"            the primary set by name: missing is an error, not a silent fallback
    "fabian" / "bundled"   the FABIAN dummy head, always (pins a piece mixed before the switch)
    "<name>"               <project>/presets/hrtf/<name>.sofa|.mat, then <skill>/libs/hrtf/<name>.sofa|.mat
    "<path>"               used as given

Sample rates: SADIE II ships each subject at 44.1, 48 and 96 kHz. `hrtf_libs.py` keeps the 44.1 kHz file as
`<name>.sofa` (the engine's binaural rate) and the others as `rates/<name>_<rate>.sofa`; `rate_file` finds the one
measured at a render's own rate, so a 48 kHz direct path reads 48 kHz data instead of a resampled 44.1 kHz set.

Only `os` is imported here, so the gate, the setup script and `headsets.py list` can resolve a set on a machine
whose scientific packages are not installed yet.
"""
import os

PRIMARY = 'sadie_h11'                 # SADIE II, human subject H11
PRIMARY_SUBJECT = 'H11'
FALLBACK = 'fabian'                   # the bundled dummy head (spatial_hrtf.data)
DEFAULT_NAMES = ('', 'default')       # what a piece that names no set writes
FALLBACK_NAMES = ('fabian', 'bundled')
EXTS = ('.sofa', '.mat')
FETCH_PRIMARY = f'python scripts/hrtf_libs.py get {PRIMARY_SUBJECT.lower()}'

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORE = os.path.join(SKILL_ROOT, 'libs', 'hrtf')
RATES_DIR = 'rates'


def is_default(name):
    return str(name or '').strip().lower() in DEFAULT_NAMES


def is_fallback(name):
    return str(name or '').strip().lower() in FALLBACK_NAMES


def _project_dirs(project_roots=None):
    if project_roots is None:
        try:
            import presets
            project_roots = presets.PROJECT_ROOTS
        except Exception:
            project_roots = []
    return [os.path.join(os.path.dirname(r), 'presets', 'hrtf') for r in project_roots]


def find(name, project_roots=None, store=None):
    """Path of the set called `name`: a project's presets/hrtf/ first (the latest project added wins, as in
    presets.py), then the skill store. None when there is no such file."""
    name = str(name or '').strip()
    if not name:
        return None
    dirs = list(reversed(_project_dirs(project_roots))) + [store or STORE]
    for d in dirs:
        for ext in EXTS:
            p = os.path.join(d, name + ext)
            if os.path.exists(p):
                return p
    return None


def primary_path(project_roots=None, store=None):
    """The primary set's file, or None when it has not been fetched."""
    return find(PRIMARY, project_roots, store)


def resolve(name, project_roots=None, store=None):
    """(path, set name) for a preset's `immersive.hrtf.dataset`. path None means the bundled FABIAN set.

    The default falls back to FABIAN when the primary set is missing (the third value of `explain` says so); every
    other name that cannot be found raises FileNotFoundError, because a piece that names a head must get that head.
    """
    raw = str(name or '').strip()
    if is_fallback(raw):
        return None, FALLBACK
    if is_default(raw):
        p = primary_path(project_roots, store)
        return (p, PRIMARY) if p else (None, FALLBACK)
    if os.path.exists(raw):
        return raw, os.path.splitext(os.path.basename(raw))[0]
    p = find(raw, project_roots, store)
    if p:
        return p, raw
    hint = (f'fetch it with `{FETCH_PRIMARY}`' if raw.lower() == PRIMARY else
            'put the listener\'s set in a project presets/hrtf/, fetch a SADIE II subject with '
            '`python scripts/hrtf_libs.py get <subject>`, or give a path')
    raise FileNotFoundError(f'no presets/hrtf/{raw}.sofa or .mat in any project and no libs/hrtf/{raw}.sofa in the '
                            f'skill; {hint}')


def explain(name, project_roots=None, store=None):
    """(path, set name, note): note is '' when the piece gets the set it asked for, else one line saying why not."""
    path, used = resolve(name, project_roots, store)
    note = ''
    if is_default(name) and used == FALLBACK:
        note = (f'the primary head set {PRIMARY} (SADIE II {PRIMARY_SUBJECT}) is not on this machine, so the FABIAN '
                f'dummy head is used; fetch it with `{FETCH_PRIMARY}`')
    return path, used, note


def rate_file(path, sr):
    """The same set measured at `sr`, kept beside it as rates/<name>_<sr>.sofa, or None."""
    if not path:
        return None
    stem, ext = os.path.splitext(os.path.basename(path))
    p = os.path.join(os.path.dirname(path), RATES_DIR, f'{stem}_{int(sr)}{ext}')
    return p if os.path.exists(p) else None

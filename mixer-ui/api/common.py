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




def _load_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    os.replace(tmp, path)


def _show(path, pdir=None):
    """A path as the page shows it: inside the project relative to it, inside the skill relative to the skill, else absolute."""
    if not path:
        return None
    a = os.path.abspath(path)
    for base, prefix in ((pdir, ''), (ROOT, '')):
        if base and a.startswith(os.path.abspath(base) + os.sep):
            return prefix + os.path.relpath(a, base).replace('\\', '/')
    return a




def backup(pdir, paths):
    """Copy every existing file of `paths` to <project>/.ui_backups/<stamp>/ (relative paths kept) before a save
    replaces it. Returns the backup folder as the page shows it, or None when nothing existed."""
    import shutil
    import time
    bdir = os.path.join(pdir, '.ui_backups', time.strftime('%Y%m%d-%H%M%S'))
    done = False
    for f in paths:
        if f and os.path.exists(f):
            dst = os.path.join(bdir, os.path.relpath(f, pdir))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(f, dst)
            done = True
    return _show(bdir, pdir) if done else None

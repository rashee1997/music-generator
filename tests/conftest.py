"""Every test process compiles numba into the engine's own cache (scripts/numba_cache.py explains why)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numba_cache  # noqa: F401,E402

# the user's preset library (scripts/presets.py user_dir) is read by every project: point it at an empty folder so a
# library on this machine never changes what a test hears or checks
os.environ['MUSICGEN_USER_PRESETS'] = tempfile.mkdtemp(prefix='musicgen_user_presets_')

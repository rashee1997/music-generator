"""Every test process compiles numba into the engine's own cache (scripts/numba_cache.py explains why)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numba_cache  # noqa: F401,E402

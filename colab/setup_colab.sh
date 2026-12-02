#!/usr/bin/env bash
# Prepare a Colab (or any fresh Linux) VM to run this engine. Idempotent. Usage: bash colab/setup_colab.sh
# PY=<python> overrides the interpreter (default python3). Nothing here changes the engine: it installs requirements.txt
# (falling back to the same list with the pins relaxed to >=), tinysoundfont, ffmpeg and fetches the SoundFont once.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-python3}"
export MUSICGEN_CACHE="${MUSICGEN_CACHE:-$HOME/.cache/music-generator}"

if ! command -v ffmpeg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
  (apt-get update -qq && apt-get install -y -qq ffmpeg libsndfile1) >/dev/null 2>&1 || echo "[setup] ffmpeg not installed: MP3 and mux steps will fail"
fi

"$PY" -m pip install -q --upgrade pip
if ! "$PY" -m pip install -q -r requirements.txt; then
  echo "[setup] pinned install failed on $("$PY" --version): retrying with the pins relaxed to >="
  sed 's/==/>=/' requirements.txt > "${TMPDIR:-/tmp}/requirements.relaxed.txt"
  "$PY" -m pip install -q -r "${TMPDIR:-/tmp}/requirements.relaxed.txt"
fi
"$PY" -m pip install -q --no-deps tinysoundfont

"$PY" - <<'PY'
import importlib, sys
sys.path.insert(0, 'scripts')
bad = []
for m in ('numpy', 'scipy', 'soundfile', 'pedalboard', 'pyloudnorm', 'librosa', 'pretty_midi', 'matplotlib', 'tinysoundfont'):
    try:
        importlib.import_module(m)
    except Exception as e:
        bad.append(f'{m}: {e}')
try:
    import jit_compat
    print('[setup] numba JIT:', jit_compat.HAVE_NUMBA)
except Exception as e:
    bad.append(f'jit_compat: {e}')
import soundbank
print('[setup] SoundFont:', soundbank.ensure_soundfont())
import numpy, scipy
print('[setup] python', sys.version.split()[0], 'numpy', numpy.__version__, 'scipy', scipy.__version__)
if bad:
    print('[setup] FAILED:', *bad, sep='\n  ')
    sys.exit(1)
print('[setup] ready')
PY

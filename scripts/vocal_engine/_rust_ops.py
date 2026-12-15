"""_rust_ops - bridge to the `musicgen_dsp_rs` singing-source kernels.

The installed Rust extension is the preferred vocal-source path, enabled with
`MUSICGEN_RUST=1` (mirroring the mixing engine's `MUSICGEN_RUST_MIX`). Every
wrapper returns None when the extension is absent, the call fails, or
MUSICGEN_NO_RUST / MUSICGEN_NO_JIT forces the pure-Python twin. The force-off
switches still win. `setup_skill.py --check` reports whether the expected
extension is installed.

Python keeps every decision; these only run per-sample arithmetic. The Python
reference lives next to the caller (e.g. source.pulse) and is the parity twin.
"""
import os

_EXT = None
_TRIED = False


def _disabled():
    if str(os.environ.get("MUSICGEN_NO_RUST", "")).strip() or str(
        os.environ.get("MUSICGEN_NO_JIT", "")
    ).strip():
        return True
    return str(os.environ.get("MUSICGEN_RUST", "")).strip().lower() not in (
        "1", "true", "yes",
    )


def ext():
    """Return the loaded extension module, or None (cached after first try)."""
    global _EXT, _TRIED
    if _TRIED:
        return _EXT
    _TRIED = True
    if _disabled():
        return None
    try:
        import musicgen_dsp_rs as m  # noqa: WPS433 (optional dependency by design)
        _EXT = m
    except Exception:
        _EXT = None
    return _EXT


def glottal_pulse(phi, oq, sq, closure):
    """Rust port of vocal_engine.source.pulse, or None to use the numpy twin.

    `phi` is a single-cycle phase track in [0, 1) (or wrapped by the caller).
    Returns a float64 numpy array, or None if the Rust path is unavailable.
    """
    m = ext()
    if m is None or not hasattr(m, "glottal_pulse_f64"):
        return None
    try:
        import numpy as np
        arr = np.ascontiguousarray(phi, dtype=np.float64)
        return m.glottal_pulse_f64(arr, float(oq), float(sq), float(closure))
    except Exception:
        return None

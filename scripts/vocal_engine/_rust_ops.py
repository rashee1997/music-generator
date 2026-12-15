"""_rust_ops - optional bridge to the `musicgen_dsp_rs` singing-source kernels.

Mirrors `spatial_hrtf/_rust_ops.py`: the Rust extension is optional. Every
wrapper returns None when the extension is absent, the call fails, or
MUSICGEN_NO_RUST / MUSICGEN_NO_JIT forces the pure-Python twin, so the engine
runs bit-for-bit the same algorithms without Rust and nothing fails on import.

Python keeps every decision; these only run per-sample arithmetic. The Python
reference lives next to the caller (e.g. source.pulse) and is the parity twin.
"""
import os

_EXT = None
_TRIED = False


def _disabled():
    return bool(os.environ.get("MUSICGEN_NO_RUST") or os.environ.get("MUSICGEN_NO_JIT"))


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

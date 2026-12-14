"""containers.py - signal-splitting device containers (multiband, mid_side, layer) for fx_engine."""
import numpy as np
from scipy import signal


def _split_multiband(x, crossovers_hz, sr):
    arr = np.ascontiguousarray(x, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    try:
        import musicgen_dsp_rs as _rs
        if hasattr(_rs, 'multiband_split_f32'):
            return [np.asarray(b, dtype=np.float32) for b in _rs.multiband_split_f32(arr, [float(f) for f in crossovers_hz], float(sr))]
    except Exception:
        pass
    bands = []
    rem = arr.astype(np.float64)
    for fc in crossovers_hz:
        f = min(float(fc), sr * 0.48)
        sos_lp = signal.butter(2, f, btype='low', fs=sr, output='sos')
        sos_hp = signal.butter(2, f, btype='high', fs=sr, output='sos')
        lo = signal.sosfilt(sos_lp, signal.sosfilt(sos_lp, rem, axis=0), axis=0)
        hi = signal.sosfilt(sos_hp, signal.sosfilt(sos_hp, rem, axis=0), axis=0)
        bands.append(lo.astype(np.float32))
        rem = hi
    bands.append(rem.astype(np.float32))
    return bands


def apply_container(step, x, sr, apply_fn, seed=0):
    """Execute a `multiband`, `mid_side`, or `layer` container step on stereo audio `x`."""
    kind = str(step.get('type') or '').lower()
    arr = np.asarray(x, dtype=np.float32)
    stereo = arr.ndim == 2 and arr.shape[1] == 2
    if not stereo:
        arr = np.column_stack([arr, arr])

    if kind == 'multiband':
        xovers = [float(f) for f in (step.get('crossovers_hz') or [250.0, 2500.0])]
        bands = _split_multiband(arr, xovers, sr)
        chains = step.get('chains') or [[] for _ in bands]
        out = np.zeros_like(arr)
        for bi, b in enumerate(bands):
            ch = chains[bi] if bi < len(chains) else []
            out += apply_fn(b, sr, ch, seed=seed + bi * 17) if ch else b
        return out if stereo else out.mean(axis=1)

    if kind == 'mid_side':
        mid = 0.5 * (arr[:, 0] + arr[:, 1])
        side = 0.5 * (arr[:, 0] - arr[:, 1])
        m_ch = step.get('mid') or []
        s_ch = step.get('side') or []
        mid_p = apply_fn(np.column_stack([mid, mid]), sr, m_ch, seed=seed + 1)[:, 0] if m_ch else mid
        side_p = apply_fn(np.column_stack([side, side]), sr, s_ch, seed=seed + 2)[:, 0] if s_ch else side
        out = np.column_stack([mid_p + side_p, mid_p - side_p]).astype(np.float32)
        return out if stereo else out.mean(axis=1)

    if kind == 'layer':
        chains = step.get('chains') or []
        if not chains:
            return x
        out = np.zeros_like(arr)
        for li, ch in enumerate(chains):
            out += apply_fn(arr.copy(), sr, ch, seed=seed + li * 31)
        return out if stereo else out.mean(axis=1)

    raise ValueError(f'unknown container type: {kind!r}')

"""modulators.py - unified device-chain modulators (lfo, follower, step, random_sh, curve, math).

Allows any fx_engine device parameter to be modulated by an audio envelope follower, LFO,
step sequencer, sample-and-hold random, breakpoint curve, or nested math combination.
"""
import math
import numpy as np

MOD_TYPES = ('lfo', 'follower', 'step', 'random_sh', 'curve', 'math')


def eval_modulator(spec, n, sr, audio=None, seed=0, resolved=None):
    """Evaluate one modulator spec over `n` samples -> float64 array in [-1, 1] or [0, 1]."""
    kind = str(spec.get('type') or 'lfo').lower()
    t = np.arange(n, dtype=np.float64) / float(sr)
    if kind == 'lfo':
        hz = float(spec.get('hz', 1.0))
        phase = float(spec.get('phase', 0.0)) * 2.0 * math.pi
        shape = str(spec.get('shape', 'sine')).lower()
        ph = (2.0 * math.pi * hz * t + phase) % (2.0 * math.pi)
        if shape == 'triangle':
            return 2.0 * np.abs(ph / math.pi - 1.0) - 1.0
        if shape == 'saw':
            return ph / math.pi - 1.0
        if shape == 'square':
            return np.where(ph < math.pi, 1.0, -1.0)
        return np.sin(ph)
    if kind == 'follower':
        if audio is None or len(audio) == 0:
            return np.zeros(n, dtype=np.float64)
        arr = np.asarray(audio, dtype=np.float64)
        mono = arr.mean(axis=1) if arr.ndim == 2 else arr
        att = float(spec.get('attack_ms', 8.0))
        rel = float(spec.get('release_ms', 120.0))
        try:
            import musicgen_dsp_rs as _rs
            if hasattr(_rs, 'eval_envelope_follower_f64'):
                env = np.asarray(_rs.eval_envelope_follower_f64(np.ascontiguousarray(mono), att, rel, float(sr)), dtype=np.float64)
                return np.clip(env * float(spec.get('gain', 1.0)), 0.0, 1.0)
        except Exception:
            pass
        att_a = math.exp(-1.0 / (max(0.1, att) * 1e-3 * sr))
        rel_a = math.exp(-1.0 / (max(1.0, rel) * 1e-3 * sr))
        env = np.zeros(len(mono), dtype=np.float64)
        cur = 0.0
        for i, v in enumerate(np.abs(mono)):
            a = att_a if v > cur else rel_a
            cur = a * cur + (1.0 - a) * v
            env[i] = cur
        return np.clip(env * float(spec.get('gain', 1.0)), 0.0, 1.0)
    if kind == 'step':
        steps = [float(v) for v in (spec.get('steps') or [0.0, 1.0])]
        rate_hz = float(spec.get('hz', 4.0))
        idx = (np.floor(t * rate_hz).astype(int)) % max(1, len(steps))
        return np.asarray(steps, dtype=np.float64)[idx]
    if kind == 'random_sh':
        rate_hz = float(spec.get('hz', 4.0))
        rng = np.random.default_rng(int(seed) + int(spec.get('seed', 0)))
        n_steps = max(1, int(math.ceil(n / float(sr) * rate_hz)) + 1)
        vals = rng.uniform(-1.0, 1.0, size=n_steps)
        idx = np.clip(np.floor(t * rate_hz).astype(int), 0, n_steps - 1)
        return vals[idx]
    if kind == 'curve':
        pts = spec.get('points') or [[0.0, 0.0], [1.0, 1.0]]
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        u = np.linspace(0.0, 1.0, n, dtype=np.float64)
        return np.interp(u, xs, ys)
    if kind == 'math':
        a_id = str(spec.get('a') or '')
        b_id = str(spec.get('b') or '')
        op = str(spec.get('op') or 'add').lower()
        va = resolved.get(a_id, np.zeros(n)) if resolved else np.zeros(n)
        vb = resolved.get(b_id, np.zeros(n)) if resolved else np.zeros(n)
        if op == 'mul':
            return va * vb
        if op == 'sub':
            return va - vb
        return np.clip(va + vb, -1.0, 1.0)
    raise ValueError(f'unknown modulator type: {kind!r}')


def apply_modulators(step, audio, sr, seed=0):
    """Evaluate `step['modulators']` and return a copy of `step` with modulated scalar/automate targets."""
    mods = step.get('modulators')
    if not mods:
        return step
    n = len(audio)
    resolved = {}
    for m in mods:
        mid = str(m.get('id') or m.get('type') or f'mod{len(resolved)}')
        resolved[mid] = eval_modulator(m, n, sr, audio=audio, seed=seed, resolved=resolved)
    out = dict(step)
    for m in mods:
        mid = str(m.get('id') or m.get('type'))
        sig = resolved[mid]
        for tgt in (m.get('targets') or []):
            param = str(tgt.get('param') or '')
            if not param:
                continue
            base = float(out.get(param, tgt.get('base', 0.0)))
            depth = float(tgt.get('depth', 0.0))
            val = float(np.mean(base + depth * sig))
            if 'min' in tgt:
                val = max(float(tgt['min']), val)
            if 'max' in tgt:
                val = min(float(tgt['max']), val)
            out[param] = val
    return out

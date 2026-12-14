"""note_fx.py - declarative Note FX chain (arp, note_echo, scala_tuning, harmonize, chance) and per-note MPE curves."""
import math
import numpy as np

NOTE_FX_TYPES = ('arp', 'note_echo', 'scala_tuning', 'harmonize', 'chance')


def parse_scala(text):
    """Parse a Scala (.scl) tuning string into a list of cents offsets [0.0, ..., 1200.0]."""
    lines = [ln.strip() for ln in str(text).splitlines() if ln.strip() and not ln.strip().startswith('!')]
    if len(lines) < 2:
        raise ValueError('invalid Scala .scl: missing description or note count')
    n = int(lines[1].split()[0])
    cents = [0.0]
    for ln in lines[2:2 + n]:
        tok = ln.split()[0]
        if '/' in tok:
            num, den = tok.split('/', 1)
            cents.append(1200.0 * math.log2(float(num) / float(den)))
        elif '.' in tok:
            cents.append(float(tok))
        else:
            cents.append(1200.0 * math.log2(float(tok)))
    return cents


def apply(notes, chain, seed=0):
    """Apply an ordered list of Note FX steps to a list of note dicts ({t, d, p, v, ...})."""
    if not chain or not notes:
        return notes
    cur = [dict(n) for n in notes]
    rng = np.random.default_rng(int(seed))
    for step in chain:
        if not isinstance(step, dict):
            continue
        kind = str(step.get('type') or '').lower()
        if kind == 'chance':
            prob = float(np.clip(step.get('prob', 1.0), 0.0, 1.0))
            cur = [n for n in cur if float(rng.random()) <= prob]
        elif kind == 'harmonize':
            ivs = [int(x) for x in (step.get('intervals') or [7])]
            v_sc = float(step.get('vel_scale', 0.8))
            added = []
            for n in cur:
                added.append(n)
                for iv in ivs:
                    hn = dict(n, p=int(np.clip(int(n['p']) + iv, 0, 127)))
                    if 'v' in hn:
                        hn['v'] = max(1, min(127, int(round(float(hn['v']) * v_sc))))
                    added.append(hn)
            cur = added
        elif kind == 'note_echo':
            delay_b = float(step.get('delay_beats', 0.5))
            repeats = max(0, int(step.get('repeats', 2)))
            decay = float(step.get('vel_decay', 0.65))
            out = []
            for n in cur:
                out.append(n)
                v0 = float(n.get('v', 90))
                for r in range(1, repeats + 1):
                    en = dict(n, t=float(n['t']) + r * delay_b, v=max(1, int(round(v0 * (decay ** r)))))
                    out.append(en)
            cur = out
        elif kind == 'arp':
            rate_b = max(0.05, float(step.get('rate_beats', 0.25)))
            mode = str(step.get('mode', 'up')).lower()
            octaves = max(1, int(step.get('octaves', 1)))
            by_t = {}
            for n in cur:
                by_t.setdefault(round(float(n['t']), 4), []).append(n)
            out = []
            for _t, grp in sorted(by_t.items()):
                grp_sorted = sorted(grp, key=lambda x: int(x['p']))
                if mode == 'down':
                    grp_sorted = list(reversed(grp_sorted))
                elif mode == 'updown' and len(grp_sorted) > 2:
                    grp_sorted = grp_sorted + list(reversed(grp_sorted[1:-1]))
                pool = []
                for oc in range(octaves):
                    for g in grp_sorted:
                        pool.append(dict(g, p=min(127, int(g['p']) + 12 * oc)))
                t_start = float(grp[0]['t'])
                dur_total = max(float(g.get('d', 1.0)) for g in grp)
                k = 0
                while k * rate_b < dur_total - 1e-6:
                    src = pool[k % len(pool)]
                    out.append(dict(src, t=t_start + k * rate_b, d=min(rate_b * 0.95, dur_total - k * rate_b)))
                    k += 1
            cur = out
        elif kind == 'scala_tuning':
            cents_tbl = step.get('cents')
            if not cents_tbl and step.get('scl'):
                cents_tbl = parse_scala(step['scl'])
            if cents_tbl and len(cents_tbl) >= 2:
                root = int(step.get('root_midi', 60))
                n_deg = len(cents_tbl) - 1
                oct_cents = float(cents_tbl[-1])
                for n in cur:
                    diff = int(n['p']) - root
                    octv, deg = divmod(diff, n_deg)
                    target_cents = octv * oct_cents + float(cents_tbl[deg])
                    et_cents = diff * 100.0
                    n['c'] = round(float(n.get('c', 0.0)) + (target_cents - et_cents), 3)
        else:
            raise ValueError(f'unknown note_fx type: {kind!r}')
    cur.sort(key=lambda x: float(x['t']))
    return cur


def apply_mpe_note(y, mpe, sr, f0_hz=220.0):
    """Apply per-note MPE curves (`pitch_cents`, `pressure`, `timbre`) to a single rendered note."""
    if not isinstance(mpe, dict) or y is None or len(y) < 8:
        return y
    arr = np.asarray(y, dtype=np.float64)
    n = len(arr)
    u = np.linspace(0.0, 1.0, n)

    pc = mpe.get('pitch_cents')
    if pc:
        cents = np.interp(u, [float(p[0]) for p in pc], [float(p[1]) for p in pc])
        rate = 2.0 ** (cents / 1200.0)
        pos = np.clip(np.cumsum(rate) - rate[0], 0.0, n - 1)
        if arr.ndim == 2:
            arr = np.column_stack([np.interp(pos, np.arange(n), arr[:, c]) for c in range(arr.shape[1])])
        else:
            arr = np.interp(pos, np.arange(n), arr)

    pr = mpe.get('pressure')
    if pr:
        gain = np.clip(np.interp(u, [float(p[0]) for p in pr], [float(p[1]) for p in pr]), 0.0, 2.0)
        arr = arr * (gain[:, None] if arr.ndim == 2 else gain)

    tb = mpe.get('timbre')
    if tb:
        expr = np.clip(np.interp(u, [float(p[0]) for p in tb], [float(p[1]) for p in tb]), 0.0, 1.0)
        try:
            import musicgen_dsp_rs as _rs
            if hasattr(_rs, 'spectral_bloom_f64'):
                if arr.ndim == 2:
                    arr = np.column_stack([
                        np.asarray(_rs.spectral_bloom_f64(np.ascontiguousarray(arr[:, c]), np.ascontiguousarray(expr), float(f0_hz), 8.0, float(sr)), dtype=np.float64)
                        for c in range(arr.shape[1])
                    ])
                else:
                    arr = np.asarray(_rs.spectral_bloom_f64(np.ascontiguousarray(arr), np.ascontiguousarray(expr), float(f0_hz), 8.0, float(sr)), dtype=np.float64)
        except Exception:
            pass

    return arr.astype(np.float32)

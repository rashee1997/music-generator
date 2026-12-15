"""Track modifiers and mix macros: settings that move by themselves, on top of the score's automation.

A score may carry two top-level blocks next to `automation` (automation.py):

    "modifiers": {
      "<track>": [
        {"id": "wobble", "type": "lfo", "wave": "sine", "sync": "transport", "rate": "1/4", "depth": 1.0,
         "targets": [{"param": "gain_db", "amount": -4}, {"param": "pan", "amount": 0.3}]},
        {"id": "gate", "type": "step", "rate": "1/16", "steps": [1, 0, 0.6, 0], "bipolar": false,
         "targets": [{"param": "gain_db", "amount": -18}]},
        {"id": "pump", "type": "follower", "source": "kick", "attack_ms": 5, "release_ms": 180, "bipolar": false,
         "targets": [{"param": "gain_db", "amount": -8}]}
      ]
    },
    "macros": [{"name": "Wide", "value": 0.4, "targets": [{"track": "pad", "param": "pan", "amount": -0.5}]}]

Types, each giving a signal w(t):

    lfo         wave sine | triangle | saw | ramp | square, one cycle per `rate`             -1..1
    step        `steps` (2 to 64 values, -1..1), one step per `rate`, looping                 -1..1
    random      a new seeded value every `rate` (`smooth`: glide to it)                       -1..1
    breakpoint  `points` [[u, v], ...] (u 0..1 of the cycle, v -1..1), joined in lines, looping -1..1
    follower    the level of track `source` (itself by default) with `attack_ms`, `release_ms`
                and `gain_db` (sensitivity)                                                   0..1
    tracker     the part's own notes: `mode` pitch (`low`..`high` MIDI) or velocity, held from
                each note start to the next                                                   -1..1 / 0..1

`sync`: transport (default; `rate` a note length: "1/4" one beat, "1" a whole bar of 4/4, "1/8d" dotted, "1/8t"
triplet, or a number of beats; the cycle is locked to beat 0, so it follows tempo changes), note (the same rate,
restarted at each note start of the part) or free (`rate_hz` cycles per second from 0 s). `phase` 0..1 shifts the
cycle. `bipolar` (default true) maps the signal to -1..1, false to 0..1. `depth` 0..1 scales it. `seed` makes random
repeatable: the same seed is the same sequence in the render and in the page.

Each target adds `w * depth * amount` to its setting, with `amount` in the setting's own unit (dB for gain_db,
-1..1 balance for pan, a factor for send), on top of the automation lane (or the part's own setting when it has no
lane), and the sum is kept inside the setting's range. A macro adds `value * amount` (value 0..1) to each target.
Targets are any setting of the part that the registry knows (params.py): gain_db, pan, send, mute, send.<bus> and
fx.<i>.<value> (fx.<i>.params.<name> for a plugin), in that setting's own unit; an effect value without a lane moves
from the value set in the chain. inst.* settings are read per note from lanes only. There is no limit on how many
modifiers a part carries: each one is one more curve to evaluate, which the render-budget rows count.

The page evaluates the same rules (mixer-ui/web/js/modifiers.js); test_mixer_modifiers.py holds the two together.
"""
import math

import numpy as np

import automation

TYPES = ('lfo', 'step', 'random', 'breakpoint', 'follower', 'tracker')
WAVES = ('sine', 'triangle', 'saw', 'ramp', 'square')
SYNCS = ('transport', 'note', 'free')
TARGETS = ('gain_db', 'pan', 'send')
UNIPOLAR_TYPES = ('follower',)
MAX_MODS = 8                      # the page's first row; more are allowed and counted by render_budget.py
HOP_S = 0.02                      # the resolution of the curve a modifier adds to a lane (50 per second, as the page)


# ------------------------------------------------------------------------------------------------ the random source
def _u32(x):
    return int(x) & 0xFFFFFFFF


def hash01(seed, i):
    """A repeatable value in 0..1 for step `i` of seed `seed` (murmur3's finaliser; modifiers.js has the same)."""
    h = _u32(_u32(int(seed) * 0x9E3779B1) ^ _u32(int(i) * 0x85EBCA77))
    h ^= h >> 16
    h = _u32(h * 0x85EBCA6B)
    h ^= h >> 13
    h = _u32(h * 0xC2B2AE35)
    h ^= h >> 16
    return h / 4294967296.0


# ------------------------------------------------------------------------------------------------ reading
def rate_beats(rate):
    """A note length as quarter-note beats: "1/4" 1, "1/8d" 0.75, "1/8t" 1/3, "2" 8 (two whole notes), 1.5 1.5."""
    if isinstance(rate, (int, float)) and not isinstance(rate, bool):
        b = float(rate)
    else:
        s = str(rate or '').strip().lower()
        k = 1.0
        if s.endswith('d'):
            k, s = 1.5, s[:-1]
        elif s.endswith('t'):
            k, s = 2.0 / 3.0, s[:-1]
        try:
            if '/' in s:
                a, b0 = s.split('/', 1)
                b = 4.0 * float(a) / float(b0) * k
            else:
                b = 4.0 * float(s) * k
        except (ValueError, ZeroDivisionError):
            raise ValueError(f'rate "{rate}": a note length such as "1/4", "1/8d", "1/16t", "1", or a number of beats')
    if not (math.isfinite(b) and 1.0 / 64.0 <= b <= 256.0):
        raise ValueError(f'rate "{rate}": between a 1/256 note and 64 bars')
    return b


def clean(mod, track_names=None):
    """One modifier with its defaults filled in. Raises ValueError with what is wrong."""
    if not isinstance(mod, dict):
        raise ValueError('a modifier is an object {type, rate, depth, targets, ...}')
    m = dict(mod)
    t = m.get('type')
    if t not in TYPES:
        raise ValueError(f'type "{t}" is not one of {", ".join(TYPES)}')
    m['sync'] = m.get('sync') or 'transport'
    if m['sync'] not in SYNCS:
        raise ValueError(f'sync "{m["sync"]}" is not one of {", ".join(SYNCS)}')
    if m['sync'] == 'free':
        hz = float(m.get('rate_hz', 1.0))
        if not (math.isfinite(hz) and 0.01 <= hz <= 40.0):
            raise ValueError('rate_hz is 0.01..40')
        m['rate_hz'] = hz
    else:
        m['rate_beats'] = rate_beats(m.get('rate', '1/4'))
    for k, lo, hi, d in (('depth', 0.0, 1.0, 1.0), ('phase', 0.0, 1.0, 0.0)):
        v = float(m.get(k, d))
        if not (math.isfinite(v) and lo <= v <= hi):
            raise ValueError(f'{k} is {lo:g}..{hi:g}')
        m[k] = v
    m['bipolar'] = bool(m.get('bipolar', t not in UNIPOLAR_TYPES and not (t == 'tracker' and m.get('mode') == 'velocity')))
    m['seed'] = int(m.get('seed', 1))
    if t == 'lfo':
        m['wave'] = m.get('wave') or 'sine'
        if m['wave'] not in WAVES:
            raise ValueError(f'wave "{m["wave"]}" is not one of {", ".join(WAVES)}')
    elif t == 'step':
        st = m.get('steps')
        if not isinstance(st, list) or not 2 <= len(st) <= 64:
            raise ValueError('steps is a list of 2 to 64 values')
        m['steps'] = [max(-1.0, min(1.0, float(x))) for x in st]
    elif t == 'random':
        m['smooth'] = bool(m.get('smooth', False))
    elif t == 'breakpoint':
        pts = m.get('points')
        if not isinstance(pts, list) or not 1 <= len(pts) <= 16:
            raise ValueError('points is a list of 1 to 16 [u, v] pairs')
        out = []
        for p in pts:
            u, v = float(p[0]), float(p[1])
            if not (0.0 <= u <= 1.0 and -1.0 <= v <= 1.0):
                raise ValueError(f'point {p!r}: u is 0..1 and v is -1..1')
            out.append([u, v])
        m['points'] = sorted(out)
    elif t == 'follower':
        for k, lo, hi, d in (('attack_ms', 0.1, 2000.0, 10.0), ('release_ms', 1.0, 5000.0, 200.0), ('gain_db', -24.0, 24.0, 0.0)):
            v = float(m.get(k, d))
            if not lo <= v <= hi:
                raise ValueError(f'{k} is {lo:g}..{hi:g}')
            m[k] = v
        if m.get('source') is not None and track_names and str(m['source']) not in track_names:
            raise ValueError(f'source "{m["source"]}" is not a part of the score')
    elif t == 'tracker':
        m['mode'] = m.get('mode') or 'pitch'
        if m['mode'] not in ('pitch', 'velocity'):
            raise ValueError('mode is pitch or velocity')
        m['low'], m['high'] = int(m.get('low', 36)), int(m.get('high', 96))
        if not 0 <= m['low'] < m['high'] <= 127:
            raise ValueError('low and high are MIDI notes, low below high')
    tg = m.get('targets') or []
    if not isinstance(tg, list):
        raise ValueError('targets is a list of {param, amount}')
    out = []
    for x in tg:
        param, a = _target(x)
        out.append(dict(param=param, amount=a))
    m['targets'] = out
    return m


def _target(x):
    """(param, amount) of one target, checked against the registry (params.py). Raises ValueError."""
    import params as reg
    if not isinstance(x, dict) or not isinstance(x.get('param'), str):
        raise ValueError(f'target {x!r}: {{param, amount}}')
    param = x['param']
    if param.startswith('inst.'):
        raise ValueError(f'target {param}: an instrument setting is read per note; draw it as an automation lane')
    try:
        rng = reg.info('_part', param)
    except ValueError as exc:
        raise ValueError(f'target {param}: {exc}') from None
    a = float(x.get('amount', 0.0))
    if not math.isfinite(a):
        raise ValueError(f'target {param}: amount is a number')
    if rng['low'] is not None and abs(a) > rng['high'] - rng['low']:
        raise ValueError(f'target {param}: amount is at most {rng["high"] - rng["low"]:g} either way')
    return param, a


def problems(score):
    """Everything wrong with the score's `modifiers` and `macros` blocks, as sentences (empty = good)."""
    out = []
    names = {str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or [] if isinstance(t, dict)}
    block = score.get('modifiers')
    if block is not None:
        if not isinstance(block, dict):
            out.append('modifiers: an object {track: [modifiers]}')
        else:
            for tname, mods in block.items():
                if names and str(tname) not in names:
                    out.append(f'modifiers.{tname}: not a track of the score')
                    continue
                if not isinstance(mods, list):
                    out.append(f'modifiers.{tname}: a list of modifiers')
                    continue
                ids = set()
                for i, m in enumerate(mods):
                    try:
                        c = clean(m, names)
                    except (TypeError, ValueError, IndexError) as exc:
                        out.append(f'modifiers.{tname}[{i}]: {exc}')
                        continue
                    if c.get('id') is not None:
                        if c['id'] in ids:
                            out.append(f'modifiers.{tname}[{i}]: id "{c["id"]}" is used twice')
                        ids.add(c['id'])
    macros = score.get('macros')
    if macros is not None:
        if not isinstance(macros, list):
            out.append('macros: a list of {name, value, targets}')
        else:
            seen = set()
            for i, mc in enumerate(macros):
                try:
                    _clean_macro(mc, names)
                except (TypeError, ValueError) as exc:
                    out.append(f'macros[{i}]: {exc}')
                    continue
                if mc.get('name') in seen:
                    out.append(f'macros[{i}]: the name "{mc.get("name")}" is used twice')
                seen.add(mc.get('name'))
    return out


def _clean_macro(mc, names=None):
    if not isinstance(mc, dict) or not str(mc.get('name') or '').strip():
        raise ValueError('a macro is {name, value, targets}')
    v = float(mc.get('value', 0.0))
    if not (math.isfinite(v) and 0.0 <= v <= 1.0):
        raise ValueError('value is 0..1')
    out = []
    for x in mc.get('targets') or []:
        param, a = _target(x)
        if names and str(x.get('track')) not in names:
            raise ValueError(f'target {x!r}: track is a part of the score')
        out.append(dict(track=str(x['track']), param=param, amount=a))
    return dict(name=str(mc['name']), value=v, targets=out)


# ------------------------------------------------------------------------------------------------ evaluating
def _wave(kind, ph):
    fr = ph - np.floor(ph)
    if kind == 'triangle':
        return 1.0 - 4.0 * np.abs(fr - 0.5)
    if kind == 'saw':
        return 2.0 * fr - 1.0
    if kind == 'ramp':
        return 1.0 - 2.0 * fr
    if kind == 'square':
        return np.where(fr < 0.5, 1.0, -1.0)
    return np.sin(2.0 * np.pi * ph)


def signal(m, t_s, beats, note_starts=None, notes=None, envelope=None):
    """w(t) of one cleaned modifier at times `t_s` (seconds) whose beats are `beats`, mapped to its polarity and
    scaled by its depth. `note_starts` (sorted beats) serve note sync, `notes` [(beat, pitch, velocity)] the tracker,
    `envelope(t_s)` (0..1) the follower."""
    t_s = np.asarray(t_s, dtype=np.float64)
    beats = np.asarray(beats, dtype=np.float64)
    if m['sync'] == 'free':
        cyc = t_s * m['rate_hz']
    else:
        b = beats
        if m['sync'] == 'note' and note_starts is not None and len(note_starts):
            ns = np.asarray(note_starts, dtype=np.float64)
            j = np.searchsorted(ns, b, side='right') - 1
            b = np.where(j >= 0, b - ns[np.clip(j, 0, None)], b)
        cyc = b / m['rate_beats']
    cyc = cyc + m['phase']
    t = m['type']
    uni = False
    if t == 'lfo':
        w = _wave(m['wave'], cyc)
    elif t == 'step':
        st = np.asarray(m['steps'])
        w = st[np.floor(cyc).astype(np.int64) % len(st)]
    elif t == 'random':
        k = np.floor(cyc).astype(np.int64)
        a = np.array([hash01(m['seed'], i) for i in range(int(k.min()) if k.size else 0, (int(k.max()) + 2) if k.size else 1)])
        base = int(k.min()) if k.size else 0
        v0 = a[k - base] * 2.0 - 1.0
        if m['smooth']:
            v1 = a[k - base + 1] * 2.0 - 1.0
            w = v0 + (v1 - v0) * automation.shape(cyc - np.floor(cyc), 's')
        else:
            w = v0
    elif t == 'breakpoint':
        pts = m['points']
        u = cyc - np.floor(cyc)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        # one cycle loops: the last point joins the first one of the next cycle
        w = np.interp(u, [xs[-1] - 1.0] + xs + [xs[0] + 1.0], [ys[-1]] + ys + [ys[0]])
    elif t == 'follower':
        uni = True
        w = envelope(t_s) if envelope is not None else np.zeros_like(t_s)
    else:                                                       # tracker
        if not notes:
            w = np.zeros_like(t_s)
        else:
            nb = np.array([n[0] for n in notes])
            j = np.searchsorted(nb, beats, side='right') - 1
            if m['mode'] == 'velocity':
                uni = True
                vals = np.array([n[2] for n in notes])
            else:
                vals = np.clip((np.array([n[1] for n in notes]) - m['low']) / float(m['high'] - m['low']), 0, 1) * 2 - 1
            w = np.where(j >= 0, vals[np.clip(j, 0, None)], 0.0)
    w = np.asarray(w, dtype=np.float64)
    if uni and m['bipolar']:
        w = 2.0 * w - 1.0
    elif not uni and not m['bipolar']:
        w = 0.5 * (w + 1.0)
    return w * m['depth']


def follower_envelope(x, sr, attack_ms, release_ms, gain_db=0.0, rate=200.0):
    """The level of audio `x` (n or n x ch) as a 0..1 envelope sampled `rate` times a second: the peak of each block,
    followed with the attack and release time constants. Returns (times, values)."""
    x = np.asarray(x, dtype=np.float32)
    if x.ndim > 1:
        x = np.max(np.abs(x), axis=1)
    else:
        x = np.abs(x)
    hop = max(1, int(round(sr / rate)))
    n = len(x) // hop
    if n <= 0:
        return np.zeros(1), np.zeros(1)
    blocks = x[:n * hop].reshape(n, hop).max(axis=1) * (10.0 ** (gain_db / 20.0))
    dt = hop / float(sr)
    ka = 1.0 - math.exp(-dt / max(1e-4, attack_ms / 1000.0))
    kr = 1.0 - math.exp(-dt / max(1e-3, release_ms / 1000.0))
    env = np.empty(n)
    e = 0.0
    for i, v in enumerate(np.minimum(blocks, 1.0)):
        e += (v - e) * (ka if v > e else kr)
        env[i] = e
    return np.arange(n) * dt, env


def _vel(v):
    """A note's velocity as 0..1, whether the score writes 0..1 or MIDI 1..127."""
    v = float(v)
    return v / 127.0 if v > 1.0 else v


def _beats_of(tm, t_s, end_beat):
    """The beats at times `t_s` through a tempo map that only goes beats -> seconds."""
    grid = np.linspace(0.0, max(1.0, end_beat), int(max(64, end_beat * 16)) + 1)
    secs = np.array([float(tm.sec(b)) for b in grid])
    t_s = np.asarray(t_s, dtype=np.float64)
    out = np.interp(t_s, secs, grid)
    past = t_s > secs[-1]                                    # past the grid: the last tempo carries on
    out[past] = grid[-1] + (t_s[past] - secs[-1]) * (grid[-1] - grid[-2]) / max(1e-9, secs[-1] - secs[-2])
    return out


def _range(tname, param, statics):
    """(low, high, neutral) of a target on a part. An effect value takes its range and its set value from the part's
    chain (statics[tname]['_chain']); without a known range it is left unclipped."""
    if param in automation.PARAMS:
        return automation.PARAMS[param]
    import params as reg
    chain = ((statics or {}).get(tname) or {}).get('_chain')
    try:
        got = reg.info(tname, param, chain=chain)
    except ValueError as exc:
        raise ValueError(f'modifier on {tname}: {exc}') from None
    lo = -np.inf if got['low'] is None else got['low']
    hi = np.inf if got['high'] is None else got['high']
    neutral = got['neutral'] if got.get('neutral') is not None else (0.0 if got['low'] is None else got['low'])
    return lo, hi, float(neutral)


def apply(score, tm, lanes_s, statics, duration_s, stems=None, sr=48000):
    """The lanes in seconds ({track: {param: [[t, v, shape], ...]}}) with every modifier and macro added. `statics`
    is {track: {param: value}} of each part's own setting where it has no lane (its pan, say). `stems` ({name:
    audio}) feeds the followers; a follower whose source has no audio stays at rest and is reported.
    Returns (lanes, notes) where notes are sentences for the log."""
    mods = score.get('modifiers') or {}
    macros = [_clean_macro(m) for m in score.get('macros') or []]
    if not mods and not macros:
        return lanes_s, []
    names = {str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or [] if isinstance(t, dict)}
    tracks = {str(t.get('name') or t.get('instrument')): t for t in score.get('tracks') or [] if isinstance(t, dict)}
    notes_out = []
    end_beat = max([float(n.get('t', 0)) + float(n.get('d', 0)) for t in tracks.values() for n in t.get('notes') or []] + [4.0])
    dur = max(float(duration_s), float(tm.sec(end_beat)))
    t_s = np.arange(0.0, dur + HOP_S, HOP_S)
    beats = _beats_of(tm, t_s, end_beat + 64)
    add = {}                                                   # {track: {param: array}}
    env_cache = {}
    for tname, ml in mods.items():
        tr = tracks.get(str(tname)) or {}
        tn = sorted(((float(n.get('t', 0)), float(n.get('p', 60)), _vel(n.get('v', 0.8))) for n in tr.get('notes') or []
                     if isinstance(n, dict)), key=lambda q: q[0])
        starts = [n[0] for n in tn]
        for raw in ml or []:
            m = clean(raw, names)
            envf = None
            if m['type'] == 'follower':
                src = str(m.get('source') or tname)
                key = (src, m['attack_ms'], m['release_ms'], m['gain_db'])
                if key not in env_cache:
                    audio = (stems or {}).get(src)
                    if audio is None:
                        env_cache[key] = None
                        notes_out.append(f'modifier "{m.get("id") or "follower"}" on {tname}: no audio of "{src}" in this mix, so it rests')
                    else:
                        env_cache[key] = follower_envelope(audio, sr, m['attack_ms'], m['release_ms'], m['gain_db'])
                ev = env_cache[key]
                if ev is not None:
                    envf = (lambda ts, ev=ev: np.interp(ts, ev[0], ev[1], right=0.0))
            w = signal(m, t_s, beats, starts, tn, envf)
            for tg in m['targets']:
                acc = add.setdefault(str(tname), {}).setdefault(tg['param'], np.zeros_like(t_s))
                acc += w * tg['amount']
    offsets = {}
    for mc in macros:
        for tg in mc['targets']:
            offsets.setdefault(tg['track'], {}).setdefault(tg['param'], 0.0)
            offsets[tg['track']][tg['param']] += mc['value'] * tg['amount']
    out = {k: dict(v) for k, v in (lanes_s or {}).items()}
    for tname in set(add) | set(offsets):
        for param in set(add.get(tname, {})) | set(offsets.get(tname, {})):
            lo, hi, neutral = _range(tname, param, statics)
            lane = (lanes_s.get(tname) or {}).get(param)
            if lane:
                base = automation.curve(lane, t_s)
            else:
                base = np.full_like(t_s, float(((statics or {}).get(tname) or {}).get(param, neutral)))
            v = base + add.get(tname, {}).get(param, 0.0) + offsets.get(tname, {}).get(param, 0.0)
            v = np.clip(v, lo, hi)
            if tname in add and param in add[tname]:
                out.setdefault(tname, {})[param] = [[round(float(a), 4), round(float(b), 5), 'linear'] for a, b in zip(t_s, v)]
            elif lane:                                         # a macro only: the lane moved as a whole
                out.setdefault(tname, {})[param] = [[p[0], float(np.clip(p[1] + offsets[tname][param], lo, hi))] + list(p[2:]) for p in lane]
            else:
                out.setdefault(tname, {})[param] = [[0.0, float(v[0]), 'linear'], [round(dur, 4), float(v[0]), 'linear']]
    return out, notes_out

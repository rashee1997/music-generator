# SPDX-License-Identifier: AGPL-3.0-or-later
"""engine.py - play humanised note events through an SFZ instrument, on the CPU, with what a sampled library needs.

Per note:
  layer       the regions whose key range holds the note and whose keyswitch is the current one, grouped by velocity
              range. Between two adjacent layers the engine crossfades with equal power over `vel_xfade` velocity units
              centred on their boundary (0 = the hard switch SFZ itself does), so a crescendo changes the recording, not
              only the level, and never jumps.
  expression  the track's dynamics curve is an expression gain, as CC11 on the sfizz path (0 dB at 1, -dyn_range_db
              at 0). With `dyn_xfade` it also moves the note's layer position while it sounds (what a mod-wheel
              crossfade does in a commercial library): position(t) = velocity + dyn_depth x 127 x
              (curve(t) - curve(onset)), so a crescendo inside a held note changes the recording, not only the level.
  take        `seq_length`/`seq_position` cycle per layer (round robin); `lorand`/`hirand` draw from a seeded generator,
              so a render repeats exactly.
  pitch       2 ** ((key - pitch_keycenter + transpose) / 12 + (tune + c) / 1200), read with 4-point cubic Hermite
              interpolation (TinySoundFont reads linearly; Hermite keeps transposition images lower).
  length      a note held past the steady part of its recording is extended by a phase-aligned crossfaded loop inside
              that part (a recorded release is never played mid-note, a decaying note is never looped).
  envelope    `ampeg_attack` (linear) at the start; at the note-off an exponential release that is 60 dB down after
              `ampeg_release` seconds; the level is the region's `volume` x (velocity / 127) ** 2 (SFZ amp_veltrack 100).

What it does not do (said, not faked): legato transition samples, filters, LFOs, vibrato, release-trigger
regions and the SFZ <effect> bus. `sfz.ignored_opcodes(path)` lists the opcodes a patch uses that are not played.
"""
import threading

import numpy as np

from . import pool
from .sfz import parse

def defaults():
    """The engine defaults: references/data/presets/sampler/sampler.json `defaults` (a project overrides them there; an sfz
    block overrides them for one part). Keys, numbers and their provenance live in that file, not here."""
    import engine_data
    return engine_data.block('sampler', 'defaults')


def _steady():
    import engine_data
    return engine_data.block('sampler', 'steady')


def _db(x):
    return 10.0 ** (float(x) / 20.0)


def legato_config(v):
    """None (off), or the legato settings: references/data/presets/sampler/sampler.json `legato`, with a dict's keys laid
    over it. An unknown key is an error, never ignored."""
    if not v:
        return None
    import deep_merge
    import engine_data
    base = engine_data.block('sampler', 'legato')
    if isinstance(v, dict):
        bad = sorted(set(v) - set(base))
        if bad:
            raise ValueError(f'sfz block legato: unknown key(s) {bad}; known: {sorted(base)}')
        base = deep_merge.merge(base, v)
    return base


def bend_config():
    """The score-level bend (`gl` / `gs`) settings: references/data/presets/sampler/sampler.json `bend`."""
    import engine_data
    return engine_data.block('sampler', 'bend')


def bend_ratio(glide_cents, glide_s, sr, n, cfg=None):
    """n playback-rate multipliers for a note written with `gl` (cents) and `gs` (seconds): it starts `glide_cents` off pitch
    and slides in along (1 - age/gs)^curve_power, as the General MIDI path does. None when the note carries no bend."""
    if not glide_cents:
        return None
    cfg = cfg or bend_config()
    cents = float(np.clip(glide_cents, -cfg['max_cents'], cfg['max_cents']))
    gs = float(np.clip(cfg['glide_s'] if glide_s is None else glide_s, cfg['min_s'], cfg['max_s']))
    age = np.arange(n) / float(sr)
    slide = cents * (1.0 - np.minimum(age / gs, 1.0)) ** float(cfg['curve_power'])
    return 2.0 ** (slide / 1200.0)


def pedal_release(t_end, pedal):
    """When a note written to end at `t_end` really lets go under a sustain pedal [(t_s, 0..127)]: at once when the pedal is
    up, else when it next comes up (the last pedal event when it never does)."""
    state = 0
    for t, v in pedal:
        if t <= t_end:
            state = v
        else:
            break
    if state < 64:
        return t_end
    for t, v in pedal:
        if t > t_end and v < 64:
            return t
    return max(t_end, pedal[-1][0]) if pedal else t_end


def find_joins(items, lg):
    """{index of the note that arrives: index of the note it joins} for notes written as one bow stroke.

    `items` are dicts with t, end, dur, p and an optional art. A note joins the unjoined earlier note that is nearest in pitch
    among those that end within `max_gap_s` before it starts (or still sound when it starts), within `max_interval_semitones`;
    a chord changing joins voice by voice. A short note, a leap, a rest between and a staccato-type articulation start a new
    bow."""
    order = sorted(range(len(items)), key=lambda k: (items[k]['t'], items[k]['p']))
    taken, joins = set(), {}
    never = {str(a) for a in lg['never_join_art']}
    for pos, i in enumerate(order):
        b = items[i]
        if b['dur'] < lg['min_note_s'] or str(b.get('art', '')) in never:
            continue
        best = None
        for j in order[max(0, pos - int(lg['search_notes'])):pos][::-1]:
            a = items[j]
            if j in taken or a['t'] >= b['t'] - 1e-6 or a['dur'] < lg['min_note_s'] or str(a.get('art', '')) in never:
                continue
            gap = b['t'] - a['end']
            dp = abs(b['p'] - a['p'])
            if gap > lg['max_gap_s'] or gap < -float(lg['max_overlap_s']) or dp > lg['max_interval_semitones']:
                continue
            key = (dp, max(gap, 0.0), a['p'])
            if best is None or key < best[0]:
                best = (key, j)
        if best is not None:
            joins[i] = best[1]
            taken.add(best[1])
    return joins


def glide_ratio(glide_s, semitones, sr, n):
    """n playback-rate multipliers: the previous note's pitch (`semitones` away) easing to the note's own over `glide_s`."""
    g = np.zeros(n)
    k = min(n, int(glide_s * sr))
    if k > 1:
        g[:k] = 0.5 * (1.0 + np.cos(np.pi * np.arange(k) / k))
    return 2.0 ** (g * semitones / 12.0)


class Patch:
    """An SFZ instrument: its regions, checked for missing samples, and the round-robin counters of one render."""

    def __init__(self, path):
        self.path = str(path)
        self.regions = parse(self.path)
        if not self.regions:
            raise ValueError(f'{self.path}: no playable <region>')
        import os
        missing = [r['sample'] for r in self.regions if not os.path.exists(r['sample'])]
        if missing:
            raise FileNotFoundError(f'{self.path}: {len(missing)} sample file(s) missing, first: {missing[0]}')
        defaults = [r['sw_default'] for r in self.regions if r.get('sw_default') is not None]
        self.sw_default = defaults[0] if defaults else None
        self._lock = threading.Lock()

    def candidates(self, key, sw):
        out = []
        for r in self.regions:
            if not (r['lokey'] <= key <= r['hikey']):
                continue
            last = r.get('sw_last')
            if last is not None and sw is not None and last != sw:
                continue
            out.append(r)
        return out


def _layers(regs):
    """[(lovel, hivel, [regions])] sorted by velocity."""
    by = {}
    for r in regs:
        by.setdefault((int(r['lovel']), int(r['hivel'])), []).append(r)
    return [(lo, hi, rs) for (lo, hi), rs in sorted(by.items())]


def layer_weights(layers, vel, xf):
    """(n_layers, len(vel)) equal-power weights for velocities `vel` (array). Outside every crossfade window one layer
    has weight 1; inside the window around the boundary between layer i and i+1 the two share cos/sin."""
    vel = np.atleast_1d(np.asarray(vel, dtype=float))
    n = len(layers)
    w = np.zeros((n, len(vel)))
    centres = np.array([(lo + hi) / 2.0 for lo, hi, _ in layers])
    # the layer each velocity sits in (nearest centre when it falls in a gap)
    idx = np.zeros(len(vel), dtype=int)
    for i, (lo, hi, _) in enumerate(layers):
        idx[(vel >= lo - 0.5) & (vel <= hi + 0.5)] = i
    outside = np.ones(len(vel), dtype=bool)
    for i, (lo, hi, _) in enumerate(layers):
        outside &= ~((vel >= lo - 0.5) & (vel <= hi + 0.5))
    if outside.any():
        idx[outside] = np.argmin(np.abs(vel[outside, None] - centres[None, :]), axis=1)
    w[idx, np.arange(len(vel))] = 1.0
    if xf > 0 and n > 1:
        for i in range(n - 1):
            b = (layers[i][1] + layers[i + 1][0]) / 2.0
            a0, a1 = b - xf / 2.0, b + xf / 2.0
            m = (vel > a0) & (vel < a1)
            if not m.any():
                continue
            t = (vel[m] - a0) / (a1 - a0)
            w[:, m] = 0.0
            w[i, m] = np.cos(t * np.pi / 2.0)
            w[i + 1, m] = np.sin(t * np.pi / 2.0)
    return w


def hermite(x, start, ratio, n):
    """n output frames of x (N, C) read from `start` at `ratio` source frames per output frame (4-point cubic Hermite).
    Frames past the end of x are zero. `ratio` may be an array of n ratios (a pitch glide): the read position is its running sum."""
    if np.ndim(ratio):
        r = np.asarray(ratio, dtype=np.float64)[:n]
        pos = start + np.concatenate(([0.0], np.cumsum(r[:-1])))
    else:
        pos = start + np.arange(n) * ratio
    i = np.floor(pos).astype(np.int64)
    f = (pos - i)[:, None].astype(np.float32)
    xp = np.concatenate([x[:1] * 0, x, np.zeros((4, x.shape[1]), dtype=x.dtype)])
    i = i + 1
    valid = i + 2 < len(xp)
    ic = np.clip(i, 1, len(xp) - 3)
    xm1, x0, x1, x2 = xp[ic - 1], xp[ic], xp[ic + 1], xp[ic + 2]
    c1 = 0.5 * (x1 - xm1)
    c2 = xm1 - 2.5 * x0 + 2.0 * x1 - 0.5 * x2
    c3 = 0.5 * (x2 - xm1) + 1.5 * (x0 - x1)
    y = ((c3 * f + c2) * f + c1) * f + x0
    y[~valid] = 0.0
    return y.astype(np.float32)


def steady_region(x, sr):
    """(start, end) frames of the part of a recording that holds its level, or None for a decaying note.

    Many sustain recordings end with the player's own release (VSCO 2 CE: the last 15-30 % of a trombone or viola take
    falls 30-45 dB). Looping must stay inside the steady part, and a note held past it must not fall into that release."""
    st = _steady()
    L = len(x)
    win = max(256, sr // 50)
    m = x.mean(axis=1) if x.ndim == 2 else x
    rms = np.sqrt(np.convolve(m * m, np.ones(win) / win, 'same')) + 1e-12
    ref = float(np.median(rms[int(st['ref_from'] * L):int(st['ref_to'] * L)]))
    ok = np.where(rms >= ref * 10 ** (-float(st['drop_db']) / 20.0))[0]
    if not len(ok):
        return None
    start = max(int(st['start_min'] * L), int(ok[0]))
    end = int(ok[-1])
    if end - start < float(st['min_s']) * sr:
        return None
    a_db = 20 * np.log10(np.median(rms[start:start + win * 5]))
    b_db = 20 * np.log10(np.median(rms[max(start, end - win * 5):end]))
    if a_db - b_db > float(st['slope_db']):
        return None
    return start, end


def extend(x, need, sr, xf_s, region=None):
    """x lengthened to at least `need` frames by looping a steady part (`region`, default 40 %..90 %) with a crossfade,
    the loop end moved to the lag of best correlation with the loop start (within 25 ms) so the seam keeps its phase.
    Everything after the loop end (a recorded release) is dropped: the engine's own envelope releases the note."""
    L = len(x)
    a, b = region if region else (int(0.4 * L), int(0.9 * L))
    a = max(int(a), 1)
    b = min(int(b), L - 1)
    if region is None and L >= need:
        return x
    st = _steady()
    m = x.mean(axis=1)
    w = min(int(float(st['match_window_s']) * sr), (b - a) // 4)
    search = int(float(st['search_s']) * sr)
    ref = m[a:a + w]
    best, best_b = -np.inf, b
    for bb in range(max(a + 4 * w, b - search), max(a + 4 * w + 1, min(L - w, b + search, b + 1))):
        seg = m[bb:bb + w]
        c = float(np.dot(ref, seg) / (np.linalg.norm(ref) * np.linalg.norm(seg) + 1e-12))
        if c > best:
            best, best_b = c, bb
    b = best_b
    xf = max(16, min(int(xf_s * sr), (b - a) // 3))
    loop = x[a:b]
    out = [x[:b]]
    total = b
    ramp = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
    while total < need:
        prev = out[-1]
        head = loop[:xf] * ramp + prev[-xf:] * (1.0 - ramp) if len(prev) >= xf else loop[:xf]
        out[-1] = prev[:-xf] if len(prev) >= xf else prev
        out.append(np.concatenate([head, loop[xf:]]))
        total = sum(len(o) for o in out)
    return np.concatenate(out)


def _pick(patch, layer_key, regs, cfg, counters, rng):
    """The regions of one layer that play this note: one round-robin take, one random take, or all of a stack."""
    seq = [r for r in regs if int(r.get('seq_length') or 1) > 1]
    if seq:
        length = max(int(r['seq_length']) for r in seq)
        with patch._lock:
            k = counters.get(layer_key, 0)
            counters[layer_key] = k + 1
        pos = (k % length) + 1 if cfg['round_robin'] else 1
        chosen = [r for r in seq if int(r['seq_position']) == pos] or [seq[0]]
        return chosen + [r for r in regs if r not in seq]
    rand = [r for r in regs if (r.get('lorand') or 0.0) > 0.0 or (r.get('hirand') if r.get('hirand') is not None else 1.0) < 1.0]
    if rand:
        u = float(rng.uniform()) if cfg['round_robin'] else 0.0
        chosen = [r for r in rand if r['lorand'] <= u < r['hirand']] or [rand[0]]
        return chosen + [r for r in regs if r not in rand]
    return regs


def _region_audio(r, p, cents, n_need, sr, cfg, join=None, bend=None):
    """One region's audio for a note. `join` = (legato settings, glide semitones) starts the note where the recording has
    settled and slides its pitch in from the previous note."""
    x = pool.load(r['sample'], sr)
    start = int(r.get('offset') or 0)
    ratio = 2.0 ** ((p - int(r['pitch_keycenter']) + int(r.get('transpose') or 0)) / 12.0
                    + (float(r.get('tune') or 0.0) + float(cents)) / 1200.0)
    region = steady_region(x, sr) if (cfg['loop'] or join) else None
    if join:
        lg, semis = join
        if lg['skip_attack'] == 'steady' and region:
            skip = region[0]
        else:
            skip = int(float(lg['skip_fallback_s']) * sr)
        start += min(skip, int(float(lg['skip_max_s']) * sr), len(x) // 2)
        if semis and abs(semis) <= lg['glide_max_semitones']:
            ratio = ratio * glide_ratio(lg['glide_s'], semis, sr, n_need)
    if bend is not None:                                   # a written `gl`/`gs`: the pitch slides in from `gl` cents away
        ratio = ratio * bend
    need_src = int(start + (np.sum(ratio) if np.ndim(ratio) else n_need * ratio)) + 8
    if cfg['loop']:
        if region and need_src > region[1]:
            x = extend(x, need_src, sr, cfg['loop_xfade_s'], region)
    y = hermite(x, start, ratio, n_need)
    pan = float(r.get('pan') or 0.0) / 100.0
    if pan:
        y = y * np.array([min(1.0, 1.0 - pan), min(1.0, 1.0 + pan)], dtype=np.float32)
    return y * np.float32(_db(r.get('volume') or 0.0))


def _envelope(n, sr, attack, dur_n, release):
    env = np.ones(n, dtype=np.float32)
    na = int(attack * sr)
    if na > 1:
        env[:min(na, n)] = np.linspace(0.0, 1.0, na, dtype=np.float32)[:min(na, n)]
    if dur_n < n:
        t = np.arange(n - dur_n, dtype=np.float32) / sr
        rel = (10.0 ** (-3.0 * t / max(release, 1e-3))).astype(np.float32)
        nf = min(len(rel), max(8, int(0.005 * sr)))
        rel[-nf:] *= np.linspace(1.0, 0.0, nf, dtype=np.float32)
        env[dur_n:] *= rel
    return env


def _fades(n, kind):
    s = np.linspace(0.0, 1.0, n, dtype=np.float32)
    if kind == 'linear':
        return 1.0 - s, s                                     # (fade-out, fade-in): flat level for a repeated pitch
    return np.cos(s * np.pi / 2.0), np.sin(s * np.pi / 2.0)  # equal power between two different pitches


def _envelope_join(n, sr, attack, dur_n, release, fade_in, fade_out):
    """The note's envelope when it is part of a join: a fade-in instead of the recorded attack, and a fade-out through the next
    note's start instead of a release. `fade_out` = (first sample, curve)."""
    env = np.ones(n, dtype=np.float32)
    if fade_in is not None:
        m = min(len(fade_in), n)
        env[:m] = fade_in[:m]
    else:
        na = int(attack * sr)
        if na > 1:
            env[:min(na, n)] = np.linspace(0.0, 1.0, na, dtype=np.float32)[:min(na, n)]
    if fade_out is not None:
        k0, curve = fade_out
        k0 = min(max(k0, 0), n)
        m = min(len(curve), n - k0)
        env[k0:k0 + m] *= curve[:m]
        env[k0 + m:] = 0.0
    elif dur_n < n:
        t = np.arange(n - dur_n, dtype=np.float32) / sr
        rel = (10.0 ** (-3.0 * t / max(release, 1e-3))).astype(np.float32)
        nf = min(len(rel), max(8, int(0.005 * sr)))
        rel[-nf:] *= np.linspace(1.0, 0.0, nf, dtype=np.float32)
        env[dur_n:] *= rel
    return env


def render_events(patch, events, sr, cfg=None, dyn_level=None, report=False, seed=0, pedal=None):
    """Stereo float32 (N, 2) for `events` ([{t, dur, p, v (1-127), art?, c? (cents)}]) played through `patch`.
    `dyn_level(t)` is the track's dynamics curve (0..1, 1 = as written); None is flat. `pedal` is a sustain pedal
    [(t_s, 0..127)]: a note written to end under it lets go when it lifts. The block's `legato` (see legato_config) joins
    notes written as one bow stroke. With report=True returns (audio, sorted keys that had no region)."""
    c = defaults()
    c.update(cfg or {})
    lg = legato_config(c.get('legato'))
    pedal = sorted((float(t), int(v)) for t, v in (pedal or []))
    rng = np.random.default_rng(int(seed if seed else c['seed']))
    counters = {}
    ks = {str(k): int(v) for k, v in (c.get('keyswitches') or {}).items()}
    notes, missing, end = [], set(), 0.0
    sw = patch.sw_default
    for e in sorted(events, key=lambda e: float(e['t'])):
        art = e.get('art')
        if art and str(art) in ks:
            sw = ks[str(art)]
        elif ks and not art:
            sw = patch.sw_default
        regs = patch.candidates(int(e['p']), sw)
        if not regs:
            missing.add(int(e['p']))
            continue
        rel = max(max(float(r.get('ampeg_release') or 0.0) for r in regs), c['min_release_s'])
        hold = max(float(e['dur']), 0.0)
        if pedal:
            hold = max(hold, pedal_release(float(e['t']) + hold, pedal) - float(e['t']))
        notes.append((e, regs, rel, hold))
        end = max(end, float(e['t']) + hold + rel)
    # a key struck again while it is still down replaces the earlier strike (GM does, and so does the sfizz guard in
    # sfz_render.midi_for): without this, three or four copies of one pitch stack, out of phase, ten dB louder and beating
    ret = float(c['retrigger_release_s'])
    cut = {}
    if ret > 0 and notes:
        nxt_on = {}
        for k in sorted(range(len(notes)), key=lambda k: float(notes[k][0]['t']), reverse=True):
            e_, regs_, rel_, hold_ = notes[k]
            tk, pk = float(e_['t']), int(e_['p'])
            tn = nxt_on.get(pk)
            if tn is not None and tn > tk + 1e-6 and tn - tk < hold_:
                notes[k] = (e_, regs_, min(rel_, ret), tn - tk)
                cut[k] = tn - tk
            if tn is None or tk < tn:
                nxt_on[pk] = tk
    joins_in, joins_out, pair = {}, {}, {}
    if lg and notes:
        items = [dict(t=float(e['t']), end=float(e['t']) + min(max(float(e['dur']), 0.0), cut.get(i, 1e9)),
                      dur=min(max(float(e['dur']), 0.0), cut.get(i, 1e9)), p=int(e['p']), art=e.get('art'))
                 for i, (e, _r, _l, _h) in enumerate(notes)]
        joins_in = find_joins(items, lg)
        for i, j in joins_in.items():
            joins_out[j] = i
            same = int(notes[i][0]['p']) == int(notes[j][0]['p'])
            xf = float(lg['repeat_crossfade_s'] if same else lg['crossfade_s'])
            pair[(j, i)] = max(8, int(min(xf, 0.5 * items[i]['dur']) * sr))
    total = int((end + 0.05) * sr) + 1
    out = np.zeros((total, 2), dtype=np.float32)
    for k, (e, regs, rel, hold) in enumerate(notes):
        t0 = float(e['t'])
        i0 = int(round(t0 * sr))
        dur_n = int(round(hold * sr))
        n = dur_n + int(rel * sr) + 1
        nxt, prv = joins_out.get(k), joins_in.get(k)
        fade_in = fade_out = None
        if nxt is not None:                                    # this note hands over to the next one: no release, a fade through its start
            tn = float(notes[nxt][0]['t'])
            xf_n = pair[(k, nxt)]
            same = int(notes[nxt][0]['p']) == int(e['p'])
            dur_n = int(round((tn - t0) * sr)) + xf_n
            n = dur_n + 1
            fade_out = (int(round((tn - t0) * sr)), _fades(xf_n, 'linear' if same else 'power')[0])
        if prv is not None:
            xf_n = pair[(prv, k)]
            same = int(notes[prv][0]['p']) == int(e['p'])
            fade_in = _fades(xf_n, 'linear' if same else 'power')[1]
        n = min(n, total - i0)
        if n <= 0:
            continue
        layers = _layers(regs)
        v = float(np.clip(float(e['v']), 1.0, 127.0))
        cents = float(e.get('c') or 0.0)
        bend = bend_ratio(float(e.get('gl') or 0.0), e.get('gs'), sr, n)
        if c['dyn_xfade'] and dyn_level is not None:
            step = max(1, int(c['control_s'] * sr))
            tc = t0 + np.arange(0, n + step, step) / sr
            d = np.asarray(dyn_level(tc), dtype=float) * np.ones(len(tc))
            pos = np.clip(v + c['dyn_depth'] * 127.0 * (d - d[0]), 1.0, 127.0)
            wc = layer_weights(layers, pos, c['vel_xfade'])
            # the level follows the expression law (CC11 on the sfizz path), not the velocity curve at the moved
            # position: (v/127)^2 is 22 dB down at velocity 3 from 40, so a soft held chord under a decrescendo fell
            # into silence (measured: -88 dBFS, a stem.dropout). The timbre moves with `pos`; the level with the curve.
            gc = (v / 127.0) ** 2 * 10 ** (-(1.0 - np.clip(d, 0.0, 1.0)) * float(c['dyn_range_db']) / 20.0)
            grid = np.arange(len(tc)) * step
            idx = np.arange(n)
            weights = [np.interp(idx, grid, wc[i]).astype(np.float32) for i in range(len(layers))]
            gain = np.interp(idx, grid, gc).astype(np.float32)
        else:
            wv = layer_weights(layers, [v], c['vel_xfade'])[:, 0]
            weights = [np.float32(w) for w in wv]
            gain = np.float32((v / 127.0) ** 2)
            if dyn_level is not None:
                step = max(1, int(c['control_s'] * sr))
                tc = t0 + np.arange(0, n + step, step) / sr
                d = np.clip(np.asarray(dyn_level(tc), dtype=float) * np.ones(len(tc)), 0.0, 1.0)
                gdb = -(1.0 - d) * float(c['dyn_range_db'])
                gain = gain * np.interp(np.arange(n), np.arange(len(tc)) * step, 10 ** (gdb / 20.0)).astype(np.float32)
        y = np.zeros((n, 2), dtype=np.float32)
        attack = 0.0
        for li, (lo, hi, lregs) in enumerate(layers):
            w = weights[li]
            if np.ndim(w) == 0 and float(w) <= 1e-4:
                continue
            if np.ndim(w) and float(np.max(w)) <= 1e-4:
                continue
            join = (lg, int(notes[prv][0]['p']) - int(e['p'])) if prv is not None else None
            for r in _pick(patch, (lo, hi), lregs, c, counters, rng):
                attack = max(attack, float(r.get('ampeg_attack') or 0.0))
                a = _region_audio(r, int(e['p']), cents, n, sr, c, join, bend)
                y += a * (w[:, None] if np.ndim(w) else w)
        y *= (gain[:, None] if np.ndim(gain) else gain)
        if prv is None and nxt is None:
            y *= _envelope(n, sr, attack, min(dur_n, n), rel)[:, None]
        else:
            y *= _envelope_join(n, sr, attack, min(dur_n, n), rel, fade_in, fade_out)[:, None]
        out[i0:i0 + n] += y
    if report:
        return out, sorted(missing)
    return out


def render_split(splits, events, sr, cfg=None, dyn_level=None, report=False, seed=0, pedal=None):
    """Several patches as one instrument: `splits` is [(patch, lo, hi[, min_dur_s])], the first that takes a note plays it
    (a section up to its top note, a solo instrument above; a sustain patch for a note held at least min_dur_s inside a
    short-articulation part). A note no split covers is reported as missing."""
    parts, missing, n = [], set(), 0
    taken = set()
    for sp in splits:
        patch, lo, hi = sp[0], sp[1], sp[2]
        min_dur = float(sp[3]) if len(sp) > 3 and sp[3] is not None else 0.0

        def takes(i, e):
            return i not in taken and int(lo) <= int(e['p']) <= int(hi) and float(e['dur']) >= min_dur
        idx = [i for i, e in enumerate(events) if takes(i, e)]
        mine = [events[i] for i in idx]
        taken.update(idx)
        if not mine:
            continue
        y, miss = render_events(patch, mine, sr, cfg=cfg, dyn_level=dyn_level, report=True, seed=seed, pedal=pedal)
        missing.update(miss)
        parts.append(y)
        n = max(n, len(y))
    missing.update(int(e['p']) for i, e in enumerate(events) if i not in taken)
    out = np.zeros((max(n, 1), 2), dtype=np.float32)
    for y in parts:
        out[:len(y)] += y
    return (out, sorted(missing)) if report else out

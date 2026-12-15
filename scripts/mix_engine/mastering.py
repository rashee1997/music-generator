"""mastering - part of the mixing engine (see scripts/mix_engine/__init__.py)."""
from __future__ import annotations

import dsp
import mix_context
import mix_engine.meters as meters
import mix_schema
import numpy as np
import pedalboard as pb
import sys
from .core import SR, STATE, _install, _mix
from .dsp_utils import _run, eq_object, lufs, mono_below, to_stereo, true_peak_db, width_ms


def _master_cfg(m, mx):
    """The master block: the chosen profile, the shipped defaults, then the score's own values."""
    mm = mix_schema.section(mx, 'mastering')
    profiles = mm.get('profiles') or {}
    name = m.get('profile') or mm.get('profile') or 'default'
    base = dict(profiles.get(name) or profiles.get('default') or {})
    out = dict(base)
    # A piece that declared registers and chose no profile and no loudness is levelled to its register's range
    # (references/data/presets/intent/registers.json), not to the shipped default: the register says what the music is for.
    reg = (m or {}).get('_registers')
    if reg and 'lufs' not in (m or {}) and name == 'default':
        try:
            import intent
            tgt = intent.register_loudness(reg)
        except Exception:
            tgt = None
        if tgt is not None:
            out['lufs'] = tgt
            out['_lufs_source'] = 'register ' + '+'.join(reg)
    out.update({k: v for k, v in (m or {}).items() if k in ('lufs', 'true_peak', 'tone', 'glue', 'width',
                                                            'mono_below', 'fade_out', 'loop')})
    out['_profile'] = name
    out['_profiles'] = profiles
    out['_cfg'] = mm
    return out


def master_measures(x, sr=SR):
    """What the delivery report needs: loudness, LRA, crest, true peak at 4x and 8x, PLR/PSR, mono bands.

    Owned by `mix_engine.meters` (one implementation of each definition); this name stays because every
    caller and the gate import it from the mixer.
    """
    return meters.master_measures(to_stereo(x), sr)


def section_gain(n, sr, sections, range_db, ramp_s):
    """Per-sample gain (linear, length n) from the plan's section energies: `range_db` dB between energy 0 and 1, centred on the
    duration-weighted mean so the whole stays near unity, with raised-cosine ramps of `ramp_s` at the section edges. 1.0 where a section
    names no energy. Returns None when fewer than two sections carry an energy (nothing to contrast)."""
    secs = [s for s in sections or [] if s.get('energy') is not None and float(s.get('end_s', 0)) > float(s.get('start_s', 0))]
    if len(secs) < 2:
        return None
    dur = np.array([float(s['end_s']) - float(s['start_s']) for s in secs])
    en = np.array([float(s['energy']) for s in secs])
    centre = float(np.sum(en * dur) / np.sum(dur))
    db = np.zeros(n)
    edges = [(int(float(s['start_s']) * sr), int(float(s['end_s']) * sr), float(range_db) * (e - centre)) for s, e in zip(secs, en)]
    for a, b, g in edges:
        db[max(0, a):min(n, b)] = g
    k = max(1, int(float(ramp_s) * sr))
    if k > 1:                                         # a moving average of the dB curve is a smooth ramp; twice makes it raised-cosine-like
        db = _moving_average(db, k)
        db = _moving_average(db, k)
    return 10.0 ** (db / 20.0)


def _moving_average(x, k):
    """A `k`-sample boxcar average of `x`, zero-padded at the edges: exactly what `np.convolve(x, w, 'same')` returns.

    The direct convolution is O(n*k), and here `k` is the ramp in samples: an 85 s master at 48 kHz with the default
    1.5 s ramp is 4.1e6 * 7.2e4 = 3e11 multiply-adds, minutes of one core per pass (two passes) for a curve that only
    needs smoothing. Above a few million ops the same sum goes through an FFT, which is O(n log n) and agrees with the
    direct result far below a millionth of a dB.
    """
    if k < 2 or len(x) < 2:
        return x
    w = np.ones(k) / k
    if len(x) * k <= 4_000_000:                       # a short master or a short ramp: numpy's own result, unchanged
        return np.convolve(x, w, mode='same')
    from scipy.signal import fftconvolve
    return fftconvolve(x, w, mode='same')


def rest_gain(n, sr, rests, depth_db=-30.0, attack_ms=15.0, release_ms=120.0):
    """A gain curve of `n` samples: 1 outside the declared rests and `depth_db` inside them, reaching it over `attack_ms` at the start of a
    rest and returning over `release_ms` at its end (raised-cosine ramps, so there is no step). None when there is no rest to dip."""
    if not rests:
        return None
    floor = 10.0 ** (float(depth_db) / 20.0)
    g = np.ones(n, dtype=np.float64)
    a, r = max(1, int(sr * attack_ms / 1000.0)), max(1, int(sr * release_ms / 1000.0))
    for t0, t1 in rests:
        i0, i1 = int(float(t0) * sr), int(float(t1) * sr)
        if i1 <= 0 or i0 >= n or i1 <= i0:
            continue
        i0, i1 = max(0, i0), min(n, i1)
        env = np.full(i1 - i0, floor)
        na, nr = min(a, len(env) // 2), min(r, len(env) // 2)
        if na > 1:
            env[:na] = floor + (1.0 - floor) * (0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, na)))
        if nr > 1:
            env[len(env) - nr:] = floor + (1.0 - floor) * (0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, nr)))
        g[i0:i1] = np.minimum(g[i0:i1], env)
    return g


def virtual_bass(x, sr=SR, source_hz=(30.0, 90.0), harmonics_hz=(80.0, 240.0), drive=4.0, gain_db=-6.0):
    """The missing fundamental: harmonics of the sub band added back, so a bass a small speaker cannot play is still heard.

    s = band-pass(x, source_hz);  h = band-pass(tanh(drive * s / peak(s)) + 0.35 * s^2 / peak(s), harmonics_hz); the harmonics are
    scaled, moment by moment, to the short-time level of s plus `gain_db`, so they follow the bass and never add a level of their own.
    """
    from scipy import signal as _sg
    y = np.asarray(x, dtype=np.float32)
    if y.size == 0:
        return y
    two = y.ndim == 2
    yy = y if two else y[:, None]
    lo, hi = float(source_hz[0]), float(source_hz[1])
    sos_s = _sg.butter(2, [lo / (sr / 2), hi / (sr / 2)], 'band', output='sos')
    sos_h = _sg.butter(4, [float(harmonics_hz[0]) / (sr / 2), min(float(harmonics_hz[1]), sr * 0.45) / (sr / 2)], 'band', output='sos')
    out = yy.copy()
    k = max(1, int(sr * 0.04))
    for c in range(yy.shape[1]):
        s = _sg.sosfilt(sos_s, yy[:, c]).astype(np.float64)
        pk = float(np.max(np.abs(s)))
        if pk < 1e-7:
            continue
        h = _sg.sosfilt(sos_h, np.tanh(float(drive) * s / pk) + 0.35 * (s / pk) ** 2)
        e_s = np.sqrt(_moving_average(s * s, k))      # the same 40 ms envelope, O(n log n) instead of O(n*k)
        e_h = np.sqrt(_moving_average(h * h, k))
        g = np.clip(e_s / np.maximum(e_h, 1e-9), 0.0, 50.0) * 10.0 ** (float(gain_db) / 20.0)
        out[:, c] += (h * g).astype(np.float32)
    return out if two else out[:, 0]


def master_chain(x, m, sr=SR, ctx=None, width=True):
    """Glue + tone + limiter + loudness. m: {"lufs":-14,"true_peak":-1.5,"tone":"neutral","glue":true}.

    `width=False` leaves out the mid/side width stage: a headphone deliverable passes its pair through this
    chain, and width on an ear pair is an M/S matrix on the head's own two channels - it does not widen a
    stage, it moves the image. spatial_engine/master.binaural asks for that.
    """
    if ctx is not None and ctx is not mix_context.current():
        _install(ctx.mix, ctx.space)
    sections = (m or {}).get('_sections')
    rests = (m or {}).get('_rests')
    m = {k: v for k, v in (m or {}).items() if k not in ('_sections', '_rests')}
    cfg = _master_cfg(m, _mix())
    sl = cfg['_cfg'].get('section_levels')
    print(f'  [master] section_levels={bool(sl)} tone={cfg.get("tone")} glue={cfg.get("glue")} width={cfg.get("width")}', flush=True)
    if sl and sections:
        # `range_db` is the whole of the decision (dB between energy 0 and 1); a block without it says nothing about
        # level, so it is reported and skipped instead of taking the master down with a KeyError.
        if sl.get('range_db') is None:
            sys.stderr.write('[master] section_levels has no "range_db": section levelling skipped. '
                             'Set "range_db" (dB from energy 0 to 1) in the mix preset to level by section.\n')
        else:
            g = section_gain(len(x), sr, sections, float(sl['range_db']), float(sl.get('ramp_s', 1.5)))
            if g is not None:
                x = x * (g[:, None] if getattr(x, 'ndim', 1) == 2 else g).astype(np.float32)
    target = float(cfg.get('lufs', mix_schema.master_targets()['default']['lufs']))
    ceiling = float(cfg.get('true_peak', -1.5))
    tone = cfg.get('tone', 'neutral')
    mm = cfg['_cfg']
    # Pedalboard's high-pass is first order (6 dB/octave); `highpass_order` cascades it, so a sub band the master should
    # not carry can be cut harder without a second filter family. 1 is the filter every older master was made with.
    chain = ([pb.HighpassFilter(float(mm['highpass_hz'])) for _ in range(max(1, int(mm.get('highpass_order') or 1)))]
             if float(mm.get('highpass_hz') or 0.0) > 0.0 else [])
    tones = mm.get('tones') or {}
    if tone not in tones:
        # An unlisted tone has always mastered flat without a word. It still masters flat (an older score keeps
        # its sound), but it says so: a tone name that does nothing is a decision nobody made.
        sys.stderr.write(f'[master] tone "{tone}" is not in mastering.tones ({", ".join(sorted(tones))}): '
                         f'mastered neutral. Add it to the mix preset to give it a curve.\n')
        tone = 'neutral'
    chain += [eq_object(band) for band in tones.get(tone) or []]
    glue = mm.get('glue') or {}
    if cfg.get('glue', True) and glue:
        chain.append(pb.Compressor(threshold_db=float(glue['threshold_db']), ratio=float(glue['ratio']),
                                   attack_ms=float(glue['attack_ms']), release_ms=float(glue['release_ms'])))
    if cfg.get('width') and width:
        x = width_ms(x, cfg['width'])
    x = _run(pb.Pedalboard(chain), x, sr)
    if mm.get('fx'):                                      # the master's own effects chain (parallel compression, saturation, width ...)
        import fx_engine
        chain = mm['fx']
        from .core import STATE as _ST
        ml = (_ST.get('owner_lanes') or {}).get('master') or {}
        if any(k.startswith('fx.') for k in ml):           # the score moves a master effect over the piece
            import automation
            chain, bad = automation.fx_chain_with_lanes(chain, ml, len(x) / float(sr))
            if bad:
                raise ValueError('master automation: ' + '; '.join(bad))
        x = fx_engine.apply(x, sr, chain, seed=7)
    if rests and mm.get('rest_dip'):
        dip = rest_gain(len(x), sr, rests, **mm['rest_dip'])
        if dip is not None:
            x = x * (dip[:, None] if getattr(x, 'ndim', 1) == 2 else dip).astype(np.float32)
    if (mm.get('virtual_bass') or {}).get('enabled'):
        x = virtual_bass(x, sr, **{k: v for k, v in mm['virtual_bass'].items() if k != 'enabled'})
    if cfg.get('mono_below'):
        x = mono_below(x, cfg['mono_below'], sr)
    try:
        lim = pb.Pedalboard([pb.BrickwallLimiter(ceiling_db=ceiling, true_peak=True)])
    except Exception:
        fb = mm.get('fallback_limiter') or {}
        lim = pb.Pedalboard([pb.Limiter(threshold_db=ceiling - float(fb['margin_db']), release_ms=float(fb['release_ms']))])
    crest_floor = float(mm.get('crest_floor_db', 0.0))
    conv = mm.get('converge') or {}
    if int(conv['max_iterations']) < 1:
        raise ValueError('mastering.converge.max_iterations must be at least 1: with none, the limiter never runs')
    in_lufs = lufs(x, sr)
    if in_lufs <= -69.9:               # silence reads -70: a gain of target + 70 dB would only amplify the noise floor
        sys.stderr.write('[master] the programme is silent (-70 LUFS); no gain applied to reach the target.\n')
        gain_db = 0.0
    else:
        gain_db = target - in_lufs
    y = x
    for _ in range(int(conv['max_iterations'])):                                               # converge on loudness with the limiter in the loop
        y = _run(lim, x * 10 ** (gain_db / 20.0), sr)
        err = target - lufs(y, sr)
        if abs(err) < float(conv['tolerance_lu']):
            break
        if crest_floor > 0 and dsp.crest_db(y) < crest_floor:
            sys.stderr.write(f'[master] a {target} LUFS target would take the crest under {crest_floor} dB '
                             f'(at {dsp.crest_db(y):.1f} dB); stopping. Raise the headroom or lower the target.\n')
            break
        gain_db += err * float(conv['step'])   # damped step: >1.0 on a saturating limiter is an over-relaxed fixed point
    reached = lufs(y, sr)
    if abs(target - reached) > float(conv['report_miss_lu']):
        sys.stderr.write(f'[master] reached {reached:.1f} LUFS, not {target}: the music is too dynamic for that target under a '
                         f'{ceiling} dBTP ceiling without squashing it. Kept natural dynamics; lower the target or accept it.\n')
    tp = true_peak_db(y, sr)
    if tp > ceiling:                       # last safety: oversampled true peak
        y = y * 10 ** ((ceiling - tp) / 20.0)
        reached = lufs(y, sr)              # the trim moves the whole track: report what was actually delivered
    if mm.get('repair_clicks'):
        # Every stem is repaired (render_natural finishes each one with dsp.repair_clicks), but the sum is not: the bank
        # samples carry single-sample steps inside a hit, and at delivery level the quiet ones the stems left below the
        # click floor cross it. Repair the delivered sum with the gate's own rule, then hold the ceiling again.
        y = dsp.repair_clicks(y, sr)      # the module-level dsp: a local import here made dsp unbound at the crest guard above
        y = _run(lim, y, sr)
        _tp = true_peak_db(y, sr)
        if _tp > ceiling:
            y = y * 10 ** ((ceiling - _tp) / 20.0)
        reached = lufs(y, sr)
    y = np.asarray(y, dtype=np.float32)
    STATE['master'] = dict(master_measures(y, sr), target=target, ceiling=ceiling, profile=cfg.get('_profile'),
                           reached=reached,
                           limited_by_ceiling=bool(tp > ceiling))
    return y


def suggest_master_target(x, sr=SR, lufs_target=None, ceiling=None):
    """Can this material reach the target without destroying it? Returns (feasible, why).

    A target or ceiling left out is the shipped default of references/data/master_targets.json."""
    d = mix_schema.master_targets()['default']
    lufs_target = d['lufs'] if lufs_target is None else lufs_target
    ceiling = d['true_peak'] if ceiling is None else ceiling
    min_crest = float(mix_schema.section(_mix(), 'mastering')['min_crest_db'])
    m = master_measures(x, sr)
    crest = m['crest']
    needed = lufs_target - m['lufs']
    ceiling_room = ceiling - m['true_peak']
    if needed <= 0:
        return True, f'already at {m["lufs"]:.1f} LUFS; the target needs no gain'
    if crest - needed < min_crest:
        return False, (f'crest factor is {crest:.1f} dB; reaching {lufs_target} LUFS needs {needed:+.1f} dB, '
                       f'which would leave {crest - needed:.1f} dB of crest, below the {min_crest:g} dB this mix preset treats as music')
    if ceiling_room < needed - 0.5:
        return False, (f'{needed:+.1f} dB of gain against {ceiling_room:.1f} dB to the {ceiling} dBTP ceiling: '
                       f'the limiter would have to hold transients down for the whole piece')
    return True, f'{needed:+.1f} dB of gain, {crest:.1f} dB crest, {ceiling_room:.1f} dB to the ceiling'

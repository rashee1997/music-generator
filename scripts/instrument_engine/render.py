"""render.py - one note, and one track stem, for both preset engines.

The recipe for one voice (there can be several in an instrument) is the same everywhere:

    exciter -> resonator stage 1 -> stage 2 -> ... -> level (gain_db, velocity laws, control shape)

Nothing here is a catalogue of instruments: the numbers all come from the preset, and the only decisions the
module makes are physical ones a preset cannot express per note - that a held note is gated at its release,
that a struck note rings past its written length, and that every note is ramped at both ends so a model never
clicks.
"""
import math

import numpy as np

import sound_model
from instrument_engine import excite, legacy, preset, resonate, schema, shaping, techniques

SR = schema.SR


GLIDE_S = 0.14          # a note with `gl` slides in over this long unless it says `gs` (the same default as the sampled path)


def _stereo(y, pan):
    th = (float(pan) + 1.0) * math.pi / 4.0
    if y.ndim == 2:                  # a note whose voices pan: [left, right] at centre = [y, y], then the note's own pan
        return np.stack([y[:, 0] * math.cos(th), y[:, 1] * math.sin(th)], 1).astype(np.float32)
    return np.stack([y * math.cos(th), y * math.sin(th)], 1).astype(np.float32)


def _ramps(y, attack=True):
    """A 3 ms fade in and a 20 ms fade out: a model's edge is not a sound, it is a buffer end.

    `attack=False` is a joined note: it was already sounding (a slurred or held continuation), so its own fade in
    would be a second onset in the middle of one stroke.
    """
    ramp = min(len(y), max(1, int(0.003 * SR))) if attack else 0
    col = (slice(None), None) if y.ndim == 2 else (slice(None),)
    if ramp:
        y[:ramp] *= np.linspace(0.0, 1.0, ramp)[col]
    fade = min(len(y), max(1, int(0.02 * SR)))
    y[-fade:] *= np.linspace(1.0, 0.0, fade)[col]
    return y


def _gate(y, dur):
    """A held note stops when it is released: 30 ms of release, then silence."""
    gate = int(round(float(dur) * SR))
    rel = max(1, int(0.03 * SR))
    if gate < len(y):
        y[gate:] = 0.0
        a = max(0, gate - rel)
        ramp = np.linspace(1.0, 0.0, gate - a) ** 2
        y[a:gate] *= ramp[:, None] if y.ndim == 2 else ramp
    return y


def glide(y, cents, seconds, sr=SR):
    """The note starts `cents` off its pitch and slides in over `seconds`: a meend, a bent string, a heel pressed on a drum head.

    The pitch law is the sampled path's: offset(t) = cents * (1 - t/seconds)^2, so the model and a SoundFont part slide the same way. It is a
    variable-rate read of the rendered note (every partial and the body move together), and the attack is left exactly where it was: the read
    position is 0 at the first sample. What it cannot do is move a body formant on its own."""
    y = np.asarray(y, dtype=np.float64)
    if not cents or seconds <= 0 or len(y) < 4:
        return y
    n = len(y)
    t = np.arange(n) / float(sr)
    off = float(cents) * np.clip(1.0 - t / float(seconds), 0.0, 1.0) ** 2
    rate = 2.0 ** (off / 1200.0)
    pos = np.concatenate([[0.0], np.cumsum(rate[:-1])])
    return np.interp(pos, np.arange(n), y, right=0.0)


def damp(y, dur, t60, sr=SR):
    """A struck or plucked string stopped by a hand or palm: from `dur` on the ring dies with this T60 (a 60 dB fall in `t60` seconds)."""
    y = np.asarray(y, dtype=np.float64)
    a = int(round(float(dur) * sr))
    if a >= len(y) or t60 <= 0:
        return y
    y = y.copy()
    y[a:] *= np.exp(-6.907755 * np.arange(len(y) - a) / (float(t60) * sr))
    return y


def ring_s(name_or_preset):
    """Seconds a struck note still sounds after its written length (0 for a held instrument)."""
    p = preset.preset(name_or_preset)
    if p.get('engine') == schema.ENGINE_SPECTRAL:
        return 0.0 if preset.is_sustained(p) else float(p.get('release_s', 0.3))
    if p.get('engine') == schema.ENGINE:
        if preset.is_sustained(p):
            return shaping.release_s(p)          # 0 unless a voice declares an amp envelope that rings past note-off
        # a chain is built from a *frequency*, so the reference is the middle of the preset's range, not a
        # MIDI number: `t60_at_hz` reads that frequency and a note number there would give a ten-second tail.
        mid = int(round((p['range'][0] + p['range'][1]) / 2.0)) if p.get('range') else 60
        f_ref = preset.note_hz(mid)
        rings = [resonate.ring_s(resonate.build_chain(v, f_ref), v) for v in p.get('voices') or []]
        return max(rings) if rings else 0.0
    return 0.0 if preset.is_sustained(p) else 1.6 * float(p['modes']['t60'])


def _voice_audio(voice, f_note, vel, sr, sec, seed, index, take=0, variation=0.0):
    """One layer of the instrument, normalized the way its event kind implies, before its own gain."""
    events = (voice.get('events') or {}).get('kind', 'single')
    vel_spec = voice.get('velocity')
    ex, pitch_scale = excite.build_exciter(voice['excite'], vel_spec, f_note, vel)
    chain = resonate.build_chain(voice, f_note)
    # a harder strike (or a harder blow) is brighter: with an impact the bank's own mode gains are the spectrum,
    # so the velocity law steepens the upper-mode damping at low velocity instead of touching the level.
    v = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    brightness = float((vel_spec or {}).get('brightness', 0.0))
    if brightness:
        for rs in chain:
            if rs.get('kind') == 'modal':
                rs['gain_exp'] = float(rs.get('gain_exp', 1.0)) * (1.0 + brightness * (1.0 - v))
    if variation and take:          # take 0 is the instrument as its preset describes it
        # A modelled instrument has no second recording, so its second take is the same physics struck (or blown) at a
        # slightly different point: the contact spreads across the modes a little more or less, which is the one thing
        # that changes between two recordings of one instrument without making it a different instrument. Deterministic
        # from (seed, voice, take), so a render is repeatable and a mic pass would play the identical notes.
        rng_t = np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, index, 13, int(take)]))
        for rs in chain:
            if rs.get('kind') == 'modal':
                base = float(rs.get('strike_spread', 0.0))
                rs['strike_spread'] = float(np.clip(base + variation * float(rng_t.uniform(-1.0, 1.0)) * 0.5, 0.0, 2.0))
    rng = np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, index, 7, int(take)]))
    n = max(1, int(round(sec * sr)))
    vib = voice.get('vibrato')
    pitch = float(pitch_scale)
    vib_seed = [int(seed) & 0xFFFFFFFF, index, 29, int(take)]          # its own stream: a wandering vibrato moves nothing else
    if ex['kind'] in ('periodic', 'blow') and vib:
        pitch = pitch_scale * excite.pitch_array(vib, sec, sr, n, rng=np.random.default_rng(np.random.SeedSequence(vib_seed)))
    # a blown reed has no pitch of its own: its bore sets it, so the pitch path (a vibrato, a tuning offset) goes to the bore
    bore_pitch = pitch if ex['kind'] == 'blow' else 1.0
    x = sound_model.excitation(ex, sec, sr, rng, pitch=pitch)
    y = x
    for rs in chain:
        y = sound_model.resonate(y, rs, sr, rng, pitch=bore_pitch if rs.get('kind') == 'reed_bore' else 1.0, vel_norm=v)
    if not len(y):
        return np.zeros(n)
    if events == 'continuous':
        y = y / (np.sqrt(np.mean(y ** 2)) + 1e-12) * 0.25
    else:
        y = y / (float(np.abs(y).max()) + 1e-12)
    if vib and vib.get('am_db'):
        y = y * excite.vibrato_gain(vib, sec, sr, rng=np.random.default_rng(np.random.SeedSequence(vib_seed)), n=len(y))
    ctl = (voice.get('control') or {}).get('gain_db')
    if ctl:
        y = y * 10 ** (sound_model.control_db(ctl, len(y), sr, rng, dur_s=float(sec)) / 20.0)
    gain_db = float(voice.get('gain_db', 0.0)) + excite.velocity_gain_db(vel_spec, vel)
    if isinstance(vel_spec, dict) and 'level_exp' in vel_spec:
        gain_db += 20.0 * math.log10(max(v, 1e-4)) * float(vel_spec['level_exp'])
    y = y * 10 ** (gain_db / 20.0)
    if len(y) < n:
        y = np.concatenate([y, np.zeros(n - len(y))])
    return y[:n]


def render_note_v2(p, midi, dur=1.5, vel=100, sr=SR, seed=0, pan=0.0, take=0, variation=0.0, attack=True, glide_cents=0.0, glide_s=0.0, damp_t60=None, articulation=None, expr=None):
    """One note of an `instrument/2` preset as a stereo float32 array.

    `take` is which variant of the strike this is (`round_robin.takes` in the piece's performance preset) and
    `variation` how far the contact point may move for it; `attack=False` joins the note to one already sounding.
    `glide_cents` / `glide_s` slide the note in from that far off pitch; `damp_t60` stops a struck note by hand from `dur` on.
    `articulation` is the note's `art` for short techniques (staccato, tremolo, pizzicato, marcato): None is a no-op.
    `expr` is the expression curve under this note, a function of seconds from its start returning 0..1: a voice
    with an expression zone (`exprs`, `expr_fade`) fades in and out with it while the note is held. None is full
    expression (127), so a voice zoned below 127 stays silent without a curve.
    """
    sustain = preset.is_sustained(p)
    f_note = preset.note_hz(midi)
    voices = preset.voices_for(p, midi)
    pluck = techniques.plucks(articulation)
    if pluck:                                      # pizzicato: the string is plucked, not bowed and faded
        voices = techniques.pluck_voices(voices, pluck)
        sustain = False
    rings = [resonate.ring_s(resonate.build_chain(v, f_note), v) for v in voices]
    ring = max(rings) if rings else 0.2
    rel = shaping.release_s(p)                     # an amp envelope's release rings past note-off (0 without one)
    total = (float(dur) + 0.06 + rel) if sustain else (max(float(dur), ring) + 0.05)
    n = max(1, int(round(total * sr)))
    y = np.zeros(n)
    x127 = None                                    # the expression under this note, 0-127, once per sample
    if any(isinstance(v, dict) and v.get('exprs') for v in voices):
        if expr is None:
            x127 = np.full(n, 127.0)
        else:
            t_grid = np.arange(0.0, total + 0.01, 0.01)        # a 100 Hz control rate, then a smooth line between
            try:
                g = np.asarray(expr(t_grid), dtype=np.float64) * np.ones_like(t_grid)
            except Exception:
                g = np.array([float(expr(float(t))) for t in t_grid])
            x127 = np.interp(np.arange(n) / float(sr), t_grid, np.clip(g, 0.0, 1.0) * 127.0)
    for i, voice in enumerate(voices):
        if not shaping.active(voice):              # a voice with no playable layer renders exactly as it always did
            yv = _voice_audio(voice, f_note, vel, sr, total, seed, i, take=take, variation=variation)
            y = y + (yv[:, None] if y.ndim == 2 else yv)
            continue
        zg = shaping.zone_gain(voice, midi, vel)
        if zg <= 0.0:
            continue
        f_v = f_note * 2.0 ** (float(voice.get('tune_cents', 0.0)) / 1200.0)
        yv = shaping.apply(_voice_audio(voice, f_v, vel, sr, total, seed, i, take=take, variation=variation),
                           voice, midi, vel, float(dur), sr, seed, i, take=take) * zg
        eg = shaping.expr_gain(voice, x127) if x127 is not None else None
        if eg is not None:                         # the expression layer crossfade, sample by sample
            if not eg.any():
                continue
            m = min(len(yv), len(eg))
            yv = yv[:m] * (eg[:m, None] if yv.ndim == 2 else eg[:m])
            if m < len(y):
                yv = np.concatenate([yv, np.zeros((len(y) - m,) + yv.shape[1:])])
        if yv.ndim == 2 and y.ndim == 1:
            y = np.stack([y, y], 1)
        elif yv.ndim == 1 and y.ndim == 2:
            yv = np.stack([yv, yv], 1)
        y = y + yv
    if y.ndim == 2:
        if glide_cents:
            y = np.stack([glide(y[:, c], glide_cents, glide_s, sr) for c in range(2)], 1)
        if damp_t60 and not sustain:
            y = np.stack([damp(y[:, c], dur, damp_t60, sr) for c in range(2)], 1)
        glide_cents, damp_t60 = 0.0, None
    if glide_cents:
        y = glide(y, glide_cents, glide_s, sr)
    if damp_t60 and not sustain:
        y = damp(y, dur, damp_t60, sr)
    peak = float(np.abs(y).max())
    if peak > 0:
        y = y * (0.5 / peak)
    level_exp = float((p.get('velocity') or {}).get('level_exp', 1.2))
    y = y * (float(np.clip(float(vel) / 127.0, 0.0, 1.0)) ** level_exp)
    if sustain:
        y = _gate(y, float(dur) + rel)
    peak = float(np.abs(y).max())
    if peak > 0.98:
        y = y * (0.95 / peak)
    if articulation and not pluck:
        rng_technique = np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, 53, int(take)]))
        y = techniques.apply(y, articulation, sr, rng_technique, f0=f_note)
    return _stereo(_ramps(y, attack=attack), pan)


def render_note(name_or_preset, midi, dur=1.5, vel=100, sr=SR, seed=0, pan=0.0, take=0, variation=0.0, attack=True, glide_cents=0.0, glide_s=0.0, damp_t60=None, articulation=None, expr=None):
    """One note as a stereo float32 array, from either engine.

    `dur` is the held time; a struck preset rings on past it. Raises ValueError outside the preset range.
    """
    p = preset.preset(name_or_preset)
    problems = schema.problems(p)
    if problems:
        raise ValueError(f'{p.get("name", "preset")}: ' + '; '.join(problems))
    lo, hi = p['range']
    # a humanised note lands a few cents from its written pitch; a model can be tuned that far outside its
    # measured notes without becoming a different instrument, so the range is a boundary with half a semitone
    # of slack.
    if not (float(lo) - 0.5) <= float(midi) <= (float(hi) + 0.5):
        raise ValueError(f'{p["name"]}: MIDI {midi:g} is outside its range {lo:g}..{hi:g}; transpose the part or '
                         f'widen the preset range (a model has no samples above or below its measured notes)')
    if p.get('engine') == schema.ENGINE_SPECTRAL:
        import spectral_model
        y = spectral_model.render_note(p, midi, dur, vel, sr, seed, pan)
        return _stereo(_ramps(y.mean(axis=1), attack=attack), pan) if glide_cents == 0 else \
            _stereo(_ramps(glide(y.mean(axis=1), glide_cents, glide_s, sr), attack=attack), pan)
    if p.get('engine') == schema.ENGINE:
        return render_note_v2(p, midi, dur, vel, sr, seed, pan, take=take, variation=variation, attack=attack,
                              glide_cents=glide_cents, glide_s=glide_s, damp_t60=damp_t60, articulation=articulation,
                              expr=expr)
    return legacy.render_note(p, midi, dur, vel, sr, seed, pan)   # the older engine has one take and one attack


def _apply_expression_bloom(y, t0, sr, dyn_level, f0_hz, tilt_db=6.0):
    """Drive continuous harmonic tilt from an expression curve (`dyn_level`), zero multi-sample phasing."""
    if dyn_level is None or len(y) < 16 or not tilt_db:
        return y
    t_ax = float(t0) + np.arange(len(y), dtype=np.float64) / float(sr)
    try:
        expr = np.clip(np.asarray(dyn_level(t_ax), dtype=np.float64), 0.0, 1.0)
    except Exception:
        expr = np.array([float(dyn_level(float(t))) for t in t_ax], dtype=np.float64)
        expr = np.clip(expr, 0.0, 1.0)
    if float(expr.max() - expr.min()) < 0.02:
        return y
    try:
        import musicgen_dsp_rs as _rs
        if hasattr(_rs, 'spectral_bloom_f64'):
            if y.ndim == 2:
                cols = [np.asarray(_rs.spectral_bloom_f64(
                    np.ascontiguousarray(y[:, c], dtype=np.float64),
                    np.ascontiguousarray(expr, dtype=np.float64),
                    float(f0_hz), float(tilt_db), float(sr)), dtype=np.float32) for c in range(y.shape[1])]
                return np.column_stack(cols)
            return np.asarray(_rs.spectral_bloom_f64(
                np.ascontiguousarray(y, dtype=np.float64),
                np.ascontiguousarray(expr, dtype=np.float64),
                float(f0_hz), float(tilt_db), float(sr)), dtype=np.float32)
    except Exception:
        pass
    return y


def render_events(name_or_preset, events, sr=SR, pan=0.0, tail=0.5, seed=0, performance=None, dyn_level=None):
    """A track stem from humanize.py events ({t, dur, p, v} in seconds/MIDI velocity).

    `performance` is the piece's declaration for this part (bank_performance.for_model): `round_robin.takes` variants
    and the `variation` the contact point may move, and a `legato` window in which the next note of an articulation is
    joined to the one still sounding instead of being struck again. An absent block is one take and every note
    attacked, exactly as before.
    """
    p = preset.preset(name_or_preset)
    perf = performance or {}
    rr = perf.get('round_robin') or {}
    takes = max(1, int(rr.get('takes', 1)))
    variation = float(rr.get('variation', 0.0)) if takes > 1 else 0.0
    leg = perf.get('legato') or {}
    window = float(leg.get('window_s', 0.0))
    joined_arts = {str(a) for a in (leg.get('articulations') or [])}
    dmp = perf.get('damping') or {}
    damp_arts = {str(a) for a in (dmp.get('articulations') or [])}
    sustain = preset.is_sustained(p)          # a struck note's attack is the note: there is nothing to join
    takes_of = {}                              # pitch -> the variant its last strike used
    last_end = None                            # when the previous note of this voice stopped
    ring = ring_s(p)
    end = max((float(e['t']) + max(float(e['dur']), ring) for e in events), default=0.0) + tail
    buf = np.zeros((int(end * sr) + 1, 2), np.float32)
    inst_cache = {}
    for i, e in enumerate(events):
        frac = float(e['p']) + float(e.get('c', 0.0)) / 100.0
        pitch = round(frac, 3)
        take = (takes_of.get(pitch, -1) + 1) % takes if takes > 1 else 0
        takes_of[pitch] = take
        # a slur joins the previous note whatever its pitch: on one voice a second pitch is still the same stroke
        joined = bool(sustain and last_end is not None and window and float(e['t']) - last_end <= window
                      and str(e.get('art', '')) in joined_arts)
        last_end = float(e['t']) + float(e['dur'])
        pn = p
        if e.get('inst'):                         # inst.* automation lanes, read at this note's start (params.py)
            key = tuple(sorted((k, round(float(v), 4)) for k, v in e['inst'].items()))
            if key not in inst_cache:
                import params as _params
                inst_cache[key] = _params.preset_with(p, dict(key))
            pn = inst_cache[key]
        y = render_note(pn, frac, float(e['dur']), float(e.get('v', 100)), sr=sr, seed=seed + i,
                        pan=float(e.get('pan', pan)), take=take, variation=variation, attack=not joined,
                        glide_cents=float(e.get('gl', 0.0) or 0.0), glide_s=float(e.get('gs', GLIDE_S)),
                        damp_t60=float(dmp['release_t60_s']) if dmp and str(e.get('art', '')) in damp_arts else None,
                        articulation=e.get('technique') or e.get('art'),
                        expr=(lambda t, _t0=float(e['t']): dyn_level(np.asarray(t) + _t0)) if dyn_level is not None else None)
        if dyn_level is not None and sustain and p.get('expression_bloom', True):
            bloom_db = float(p.get('expression_bloom_db', 6.0))
            y = _apply_expression_bloom(y, float(e['t']), sr, dyn_level, preset.note_hz(frac), tilt_db=bloom_db)
        if isinstance(e.get('mpe'), dict):
            import note_fx
            y = note_fx.apply_mpe_note(y, e['mpe'], sr, f0_hz=preset.note_hz(frac))
        i0 = max(0, int(round(float(e['t']) * sr)))
        take = min(len(y), len(buf) - i0)
        if take > 0:
            buf[i0:i0 + take] += y[:take]
    if perf.get('mic_array'):
        # the part as heard through the declared (simulated) microphones, not as the instrument's own pressure
        from instrument_engine import mic_array
        buf = mic_array.apply(buf, perf['mic_array'], sr)
    peak = float(np.abs(buf).max())
    if peak > 0.98:
        buf *= 0.95 / peak
    return buf

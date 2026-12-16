"""schema.py - what an instrument preset may say, and every reason one is refused.

Two engines, one lookup:

    "engine": "modal/1"        one exciter into one mode bank, a fixed body and a noise bed. Frozen: the two
                              presets shipped before this module existed keep rendering exactly as they did.
    "engine": "instrument/2"   any number of voices, each an exciter through a chain of resonators, with the
                              velocity laws and the vibrato a real player brings. This is the engine to add an
                              instrument with: nothing here is a catalogue, and no Python file names a sound.

A refusal is a sentence a person can act on: unknown keys are errors (never a silent default), every number
is bounded, a preset without `sources` is a guess dressed as physics, and a mode that would alias is named
with the note and the ratio that cause it.
"""
import math

SR = 44100
ENGINE_LEGACY = 'modal/1'
ENGINE = 'instrument/2'
ENGINE_SPECTRAL = 'spectral/1'                  # spectral_model.py: partials + noise analysed from recordings
ENGINES = (ENGINE_LEGACY, ENGINE, ENGINE_SPECTRAL)

# `modal/1` allowed these four; `instrument/2` adds the periodic source (a reed, a lip, an air jet, a string
# under a bow, an electronic oscillator), which is what a sustained instrument needs.
EXCITERS = ('impact', 'friction', 'burst', 'noise')
# `blow` is a breath (or a bag) pressure with no pitch of its own: a `reed_bore` stage turns it into a note.
EXCITERS_V2 = EXCITERS + ('periodic', 'blow')
# `reed_bore` (a reed sustained by its bore) and `contact` (a unilateral barrier: a buzzing bridge) are the stages whose
# output changes the system that makes it (phys_core/coupled.py)
RESONATORS_V2 = ('modal', 'waveguide', 'formant', 'bandpass', 'body', 'reed_bore', 'contact', 'none')
LAWS = ('string', 'tube_closed', 'bar', 'membrane', 'power', 'free', 'custom')
EVENTS_V2 = ('continuous', 'single')

REQUIRED_LEGACY = ('name', 'engine', 'range', 'modes', 'sources')
REQUIRED_V2 = ('name', 'engine', 'range', 'voices', 'sources')

# every key a preset or a voice may carry; anything else is an error
TOP_V2 = {'kind', 'type', 'name', 'engine', 'summary', 'range', 'sustain', 'voices', 'registers', 'velocity',
          'notes', 'sources', 'articulation', 'family', 'spatial', 'expression', 'gm',
          'expression_bloom', 'expression_bloom_db',
          # a project's own preset says what it is (`character`, which the project gate requires), how it is played (`humanize`) and what it
          # needs of the performance engine (`performance`: a mic setup, takes, damping), checked where each is read
          'character', 'humanize', 'performance',
          # named 0..1 knobs, each setting several parameters (instrument_engine/shaping.py)
          'macros',
          # an insert chain (fx_engine), run on the part's stem by the mixer exactly as a hybrid's or a mix preset's
          'fx',
          # an invented sound with no real instrument behind it: the project gate's research check skips it (project_gate.reference_problems)
          'invention'}
VOICE_V2 = {'name', 'gain_db', 'excite', 'resonator', 'resonators', 'events', 'control', 'vibrato',
            'velocity', 'ring_s', 'note',
            # the playable layer (shaping.py): zones, tuning, pan, amp envelope, filter, LFOs and the mod matrix
            'keys', 'key_fade', 'vels', 'vel_fade', 'exprs', 'expr_fade', 'pan', 'tune_cents', 'amp', 'filter', 'lfos', 'mods'}
EXCITE_PARAMS = {
    'impact': {'tau', 'tau_at_hz'},
    'friction': {'beta', 'speed', 'speed_curve', 'amp_exp', 'slip_hz', 'slip_depth'},
    'burst': {'color', 'tau'},
    'noise': {'color', 'band', 'attack', 'tau', 'hold'},
    'periodic': {'f0', 'harmonics', 'glide', 'jitter', 'attack', 'tau', 'hold', 'am_hz', 'am_depth',
                 'noise_mix', 'rolloff'},
    'blow': {'pressure', 'attack', 'tau', 'hold', 'noise_mix', 'vel_pressure'},
}
RESONATOR_PARAMS = {
    'modal': {'law', 'f1', 'ratios', 'n', 't60', 't60_at_hz', 'damp_exp', 'gain_exp', 'strike_spread',
              # a membrane whose tension falls back as it rings (a talking drum, a tabla stroke): coupled.sweep_modes
              'pitch_droop_cents', 'droop_tau', 'droop_vel_floor'},
    # a course of struck strings: unison strings, strike position, stiffness, hard-strike pitch droop (sound_model.waveguide_course)
    'waveguide': {'f1', 't60', 't60_at_hz', 'decay_scale', 'strings', 'detune_cents', 'detune_drift_cents',
                  'strike_ratio', 'strike_jitter', 'stiffness', 'pitch_droop_cents', 'droop_tau', 'droop_vel_floor',
                  'roll_min_ms', 'roll_max_ms', 'bright_floor', 'bright_span', 'bright_exp',
                  # a curved bridge or a pressed coin the string grazes (coupled.contact_string)
                  'contact', 'contact_offset', 'contact_env_s', 'contact_at_hz'},
    'formant': {'formants', 'move'},
    'reed_bore': {'f1', 'bore', 'reed_offset', 'reed_slope', 'loss', 'bright', 'bright_harmonics', 'position', 'tune_cents'},
    'contact': {'threshold', 'restitution', 'env_s', 'mix'},
    'bandpass': {'band', 'order'},
    'body': {'file', 'source', 'licence', 'modes_per_khz', 'band', 'q', 'tilt_db_per_oct', 'seed', 'mix'},
    'none': set(),
}
VELOCITY_KEYS = {'level_exp', 'brightness', 'tau_shorten', 'soft_gain_db'}
VIBRATO_KEYS = {'hz', 'cents', 'delay_s', 'ease_s', 'rate_jitter', 'depth_jitter', 'jitter_s', 'am_db'}
CONTROL_KEYS = {'gain_db'}                       # a per-note level shape: curve | lfo | ou | env
REGISTER_KEYS = {'from', 'to', 'voices', 'why'}
MAX_VOICES = 8
MAX_MODES = 64
MAX_WORK = 6e8


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _in(v, lo, hi):
    return _num(v) and lo <= v <= hi


def _note_or_number(v, lo, hi, where, out):
    """A value that is either a frequency or the word "note" (the written pitch of the note being rendered)."""
    if v == 'note':
        return True
    if not _in(v, lo, hi):
        out.append(f'{where}: needs a frequency in Hz from {lo} to {hi}, or "note" for the written pitch')
        return False
    return True


def _unknown(where, given, known, out):
    for k in given:
        if k.startswith('_') or k in known:
            continue                       # `_source` is the loader's provenance, not a value the engine reads
        out.append(f'{where}: unknown key "{k}" (known: {", ".join(sorted(known)) or "none"})')


def _note_range(p, out):
    rng = p.get('range')
    if (not isinstance(rng, (list, tuple)) or len(rng) != 2 or not all(_num(v) for v in rng)
            or not 0 <= rng[0] < rng[1] <= 127):
        out.append(f'range must be [low, high] MIDI notes with 0 <= low < high <= 127 (got {rng!r})')
        return None
    return float(rng[0]), float(rng[1])


def _sources(p, out):
    src = p.get('sources')
    if not isinstance(src, list) or not src or not all(isinstance(s, str) and s.strip() for s in src):
        out.append('sources must name where the measured values come from (a preset with no source is a guess)')


# ------------------------------------------------------------------------------------------------ modal/1
def validate_legacy(p):
    """Every reason a `modal/1` preset cannot be rendered. Empty list = good."""
    bad = [f'missing "{k}"' for k in REQUIRED_LEGACY if k not in p]
    if bad:
        return bad
    if p.get('engine') != ENGINE_LEGACY:
        bad.append(f'engine must be "{ENGINE_LEGACY}" (got {p.get("engine")!r})')
    rng = _note_range(p, bad)
    ex = p.get('excitation')
    if not isinstance(ex, dict) or ex.get('kind') not in EXCITERS:
        bad.append(f'excitation must be an object whose "kind" is one of {", ".join(EXCITERS)} (got {ex!r})')
    elif ex['kind'] == 'impact':
        if not _in(ex.get('tau'), 0.0, 0.5) or ex.get('tau') == 0:
            bad.append(f'impact excitation needs a contact time "tau" in (0, 0.5] s (got {ex.get("tau")!r})')
    elif ex['kind'] == 'friction':
        if not _num(ex.get('beta')):
            bad.append('friction excitation needs a surface exponent "beta" (0 = white, 1 = pink)')
    modes = p.get('modes')
    if not isinstance(modes, dict):
        bad.append('modes must be an object')
    else:
        bad += _modal_problems(modes, rng, 'modes', treat_high=100000.0)
    _sources(p, bad)
    return bad


def _modal_problems(m, rng, where, min_ratio=1.0, treat_high=None):
    """The mode bank's own numbers: ratios, decay, damping, and whether the top mode reaches Nyquist."""
    out = []
    ratios = m.get('ratios')
    if m.get('law', 'custom') == 'custom' or m.get('ratios'):
        if (not isinstance(ratios, list) or len(ratios) < 2
                or not all(_num(r) and r >= min_ratio for r in ratios)):
            # a bell has a hum below its prime and a bar has modes far above it: a ratio is a multiple of the
            # written pitch, and only a struck body is free to put one *below* it.
            out.append(f'{where}.ratios must list at least two positive ratios (the fundamental is 1.0)'
                       if min_ratio < 1 else f'{where}.ratios must list at least two ratios >= 1 (the fundamental is 1.0)')
            return out
        if list(ratios) != sorted(ratios):
            out.append(f'{where}.ratios must be ascending')
    if not _in(m.get('t60'), 0.0, 30.0) or m.get('t60') == 0:
        out.append(f'{where}.t60 must be the fundamental decay in (0, 30] s')
    for k in ('damp_exp', 'gain_exp', 'strike_spread'):
        v = m.get(k, 0.0)
        if not _num(v) or v < 0:
            out.append(f'{where}.{k} must be a number >= 0 (got {v!r})')
    if rng and isinstance(ratios, list) and ratios:
        f_hi = 440.0 * 2 ** ((rng[1] - 69) / 12.0)
        top = f_hi * float(max(ratios))
        if top >= SR / 2 - 200:
            out.append(f'the top mode of the highest note reaches the Nyquist frequency; lower "range" or drop '
                       f'the top ratio (top note {f_hi:.0f} Hz x {max(ratios):g} = {top:.0f} Hz)')
    return out


# ------------------------------------------------------------------------------------------------ instrument/2
def validate_v2(p):
    """Every reason an `instrument/2` preset cannot be rendered. Empty list = good."""
    bad = [f'missing "{k}"' for k in REQUIRED_V2 if k not in p]
    if bad:
        return bad
    if p.get('engine') != ENGINE:
        bad.append(f'engine must be "{ENGINE}" (got {p.get("engine")!r})')
    _unknown('preset', p, TOP_V2, bad)
    # "type" is the label a setup's inline instrument carries ("model" here); anything else means it was filed under the wrong kind
    if 'type' in p and p['type'] != 'model':
        bad.append(f'type says {p["type"]!r} but this is a modelled (instrument/2) preset: set "type": "model" or leave it out')
    if p.get('fx'):
        import fx_engine
        bad += [f'fx: {w}' for w in fx_engine.problems(p['fx'])]
    rng = _note_range(p, bad)
    _sources(p, bad)
    if 'sustain' in p and not isinstance(p['sustain'], bool):
        bad.append('sustain must be true (the note holds until released) or false (it decays on its own)')
    vel = p.get('velocity')
    if vel is not None:
        if not isinstance(vel, dict):
            bad.append('velocity must be an object')
        else:
            _unknown('velocity', vel, VELOCITY_KEYS, bad)
            if 'level_exp' in vel and not _in(vel['level_exp'], 0.0, 4.0):
                bad.append('velocity.level_exp must be from 0 to 4')
    voices = p.get('voices')
    if not isinstance(voices, list) or not voices:
        return bad + ['voices must be a non-empty list of voices (one per layer of the instrument)']
    if len(voices) > MAX_VOICES:
        bad.append(f'{len(voices)} voices: the limit is {MAX_VOICES}')
    names = {v.get('name') for v in voices if isinstance(v, dict) and v.get('name')}
    bands, regs = _register_bands(p, rng, names, bad)
    # The voices are checked twice: as written, against the part of the range no register covers, and merged
    # with each register's patch against that register's own band. A mode bank that is clean at C4 can alias at
    # C7, and a register is exactly where a preset says which partials it keeps up there.
    if rng:
        free_top = _uncovered_top(rng, bands)
        if free_top is not None:
            bad += _voices_problems(voices, [rng[0], free_top], 'voice')
        for k, (lo, hi, merged) in enumerate(regs):
            bad += _voices_problems(merged, [lo, hi], f'register {k} voice')
    modes_total = 0
    for v in voices:
        for rs in _resonator_list(v):
            if rs.get('kind') == 'modal':
                modes_total += int(rs.get('n') or len(rs.get('ratios') or []))
    if modes_total > MAX_MODES:
        bad.append(f'{modes_total} modes across the voices: the limit is {MAX_MODES}')
    return bad


def _register_bands(p, rng, names, bad):
    """The declared `registers`, each with its merged voice list; validation errors are collected in `bad`."""
    bands, regs = [], []
    import deep_merge
    for j, reg in enumerate(p.get('registers') or []):
        w = f'register {j}'
        if not isinstance(reg, dict):
            bad.append(f'{w}: must be an object')
            continue
        _unknown(w, reg, REGISTER_KEYS, bad)
        if not _in(reg.get('from'), 0, 127) or not _in(reg.get('to'), 0, 127) or reg['from'] > reg['to']:
            bad.append(f'{w}: needs "from" and "to" MIDI notes with from <= to')
            continue
        if rng and (reg['from'] < rng[0] or reg['to'] > rng[1]):
            bad.append(f'{w}: {reg["from"]}-{reg["to"]} is outside the preset range {rng[0]:g}-{rng[1]:g}')
            continue
        extra = set(reg.get('voices') or {}) - names
        if extra:
            bad.append(f'{w}: no voice called {", ".join(sorted(extra))} (voices: {", ".join(sorted(names))})')
            continue
        merged = [deep_merge.merge(dict(v), (reg.get('voices') or {}).get(v.get('name'), {}))
                  if v.get('name') in (reg.get('voices') or {}) else dict(v)
                  for v in p['voices']]
        bands.append((float(reg['from']), float(reg['to'])))
        regs.append((float(reg['from']), float(reg['to']), merged))
    return bands, regs


def _uncovered_top(rng, bands):
    """The highest note to check the unpatched voices against, or None when the registers cover the range.

    MIDI notes are integers, so one band ending at 47 and the next starting at 48 is contiguous. A real gap
    means the base voices are used somewhere above it, and then they are checked against the whole range.
    """
    if not bands:
        return rng[1]
    lo, top = rng[0], None
    for a, b in sorted(bands):
        if a > lo:                                   # notes lo..a-1 play the unpatched voices
            top = max(top or 0, min(a - 1, rng[1]))
        lo = max(lo, b + 1)
    if lo <= rng[1]:                                 # the range runs on past the last register
        top = max(top or 0, rng[1])
    return top


def _voices_problems(voices, rng, label):
    out = []
    for i, v in enumerate(voices):
        if not isinstance(v, dict):
            out.append(f'{label} {i}: must be an object')
            continue
        w = f'{label} {i}' + (f' "{v.get("name")}"' if v.get('name') else '')
        out += voice_problems(v, rng, w)
    return out


def _resonator_list(v):
    """The resonator stages of a voice, in the order the signal meets them (single or chain)."""
    if 'resonators' in v:
        rs = v['resonators']
        return rs if isinstance(rs, list) else []
    return [v['resonator']] if isinstance(v.get('resonator'), dict) else [{'kind': 'none'}]


def voice_problems(v, rng, where):
    """A voice's own numbers: exciter, resonator chain, events, vibrato and the velocity laws."""
    out = []
    _unknown(where, v, VOICE_V2, out)
    if 'resonator' in v and 'resonators' in v:
        out.append(f'{where}: give "resonator" (one stage) or "resonators" (a chain), not both')
    ex = v.get('excite')
    if not isinstance(ex, dict) or ex.get('kind') not in EXCITERS_V2:
        out.append(f'{where}.excite: needs "kind" one of {", ".join(EXCITERS_V2)}')
    else:
        _unknown(f'{where}.excite', {k: x for k, x in ex.items() if k != 'kind'}, EXCITE_PARAMS[ex['kind']], out)
        out += _excite_problems(ex, where)
    stages = _resonator_list(v)
    if not stages:
        out.append(f'{where}.resonators: needs at least one stage')
    for i, rs in enumerate(stages):
        rw = f'{where}.resonators[{i}]'
        if not isinstance(rs, dict) or rs.get('kind') not in RESONATORS_V2:
            out.append(f'{rw}: needs "kind" one of {", ".join(RESONATORS_V2)}')
            continue
        _unknown(rw, {k: x for k, x in rs.items() if k != 'kind'}, RESONATOR_PARAMS[rs['kind']], out)
        out += _resonator_problems(rs, rng, rw)
    kinds = [rs.get('kind') for rs in stages if isinstance(rs, dict)]
    if isinstance(ex, dict) and ex.get('kind') == 'blow' and 'reed_bore' not in kinds:
        out.append(f'{where}: a blow excitation is a pressure, not a sound; it needs a "reed_bore" stage to turn it into a note')
    if 'reed_bore' in kinds and isinstance(ex, dict) and ex.get('kind') != 'blow':
        out.append(f'{where}: a reed_bore stage is driven by a mouth pressure; use excite.kind "blow"')
    ev = v.get('events')
    if not isinstance(ev, dict) or ev.get('kind') not in EVENTS_V2:
        out.append(f'{where}.events: needs "kind" one of {", ".join(EVENTS_V2)}')
    elif ev['kind'] == 'continuous' and isinstance(ex, dict) and ex.get('kind') in ('impact', 'burst'):
        out.append(f'{where}: an {ex["kind"]} excitation is an event; use events.kind "single"')
    elif ev['kind'] == 'single' and isinstance(ex, dict) and ex.get('kind') in ('friction', 'periodic', 'blow'):
        out.append(f'{where}: a {ex["kind"]} excitation runs for the held note; use events.kind "continuous"')
    vib = v.get('vibrato')
    if vib is not None:
        if not isinstance(vib, dict):
            out.append(f'{where}.vibrato must be an object')
        else:
            _unknown(f'{where}.vibrato', vib, VIBRATO_KEYS, out)
            if not _in(vib.get('hz'), 0.1, 12.0):
                out.append(f'{where}.vibrato.hz must be from 0.1 to 12 Hz')
            if not _in(vib.get('cents'), 0.0, 300.0):
                out.append(f'{where}.vibrato.cents must be from 0 to 300')
            for k in ('delay_s', 'ease_s'):
                if k in vib and not _in(vib[k], 0.0, 5.0):
                    out.append(f'{where}.vibrato.{k} must be from 0 to 5 s')
            for k, lo, hi in (('rate_jitter', 0.0, 0.5), ('depth_jitter', 0.0, 1.0), ('jitter_s', 0.05, 5.0), ('am_db', 0.0, 12.0)):
                if k in vib and not _in(vib[k], lo, hi):
                    out.append(f'{where}.vibrato.{k} must be from {lo:g} to {hi:g}')
            if isinstance(ex, dict) and ex.get('kind') not in ('periodic', 'friction', 'blow'):
                out.append(f'{where}.vibrato: a pitch vibrato needs a periodic, friction or blow excitation')
    vel = v.get('velocity')
    if vel is not None:
        if not isinstance(vel, dict):
            out.append(f'{where}.velocity must be an object')
        else:
            _unknown(f'{where}.velocity', vel, VELOCITY_KEYS, out)
            if 'brightness' in vel and not _in(vel['brightness'], 0.0, 1.0):
                out.append(f'{where}.velocity.brightness must be from 0 to 1')
            if 'tau_shorten' in vel and not _in(vel['tau_shorten'], 0.0, 0.95):
                out.append(f'{where}.velocity.tau_shorten must be from 0 to 0.95')
            if 'soft_gain_db' in vel and not _in(vel['soft_gain_db'], -60.0, 24.0):
                out.append(f'{where}.velocity.soft_gain_db must be from -60 to 24 dB')
            if 'level_exp' in vel and not _in(vel['level_exp'], 0.0, 4.0):
                out.append(f'{where}.velocity.level_exp must be from 0 to 4')
    ctl = v.get('control')
    if ctl is not None and (not isinstance(ctl, dict)):
        out.append(f'{where}.control must be an object')
    elif isinstance(ctl, dict):
        _unknown(f'{where}.control', ctl, CONTROL_KEYS, out)
    if 'ring_s' in v and not _in(v['ring_s'], 0.0, 20.0):
        out.append(f'{where}.ring_s must be from 0 to 20 s')
    from instrument_engine import shaping
    out += shaping.voice_problems(v, where)
    return out


def _excite_problems(ex, where):
    out = []
    kind, w = ex['kind'], f'{where}.excite'
    if kind == 'impact' and not (_in(ex.get('tau'), 0.0, 0.5) and ex.get('tau')):
        out.append(f'{w}.tau: an impact needs a contact time in (0, 0.5] s')
    if kind == 'impact' and 'tau_at_hz' in ex and not _in(ex['tau_at_hz'], 20.0, 12000.0):
        out.append(f'{w}.tau_at_hz: the frequency above which the contact time follows the period (tau ~ 1/f), 20-12000 Hz')
    if kind == 'friction' and not _num(ex.get('beta')):
        out.append(f'{w}.beta: a surface exponent for the friction profile (0 = white, 1 = pink)')
    if kind == 'friction' and 'slip_hz' in ex and not (ex['slip_hz'] == 'note' or _in(ex['slip_hz'], 0.0, 12000.0)):
        out.append(f'{w}.slip_hz: a stick-slip rate in Hz, or "note" for the written pitch (a bow, a wet finger)')
    if kind == 'periodic':
        if not _note_or_number(ex.get('f0'), 5.0, 12000.0, f'{w}.f0', out):
            pass
        if not _in(ex.get('harmonics', 12), 1, 64):
            out.append(f'{w}.harmonics must be from 1 to 64')
        if 'am_hz' in ex and not (ex['am_hz'] == 'note' or _in(ex['am_hz'], 0.0, 4000.0)):
            out.append(f'{w}.am_hz: needs a rate in Hz or "note"')
        if 'noise_mix' in ex and not _in(ex['noise_mix'], 0.0, 1.0):
            out.append(f'{w}.noise_mix must be from 0 to 1')
        if 'jitter' in ex and not _in(ex['jitter'], 0.0, 0.5):
            out.append(f'{w}.jitter must be from 0 to 0.5')
        if 'glide' in ex and not (isinstance(ex['glide'], list) and len(ex['glide']) == 2
                                  and all(_in(g, 1.0, 24000.0) for g in ex['glide'])):
            out.append(f'{w}.glide: [start_hz, end_hz] (a siren)')
    if kind == 'blow':
        out += _table_problems(ex, 'blow', w, excite=True)
    if kind in ('burst', 'noise') and 'band' in ex:
        b = ex['band']
        if not (isinstance(b, list) and len(b) == 2 and all(_num(x) for x in b) and 0 < b[0] < b[1]):
            out.append(f'{w}.band must be [low_hz, high_hz] with 0 < low < high')
    if kind == 'noise' and 'attack' in ex and not _in(ex['attack'], 0.0, 5.0):
        out.append(f'{w}.attack must be from 0 to 5 s')
    return out


def _resonator_problems(rs, rng, where):
    out = []
    kind = rs['kind']
    if kind == 'modal':
        m = {k: rs[k] for k in ('ratios', 't60', 'damp_exp', 'gain_exp', 'strike_spread') if k in rs}
        if 'law' in rs and rs['law'] not in LAWS:
            out.append(f'{where}.law "{rs["law"]}": use one of {", ".join(LAWS)}')
        f1 = rs.get('f1', 'note')
        _note_or_number(f1, 10.0, 12000.0, f'{where}.f1', out)
        if 't60_at_hz' in rs and not _in(rs['t60_at_hz'], 10.0, 12000.0):
            out.append(f'{where}.t60_at_hz: the frequency at which "t60" holds, in Hz (the decay follows 1/f)')
        if 't60_at_hz' in rs and 't60' not in rs:
            out.append(f'{where}.t60_at_hz needs "t60" (the decay time at that frequency)')
        if 'ratios' in rs or rs.get('law', 'custom') == 'custom':
            out += _modal_problems(m, rng if f1 == 'note' else None, where, min_ratio=1e-6)
        else:
            # a named law still needs its decay numbers, and its top partial still has to fit in the band:
            # `n` partials of a bar or a string law can alias just as easily as a declared ratio list.
            if 't60' in rs and not (_in(rs['t60'], 0.0, 30.0) and rs['t60']):
                out.append(f'{where}.t60: (0, 30] s')
            if rng and f1 == 'note':
                try:
                    import sound_model
                    top_ratio = float(max(sound_model.mode_ratios(
                        {'n': int(rs.get('n') or 8), 'law': rs.get('law', 'string')})))
                except Exception:                      # an unknown law is reported by sound_model at render time
                    top_ratio = None
                if top_ratio:
                    f_hi = 440.0 * 2 ** ((rng[1] - 69) / 12.0)
                    if f_hi * top_ratio >= SR / 2 - 200:
                        out.append(f'{where}: the top mode of the highest note reaches the Nyquist frequency; lower "range" '
                                   f'or drop "n" (top note {f_hi:.0f} Hz x {top_ratio:g} = {f_hi * top_ratio:.0f} Hz)')
        if rs.get('pitch_droop_cents'):
            out += _table_problems({k: rs[k] for k in ('pitch_droop_cents', 'droop_tau', 'droop_vel_floor') if k in rs},
                                   'modal', where)
    elif kind == 'waveguide':
        out += _waveguide_problems(rs, rng, where)
    elif kind == 'reed_bore':
        out += _table_problems(rs, 'reed_bore', where)
        _note_or_number(rs.get('f1', 'note'), 20.0, 4000.0, f'{where}.f1', out)
        if 'bore' in rs and rs['bore'] not in ('conical', 'cylindrical'):
            out.append(f'{where}.bore: "conical" (all harmonics: an oboe, a shawm) or "cylindrical" (odd: a clarinet)')
        if rng and rs.get('f1', 'note') == 'note':
            f_hi = 440.0 * 2 ** ((rng[1] - 69) / 12.0)
            if f_hi > SR / 12.0:
                out.append(f'{where}: the highest note ({f_hi:.0f} Hz) leaves the bore too short at {SR} Hz; lower "range"')
    elif kind == 'contact':
        out += _table_problems(rs, 'contact', where)
    elif kind == 'formant':
        mv = rs.get('move')
        if mv is not None:
            pts = mv.get('points') if isinstance(mv, dict) else None
            ok = isinstance(mv, dict) and set(mv) <= {'points', 'lfo_hz', 'lfo_cents', 'lfo_phase'} and (
                pts is None or (isinstance(pts, list) and pts and all(
                    isinstance(q, list) and len(q) == 2 and _in(q[0], 0.0, 60.0) and _in(q[1], 0.1, 8.0) for q in pts)))
            ok = ok and _in(mv.get('lfo_hz', 1.0), 0.0, 40.0) and _in(mv.get('lfo_cents', 0.0), 0.0, 2400.0) \
                and _in(mv.get('lfo_phase', 0.0), -7.0, 7.0)
            if not ok:
                out.append(f'{where}.move: {{"points": [[seconds, ratio 0.1-8], ...], "lfo_hz": 0-40, "lfo_cents": 0-2400, '
                           f'"lfo_phase": radians}}: how the formants move over the note')
        fm = rs.get('formants')
        if not (isinstance(fm, list) and fm and all(
                isinstance(f, (list, tuple)) and len(f) in (2, 3) and _num(f[0]) and _num(f[1])
                and 20 <= f[0] <= SR / 2 - 200 and f[1] > 1 for f in fm)):
            out.append(f'{where}.formants: [[freq_hz, bandwidth_hz, gain(optional)], ...] with freq under Nyquist')
    elif kind == 'bandpass':
        b = rs.get('band')
        if not (isinstance(b, list) and len(b) == 2 and all(_num(x) for x in b) and 0 < b[0] < b[1]):
            out.append(f'{where}.band must be [low_hz, high_hz]')
        if 'order' in rs and not _in(rs['order'], 1, 8):
            out.append(f'{where}.order must be from 1 to 8')
    elif kind == 'body':
        if rs.get('file') and not (str(rs.get('source') or '').strip() and str(rs.get('licence') or '').strip()):
            out.append(f'{where}: a body IR "file" needs "source" and "licence"')
        for k, lo, hi in (('modes_per_khz', 1.0, 400.0), ('q', 2.0, 400.0), ('tilt_db_per_oct', -12.0, 6.0), ('mix', 0.0, 1.0)):
            if k in rs and not _in(rs[k], lo, hi):
                out.append(f'{where}.{k} must be from {lo:g} to {hi:g}')
        b = rs.get('band')
        if b is not None and not (isinstance(b, list) and len(b) == 2 and all(_num(x) for x in b) and 20 <= b[0] < b[1]):
            out.append(f'{where}.band must be [low_hz, high_hz]')
    return out


def _table_problems(d, kind, where, excite=False):
    """Every number in `d` within the bounds sound_model's table gives it (the kernel would clamp it silently otherwise)."""
    import sound_model
    spec = (sound_model.EXCITE if excite else sound_model.RESONATOR)[kind]
    out = []
    for k, v in d.items():
        sp = spec.get(k)
        if k in ('kind', 'f1') or not (isinstance(sp, tuple) and len(sp) == 3 and _num(sp[1])):
            continue
        if not _num(v) or not sp[1] <= v <= sp[2]:
            out.append(f'{where}.{k}={v!r}: needs a number from {sp[1]} to {sp[2]}')
    return out


def _waveguide_problems(rs, rng, where):
    """A waveguide course's numbers: each one is bounded by the table the renderer reads, so a preset cannot carry one
    the kernel would clamp silently, and the highest note must leave the loop a usable delay line."""
    import sound_model
    out = []
    spec = sound_model.RESONATOR['waveguide']
    for k, v in rs.items():
        d = spec.get(k)
        if k in ('kind', 't60_at_hz', 'f1') or not (isinstance(d, tuple) and len(d) == 3):
            continue
        if not _num(v) or not d[1] <= v <= d[2]:
            out.append(f'{where}.{k}={v!r}: needs a number from {d[1]} to {d[2]}')
    if 'strings' in rs and rs['strings'] != int(rs['strings']):
        out.append(f'{where}.strings: a whole number of unison strings, 1 to 4')
    f1 = rs.get('f1', 'note')
    _note_or_number(f1, 20.0, 4000.0, f'{where}.f1', out)
    if 't60_at_hz' in rs and not _in(rs['t60_at_hz'], 10.0, 12000.0):
        out.append(f'{where}.t60_at_hz: the frequency at which "t60" holds, in Hz (the decay follows 1/f)')
    if rs.get('contact_at_hz') is not None and not _in(rs['contact_at_hz'], 20.0, 4000.0):
        out.append(f'{where}.contact_at_hz: the frequency above which the bridge contact falls as 1/f, 20-4000 Hz')
    if rs.get('roll_min_ms', 0.0) > rs.get('roll_max_ms', 1.0) and _num(rs.get('roll_min_ms')) and _num(rs.get('roll_max_ms')):
        out.append(f'{where}: roll_min_ms must not exceed roll_max_ms')
    if rng and f1 == 'note':
        f_hi = 440.0 * 2 ** ((rng[1] - 69) / 12.0)
        if f_hi > SR / 6.0:                       # the loop needs a few samples of delay beyond its own filters
            out.append(f'{where}: the highest note ({f_hi:.0f} Hz) leaves the waveguide loop too short at {SR} Hz; '
                       f'lower "range" (top limit {SR / 6.0:.0f} Hz)')
    return out


def problems(p):
    """Every reason a preset cannot be rendered, for whichever engine it declares."""
    if not isinstance(p, dict):
        return ['a preset must be an object']
    if p.get('engine') == ENGINE:
        if p.get('macros') is not None:          # the knobs first, then the preset as they set it
            from instrument_engine import shaping
            bad = shaping.macro_problems(p)
            return bad + (validate_v2(shaping.resolve_macros(p)) if not bad else [])
        return validate_v2(p)
    if p.get('engine') == ENGINE_SPECTRAL:
        import spectral_model
        return spectral_model.problems(p)
    return validate_legacy(p)


def work_estimate(p, dur):
    """Rough multiply-adds for one note: modes and stages over the ring, which is what a long preset costs."""
    total = 0.0
    if p.get('engine') == ENGINE:
        for v in p.get('voices') or []:
            stages = _resonator_list(v)
            modes = sum(int(rs.get('n') or len(rs.get('ratios') or [1])) for rs in stages if rs.get('kind') == 'modal')
            modes += 2 * sum(1 for rs in stages if rs.get('kind') == 'formant')
            modes += sum(3 * int(rs.get('strings', 3)) for rs in stages if rs.get('kind') == 'waveguide')
            modes += sum(4 for rs in stages if rs.get('kind') in ('reed_bore', 'contact'))
            modes += sum(int(rs.get('n') or 8) for rs in stages if rs.get('kind') == 'modal' and rs.get('pitch_droop_cents'))
            total += max(1, modes) * dur * SR * 4
    else:
        modes = len(((p.get('modes') or {}).get('ratios')) or [1])
        total += modes * dur * SR * 4
    return total

"""shaping.py - the playable layer of a modelled voice: zones, envelopes, a filter, LFOs, a mod matrix, macros.

The physics (exciter -> resonators) makes the sound; this is what a player of a commercial instrument expects to shape
it with afterwards, in the order a sampler or a synth applies it (Kontakt's zone -> group modulation, Falcon's keygroup,
Ableton Sampler's Pitch -> Filter -> Amp, Vital's matrix):

    zone        `keys` / `vels` [lo, hi] with `key_fade` / `vel_fade`: where on the keyboard and how hard a voice plays
    pitch       `tune_cents`, plus any mod routed to "pitch" (a read at a varying rate, like a sampler's pitch mod)
    filter      `filter`: lp / hp / bp / notch, 12 or 24 dB, cutoff, resonance, key and velocity tracking, its own envelope
    amp         `amp`: delay, attack, hold, decay, sustain, release (DAHDSR) with a curve; the release rings past note-off
    mods        `lfos` (two) and `mods` (source -> target -> amount) for pitch, cutoff, resonance, gain and pan
    pan         `pan`: where the voice sits in the stereo pair

and on the preset: `macros`, named 0..1 knobs that each set several parameters at once (a path, a min and a max).

Every block is optional and a voice that declares none of them renders sample for sample as it did before this module
existed. Every number is bounded here, and the table `ui_spec()` (labels, units, ranges, defaults, help) is what the
designer page draws its controls from, so there is one list.
"""
import copy
import math

import numpy as np

# ------------------------------------------------------------------------------------------------ the parameter table
# key: (default, low, high, unit, label, help)
ENV = {
    'delay': (0.0, 0.0, 10.0, 's', 'Delay', 'Time before the envelope starts'),
    'attack': (0.005, 0.0, 20.0, 's', 'Attack', 'Rise from silence to full level'),
    'hold': (0.0, 0.0, 10.0, 's', 'Hold', 'Time held at full level before the decay'),
    'decay': (0.3, 0.0, 30.0, 's', 'Decay', 'Fall from full level to the sustain level'),
    'sustain': (1.0, 0.0, 1.0, '', 'Sustain', 'Level held while the key is down (0..1)'),
    'release': (0.2, 0.0, 30.0, 's', 'Release', 'Fall to silence after the key is released'),
    'curve': (0.5, 0.0, 1.0, '', 'Curve', '0 = straight lines, 1 = strongly exponential segments'),
}
FILTER_TYPES = ('lp', 'hp', 'bp', 'notch')
FILTER = {
    'type': ('lp', None, None, '', 'Type', 'lp low-pass · hp high-pass · bp band-pass · notch'),
    'slope': (12, 12, 24, 'dB/oct', 'Slope', '12 (2-pole) or 24 (4-pole)'),
    'cutoff_hz': (8000.0, 20.0, 20000.0, 'Hz', 'Cutoff', 'Corner frequency at C4, velocity 0, envelope at rest'),
    'resonance': (0.1, 0.0, 1.0, '', 'Resonance', 'Peak at the cutoff; near 1 the filter almost rings'),
    'key_track': (0.0, -1.0, 2.0, '', 'Key track', '1 = the cutoff follows the note (an octave up per octave above C4)'),
    'vel_track': (0.0, -4.0, 4.0, 'oct', 'Vel → cutoff', 'Octaves added to the cutoff at full velocity'),
    'env_amount': (0.0, -8.0, 8.0, 'oct', 'Env amount', 'Octaves the filter envelope moves the cutoff at its peak'),
}
LFO_SHAPES = ('sine', 'triangle', 'saw', 'square', 'sh')
LFO = {
    'shape': ('sine', None, None, '', 'Shape', 'sine · triangle · saw · square · sh (sample and hold)'),
    'hz': (5.0, 0.01, 40.0, 'Hz', 'Rate', 'Cycles per second'),
    'delay_s': (0.0, 0.0, 10.0, 's', 'Delay', 'Time before the LFO starts'),
    'fade_s': (0.0, 0.0, 10.0, 's', 'Fade in', 'Time the depth takes to arrive after the delay'),
    'phase': (None, 0.0, 1.0, 'cycle', 'Phase', 'Start phase per note (0..1); empty = a different phase every note'),
}
MOD_SOURCES = ('lfo1', 'lfo2', 'amp_env', 'filter_env', 'velocity', 'key', 'random', 'expression')
MOD_SOURCE_HELP = {
    'lfo1': 'LFO 1, bipolar -1..1', 'lfo2': 'LFO 2, bipolar -1..1', 'amp_env': 'the amp envelope, 0..1',
    'filter_env': 'the filter envelope, 0..1', 'velocity': 'how hard the note is played, 0..1',
    'key': 'the note, -1 (C-1) .. 0 (C4) .. +1', 'random': 'a new value per note, -1..1',
    'expression': 'the track expression / dynamics curve, 0..1'}
MOD_TARGETS = {          # target: (low, high, unit, label)
    'pitch': (-2400.0, 2400.0, 'cents', 'Pitch'),
    'cutoff': (-8.0, 8.0, 'oct', 'Filter cutoff'),
    'resonance': (-1.0, 1.0, '', 'Filter resonance'),
    'gain': (-48.0, 48.0, 'dB', 'Level'),
    'pan': (-1.0, 1.0, '', 'Pan'),
}
VOICE = {
    'keys': ([0, 127], 0, 127, 'MIDI', 'Key zone', 'Lowest and highest note this voice plays'),
    'key_fade': (0, 0, 48, 'st', 'Key fade', 'Semitones over which the voice fades in outside its key zone'),
    'vels': ([0, 127], 0, 127, 'vel', 'Velocity zone', 'Softest and hardest velocity this voice plays'),
    'vel_fade': (0, 0, 127, 'vel', 'Vel fade', 'Velocity steps over which the voice fades in outside its zone'),
    'pan': (0.0, -1.0, 1.0, '', 'Pan', '-1 left · 0 centre · +1 right'),
    'tune_cents': (0.0, -2400.0, 2400.0, 'cents', 'Tune', 'Fixed detune of this voice'),
}
# the existing velocity laws and vibrato (schema.py checks them); here only for the page's knobs
VELOCITY = {
    'level_exp': (1.2, 0.0, 4.0, '', 'Vel curve', 'Level = velocity ^ this: 1 linear, 2 steep, 0 = every note the same'),
    'brightness': (0.0, 0.0, 1.0, '', 'Vel → bright', 'How much darker a soft note is'),
    'tau_shorten': (0.0, 0.0, 0.95, '', 'Vel → contact', 'How much shorter a hard strike is (impact)'),
    'soft_gain_db': (0.0, -60.0, 24.0, 'dB', 'Soft boost', 'Extra level when played softly (bow hair, breath)'),
}
VIBRATO = {
    'hz': (5.5, 0.1, 12.0, 'Hz', 'Rate', 'Vibrato cycles per second'),
    'cents': (8.0, 0.0, 300.0, 'cents', 'Depth', 'Peak pitch deviation'),
    'delay_s': (0.3, 0.0, 5.0, 's', 'Delay', 'Time before the vibrato starts (the note speaks in tune first)'),
    'ease_s': (0.2, 0.0, 5.0, 's', 'Ease in', 'Time the depth takes to arrive'),
    'rate_jitter': (0.0, 0.0, 0.5, '', 'Rate drift', 'How much the rate wanders (a player is not a clock)'),
    'depth_jitter': (0.0, 0.0, 1.0, '', 'Depth drift', 'How much the depth wanders'),
    'jitter_s': (0.6, 0.05, 5.0, 's', 'Drift speed', 'How fast the rate and depth wander'),
    'am_db': (0.0, 0.0, 12.0, 'dB', 'Level wobble', 'Loudness moving with the pitch'),
}
SHAPING_KEYS = set(VOICE) | {'amp', 'filter', 'lfos', 'mods'}
MAX_LFOS, MAX_MODS, MAX_MACROS, MAX_MACRO_TARGETS = 2, 8, 8, 8

# What the exciter and resonator keys mean, for the page. The ranges themselves stay in sound_model's tables.
PHYSICS_LABELS = {
    'tau': ('Contact time', 's', 'How long the hammer, mallet or burst touches: shorter is harder and brighter'),
    'beta': ('Surface', '', 'Friction texture exponent: 0 white (rough), 1 pink (smooth); negative is smoother still'),
    'speed': ('Bow speed', '', 'Contact speed: faster is louder and brighter'),
    'speed_curve': ('Speed curve', '', 'Bow speed over the note, [[t, speed], ...]'),
    'amp_exp': ('Level law', '', 'How the level follows the speed'),
    'slip_hz': ('Stick-slip', 'Hz', 'The rate the contact grabs and releases; "note" locks it to the pitch'),
    'slip_depth': ('Slip depth', '', 'How strongly the stick-slip pulses'),
    'color': ('Noise colour', '', 'white, pink or brown'),
    'band': ('Band', 'Hz', '[low, high] limits of the band'),
    'attack': ('Attack', 's', 'Rise time of the exciter'),
    'hold': ('Hold', 's', 'Time the exciter holds before it decays'),
    'f0': ('Source pitch', 'Hz', '"note" puts it on the written pitch; a number is a reference that transposes'),
    'harmonics': ('Harmonics', '', 'Number of partials the source carries'),
    'glide': ('Glide', 'Hz', '[start, end] frequencies (a siren)'),
    'jitter': ('Jitter', '', 'Random pitch wobble of the source'),
    'am_hz': ('Buzz rate', 'Hz', 'Amplitude modulation rate; "note" = a buzzing bridge on the pitch'),
    'am_depth': ('Buzz depth', '', 'How deep the amplitude modulation goes'),
    'noise_mix': ('Breath', '', 'Share of turbulence noise mixed into the source (a reed, an air jet)'),
    'rolloff': ('Roll-off', '', 'Steepness of the harmonic spectrum (1 = 1/n)'),
    'law': ('Mode law', '', 'Where the partials sit: string (harmonic), bar, membrane, tube...'),
    'f1': ('Fundamental', 'Hz', '"note" puts the bank on the written pitch; a number is a fixed body resonance'),
    'ratios': ('Ratios', '', 'Partials as multiples of the fundamental (custom law)'),
    'n': ('Partials', '', 'Number of modes'),
    't60': ('Ring time', 's', 'Time for the fundamental to fall 60 dB'),
    't60_at_hz': ('Ring ref.', 'Hz', 'The frequency at which the ring time holds (it then follows 1/f)'),
    'damp_exp': ('Damping tilt', '', 'How much faster the upper partials die'),
    'gain_exp': ('Spectral tilt', '', 'How much quieter the upper partials start'),
    'strike_spread': ('Strike spread', '', 'How widely the strike spreads across the modes'),
    'formants': ('Formants', 'Hz', '[[freq, bandwidth, gain?], ...]'),
    'order': ('Order', '', 'Filter order of the band'),
    'decay_scale': ('Decay scale', '', 'Multiplies every ring time'),
    'strings': ('Strings', '', 'Unison strings per note (1..4)'),
    'detune_cents': ('Detune', 'cents', 'Spread between the unison strings'),
    'strike_ratio': ('Strike point', '', 'Where on the string it is struck (0.5 = middle)'),
    'stiffness': ('Stiffness', '', 'Inharmonicity of a stiff string'),
    'modes_per_khz': ('Body density', '/kHz', 'Body resonances per kHz'),
    'q': ('Body Q', '', 'Sharpness of each body resonance'),
    'tilt_db_per_oct': ('Body tilt', 'dB/oct', 'Brightness of the body'),
    'mix': ('Mix', '', 'Share of the body in the output'),
    'hz': ('Rate', 'Hz', 'Cycles per second'),
    'cents': ('Depth', 'cents', 'Peak pitch deviation'),
    'delay_s': ('Delay', 's', 'Time before it starts'),
    'ease_s': ('Ease in', 's', 'Time the depth takes to arrive'),
    'level_exp': ('Velocity curve', '', 'Level = velocity^this (1 linear, 2 steep)'),
    'brightness': ('Vel → brightness', '', 'How much darker a soft note is (0..1)'),
    'tau_shorten': ('Vel → contact', '', 'How much shorter a hard strike is (0..0.95)'),
    'soft_gain_db': ('Soft boost', 'dB', 'Extra level when played softly (bow hair, breath)'),
    'gain_db': ('Level', 'dB', 'Level of this voice'),
    'pressure': ('Breath pressure', '', 'Mouth or bag pressure behind the reed: too little squeaks, too much overblows'),
    'vel_pressure': ('Vel → pressure', '', 'How much less pressure a soft note gets (0..1)'),
    'bore': ('Bore', '', 'conical (all harmonics: oboe, shawm) or cylindrical (odd harmonics: clarinet)'),
    'reed_offset': ('Reed opening', '', 'How open the reed is at rest'),
    'reed_slope': ('Reed stiffness', '', 'How fast the reed closes as the pressure difference grows'),
    'loss': ('Bore loss', '', 'Share of the wave that comes back each round trip'),
    'bright': ('Bore brightness', '', 'How much of the top the bore keeps each round trip'),
    'bright_harmonics': ('Bore brightness (harmonics)', '', 'Bore brightness set as the harmonic where the bore starts to darken, so it follows the note'),
    'position': ('Reed position', '', 'Where along a conical bore the reed sits; shapes the spectrum'),
    'tune_cents': ('Tuning', 'cents', 'Moves the bore length'),
    'contact': ('Bridge contact', '', 'How much shorter the string is while it presses into the bridge (jawari, sawari, a coin)'),
    'contact_offset': ('Contact point', '', 'Share of the swing where the string starts touching'),
    'contact_env_s': ('Contact release', 's', 'How fast the contact follows the decaying string'),
    'contact_at_hz': ('Contact ref.', 'Hz', 'Above this the contact lightens as 1/f (a stopped string swings less)'),
    'threshold': ('Barrier', '', 'Share of the running level where the buzzing bridge is hit'),
    'restitution': ('Bounce', '', 'How much of the swing comes back off the barrier (0 = a hard stop)'),
    'env_s': ('Release', 's', 'How fast the barrier follows the level'),
    'pitch_droop_cents': ('Pitch droop', 'cents', 'How sharp a hard stroke starts before the tension falls back'),
    'droop_tau': ('Droop time', 's', 'How fast the stroke settles to pitch'),
    'move': ('Movement', '', 'How the resonances move over the note: points [[s, ratio], ...] and/or an LFO'),
}


def _spec_out(table):
    return {k: dict(default=d, min=lo, max=hi, unit=u, label=lab, help=hp) for k, (d, lo, hi, u, lab, hp) in table.items()}


def ui_spec():
    """Every control the designer page draws, with its range and meaning (one list, read from here)."""
    import sound_model
    phys = {}
    for table in (sound_model.EXCITE, sound_model.RESONATOR):
        for kind, keys in table.items():
            for k, spec in keys.items():
                lab, unit, hp = PHYSICS_LABELS.get(k, (k.replace('_', ' '), '', ''))
                rng = spec[1:] if isinstance(spec, tuple) and len(spec) == 3 and all(isinstance(x, (int, float)) for x in spec) else None
                phys.setdefault(kind, {})[k] = dict(label=lab, unit=unit, help=hp, default=sound_model._spec_default(spec),
                                                    min=rng[0] if rng else None, max=rng[1] if rng else None)
    return dict(env=_spec_out(ENV), filter=_spec_out(FILTER), filter_types=list(FILTER_TYPES), lfo=_spec_out(LFO),
                lfo_shapes=list(LFO_SHAPES), voice=_spec_out(VOICE), velocity=_spec_out(VELOCITY), vibrato=_spec_out(VIBRATO),
                mod_sources=[dict(id=s, help=MOD_SOURCE_HELP[s]) for s in MOD_SOURCES],
                mod_targets={k: dict(min=lo, max=hi, unit=u, label=lab) for k, (lo, hi, u, lab) in MOD_TARGETS.items()},
                labels={k: dict(label=a, unit=b, help=c) for k, (a, b, c) in PHYSICS_LABELS.items()}, physics=phys,
                limits=dict(lfos=MAX_LFOS, mods=MAX_MODS, macros=MAX_MACROS, macro_targets=MAX_MACRO_TARGETS))


# ------------------------------------------------------------------------------------------------ checks
def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _bounded(where, obj, table, out):
    for k, v in obj.items():
        if k not in table:
            out.append(f'{where}: unknown key "{k}" (known: {", ".join(table)})')
            continue
        d, lo, hi = table[k][:3]
        if lo is None:
            continue
        if not _num(v) or not lo <= v <= hi:
            out.append(f'{where}.{k}={v!r}: needs a number from {lo:g} to {hi:g}')


def _pair(where, v, lo, hi, out):
    if not (isinstance(v, list) and len(v) == 2 and all(_num(x) for x in v) and lo <= v[0] <= v[1] <= hi):
        out.append(f'{where} must be [low, high] from {lo} to {hi}')


def env_problems(where, e, out):
    if not isinstance(e, dict):
        out.append(f'{where} must be an object (delay, attack, hold, decay, sustain, release, curve)')
        return
    _bounded(where, e, ENV, out)


def voice_problems(v, where):
    """Every reason the playable layer of one voice is refused (empty = good)."""
    out = []
    for k in ('keys', 'vels'):
        if k in v:
            _pair(f'{where}.{k}', v[k], 0, 127, out)
    _bounded(where, {k: v[k] for k in ('key_fade', 'vel_fade', 'pan', 'tune_cents') if k in v}, VOICE, out)
    if 'amp' in v:
        env_problems(f'{where}.amp', v['amp'], out)
    f = v.get('filter')
    if f is not None:
        if not isinstance(f, dict):
            out.append(f'{where}.filter must be an object')
        else:
            if f.get('type', 'lp') not in FILTER_TYPES:
                out.append(f'{where}.filter.type must be one of {", ".join(FILTER_TYPES)}')
            if f.get('slope', 12) not in (12, 24):
                out.append(f'{where}.filter.slope must be 12 or 24')
            _bounded(f'{where}.filter', {k: x for k, x in f.items() if k not in ('type', 'slope', 'env')}, FILTER, out)
            if 'env' in f:
                env_problems(f'{where}.filter.env', f['env'], out)
    lfos = v.get('lfos')
    if lfos is not None:
        if not isinstance(lfos, list) or len(lfos) > MAX_LFOS:
            out.append(f'{where}.lfos must be a list of at most {MAX_LFOS} LFOs')
        else:
            for i, lf in enumerate(lfos):
                w = f'{where}.lfos[{i}]'
                if not isinstance(lf, dict):
                    out.append(f'{w} must be an object')
                    continue
                if lf.get('shape', 'sine') not in LFO_SHAPES:
                    out.append(f'{w}.shape must be one of {", ".join(LFO_SHAPES)}')
                _bounded(w, {k: x for k, x in lf.items() if k != 'shape' and not (k == 'phase' and x is None)}, LFO, out)
    mods = v.get('mods')
    if mods is not None:
        if not isinstance(mods, list) or len(mods) > MAX_MODS:
            out.append(f'{where}.mods must be a list of at most {MAX_MODS} routings')
        else:
            n_lfo = len(lfos) if isinstance(lfos, list) else 0
            for i, m in enumerate(mods):
                w = f'{where}.mods[{i}]'
                if not isinstance(m, dict) or set(m) - {'source', 'target', 'amount'}:
                    out.append(f'{w} must be {{source, target, amount}}')
                    continue
                if m.get('source') not in MOD_SOURCES:
                    out.append(f'{w}.source must be one of {", ".join(MOD_SOURCES)}')
                elif m['source'].startswith('lfo') and int(m['source'][3:]) > n_lfo:
                    out.append(f'{w}: {m["source"]} is not declared in "lfos"')
                elif m['source'] == 'filter_env' and not (isinstance(v.get('filter'), dict) and 'env' in v['filter']):
                    out.append(f'{w}: filter_env needs a "filter" with an "env"')
                elif m['source'] == 'amp_env' and 'amp' not in v:
                    out.append(f'{w}: amp_env needs an "amp" envelope')
                t = MOD_TARGETS.get(m.get('target'))
                if not t:
                    out.append(f'{w}.target must be one of {", ".join(MOD_TARGETS)}')
                elif not (_num(m.get('amount')) and t[0] <= m['amount'] <= t[1]):
                    out.append(f'{w}.amount needs a number from {t[0]:g} to {t[1]:g} {t[2]}'.rstrip())
                elif m['target'] in ('cutoff', 'resonance') and not isinstance(v.get('filter'), dict):
                    out.append(f'{w}: a {m["target"]} routing needs a "filter"')
    return out


def active(v):
    return any(k in v for k in SHAPING_KEYS)


def release_s(p):
    """The longest amp release any voice of a preset declares (0 when none does)."""
    rel = 0.0
    for v in p.get('voices') or []:
        if isinstance(v, dict) and isinstance(v.get('amp'), dict):
            rel = max(rel, float(v['amp'].get('release', ENV['release'][0])))
    return rel


# ------------------------------------------------------------------------------------------------ macros
def _walk(p, parts, create):
    cur = p
    for part in parts:
        if isinstance(cur, list):
            idx = int(part) if str(part).lstrip('-').isdigit() else next(
                (j for j, x in enumerate(cur) if isinstance(x, dict) and x.get('name') == part), None)
            if idx is None or not -len(cur) <= idx < len(cur):
                raise KeyError(part)
            cur = cur[idx]
        elif isinstance(cur, dict):
            if part not in cur:
                if not create:
                    raise KeyError(part)
                cur[part] = {}
            cur = cur[part]
        else:
            raise KeyError(part)
    return cur


def macro_problems(p):
    out = []
    ms = p.get('macros')
    if ms is None:
        return out
    if not isinstance(ms, list) or len(ms) > MAX_MACROS:
        return [f'macros must be a list of at most {MAX_MACROS} macros']
    names = set()
    for i, m in enumerate(ms):
        w = f'macros[{i}]'
        if not isinstance(m, dict) or set(m) - {'name', 'value', 'targets'}:
            out.append(f'{w} must be {{name, value, targets}}')
            continue
        if not isinstance(m.get('name'), str) or not m['name'].strip() or m['name'] in names:
            out.append(f'{w}.name must be a unique, non-empty string')
        names.add(m.get('name'))
        if not (_num(m.get('value')) and 0.0 <= m['value'] <= 1.0):
            out.append(f'{w}.value must be from 0 to 1')
        ts = m.get('targets')
        if not isinstance(ts, list) or len(ts) > MAX_MACRO_TARGETS:
            out.append(f'{w}.targets must be a list of at most {MAX_MACRO_TARGETS} {{path, min, max}}')
            continue
        for j, t in enumerate(ts):
            tw = f'{w}.targets[{j}]'
            if not isinstance(t, dict) or set(t) - {'path', 'min', 'max'} or not isinstance(t.get('path'), str):
                out.append(f'{tw} must be {{path, min, max}}')
                continue
            if not (_num(t.get('min')) and _num(t.get('max'))):
                out.append(f'{tw}: min and max must be numbers')
            parts = t['path'].split('.')
            if parts[0] in ('macros', 'name', 'engine', 'kind') or len(parts) < 1:
                out.append(f'{tw}.path "{t["path"]}" cannot be set by a macro')
                continue
            try:
                _walk(copy.deepcopy(p), parts[:-1], create=True)
            except (KeyError, ValueError, TypeError):
                out.append(f'{tw}.path "{t["path"]}" names nothing in this preset')
    return out


def resolve_macros(p):
    """The preset with every macro's targets set from its value (a copy; the macros block is kept)."""
    ms = p.get('macros')
    if not ms or not isinstance(ms, list):
        return p
    p = copy.deepcopy(p)
    for m in ms:
        if not isinstance(m, dict) or not _num(m.get('value')):
            continue
        x = float(np.clip(m['value'], 0.0, 1.0))
        for t in m.get('targets') or []:
            try:
                parts = t['path'].split('.')
                parent = _walk(p, parts[:-1], create=True)
                val = float(t['min']) + (float(t['max']) - float(t['min'])) * x
                if isinstance(parent, list):
                    parent[int(parts[-1])] = val
                else:
                    parent[parts[-1]] = val
            except (KeyError, ValueError, TypeError, IndexError):
                continue                       # macro_problems reports it; a render never guesses
    return p


# ------------------------------------------------------------------------------------------------ signals
def zone_gain(v, midi, vel):
    """How much of this voice a note gets from its key and velocity zones (1 inside, an equal-power fade at the edges)."""
    g = 1.0
    for key, fade_key, x in (('keys', 'key_fade', float(midi)), ('vels', 'vel_fade', float(vel))):
        z = v.get(key)
        if not z:
            continue
        lo, hi = float(z[0]), float(z[1])
        fade = float(v.get(fade_key, 0) or 0)
        d = lo - x if x < lo else (x - hi if x > hi else 0.0)
        if d <= 0:
            continue
        if fade <= 0 or d >= fade:
            return 0.0
        g *= math.cos(0.5 * math.pi * d / fade)
    return g


def _seg(x0, x1, u, a):
    u = np.clip(u, 0.0, 1.0)
    if a < 1e-3:
        return x0 + (x1 - x0) * u
    return x0 + (x1 - x0) * (1.0 - np.exp(-a * u)) / (1.0 - math.exp(-a))


def env_array(e, n, gate_s, sr):
    """A DAHDSR envelope over n samples, released at gate_s (the level at release falls to 0 over `release`)."""
    get = lambda k: float(e.get(k, ENV[k][0]))
    d, a, h, dc, s, r = (get(k) for k in ('delay', 'attack', 'hold', 'decay', 'sustain', 'release'))
    curve = get('curve') * 8.0

    def held(t):
        t = np.asarray(t, dtype=np.float64) - d
        y = np.full(t.shape, s)
        y = np.where(t < a + h + dc, _seg(1.0, s, (t - a - h) / max(dc, 1e-9), curve), y)
        y = np.where(t < a + h, 1.0, y)
        y = np.where(t < a, _seg(0.0, 1.0, t / max(a, 1e-9), curve) if a > 0 else 1.0, y)
        return np.where(t < 0, 0.0, y)

    t = np.arange(n) / float(sr)
    y = held(t)
    lg = float(held(np.array([gate_s]))[0])
    after = t >= gate_s
    if np.any(after):
        y[after] = _seg(lg, 0.0, (t[after] - gate_s) / max(r, 1e-9), curve) if r > 0 else 0.0
    return y


def lfo_array(lf, n, sr, rng):
    shape = lf.get('shape', 'sine')
    hz = float(lf.get('hz', LFO['hz'][0]))
    delay, fade = float(lf.get('delay_s', 0.0)), float(lf.get('fade_s', 0.0))
    ph0 = float(lf['phase']) if lf.get('phase') is not None else float(rng.uniform(0.0, 1.0))
    t = np.arange(n) / float(sr)
    ph = ph0 + hz * np.maximum(t - delay, 0.0)
    fr = ph % 1.0
    if shape == 'sine':
        w = np.sin(2.0 * np.pi * ph)
    elif shape == 'triangle':
        w = 1.0 - 4.0 * np.abs(fr - 0.5)
    elif shape == 'saw':
        w = 2.0 * fr - 1.0
    elif shape == 'square':
        w = np.where(fr < 0.5, 1.0, -1.0)
    else:                                            # sample and hold: a new random value every cycle
        cyc = np.floor(ph).astype(np.int64)
        vals = rng.uniform(-1.0, 1.0, int(cyc.max() - cyc.min()) + 2)
        w = vals[cyc - cyc.min()]
    depth = np.clip((t - delay) / fade, 0.0, 1.0) if fade > 0 else (t >= delay).astype(np.float64)
    return w * depth


def _svf_python(x, fc, k, mode, stages, k_first, sr):
    y = np.array(x, dtype=np.float64)
    n = len(y)
    g_all = np.tan(np.pi * np.clip(fc, 10.0, 0.49 * sr) / sr)
    for s in range(max(1, stages)):
        last = s == max(1, stages) - 1
        ic1 = ic2 = 0.0
        for i in range(n):
            g = g_all[i]
            kk = k[i] if last else k_first
            a1 = 1.0 / (1.0 + g * (g + kk))
            a2 = g * a1
            a3 = g * a2
            v0 = y[i]
            v3 = v0 - ic2
            v1 = a1 * ic1 + a2 * v3
            v2 = ic2 + a2 * ic1 + a3 * v3
            ic1 = 2.0 * v1 - ic1
            ic2 = 2.0 * v2 - ic2
            y[i] = v2 if mode == 0 else (v0 - kk * v1 - v2 if mode == 1 else (v1 * kk if mode == 2 else v0 - kk * v1))
    return y


try:
    import musicgen_dsp_rs as _rs
    _RS_SVF = getattr(_rs, 'svf_mod_f64', None)
except ImportError:
    _RS_SVF = None


def svf(x, fc, res, ftype='lp', slope=12, sr=44100):
    """The modulated state-variable filter: x, per-sample cutoff (Hz) and resonance (0..1)."""
    x = np.ascontiguousarray(x, dtype=np.float64)
    n = len(x)
    fc = np.ascontiguousarray(np.broadcast_to(np.asarray(fc, dtype=np.float64), (n,)))
    res = np.clip(np.broadcast_to(np.asarray(res, dtype=np.float64), (n,)), 0.0, 1.0)
    stages = 2 if int(slope) == 24 else 1
    k_base = 0.7654 if stages == 2 else 1.4142                  # Butterworth Q at zero resonance
    k = np.ascontiguousarray(k_base * (1.0 - res) + 0.02 * res)
    mode = FILTER_TYPES.index(ftype)
    if _RS_SVF is not None and n:
        return np.asarray(_RS_SVF(x, fc, k, mode, stages, 1.8478, float(sr)))
    return _svf_python(x, fc, k, mode, stages, 1.8478, float(sr))


def _varispeed(y, cents):
    """y read at a rate of 2^(cents/1200) per sample (a sampler's pitch modulation: every partial moves together)."""
    rate = 2.0 ** (np.asarray(cents, dtype=np.float64) / 1200.0)
    pos = np.concatenate([[0.0], np.cumsum(rate[:-1])])
    return np.interp(pos, np.arange(len(y)), y, right=0.0)


def _short_technique(y, articulation, sr, rng):
    """One note's short technique: staccato/tremolo/flautando/pizz/marcato.

    `articulation` is the note's `art` (or an explicit `technique` override).
    None and the long names ('legato', 'tenuto', 'sostenuto') are no-ops so
    existing presets render identically.
    """
    a = str(articulation or '').lower().strip()
    if not a or a in ('legato', 'tenuto', 'sostenuto', 'detached'):
        return y
    n = len(y)
    if n < 16:
        return y
    if a == 'staccato':
        # Attack the note, then stop it in the first half.
        keep = max(1, int(n * rng.uniform(0.25, 0.4)))
        out = np.array(y, dtype=float)
        out[keep:] *= np.linspace(1.0, 0.0, n - keep) ** 2
        return out
    if a == 'spiccato':
        # Repeated short bows: 8-14 Hz tremolo gated by the count.
        rate = rng.uniform(8.0, 14.0)
        t = np.arange(n) / float(sr)
        gate = 0.5 + 0.5 * np.sign(np.sin(2.0 * np.pi * rate * t))
        return np.asarray(y, dtype=float) * (0.6 + 0.4 * gate)
    if a == 'tremolo':
        rate = rng.uniform(10.0, 18.0)
        t = np.arange(n) / float(sr)
        trem = 0.7 + 0.3 * np.sin(2.0 * np.pi * rate * t)
        return np.asarray(y, dtype=float) * trem
    if a == 'flautando':
        # Bow over the fingerboard: softer, rounder.
        from scipy.signal import butter, sosfilt
        sos = butter(2, 4200.0, btype='low', fs=sr, output='sos')
        return sosfilt(sos, np.asarray(y, dtype=float)) * 0.9
    if a == 'sul_pont':
        # Bow at the bridge: bright, glassy.
        from scipy.signal import butter, sosfilt
        sos = butter(2, 6000.0, btype='high', fs=sr, output='sos')
        return sosfilt(sos, np.asarray(y, dtype=float)) * 0.85
    if a == 'pizzicato':
        # Pluck: fast decay, muted tone.
        keep = max(1, int(n * 0.12))
        out = np.array(y, dtype=float)
        decay = np.exp(-np.arange(n - keep) / max(1.0, n * 0.35))
        out[keep:] *= decay
        return out * 1.1
    if a == 'marcato':
        # Accented attack with a long sustain.
        out = np.array(y, dtype=float)
        k = max(1, int(n * 0.15))
        out[:k] *= np.linspace(1.4, 1.0, k)
        return out
    return y


def apply(y, v, midi, vel, gate_s, sr, seed, index, take=0):
    """The playable layer of one voice over its rendered audio `y` (mono). Returns mono, or (n, 2) when it pans."""
    n = len(y)
    if not n:
        return y
    rng = np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, int(index), 41, int(take)]))
    vnorm = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    src = {'velocity': vnorm, 'key': (float(midi) - 60.0) / 67.0, 'random': float(rng.uniform(-1.0, 1.0))}
    for i, lf in enumerate(v.get('lfos') or []):
        src[f'lfo{i + 1}'] = lfo_array(lf, n, sr, rng)
    amp = env_array(v['amp'], n, gate_s, sr) if isinstance(v.get('amp'), dict) else None
    if amp is not None:
        src['amp_env'] = amp
    f = v.get('filter') if isinstance(v.get('filter'), dict) else None
    fenv = env_array(f['env'], n, gate_s, sr) if f and isinstance(f.get('env'), dict) else None
    if fenv is not None:
        src['filter_env'] = fenv
    acc = {t: 0.0 for t in MOD_TARGETS}
    for m in v.get('mods') or []:
        s = src.get(m['source'])
        if s is not None:
            acc[m['target']] = acc[m['target']] + float(m['amount']) * s
    y = np.asarray(y, dtype=np.float64)
    if np.any(acc['pitch']):
        y = _varispeed(y, np.broadcast_to(acc['pitch'], (n,)))
    if f:
        oct_ = (float(f.get('key_track', 0.0)) * (float(midi) - 60.0) / 12.0 + float(f.get('vel_track', 0.0)) * vnorm
                + acc['cutoff'])
        if fenv is not None:
            oct_ = oct_ + float(f.get('env_amount', 0.0)) * fenv
        fc = float(f.get('cutoff_hz', FILTER['cutoff_hz'][0])) * 2.0 ** np.broadcast_to(oct_, (n,))
        res = float(f.get('resonance', FILTER['resonance'][0])) + np.broadcast_to(acc['resonance'], (n,))
        y = svf(y, fc, res, f.get('type', 'lp'), f.get('slope', 12), sr)
    gain = amp if amp is not None else 1.0
    if np.any(acc['gain']):
        gain = gain * 10.0 ** (np.broadcast_to(acc['gain'], (n,)) / 20.0)
    y = y * gain
    pan = float(v.get('pan', 0.0)) + acc['pan']
    if np.any(pan):
        th = (np.clip(np.broadcast_to(pan, (n,)), -1.0, 1.0) + 1.0) * math.pi / 4.0
        return np.stack([y * np.cos(th), y * np.sin(th)], 1) * math.sqrt(2.0)
    return y

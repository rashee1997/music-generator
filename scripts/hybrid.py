"""hybrid.py - an instrument made of layers: modelled voices, SoundFont programs and SFZ library patches heard as one.

A SoundFont program is dry, one layer per key, and the same note every time. A modelled instrument has velocity, takes and a placed room but
no recorded body. A recorded SFZ library (VSCO 2 CE and the like) has velocity layers and a real room but no modelled physics. A hybrid plays
the SAME written part through two or more of those back-ends and sums them into ONE stem, so the mix, the gate and the score see one instrument.
It is the way to build an instrument that does not exist: the attack of a physical model on the body of a sampled one, a bowed glass over a
cello, a struck string with a choir breathing under it - or, just as often, the smooth sustain a model gives a recorded library whose
velocity layers are blunt (see references/instruments-and-vocals/scoring-with-vsco.md, "when to hybridise").

    track:   {"name": "lead", "instrument": "hybrid:glass_cello", "role": "melody", "notes": [...]}
    preset:  references/data/presets/hybrids/glass_cello.json  (or <project>/presets/hybrids/)

    {"name": "glass_cello", "character": "...", "invention": true, "sustain": true, "range": [36, 84],
     "layers": [{"name": "glass", "source": "model", "instrument": "glass_harmonica", "gain_db": -3.0, "why": "..."},
                {"name": "body",  "source": "sf2",   "instrument": "cello", "gain_db": -6.0, "hpf_hz": 120, "transpose": 0, "why": "..."}],
     "sources": ["the physics each model layer rests on"]}

A layer is `source: "model"` (`instrument` is an `instrument/2` or `modal/1` preset: `synth:<instrument>`), `source: "sf2"` (`instrument` is
a General MIDI name, played by the bank) or `source: "sfz"` (a recorded library patch: `library` names an `sfzlib` preset and `instrument`
names one of its instruments - its articulations map supplies the patch per note `art`, so the library picks sustain, staccato and so on - or
`patch` names one patch directly). Per layer: `gain_db`, `pan` (-1..1, constant power), `mute`, `transpose` (semitones), `delay_ms` (a sampled body that speaks a little late),
`hpf_hz` / `lpf_hz` (the band a layer is allowed), `velocity_scale`, `pitch_range` [low, high] (the notes this layer plays), and a `why`.
Zones: `vel_range` / `vel_xfade` [low, high] velocities (a soft layer under a hard one), `expr_range` [low, high] 0..127 with `expr_fade`
(the layer fades in and out, equal-power, as the part's expression curve moves while a note is held). `env_mode` "attack" (heard for
`attack_ms` after the onset) or "sustain" (fades in over `sustain_delay_ms`). Preset level: `polarity_align` (default true) and
`phase_align` (blend periodic cycles of the layers in phase, for swells) choose how the layers are summed.
A hybrid must hold at least two layers of DIFFERENT kinds (model, sf2, sfz), or it is not a hybrid; an unknown key or a value out of range
is an error. Preset-level `macros` (instrument_engine/shaping.py) are named 0..1 knobs that set layer values such as
"layers.body.gain_db" before the preset is read. Every layer plays the same humanized performance (the same seed), so the layers move together like one player.
"""
import numpy as np

import presets

KIND = 'hybrids'
PREFIX = 'hybrid:'
SOURCES = ('model', 'sf2', 'sfz')
LAYER_KEYS = {'name', 'source', 'instrument', 'library', 'patch', 'gain_db', 'transpose', 'delay_ms', 'hpf_hz', 'lpf_hz', 'velocity_scale', 'pitch_range', 'vel_range', 'vel_xfade', 'expr_range', 'expr_fade', 'env_mode', 'attack_ms', 'sustain_delay_ms', 'polarity_align', 'why', 'pan', 'mute'}
TOP_KEYS = {'name', 'type', 'character', 'invention', 'sustain', 'range', 'layers', 'sources', 'notes', 'spatial', 'role', 'family', 'humanize',
            'inst_eq', 'expression', 'vibrato', 'articulation', 'performance', 'fx', 'polarity_align', 'phase_align', 'macros', '_source'}
RANGES = {'gain_db': (-40.0, 12.0), 'transpose': (-36, 36), 'delay_ms': (0.0, 250.0), 'hpf_hz': (20.0, 8000.0), 'lpf_hz': (200.0, 20000.0),
          'velocity_scale': (0.1, 2.0), 'attack_ms': (1.0, 2000.0), 'sustain_delay_ms': (0.0, 1000.0), 'pan': (-1.0, 1.0),
          'expr_fade': (0.0, 127.0)}
ENV_MODES = ('full', 'attack', 'sustain')
# what each layer number means, for the designer page (label, unit, help); the ranges are RANGES above
LAYER_HELP = {
    'gain_db': ('Level', 'dB', 'Level of this layer in the sum'),
    'pan': ('Pan', '', 'Balance of this layer: -1 left, +1 right'),
    'transpose': ('Transpose', 'st', 'Semitones this layer plays away from the written note'),
    'delay_ms': ('Delay', 'ms', 'How late this layer speaks (a sampled body behind a modelled attack)'),
    'hpf_hz': ('High-pass', 'Hz', 'Removes everything below: the band this layer is allowed'),
    'lpf_hz': ('Low-pass', 'Hz', 'Removes everything above: the band this layer is allowed'),
    'velocity_scale': ('Vel scale', '×', 'Multiplies every velocity this layer receives'),
    'attack_ms': ('Attack window', 'ms', 'Env mode "attack": how long this layer is heard after the onset'),
    'sustain_delay_ms': ('Sustain fade', 'ms', 'Env mode "sustain": how long this layer takes to fade in after the onset'),
    'expr_fade': ('Expr fade', 'expr', 'Expression steps over which this layer fades in outside its expression zone (a crossfade while notes are held)'),
}
MAX_LAYERS = 4                    # the designer's first page; more layers are allowed (each one is another model render)


def is_hybrid(raw):
    return str(raw or '').lower().startswith(PREFIX)


def name_of(raw):
    return str(raw).split(':', 1)[1].strip()


def preset(raw):
    """The hybrid preset for `hybrid:<name>` (or a bare name). An unknown one is an error that lists the known ones."""
    name = name_of(raw) if is_hybrid(raw) else str(raw)
    p = presets.exact(KIND, name)
    if p is None:
        raise ValueError(f'unknown hybrid "{name}"; known: {", ".join(sorted(presets.load(KIND))) or "none"}')
    if p.get('macros'):                              # named knobs set their targets before anything reads the preset
        from instrument_engine import shaping
        p = shaping.resolve_macros(p)
    return p


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)


def problems(p):
    """Every reason a hybrid preset cannot be played (empty = good)."""
    import instrument_synth as isyn
    import soundbank as sb
    out = []
    if not isinstance(p, dict):
        return ['a hybrid preset must be an object']
    if p.get('macros') is not None:
        from instrument_engine import shaping
        out += shaping.macro_problems(p)
        if out:
            return out
        p = shaping.resolve_macros(p)
    out += [f'unknown key "{k}" (known: {", ".join(sorted(TOP_KEYS))})' for k in p if k not in TOP_KEYS]
    # "type" is the label a setup's inline instrument carries ("hybrid" here)
    if 'type' in p and p['type'] != 'hybrid':
        out.append(f'type says {p["type"]!r} but this is a hybrid preset (it has layers): set "type": "hybrid" or leave it out')
    if p.get('fx'):
        import fx_engine
        out += [f'fx: {w}' for w in fx_engine.problems(p['fx'])]
    for k in ('character', 'layers', 'sources'):
        if k not in p:
            out.append(f'missing "{k}"')
    layers = p.get('layers')
    if not isinstance(layers, list) or len(layers) < 2:
        return out + ['layers must be a list of 2 or more layers']
    if not isinstance(p.get('sources'), list) or not p.get('sources') or not all(isinstance(s, str) and s.strip() for s in p['sources']):
        out.append('sources must name the physics each model layer rests on (a hybrid with no source is a guess)')
    if p.get('invention') not in (True, False, None):
        out.append('invention must be true or false')
    rng = p.get('range')
    if rng is not None and not (isinstance(rng, list) and len(rng) == 2 and all(_num(x) for x in rng) and 0 <= rng[0] < rng[1] <= 127):
        out.append('range must be [low, high] MIDI notes')
    names, kinds = set(), set()
    for i, ly in enumerate(layers):
        w = f'layers[{i}]'
        if not isinstance(ly, dict):
            out.append(f'{w} must be an object')
            continue
        out += [f'{w}: unknown key "{k}" (known: {", ".join(sorted(LAYER_KEYS))})' for k in ly if k not in LAYER_KEYS]
        if not isinstance(ly.get('name'), str) or not ly.get('name') or ly['name'] in names:
            out.append(f'{w}.name must be a unique, non-empty string')
        names.add(ly.get('name'))
        src = ly.get('source')
        kinds.add(src)
        if src not in SOURCES:
            out.append(f'{w}.source must be one of {", ".join(SOURCES)}')
        inst = ly.get('instrument')
        if src == 'sfz':
            out += _sfz_problems(w, ly, inst)
        elif not isinstance(inst, str) or not inst:
            out.append(f'{w}.instrument must name a preset or a General MIDI instrument')
        elif src == 'model':
            try:
                bad = isyn.validate(isyn.preset('synth:' + inst))
                out += [f'{w}: model "{inst}": {b}' for b in bad]
            except ValueError as exc:
                out.append(f'{w}: {exc}')
        elif src == 'sf2':
            key = inst.lower().replace(' ', '_').replace('-', '_')
            if key not in sb.GM:
                out.append(f'{w}: "{inst}" is not a General MIDI instrument of the bank (soundbank.GM)')
        for k, (lo, hi) in RANGES.items():
            if k in ly and (not _num(ly[k]) or not lo <= ly[k] <= hi):
                out.append(f'{w}.{k}={ly[k]!r}: needs a number from {lo} to {hi}')
        pr = ly.get('pitch_range')
        if pr is not None and not (isinstance(pr, list) and len(pr) == 2 and all(_num(x) for x in pr) and 0 <= pr[0] < pr[1] <= 127):
            out.append(f'{w}.pitch_range must be [low, high] MIDI notes')
        er = ly.get('expr_range')
        if er is not None and not (isinstance(er, list) and len(er) == 2 and all(_num(x) for x in er) and 0 <= er[0] <= er[1] <= 127):
            out.append(f'{w}.expr_range must be [low, high] expression values 0..127')
        for vrk in ('vel_range', 'vel_xfade'):
            vr = ly.get(vrk)
            if vr is not None and not (isinstance(vr, list) and len(vr) == 2 and all(_num(x) for x in vr) and 0 <= vr[0] <= vr[1] <= 127):
                out.append(f'{w}.{vrk} must be [low, high] velocities 0..127')
        if 'mute' in ly and not isinstance(ly['mute'], bool):
            out.append(f'{w}.mute must be true or false')
        if ly.get('env_mode') is not None and ly['env_mode'] not in ENV_MODES:
            out.append(f'{w}.env_mode must be one of {", ".join(ENV_MODES)}')
        if _num(ly.get('hpf_hz')) and _num(ly.get('lpf_hz')) and ly['hpf_hz'] >= ly['lpf_hz']:
            out.append(f'{w}: hpf_hz must be below lpf_hz')
        if not isinstance(ly.get('why'), str) or len(ly.get('why', '').strip()) < 12:
            out.append(f'{w}.why must say what this layer contributes')
    if len(kinds) < 2:
        out.append(f'a hybrid needs at least two layers of different kinds (got only {", ".join(sorted(k for k in kinds if k in SOURCES)) or "none"}); '
                   f'use one kind alone as a track')
    return out


def _sfz_problems(w, ly, inst):
    """What is wrong with an `sfz` hybrid layer: the library, the instrument in it, or the patch reference."""
    import sfz_libs
    out = []
    lib = ly.get('library')
    if not isinstance(lib, str) or not lib:
        return [f'{w}: an sfz layer needs a "library" (an sfzlib preset name, e.g. "vsco2_ce")']
    entry = sfz_libs.registry().get(lib.lower())
    if not entry:
        known = ', '.join(sorted(sfz_libs.registry())) or 'none'
        return [f'{w}: unknown sfz library "{lib}" (known: {known})']
    if entry.get('type') != 'library':
        out.append(f'{w}: sfz library "{lib}" has type "{entry.get("type")}", not "library"')
    if ly.get('patch') is not None and not isinstance(ly['patch'], str):
        out.append(f'{w}.patch must be a string (a patch path inside the library)')
    if not ly.get('instrument') and not ly.get('patch'):
        out.append(f'{w}: an sfz layer needs an "instrument" (one of the library\'s instruments) or a "patch"')
    if ly.get('instrument'):
        instruments = entry.get('instruments') or {}
        if inst not in instruments:
            out.append(f'{w}: library "{lib}" has no instrument "{inst}" (known: {", ".join(sorted(instruments))})')
        elif not instruments[inst].get('articulations'):
            out.append(f'{w}: library "{lib}" instrument "{inst}" names no articulations')
    return out


def sfz_blocks(p):
    """The sfz blocks of a hybrid preset's sfz layers, for the gate, the cache and the part profile."""
    return [layer_block(ly) for ly in (p.get('layers') or []) if isinstance(ly, dict) and ly.get('source') == 'sfz']


def layer_block(ly):
    """The sfz block one sfz layer plays through: `{library, instrument}` (the library's articulations map picks the
    patch per note), or `{library, patch}` for one patch directly."""
    blk = {'library': ly.get('library')}
    if ly.get('instrument'):
        blk['instrument'] = ly['instrument']
    if ly.get('patch'):
        blk['patch'] = ly['patch']
    return blk


def layer_track(tr, ly):
    """The ordinary track one layer plays: the hybrid track's notes (transposed, scaled, range-limited) on the layer's instrument."""
    import cli_util
    notes = []
    for n in ([] if ly.get('mute') else tr.get('notes', [])):     # a muted layer plays nothing (kept in the preset)
        n = dict(n)
        try:
            p = cli_util.midi_int(n['p'])
        except (KeyError, TypeError, ValueError):
            notes.append(n)                          # a key that has no pitch (a drum key) passes through unchanged
            continue
        pr = ly.get('pitch_range')
        if pr and not pr[0] <= p <= pr[1]:
            continue
        raw_v = float(n.get('v', 80))
        v127 = raw_v * 127.0 if raw_v <= 1.0 else raw_v
        vr = ly.get('vel_range')
        if vr and not vr[0] <= v127 <= vr[1]:
            continue
        n['p'] = p + int(ly.get('transpose', 0))
        v_scale = float(ly.get('velocity_scale') or 1.0)
        vx = ly.get('vel_xfade')
        if vx and vx[1] > vx[0]:
            t_xf = np.clip((v127 - float(vx[0])) / (float(vx[1]) - float(vx[0])), 0.0, 1.0)
            v_scale *= float(np.sin(0.5 * np.pi * t_xf))
        if 'v' in n and v_scale != 1.0:
            n['v'] = raw_v * v_scale if raw_v <= 1.0 else int(np.clip(round(raw_v * v_scale), 1, 127))
        notes.append(n)
    sub = {k: v for k, v in tr.items() if k not in ('notes', 'instrument', 'sfz', 'register', 'velocity_timbre', 'timbre_dynamics', 'transient_variety')}
    if ly['source'] == 'sfz':
        # an ordinary sfz track: the layer's block routes it through the SFZ back-end (render_natural._render_track),
        # and the library's articulations map picks the patch per note `art`, exactly as a plain sfz track does
        sub.update(notes=notes, instrument=ly.get('instrument') or 'piano', sfz=layer_block(ly),
                   name=f'{tr.get("name", "hybrid")}.{ly["name"]}')
        return sub
    sub.update(notes=notes, instrument=('synth:' + ly['instrument']) if ly['source'] == 'model' else ly['instrument'],
               name=f'{tr.get("name", "hybrid")}.{ly["name"]}')
    return sub


def expr_gain(ly, x127):
    """How much of this layer plays at each expression value 0-127 (None when the layer has no expression zone):
    1 inside `expr_range`, an equal-power fade over `expr_fade` steps outside it, as a model voice's `exprs`."""
    er = ly.get('expr_range')
    if not er:
        return None
    from instrument_engine import shaping
    return shaping.expr_curve_gain(float(er[0]), float(er[1]), float(ly.get('expr_fade', 0) or 0), x127)


def treat(y, ly, sr):
    """A layer's own gain, band limits, envelope role (attack/sustain), and sub-sample delay."""
    import dsp
    y = np.asarray(y, dtype=np.float32)
    if ly.get('hpf_hz'):
        y = dsp.slope_filter(y, sr=sr, f=float(ly['hpf_hz']), kind='hp', order=2)
    if ly.get('lpf_hz'):
        y = dsp.slope_filter(y, sr=sr, f=float(ly['lpf_hz']), kind='lp', order=2)
    env_mode = ly.get('env_mode') or 'full'
    if env_mode == 'attack' and len(y) > 0:
        att_n = max(1, int(round(float(ly.get('attack_ms', 120.0)) * sr / 1000.0)))
        if att_n < len(y):
            env = np.zeros(len(y), dtype=np.float32)
            env[:att_n] = np.cos(0.5 * np.pi * np.linspace(0.0, 1.0, att_n, dtype=np.float32))
            y = y * env[:, None]
    elif env_mode == 'sustain' and len(y) > 0:
        del_n = max(1, int(round(float(ly.get('sustain_delay_ms', 60.0)) * sr / 1000.0)))
        if del_n < len(y):
            env = np.ones(len(y), dtype=np.float32)
            env[:del_n] = np.sin(0.5 * np.pi * np.linspace(0.0, 1.0, del_n, dtype=np.float32))
            y = y * env[:, None]
    y = y * np.float32(10.0 ** (float(ly.get('gain_db', 0.0)) / 20.0))
    if ly.get('pan') and y.ndim == 2 and y.shape[1] == 2:
        th = (float(np.clip(ly['pan'], -1.0, 1.0)) + 1.0) * np.pi / 4.0       # constant-power balance, unity at centre
        y = y * np.array([np.cos(th), np.sin(th)], dtype=np.float32) * np.float32(np.sqrt(2.0))
    delay_ms = float(ly.get('delay_ms', 0.0))
    if delay_ms > 0.0:
        d_samp = delay_ms * sr / 1000.0
        d_int = int(np.floor(d_samp))
        d_frac = d_samp - d_int
        y = np.pad(y, ((d_int, 0), (0, 0))) if d_int > 0 else y
        if d_frac > 1e-4 and len(y) > 4:
            try:
                from spatial_hrtf import _rust_ops
                from spatial_hrtf.process import lagrange_delay
                N_del = max(1, int(np.ceil(d_frac)) + 2)
                d_arr = np.full(len(y), float(d_frac), dtype=np.float64) if _rust_ops.have('lagrange4') else None
                for ch in range(y.shape[1]):
                    if d_arr is not None:
                        got = _rust_ops.lagrange4(np.ascontiguousarray(y[:, ch], dtype=np.float64), d_arr)
                        if got is not None:
                            y[:, ch] = np.asarray(got, dtype=np.float32)
                            continue
                    y[:, ch] = np.asarray(lagrange_delay(y[:, ch], N=N_del, delay=d_frac), dtype=np.float32)
            except Exception:
                pass
    return y


def mix(parts, polarity_align=True, phase_align=False, f0_hz=220.0, sr=44100):
    """Sum stems of different lengths, optionally phase-aligning periodic cycles or flipping polarity."""
    if not parts:
        return np.zeros((0, 2), np.float32)
    n = max(len(p) for p in parts)
    if len(parts) == 1:
        out = np.zeros((n, 2), np.float32)
        out[:len(parts[0])] += parts[0]
        return out
    if phase_align:
        try:
            import musicgen_dsp_rs as _rs
            if hasattr(_rs, 'phase_align_blend_f32'):
                padded = []
                for p in parts:
                    buf = np.zeros((n, 2), dtype=np.float32)
                    buf[:len(p)] = p
                    padded.append(np.ascontiguousarray(buf))
                w = np.full((len(padded), n), 1.0 / len(padded), dtype=np.float64)
                return _rs.phase_align_blend_f32(padded, w, float(f0_hz), float(sr), True, True)
        except Exception:
            pass
    out = np.zeros((n, 2), np.float32)
    out[:len(parts[0])] += parts[0]
    from scipy import signal
    sos = signal.butter(2, 400.0 / 22050.0, 'low', output='sos') if polarity_align else None
    for p in parts[1:]:
        m = len(p)
        if m == 0:
            continue
        add = p
        if polarity_align and sos is not None and m > 64:
            ref_lp = signal.sosfilt(sos, out[:m].mean(axis=1))
            cur_lp = signal.sosfilt(sos, p.mean(axis=1))
            if float(np.dot(ref_lp, cur_lp)) < 0.0:
                add = -p
        out[:m] += add
    return out

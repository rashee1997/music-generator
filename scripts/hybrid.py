"""hybrid.py - an instrument made of layers: modelled voices, SoundFont programs and SFZ library patches heard as one.

A SoundFont program is dry, one layer per key, and the same note every time. An SFZ library patch (Sonatina SSO, played by sfizz) is a
recording: real bow noise, real velocity layers, a room already on it, but a fixed palette and no model of the player. A modelled instrument has
velocity, takes and a placed room but no recorded body. A hybrid plays the SAME written part through two or more of them and sums them into
ONE stem, so the mix, the gate and the score see one instrument. It is the way to build an instrument that does not exist, and the way to
give a recorded orchestra a body it lacks: the attack of a physical model on the body of a sampled one, a bowed glass over a cello, a struck
string with a choir breathing under it, a recorded horn section with a brass SoundFont's bite on its front edge.

    track:   {"name": "lead", "instrument": "hybrid:glass_cello", "role": "melody", "notes": [...]}
    preset:  references/data/presets/hybrids/glass_cello.json  (or <project>/presets/hybrids/)

    {"name": "glass_cello", "character": "...", "invention": true, "sustain": true, "range": [36, 84],
     "layers": [{"name": "glass", "source": "model", "instrument": "glass_harmonica", "gain_db": -3.0, "job": "attack", "why": "..."},
                {"name": "body",  "source": "sf2",   "instrument": "cello", "gain_db": -6.0, "hpf_hz": 120, "transpose": 0, "why": "..."},
                {"name": "bow",   "source": "sfz",   "library": "sso", "patch": "Strings - Notation/Celli Sustain", "gain_db": -4.0,
                 "sfz": {"cc": "expression"}, "fallback": "cello", "job": "body", "why": "..."}],
     "sources": ["the physics each model layer rests on, and the library and licence each sfz layer plays"]}

A layer is `source: "model"` (`instrument` is an `instrument/2` or `modal/1` preset: `synth:<instrument>`), `source: "sf2"` (`instrument` is a
General MIDI name, played by the bank) or `source: "sfz"` (`library` + `patch` name an installed SFZ library, e.g. `sso`; the optional `sfz`
object is the usual sfz block - `cc`, `keyswitches`, `note_dyn`, `trim_db`, `backend`, `alternatives`; `fallback` is a General MIDI name that
plays instead, reported and never silent, when the library is not installed). Per layer: `gain_db`, `transpose` (semitones), `delay_ms` (a
sampled body that speaks a little late), `hpf_hz` / `lpf_hz` (the band a layer is allowed), `velocity_scale`, `pitch_range` [low, high] (the
notes this layer plays), `gap_db` (the gap to the anchor layer this layer is meant to sit at, negative = quieter; `scripts/hybrid_balance.py` measures the layers and sets
`gain_db` so the real gap equals it), `job` (what the layer is for: attack, body, sustain, air, weight, shimmer, tail, colour, double, pulse) and a `why`.
A hybrid must hold at least two layers from at least two different sources (model, sf2, sfz), or it is not a hybrid. SSO + SF2 is a first-class
pair: the recording gives the body and the bow, the SoundFont gives what the recording lacks (a brighter edge, a steadier pad, a sub, an
instrument SSO does not have). An unknown key or a value out of range is an error.
Every layer plays the same humanized performance (the same seed), so the layers move together like one player.
"""
import numpy as np

import presets

KIND = 'hybrids'
PREFIX = 'hybrid:'
SOURCES = ('model', 'sf2', 'sfz')
JOBS = ('attack', 'body', 'sustain', 'air', 'weight', 'shimmer', 'tail', 'colour', 'double', 'pulse')
SFZ_BACKENDS = ('auto', 'sfizz', 'sfizz_render', 'libsfizz', 'builtin')
LAYER_KEYS = {'name', 'source', 'instrument', 'gain_db', 'transpose', 'delay_ms', 'hpf_hz', 'lpf_hz', 'velocity_scale', 'pitch_range', 'why',
              'library', 'patch', 'sfz', 'fallback', 'job', 'gap_db'}
TOP_KEYS = {'name', 'character', 'invention', 'sustain', 'range', 'layers', 'sources', 'notes', 'spatial', 'role', 'family', 'humanize',
            'inst_eq', 'expression', 'vibrato', 'articulation', 'performance', 'fx', 'balance', '_source'}
RANGES = {'gain_db': (-40.0, 12.0), 'transpose': (-36, 36), 'delay_ms': (0.0, 250.0), 'hpf_hz': (20.0, 8000.0), 'lpf_hz': (40.0, 20000.0),
          'velocity_scale': (0.1, 2.0), 'gap_db': (-40.0, 12.0)}
MAX_LAYERS = 4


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
    out += [f'unknown key "{k}" (known: {", ".join(sorted(TOP_KEYS))})' for k in p if k not in TOP_KEYS]
    if p.get('fx'):
        import fx_engine
        out += [f'fx: {w}' for w in fx_engine.problems(p['fx'])]
    for k in ('character', 'layers', 'sources'):
        if k not in p:
            out.append(f'missing "{k}"')
    layers = p.get('layers')
    if not isinstance(layers, list) or not 2 <= len(layers) <= MAX_LAYERS:
        return out + [f'layers must be a list of 2 to {MAX_LAYERS} layers']
    if not isinstance(p.get('sources'), list) or not p.get('sources') or not all(isinstance(s, str) and s.strip() for s in p['sources']):
        out.append('sources must name the physics each model layer rests on and the library and licence each sfz layer plays '
                   '(a hybrid with no source is a guess)')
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
            out += [f'{w}: {x}' for x in sfz_layer_problems(ly)]
            if inst is not None:
                out.append(f'{w}: an sfz layer names its patch with "library" and "patch", not "instrument"')
        elif src != 'sfz' and any(k in ly for k in ('library', 'patch', 'sfz', 'fallback')):
            out.append(f'{w}: "library", "patch", "sfz" and "fallback" belong to an sfz layer')
        if ly.get('job') is not None and ly.get('job') not in JOBS:
            out.append(f'{w}.job={ly.get("job")!r}: one of {", ".join(JOBS)}')
        if src == 'sfz':
            pass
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
        if src == 'model' and isinstance(pr, list) and len(pr) == 2 and all(_num(x) for x in pr) and isinstance(inst, str) and inst:
            # a model has no samples beyond its measured notes: the played notes (pitch_range) after `transpose` must fall inside the model's range
            try:
                lo_m, hi_m = (isyn.preset('synth:' + inst).get('range') or (None, None))
            except ValueError:
                lo_m = hi_m = None
            if lo_m is not None:
                tr = ly.get('transpose', 0) if _num(ly.get('transpose', 0)) else 0
                if pr[0] + tr < lo_m or pr[1] + tr > hi_m:
                    out.append(f'{w}: pitch_range {pr} with transpose {tr:g} plays {pr[0] + tr:g}..{pr[1] + tr:g}, outside the model "{inst}" range {lo_m:g}..{hi_m:g}: '
                               f'narrow pitch_range or the transpose (a model has no samples above or below its measured notes)')
        if _num(ly.get('hpf_hz')) and _num(ly.get('lpf_hz')) and ly['hpf_hz'] >= ly['lpf_hz']:
            out.append(f'{w}: hpf_hz must be below lpf_hz')
        if not isinstance(ly.get('why'), str) or len(ly.get('why', '').strip()) < 12:
            out.append(f'{w}.why must say what this layer contributes')
    if len(kinds & set(SOURCES)) < 2:
        out.append('a hybrid needs layers from at least two different sources (model, sf2, sfz): one source alone is not a hybrid')
    return out


def sfz_layer_problems(ly):
    """Why an `sfz` layer cannot be played (empty = good): a registered library, a patch, a valid block, a GM fallback.

    The patch itself is checked only when the library is installed on this host (a library is a download, not part of the repository):
    one that is missing is reported by the project gate with the command that installs it, or played by the layer's `fallback`."""
    import sfz_libs
    import soundbank as sb
    out = []
    lib, patch = ly.get('library'), ly.get('patch')
    if not isinstance(lib, str) or not lib.strip():
        return ['"library" must name an SFZ library (python scripts/sfz_catalog.py list)']
    if not isinstance(patch, str) or not patch.strip():
        out.append('"patch" must name a patch inside the library (python scripts/sfz_libs.py find <library> <words>)')
    try:
        sfz_libs.get_entry(lib, 'library')
    except (SystemExit, LookupError) as ex:
        return out + [f'library "{lib}" is not in the sfzlib registry ({ex})']
    blk = ly.get('sfz')
    if blk is not None:
        if not isinstance(blk, dict):
            out.append('"sfz" must be an object (the usual sfz block: cc, keyswitches, note_dyn, trim_db, backend, alternatives)')
        else:
            if any(k in blk for k in ('library', 'patch')):
                out.append('"sfz" must not repeat "library" or "patch": the layer names them')
            if blk.get('backend') is not None and str(blk['backend']).lower() not in SFZ_BACKENDS:
                out.append(f'sfz.backend={blk["backend"]!r}: one of {", ".join(SFZ_BACKENDS)}')
            if blk.get('fallback') not in (None, 'gm', False):
                out.append('sfz.fallback is set by the layer\'s "fallback" (a General MIDI name); leave it out of "sfz"')
    fb = ly.get('fallback')
    if fb is not None and (not isinstance(fb, str) or fb.lower().replace(' ', '_').replace('-', '_') not in sb.GM):
        out.append(f'fallback "{fb}" is not a General MIDI instrument of the bank (soundbank.GM)')
    if isinstance(patch, str) and patch.strip():
        try:
            sfz_libs.find_patch(lib, patch)
        except LookupError as ex:
            if 'is not installed' not in str(ex):             # installed, but this patch is not in it: a typo to fix now
                out.append(str(ex))
        except SystemExit:
            pass
    return out


def sfz_block(ly):
    """The sfz block a layer plays through: its own `sfz` settings, its library and patch, and its fallback as the renderer reads it."""
    blk = dict(ly.get('sfz') or {})
    blk.update(library=ly.get('library'), patch=ly.get('patch'))
    if ly.get('fallback'):
        blk['fallback'] = 'gm'
        blk['fallback_gm'] = ly['fallback']
    return blk


def combo(p):
    """The sources of a hybrid in a fixed order, e.g. 'sfz+sf2' or 'model+sf2+sfz': what the report says the instrument is made of."""
    got = {ly.get('source') for ly in (p or {}).get('layers', []) if isinstance(ly, dict)}
    return '+'.join(s for s in ('sfz', 'sf2', 'model') if s in got)


def sfz_layers(p):
    return [ly for ly in (p or {}).get('layers', []) if isinstance(ly, dict) and ly.get('source') == 'sfz']


def layer_track(tr, ly):
    """The ordinary track one layer plays: the hybrid track's notes (transposed, scaled, range-limited) on the layer's instrument."""
    import cli_util
    notes = []
    for n in tr.get('notes', []):
        n = dict(n)
        try:
            p = cli_util.midi_int(n['p'])
        except (KeyError, TypeError, ValueError):
            notes.append(n)                          # a key that has no pitch (a drum key) passes through unchanged
            continue
        pr = ly.get('pitch_range')
        if pr and not pr[0] <= p <= pr[1]:
            continue
        n['p'] = p + int(ly.get('transpose', 0))
        if 'v' in n and ly.get('velocity_scale') not in (None, 1.0):
            v = float(n['v'])
            n['v'] = v * float(ly['velocity_scale']) if v <= 1.0 else int(np.clip(round(v * float(ly['velocity_scale'])), 1, 127))
        notes.append(n)
    sub = {k: v for k, v in tr.items() if k not in ('notes', 'instrument', 'register', 'velocity_timbre', 'timbre_dynamics', 'transient_variety',
                                                      'sfz')}
    if ly['source'] == 'sfz':
        blk = sfz_block(ly)
        inst = f'sfz:{blk.pop("library")}/{blk.pop("patch")}'              # the renderer's shorthand; the rest of the block rides on the track
        sub['sfz'] = blk
    elif ly['source'] == 'model':
        inst = 'synth:' + ly['instrument']
    else:
        inst = ly['instrument']
    sub.update(notes=notes, instrument=inst, name=f'{tr.get("name", "hybrid")}.{ly["name"]}')
    return sub


def treat(y, ly, sr):
    """A layer's own gain, delay and band limits."""
    import dsp
    y = np.asarray(y, dtype=np.float32)
    if ly.get('hpf_hz'):
        y = dsp.slope_filter(y, sr=sr, f=float(ly['hpf_hz']), kind='hp', order=2)
    if ly.get('lpf_hz'):
        y = dsp.slope_filter(y, sr=sr, f=float(ly['lpf_hz']), kind='lp', order=2)
    y = y * np.float32(10.0 ** (float(ly.get('gain_db', 0.0)) / 20.0))
    d = int(round(float(ly.get('delay_ms', 0.0)) * sr / 1000.0))
    return np.pad(y, ((d, 0), (0, 0))) if d > 0 else y


def mix(parts):
    """Sum stems of different lengths."""
    n = max(len(p) for p in parts)
    out = np.zeros((n, 2), np.float32)
    for p in parts:
        out[:len(p)] += p
    return out

#!/usr/bin/env python3
"""instrument_synth.py - the public surface of the instrument engine.

An instrument is data. Nothing here is a catalogue of sounds, and no Python file names one: a preset declares an
exciter, a chain of resonators and the laws a player brings (velocity, vibrato), and the engine renders it. A
score plays one with `"instrument": "synth:<name>"`.

The engine itself lives in `scripts/instrument_engine/`, one module per concern:

    schema.py    what a preset may say, and every reason it is refused (bounds, unknown keys, Nyquist, sources)
    preset.py    lookup (project first, shipped second), the `registers` patch, whether a note holds
    excite.py    the exciter: impact | friction | periodic | noise | burst, velocity laws, the vibrato curve
    resonate.py  the resonator chain: modal banks (string/bar/membrane/tube/free ratios), formants, band-passes
    render.py    one note and one track stem, for both preset engines
    legacy.py    `modal/1`, frozen: the single-bank path the first two presets were rendered with
    sfz.py       a sampled snapshot for another renderer
    cli.py       list | check | note | export-sfz | laws

Two engines, one lookup:

    "engine": "modal/1"        one exciter, one mode bank, a fixed body, a noise bed. Frozen.
    "engine": "instrument/2"   any number of voices; each an exciter through a chain of resonators, with the
                               velocity laws and the vibrato a real player brings. The engine for new work.

An `instrument/2` preset (all lengths in seconds, pitches in Hz unless labelled):

    {"kind": "instrument", "name": "trumpet", "engine": "instrument/2",
     "range": [45, 82], "sustain": true,
     "velocity": {"level_exp": 1.35},
     "voices": [
       {"name": "lip",
        "excite": {"kind": "periodic", "f0": "note", "harmonics": 20, "noise_mix": 0.03, "attack": 0.03},
        "resonators": [{"kind": "modal", "law": "string", "n": 12, "t60": 0.45, "gain_exp": 0.6},
                       {"kind": "formant", "formants": [[1200, 300, 1.0], [2400, 600, 0.6]]}],
        "events": {"kind": "continuous"},
        "vibrato": {"hz": 5.2, "cents": 8, "delay_s": 0.35, "ease_s": 0.25},
        "velocity": {"brightness": 0.6}}],
     "sources": ["Moore, 'The Acoustics of Brass Musical Instruments', Acoustics Today (2018)"]}

`resonators` is a chain, in signal order: a violin is a string's modes into a body, a clarinet is a bore into a
bell, a marimba is a bar into a tuned tube. `f1: "note"` sits a bank on the written pitch; a number is a fixed
body resonance that does not transpose. `velocity.brightness` is why a loud brass note is brighter than a soft
one and not merely louder; `soft_gain_db` is why a bow's hair is audible at pianissimo.

`check` prints every number and every source and refuses a preset whose values are not cited; `laws` prints the
whole declarable space. File format for `modal/1` is unchanged and still supported.

The facade re-exports every name from the engine modules, so `import instrument_synth` and
`instrument_synth.render_events(...)` keep working for callers that predate the split. The engine never imports
this facade.
"""
import types

from instrument_engine import cli, excite, legacy, preset, render, resonate, schema, sfz

_MODULES = (schema, preset, excite, resonate, legacy, render, sfz, cli)   # later wins a name collision
_SKIP = {'annotations'}

SR = schema.SR

for _module in _MODULES:
    for _name, _value in vars(_module).items():
        if _name.startswith('__') or _name in _SKIP or isinstance(_value, types.ModuleType):
            continue          # imported modules (numpy, sound_model, ...) are not part of the engine's surface
        globals()[_name] = _value

# `validate` is the one name callers used for both engines; keep it dispatching.
globals()['validate'] = schema.problems

__all__ = sorted(n for n, _v in globals().items()
                 if not n.startswith('_') and not isinstance(_v, types.ModuleType))

del _module, _name, _value

if __name__ == '__main__':
    raise SystemExit(cli.main())

# Virtual instruments

`scripts/instrument_synth.py` turns a JSON preset into a pitched instrument with no SoundFont program and no
recording. It exists because a General MIDI bank is a fixed list and a brief is not.

## How a note is made

```
excitation (impact / friction / burst)  ->  bank of damped modes  ->  fixed body resonance  ->  noise bed
        sound_model.excitation              sound_model.modal_bank        sound_model.resonate
```

Each mode is a second-order resonator at `f0 * ratio`, decaying with its own `t60`, so an impulse in gives
`sum a_n exp(-d_n t) sin(2 pi f_n t)`. The preset is the instrument; the code is the same for every preset and holds
no per-instrument branch. That keeps the repository's rule that sound lives in presets.

Pitch is exact: the fundamental is `440 * 2 ** ((midi - 69) / 12)`, and the ratio list decides the colour. A handpan's
first three modes are 1:2:3 (fundamental, octave, twelfth) because its note-fields are tuned that way; a free circular
plate such as glass is 1:2.71:5.15:8.34. A harmonic series is a string, not a plate, which is why a generic synth
patch reads as "retro".

## Data and where it lives

| Layer | Path |
|---|---|
| shipped | `references/data/presets/instruments/<name>.json` |
| project override | `<project>/presets/instruments/<name>.json` (merges over the shipped preset) |
| score reference | `"instrument": "synth:<name>"` |

`presets.add_project` puts the project first, so a project can change `t60`, `range` or `body` without copying the
file. `presets.py scaffold instruments <name> --project <dir>` writes a full starting point.

## Commands

```
python scripts/instrument_synth.py list
python scripts/instrument_synth.py check handpan
python scripts/instrument_synth.py note handpan --midi 62 --dur 2 --out out/pan.wav
python scripts/instrument_synth.py export-sfz handpan --out out/handpan
```

Rendering a score needs nothing else: a track with `"instrument": "synth:handpan"` goes through
`render_natural.render_track`, is humanised exactly like a GM part, and is panned by its `pan`. A struck preset rings
for its decay (the buffer covers 1.6 x `t60`); a sustained preset is gated at the note's written length with a 30 ms
release.

## Quality rules

- **Cite or refuse.** `validate` requires a non-empty `sources`; a measured mode ratio with no source is a guess.
- **No piercing top.** `validate` refuses a preset whose highest mode at its highest note passes Nyquist, and the
  reference says to keep the top mode under about 8 kHz.
- **Velocity is physical.** A harder hit shortens the contact (`velocity.attack_shorten`) as well as raising the
  level, so brightness tracks dynamics instead of a volume knob.
- **One strike is not the next.** `strike_spread` scatters the mode gains per note, and the note's seed is its index,
  so a repeated note is never the same sample twice.
- **Body and noise.** A model with neither is a sine chord. Both are preset data.

## Limits

- The output is the family's physics, not a specific instrument or a player. No reed noise, no maker's voicing, no
  recorded room.
- No listening test was run on the shipped presets. The evidence is the measurements in `sources`, the pitch test and
  the spectral checks in `tests/test_instrument_synth.py`.
- DDSP-style neural synthesis is out of scope here: it needs training audio and a GPU, and it clones a recording
  rather than declaring an instrument.

## Tests

`tests/test_instrument_synth.py` covers preset validation (missing sources, Nyquist), project overrides, pitch within
12 cents, velocity level, the struck-ring versus sustained-gate difference, the range guard, event placement, the
`render_natural` dispatch and its sustain lookup, and the SFZ export.

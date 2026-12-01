# Virtual instruments

`scripts/instrument_synth.py` turns a JSON preset into a pitched instrument with no SoundFont program and no
recording. It exists because a General MIDI bank is a fixed list and a brief is not.

The full schema, key by key, is in
[`references/instruments-and-vocals/virtual-instruments.md`](../references/instruments-and-vocals/virtual-instruments.md).
This page is the short version.

## How a note is made

```
voices (one per radiator)
  excitation (impact / friction / periodic / noise / burst)
    -> resonator stage 1 -> stage 2 -> ...           (modal bank, formant body, bandpass)
      -> events (single = its own decay, continuous = held until released)
        -> velocity laws, vibrato, level
```

Each mode is a second-order resonator at `f0 * ratio` decaying with its own `t60`; an impulse in gives
`sum a_n exp(-d_n t) sin(2 pi f_n t)`. The engine holds no per-instrument branch: every number belongs to the
preset, which is the repository rule that sound lives in presets.

Two consequences decide most presets:

- A smooth impact pulse reaches about `1/tau`, so a "realistic" 3 ms mallet barely excites 2 kHz. Set `tau` for the
  spectrum the part needs and say so.
- A resonator fills in about `T60/6.9`, so a bank that rings for 2 s cannot speak in 30 ms. A model's attack and its
  decay are two ends of one number.

## Data and where it lives

| Layer | Path |
|---|---|
| shipped | `references/data/presets/instruments/<name>.json` |
| project model | `<project>/presets/instruments/<name>.json` with `engine: instrument/2` (merges over the shipped preset) |
| score reference | `"instrument": "synth:<name>"` |

A project can change one number without copying the physics. `presets.py scaffold instruments` writes the General
MIDI facing preset (program, staging), **not** a model; the engine refuses a file with no `voices` rather than
rendering silence.

## Commands

```
python scripts/instrument_synth.py list
python scripts/instrument_synth.py laws          # every exciter, law, event and control a preset may declare
python scripts/instrument_synth.py check violin  # the physics it declares, and its sources
python scripts/instrument_synth.py note violin --midi 67 --dur 2 --out out/vln.wav
python scripts/instrument_synth.py export-sfz marimba --out out/marimba
```

## Shipped models

Eleven: violin, clarinet, trumpet, flute, marimba, piano (three registers), timpani, bell, cristal_baschet,
singing_bowl, theremin, plus the two frozen `modal/1` presets (handpan, glass_harmonica). Each carries `sources` and a
`notes` field that says which numbers were measured and which were set for the spectrum.

`modal/1` is frozen: the two presets that shipped before `instrument/2` keep their code path byte for byte, so no
existing project changes its sound.

## Limits

A model is a family, not one maker's instrument: no player, no recorded room, no nonlinear coupling (a wolf note, a
cymbal's wash, brassiness past the brightness law), no formant motion inside a note, no glissando inside a note. A
recording or an SFZ library is more lifelike when one exists. Nothing shipped here was auditioned - the numbers are
measurements of spectra and envelopes.

Facts behind the numbers: `knowledgebase/sound-design/instrument-acoustics.md`,
`unconventional-instruments.md`, `modal-synthesis-limits.md`.

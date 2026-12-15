---
title: Measured rooms and modelled bodies
summary: A recorded impulse response as the piece's reverb, and a dense body response for a modelled instrument, both as preset data.
tags: [room, impulse, response, reverb, spectral, model, measured]
load_when:
  - a space should be a real recorded room instead of the synthetic tail
  - an impulse response needs converting or declaring its licence
  - a modelled instrument needs a body response
---

# Measured rooms and modelled bodies

The shared reverb of a piece can be a recorded room impulse response instead of the synthetic tail, and a modelled
instrument can carry a dense body response. Both are preset data; neither is a script.

## 1. A measured room

A space preset (`presets/spaces/<name>.json`) adds an `ir` block to its `room`:

```json
"room": {"rt60": 2.1, "pre_delay_ms": 30, "hf_decay": 0.5, "early_level": 0.35,
         "ir": {"file": "ir/detmold_konzerthaus_seat163_symphonic.wav",
                "source": "Detmold SRIR v01, Konzerthaus, stage to seat 163, symphony condition",
                "licence": "CC BY 4.0", "direct_cut_ms": 2.5}}
```

`file` is relative to the project's `presets/spaces/` (or absolute). `source` and `licence` are required.

At load (`scripts/mix_engine/measured_ir.py`) the file is resampled to the engine rate, the direct sound is removed (the
dry
stem already carries it), the tail is cut where it meets the measurement's noise floor, and the result is normalised to unit
energy, the same convention as the synthetic IR, so a mix preset's send levels keep their meaning. Every send in the piece
goes through it: the stereo route and the ambisonic route share `reverb_bus`.

The load **measures the room and says so**: `measured_ir.t30` of the processed file is compared with the preset's `rt60`
and `REPORT[path]` keeps `t30_s`, `declared_s` and `agrees`; a disagreement over 15 % prints a warning at mix time, and
`mix.room_rt60` reports it as a row. An IR is a recording, so its decay is a fact the preset has to match — not the other
way round. Write the measurement into `rt60`, and say in the README beside the file which measurement it came from.

Freely licensed halls you can download for this are listed with their licences in `references/data/acoustics/sources.json` (Detmold SRIR, CC BY 4.0; OpenAIR Jack Lyons Concert Hall, CC BY 4.0). Download them on your own computer, decode with `scripts/helpers/ir_convert.py`, and keep the WAV in the project, not in the skill.

## 1b. A room built from its box (no recording)

A space can describe the room instead of recording it: `reflections.geometry` (a shoebox, its materials, its
`absorbers`) gives the early reflections, `room.eyring_rt60` gives the decay per band, and the mixing time gives where the
tail starts. When a space has a geometry, `make_ir` builds the **shared stereo IR** from it too — image taps through the
materials, per-band Eyring decay, the diffuse tail at the mixing time — so the stereo master and the binaural route sit in
the same room instead of two.

```json
"geometry": {"width_m": 22, "depth_m": 38, "height_m": 17,
             "listener": {"x": 11, "y": 13.3, "z": 1.4},
             "materials": {"floor": "wood", "ceiling": "plaster", "walls": "plaster"},
             "material_set": "room_materials",
             "absorbers": [{"surface": "audience", "area_m2": 750}],
             "max_order": 2, "max_taps": 10, "min_level_db": -32}
```

`absorbers` is absorbing area that is not a wall: an audience, a carpeted block, a full stage. It matters more than any
other number here — a 1400-seat hall is mostly people, and without them the same box decays ten seconds instead of two.
Eyring adds each entry's area to both the absorption and the surface it is spread over.

## 1c. Choosing a room IR from the catalog

`references/data/ir_catalog.json` catalogues every space IR in Conner's IR Library
(`F:\IR-Library`, MIT, 134 entries across `Rooms/`, `Enclosed Spaces/` and `Outdoors/`), each with its measured
`t30_broadband_s` and `t30_by_octave_s` (125 Hz → 8 kHz), sample rate, channels, duration, onset and peak.
Pick by target decay and HF shape, then copy that one WAV into `<project>/presets/spaces/ir/` and declare it in
`room.ir` with its `source` and `licence`. Entries with a tiny `t30_broadband_s` (< 0.1 s) or very short `duration_s`
are device/speaker IRs, not rooms — filter them out.

## 2. From an array recording to a stereo IR

Room databases are often recorded with an open array of omni capsules. `scripts/helpers/ir_convert.py` decodes one to a
first-order virtual cardioid pair: W is the mean of the capsules, Y the integrated left-minus-right pressure gradient,
L = (W + Y) / 2 and R = (W - Y) / 2.

```
python scripts/helpers/ir_convert.py array.wav presets/spaces/ir/hall.wav --order front,back,right,left,top,bottom --spacing 0.1
```

Write the source file, the condition and the conversion in a `README.md` beside the IR, with the licence's credit line.
Measure the result before using it: `measured_ir.t30(channel, sr)` gives the reverberation time.

## 3. A modelled body

An `instrument/2` voice can end in a `body` stage (`scripts/sound_model.py`):

```json
{"kind": "body", "modes_per_khz": 40, "band": [200, 6000], "q": 30, "tilt_db_per_oct": -3, "seed": 5, "mix": 0.7}
```

A statistical body is a set of resonances spread evenly in hertz, so they crowd together towards the top as a violin or
guitar body's modes do, with random gains under a spectral tilt. A measured body is `{"kind": "body", "file": "...",
"source": "...", "licence": "...", "mix": 1.0}`. The stage replaces a handful of formant peaks with the dense colour of a
wooden or metal body. Its numbers are starting values unless the preset cites a measurement.

## 4. Spectral modelling from recordings

`scripts/spectral_model.py` analyses recorded notes into partial tracks and a noise envelope, and resynthesises them:

```
python scripts/spectral_model.py analyse note_p.wav --midi 76 --vel 40 -o presets/instruments/spectral/violin_E5_p.json
```

A preset with `"engine": "spectral/1"` lists its analyses (`file`, `midi`, `vel`), a `vibrato`, `release_s` and
`noise_gain_db`. The engine picks the analysed pitch nearest a note and the two dynamics around its velocity,
interpolates them in decibels, reads the spectral envelope at each output partial's own frequency (so the body stays where
the body is when the note is transposed or bent by vibrato), loops the sustain part of the analysis for a held note, and
adds the noise from its band envelopes. On a recorded violin-section note the resynthesis matches the recording's
long-term spectrum within a few decibels.

## 5. Vibrato that a player plays

A voice's `vibrato` (both engines) takes, besides `hz`, `cents`, `delay_s` and `ease_s`:

| Key | Range | Does |
|---|---|---|
| `rate_jitter` | 0-0.5 | share of the rate that wanders, a seeded random walk |
| `depth_jitter` | 0-1 | share of the depth that wanders |
| `jitter_s` | 0.05-5 s | how fast they wander |
| `am_db` | 0-12 dB | level that moves with the vibrato's phase |

A preset without them plays exactly as before.

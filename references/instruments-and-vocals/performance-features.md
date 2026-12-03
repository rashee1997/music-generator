---
title: Performance features (round robin, key-off, legato, microphones, modelled takes)
summary: What a piece can ask of a part beyond one note per key — on a SoundFont bank and on a modelled instrument — how it declares it, which engine does what, and what a bank or a model genuinely cannot do.
tags: [soundfont, sf2, model, round-robin, release, legato, microphone, performance, realism]
load_when:
  - a piece needs a repeated note that is not the same recording twice, a key-off sound, a slurred join, or several microphone positions
  - a part is played by a modelled instrument (`synth:<name>`) and needs the same variation the bank path gives
  - a SoundFont part has to be built from sample sets rather than played from a shipped General MIDI bank
  - a bank was built with soundbank_build.py and the renderer has to know what is in it
---

# Performance features

A SoundFont 2 file describes samples, key and velocity zones and a volume envelope. It has no round-robin generator, no
note-off trigger and no legato trigger, and the bundled player applies no modulators. A modelled instrument
(`instrument_engine`, `synth:<name>`) has no recordings at all. The four behaviours are therefore carried by the
**part's engine** plus a **declaration in JSON**, and nothing about them is written in Python.

The rule that keeps this honest: a feature is inert until the part can deliver it. A piece that plays a shipped General
MIDI bank and declares nothing sounds exactly as it did.

## 1. Who owns what

| Concern | Where it lives | Read by |
|---|---|---|
| what a repeated note, a key-off, a slur and a microphone set do (gains, windows, corridors, roles, takes) | `references/data/presets/performance/performance.json`, overridden per piece in `<project>/presets/performance/performance.json` | `scripts/bank_performance.py` |
| which banks hold the variants, the key-off set, the transitions and each microphone | `<bank>.features.json`, written beside the bank by `scripts/soundbank_build.py` | `bank_performance.sidecar` |
| the samples, their zones, loop points, start offsets and velocity layers | the bank spec passed to `soundbank_build.py` | the builder |
| the physics a modelled take varies | the instrument preset (`references/data/presets/instruments/`) | `instrument_engine/render.py` |
| the MIDI the renderer sends, and the take it asks for | `scripts/render_natural.py` (GM path) and `instrument_engine/render.py` (model) | the render job |

No number for any of these appears in Python. `bank_performance.validate` refuses an unknown key, a value outside its
range, a role that `scripts/roles.py` does not define, or a channel that is not a MIDI channel.

## 2. The declaration

```json
{"name": "performance", "character": "ONE SENTENCE: what this piece needs and why",
 "round_robin": {"enabled": true, "roles": ["melody", "lead"], "min_gap_s": 0.0,
                 "avoid_immediate_repeat": true, "takes": 1, "variation": 0.12},
 "release": {"enabled": true, "roles": ["melody", "chord"], "gain_db": -6.0, "hold_ms": 140.0,
             "delay_ms": 0.0, "min_note_s": 0.1, "channels": [14, 15]},
 "legato": {"enabled": true, "roles": ["melody"], "articulations": ["legato"],
            "window_s": 0.04, "max_interval": 12, "crossfade_ms": 30.0, "sustain_delay_ms": 40.0,
            "start_cc": 12, "hold_ms": 220.0, "channels": [12, 13]},
 "mics": {"enabled": true, "max_passes": 4},
 "audit": {"min_rr": 0, "require_release": false}}
```

- A project file is `<project>/presets/performance/performance.json` and deep-merges over the shipped preset: write the
  blocks the piece changes, inherit the rest. `setup_project.py` writes one for every new piece.
- A track, or its instrument preset, may carry a `performance` block with any of these block names to override them for
  that part alone: one cello takes round robin while the pad beside it must not.
- `roles` are the canonical functions of `scripts/roles.py`. Keep a part out of a list rather than inventing a name.
- A number is a decision, so it is written where the piece can change it and it carries a source or the words
  "starting value" (the shipped preset's `provenance` does this for the defaults).
- `takes` and `variation` are the model's half of round robin, and they are 1 and 0.12 in the shipped file, so a piece
  inherits one take and no variation until it asks.

## 3. The bank path

`soundbank_build.py` writes the samples and then writes `<bank>.features.json` with what it laid out:

```json
{"bank": "strings_room", "ifil": "2.04",
 "programs": {"42": {"bank": 0, "rr_banks": [0, 2],
                     "mics": [{"name": "close", "bank": 0, "gain_db": 0.0, "delay_ms": 0.0},
                              {"name": "room", "bank": 1, "gain_db": -6.0, "delay_ms": 12.0}]}},
 "release": {"bank": 8, "program_offset": 0},
 "legato": {"bank": 9, "base_key": 60}}
```

The renderer reads that file and nothing else about the bank: no bank number is typed twice, and a bank that carries no
sidecar offers no feature. A bank assembled elsewhere may have one written by hand.

### 3a. Round robin is a bank select

Measure first: the player honours bank select, so two banks holding different recordings behind one program return
different pitches. That is what makes a variant possible without touching the score's program map, which stays General
MIDI.

The builder lays the program on a **grid**: bank = `program.bank + variant * mic_count + mic_index`. A program with
neither feature writes the single bank it always did. A bank number that collides with `banks.release` or
`banks.legato` is refused, and so is a grid that runs past the MIDI bank range.

The renderer keeps a turn per pitch: the next variant in order, never the same one twice in a row. A re-strike closer
together than `round_robin.min_gap_s` keeps the variant that is still sounding rather than changing colour mid-ring.

### 3b. Key-off samples

A key-off set is a program in its own bank, keyed by the note it releases. At a note-off the renderer selects that bank
on one of `release.channels` and plays the note's pitch for `hold_ms` at `gain_db` below the note. A note shorter than
`min_note_s` gets none: a fast trill has no key-off to speak of. The separate channel is what keeps the release from
cutting the note it follows.

### 3c. Legato transitions

Transitions are keyed by interval: upward, `legato.base_key + semitones`; downward, `legato.base_key - semitones`. A
join is legato when the next note starts within `window_s` of the previous note's end and carries an articulation from
`legato.articulations`. The transition sample plays the attack, and the destination's own sustain joins
`sustain_delay_ms` later, rising from `start_cc` of full level over `crossfade_ms`. A note that is not marked is
attacked as before, so a track only slurs where the score says so.

### 3d. Microphone sets

A mic set is its own bank of the same program. When a bank holds more than one, the renderer renders the part once per
mic and sums the passes with each mic's gain, delay and band edges; the humanisation is seeded from the track alone, so
every pass plays the identical performance. This costs one render per mic, bounded by `mics.max_passes` and only for a
part whose bank holds more than one set.

## 4. The modelled path (`synth:<name>`)

A model has no second recording, no key-off sample and no *recorded* microphone set, so two of the four have nothing to play
and two have a physical meaning that the engine already carries. A fifth block, `mic_array`, simulates microphone *positions* (below):

| Feature | On a model | Where |
|---|---|---|
| `round_robin` | `takes` variants of the same physics: the contact point moves a little between strikes, which is what changes between two recordings of one instrument without making it a different one. Deterministic from the note's seed and its take, so a render repeats exactly | `round_robin.takes`, `.variation`; `instrument_engine/render.py` |
| `legato` | a note whose articulation is listed and whose start is within `window_s` of the previous note's end joins the one still sounding: no second attack ramp, on the same voice whatever the pitch | `legato.window_s`, `.articulations` |
| `release` | not offered. A held model stops at its gate with the preset's release; there is no key-off recording to place | — |
| `mics` | not offered as samples: a model has no recorded microphone sets | — |
| `damping` | a struck or plucked model note with one of `damping.articulations` is stopped by hand: the ring dies with `release_t60_s` (starting value 0.12 s) from the note's end. A SoundFont note-off is already a release | `performance.damping`; `instrument_engine/render.py` |
| `mic_array` | **simulated** microphone positions: for each mic a level (1/r from `reference_m`), an arrival delay (nearer mics are time-aligned to `align_to`, farther ones stay late), air absorption, off-axis loss `1.086 (k a sin az)^2` dB from `source_radius_m` (floored at `directivity_floor_db`: little below 1 kHz, large above 4 kHz), a gradient-law proximity boost per `capsule` (omni, cardioid, figure8), ONE room level `room_db` shared by the array (the reverberant field does not fall with distance; a mic's `room_gain_db` only trims its share) and a coincident amplitude pan, so the sum stays mono-safe. On by default for a model (close cardioid 0.35 m, stage omni 1.8 m, room omni 4.5 m); `{"enabled": false}` switches it off. The numbers are starting values checked against `reports/research_natural_modelled_instruments.md` | `performance.mic_array`; `instrument_engine/mic_array.py` |

**Named setups** (`references/data/presets/mics/`, or `<project>/presets/mics/`): `solo_stage` (the default three), `solo_intimate`, `percussion_close`, `drone_distant`, `ensemble_wide`. A track or an instrument preset picks one with `"performance": {"mic_array": {"setup": "percussion_close"}}`; the setup replaces the default microphones and any other key written beside it wins over the setup. An unknown setup is an error that lists the known ones. A new setup is a JSON file with a `character` and `mics`.

`mic_array` is not a recording and is never reported as one. It is the part of a multi-mic sound that is geometry. What it cannot give: the body radiation of a real
instrument (each mic hears the same source), a real room's late field (the mix's `space` supplies the tail), or the noise and bleed of other players.

The older preset engine (`modal/1`: handpan, glass harmonica) has one strike and one attack, so a piece that asks it for
takes or joins is told to play that part on an `instrument/2` preset.

## 5. The gate

`preflight.performance_features` (stage 2) compares what each part declares with what it can deliver, using the same
functions the renderer calls (`bank_performance.wanted`, `for_track`, `for_model`):

- **FAIL** on a bank part: a declared feature the bank holds nothing for — one variant for round robin, no key-off bank,
  no legato bank, one mic set. The message names the bank's own measured numbers.
- **WARN** on a model: a key-off or a microphone set the *piece* asked for (an inherited shipped default is not
  reported), or takes and joins asked of the older model engine.
- **WARN**: more microphone sets in the bank than `mics.max_passes`, so the rest are dropped.
- **PASS** otherwise, naming what the part gets and from which file.

A declaration is a promise. Nothing here is audible as a fault, so without this row a piece could ask for round robin on
a one-sample bank and hear the same take twice through a green gate.

## 6. Measuring a bank

`soundbank_audit.py` reads the sidecar and reports, per family: velocity `layers`, `centroid_ratio`, `air_db`,
`rr_count`, `release_ok`, `legato_ok`, `mic_count`, `attack_ms`, `dynamic_range_db`. The family's `choose` step then
only accepts a bank that meets the thresholds.

A piece that depends on one of these raises it in its own declaration: `audit.min_rr` and `audit.require_release`.
Raising either means a bank without that feature can no longer play that piece, which is the point.

## 7. What this does not do

The realism ceiling of a bank is its recordings, and of a model its physics. These features decide *which* recording (or
which strike of the model) a note plays; they cannot make a close-miked single take behave like a commercial library, and
a bank built from a monophonic free sample set has no variant, no key-off and no transition to play until those takes are
recorded and licensed. State which of the four the part actually holds in the report, and remember that none of it was
auditioned unless a person listened.

---
title: SoundFont performance features (round robin, key-off, legato, microphones)
summary: How a SoundFont bank carries the things the format has no generator for, how a piece declares which of them it needs, and what the renderer sends.
tags: [soundfont, sf2, round-robin, release, legato, microphone, soundbank, realism]
load_when:
  - a piece needs a repeated note that is not the same recording twice, a key-off sound, a slurred join, or several microphone positions
  - a SoundFont part has to be built from sample sets rather than played from a shipped General MIDI bank
  - a bank was built with soundbank_build.py and the renderer has to know what is in it
---

# SoundFont performance features

A SoundFont 2 file describes samples, key and velocity zones, and a volume envelope. It has no round-robin generator,
no note-off trigger and no legato trigger, and the bundled player applies no modulators. Those four behaviours are
therefore carried by the **bank layout** plus the **renderer**, and both read numbers from JSON.

The rule that keeps this honest: a feature is inert until a bank holds its samples. A piece that plays a shipped
General MIDI bank declares nothing and sounds exactly as it did.

## 1. Who owns what

| Concern | Where it lives | Read by |
|---|---|---|
| what a repeated note, a key-off, a slur and a microphone set do (gains, windows, corridors, roles) | `references/data/presets/sf2/performance.json`, overridden per piece in `<project>/presets/sf2/performance.json` | `scripts/bank_performance.py` |
| which banks hold the variants, the key-off set, the transitions and each microphone | `<bank>.features.json`, written beside the bank by `scripts/soundbank_build.py` | `bank_performance.sidecar` |
| the samples, their zones, loop points, start offsets and velocity layers | the bank spec passed to `soundbank_build.py` | the builder |
| the MIDI the renderer sends | `scripts/render_natural.py` (`Voice`, the GM path) | the render job |

No number for any of these appears in Python. `bank_performance.validate` refuses an unknown key, a value outside its
range, a role that `scripts/roles.py` does not define, or a channel that is not a MIDI channel.

## 2. The declaration

```json
{"name": "performance", "character": "ONE SENTENCE: what this piece needs from the bank and why",
 "round_robin": {"enabled": true, "roles": ["melody", "lead"], "min_gap_s": 0.0, "avoid_immediate_repeat": true},
 "release": {"enabled": true, "roles": ["melody", "chord"], "gain_db": -6.0, "hold_ms": 140.0,
             "delay_ms": 0.0, "min_note_s": 0.1, "channels": [14, 15]},
 "legato": {"enabled": true, "roles": ["melody"], "articulations": ["legato"],
            "window_s": 0.04, "max_interval": 12, "crossfade_ms": 30.0, "sustain_delay_ms": 40.0,
            "start_cc": 12, "hold_ms": 220.0, "channels": [12, 13]},
 "mics": {"enabled": true, "max_passes": 4},
 "audit": {"min_rr": 0, "require_release": false}}
```

- A project file is `<project>/presets/sf2/performance.json` and deep-merges over the shipped preset: write the blocks the
  piece changes, inherit the rest. `setup_project.py` writes one for every new piece.
- A track, or its instrument preset, may carry an `sf2` block with any of these block names to override them for that
  part alone: one cello takes round robin while the pad beside it must not.
- `roles` are the canonical functions of `scripts/roles.py`. Keep a part out of a list rather than inventing a name.
- A number is a decision, so it is written where the piece can change it and it carries a source or the words
  "starting value" (the shipped preset's `provenance` does this for the defaults).

## 3. The bank layout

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

## 4. Measuring a bank

`soundbank_audit.py` reads the sidecar and reports, per family: velocity `layers`, `centroid_ratio`, `air_db`,
`rr_count`, `release_ok`, `legato_ok`, `mic_count`, `attack_ms`, `dynamic_range_db`. The family's `choose` step then
only accepts a bank that meets the thresholds.

A piece that depends on one of these raises it in its own declaration: `audit.min_rr` and `audit.require_release`.
Raising either means a bank without that feature can no longer play that piece, which is the point.

## 5. What this does not do

The realism ceiling is the recordings. These features decide *which* recording a note plays; they cannot make a
close-miked single take behave like a commercial library, and a bank built from a monophonic free sample set has no
variant, no key-off and no transition to play until those takes are recorded and licensed. State which of the four the
bank actually holds in the report, and remember that none of it was auditioned unless `listen.py` ran.

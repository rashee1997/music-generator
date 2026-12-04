---
title: Engine parameters are data
summary: The renderer's and humanizer's starting values live in references/data/presets/engine/engine.json, and a project overrides only what it changes.
tags: [engine, data, presets, override, humanize, render, balance, vibrato]
load_when:
  - changing a renderer or humanizer default
  - overriding an engine value for one piece
  - adding a parameter that a script currently hardcodes
---

# Engine parameters are data

Every number a renderer *starts from* belongs in a preset file, not in Python. A project overrides only the keys it
changes. `scripts/engine_data.py` is the one loader for these engine files, and it refuses a key the shipped file does
not have: a parameter that is written but never read is worse than a missing one, because it looks applied.

This page covers the renderer's and humanizer's own starting values. Sound design (EQ, space, sends) and the mix
already live in their presets (`references/mixing/mixing-and-mastering.md`); this is the layer *under* them.

## 1. The file and the layers

| Layer | Path |
|---|---|
| The skill's starting values | `references/data/presets/engine/engine.json` |
| A piece's overrides | `<project>/presets/engine/engine.json` (written by `setup_project.py`) |

`engine_data.load('engine')` reads the first, then deep-merges each project file over it key by key
(`deep_merge.merge`): only what a piece names moves, everything else keeps the shipped value. A block carries a
`provenance` string saying where its numbers come from; `engine_data.block('engine', <block>)` returns the block
without that text.

```bash
python scripts/engine_data.py list                     # every block and its provenance
python scripts/engine_data.py show engine render       # the merged block, project applied
python scripts/engine_data.py check --project <dir>    # this project's overrides name real keys
```

A new project is scaffolded with an empty `presets/engine/engine.json`; an empty block is correct (the piece keeps the
shipped value).

## 2. What each block holds

| Block | Read by | Holds |
|---|---|---|
| `humanize` | `scripts/humanize_engine/config.py` | the groove presets (`tight` … `bouncy`), the timing model (`TIMING`), just-intonation deviations, per-role offsets and accents, mood modifiers, drum push and limb maps, the velocity-lead instrument words, the swing law |
| `render` | `scripts/render_natural.py` | CC11 dynamic range, glide length, pluck tail, pitch-bend span, expression control rate, the per-instrument vibrato table, `alt_key` / `single_hit` repetition relief, the drum heuristics, the articulation curves (`expr`) |
| `family` | `scripts/family_dsp.py` | the bow and breath noise bands |
| `dsp` | `scripts/dsp.py` | the fallbacks of the shared perceptual kernels (`dynamic_tilt`'s corner, span, floor and curve); a preset block still overrides each per part |
| `instrument` | `scripts/instrument_engine/render.py` | a modelled note's anti-click edges: attack fade, release fade, gate release |

These are starting values, not measurements of one player. The `provenance` string says which literature each block
rests on; a value changed for a *piece* goes in that piece's file, a value changed for the *engine* goes here with its
citation.

## 3. How to override

```json
{
  "character": "ONE SENTENCE: what this piece needs of the engine and why",
  "render": {
    "vibrato_default": {"violin": [18, 5.4, 0.3]},
    "drum": {"level_jitter": {"rapid": 0.03}}
  },
  "humanize": {
    "presets": {"natural": {"timing_ms": 9}},
    "timing": {"anticipate_ms": 8.0}
  }
}
```

Rules the loader enforces:

1. A key the shipped file does not have is an error naming the file and the key.
2. A block a project leaves out is the shipped block.
3. A nested block merges key by key: `humanize.presets.natural.timing_ms` moves and the rest of `natural` stays.
4. `provenance`, `character` and keys starting with `_` are documentation, never parameters.

A track or instrument preset still overrides a family block or a `vibrato`/`expression`/`articulation` block in the
score, as before; the engine file sets the *default* those layers start from.

## 4. What stays in Python, and why

Not every number is a parameter. These stay in code on purpose:

- **Physics and format constants** — the speed of sound, the sample rate (`SR = 44100`), the 16 MIDI channels of one
  sampler slot. Changing them from a preset would silently change the meaning of every measurement in the gate.
- **Dispatch and taxonomy** — which instrument names are bowed, plucked or sustained (`SUSTAINED`, `BOWED`, `PLUCK`),
  the role vocabulary (`scripts/roles.py`), GM program numbers, the note numbers of a drum map. These are rules, not
  knobs; a piece changes its parts, not the meaning of "violin".
- **Gate thresholds** — those are in the gate profiles and `references/data/`, and a project relaxes one through
  `gate_profiles.py relax` with a measurement, never by editing an engine file.

If a value is a *decision a piece could make differently*, it belongs in JSON. If it is a *fact about the world or the
pipeline*, it stays in code and is cited.

## 5. Limits

- Loading is at import time: editing `engine.json` while a render runs changes the next process, not the running one.
- The validated key set is the shipped file's structure. Adding a genuinely new parameter means adding it to the
  shipped file first (with its provenance), then overriding it per project.
- Nothing here was auditioned. The values are the engine's previous constants moved into data, with their provenance
  written down; whether a given override sounds better is a listening decision, made with `listen.py` and the reports.

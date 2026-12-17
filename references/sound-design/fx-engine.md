---
title: Effects chains for a stem (fx_engine)
summary: Cinematic and creative effects on a stem, the Pedalboard-style chain that holds them beside built-in Pedalboard plugins, and how a chain is declared, checked and cached.
tags: [fx, effects, pedalboard, riser, downlifter, tape stop, doppler, freeze, shimmer, reverse reverb, cinematic, chain]
load_when:
  - a brief asks for a riser, a downlifter, a tape stop, a reverse swell, a freeze, a pass-by or any other treatment of a part
  - an instrument preset needs an effects chain
  - an fx row or a chain preset fails
---

# Effects chains for a stem

`scripts/fx_engine/` is the effects library. A chain is sound design, so it lives in an **instrument preset** as `fx`
(`presets/instruments/<name>.json`), never in the score. The mixer runs it on the stem after the EQ and dynamics and before
the low-end hygiene and the level, so the gain staging and the room send see the result.

## Fx is mandatory, creative, and project-specific (not optional)

Deciding fx is not an opt-in extra. Every project writes an `fx_plan` in `STATUS.md` (CHECKLIST step 4.9g, AGENTS.md §1)
**before the presets**: one line per stem × section — the treatment, its `start_s`/`end_s` from the sheet's sections and
hits, `mix`, `automate` where a parameter moves — or `dry` with a `why` (a `recorded_wet` library already carrying its
room, one corrective law already in place, a part whose job is to stay plain). A stem with no line in the plan is a
stem nobody thought about; that is the failure this rule exists to prevent.

Every treatment the plan calls for is **authored for this project** as `presets/fx/<name>.json` with its own `character`
sentence, and the instrument preset points at the project file. The shipped chains in `references/data/presets/fx/` are
**starting points only**: copy one into the project, rename it, retime it from this piece's sections, restate its
parameters for this piece's register and tension, and record in the `fx_plan` what you changed, what you rejected, and
one combination the ship list does not contain. Placing a shipped name (`"fx": "build_riser"`) with no project file is
the generic answer — the same riser on every build — and is not a decision.

Be creative about it: combine effects the ship list never combines (`tape_wobble` + `shimmer` on a held string, a
`gate_pulse` that only opens in the climax section, a `reverse_swell` into a hit the sheet already declares), automate a
parameter that must move with the section's energy, and let the notes plan's tension, the harmony plan's pedal, and the
hits choose the chain. Two stems that share a section should not share an identical chain unless the `fx_plan` says why
they do. The mix preset's `fx` table and `mastering.fx` are decided in the same plan, under the same authorship rule.

`fx_plan` shape (in `STATUS.md`, one section per stem):

```
fx_plan
  <stem> / <section>: <project_chain> @ <start_s>-<end_s>s, mix <m>, automate <param>; why: <the section's job>
  <stem> / <section>: dry; why: <recorded_wet room already on the sample / one corrective law already covers it / ...>
  mix.fx: <@role or instrument>: <project_chain>; why: <measured row or written intent>
  mastering.fx: <project_chain>; why: <...>
```

## Why this is not a Pedalboard plugin

Pedalboard cannot host a plugin written in Python: its `Plugin` is an abstract class in C++, and a Python subclass cannot be
put in a `Pedalboard`. So each effect here is a function, the chain runs them in order, and the same chain can name

- `pedalboard`: any built-in Pedalboard plugin on the allow-list (Chorus, Phaser, Delay, Reverb, Distortion, Bitcrush,
  LadderFilter, PitchShift, the filters, Compressor, Limiter, NoiseGate and the rest), with its constructor arguments;
- `external`: a real VST3 or Audio Unit file on disk, loaded through Pedalboard, its parameters set by name. This is the way
  to add a compiled third-party effect. It needs the file on the machine; nothing else in the chain does.

`fx_engine.Board(chain)` has the Pedalboard call shape (channels, samples in and out) for code that wants to treat a chain as
one object.

## Declaring a chain

In an instrument preset, a list of effects, or the name of a chain preset (shipped in `references/data/presets/fx/` or the
project's own `presets/fx/<name>.json`):

```json
"fx": "riser_sweep"
```

```json
"fx": [
  {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 200, "f_end_hz": 9000, "start_s": 24.0, "end_s": 32.0},
  {"type": "tape_stop", "start_s": 32.0, "dur_s": 0.8},
  {"type": "pedalboard", "plugin": "Chorus", "params": {"rate_hz": 0.4}, "mix": 0.4}
]
```

A list may also name a chain preset as one of its entries (`["riser_sweep", {...}]`). A chain preset is `{"name", "character", "chain": [...]}`; its `character` says in one sentence what the chain is for. A chain
preset may name effects but not another chain preset. Times are in **stem time** (seconds from the start of the stem).

Every effect takes these keys besides its own:

| Key | Meaning |
|---|---|
| `mix` | dry/wet blend of the effect, 0 to 1 |
| `start_s`, `end_s` | where it acts; no `end_s` means the end of the stem |
| `edge_ms` | raised-cosine crossfade at both ends of the range, so nothing steps in or out |
| `seed` | an effect's own random seed, added to the stem's (a render repeats exactly) |

An unknown effect, an unknown key, a number out of range, a wrong type and an `end_s` before `start_s` are errors that list every
problem of the chain together. Run `python -c "import fx_engine; print(fx_engine.describe())"` from `scripts/` for the table
of effects and ranges, or read `references/data/presets/fx/effects.json`, which is the one place the names, parameters, ranges
and defaults are written.

## Creating any fx, even one that is not in the library yet

Four doors, in order:

1. **A built-in Pedalboard plugin or a VST3** (`pedalboard` / `external`): any of the allow-listed plugins is already an
effect, no code needed.
2. **`custom`**: a data-driven processor (`scripts/fx_engine/genericfx.py`) that builds any standard shape from data —
`mode` picks `modulate` (LFO on level/pan), `shape` (waveshape), `echo` (feedback delay), `space` (generated reverb) or
`pan` (auto-pan), and the same parameters shape it. A project writes it as a chain preset in `presets/fx/` like any other;
no new effect name and no code is needed. This is the door for "an fx that does not exist yet".
3. **A genuinely new effect**: two files and nothing else — a function `fn(x, sr, p, rng) -> y` in the matching
`fx_engine` module (same contract, same length, input outside the range unchanged), one entry in
`references/data/presets/fx/effects.json` (`character` + every parameter with `default`/`min`/`max`/`text`), and one
line in `fx_engine.EFFECTS`. `fx_engine.library_problems()` then proves the library and the registry agree; an effect
with no function or a function with no entry is reported, never silently accepted.
4. **An installed MGP plugin** (`plugins/<id>/`, `docs/PLUGINS.md`): a processor plugin is in the library as
`plugin:<id>` with the parameters its manifest declares, and is chained like any effect
(`{"type": "plugin:<id>", "tilt_db": -3, "start_s": 8, "end_s": 16}`), with `mix`, `start_s`, `end_s` and `edge_ms`
applied by the engine. Its WebAssembly build plays live in the mixer preview. Use one only if the user installed it.

The generic processors (`reverb`, `delay`, `chorus`, `flanger`, `phaser`, `autopan`, `distortion`, `bitcrush`,
`stereo_width`, `exciter`, `compressor`, `custom`) live in `genericfx.py` and cover the standard shapes that used to
require a Pedalboard plugin. All of them take `mix`/`start_s`/`end_s`/`edge_ms` like every other effect, and the LFO
ones (`chorus`, `flanger`, `phaser`, `autopan`, `exciter`, `custom`) take `automate`.

## Writing a chain as JSON

The fx kind's JSON box (the Presets page) takes `{"chain": [...], "character": "..."}` or a bare list of effects, and **Show an example** carries a guide for an AI. Strict: an unknown effect or parameter is an error, and so is a value out of range (`fx_engine/spec.py`). Every parameter you leave out takes the library default. The chain can be heard there now (a piano phrase through it), not only on a part.

## The effects

| Effect | What it does | Main parameters |
|---|---|---|
| `tape_stop` | playback slows to a halt, level following, silence after | `dur_s`, `curve`, `level_pow` |
| `pitch_glide` | a pitch dive or riser over the range | `semitones`, `curve` |
| `doppler` | a pass-by: delay is path length over the speed of sound, level is closest over distance | `closest_m`, `speed_m_s`, `pass_s`, `c_m_s` |
| `tape_wobble` | wow and flutter set in cents | `wow_hz`, `wow_cents`, `flutter_hz`, `flutter_cents` |
| `stutter` | beat repeat of the first slice of the range | `slice_ms`, `decay_db` |
| `freeze` | spectral hold of the sound at `start_s` as a phase-randomised wash | `hold_s`, `fft` |
| `grain_cloud` | grains read near their own time, scattered in pitch and place | `grain_ms`, `density_hz`, `pitch_spread_cents`, `pos_spread_s`, `level_db` |
| `filter_sweep` | a filter whose cutoff glides between two frequencies (riser, downlifter) | `kind`, `f_start_hz`, `f_end_hz`, `q`, `curve`, `after` |
| `ring_mod` | multiplication by a sine: metallic and robotic colour | `freq_hz` |
| `tremolo` | level dips; auto-pan with `pan_depth` | `rate_hz`, `depth`, `pan_depth` |
| `gate_pulse` | a rhythmic gate | `rate_hz`, `duty`, `floor_db`, `smooth_ms` |
| `transient` | sharpen or soften the front of a note, lift or tuck its body | `attack_db`, `sustain_db` |
| `reverse_swell` | a reverse reverb: a swell that builds into each note | `decay_s`, `wet_db` |
| `shimmer` | a reverb tail pitched up and fed back | `shift_semitones`, `feedback`, `iterations`, `wet_db` |
| `pedalboard` | a built-in Pedalboard plugin | `plugin`, `params` |
| `external` | a VST3 / Audio Unit file | `path`, `params` |

Physical relations are derived from the parameters and not looked up: the Doppler delay and level come from the straight path
(the speed of sound is the active medium's, `phys_core.medium`, unless `c_m_s` says otherwise), and a wow of `cents` at `f` Hz
needs a delay swing of `cents * ln2 / 1200 / (2 pi f)` seconds.

## Shipped chains

Starting points, each a short chain preset; **copy one into the project as `presets/fx/<name>.json`, rename it, retime it
to this cue's sections, and restate its parameters** — never place a shipped name directly. The copy is the project file
the `fx_plan` names; its `character` is rewritten for this piece.

| Chain | For |
|---|---|
| `riser_sweep`, `downlifter` | the build into a hit and the release after it |
| `tape_stop_out` | a power-failure cut-out on a held part |
| `reverse_build` | the pre-hit suck of a trailer |
| `shimmer_tail`, `dream_chorus` | an ethereal bloom behind a part |
| `freeze_hold`, `impact_tail` | time stopping on the frame; the tail after a hit |
| `sci_fi_pass` | a craft passing close |
| `lofi_tape`, `lofi_8bit`, `telephone`, `megaphone`, `underwater` | a character for a whole part |
| `trance_gate`, `granular_haze` | a chopped pad; a soft cloud under a theme |

## Where a chain meets a hard cut

A cue that stops dead on a frame is a direction-sheet hit (`quality-gate-rows.md` section 8), and the renderer already ramps
the sustained voices there. A `tape_stop` or `downlifter` is the other way to end a part: a slow-down instead of a stop. Use one
or the other on a part, not both at one moment.

## Rules and checks

- **Checked before the render.** Stage 2 runs `preflight.fx` on every track's chain (an invalid one is a FAIL naming each
  problem), and `presets.py validate` checks the library and every chain preset. A chain in the score is blocked by the project
  gate: move it to the instrument preset.
- **Cached by content.** The mixer writes the chain into the track's spec with every parameter filled in, so a change to a chain
  preset or to a library default changes the key of the processed stem; the package is part of the code identity. A chain
  edit does not redraw the dry stems.
- **Repeatable.** Randomness is seeded from the stem's name, the effect's position and its own `seed`.
- **Levels move.** An effect can change a stem's level. The gain staging ran before the chain, so listen for balance and read
  the balance rows after adding one; never loosen a row to hide a loud chain, lower the effect's `mix` or `wet_db`.
- **Project values.** To change a default for a project, write an `effects.json` in the project's `fx` preset folder holding `{"name": "effects",
  "effects": {"tape_stop": {"params": {"dur_s": {"default": 2.0}}}}}`: it is merged over the shipped library one value at a time.

## Limits

- Every default and range is a starting value (`provenance` in the library file), not a measurement.
- The effects work on a whole stem offline. They are not real-time and not sample-accurate to a host's automation.
- The shimmer and the transient shaper depend on Pedalboard's pitch shifter and the repository's own envelope followers; the
  freeze is a phase-randomised resynthesis, so it has no transient of its own.
- A `doppler` pass is a treatment of the stem. It does not place the sound in the room: the placement and the room still come
  from the part's `spatial` block and the space preset.
- `external` is loaded through Pedalboard and was exercised in tests with a stand-in plugin object; a real VST3 was not run.
- Nothing here has been auditioned unless `listen.py` ran.

## The `air` effect

`air` (corner_hz, drive, amount_db): the band at and above the corner is normalised and saturated, only what lands above twice the corner is kept, and
it is added under the stem following its envelope. It creates content in a band the samples lack (a shelf cannot); measure it with `realism.air`.
Starting values: corner 5000 Hz, drive 3, amount -24 dB.

## Automation and recipes (all of it data)

Both are keys in a chain, checked before the render like every other key, and neither adds per-effect code: the engine cuts the range into slices (`steps`) and runs the same function with each slice's values.

**`automate`** moves numeric parameters over the effect's range. A pair `{"from": a, "to": b, "curve": "linear" | "exp"}` or keyframes `[[0, a], [0.6, b], [1, c]]` (time as a fraction of the range). Only an effect marked `"automatable": true` in `effects.json` takes it (read the flag there; `tremolo`, `shimmer`, `air`, `chorus` and `tilt_eq` are among them); a Pedalboard plugin's own parameters and the effects that own their timing (`tape_stop`, `freeze`, `filter_sweep`) are refused with a message. Every value is checked against the parameter's range. Slices cross-fade, so a rate that changes does not click, but a very large `steps` on a slow rate is a waste: 8 to 16 is typical.

A move tied to the form (rise through the build, fall on the drop) is better written as a lane in the score's `automation` block, `fx.<index>.<param>` in beats, bars or sections: it becomes this `automate` when the part is rendered, and it follows a tempo or meter change (`references/mixing/automation.md`).

```json
{"type": "tremolo", "start_s": 24, "end_s": 32,
 "automate": {"rate_hz": {"from": 0.8, "to": 10, "curve": "exp"}, "depth": [[0, 0.1], [1, 0.7]]}, "steps": 16}
```

**Recipes** are chain presets marked `"relative": true` with an `intent` list and a `provenance`; their effects carry `from` and `to` (fractions of the span) or `at` (a start only), and a chain places one in real time:

```json
"fx": [{"chain": "build_riser", "start_s": 24.0, "end_s": 32.0}, {"chain": "impact_bite", "start_s": 32.0, "end_s": 33.0, "mix": 0.8}]
```

`mix` on the placement scales every effect's own mix. `fx_engine.recipes("build")` lists the recipes tagged with an intent. Shipped: `build_riser` (filter opening while a tremolo speeds up and deepens), `pre_hit_vacuum` (the top closes before a hit), `impact_bite` (front-end teeth for a hit), `release_downlift`, `breathing_sustain` (a held chord that stops freezing), `drifting_pan_pad`, `grit_climax`. A project writes its own in `presets/fx/<name>.json`; a new recipe needs no code.

Where the shapes come from: practitioner guidance, not measurement. Ramping an LFO's speed and depth together on a riser and automating distortion or filter for movement (Ableton, "Learn How to Make High-Impact Sounds for Movies and Trailers"); build and release tension, the largest impacts at the climax, near-silence before a hit (Violet Recording, "Sound Design for Trailers"); modest transient-shaper attack boosts to bring short strings forward (Soundfly, "Mixing and Processing a Virtual Orchestra"). Every figure is a starting value; none says it sounds good. Sources disagree on tape saturation and heavy compression for orchestral material, so none ships on by default.

## Mixing techniques in the same engine

`saturator`, `de_esser`, `gate`, `parallel_comp`, `upward_comp`, `band_width`, `tilt_eq`, `freq_shift`, `resonator_bank` and `ping_delay` are effects like the
rest (`scripts/fx_engine/mixfx.py`): ranges, `mix`, `start_s`/`end_s`, `automate` (where the library says `automatable`) and recipes all apply. A piece can also
put a chain in the mix preset itself (`fx`, `mastering.fx`): `references/mixing/mixing-and-mastering.md` section 13, and the sources and the table of what
each one does are `knowledgebase/sound-design/mixing-techniques.md`. `resonator_bank` takes a list (`pitches`, MIDI numbers), the one list-valued parameter
in the library.

## Device modulators and signal-splitting containers

Any chain step may carry `"modulators"` (`lfo`, `follower`, `step`, `random_sh`, `curve`, `math`, schema `references/schemas/fx_chain.schema.json`) driving its numeric parameters, and chains may include `"multiband"`, `"mid_side"`, `"layer"`, or `"spectral_split"` containers (`scripts/fx_engine/modulators.py`, `scripts/fx_engine/containers.py`, checked by `fx.container_balance`).


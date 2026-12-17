---
title: Environments as presets
summary: How a space is declared: the preset fields, the scene model and the sources each one cites.
tags: [environment, space, room, preset, scene, weather, ambience]
load_when:
  - a piece needs a space
  - an environment preset must be written
---

# Ambience and rooms are project presets

A place whose physics differ from Earth air, or whose animals must share time and follow the score, is a biome: `biomes.md`.

Ambience (a forest, rain, a bazaar) and the room the music sits in are **written for each project, from its research**.
The skill ships examples (`references/data/presets/environments/`, `references/data/presets/spaces/`); they are fallbacks and starting
points, never the answer. Add ambience to a score only when the user asked for it. `setup_project.py --new-project` makes none
unless you pass `--ambience`.

## Steps

1. **Research the place** (see `research-step.md`, including Step 0.2b for the real sounds): write a short "Preset brief" in `reports/research_<topic>.md`: what is
   audible, what is steady (beds) and what happens at a place (spots), the weather, the room's size and surfaces.
2. **Environment preset:** `python scripts/presets.py scaffold environments <name> --project <dir>` (or `--from <shipped>` to start
   from an example). Then edit `<dir>/presets/environments/<name>.json`:
   - `character`: one sentence on the place and why these layers. The gate blocks the placeholder.
   - `sources`: the slugs of the "Real-world references" sections you wrote in the research note (`research_kb.py ... --sounds rain_roof`):
     each has two real sources, a `Licence:` line, and the measured values or `No measurement found: ESTIMATE <reason>`. The gate blocks a
     project-owned environment without them. Pick the physical primitive for the place: `rain_physical` with the `rate_mm_h` and `surface`
     (water, solid, leaf) you found, not the older `rain` name (the gate warns about it).
   - at least one **bed** (`"kind": "bed"`: steady, wide, nothing recognisable) and, as needed, **spots**
     (`"kind": "spot"`: an event with a place; give it `spatial` or a `trajectory`). In the scene form the gate reads the
     scene instead of the layer list: `scene_layers` counts as a bed, and so does a scene whose timeline uses a continuous
     mechanism (`flow`, `foliage`, `granular`, `rolling`, `gait`, `repeated_impact`). A single impact, creak or fracture
     scene is a spot, so pair it with a bed. `environment.preset_is_bed` is the one owner of that rule.
   - every layer's `primitive` and keys come from `python scripts/environment.py --primitives`. An unknown name or key is an error.
   - `gain_curve: [[seconds, dB], ...]` changes a layer's level over time; `decorrelate` (0-1) widens a bed.
   - a real place starts from a recording: `recorded_bed` (an endless bed from random crossfaded segments, stereo kept),
     `recorded_events` (one-shots scattered in time, level, varispeed, side and distance), with the files at
     `sounds/ambience/<name>/` and their `source` and `licence`. An ethereal place adds `drone_pad`, `granular_texture` and
     a `space` (an FDN, optionally a shimmer) on a layer or in `blending`; a biome takes a `recorded` source. All of it,
     with its research and starting values: `ambience-texture.md`.
3. **Space preset:** `python scripts/presets.py scaffold spaces <name> --project <dir>` (or `--from hall`). Set `room` (rt60,
   pre-delay, high-frequency decay), `reflections` (ground, side, ceiling, rear), `distance` (falloff, air damping, reverb exponent,
   `pre_delay_law`) and a `character` sentence. Name it in the score: `"space": "<name>"`.
4. **Score:** add `{"instrument": "env:<name>", "role": "environment"}` only if ambience was asked for. Give spots that should sound
   placed `spatial: {kind: "spot", ...}`; beds `kind: "bed"` (never binaural). `spread` (0-1) widens a big or close source.
5. **Run the pipeline.** The project gate checks the environment (project-owned, character, a bed, known primitives and keys, no
   ambience built in `scripts/`), the space (project-owned, character) and prints one `staging` line per track.

## Writing an ambience as JSON

The Ambience designer's JSON box takes a whole preset or one layer, and **Show an example** carries a guide for an AI. Two forms share the file: a `layers` ambience (primitive, its parameters, place, level, space) and a `biome/1` world. Strictness differs: a scene or biome refuses unknown keys, while a layers ambience reports them as a problem (a warning, an error in a project). Write only the keys the guide lists.

## A place is also stems (parts)

An environment track is one stereo bed in the mix, but it is made of parts: a layer of a `layers` preset, a scene of
`scene_layers`, a source of a `biome/1` preset. Stage 4 now writes those parts beside the stems, so a place is editable
after the render:

```
stems/<track>.wav                        the bed, which is what the mixer uses
stems/components/<track>__<part>.wav     each layer, scene or biome source on its own (and each hit of an sfx: track, <track>__hitNN.wav)
stems/components.json                    each part's track, place, start and length
```

They live under `components/` on purpose: `pipeline.load_stems_from_dir` reads every wav at the top of `stems/` as a
track, and a component is not a track. The parts sum to the bed where the bed's shaping is linear (the high-pass, the
vocal notch, the overall gain are applied to each part); with a `target_lufs` the match is measured on the whole bed and
the parts are the layers before it, which `components.json` records as `target_lufs_bed_only`.

Read the parts with `python scripts/environment.py --parts <preset> --seconds 20 --project <dir>` (it prints the part
names and their levels), or in code: `environment.render_environment_parts(...)` returns
`{name: {audio, placed, kind, spatial}}`. A part that says `placed` already carries its own pan and width (a layer, a
scene, a biome source) — a remix must not pan it again; `spatial` records where the engine put it. The parts are the
place, not the mix: the mixer still sums the bed, so an edit to a component is heard by mixing from the components.

## The physical scene form

A place can also be written as a physical scene instead of a list of primitives, and that is the route for a new place:

```json
{"name": "roof_at_night", "character": "a tin roof under steady rain, one street away",
 "scene": {"seconds": 30.0,
           "materials": {"tin": {"family": "metal", "density": 7800, "young_modulus_gpa": 200, "loss_factor": 0.0008}},
           "objects": {"sheet": {"material": "tin", "geometry": {"shape": "plate", "width_m": 1.2, "thickness_m": 0.0004}}},
           "timeline": [{"at": 0.0, "for": 30.0, "interaction": "granular", "target": "sheet",
                         "rate_hz": 700, "velocity_m_s": 4.5}],
           "calibration": {"normalize": "energy", "level_db": -18},
           "propagation": {"distance_m": 6.0, "atmosphere": {"temp_c": 12, "rh": 90}}}}
```

`"scene_layers": [{...}, {...}]` mixes several scenes as one bed; each layer keeps its own `gain_db` and `spatial`, and
each is seeded separately so adding a layer does not change the others. The layer form above (`"layers"` with
primitives) still renders unchanged - a project can move one layer at a time.

Start from a worked scene rather than a blank file, and check it before it enters the preset:

```bash
python scripts/physical.py template --out scene.json    # materials, objects, a timeline with a `then` edge
python scripts/physical.py check scene.json             # every problem, render nothing (exit 1 on a problem)
python scripts/physical.py render scene.json --out x.wav --seconds 8   # listen before wiring it in
```

`check` is the gate for the scene itself: an unknown material, object, key or interaction is an error that lists what
is valid, never a fallback. `physical.py verify` re-renders the 40 frozen fixtures and proves nothing moved, so a
refactor can be separated from a sound change.

Surface matters through the material, not a switch: the same drop pattern on tin, on leaves and on water differs
because stiffness, loss factor and flow resistivity differ. Schema: `references/spatial/physical-scene.md`.

## Any animal's call (`animal_call` and the `calls` presets)

A call is written as data, not picked from a list of species. `python scripts/presets.py scaffold calls <name>
--project <dir>` writes the template; a layer plays it with `{"primitive": "animal_call", "call": "<name>"}`, and any
key written beside `call` replaces the preset's (`"individuals": 1`, `"bouts_per_min": 2`). Hear one alone with
`python scripts/environment.py --call <name> --project <dir> --seconds 12 --out call.wav`.

| Key | Meaning |
|---|---|
| `elements` | the sounds the animal makes, by name. Each has `f0_hz` (a number, or `[[position 0..1, Hz], ...]` for a contour) and `ms` (a length or a range) |
| `sequence` | the order: `["a", ["b", 2, 4]]` plays a, then b two to four times. Absent: every element once |
| `gap_ms` | silence between elements |
| `tract_cm` | length of the tube after the source: resonances at (2k - 1) c / (4 L). Or list `formants_hz`. `formant_q`, `formant_mix` |
| `bouts_per_min`, `first_s` | how often a call starts |
| `individuals`, `individual_spread` | how many animals, and how far their pitches differ (a fraction). Each gets its own timing and distance |
| `rate_per_c`, `temp_ref_c` | pulse rates and the call rate change by this fraction per degree; the temperature is the preset's `atmosphere.temp_c` |

Keys of one element, for what the source does:

| Key | Sound |
|---|---|
| `harmonics`, `rolloff` | 1 harmonic is a whistle; many with a low rolloff is a buzz or a roar |
| `noise` (0 to 1) | irregular vibration and breath: harsh, rough, screamed |
| `subharmonic` (0 to 1) | period doubling: the rough octave-below of a roar, a caw, a cry |
| `biphonation` (a ratio) | a second pitch that is not a harmonic of the first |
| `jump` `[position, ratio]` | a register break: the pitch steps instead of gliding |
| `pulse_hz`, `pulse_duty` | the sound chopped into pulses: trills, purrs, growls, rattles, frog calls |
| `vibrato_hz`, `vibrato_cents`, `attack`, `release`, `level_db` | shape |

How to write one from research: read the pitch contour, the element lengths and the pulse rate off a spectrogram of
a real recording (they are the three numbers that identify a call), take the tract length from the animal's size, and
set the roughness keys by what the spectrogram shows between the harmonics. Put the recording or paper in `sources`;
write ESTIMATE where a number was not measured. The shipped call presets are starting shapes with estimated numbers,
and the project gate rules for an owned environment apply to them as well. `woodland_dawn` and `wetland_night` are
example places built from them.

## Starting values by place

| Place | Bed | Spots | Space rt60 |
|---|---|---|---|
| Forest / jungle | `noise_bed` 100-2600 Hz, `stridulation_bed` | `fm_chirp_cluster`, `bird_chorus`, `impulse_cluster` drips | 1.5-2.8 s, damped highs |
| Open grass / desert | `noise_bed` 90-2200 Hz or `resonant_gust` | `cricket_chorus`, far `fm_chirp_cluster` | 0.4-0.6 s |
| Water | `water_flow` (soft shaping below) | softened `impulse_cluster` only when sparse and low | 0.8-1.5 s |
| Town / bazaar | `formant_babble` | `doppler_sweep`, `impulse_cluster` | 1.0-1.5 s |

Rules from the research: avoid layering similar frequency content; vary a bed's level slowly (`mod_depth`, turbulence); beds carry
the reverb and spots carry the foreground; distance changes level, direct-to-reverb ratio and brightness together.

## Soft water: a stream that flows, not droplets

A `water_flow` layer at its defaults reads as synthetic for three measured reasons: the foam band is statically
unmodulated (one steady level, no boiling), the swell drives only the rumble so wash and rumble never surge together,
and the bubbles are sharp decaying sines at a uniform Poisson rate, which the ear hears as pings/drips. The soft-shaping
keys (all optional; omitting them keeps the old render) fix each cause at its source:

| Key | What it does | Soft-stream starting value |
|---|---|---|
| `fast_turbulence` | irregular ~1.5 Hz-corner modulation of the foam only | 0.5-0.7 |
| `gust_smooth_x` | opt-in, not physical: low-passes the gust series above this many times its corner (noise_bed, resonant_gust, water_flow). Default 0 keeps the -5/3 tail. Use only when a quiet bed reads as fader moves, and say why in the preset | 0 (kurinji_dawn uses 8) |
| `foam_swell_couple` | share of the slow swell also driving the foam (mean-normalised, level unchanged) | 0.5-0.6 |
| `flow_variation` | slow ~0.07 Hz wander of the whole flow's level | 0.5-0.6 |
| `upper_mid_db` at `upper_mid_hz` | peaking cut where a close wash turns hissy/thin | -3 to -4 dB at 2.8 kHz |
| `distance_m` | in-primitive darkening (1-pole lowpass falling with metres) | match the layer's `spatial.distance` |
| `bubble_attack_ms` | raised-cosine onset instead of a sample step | 3 ms |
| `bubble_rise` | pitch rises as the bubble rings | 0.8 |
| `bubble_level` | scale of the bubble layer | 0.12-0.15 |
| `bubble_cluster` | gather bubbles into bursts instead of a uniform rain | 0.7-0.8 |
| `bubble_low_hz` / `bubble_high_hz` | bubble band | 250-1200 Hz |

Keep `foam_cutoff_hz` low (1.8-2.4 kHz for a stream under birds) and `foam_color` pink; widen beds with `decorrelate`
0.6-0.85 so the bed is not a mono wall. A separate `impulse_cluster` drips layer is the usual synthetic offender: if one
is wanted at all, keep it sparse (~0.8/s), low (900-2400 Hz), long-decaying (~60 ms) and quiet, or drop it — a stream at
dawn is heard as flow, not as drops. The shipped starting point is `references/data/presets/environments/soft_stream_dawn.json`; the tests in `tests/test_environment.py` (water_*) pin each behaviour. These are starting values tuned by measurement of the engine's
own output, not by a reference recording: say so where the preset's research is written.

# Ambience and SFX engine: realism and Rust kernels (December 2026)

## What changed

**Rust, only where the loop is hot** (`scripts/rust_engine/src/procedural.rs`, called through `scripts/phys_core/kernels.py`,
which keeps a numpy reference for every kernel and falls back to it when the extension is not built or
`MUSICGEN_PROC_RUST=0`):

| Kernel | Replaces | Why it was slow |
|---|---|---|
| `sos_cascade_f64` | `environment.decorrelate`'s 32-section allpass `sosfilt` | a high-radius chain on a sparse layer decays into subnormal floats (x86 runs ~100x slower on them); state is flushed below 1e-300 |
| `schroeder_ap_f64`, `fdn8_f64` | `texture.fdn`'s two diffusers (`lfilter` with 200-500 taps) and its ~17,000 per-block `lfilter` calls | Python loop over blocks |
| `modal_events_f64` | per-contact `_modal_hit` in `phys_core/render.py` (granular, foliage, gait grains, fracture, repeated impact) | ~100 us of Python per grain, drop or leaf |
| `bubble_events_f64` | (new) Minnaert bubble clouds | tens of thousands of bubbles per minute |
| `tv_resonator_f64` | (new) resonators whose centre moves every sample | Strouhal and Rossiter tones that follow the flow |

Everything that decides a sound stays in Python: schemas, scheduling, laws, control curves, presets.

**New physical mechanisms** (`scripts/phys_core/mechanisms.py`): `bubbles`, `rain`, `aeolian`, `cavity`, `fire`, `blast`,
`thunder`, `engine`; a scene `motion` block (`phys_core/motion.py`: Doppler from the emission time, 1/r, air absorption
per distance, stereo that follows the source); time-varying parameters on the new mechanisms and `level_db` on every
interaction (`phys_core/controls.py`: curves, Ornstein-Uhlenbeck drift, both). Laws and sources:
`references/sound-design/sound-effects.md` section 2d-bis. A scene's `propagation.outdoor` hands the signal to the room
engine's outdoor model (`room_engine.outdoor.apply`) when that package is present.

**UI**: the SFX and ambience designers (`mixer-ui/web/js/mechform.js`) list the mechanisms with their law, add an event
with its starting values, edit each moving parameter as constant / curve / drift / curve + drift, and set a moving source
(still, pass-by, path). The ambience designer has "New scene ambience (mechanisms)" and an add-scene menu.

## Existing presets: nothing moved

Rendered on master and on this branch (30 s ambience at seed 42, 3 s effects at seed 1, float32 output):

| Preset | Output | Time before -> after |
|---|---|---|
| env amazon_rainforest | identical | 5.30 s -> 0.83 s |
| env ethereal_veil | max diff 3.6e-15 (-287 dB) | 6.97 s -> 3.51 s |
| env savanna_dusk, wetland_night, woodland_dawn | identical | 0.45 / 1.16 / 0.79 s -> 0.50 / 0.89 / 0.94 s (noise) |
| env titan_methane_storm, western_ghats_monsoon (biome) | identical | unchanged code path |
| all 24 shipped sfx presets | identical | 2-190 ms, unchanged |

The biome baseline (`tests/biome_baseline.py --verify`) reports the same PASS/CLOSE rows as master; its manifest only
gained the six new environments.

Physical scenes through the batched event path, against master (seed 3):

| Scene | Difference | Time before -> after |
|---|---|---|
| foliage 4000 leaves + granular 200/s, 10 s | identical | 0.42 s -> 0.18 s |
| glass fracture | -245 dB (float rounding) | 0.10 s -> 0.045 s |
| gait on gravel, 6 s | -248 dB | 0.064 s -> 0.036 s |
| repeated impact, 12 bounces | -243 dB | 0.014 s -> 0.009 s |

## New presets, 60 s renders

| Preset | Time | What it shows |
|---|---|---|
| env rain_tin_roof | 2.3 s | drops as Hertzian contacts into a thin steel sheet, rate drifting; a water butt of bubbles |
| env campfire_night | 0.5 s | roar flicker at the puffing frequency, power-law crackles ringing pine |
| env bubbling_stream | 1.2 s | two bubble populations (riffle and pour) |
| env wind_in_wires | 2.3 s | four wires' Strouhal tones riding an OU gust |
| env thunderstorm_distant | 1.4 s | rain on water (Nystuen regimes) and two strikes |
| env methane_sea_titan | 0.3 s | INVENTED: Minnaert bubbles in liquid methane at Titan's 146.7 kPa |
| sfx sword_swing_aeolian, explosion_blast, thunder_strike, car_pass_doppler, engine_rev | 0.04-0.6 s | |

A dense thunderstorm first took 32 s (one `fftconvolve` of the full length per distance band and stroke, and every drop
held in memory at once); the N-wave bands are now convolved only over the span they occupy, and the event kernel renders
in chunks of 2048 events, so 444,000 drops cost 1.4 s.

## Checks

`tests/test_procedural_mechanisms.py` (18 tests): Rust and numpy agree for every kernel; a bubble cloud sits at its
Minnaert pitch; the aeolian tone sits at St u / d and rises ~18 dB for twice the speed; the engine's firing order is a
line at rpm / 60 x cyl / 2; thunder rumbles for seconds and a blast peaks within 50 ms; a rising rain rate gets louder;
a pass-by's pitch ratio is (c + v) / (c - v) and its stereo image crosses; curves, drift, `level_db` fades, validation
and determinism; every new preset renders.

Full suite: 3351 passed. The 36 failures and errors are the same set that fails on master in this container (missing
SoundFonts, sfizz, `tests/test_medium_wiring` and the known `test_rust_parity` doppler and `test_biome_spatial` Reset
rows), except the biome baseline, which failed only because the six new environments were not in its manifest yet.

Nothing here was listened to: the numbers above are the evidence, and every new mechanism's constants that are choices,
not laws, are marked "starting value" in the code and the presets. A/B renders of the old recipes against the new
physics are in the project files (`ambience-sfx/ab/`).

## Not done

- The biome generators (`biome/generators.py`, used by titan_methane_storm and western_ghats_monsoon) still run their
  per-block FFT trains in Python; they are 4-5 s per 30 s and the next candidate.
- `texture.drone` (1.8 s of ethereal_veil) is numpy sines per harmonic per voice; a Rust oscillator bank would halve it.
- The mechanisms are not yet available as biome generators or as `layers` primitives; they live in scenes.

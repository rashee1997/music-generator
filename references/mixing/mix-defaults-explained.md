---
title: What the mix defaults already do
summary: Every mix setting the engine ships, what is off by default and why, and the levers a piece changes with a reason.
tags: [mix, defaults, gain staging, dynamics, space, sidechain, mastering, preset]
load_when:
  - a mix preset needs to change a shipped default
  - a render sounds flat, muddy or over-processed and the default is the suspect
  - writing or auditing a project's own mix preset
---

# What the engine can do now, and what is off by default (§8b)

The continuation of `references/mixing/mixing-and-mastering.md`, section 8b.

## 8b. What the engine can do now, and what is off by default

Every setting is a key in a mix preset: `references/data/presets/mix/default.json` ships it, a project's
`presets/mix/<name>.json` deep-merges over it, and `scripts/mix_schema.py` holds the default value and the
rule for every key. `python scripts/presets.py validate` now checks a mix preset too: an unknown key, a
number out of range, a malformed EQ band, an unknown spectral profile or a bad mastering profile is
reported with its path.

`scripts/mix_context.py` resolves a piece's configuration once (`mix_context.resolve(score)`), so mixing
two pieces in one process cannot leak one into the other. The context is per thread, and `render.mix_workers`
processes several stems at once with the same samples as one after another.

| Section | Keys | Default |
|---|---|---|
| `gain_staging` | `strategy` (`legacy`/`adaptive`), `ref_lufs`, `ref_by_role`, `max_boost_db`, `max_cut_db`, `block_s`, `active_db`, `peak_headroom_db`, `crest_preserve_db`, `sparse_active_frac` | `legacy`: the old `min(ref - active_lufs, max_boost_db)`. `adaptive` adds a per-role reference, a cut limit, a peak-headroom cap and a crest guard, so a delicate layer, a percussion stem and a field recording keep their own dynamics |
| `dynamics` | `engine` (`pedalboard`/`dsp`), `knee_db`, `detector`, `stereo_link`, `lookahead_ms`, `makeup_db`, `parallel`, `multiband`, `dynamic_eq`, `transient`, `sidechain_hp_hz`, `sidechain_lp_hz` | `pedalboard`: the four-knob compressor (thr, ratio, attack, release). Every other key here is **inert** under it: the mixer prints a `[WARN] mix.dynamics.<key> ... has no effect` line when a preset sets one (`mix_schema.inert_dynamics`), so set `engine` to `dsp` or drop the key. `dsp` reaches `scripts/dsp.py`: soft knee, RMS or peak detector, filtered sidechain, lookahead, parallel (NY) compression, multiband and dynamic EQ |
| `spectral` | `profiles`, `preserve_spectrum_roles`, `mid_bands`, `side_bands`, `max_auto_cut_db` | The role chain. A track with `"spectral_profile": "rain"` (or `wind`, `water`, `foliage`, `insect`, `voice`, `strings`, `flute`, `bed`) no longer shares the one universal environment chain. `"preserve_spectrum": true` bypasses the automatic chain for a physically modelled source |
| `space` | `auto_env_blend`, `drr`, `er`, `cache_ir`, `tail_guard_db` | The shared-room blend when ambience is present (`auto_env_blend.enabled`), the old early-reflection construction, and a cached IR |
| `sidechain` | `mode` (`legacy`/`explicit`/`off`), `band_hz`, `residual`, `threshold`, `attack_ms`, `release_ms`, `env_plateau` | `legacy`: a bed is ducked under the first drum track, band-limited, with the plateau lock. `explicit` ducks only what a track's `duck_by` asks for; `off` ducks nothing |
| `auto_carve` | `enabled`, `band_hz`, `db`, `max_db`, `q`, `skip_if_role_cut_hz` | Off. The static rule: when a lead exists, every bed gets one fixed dip in the lead band. `max_db` caps it (3 dB), and a bed that already carries a cut whose half-power skirt covers the band is skipped, so a role chain's own 2.6 kHz bell is not cut twice. `lead_carve` below is the signal-driven version and is preferred; when it is on, this one stands down |
| `lead_carve` | `enabled`, `source`, `bands_hz`, `ratio`, `threshold_db`, `attack_ms`, `release_ms`, `roles`, `skip_ducked` | Off. When on, each listed bed's band is a **dynamic** EQ keyed by the band-passed lead, so the bed keeps its body in the rests and yields only where the two collide. `carve_db` (the fixed dip `carve_for_lead` takes from the score) still applies and is the floor this adds to; a role already moved by its own `duck_by` is skipped, so nothing is ducked twice. Use it when the static carve is audible as a permanently dull bed |
| `automation` | `curve` (`linear`/`cosine`/`exponential`), `phrase_boundaries` | linear, the fades this engine always used. The moves a piece asks for (a swell, a ride, a send throw) are the score's own `automation` block, not this section (`references/mixing/automation.md`) |
| `mastering` | `profile`, `profiles`, `lra_target_lu`, `crest_floor_db`, `validate_export`, `report` | `default` (-14 LUFS, -1.5 dBTP). A score's own `master` block still wins over the profile |
| `role_chains` | one entry per role: `eq` bands and `comp` | The starting chains this engine shipped with, now editable from JSON instead of living in code. `scaffold mix` and `setup_project.py` write all of them out (every role, plus `spectral.profiles` for rain, water, wind, foliage, insect, voice, strings, flute and the legacy `bed`), so a project starts from a complete, visible, editable set rather than from names it has to guess |

A track may also carry `"dynamics": {...}` (its own knee, detector, multiband, dynamic EQ, transient
shape), `"spectral_profile"`, `"preserve_spectrum"`, `"ref_lufs"`, `"pan_law": "energy"` and
`"sidechain": {...}`. All of them are optional: a preset that sets none of them renders exactly as it did
before these keys existed.

**Diagnostics.** `scripts/mix_diagnostics.py` measures the mix that was played (post-EQ, post-pan) and
reports `FAIL` / `WARN` / `INFO` rows for loudness imbalance, spectral overlap, low-end congestion,
transient masking, phase and mono fold-down, over-compression, reverb buildup, mud, harshness,
intelligibility, true peak, clipping, headroom and LRA. It never changes the mix. Run it with
`python scripts/mixer.py stems/ --mix mix.json --out out.wav --diagnose`, or from code with
`mix_and_master(..., diagnose=True)` and `mixer.STATE['diagnostics']`. The rows are measurements with the
stems and the bands named; a `WARN` is a question, not a verdict.

The pipeline runs them on every render: stage 5 calls `mix_and_master(..., diagnose=True)` and stage 6 appends
them to `reports/ci_report.json` as `mix:<row>`. There a diagnostic `FAIL` is printed as `WARN`, because the
gate's own rows (true peak, clipping, silence) own the blocking verdicts and the diagnostics are advisory by
contract. Stage 6 is one call to `quality_gate.run_gate(..., score=<the score it rendered>)`, so the
pipeline and `quality_gate.py <score>` produce the same rows and cannot drift apart.

**Sympathetic resonance** (`sympathetic_resonance`, off by default). Strings that are never played but ring with
the music: sitar taraf, sarangi, a piano with the pedal down. A bank of resonators is tuned once for the piece and fed
by the mixed stems of `sources` (track names or roles; empty means everything except drums and places).

| Key | Meaning |
|---|---|
| `tuning` | `"score_scale"`: the `strings` most-used pitch classes of the source tracks, placed upward from `low_hz`. Or a list of Hz |
| `partials` | each string also rings at this many harmonics |
| `q` | a string at f rings for q / (pi f) seconds |
| `level_db` | the bed against the level of what excites it |
| `width` | stereo widening of the bed, 0 to 1 |
| `spatial` | where the bed sits on the ambisonic bus; empty leaves it unplaced |

The tuning does not follow the chords: real sympathetic strings are tuned to the scale and left alone.

**A bed that switches itself on - removed (2026-12-04)** (`sympathetic_resonance.auto`). Between natural-12 and this change a mix preset that never mentioned `sympathetic_resonance`, mixing a score with at least one
`melody`, `lead`, `chord`, `arp`, `ostinato` or `bass` part, got a quiet bed: `tuning: "score_key"`, 7 strings x 2 partials, `level_db` -34. That bed is no longer added: it is not an instrument, no score declared it, a
pitch-class-tuned bank at Q 300 can ring inharmonically, and it was one more layer the measurements could not tell from the music. The `sympathetic_resonance` block is still there for a cue that wants the effect;
it runs only when the preset sets `"enabled": true`, and the `auto` block defaults to `false`. The bed is a resonator bank on the mixed stems, not a model of coupled strings.

**The stereo room** (`stereo_room`, **off by default since 2026-12-04**; on by default in natural-12-2026-12-03). The space preset is the one room of a piece, and a second synthesised stereo room on top of it meant two rooms and a wider mono fold. A mix preset that wants it sets `"stereo_room": {"enabled": true}`. On the plain two-channel route a part with a `spatial` block used to be amplitude pan only. It now also gets (a) a
speaker-safe time difference: the far channel is delayed by `itd_max_ms * |pan|` (at most **0.24 ms**, schema-capped) below `itd_crossover_hz` (1 kHz) only, because above it a delay
combs the mono sum; and (b) the early reflections of the score's space (`spatial.synthesize_early_reflections`, from the space preset's `reflections` or the named `ACOUSTIC_SPACES` entry),
`level_db` (-18) under the dry source (high-passed at `reflection_hpf_hz`, 120 Hz, so the room adds no low end) and scaled by (distance / reference)^`distance_exp`. Skipped for roles in `skip_roles` (`sub`, `lfe`, `environment`), a part with
`spatial.stereo_room: false`, any binaural, trajectory or ambisonic route, a physical scene, and a mono deliverable. Measured with the gate's own `fold_timbre`: the mono sum stays within
1 dB per auditory band of the same mix without the room (three spaces, seven azimuths, three distances); the `fold.mono` limit is 6 dB. `tests/test_acoustic_realism.py` (StereoRoom).

**Brightness that follows level** (`dynamic_tilt` on a track or an instrument preset; resolved by `scripts/treatment.py`). A one-layer bank part gets **one** brightness law: the family's `velocity_brightness` when the
preset declares a family, otherwise the stem-wide tilt `{"low_hz": 1500, "span_hz": 2600, "floor": 0.72, "curve": 1.6}` (the numbers are
`references/data/presets/treatment/treatment.json`). An SFZ stem gets the tilt when the block is present, for a library with a single velocity layer. The corner is `low_hz` plus `span_hz` times the mean
velocity; `floor` is how much of the full band a silent moment keeps. `floor` was 0.55 on the render path, which blended nearly half of a quiet part into a ~2.8 kHz low-pass **on top of** the family law; the two
were stacked and each was level-compensated, so no row saw it. An unknown key is an error. The `[treatment]` line in the render log names the law each part got.

**The theatrical stage** (`theatrical`, off by default) is the programme-side realism decision: a dynamic dip in
180-420 Hz while that band is loud (`low_mid`), a capped 9 kHz lift that scales with the mastered programme level
(`air`), and a shared-send dip that lasts only through an attack (`detail`). It is stereo-only; a discrete
multichannel master keeps its own stage. It is not a substitute for the piece's own dynamics: the coupling of
timbre to loudness, section scatter and bar-scale breathing are decided on the track and in the score. Rules:
`references/mixing/theatrical-realism.md`; facts: `knowledgebase/sound-design/theatrical-realism.md`.

**Numbers that live in the mix preset, not in the mixer.**

| Section | Keys | What they are |
|---|---|---|
| `mastering` | `highpass_hz`, `tones` (name -> EQ bands), `glue` (`threshold_db`, `ratio`, `attack_ms`, `release_ms`), `converge` (`max_iterations`, `tolerance_lu`, `step`, `report_miss_lu`), `fallback_limiter`, `min_crest_db` | the master chain itself. A master block or a profile picks a tone by name; a project adds its own tone by listing its bands. A tone that is not listed masters neutral and says so on stderr |
| `space` | `send_by_role`, `ir` (`bands`, `length_factor`, `length_pad_s`, `onset_s`), `er` (`taps`, `first_gain`, `tap_decay`, `window_s`), `return` (`highpass_hz`, `lowpass_hz`, `low_gain_db`), `auto_env_blend.floors` | the room send each role starts with, the synthesised tail and its early reflections, the band the reverb returns in. `send_by_role.default` is every role; a role listed beside it gets its own send, and a track's `reverb` still wins. `return.highpass_hz` is the fallback for a space with no geometry: a geometry room sets its own high-pass from its Schroeder frequency, and `low_gain_db` (−3) keeps that low band rather than deleting it (`references/spatial/room-physics-audit.md` R4) |
| `sidechain` | `band_roles`, `default_duck_db`, `legacy_env_duck_db`, `lookahead_ms`, `timing` (`default`, `environment`), `plateau_percentile`, `plateau_fade_max_s`, `plateau_fade_frac` | which roles duck only in the lead's band, and the follower times when neither the track nor the per-role maps name one |
| `lead_carve` | `from_intent` | with `enabled`, take the source from the score's `mix_intent.hero` and the band from `mix_intent.leave_free_hz`; `mixer.STATE['mix_intent_used']` records what was taken |
| `render` | `compute` (`device`, `workers`), `mix_workers`, `mix_worker_mb_per_second` | where the array work runs and how many stems are processed at once. `mix_workers: "auto"` is one per core, then **capped by free memory**: `mix_worker_mb_per_second` (starting value 2.0) is the measured working set of one stem per second of audio, so a 16 GB machine fits about a dozen 3-minute stems at once rather than one per core. The cap only lowers the count and prints when it does; `docs/mix_memory_profile.md` (not in the repo) has the measurements (`references/spatial/immersive-spatial.md`, section 2e) |

A project scaffolded with `presets.py scaffold mix` lists a starting `send_by_role` (a dry bass, a wet pad). The schema
default lists only `default`, so a piece with no such table sends every role alike.

**Export validation.** `mix_and_master` re-reads the file it wrote and checks sample rate, channels,
length, sample peak, oversampled true peak and full-scale samples, in `mixer.STATE['export']`. A problem
is printed; the render is not silently accepted.

**Benchmarks.** `python scripts/mix_bench.py` times a synthetic arrangement;
`python scripts/mix_bench.py --compare` prints the same stems mixed legacy and adaptive, with loudness,
crest, mono fold and correlation side by side. That is a measurement. It is not a listening test, and no
row in that table by itself proves the mix sounds better.

**The processed-stem cache.** `<project>/.cache/mix/` keeps each stem's chain output — gain staging, EQ, dynamics,
level, automation, fades — keyed on that stem's bytes, its resolved spec, the whole mix preset, the sample rate,
the compute device and the engine's own code hash (every module of `mix_engine/` is hashed). Two things follow from one split in the engine: a retry
after a one-note fix re-processes only the stems that changed, and a second output format reuses the first one's
chain, because `process_chain` is independent of the bus while `_place` (width, pan, the head filter, the bus
hand-over) is not. Placement therefore always runs per mix. Delete the folder to force a rebuild;
`mixer.use_mix_cache(None)` turns it off, and the run's hit count is in `reports/ci_report.json` under
`gate.cache`. A cached stem is the same float32 samples a fresh one would be — that is what
`tests/test_mix_cache.py` asserts, including across two different buses.

**The 3-D mix.** `python scripts/helpers/bench_mix.py` times `HoaBus.field()` — the ambisonic mix a piece on
`immersive.engine: "hoa_bus"` runs — and prints the reflections, the encoder and the late field as shares of it,
from a space preset's own room (`--space`, `--seconds`, `--sources`, `--profile`). `docs/mix_profile_palace.md` (not in the repo) is
the same measurement on a real 180 s render: 64 % of the run was the mix, and 715 s of that was the reflection
loop. Change that loop only with this bench before and after, and with `tests/test_immersive_v2.py` green: it
pins every tap's delay, level and spectrum against the per-tap loop the faster path replaced.

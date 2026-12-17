---
title: Sound effects
summary: Turning a sound name into a physical model: materials, gestures and the scene fields that carry them.
tags: [sfx, effect, impact, riser, foley, physical, scene, material]
load_when:
  - the brief asks for an effect
  - a sound must be built from a model, not a sample
---

# Sound effects: how they are made in code, and when a small model is used

Used by `scripts/sfx.py`: 21 one-hit effect recipes with a shipped default preset each (`references/data/presets/sfx/`), plus 7 older ambience recipes
(rain, wind, ocean, fire, crickets, birdsong, electric_hum) kept only so old scores render (`python3 scripts/sfx.py list`), a `make` command,
and `timeline()`, which lays effects on a stereo bed to sit under music or a video.

`sfx.py` is the facade; `scripts/sfx_engine/oneshot.py` owns the dispatch (scene → model → spec → generator) and
`scripts/phys_core/` owns the physics. `make()` exists once, so the same preset returns the same bytes whichever entry
point a caller uses; the facade only keeps the older return contract (`'preset'` where the engine says `'model'`).

Weather, bio-acoustics and the Zero-Overlap blending laws: `references/mixing/mixing-and-mastering.md` section 8.

---

## 1. What makes a sound read as physical

- **Procedural audio is sound made at run time from parameters** (the GDC procedural-audio talk by Fournel: real-time
  synthesis with exposed controls; the Splice overview). A generator with a seed and named parameters is the same
  idea: the same call gives the same effect, and a parameter changes it (for example rain density or door speed).
- **Impacts are layers**: a low body for weight, a short noise transient for the attack, and a tail. The Crackdown
  impact work (Bernhard, Lloyd and colleagues, interactive impact synthesis from a recorded hit) and the sound-design
  practice from the search results both layer low to high. The `impact`, `boom`, `hit` and `explosion` generators use
  this order.
- **Whooshes and risers are filtered noise with a moving filter and a moving level.** The tutorials agree: a band-pass
  whose centre sweeps, with a swell that peaks near the end of the move. `whoosh` and `sword_swing` sweep a band-pass;
  `riser` rises in pitch and brightness; `downlifter` falls.
- **Textures are many small events.** Rain is a bed of filtered noise with random drops; fire is a rumble with
  random crackles; typewriter and water drip are event lists placed at random times. These use seeded random positions
  so the result is repeatable.
- **Tonal events are short.** UI blips, coins, clock ticks and drips are sine sweeps with fast envelopes.
- Sources were search results plus two fetched pages (the GDC slides and an overview). The GDC page returned
  its text, the others did not; this file says so where a claim rests on a snippet.

## 2. The generators

| Family | Names |
|---|---|
| Motion | whoosh, riser, downlifter, sword_swing |
| Impact | impact, boom, hit, explosion, gunshot, thunder, heartbeat |
| Ambience (older fixed recipes; in a project use an `env:` preset instead, section 6) | rain, wind, ocean, fire, crickets, birdsong, electric_hum |
| Foley and objects | footstep (wood or gravel), door_creak, glass_break, water_drip, typewriter, shutter |
| Interface and game | ui_blip, coin, laser, clock_tick |

Each returns a mono float array at 44.1 kHz, peak about 0.9. The self-test checks that every effect is finite, has the
right length, is not silent, and is the same for the same seed.

## 2b. One-hit effects are presets

`sfx:<name>` looks up `presets/sfx/<name>.json` in the project first, then the skill's neutral default. A preset has `character` (one real sentence),
and says what the sound is in one of four ways, newest first: `"scene"` (physical scene, section 2d), `"model"` (a voice stack,
section 2c), `"generator"` (+ `params`, the keys that recipe takes) or a `spec` of layers (`noise`, `glide`, `tone`, `click`; see the top of
`sfx.py`). It also carries `sources` (the research slugs it rests on). An unknown key is an error, never ignored. Start from a default:
`presets.py scaffold sfx impact_heavy --from impact --project <dir>`; `sfx.py make impact_heavy --project <dir>`.
The project gate requires `sources` only for presets the project owns; the shipped defaults are neutral and need none.

## 2c. The sound model: any sound as data

For a sound the recipes and the four layer kinds do not cover, write a `model` (`scripts/sound_model.py`; `python scripts/sound_model.py laws` lists every part).
A sound is a stack of voices, each `excite -> resonator -> events`:

| Part | Choices |
|---|---|
| excite | `impact` (damped contact pulse `(t/tau)exp(1-t/tau)`, `tau` = contact time), `noise` (white, pink, brown, band, burst envelope), `friction` (fractal noise, `beta`, speed curve, stick-slip), `periodic` (pulse train, glide, jitter), `burst` |
| resonator | `modal` (damped sinusoids; laws string, tube_closed, bar, membrane, power, or your own ratios; `t60`, damping slope), `bandpass`, `formant`, `bubble` (Minnaert, f = 3.26 / r), `none` |
| events | `single`, `periodic`, `poisson`, `gamma`, `cluster`, `bounce` (restitution), `sequence`, `continuous` |
| vary | `size` (lognormal, exp, marshall_palmer), `pitch_exp`, `amp_exp`, `level_spread_db` |
| control | `gain_db`: curve, lfo, ou (random walk), env; `pitch`: curve (continuous periodic voices) |

Use it as a one-hit effect (`presets/sfx/<name>.json` with `"model"`) or as ambience (an environments layer `{"primitive": "model_layer", "voices": [...]}`).
Fifteen worked models are in `references/data/sound-models/` (door creak, glass break, bouncing ball, gravel footstep, clock tick, tin-roof rain, leaf rain,
wind in trees, ocean wave, fire crackle, frog chorus, crowd murmur, car pass, thunder, boiling water): starting values, not answers. Their formulas and where
each comes from: `knowledgebase/sound-design/sfx-formulas.md`. Unknown keys, out-of-range values and models that would take too long to render are errors.

To match a real recording: `ambience_reference.py measure <wav> --slug <slug> --project <dir> [--modes N]` stores spectrum, bands, texture statistics
(reduced McDermott-Simoncelli set) and, for a struck object, its resonances. Write `"free": {"voices.0.resonator.f1": [min, max], ...}` in the model, then
`sound_fit.py fit <preset.json> <slug> --project <dir>` writes `<name>_fit.json` with the distance before and after. It never edits the original, and with
one recording it says it is a weak anchor.

## 2d. The physical scene: the route for anything new

`"scene"` is now the way to build a sound, and `generator`/`model`/`spec` are the older shapes that still render. A scene
describes the physics, not the effect:

| Part | What it holds |
|---|---|
| `materials` | density, stiffness, loss factor, thickness, toughness, flow resistivity, restitution, roughness, `grain_size_m`, family (brittle/fibrous/granular/membrane/absorbent/metal) |
| `objects` | one material + one geometry (bar, plate, tube, string, membrane, leaf) + `modes`; `f1_hz` overrides the estimate |
| `timeline` | interactions (`impact`, `repeated_impact`, `friction`, `stick_slip`, `rolling`, `flow`, `granular`, `creak`, `fracture`, `gait`, `foliage`, and the mechanisms of section 2d-bis: `bubbles`, `rain`, `aeolian`, `cavity`, `fire`, `blast`, `thunder`, `engine`) with a `then` edge for dependent stages |
| `motion` | a moving source: `pass_by` {speed_m_s, closest_m, at_s} or `path` [[t, x, y, z]]: Doppler from the emission time, 1/r, air absorption per distance, stereo that follows it |
| `calibration` | `normalize` (`energy` default, `none`, `peak`, `rms`) and `level_db` - a declared choice, never silent |
| `propagation` | one law: 1/r, ISO 9613-1 air, canopy loss, one ground reflection |

```bash
python scripts/physical.py template --out scene.json   # a worked branch break
python scripts/physical.py check site.json             # every problem, render nothing
python scripts/physical.py render site.json --out x.wav
python scripts/physical.py verify                      # 40 frozen renders: nothing moved
```

There is no name-to-sound table: an unknown interaction, material or key is an error that lists what is valid. Two
materials on one object are two different sounds (a glass knock rings and is bright, an oak one is dull and short),
and a grain size turns gravel into sand. Details: `references/spatial/physical-scene.md`. Formulas and their read-status:
`knowledgebase/sound-design/sfx-formulas.md` sections 8-11.

## 2d-bis. Mechanisms: liquids, air, fire, blasts, thunder, engines, and parameters that move

`scripts/phys_core/mechanisms.py` adds interactions that need no struck object (rain and fire may still name one: a
roof, the fuel). Each is a published law with every constant exposed; the loops run in Rust (`rust_engine/src/procedural.rs`
through `phys_core/kernels.py`, numpy when the extension is not built).

| Interaction | Law | Main keys |
|---|---|---|
| `bubbles` | Minnaert f = sqrt(3 gamma p0 / rho) / (2 pi r), damping 0.13 / r + 0.0072 r^-1.5, pitch rise xi d t (van den Doel, ACM TAP 2005) | `rate_hz`, `radius_mm` {median, sigma}, `liquid_density`, `pressure_pa`, `rise` |
| `rain` | Marshall-Palmer sizes, 3.778 D^0.67 m/s; on water Nystuen's size regimes (0.8-1.2 mm: loud 13-25 kHz bubbles; >2.2 mm: 2-10 kHz bubbles); on an object a Hertzian contact into its modes | `rate_mm_h`, `area_m2`, `target`, `liquid` |
| `aeolian` | shedding tone St(Re) u / d, drag tone at 2f, wake; p ~ u^3 (Selfridge et al., AES 141, 2016) | `speed_m_s`, `diameter_m`, `length_m`, `count`, `shape` |
| `cavity` | Rossiter f_m = (u / L)(m - 0.25) / (M + 1 / 0.57) | `speed_m_s`, `length_m`, `modes` |
| `fire` | roar flicker at the puffing frequency 1.5 / sqrt(D) (Cetegen & Ahmed 1993), power-law crackles ringing the fuel, hiss (Chadwick & James 2011) | `intensity`, `size_m`, `crackle_hz`, `target` |
| `blast` | Friedlander pulse, cube-root scaled positive phase, ground reflection, fireball rumble | `charge_kg`, `distance_m`, `height_m` |
| `thunder` | N-waves along a tortuous ground-to-cloud channel plus its in-cloud run, R0 = sqrt(E_l / (pi p0)), arrival r / c, 1/r, air absorption per distance (Few 1969; Ribner & Roy 1982) | `distance_m`, `cloud_height_m`, `cloud_run_m`, `energy_j_per_m`, `strokes` |
| `engine` | firing pulses at rpm / 60 x cyl / 2 with jitter and uneven cylinders, quarter-wave exhaust modes, mechanical and intake noise | `rpm`, `load`, `cylinders`, `exhaust_length_m` |

**Anything can move.** The keys above that say control (`rate_hz`, `rate_mm_h`, `speed_m_s`, `intensity`, `crackle_hz`,
`rpm`, `load`) and `level_db` on *every* interaction accept a constant, `{"curve": [[t, v], ...], "shape": "log"}`, an
Ornstein-Uhlenbeck drift `{"ou": {"mean", "sigma", "tau_s"}}`, or both, with `min`/`max` (`phys_core/controls.py`). A
gust is a drift on the wind speed, so the whistle's pitch, its level and its wake all follow it; a rain band is a curve on
the rate.

**Surreal is the same law with other numbers:** a liquid of another density, another pressure, a giant bubble, a
cloud run of 40 km. Say INVENTED in the preset when the place does not exist (`environments/methane_sea_titan.json`).

Shipped examples: `sfx/sword_swing_aeolian`, `explosion_blast`, `thunder_strike`, `car_pass_doppler`, `engine_rev`;
`environments/rain_tin_roof`, `campfire_night`, `bubbling_stream`, `wind_in_wires`, `thunderstorm_distant`,
`methane_sea_titan`. The SFX and ambience designers expose the mechanisms, the curve/drift controls and the moving
source (`mixer-ui/web/js/mechform.js`); a new scene ambience starts from "New scene ambience (mechanisms)".

## 2e. Every hit is a stem, and every hit is designed in the mixer

An `sfx:` track renders as its own stem, and each of its hits as a component: `stems/components/<track>__hitNN.wav`,
listed in `components.json` with `kind: sfx_hit`, the note index, the effect, the note's label and the hit's onset in
the piece (`start_s`, the placement plus the trimmed lead-in). The hit is rendered with seed + i exactly as the summed
stem plays it, so a component is the same bytes the mix heard, not a re-render. This is the ambience rule (section 6)
applied to effects: nothing exists only inside the mix. A DAW export puts all hits of a part on one track as clips.

**A recorded effect** is the fifth way a preset makes its sound, and the first one `make()` reads: WAV files someone
recorded or a third-party library sold, kept in the project at `sounds/sfx/<effect>/` (inputs, never written by a
render), declared in `presets/sfx/<effect>.json` as

    "recorded": {"files": ["sounds/sfx/door_hits/hit_01.wav", "sounds/sfx/door_hits/hit_02.wav"],
                 "source": "the library and pack, or who recorded it", "licence": "the terms it may be used under",
                 "url": "where the licence can be read (optional)", "keep_level": false}

The source and the licence are required (`sfx.recorded_problems`), as for a recorded part (`audio_clip.py`): read the
licence before a file comes into a project, and keep the pack's own terms on redistribution in mind when the stems or a
DAW export leave it. Several files are takes, played round robin hit by hit (hit i plays file (seed + i − 1) mod n), the
variation a library's numbered takes are made for. A take is summed to mono like every one-hit effect (the part's
spatial places it), peak-normalised unless `keep_level`, cut with a 10 ms fade when its note is shorter and padded with
silence when it is longer, or with `"loop": true` filled from random segments of every file with equal-power
crossfades (a hum or a rumble that holds). Any preset may carry a `space` (an FDN, optionally a shimmer:
`references/spatial/ambience-texture.md`) baked into the hit within its length; `reverb` stays the mix's send. A file that already carries a room is a recorded part: give it a low `reverb` send rather
than a second room. It renders as a stem and every hit as a component, like any effect.

The mixer UI holds the rest of the loop:

- **Trailer Sound Kit** (`"trailer"` way in `presets/sfx/<name>.json`, schema `references/schemas/trailer_kit.schema.json`):
  4-layer (`sub`, `body`, `transient`, `tail`) braams, risers, whooshes and hits built from CC0/CC-BY recordings
  listed in `references/data/presets/sfx/trailer_sources.json` and fetched via `scripts/trailer_fetch.py`
  (never committed to git; checked by `sfx.trailer_weight`).
- **SFX designer** (Design → SFX, or double-click a hit on the timeline's SFX lane): recorded files dropped in from a
  library with their source and licence (uploaded to `sounds/sfx/<effect>/`, each a take, reorderable), a scene of objects (material,
  shape, modes) and a timeline of interactions on them, a model's voices, a spec's layers, or a built-in recipe;
  length, gain and filters; four takes (seed 1–4, the first four hits as the score plays them); the waveform, the
  spectrum and the hit check (`sfx.acceptable`: length, silence, crest, clicks); the engine's check of the preset.
  Save writes `presets/sfx/<name>.json`; a shipped preset is never written (`mixer-ui/api/sfxdesign.py`).
- **SFX lane**: every hit of every effects part above the tracks; drag to move it, Delete to remove it, double-click
  an empty spot (or `＋ SFX`) to place a hit into a part that plays that effect or into a new effects part.
- **FX lane**: every effect with a `start_s`/`end_s`, the preset's dashed and the mix preset's solid; drag or trim the
  mix preset's spans to retime them from the sheet's sections (the fx plan, step 4.9g).

## Writing a hit as JSON

The SFX designer's JSON box takes a whole preset, and **Show an example** carries a guide for an AI. Strict: an unknown key is an error (`sfx.PRESET_KEYS`), and so is an unknown generator or a parameter the generator does not take. The ways a hit is made (scene, model, spec, generator) are listed in the guide with the mix keys.

## 3. Pure Procedural DSP & Acoustic Validity

All effects are generated deterministically via procedural synthesis and physical DSP (noise shaping, resonant bandpass filters, envelope modulation, and Pedalboard DSP). No black-box neural or AI generation models are used.

`acceptable()` verifies that an effect output is finite, has the correct duration, is not silent (RMS > -50 dBFS), does not clip beyond full scale, is not a bare steady tone (crest factor >= 2.5), and contains no isolated clicks or dropouts (`quality_gate.find_clicks`). Dense textured noise bursts are preserved.

## 4. What was checked, and what was not

- Checked: all 28 procedural generators (`sfx.py selftest`), the audio quality gate's rejection of a tone and acceptance of a hit, dynamic parameter specs, and a stereo timeline with multiple effects.
- Checked: Pedalboard analog Moog ladder filters, 8-bit lofi bitcrushing, and stereo delays.
- Not checked by ear: Listen to sound effects in context before delivery.

## 5. Pedalboard Analog Sweeps, Delays & Lo-Fi Degradation

Integrated in `scripts/sfx.py`:

1. **Analog Moog 24 dB/oct Resonant Filter Sweeps (`apply_ladder_filter`)**:
   - Uses `pb.LadderFilter(mode=LPF24, cutoff_hz=..., resonance=..., drive=...)` for warm, fat analog sweeps on whooshes, risers, and sci-fi lasers.
2. **Lo-Fi, Retro Gaming & Codec Degradation (`apply_lofi`)**:
   - `pb.Bitcrush(bit_depth=8)`: Downsamples resolution for vintage 8-bit / 12-bit arcade and sampler textures (MPC60 / SP-1200).
   - `pb.GSMFullRateCompressor()`: Authentic vintage cellular / walkie-talkie band-limiting and lossy compression.
   - `pb.MP3Compressor(vbr_quality=2.0)`: Early 2000s internet streaming and cyber MP3 artifact simulation.
3. **Stereo Tempo-Synced Delays (`apply_delay`)**:
   - Uses `pb.Delay(delay_seconds=..., feedback=..., mix=...)` for cavernous dub echoes and sci-fi UI repeats.

---

## 6. Ambience is a place, and a place is a preset

Rain on leaves, on a tin roof and on a pond are three sounds. `sfx.rain` is one fixed recipe (a band of noise with clicks, which can read as
frying oil), so ambience is made with `env:` presets: `rain_physical` (`rate_mm_h`, `surface` water|solid|leaf, `bubble_prob`), `resonant_gust`,
`cricket_chorus`, `bird_chorus`, and the rest. The old names `rain`, `water_drip`, `birdsong` in an environments layer still render and the gate
prints a warning that names the primitive to write instead. `sfx:rain` and the other six ambience names are an error in a project.
The numbers in a primitive are tuned by ear unless a preset cites a real recording, so the research phase finds one
(`research-step.md`, Step 0.2b) and `scripts/ambience_reference.py` compares the render with what was measured (a WARN row, not a FAIL).

## How to make realistic ambience (rain, wind, insects, birds, distance, width)

1. `python scripts/presets.py scaffold environments <name> --project <dir>`; edit `<dir>/presets/environments/<name>.json`.
2. Put the weather once at the top: `"atmosphere": {"temp_c": 20, "rh": 50}` (real ISO 9613-1 air absorption by each layer's `spatial.distance`).
3. Pick physical primitives: `rain_physical` (`rate_mm_h`, `surface`), `resonant_gust` + `"turbulence": true`, `cricket_chorus` (`temp_c`), `bird_chorus` (`species`, `dawn_s`).
4. Add `"decorrelate": 1.0` to wash-type layers (rain, wind, insects) so they surround the listener; leave it off single close sounds.
5. In the score, give the `env:<name>` track `spatial: {"distance": ..., "temp_c": ..., "rh": ...}` to use the same filter in the mixer. Set distance in the preset or the mixer, not both.
6. Check: `python -m unittest tests.test_ambience_realism`, then the CI gate. Listening is still needed.

Formulas and sources: `knowledgebase/sound-design/sfx-ambience.md`.

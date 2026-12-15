# music-generator

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![Agent Skill](https://img.shields.io/badge/agent%20skill-SKILL.md-black.svg)](SKILL.md)

An AI agent skill, Python/Rust DSP audio pipeline, and browser studio UI that composes, renders, mixes, and validates original music from text briefs, scores, or video — delivering one mix as stereo, mono, 5.1, 7.1.4, an ambisonic sound field, and object audio.

**Demo:** **Black Jaguar (VSCO Orchestral Chase, v04)** — *D · 134 BPM · 24-track VSCO 2 CE orchestra (-15.0 LUFS)*
▶ **[Listen in Browser](https://rashee1997.github.io/music-generator/docs/listen.html#black-jaguar)** · **[Download MP3 (320 kbps)](https://rashee1997.github.io/music-generator/assets/samples/black-jaguar-cinematic-chase.mp3)**
▶ **[Amazon Dawn: Ethereal Immersive (v05)](https://rashee1997.github.io/music-generator/docs/listen.html#amazon-dawn)** — *60 BPM · woody piano, dawn flute, strings, ethereal voices & canopy rooms* · **[Download MP3 (320 kbps)](https://rashee1997.github.io/music-generator/assets/samples/amazon-dawn-ambience.mp3)**

## What it does

Composes from a one-page brief (an idea, a hook, one to three bold choices), writes motifs and orchestral figures as phrases that develop instead of repeating, performs them with humanization, and plays each part through the General MIDI SoundFont or a modelled instrument of its own. Every part sits in a **measured concert hall**, and modelled instruments can be rebuilt from recordings by spectral modelling. It mixes from JSON presets only, delivers one mix in every channel count, and gates every render with about 390 rows. A failing row is a fact: the piece or the preset changes, the threshold does not. It also scores to picture, assembling only certified cues.

## Orchestral realism on the CPU

| Layer | What plays | Where |
|---|---|---|
| Strings, brass, woodwinds, harp, timpani, piano, organ | multisampled SFZ libraries (`vsco2_ce`, `vpo`, `sso` via `sfizz_render`), `hybrid:` layered presets, or the General MIDI SoundFont | `scripts/sfz_render.py`, `scripts/render_natural.py`, `scripts/hybrid.py`, [`hollywood-scoring.md`](references/instruments-and-vocals/hollywood-scoring.md) |
| The room | a measured impulse response (Detmold Konzerthaus, stage to seat 163, T30 2.1 s), an Eyring box geometry, or a ray-traced physical room (`room_engine/`) shared across stereo and binaural masters | `scripts/mix_engine/measured_ir.py`, `scripts/room_engine/`, [`room-engine.md`](references/spatial/room-engine.md) |
| Modelled & vocal instruments | physics-based modal/waveguide synthesis (`synth:<id>` + simulated `mic_array`), spectral cloning (`clone:<path>`), and LF glottal + Kelly–Lochbaum vocal tract (`vocal_engine/`) | `scripts/instrument_engine/`, `scripts/vocal_engine/`, `scripts/spectral_model.py` |
| Recorded voices: voiceover, podcast, ads, dialogue, sung vocals | a `voice:` part through a voice preset (noise, breath, pop and click repair, EQ, de-ess, compression, loudness to the delivery spec) that ducks the music under it; drag a preset from the mixer's Browser onto a recording | `scripts/voice_engine/`, `scripts/voice_script.py`, [`voice-tracks.md`](references/instruments-and-vocals/voice-tracks.md) |
| The composition | a composer brief checked on every render (`preflight.composer_brief`), a phrase language over the development operations, orchestral idioms varied on every repeat, and a ranker that keeps the best developments of a motif | `scripts/phrase.py`, `scripts/idioms.py`, `scripts/candidates.py`, [`compose-first.md`](references/workflow/compose-first.md) |

Everything runs on the CPU, with no trained model.

### Before and after: *Antigravity*

The same 126 s cue rendered three ways, each certified by the gate (`projects/antigravity_theme/` is the original; `projects/antigravity_theme_after/` holds the other two):

| | Original (General MIDI) | Samples + measured hall | + developed theme |
|---|---|---|---|
| Gate | 213 PASS, 32 WARN, 0 FAIL | 212 PASS, 38 WARN, 0 FAIL | 213 PASS, 36 WARN, 0 FAIL |
| Air, 8-16 kHz share of the mix | -49.0 dB | -40.2 dB | **-39.9 dB** (`realism.air` PASS) |
| Low-mid balance (`realism.low_mid`) | WARN | PASS | PASS |
| Repeated material (`realism.repetition`) | 0.17 | 0.04 | 0.04 |
| String bed brightness following velocity (Spearman ρ) | -0.07 | 0.36 | 0.36 |
| Cello pulse brightness following velocity | 0.10 | 0.29 | 0.29 |
| Horn theme: bars that copy an earlier bar | 24 % | 24 % | **0 %** |
| Loudness / crest / loudness range | -14.2 LUFS / 17.0 dB / 21.5 LU | -14.4 / 16.9 / 21.5 | -14.3 / 16.7 / 21.4 |

The developed theme: the horn answers the strings with the theme's inversion at Orbit, states it backwards at double speed in the Escape, and climbs one step higher in the last ascent, each landed on the sounding harmony (`scripts/harmony_fit.py`).

## Immersive 3.0

One ambisonic mix, judged once, delivered in every channel count. No format is a degraded copy of another.

| `output_targets` | Channels | How it is made | Judged by |
|---|---|---|---|
| `stereo` | 2 | decoded from the bus: always the loudspeaker decode (±30°, ITU-R BS.775-3); the head-filtered copy is the separate `binaural` target | the whole gate |
| `mono` | 1 | **rendered**, not folded: no pan, width or head filter | `fold.mono` |
| `immersive_5_1`, `_5_1_2`, `_5_1_4` | 6 / 8 / 10 | VBAP (Pulkki 1997) onto ITU-R BS.2051-3 layouts, a Linkwitz-Riley low-frequency channel (Linkwitz 1976), all-pass decorrelation of the surrounds (Kendall 1995) | `imm.*`, `fold.timbre` |
| `immersive_7_1`, `_7_1_2`, `_7_1_4` | 8 / 10 / 12 | a 7.1 ring with 0, 2 or 4 overhead loudspeakers | `imm.*`, `fold.timbre` |
| `ambix` | 36 (order 5) | the field itself, ACN order, SN3D (Nachbar et al. 2011) | `delivery.true_peak` |
| `adm_bw64` | one per object | Audio Definition Model in BW64 (ITU-R BS.2076-3, BS.2088-1) with `loudnessMetadata` | `adm.*` |
| `atmos_music` | one per object | the same ADM file against the public music delivery figures: 48 kHz/24-bit, -18 LKFS ceiling, -1 dBTP, 50 ms conform | `delivery.loudness_ceiling`, `delivery.conform` |
| `iamf` | 12 in one stream | the 7.1.4 bed as one IAMF stream with stereo, 3.1.2, 7.1.2 and 7.1.4 layers, through the external AOMedia iamf-tools encoder and decoded back; absent encoder is an error, never a fallback | `iamf.container`, `iamf.layers` |

List `stereo` first: the `fold.*` rows compare every other format with it. A format that fails its rows stays in `out/_draft_master_<format>.wav`. Every certified stereo master is kept as `out/master_vNN.wav`.

What 3.1 added: AllRAD2 as the default loudspeaker decoder (plane-wave power spread under 0.6 dB on the six layouts at order 5, against 4.7-7.9 dB for AllRAD), a 1500 Hz MagLS crossover with a capped diffuse-field EQ, opt-in near-field-coded HOA for close static sources, ADM BS.2076-3 with a measured `loudnessMetadata`, and the `atmos_music` / `iamf` deliverables.

What 3.0 added: rendered mono (`MonoBus`); BS.1770 loudness and a linked true-peak limiter for any channel count; the `fold.*` and `imm.loudness` rows; CPU or GPU chosen once (`scripts/compute.py`, `MUSICGEN_DEVICE`); parallel mixing (`render.mix_workers`); and master, room and decode choices as preset keys.

Running a real 38-track cue through all six formats showed that a head-filtered stereo master adds up 4-5 dB low at 450-1500 Hz, so `fold.mono` failed until it was decoded for loudspeakers. It also showed that a green gate does not mean the cue has the pressure its brief asked for; `scripts/helpers/arc_report.py` prints the loudness arc per section for that check.

## What's new
* **Musical structure, measured.** A development engine (`scripts/motivic.py`: retrograde, augmentation, diminution, fragmentation, sequence, expansion and written plans), voice-independence checks and a first-species counterline (`scripts/counterpoint.py`), secondary dominants and slash basses (`V/V`, `I/E`) with cadence names and pivot chords (`theory.py`), meter plans with one shared bar map (`scripts/meter.py`), and a form/hook-return report (`scripts/form.py`). Five tier-3 rows (`feature.theme`, `feature.counterpoint`, `feature.harmony`, `feature.meter`, `feature.form`) put them in every gate run. `docs/MUSICAL-STRUCTURE.md`
* **Virtual instruments the bank does not have.** A pitched instrument can be a JSON preset of physics - exciter, mode ratios, decay, body, contact noise - rendered by `scripts/instrument_synth.py` and played from a score as `synth:<name>`. Shipped: a handpan (1:2:3 note-fields over a Helmholtz body) and a glass harmonica (friction on plate modes). A project overrides any preset in its own `presets/instruments/`, so a bank limit is a preset to write, not a dead end. `references/instruments-and-vocals/virtual-instruments.md`, `docs/VIRTUAL-INSTRUMENTS.md`
* **Handoff and delivery.** MusicXML and expressive MIDI (CC11, pitch bends for microtonal notes, tempo map) via `scripts/notation_export.py`; an adaptive package (sections, layers, parameter curves, bar-quantised transitions, stingers, loop-seam verification) via `scripts/adaptive_export.py`; and reference-track matching that measures the gap to a commercial master and proposes, never applies, a correction (`scripts/reference_match.py`).

* **An effects engine in JSON.** 27 effects (`scripts/fx_engine/`) cover creative treatments (riser, tape stop, reverse swell, freeze, grain cloud, shimmer, Doppler) and mixing tools (saturator with six modes at 4x oversampling, de-esser, gate, parallel and upward compression, band-dependent width, tilt EQ, frequency shifter, resonator bank, a ducked ping-pong delay). Parameters can move over time with `automate`, ready shapes are recipes (`{"chain": "build_riser", "start_s": a, "end_s": b}`), and 34 chains ship in `references/data/presets/fx/`. A new shape is a JSON file, never a script. Ranges are checked by `mix_schema.fx_problems` and stage 2 (`preflight.fx`). `references/sound-design/fx-engine.md`
* **Mixing as preset data.** A mix preset's `fx` table (`*`, `@role`, or an instrument or `sfx:<preset>` name) and `mastering.fx` carry any effect. A preset lists only what the piece changes; every other key is the shipped default in `references/data/mix_defaults.json`. `references/mixing/mixing-and-mastering.md` section 13
* **Sound-model effects with engine physics.** SFX are parameter sets in `presets/sfx/`, built from an excitation, a resonator and control curves. A vehicle's firing frequency follows rpm and cylinder count, a gear shift multiplies the rpm by the ratio of the new gear to the old, with a power gap on an upshift and a blip on a downshift. Doppler comes from the trajectory, and a shared room preset with scenes per section puts music and effects in one space. Sound effects are excluded from the harmony and drone audits (`roles.is_sound_effect`).
* **Gate rows read the piece's own scenes.** Every threshold is data with its source in `references/data/presets/gate/data/rows.json`; a declared rest or stinger silence is honoured by `dropout`, `stem.dead` and `scene.silence_honoured`; what a failing row asks you to change is data too (`feedback.json`). Genre starting profiles ship: `orchestral`, `rock_band`, `hiphop`, `jazz_ensemble`, `world_percussion`, `game_loop`.
* **Root cause before any tolerance.** `scripts/rca.py` names the time, the stems and a verdict (`fault`, `mismatch`, `unknown`) for a failing row; `scripts/debug_audio.py` reports which lever moves it. Relaxing a row that matters to the piece is the user's decision (CHECKLIST.md rule 20), and revising a certified piece follows the checklist in rule 21.
* **A lessons-learnt system.** `lessons/` holds what went wrong before as YAML front matter, one file per kind of problem (stem rows, master rows, sound effects, mixing, arrangement, engine notes, process). `python scripts/lessons.py find "<symptom>"` and `suggest --log <pipeline log>` return the matching entries (symptom, cause, what to measure first, fix, what to avoid) before any fix; `add`, `update` and `check` keep it small and free of duplicates. Reading it before research and updating it after every fix is mandatory (CHECKLIST.md step 3.0, rule 22).
* **Two finished pieces to read.** `projects/quiet_frequency_trailer/` is a 120 s action-trailer cue with a gear-by-gear motorcycle, a V8, radio, a story clock shared by score and sound models, and stereo plus 8-channel 7.1 delivery. `projects/indo_afro_sunrise/` is a stereo piece on the instrument families, with lead and group vocals. Both were certified by the gate; neither was auditioned by the author of this note.

* **Plugins in our own format (MGP).** A folder with a `plugin.json` adds an effect, an analyzer or a panel without editing the engine: a processor is a chain effect `{"type": "plugin:<id>", ...}` checked like a built-in one, its Python runs in the render and its WebAssembly build (six exports, no imports) plays live in the mixer's preview; an analyzer reports on a deliverable; a panel drives the page through the control API. `plugins/tilt` (Rust to WebAssembly, with a Python twin) and `plugins/meter` (an analyzer with a panel) are worked examples, and `python scripts/plugin_host.py list|check|build|run` manages them. `docs/PLUGINS.md`
* **Rust DSP & WebAssembly engines (`scripts/rust_engine/`).** Hot DSP paths are accelerated in `musicgen_dsp_rs` (PyO3 + Rayon + `realfft` + `rust-numpy` across 14 Rust modules: `hoa`, `stream`, `iir`, `svf`, `ola`, `mix_fx`, `humanize`, `waveguide`, `modal`, `sfz`, `room`, `procedural`, `stats`, `fast`), while `wasm_preview` compiles to `mixer-ui/web/wasm/preview_dsp.wasm` for real-time browser AudioWorklet preview (`mixer-ui/web/js/preview-worklet.js`), including an order-3 headphone monitor that decodes with the piece's own MagLS filters through the shared `spatial_core` crate.
* **Browser Studio & Mixer UI (`mixer-ui/`).** A full interactive DAW/mixer (`mixer-ui/api/server.py` + 19 API modules and 53 frontend modules in `mixer-ui/web/`) with piano roll, timeline, 3D stage, room/ambience/SFX/vocal/instrument designers, gate panel, FX rack, spectrum analyzer, and node-graph wiring (`docs/MIXER-UI.md`).
* **Neurochemical affect & 4-stage emotion trace.** `scripts/chem_model/` and `scripts/ear_model/` model ear, brainstem, cortex, and neurochemical dynamics (`chem.*` gate rows) alongside `presets/gate/chem/emotion_arc.json` (`docs/NEUROCHEMICAL-AFFECT-PLAN.md`, `docs/EMOTION-4-STAGE-AUDIT.md`).

## Installation

Needs **Node.js 22.20+** (for `npx skills`) and **Python 3.10+**. Install the skill for your agent, then clone the repository and run `setup_skill.py`:

```bash
npx skills add rashee1997/music-generator            # add -g for global; -a claude-code -y for one agent
git clone https://github.com/rashee1997/music-generator.git && cd music-generator
python scripts/setup_skill.py            # .venv, Python deps, Rust/WASM engines, sfizz_render + SFZ libs
python scripts/setup_skill.py --check    # verify environment, Rust/WASM builds, and SFZ libraries
python scripts/setup_project.py --ears   # optional (~1 GB): lets listen.py evaluate audio
```

See [`docs/installation.md`](docs/installation.md) for details. **ffmpeg** is needed for video and MP3 export; **PyTorch** is optional.

## Quick start

With an agent: *"Compose a 60-second underscore for a slow reveal of a mountain range — cold, patient, no drums."*

```bash
source .venv/bin/activate                                   # Windows: .venv\Scripts\activate
python scripts/setup_project.py --new-project my-project --title "My Track"
python scripts/pipeline.py my-project/scores/my_track_score.json --project my-project
python scripts/helpers/arc_report.py my-project/out/master.wav --score my-project/scores/my_track_score.json
python scripts/helpers/compress_mp3.py my-project/out/master_v01.wav -o my-track.mp3 -b 320k
```

Name the formats in the score: `"output_targets": ["stereo", "mono", "immersive_5_1", "immersive_7_1_4", "ambix", "adm_bw64"]`. With none named, a piece is delivered as stereo plus 8-channel 7.1. To render only some formats, add `--only stereo,immersive_7_1_4` to `pipeline.py`; every format added makes the render longer. `MUSICGEN_SFZ_WORKERS=2` lowers memory use on a long render. Film scoring is in [`AGENTS.md`](AGENTS.md) section 9.

### Projects and the output licence

A project is a folder with a valid `project.mgproj.json` (format, version, unique id, kind, title, times, engine version, delivery tags and output licence; schema in [`references/schemas/project.mgproj.schema.json`](references/schemas/project.mgproj.schema.json)). It can live anywhere on the drive: the mixer's **Browse folders** lists any folder with each project's status (valid, needs upgrade, older project not adopted, broken), and opens it. An older folder (scores but no manifest) asks *Old project, adopt it?* first; from the command line, `python scripts/project_manifest.py adopt <dir>` (or `adopt --all projects/`). The project manifest editor in the mixer's Project view is built from the schema and checked by the same validator as `python scripts/project_manifest.py check <dir>` and the gate.

The engine's code is AGPL, but the music it makes is not: the audio goes out under the licence the person chooses in the plan step, from all rights reserved, CC BY 4.0, CC BY-SA 4.0, CC BY-NC 4.0, CC BY-NC-SA 4.0, CC BY-ND 4.0, CC BY-NC-ND 4.0 and CC0 (`python scripts/project_manifest.py licenses` explains each one). Nothing renders until a licence is chosen. The tags carry the licence and the credit lines the sources ask for (FABIAN CC BY 4.0, SADIE II Apache 2.0), and the gate warns when a soundfont or sample library's own licence does not sit with the choice.

## Pipeline

```text
composer brief → 1 compose (phrases, idioms, ranked developments) → 2 linter (incl. preflight.composer_brief) → 3 humanize → 4 stems: SoundFont · models (4b stem gate) → 5 mix in the measured room & master (5b extra formats) → 6 gates → 7 certified release
```

The agent's rules are in [`AGENTS.md`](AGENTS.md): sound design lives in presets, notes in scores, intent in direction sheets; acoustic values are cited or measured; a failing row is fixed in the piece, never loosened. Its section 0 is the creative stance (have an idea, write the music first, treat the numbers in the rules as starting points rather than quotas) and [`CHECKLIST.md`](CHECKLIST.md) holds the step-by-step order behind it. Every row is in [`references/mixing/quality-gate.md`](references/mixing/quality-gate.md).

## Methods used

Each is named with its source and the file that implements it. Derivations are in [`docs/PSYCHOACOUSTICS.md`](docs/PSYCHOACOUSTICS.md).

* **Loudness:** K-weighted gated loudness, short-term loudness and loudness range, and 4× oversampled true peak (ITU-R BS.1770-5, EBU Tech 3341 and 3342), with channel weights for any layout. `scripts/loudness.py`
* **Linked true-peak limiter:** one gain curve for all channels, the engine's own construction. `scripts/spatial_engine/master.py`
* **Rendered mono and fold bands:** level compensation bounded to the 3 dB that averaging two channels loses, and band-by-band spectral comparison in ERB bands (Glasberg & Moore 1990). `scripts/spatial_gate.py`
* **Ambisonic encoding:** real spherical harmonics in ACN order, SN3D for AmbiX (Zotter & Frank 2019; Nachbar et al. 2011). `scripts/spatial_engine/hoa.py`
* **Decoding:** magnitude least squares for headphones (Schörkhuber et al. 2018; Hold et al. 2023); AllRAD with max-rE weights for loudspeakers (Zotter & Frank 2012).
* **VBAP:** vector base amplitude panning with unit-power gains (Pulkki 1997). `scripts/spatial_engine/pan.py`
* **Propagation:** 1/r spreading, ISO 9613-1 air absorption, Doppler, image-source reflections (Allen & Berkley 1979), Eyring reverberation (1930), room measures (ISO 3382-1). `scripts/airabs.py`, `scripts/spatial_hrtf/`
* **Layouts:** ITU-R BS.2051-3 positions, BS.775-3 two-channel fold-down, Linkwitz-Riley 4th-order crossover (Linkwitz 1976), all-pass decorrelation (Kendall 1995). `scripts/spatial_engine/`
* **Gates:** critical-band roughness (Plomp & Levelt 1965; Daniel & Weber 1997), Terhardt's hearing threshold as a relative weighting, spiral-array tonal tension (Chew 2000), bar syncopation index (Witek et al. 2014). `scripts/quality_gate.py`
* **Performance and voice:** KTH performance rules (Friberg et al. 2006), Liljencrants-Fant glottal model (Fant et al. 1985). `scripts/humanize.py` (facade) + `scripts/humanize_engine/`, `scripts/vocal_engine/`
* **Rooms:** measured impulse responses with direct-sound removal, noise-floor truncation and Schroeder-integral T30 (ISO 3382-1); open-array recordings decoded to a first-order cardioid pair (W ± Y). `scripts/mix_engine/measured_ir.py`, `scripts/helpers/ir_convert.py`
* **Spectral modelling:** deterministic-plus-stochastic analysis and resynthesis (Serra & Smith 1990), with the spectral envelope read at each partial's own frequency. `scripts/spectral_model.py`

Citations are as the code and its docs state them; page numbers were not re-checked against the publishers' pages.

## Repository structure

`SKILL.md`, `AGENTS.md`, `CHECKLIST.md` (agent entry point, rules, and workflow) · `lessons/` (what went wrong before, searched by `scripts/lessons.py`) · `scripts/` (381 files: pipeline, mixing, gates, `instrument_engine/`, `vocal_engine/`, `humanize_engine/`, `fx_engine/`, `mix_engine/`, `room_engine/`, `spatial_engine/`, `spatial_hrtf/`, `biome/`, `chem_model/`, `ear_model/`, `extraction/`, `phys_core/`, `rust_engine/`, `helpers/`) · `plugins/` (MGP plugins: `docs/PLUGINS.md`) · `mixer-ui/` (73 files: Python API + Web/WASM DAW UI) · `video-mixer/` (15 files: video probing, spotting, and reel delivery) · `references/` (guides and JSON presets) · `knowledgebase/` (sourced facts & `world_instruments_db.json`) · `templates/` · `docs/` · `tests/` (230 test files, 3,492 tests). Operating notes for agents: [`references/workflow/troubleshooting-and-limits.md`](references/workflow/troubleshooting-and-limits.md).

## Credits & Attributions

* **Spatial audio:** `scripts/spatial_hrtf/` includes a modified copy of [spaudiopy](https://github.com/chris-hld/spaudiopy) by Chris Hold (MIT License).
* **HRTF data (primary):** subject H11 of the **SADIE II Database**, University of York ([Apache License 2.0](https://zenodo.org/records/12092466), Armstrong, Thresh, Murphy and Kearney, [DOI: 10.3390/app8112029](https://doi.org/10.3390/app8112029)), fetched on demand into the gitignored `libs/hrtf/` by `scripts/hrtf_libs.py get h11` (`setup_project.py` runs it).
* **HRTF data (fallback):** the **FABIAN HRTF Database** from TU Berlin ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [DOI: 10.14279/depositonce-5718.5](https://doi.org/10.14279/depositonce-5718.5)), fetched via `setup_project.py` and used when the SADIE II H11 set is not installed or a piece names `"fabian"`.
* **Synthesis:** [tinysoundfont](https://github.com/schellingb/tinysoundfont) by Bernhard Schelling (MIT License) with the [GeneralUser GS SoundFont](https://schristiancollins.com/generaluser.php) by S. Christian Collins.
* **Concert hall:** the [Detmold SRIR database](https://zenodo.org/records/4116247) (Detmold University of Music, CC BY 4.0), Konzerthaus seat 163, decoded to stereo as described in `projects/antigravity_theme_after/presets/spaces/ir/README.md`.

## License

The engine's code is under the AGPL; the audio it renders is not, and goes out under the licence each project chose (see *Projects and the output licence*).

[GNU AGPLv3](LICENSE) — Copyright (C) 2026 rasheedh

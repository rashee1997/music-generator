# Documentation

Everything a reader or an agent needs beyond the front page. Each entry below is a file in this folder unless stated otherwise.

## Files in this folder

| File | What it is | When to open it |
|---|---|---|
| [README.md](README.md) | This index — the map of every document, plus the engine's known limits. | First, to find the right file. |
| [PSYCHOACOUSTICS.md](PSYCHOACOUSTICS.md) | The perceptual laws the gate enforces: thresholds, equations and the peer-reviewed sources behind each one (Chew, Huron, Moore–Glasberg, Plomp–Levelt, Sethares, Witek, Krumhansl, Pearce, Meyer, ITU-R BS.1770). | When a gate row cites a perceptual rule, or when you need the citation for one. |
| [MUSICAL-STRUCTURE.md](MUSICAL-STRUCTURE.md) | The musical-structure layer: motivic development, counterpoint, harmonic function, meter plans, form and hook returns, notation/MIDI export, adaptive delivery and reference matching - what was added, what the rows measure, and the limits. | Before using `scripts/motivic.py`, `counterpoint.py`, `meter.py`, `form.py`, `features_report.py`, `notation_export.py`, `adaptive_export.py` or `reference_match.py`. |
| [VIRTUAL-INSTRUMENTS.md](VIRTUAL-INSTRUMENTS.md) | The modal instrument engine: how one note is made, the preset schema, project overrides, the quality rules (cited sources, no piercing top, velocity as physics) and the limits. | Before using `scripts/instrument_synth.py` or writing a `synth:` part. |
| [COMMERCIAL-GRADE-GAP-ANALYSIS.md](COMMERCIAL-GRADE-GAP-ANALYSIS.md) | The diagnosis of what separated the output from commercial cinema and game music, the roadmap it led to, and the status table of what is now in the engine (measured rooms, spectral modelling, compose-first tools). | Before deciding where realism work goes next. |
| [system_architecture.md](system_architecture.md) | The browser/API/audio pipeline and shared `scripts/` package ownership map. | When locating orchestrators, implementation packages, or the stable compatibility import paths. |
| [../references/spatial/measured-rooms.md](../references/spatial/measured-rooms.md), [../references/workflow/compose-first.md](../references/workflow/compose-first.md) | How to use measured rooms and modelled bodies, and the compose-first tools. | When writing presets or a score that uses them. |
| [listen.html](listen.html) | The audio player page served by GitHub Pages, because GitHub strips `<audio>` from Markdown. Plays `../assets/samples/amazon-dawn-ambience.mp3` and `../assets/samples/black-jaguar-cinematic-chase.mp3`. | When you want to hear a rendered demo. |
| [VOCAL-TRACT-WAVEGUIDE.md](VOCAL-TRACT-WAVEGUIDE.md) | The acoustic-tube model behind the vocal tract: the Kelly–Lochbaum reference network, the 3-way pharynx junction, area-function inversion, measured cost and gate plan. `waveguide.mode: "physical"` derives formants and bandwidths from the tube; the render path itself is still the resonator bank. | Before changing `vocal_engine/waveguide.py`, `tract.py`, `nasal.py` or the `tract`/`humming` data blocks. |
| [roughness_model.md](roughness_model.md) | The decision note for the cochlear-roughness check: what it fixed, the model as implemented, and the calibration measured from fixtures. | Before changing `cochlear_roughness_check` in `scripts/naturalness_check.py`. |
| [roughness_listening_sheet.md](roughness_listening_sheet.md) | The listening sheet used to judge roughness takes against the measurement. | When calibrating or re-checking the roughness threshold. |
| [HUMANIZE-ENGINE-PLAN.md](HUMANIZE-ENGINE-PLAN.md) | The humanize engine: the module split, the keys added (tempo-relative spread, pockets, swing delay, ensemble asynchrony), the measurement, and what is not implemented. | Before changing anything under `scripts/humanize_engine/`, or when a performance question needs a number. |
| [THEATRICAL-REALISM-PLAN.md](THEATRICAL-REALISM-PLAN.md) | The eight-quality realism plan: what the engine already did, what was added, what is still planned, and the acceptance measurement for each. | Before changing `level_timbre`, `ensemble`, `elastic`, the `theatrical` mix stage or `realism_report.py`. |
| [SPATIAL-CORE.md](SPATIAL-CORE.md) | The shared spatial DSP crate (`scripts/rust_engine/spatial_core`): SH rotation, partitioned convolution, decorrelation, field dynamics, near-field filter, HRTF interpolation and spatial analysis, used by both the render and the browser preview. Modules, Python API, conventions and sources. | Before calling or changing the spatial kernels, or the preview's spatial path. |
| [VIRTUAL-SPEAKER-QA.md](VIRTUAL-SPEAKER-QA.md) | The general channel-QA layer: real layouts, the 36-point AmbiX virtual array, and the per-bar channel fault rows. Implementation map and limits. | Before changing `channel_qa.py`, `ambix_qa_36`, or the `channel.virtual` / `channel.bars` rows. |
| [EMOTION-MODEL-AUDIT.md](EMOTION-MODEL-AUDIT.md) | The feasibility audit of a dynamical emotion / predictive-coding model: what already existed, the signal matrix, the parameter grounding, and the order of work. | Before adding a time-resolved layer to `chem_model` or `emotion_trace`. |
| [EMOTION-4-STAGE-AUDIT.md](EMOTION-4-STAGE-AUDIT.md) | The four-stage (ear, brainstem, cortex, limbic/ANS) audit with `file:line` evidence, the literature table with how deeply each paper was read, and section 7: what was built (Weber onset edge, beat-oscillator bank, symbolic looming, predictive drive, relief, relative diagnostics) with measurements. | Before changing `chem_model/entrain.py`, `space.py`, the new elicitors, or the relative diagnostics in `emotion_trace.py`. |
| [NEUROCHEMICAL-AFFECT-PLAN.md](NEUROCHEMICAL-AFFECT-PLAN.md) | The `chem.*` layer beside the virtual ears: the evidence and its effect sizes, the release/clearance/adaptation model, the ten advisory rows and their JSON presets, the report, and the calibration that is still open. Implemented (M1-M6); section 10 is what shipped. | Before adding a `chem.*` row or changing `scripts/chem_model/`, `chem_rows.py`, or the direction sheet's `expression.chem`. |

## Documents outside this folder

The README links here rather than repeating these:

| Path | What it covers |
|---|---|
| [MIXER-UI.md](MIXER-UI.md) | The browser mixer: how to start it, load projects, edit the mix, design instruments, save and render. | When using `mixer-ui/api/server.py` or the web page. |
| [../SKILL.md](../SKILL.md) | What the skill does and the eight-step workflow. |
| [../AGENTS.md](../AGENTS.md) | The rule book: read table, research requirements, preset rules, gate profile choice, self-check. |
| [../references/](../references/) | The reference set — brief reading, music direction, mixing and mastering, quality gate, vocals, spatial audio, SFZ libraries, video scoring, troubleshooting. |
| [../knowledgebase/](../knowledgebase/) | Genre, culture and DSP knowledge: Indian, Arabic, African, East Asian, Latin, Western, electronic, game, video. |
| [../templates/](../templates/) | Project scaffold, direction sheet and custom score templates. |
| [../scripts/helpers/](../scripts/helpers/) | Certification helpers: standard metadata (`presets/metadata/metadata.json`), master versioning into `out/master_vNN.wav` with `out/versions.json`, and manual MP3 compression. |

## Limitations

These are properties of the engine, not bugs. Any delivery should state them.

**Sound**

- The default bank is a General MIDI SoundFont. It is good, not concert-grade; a real multisampled library (SFZ) must be installed per project and even then is a free library, not a commercial one.
- Synthesised voices have no words and no consonants. Choirs, "oohs" and hums are texture, not language, and a hum-to-vowel change starts a new phrase.
- Vocal styles are literature-informed profiles, not authentic reproductions of a tradition.
- Traditional idioms (raga, maqam, regional ornament) are approximations unless a preset or a user recording supplies the real sound.

**Judgement**

- The pipeline cannot hear. Numbers and `listen.py` stand in for ears; the first render is a draft.
- `listen.py` needs earshot; without it the report is measurement only, and the reply must say the ears did not run.
- Even with earshot, it is a model's opinion: it cannot judge taste, whether a raga or maqam is correct, whether an instrument sounds convincing, or how the music sits against picture.
- Aesthetic fit, realism and taste are never measured, only the technical gates are.

**Spatial and mix**

- The default mix pans, filters by distance, sets width and shares one room. Head-related delays, elevation and `space` apply only to presets with `spatial.binaural: true`.
- Mix diagnostics measure energy, correlation and crest per band. They report; they never edit, and no threshold in them is a statement of taste.
- Loudness targets are standard summaries (−16 LUFS default, true peak ≤ −1.5 dBTP). Verify against the current platform spec before publishing.

**Picture**

- Nothing in the video path is auditioned by `listen.py`; it judges the music bed, not the bed under speech.
- Cut detection (`scdet`) misses fades and dissolves, so detected cuts are candidates, not an edit list.

**Scope**

- The engine produces the music and its measurements. It does not master for a specific loudness war, does not guarantee a commercial release, and does not replace a mixing engineer's judgement on a finished record.

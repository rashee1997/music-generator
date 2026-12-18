# AGENTS.md — rules for AI agents

Read this file first and follow it.

This file governs ALL music generation work in this skill. Shared Python module ownership is in
`docs/system_architecture.md`. Read `SKILL.md` after it, and `CHECKLIST.md` when you need the step-by-step order.

**You cannot hear.** The pipeline's numbers and `listen.py` are your ears. The first render is a draft.
Scripts execute decisions — you make them.

**Choose the choir for this piece.** Every vocal part names a `style`, an
`expression`, and a `role` (see `references/data/vocal-engine-data/styles.json`
for 8 styles, `expression/*.json` for 10 expressions, and `defaults.json`
`phrasing.role_profiles` for 6 roles), sets `voices`/`formant_scale`, and says
why that combination fits this brief. Never default to the same aah choir:
the same choir in every cue is a failure of direction, not a safe choice.
Record the choice and one rejected alternative in the sheet's `vocal_casting`
field; the preset's own `character` says who sings, how, and why.

> **Environment setup & verification:** Run `python scripts/setup_skill.py` to create `.venv/`, install Python dependencies, auto-install Rust/`wasm32-unknown-unknown` if missing, build both Rust engines (`musicgen_dsp_rs` into `.venv/` and `preview_dsp.wasm` into `mixer-ui/web/wasm/`; both carry the SFZ sampler `sfz_core`, the default SFZ engine and the browser preview's SFZ player), and download `sfizz_render` + SFZ libraries into `<skill>/libs/` (gitignored, no symlinks). Run `python scripts/setup_skill.py --check` to verify the environment. See `docs/installation.md`.

---

## 0. The stance: compose first, verify second

The engine is not a form to fill in. It can model instruments by physics, simulate a microphone array, play a
library recorded in a hall, build a hybrid that does not exist, choose a bar that is not 4/4 and a palette no
brief asked for. Most of the work below exists so that a good idea survives the render — not so that a bad idea
can pass a row.

So, out of the box:

0. **Plan it with the person first.** A new piece, section or part, or a change of what the music is, starts with
   their words: say the request back, ask at most five questions in everyday words (with choices), offer two or three
   directions, write `direction/plan.json` and wait for their yes (`references/workflow/intake.md`,
   `python scripts/plan_gate.py check <dir>`). Every save writes `direction/plan_sheet.md`: that sheet is what you show
   them, and it is required. `pipeline.py` refuses to render a project whose plan is missing, a draft, or changed after
   the yes, and the gate checks the master against the plan (`plan.approved`, `plan.length`, `plan.singing`). This
   holds for Claude Code, Codex and the mixer's co-pilot alike: there is one render path. The co-pilot works from the
   whole project (its `project_files` tool reads the plan sheet, research notes, presets and quality report) and the
   person sets how much it does alone (Suggest, Review, Ask, Auto in `docs/MIXER-UI.md`); in Review every change waits
   in a change set they apply. Two prompts are not a plan. A person who does not know music theory
   can still say "slower", "sadder", "more like this reference": the plan is how they find out what you understood
   before the render, not after it. A small edit (a level, a note, a swap) is yours to decide and state.
   The plan also asks which **output licence** the audio goes out under (all eight choices in plain words,
   `python scripts/project_manifest.py licenses`; suggest all rights reserved). It is their choice, never yours, and
   the audio is never AGPL by default: until they choose, the pipeline stops before rendering.
00. **A project is a folder with a valid `project.mgproj.json`** (`references/schemas/project.mgproj.schema.json`,
   checked by `python scripts/project_manifest.py check <dir>`). A folder with scores but no manifest is an older
   project: adopt it (`project_manifest.py adopt <dir>`) before you work in it, and do not treat `scores/*.json` alone
   as a project. Never edit the manifest's engine-written fields (`format`, `format_version`, `id`, the times) by hand.
1. **Have an idea.** One sentence about what happens, to whom, and one musical decision you would defend to a
   producer. If you cannot say what a listener should notice in the first ten seconds, you are not ready to write
   a note (`references/workflow/compose-first.md`, `composer_brief.json`). **Refine the raw request first:** distil the
   user's vague or fragmentary wording into a meaningful, checkable production brief (place, listener position, what
   must happen and must never happen, palette, delivery) and write that into the sheets — never paste raw chat text
   verbatim (`references/workflow/brief-reading.md`). State every assumption the refinement made.
2. **Write the music before the compliance.** Phrases, a hook, a density map, an ending. Then run the checklist.
   A piece written to satisfy the gate sounds like it (`references/workflow/compose-first.md`).
   **The craft foundation:** read `references/workflow/composer-page.md` whole before the first note (the tune, the
   bass and chords, form and contrast, orchestration, the ending, what makes a piece generic). The three musicology
   lessons in `knowledgebase/musicology/` (`harmony-counterpoint-and-form.md`, `orchestration-timbre-and-texture.md`,
   `rhythm-meter-and-world-traditions.md`) hold the voice-leading, register-spacing, motivic-development and
   rhythmic-tradition rules: look up the section the piece needs (`find_references.py`), not all three end to end.
   Before the arrangement, play the tune, bass and chords as a piano sketch and ask the person (`scripts/sketch.py`).
3. **Use the engine's depth when the piece needs it,** not to look thorough. A modelled `synth:` part, a
   `hybrid:` layer, a measured room, an odd bar, a library with the right room: each is a colour, and a colour
   that does not serve the piece is a distraction. Two instruments played well beat six played to fill a quota.
   Fx is the exception to "when it needs it": deciding fx for every stem and section is mandatory (see the fx
   constraint in §1) — a stem left dry is a decision with a `why`, never a default you forgot to think about.
4. **Treat the defaults as a starting point, not a verdict.** The shipped mix defaults were chosen so a piece
   does not have to fight them (§5.3a in the checklist): adaptive gain staging with a crest guard, no automatic
   carving, one room, per-role sends, no automatic resonator bed, no rest dip. Leave them alone unless a
   measurement or the brief asks for a change.
5. **Follow the plan's `experiment` level.** With `balanced` or `bold`, prefer the bolder choice when both are
   defensible: a safe 4/4 bed with a GM pad is a valid answer to a vague brief, and it is also the reason most cues
   sound alike. With `safe`, familiar choices done well are the right answer. Either way, say what you rejected and why.
6. **Ask where the answer is the user's:** what the piece is for and how it should feel (the plan, rule 0),
   duration, forbidden instruments, whether to add ambience or SFX, whether the sketch is the tune, and any
   relaxation of a row that matters to the piece (CHECKLIST.md §7 rule 20). Ask in everyday words, never in theory
   terms the person did not use first. The craft decisions inside an approved plan are yours to decide and state.

A green gate says the render is not faulty. It does not say the piece is good, and no row measures taste.

---

## 1. Constraints

These are not negotiable.

| Constraint | Rule | What enforces it |
|---|---|---|
| **The plan comes first** | A new piece starts with `direction/plan.json` written from the person's answers and approved in their words (`plan_gate.py approve --words "<their yes>"`), or skipped because they asked (`plan_gate.py skip --words "<their words>"`). An approval is invalidated by any later edit to the plan. Never approve a plan for the person, and never write notes, place parts or render a new piece while the plan is a draft. | pipeline stage 1c (no render without an approved or skipped plan), `plan.approved` (protected), `plan.length`, `plan.singing`, `preflight.plan`, `direction/plan_sheet.md`, the co-pilot's plan gate |
| **The project manifest and the output licence** | A project is a folder with a valid `project.mgproj.json`; an older folder is adopted first (`project_manifest.py adopt`). The output licence is the person's choice, asked in the plan step and recorded in their words; never pick one and never default to AGPL. | pipeline stage 1a (manifest) and the licence hold after stage 1c, `project.manifest` (protected), `license.output`, `scripts/schema_check.py` |
| **A recorded voice is agreed words, a preset and measured rows** | A voiceover, podcast, ad, dialogue or recorded vocal is a `voice:` part with a voice preset (`references/data/presets/voice/`). Its words are in `direction/script.json`, approved in the person's words before `voice_script.py place`; each voice names its release. Never judge a voice by ear you do not have: read the `voice.*` rows and `voice.report`, which say it in words. A dropped file's lane is a guess with a confidence; under 60 % ask the person. | `plan.voice`, `voice.script`, `voice.loudness`, `voice.music_difference`, `license.output`, `scripts/quality/voice_gate.py` (legacy: `scripts/voice_gate.py`), `references/instruments-and-vocals/voice-tracks.md` |
| Sound design stays in presets | Sound and space belong in `presets/`, notes in `scores/`, intent in `direction/`. Do not write synthesis, EQ, mixing logic or sound generation in a Python script. | the gate rejects it |
| Acoustic values are cited or measured | Do not guess formants, tuning, ranges or reverb times. Cite the knowledge base, a research note, or a measurement. | the gate rejects it |
| A failing gate row is a fact | Find its root cause (`scripts/rca.py`), then fix the score or the presets. Do not loosen a threshold, skip a row or suppress a failure. **The row's tier decides who may relax it** (`scripts/gate_tiers.py`): a tier-1 invariant cannot be relaxed by any profile or score, and the 17 tier-1 rows `rows.json` marks `"relax": "ask"` (the ones a bank, the engine or a codec can break) may be waived only by the user, recorded as `"waiver": true` by `gate_profiles.py relax --user-approved`. A tier-2 row may be relaxed or skipped with measured evidence, a written reason, and a root-cause verdict of `mismatch`. **If the fix would cost something very important to the piece** (the pressure the brief asked for, the declared figure, a deliberate dissonance), do not decide alone: ask the user (CHECKLIST.md §7 rule 20) before relaxing or waiving anything. | the tier map, `gate_profiles.relax_authority`, hard limits in code |
| Ambience and SFX only when asked | Do not add ambience (rain, wind, places) or one-hit SFX (`sfx:`/`env:`) unless the user asks for them. This is **not** the fx-engine rule: stem treatments (`fx_engine`, §1 fx row) are sound design the agent must decide for every project, not ambience. | follow exactly |
| MPE is per note, and SFZ says so | Per-note bends (`mpe` on a note) export only with `--mpe` (`scripts/mpe.py`). An `sfz:` track cannot play them: `mpe.problems` must say so, never fake it. Default MIDI export is unchanged. | `scripts/mpe.py`, `references/workflow/midi-mpe.md` |
| Pitch correction is recorded voice only | `pitch_correct` (natural or robotic) runs offline on a `voice:` part or a plain audio stem. It never runs on the modelled choir, whose notes are already on pitch, and never on speech. At strength 0 it is a no-op. | `scripts/fx_engine/pitchfx.py`, `voice.pitch_accuracy`, `references/sound-design/pitch-correction.md` |
| **Fx is mandatory, creative, and project-specific** | Every project carries a written fx decision for **every stem and every section** (the `fx_plan` in `STATUS.md`, step 4.9g): which stem gets which treatment, where in time (`start_s`/`end_s` from the sheet's sections and hits), and why. A stem that stays dry is written down as dry with a `why` (e.g. a `recorded_wet` library that already carries its room, or one corrective law already covering it) — never silently skipped. Every treatment the plan calls for is **authored for this project** as `presets/fx/<name>.json` (a chain preset with its own `character`, times taken from this piece's sections/hits, parameters tuned to this piece) or as an inline chain in the instrument preset shaped to the section. **A shipped chain (`references/data/presets/fx/`) is a starting point only: never place it verbatim.** Copy it, rename it, retime it from the sheet, restate its parameters for this piece, and record what you changed and what you rejected. Be creative: combine effects the ship list never combines, use `automate` for movement, and let the section's tension, register and hit structure choose the chain — the same `build_riser` defaults on every build are the generic answer this rule exists to prevent. Where a measured row (`realism.air`, `realism.sub_weight`, balance rows) or the written intent asks for a mixing technique, the same decision applies to the mix preset's `fx` table and `mastering.fx`. Fx never overrides the one-corrective-law rule: one brightness/saturator/attack law per part, and a recorded part gets no second room. | `scripts/fx_engine/spec.py`, `preflight.fx`, `presets.py validate`, the `fx_plan` in `STATUS.md`, `references/sound-design/fx-engine.md` |
| **A library preset is copied in before delivery** | Presets are read in three layers: shipped, then the user's library (`~/.config/music-generator/presets/<kind>/`, moved by `MUSICGEN_USER_PRESETS`), then the project, so a score names a library preset like any other and the project can still override it. A render that plays a library preset depends on a file outside the project: before the final render of a delivered piece, copy each one in with `python scripts/presets.py to-project <kind> <name> --project <dir>`. The library never takes a shipped name, and an fx chain from it still gets its `fx_plan` line. | `presets.py list` (origin column), `presets.copy_preset`, `references/workflow/preset-library.md` |
| **The grid and the comp are measured** | A modular-grid stem must stay free of DC offset (`grid.stability`), a container chain must not jump more than its `max_gain_jump_db` between layers (`fx.container_balance`), and a comped take must join without a step at the seam (`comp.seam`). Write the grid, the container layers and the comp regions so the rows pass; do not hide a jump behind a smoother. | the three rows, `scripts/mixing/grid_engine.py` (legacy: `scripts/grid_engine.py`), `scripts/containers.py`, `scripts/comping.py` |
| **Articulations, warp and takes are score JSON** | A part with an `articulation_map` writes the map's names in each note's `art` (an unknown name fails `preflight.editing`); a recorded clip is fitted to the beat with `kw.warp` markers, not with varispeed; alternative performances are `takes` with `comp_regions` (not `comp`, which is the compressor), and the part's `notes` are the comp written out. | `preflight.editing`, `preflight.clips`, [`references/workflow/articulations-warp-takes.md`](references/workflow/articulations-warp-takes.md) |
| **A part is placed on its patch's layers** | A recorded patch changes timbre at its `lovel`/`hivel` seams, so the written dynamics decide whether a part changes colour at all. Read `python scripts/sfz_layers.py <score> --project <dir>` before mixing a sampled section: a part inside one layer is silent about its own dynamic, and a part written either side of a seam zippers. `layer_span: "trim"` (the default when set) widens a part about its own mean until its extremes clear the nearest seam and pushes velocities off the seam; `"span"` rewrites the range and is a compositional decision, said in `STATUS.md`. A one-layer patch is a bank problem, never an EQ problem. | `sfz_layers.py`, `project_velocities`, the `[sfz] layer span` line, `realism.air` |
| **A preset's humanize block is the part's** | The renderer resolves track > instrument preset > score (`humanize_engine.config.resolve_track`) and records which won. A preset that carries a `humanize` block must not restate the score's values; an unknown key is an error. | `hz.resolve_track`, `humanize_source` in the render report |
| Soft vocal delivery is preset data, not a mix trim | Intimacy is consonant softness, level-coupled breathiness, interval-scaled portamento, a presence dip on loud moments, timing wander and phrase-final lengthening — all data in `references/data/vocal-engine-data/defaults.json` + expression profiles, shipped neutral so old renders are unchanged (`references/instruments-and-vocals/vocal-engine.md` §5c). Write `syl`/`breath` per note; they survive humanization. Do not soften past −10 dB of consonants or blunt every attack: that reads weak and muffled, not intimate. | `tests/test_vocal_soft_delivery.py`, `consonants.softness_db`, `dynamics.presence_dip_db` |
| A preset needs research first | Every instrument, vocal and culture preset cites knowledge base `id`s. | the pipeline blocks without a research note |
| No inline EQ or spatial values in a score | A score holds track names and notes; EQ and placement live in the presets. | separation is strict |
| No project-specific values in the engine | Every fix is general; never hardcode a project, track or piece name. | required for engine changes |
| One role vocabulary | A track's `role` is a function from `scripts/roles.py`. A synonym goes in `roles.ALIASES`, never in a second list; a module that branches on a role string imports it. | unknown role raises |
| The subject is declared | `piece_type` and `focus` say what carries the piece. Never delete the figure, the bed or the groove to get past `focus.declared`. | the gate row names what is missing |
| Intent words resolve | Every emotion, register, scene and tension word must resolve in `references/data/presets/intent/`; a word that resolves to nothing, or to two concepts of one kind, is an error. | `intent.py check` |
| A band the samples lack is not fixed by EQ | An EQ shelf scales what exists. If a part's samples hold nothing above 8 kHz, or no loud layer, say so and use a preset `family`/`air` treatment or a bank that has it (`soundbank_audit.py`). Never name a part in engine code: a preset declares its `family`, the engine reads the family's data. | `realism.air`, `realism.sub_weight`, `preflight.choir_layers` |
| **One corrective law per part** | A part gets one brightness law, one saturator and one attack shaper, never a family law and a stem-wide stand-in on top of each other. `scripts/treatment.py` resolves them: the family's law replaces the stem-wide one, a percussion part keeps its front, a recorded library gets none, and the stem is level-matched afterwards so the treatment changes colour, never where the part sits. | `treatment.plan` / `treatment.apply`, the `[treatment]` line each render prints |
| **3D is opt-in, and each output gets the decode made for it** | `master.wav` is always the loudspeaker decode (`immersive.stereo_decode: "speakers"`, with the height cue on `immersive.speaker_height_cue`); the head filter runs only for the headphone deliverable. There each placed part is head-filtered by its own choice (`binaural` true/false with a `binaural_why`, chosen by the agent per part with its placement; a trajectory always is); only an older project with no choice falls back to `immersive.binaural_off_roles`; a part with its own head-filtered room skips the shared reverb. The ADM file carries its room as a 4+4 DirectSpeakers bed with `absoluteDistance`, loudness is measured on a 4+5+0 render, and IAMF asks players for binaural on headphones. | `preflight.spatial_3d`, `mix_engine/placement.head_filtered`, `spatial_engine/adm.py`, `spatial_engine/iamf.py`, `adm.loudness` |
| **A spatial route never costs the mix its bass or its theatrical treatment** | A headphone deliverable keeps its bottom octave out of the head filter (`immersive.bass_head`: LR4 at 120 Hz, one band in both ears, its own gain - US10503461B2 states the same crossover as binaural metadata), runs the shared `theatrical` block, and goes through the master chain **without** its mid/side width (width on an ear pair moves the image). One route - `hrtf` or `analytic` - serves the whole piece; a per-track silent fallback is forbidden (`immersive.hrtf.fallback`). The measured head set is named in the report and compared with `scripts/headsets.py`, not assumed. | `spatial_engine/bass_head.py`, `spatial_engine/master.binaural`, `mix_engine/placement._binaural_route`, `imm.head_bass`, the `[spatial]` and `[master] binaural` lines |
| **An ambisonic master is delivered rotatable, and a head set's symmetry is a decision** | An AmbiX deliverable carries `immersive.rotation` (Wigner-D, `spatial_engine/rotate.py`, self-test in the suite) so a player can turn it and a 360 shot can be authored. A binaural piece says whether its head set was symmetrised (`immersive.hrtf.symmetrise`): a dummy head puts a centre 1.6 dB off-axis and a mix bus cannot afford that, so a new piece turns it on and a render made before it stays bit-identical until it does. | `feature` rows, `python -m spatial_engine.rotate --self-test`, `scripts/headsets.py measure` |
| **A field is treated as a field** | Dynamics on an ambisonic master run on the whole field (`immersive.field_dynamics`: gain from the omni channel, applied to every channel), never per speaker, so a compressed source does not move. A truncated-order headphone decoder may restore the head set's interaural coherence (`immersive.hrtf.covariance_constraint`), a speaker decoder may split into basic and max-rE bands (`immersive.decoder_bands`), and a foreground part may skip the field and go straight through the head set (`spatial.render: "direct"`). Each is a preset decision, off by default, and the report says which ran. Where a source was placed and where it is heard are compared with `scripts/spatial_map.py --expect`, not assumed. | `tests/test_spatial_python.py`, `python scripts/spatial_map.py <ambix.wav> --expect=az,el`, [docs/SPATIAL-CORE.md](docs/SPATIAL-CORE.md) |
| **A plugin extends the engine; it is installed by the user** | An effect, analysis or panel the engine does not have can be an MGP plugin (`plugins/<id>/plugin.json`, [docs/PLUGINS.md](docs/PLUGINS.md)) instead of an edit to the engine: a processor is chained as `{"type": "plugin:<id>", ...}` and checked like a built-in effect. A plugin is code that runs with the user's permissions: never download, install or copy one in without the user's yes, never turn on a plugin or add a plugin folder in the manager without the user's yes, and never write a plugin to get around a rule in this table (sound design still lives in presets). A plugin with `corrective_law` is that part's one law of its kind. Only parameters marked `automatable` move in an `automate` block or an `fx.<i>.<p>` lane. A changed plugin from an added folder stays off until the user accepts it (`plugin_updates.py`); never accept for them. A printed preview (`live_fx.py`) is for listening only, never the render. | `python scripts/plugin_host.py check`, `tests/test_plugin_host.py`, `tests/test_plugin_pack.py`, `preflight.fx` |
| **A VST3 or CLAP plugin comes from the open-source catalog or the user's own disk** | A track may be `"instrument": "vst3:<id>"` or `"clap:<id>"` and a chain may hold `{"type": "vst3" \| "clap", "plugin": "<id>[/<bundle>]", ...}` ([docs/PLUGINS.md](docs/PLUGINS.md#open-source-vst3-and-clap-plugins)). Pick only ids in `references/plugins/open-source-plugins.json` (the user asked for these to download on demand: official release, SHA-256 checked, never an installer run) or a `path` the user gave; never add a catalog entry, change a checksum, or download a plugin from anywhere else. Read the parameter names first (`clap_host.py params`, `vst3_host.py params`), never guess them. Give every plugin part a `state` file so the render is repeatable, and say the plugin's licence when it is chosen. A part's sound design still lives in its preset and its `fx_plan`; a plugin is a sound source, not a way around a rule here. | `python scripts/plugin_fetch.py check`, `tests/test_plugin_fetch.py`, `preflight.fx` |
| **An object is a preset decision that every format keeps** | Size, spread and importance are written once, in the part's `spatial.object`, never per format. The ADM file carries them as BS.2076-3 elements and folds the least important objects into the bed when the target has `max_objects`; the speaker and ambisonic renders spread the part over its size; the plain stereo master reads them through `stereo_cues` (a height band by elevation, a wider and decorrelated pair for a large object). A hit is made bigger by the room around it going quiet (mix preset `impact`), never by a louder hit, and a phone or night copy is its own output (`stereo_mobile`, `stereo_night`), never a squeezed main master. One IAMF file serves every room: the 7.1.4 bed in four layers (stereo, 3.1.2, 7.1.2, 7.1.4), each under the ceiling and decoded back before delivery. Every number is a starting value until the listening calibration. | `preflight.object`, `AdmBus.fit`, `loud.anchor_ratio`, `realism.hit_contrast`, `iamf.layers`, `tests/test_stereo_cues.py`, `tests/test_impact_dynamics.py` |
| **A recorded part is not re-roomed** | A library recorded in a hall already holds its room: a track the engine resolves as `recorded_wet` sends less to the project space, keeps its recorded stereo pair, and skips the one-layer SoundFont laws; a track resolved `sf2_dry` runs exactly as it did before. Say in the report which profile each part got. | `scripts/part_profile.py`, the `recorded_wet` numbers in `mix_defaults.json`, the `[mix] project mode` line |
| A part plays one note per key unless its engine is told otherwise | Round robin, a key-off, a slurred join and microphone sets are declared in the piece's `presets/performance/` and delivered by the part's engine: a bank carries them as banks the builder laid out (`<bank>.features.json`), a modelled instrument as `takes` of the same physics and as joined notes. A model has no key-off sample and no *recorded* microphone set: say so, never fake it. What a model does have is microphone *positions*, which are acoustics: `performance.mic_array` simulates them and is always reported as a **simulated** array, never as a recording. A feature is inert until the engine can deliver it. | `bank_performance.validate` and `presets.py validate`, `preflight.performance_features`, the bank's `.features.json`, `soundbank_audit.py` |
| The emotion arc is declared, from the brief and the research | Every project declares `presets/gate/chem/emotion_arc.json`: a refined, meaningful brief distilled from the user's raw request (never vague chat wording pasted verbatim), the research notes it rests on, and the emotion words each section carries (step 4.10). Words come from `references/data/presets/intent/`; valence and arousal are read from `valence_arousal.json`, never typed. A flag is answered in the notes, never by editing the arc or a threshold | `emotion_trace.load_arc`, the pipeline's `[WARN]`, `section_emotion` in `arc_report.py --emotion` |
| A piece is directed, not generated | The craft pass (4.9) is written before the first note and reviewed after the render (9.4e). A green gate is not the review: a flat density, a copied bar, two competing leads or a blend that is a medley passes the gate and fails the director. | the written review in `STATUS.md`, `references/workflow/director-craft.md` |
| **Custom instruments are primary** | For an instrument that `knowledgebase/world_instruments_db.json` lists as `native_instrument_2` or `waveguide_required`, play the modelled `synth:<id>` (scaffold it: `python scripts/helpers/validate_world_instruments.py --scaffold <id>`) through its simulated mic array, and use a GM program or an SFZ patch only as the fallback or as a layer under it. A `closed_loop_future` entry is played by its approximation and says so in the report. Say which backend played every part. | `validate_world_instruments.py`, `instrumentation.parts[].why` in the sheet |
| **An invented instrument is declared and layered** | An instrument that does not exist is a `hybrid:<name>` (a model layer and an SF2 layer in one stem, `scripts/rendering/hybrid.py`) or an `instrument/2` preset marked INVENTED in its summary and notes, with the physics of each layer cited and its numbers called starting values. Never present one as a real instrument. | `hybrid.problems`, `presets.py validate`, `project_gate.track_problems` |
| **A room is declared once** | A space's decay may come from `room.rt60`, from its `geometry` (Eyring over box, materials and `absorbers`), or from a measured IR — and the numbers must agree. A space with a geometry builds the shared stereo bus's IR from that box (image taps, per-band Eyring decay, the tail at the mixing time), so the stereo and binaural masters sit in one room; `mix.room_rt60` and `project_gate.space_acoustics_warnings` measure the agreement. Scattering is a material property (`materials` `scattering`, ISO 17497-1), not a preset switch. A space with `engine: "physical"` (or a non-box `shape`, `physics`, `coupled`) is a room of any convex shape with built materials and a ray-traced decay (`references/spatial/room-engine.md`); its `room.rt60` is its traced mid-band T30. | `spatial_hrtf/room.eyring_rt60`, `mix_engine.dsp_utils.make_ir`, the `mix_room_rt60` row |
| **An ambience, a biome and an effects part are stems** | Every environment track renders its layers, scenes or biome sources as parts, and every `sfx:` track renders each of its hits as a part (`hitNN`, `kind` `sfx_hit`, with the note index, the effect and the label). Stage 4 writes them to `stems/components/<track>__<part>.wav` with `components.json` (track, place, start; a hit's start is its onset in the piece). The mix still uses the summed stem; the parts are what a project edits (a DAW export puts an effects part's hits on one track as clips). Never let a layer or a hit exist only inside the mix. | `environment.render_environment_parts`, `render_natural` (sfx branch), `scripts/env_parts.py`, `pipeline.stage4_render_stems` |
| **The palette is chosen, not inherited** | Run `python scripts/palette.py --suggest "<the brief>"` before the first note, then choose what the piece needs and write each part's `why` plus the instruments you weighed and rejected. The palette matters more than its headcount: aim for real variety (a third of the parts custom is a good target, four different instruments is a common start, not a floor: a duo can be the right answer), and never open with a default General MIDI band. GM is the fallback or a layer, never the default. | `feature.palette` (tier 3, advisory), `palette.report` |
| **The bar is chosen, not inherited** | Before the first note the sheet's `meter` block carries the bar, a real `why` and the bars you weighed and rejected (`meter.considered`); the candidates come from `python scripts/meter.py --suggest "<the brief>"` (step 4.9d). Choose from what the brief asks the body to do — a chase leans in 7/8 or aksak 9/8, a ritual sways in 6/8 or 12/8, an unresolved threat takes 5/4, a waltz turns in 3/4 — and write the grouping (9/8 as 3+3+3 or 2+2+2+3, 4/4 as 4 or 3+3+2), because the performance layer accents the groups. Default to *not* 4/4 — but 4/4 is a legitimate choice when the pulse is the subject (a groove, a march, a loop, a club cue, a hit on the downbeat, a pop hook), and it is the wrong reason to avoid it that the rule names, not the bar itself. | `feature.meter` (tier 3, advisory), `meter.decision_problems`, `meter.accent_at` |
| **A meter change is a plan, and polymeter is declared** | When the form changes air, the score carries a `meter_plan` at section turns (`[{at_beat, num, den}, ...]`); the humanizer, the bar map and the exports read it, so a 9/8 bar is accented on its three groups, not at `t % 4`. A part played against the piece's bar declares its own `meter` (`[num, den]`) on the track: that is polymeter, and it needs an anchor — at least one part keeps the piece's bar/timeline — plus cycles that re-align often enough to be heard as a pattern (6/8 against 9/8 = every 2 bars; 4/4 against 9/8 = every 8). Two long odd cycles (7/8 over 9/8 = 63 beats) are not polymeter, they are a phase that sounds like a mistake. The layers may disagree rhythmically, never harmonically. | `scripts/meter.py` `position`/`accent_at`/`bar_map`, `render_natural._meter_for_track`, `feature.meter`, `tests/test_meter_performance.py` |
| **A repeat is not a return** | A motif that returns is developed (a plan from `references/data/presets/development/plans.json`, or the project's own), not copied. The plan is written in STATUS.md and the return is measured. A part that repeats by design (a clock, a pedal, a groove cell) is listed in the brief's `copy_ok` and is not a defect. The later returns of a bar are varied, not pasted: `scripts/variation.py vary` at the level the person chose for when the tune comes back (`plan.returns`); the parts that repeat on purpose go in `direction/variation.json` `keep_exact` (`references/scoring/theme-variation.md`). | `feature.theme`, `feature.form`, `variation.repeats` |
| **An instruction is not a quota** | A number in this file (a count of parts, of bars, of rejected alternatives, of attempts) is a starting point for a decision. Meet it when it serves the piece; when it does not, write down why in `STATUS.md` and choose the music. Never add an instrument, an odd bar or a modulation to satisfy a count, and never remove one to satisfy a row. | the written reason, the director's review |
| **Tension is written, not hoped for** | A section the brief needs tense is declared in `direction/notes.json` with its `tension` and the device that makes it tense (a cluster, a minor ninth, a tritone pedal, a polychord, an octatonic cell), and every instrument's notes are written there as pitches. A tense section written as triads fails before the render. In a declared tense section `harmony_fit` keeps the clash and the roughness ceiling does not judge it; a calm section is judged as before | `notes_plan.py check`, `preflight.notes_plan` |
| **A library instrument is named, not guessed** | On VSCO 2 CE (and any library preset with `instruments`), a part names its instrument and writes an `art` per note; the patch per articulation, the sampled range and the playback defaults come from the library preset. Never guess a patch path | `sfz_render.expand_block`, `notes_plan.py check` ranges |
| **Hollywood stage is preset-driven (`sfz`, `hybrid:`, `spaudiopy`)** | For orchestral/cinematic cues, prefer free SFZ libraries (`vsco2_ce`, `vpo`, `sso`) or `hybrid:` presets (`hollywood_strings`, `hollywood_brass` using `vel_xfade`/`env_mode`) over bare 1-layer SF2. `sfizz_render` is the default SFZ engine: if missing, run `python scripts/setup_skill.py` or `python scripts/sfz_libs.py engine` (do not silently fall back to `sfz_py`). **Shared skill-local `libs/` (no symlinks):** `sfz_libs.py` and `gatepanel.py` automatically search `<skill>/libs/sfz` and `<skill>/libs/engine` after `<project>/libs/`, so downloading once into `<skill>/libs/` shares across all projects without symlinks or junctions. Place sections with `mix_preset: "hollywood_stage"` (`stereo_stage` via `spatial_hrtf`/`spaudiopy` + `hollywood_seating`), never hardcoded track names or pans in Python. | `setup_skill.py --check`, `mix_engine/stereo_stage.py`, `references/instruments-and-vocals/hollywood-scoring.md` |
| **Film cues: whole orchestra or a reason** | `references/workflow/film-orchestra.md` and `presets/orchestra/film_orchestra.json` give the families, sizes, seats, voicings and doublings. `preflight.film_sections` warns (never fails) when strings, woodwinds, brass or percussion are missing, unless `sections_omitted` names it with a reason. | `scripts/media/film_sections.py` (legacy import: `scripts/film_sections.py`) |
| **Every score chooses its microphones** | `mics: {rig, why}` names a `mic_rigs` preset (Decca tree, outriggers and spots in metres on `scoring_stage`), or `mics: false` with `mics_reason`; a track can opt out the same way. The orchestra always sits on the stage; the story's place is environment and sound design. Hybrid and invented instruments get their own spot by default; electronic parts get none. A missing `mics` warns (old projects keep the stereo path); `CHOOSE`, an empty `why`, a missing reason or an impossible number fails. | `scripts/mics_gate.py`, `scripts/mix_engine/mic_rig.py`, `references/spatial/mic-rigs.md` |
| **A part's movement is written in the score, in beats** | A swell into a section, a ride under the lead, a send thrown open at a phrase end, an effect that rises through a build: these are the score's `automation` block (`gain_db`, `pan`, `send`, `mute`, `send.<bus>`, `fx.<i>.<param>` on any effect, `inst.*` on synth parts, and `bus:<name>` / `master` owners; every path is in `scripts/params.py`), anchored to bars and sections, shaped (`exp` to arrive, `s` to ride, `step` to cut). The static balance stays in the mix preset and the playing stays in the notes (velocity, CC): a lane never fixes a part that is too loud everywhere, and never stands in for a dynamic the player should make. Few parts move at once, so the move reads. | `preflight.automation`, `preflight.budget`, `scripts/params.py`, `scripts/automation.py`, `references/mixing/automation.md` |
| **The form is changed as whole sections** | A cut, a repeat or a new order is one operation on a section of `plan.sections`, moving every part, lane, hit, marker, tempo and meter point inside it together (`scripts/score_ops.py`, or a right-click on the section in the mixer). Never cut or paste bars part by part. Then the composer's part: rewrite each join (the cadence into it, a note cut short, the energy arc), develop a copied section so the repeat is a return, and update the sheet's seconds. | `preflight.markers`, `scripts/score_ops.py`, `references/scoring/form-edits.md` |
| **Do not fight what the defaults already do** | The engine already stages gain per role with a crest guard, keeps one room, sends per role, and leaves auto-carve, the resonator bed, the second stereo room and the rest dip **off** on purpose. Turning one on is a decision with a reason in the preset, said in the report. | `references/data/mix_defaults.json` `_provenance`, `python scripts/mix_schema.py --defaults` |

---

## 1b. Compose first (read this before the checklist)

The checklist protects the render; it does not write the music. A piece written to satisfy the gate sounds like it.
So the music comes first and the compliance work follows it (`references/workflow/compose-first.md`):

1. **One page, before anything else:** `<project>/direction/composer_brief.json` — the idea in one sentence, the hook
   (track, bar, shape), the form, the orchestration, the bold choices (choice, why, where in the score — three is a
   good number, one is enough if it is the right one), and the generic version of this brief that the piece is not.
   `python scripts/composer_brief.py check <project>`.
2. **Write phrases, not note loops.** A motif is degrees + rhythm, developed with operations, with a dynamic line
   (`scripts/phrase.py`); an accompaniment figure is an idiom realised over a chord plan and varied on every repeat
   (`scripts/idioms.py`, `references/data/presets/idioms/`). Try several developments of the hook and keep the best few
   (`scripts/candidates.py`), then choose and say why; land a development on the harmony under it
   (`scripts/harmony_fit.py`). Every number these tools use is data (`references/data/presets/composition/`).
3. **Check the realisation:** `composer_brief.py check <project> --score <score>` — the hook is where the brief says, and
   no part repeats more than half its bars exactly unless the brief lists it in `copy_ok`. Stage 2 runs the same check on
   every render as `preflight.composer_brief`. Then vary the returns: `variation.py vary <score> --project <project>`
   rewrites the later exact copies of each part at the plan's level, and `variation.repeats` checks the tune.
4. **Write the notes of every instrument** in `<project>/direction/notes.json` (`scripts/notes_plan.py`,
   `references/workflow/arranging-for-tension.md`): sections with a declared tension and the device that carries it,
   one part per instrument with its real pitches and articulations. `notes_plan.py check` must pass before
   `notes_plan.py build` writes the score.
5. **Real sources where they exist.** A space that has a measured impulse response declares it (`room.ir`, with source and
   licence); `references/data/ir_catalog.json` catalogues 134 free space IRs (Conner's IR Library, MIT) with measured T30
   and per-octave decay (`references/spatial/measured-rooms.md` §1c); a modelled solo part can be a `spectral/1`
   instrument analysed from recordings (`scripts/spectral_model.py`); every other part plays its General MIDI program or
   its own model.

6. **Then decide how the mix moves with the form.** Once the notes are right, mark where the engineer's hand
   would move: which part swells into the arrival, which bed steps back while the hook speaks, which phrase end
   opens into the room, what rises through the build and falls on the drop. Write those as `automation` lanes
   anchored to bars and sections (`references/mixing/automation.md`), one gesture per moment, and say in
   `STATUS.md` why each one is there. A piece with no lane is fine when nothing in the form asks for one.

7. **When the form has to change, change it as whole sections.** A brief that runs long, a payoff that comes late, a
   hook that never returns, a recut: delete, copy or move the section with `scripts/score_ops.py`, then do the
   composer's part at each join and develop any copy (`references/scoring/form-edits.md`). Name the cue points the
   form does not (a picture cut, a line of dialogue) as `markers`, and put the `loop` on the passage under revision.

Then the checklist, in order. The research, the sheet and the gate are where the brief is tested, not where it is made.

---

## 1c. SFZ: what the engine plays (A0, docs/plans/sfz-parity-00)

- **No SFZ 1 vs SFZ 2.** This engine does not distinguish SFZ v1 and v2 patches; one parser plays both, and the
  version is never a reason to refuse a patch. Version-specific behaviour is named per opcode, never per patch.
- **A new knob is registered.** Any new sfz block key goes in `BLOCK_KEYS` in `scripts/sfz_render.py` first, and
  `preset_schema.register_fields` reads it from there (A0). A knob that exists in code but not in `BLOCK_KEYS`
  does not exist for the guides, the schema or a validator.
- **Measure before you add.** The opcode report (`python scripts/sfz_libs.py opcodes <library>`, one log line per
  patch render) says which opcodes a library carries that the engine does not play. Implement in the order it
  prints: `fil_veltrack`/`fil_keycenter`, CC gain, envelope stages, LFOs. `references/instruments-and-vocals/sfz-opcode-status.md` is the generated table; each row names the PR that adds it.
- **A skipped opcode is cheap, a played one is not.** A patch that uses an unplayed opcode renders with the wrong
  timbre (less than 25 % wrong, one filter/pan/LFO on one region). Implementing an opcode wrong costs percentage
  points on every patch that carries it. When in doubt, leave it skipped and let the report say so; when you add
  one, prove it against sfizz with `scripts/sfz_conformance.py` (tolerances: level ±1.0 dB, band energy ±1.5 dB,
  centroid ±5 %, onset ±2 ms, release ±10 %). Conformance runs against a fixed probe score, never against the piece.
- **Conformance is about the engine, not the project.** `scripts/sfz_conformance.py` renders its own probe notes
  and compares this engine with the reference per note. It never reads the project's scores, and a project gate
  never reads a conformance result.

---

## 2. Workflow, in order

The full order — every step, command and threshold — is `CHECKLIST.md` §2, moved there verbatim
from this file. Keep `<project>/STATUS.md` ticked as you go. The shape is:

| Phase | What it decides | The one command that gates it |
|---|---|---|
| 0 Preparation | what kind of request this is | `references/workflow/brief-reading.md` |
| 1 Understand & plan | the person's plan in everyday words, approved by them | `python scripts/plan_gate.py check <dir>` |
| 2 Setup | the project manifest, its own gate profile and mix preset | `python scripts/setup_project.py --new-project <dir> --title "<Title>"` |
| 3 Research | idiom, bank limits, performance, space, emotion words | `python scripts/lessons.py find "<brief>"`, then `research_kb.py` |
| 4 Direction sheet | the direction, craft pass, harmony, development, meter, palette, emotion arc | `composer_brief.py check`, `emotion_trace.load_arc(<dir>)` |
| 5 Presets | instruments, family, bank, space, mix, performance | `python scripts/presets.py validate --project <dir>` |
| 6 Gate profile | the piece's own profile (never a shipped one) | `python scripts/gate_profiles.py new <name> --from <closest> --project <dir>` |
| 7 Score | notes, roles, no inline EQ | `python scripts/preflight_lint.py <score> <dir>` |
| 8 Render & iterate | certify, or find the cause of a failure | `python scripts/pipeline.py <score> --project <dir> --max-attempts 5` |
| 9 Deliver | versions, tags, low end (advisory, `low_end_check.py`), arc, expression, director's review, lessons | `python scripts/helpers/version_manager.py list --project <dir>` |

Three rules survive the move because they are not procedural:

- **One change at a time.** A failing row is measured (`rca.py`) before anything is edited; a row whose verdict is
  `mismatch` is relaxed through `gate_profiles.py relax`, never retried blind.
- **Five attempts that do not lower the FAIL count stop the loop.** Write the failure log and the verdict in
  `STATUS.md`, report, and ask. `gate_guard.py` enforces it.
- **A green gate is not the review.** Run the arc, expression and director's reviews and say what was not heard.

---

## 3. Read table

Look up what the request needs before Phase 4: the table lists where things live, and the finder below says which sections to open. The table is `CHECKLIST.md` §3 (with
`§3b` for the SFZ path, `§4`/`§4b`/`§4c` for electronic, cinematic and structural specifics, and `§5`–`§12` for SFZ
orchestra, gate profiles, focus/intent, the rules for every piece, the self-check, film, the video mixer, the
humanize engine and libraries).

The one line worth keeping here: `python scripts/find_references.py "<the brief in plain words>" --top 5` — read only
what it returns, and inside those files only the sections it names.

---

## 4. Electronic / EDM, 4b. Cinematic, 4c. Musical structure

`CHECKLIST.md` §4, §4b, §4c. Each holds the specifics that matter for that kind of cue; read the
one that matches the brief, not all three.

---

## 5. SFZ orchestra (only when requested)

`CHECKLIST.md` §5, and the SFZ path's own table there (§3b): one patch per articulation, the
controller matched to the patch family, a written dynamics arc, and no claim of vibrato, glide or pedal the path
cannot send.

---

## 6. Gate profile selection, 6b. Focus and intent

`CHECKLIST.md` §6 and §6b. A project renders on its **own** profile; `piece_type` names it, and
`focus` says what carries the piece.

---

## 7. Rules for every piece

`CHECKLIST.md` §7 holds all 24. The ones an otherwise good piece most often breaks:

1. **Modular** — presets, scores and direction stay separate.
2. **Research first** — no instrument, vocal or culture preset without cited research.
3. **One hero** — beds below the lead, and rests between phrases.
4. **No machine-gun** — no identical bar blocks, and a written velocity that never moves is an arranging fault.
5. **Gate failures are facts** — measure, fix the material, and ask before relaxing a row that matters (CHECKLIST.md §7 rule 20).
6. **Faithful reporting** — say what was and was not checked; nothing was heard unless `listen.py` ran.
7. **Mix decisions in presets** — change the project's preset, not `mixer.py`, and not the shipped defaults for one piece.

---

Routing is a graph (`references/mixing/routing-graph.md`): a part or a bus may send to any aux or group, buses feed
buses (pre or post their level), and any effect may be keyed by a part or a bus; `render_plan.problems` refuses only a
loop or a name that is not there. Use it when the piece needs it; there is no cap to design around.

## 8. Self-check before the reply

Answer the boxes in `references/workflow/self-check.md` yes/no in `<project>/STATUS.md`, and list in the reply what
was not checked.

**Critical boxes (often skipped):**
- [ ] `pipeline.py` ended with **0 FAIL** (every WARN listed with its cause)
- [ ] Ran `listen.py` OR said ears did not run
- [ ] `presets/gate/chem/emotion_arc.json` is filled from the brief and the research, and every `section_emotion`
      FLAG is reported with what was done about it
- [ ] The director's second review is written: what a producer would change first, and what was not measured
- [ ] The plan was approved (or skipped) in the person's own words, `direction/plan_sheet.md` shows it, and the sketch
      was played to them
- [ ] `python scripts/music_critique.py <score>` was read: the hook comes back changed, one peak past the middle,
      phrases land, the bass moves, each section changes something, the ending lands
- [ ] The listening questions were put to the person, and what they liked went into `scripts/taste.py`

If a box is no, fix it or say which step was skipped and why.

---

## 9. Film, 10. The video mixer, 11. The humanize engine, 12. Libraries and creative agency

`CHECKLIST.md` §9–§12. They hold the cue/phases/presets/gate detail for scoring to picture, the
module ownership of the video mixer and the humanizer, and the library rules (a licence must be read before a
download; a custom model is verified with `model_check.py`; a hybrid is declared INVENTED). The creative-agency page
is `references/workflow/creative-agency.md`. A section part (violins, horns, celli) renders as several players: the
track's `ensemble`, else its instrument preset's, else the family default in
`references/data/presets/sections/sections.json` for a section on a one-player sample (`scripts/section_feel.py`
shows which and why; `"ensemble": false` keeps one player). Author any preset kind in its JSON box: its folded guide (`for_an_ai`, ignored on Apply) lists the fields and the kind's strictness (`references/workflow/preset-library.md`).
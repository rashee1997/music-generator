---
name: music-generator
description: Generate procedural music for scenes, videos, games, and custom pieces. Use when asked for soundtracks, underscore, jingles, loops, music under voice-over, themes, instrument cloning, mixing/mastering, or when music sounds robotic/flat/off-mood. Creates projects with research, direction sheets, custom presets, declarative scores, renders via pipeline.py with quality gates until passing.
license: AGPL-3.0-or-later. See LICENSE.
metadata:
  author: rasheedh
  version: "1.0"
allowed-tools: Read Write Edit Glob Grep Bash
---

# Music Generator

A procedural music generation system that creates original music through a strict, measurable pipeline. All decisions are made by the agent; scripts execute them. The pipeline uses objective measurements and quality gates rather than subjective guessing.

## When to Use

Use this skill when:
- Creating original music for video, games, ads, podcasts, or voice-overs
- Generating soundtracks from mood descriptions (e.g., "tense cinematic build-up", "calm lo-fi")
- Cloning instruments from recordings
- Mixing or mastering existing stems
- Scoring to video with cuts/dialogue
- Fixing robotic, flat, or unbalanced music
- Working with specific cultural styles (Carnatic, Arabic, African, East Asian, etc.)

## Vocal casting: choose the choir for this piece, never reuse one

The vocal engine offers 8 styles (`references/data/vocal-engine-data/styles.json`),
10 expression profiles (`references/data/vocal-engine-data/expression/*.json`),
and 6 roles (`phrasing.role_profiles`). Every vocal part in a score names a
`style`, an `expression`, and a `role` (plus `voices` and `formant_scale`), and
says *why that combination fits this brief*. A piece that uses the default aah
choir for every cue is a direction failure: the agent looks at the brief's
place, language and energy and picks the choir the brief asks for (a monastery
for a cavernous ritual, a devotional swell for a temple dawn, a hollow hum
for a desert night — never the same swell in a different key). Record the choice
and one rejected alternative in the sheet's `vocal_casting` field; the shipped
preset's own `character` says who sings, how, and why. The gate measures the
mechanics of whatever was chosen; it does not measure taste, and a green gate
does not license the same choir everywhere.

## Stance: compose first, verify second

The engine is deep (physical models, simulated microphone arrays, recorded libraries, hybrid instruments, any bar,
any palette) and the rules exist so a good idea survives the render, not so a bad one can pass a row. Read
`AGENTS.md` section 0 before this: have an idea, write the music, then run the checklist in
`CHECKLIST.md`. A number in the rules (parts, bars, rejected alternatives, attempts) is a
starting point for a decision, never a quota: meet it where it serves the piece and write down why where it does
not. A green gate says the render is not faulty; it never says the piece is good.

## Quick Start

Run from the skill directory with its virtual environment:
- Windows: `.venv/Scripts/python.exe`
- Unix: `.venv/bin/python`

First-time setup: see [`references/workflow/setup.md`](references/workflow/setup.md).

## Workflow

Follow these steps in order. Never skip steps. **Step 0 is mandatory and is not optional:** never scaffold blind.

| Step | Action | Output | Check |
|---|---|---|---|
| 0 | **Lessons first** | `python scripts/lessons.py find "<brief>"` + `python scripts/find_references.py "<brief>" --top 5`; read `lessons/render-faults.md`, `lessons/mixing.md`, `lessons/spatial.md`, `lessons/arrangement.md` sections; write ids in STATUS.md. Declare backend (VSCO/SFZ recorded_wet vs SF2 sf2_dry vs synth:) and resolve listen.py = measurement-only. See [`references/workflow/lessons-first.md`](references/workflow/lessons-first.md) | STATUS.md opens with lesson ids + backend table |
| 0b | **Ask, plan, get a yes** (new piece, section or part) | Say the request back; ask at most five questions in everyday words, with choices; offer two or three directions; write `direction/plan.json` (`python scripts/plan_gate.py new <dir>`, `show <dir>`) and wait for the person's yes, recorded in their words (`plan_gate.py approve <dir> --words "..."`, or `skip` when they ask). Every save writes `direction/plan_sheet.md`, the plan in everyday words: show that sheet to the person. The pipeline will not render a project without it: stage 1c stops with no plan (it writes a draft plan and sheet), a draft plan or a plan changed after the yes, and the quality gate's `plan.approved`, `plan.length` and `plan.singing` rows check the master against the plan and are recorded on the sheet. The mixer's co-pilot goes through the same gate, in every autonomy mode (Suggest, Review, Ask, Auto; `docs/MIXER-UI.md`). Ask which **output licence** the audio goes out under: offer every choice in plain words (`python scripts/project_manifest.py licenses`: all rights reserved, CC BY 4.0, CC BY-SA 4.0, CC BY-NC 4.0, CC BY-NC-SA 4.0, CC BY-ND 4.0, CC BY-NC-ND 4.0, CC0), suggest all rights reserved, and never choose for them; their answer is the plan's `output_license`, and their approval copies it into the project manifest. Read their taste first (`python scripts/taste.py show`). See [`references/workflow/intake.md`](references/workflow/intake.md). A small edit needs no plan. | `python scripts/plan_gate.py check <dir>` passes; `direction/plan_sheet.md` shows the yes; stage 1c prints `[PASS] plan` |
| 1 | **Create project** | `python scripts/setup_project.py --new-project <dir> --title "<Title>" [--genre orchestral|rock_band|hiphop|jazz_ensemble|world_percussion|game_loop|dance|ambient|cinematic]` (`--genre` makes the project gate profile extend a shipped genre profile; `--media game|film` seeds the register and loudness of a game or film-scene score from `references/data/media/` (see `python scripts/media_profile.py`); add `--ambience` only if requested; `--new-film <dir> --fps 25` for a reel) | Project structure with `project.mgproj.json` (the project manifest), direction/, presets/, scores/, out/, reports/, STATUS.md |
| 2 | **Research** | `python scripts/research_kb.py <dir> --topic "<topic>" --tags <tags>`. Add web sources via TinyFish (see the `use-tinyfish` skill). For ambience/effects, use `--sounds` and document real references with licenses/measurements. | `reports/research_<topic>.md` with KB citations and sources |
| 2a | **Lessons** | `python scripts/lessons.py find "<brief and expected hard parts>"`; on any failing row `lessons.py suggest --log <log>` before changing anything; after a fix `lessons.py update|add` (CHECKLIST.md rule 22) | The lesson ids you applied |
| 2b | **Load references** | `python scripts/find_references.py "<the brief in plain words>" --top 5`. Then open only the files it returns, and inside them only the sections it names. | The list of files you will actually open, and why |
| 1b | **Compose first** (after the research, before the sheet) | Read [`references/workflow/composer-page.md`](references/workflow/composer-page.md) whole, then write `<dir>/direction/composer_brief.json` (idea, hook, form, orchestration, the bold choices - three is a good number, one can be enough - and the generic version it is not) per [`references/workflow/compose-first.md`](references/workflow/compose-first.md); write motifs and figures as phrases (`scripts/phrase.py`, `scripts/idioms.py`), try several developments (`scripts/candidates.py`) and keep the best | `python scripts/composer_brief.py check <dir> [--score <score>]` passes; stage 2 prints `preflight.composer_brief` |
| 3 | **Direction sheet** | Copy `templates/direction_sheet.json` to `<dir>/direction/direction_<title>.json`. Fill all fields per [`references/workflow/music-direction.md`](references/workflow/music-direction.md). For video, run `scripts/video_score.py` first. An immersive piece also fills `immersive` (why the field does a job, anchors and movers, height plan, room changes, deliverables) per [`references/workflow/directing-space.md`](references/workflow/directing-space.md) - the keyframes and rooms themselves stay in the presets. | Complete sheet with job, feel, sections, motifs, hits, mix_intent, spatial_staging, immersive |
| 3b | **Craft pass** | Before any note, write the six answers of [`references/workflow/director-craft.md`](references/workflow/director-craft.md) §1 (hook, arc, density map, lanes, contrast, ending) in `STATUS.md`. A ringtone, alert or loop also follows [`references/scoring/short-form-and-ringtones.md`](references/scoring/short-form-and-ringtones.md). | Six written answers; the sheet's `expression.anti_generic` filled |
| 3a | **Sketch the tune** | Write the tune, bass and chords first ([`references/scoring/melody-writing.md`](references/scoring/melody-writing.md); words: [`references/scoring/song-form-and-lyrics.md`](references/scoring/song-form-and-lyrics.md)), then `python scripts/sketch.py <score> --project <dir> --render` and ask the person whether this is the tune; `python scripts/plan_gate.py sketch <dir> --verdict go|change --words "..."`. A raga piece checks its notes with `python scripts/raga.py check <score>` (the raga data still needs a Carnatic musician's check). | The person's answer recorded; on `change`, sketch again before arranging |
| 3c | **Emotion arc (mandatory)** | Fill `<dir>/presets/gate/chem/emotion_arc.json` (scaffolded from `templates/emotion_arc.json`) per [`references/workflow/emotion-arc.md`](references/workflow/emotion-arc.md): a refined, meaningful brief distilled from the user's raw request (never vague chat wording pasted verbatim), the research notes it rests on, and one or two words from `references/data/presets/intent/emotions.json` per plan section with a `why`. Valence and arousal are read from the vocabulary, never typed; a changed threshold carries its own `why`. | The loader accepts it; the pipeline prints no `[WARN] emotion_arc.json is missing`; a `section_emotion` FLAG is answered in the notes |
| 3e | **Fx plan (mandatory)** | Write the `fx_plan` in `STATUS.md`: one line per stem × section — treatment or deliberate dry + `why`, times from the sheet's sections/hits, and the project chain preset (`presets/fx/<name>.json`) that carries it. Author every chain for this project; a shipped chain is a starting point to copy, retime and restate, never to place verbatim. See [`references/sound-design/fx-engine.md`](references/sound-design/fx-engine.md) | `fx_plan` written; every treated stem points at a project `presets/fx/` file |
| 3d | **Musical structure** | Before notes: the development plan (statement, sequence, fragment, liquidation, return) in `STATUS.md`, the **meter decision** (`python scripts/meter.py --suggest "<the brief>"`; the sheet's `meter.why`, the grouping, and two rejected bars in `meter.considered`; 4/4 only when the pulse is the subject), a `meter_plan` when the form changes meter, and a track's own `meter` only when polymeter is the decision (with an anchor part and cycles chosen to re-align — see `references/workflow/meter-and-tempo.md`). The humanizer reads the plan, so a 9/8 bar is accented on its groups. Run `python scripts/features_report.py <score> --sheet <sheet>` before the render; it reports theme, counterpoint, harmony, meter and form as tier-3 rows. | The plan written down; no unexplained `feature.*` WARN |
| 4 | **Create presets** | `python scripts/presets.py scaffold instruments/vocals/environments/calls/sfx <name> --project <dir>`. Every project also has its own mix preset (`scaffold mix <name> --project <dir>`, only what the piece changes; the rest is `references/data/mix_defaults.json`); the gate refuses the shipped default. Each needs unique spatial placement. A `calls` preset is one animal's call as data, played by an environment layer (`"primitive": "animal_call"`). | Presets in project with character, spatial.azimuth/distance |
| 5 | **Write score** | Create `<dir>/scores/<title>_score.json` (declarative, references presets). Use [`templates/custom_score_template.py`](templates/custom_score_template.py) for exact control. | Valid JSON with tracks referencing presets |
| 6 | **Render & gate** | `python scripts/pipeline.py <dir>/scores/<title>_score.json --project <dir>` | `out/master.wav` (a copy of the newest version), `out/master_vNN.wav`, `out/versions.json`, `<master>.json` tags, `stems/` (and `stems/components/` for every ambience or biome part and every sfx hit), `midi/`, `reports/ci_report.json` with 0 FAIL |
| 7 | **Revise** | Change ONE lever at a time ([`references/workflow/music-direction-revision.md`](references/workflow/music-direction-revision.md) §6). Re-run step 6 until green (max 5 attempts, recorded by `python scripts/gate_guard.py <project>`, which exits 3 with `[STOP]` when the count stops coming down). Never loosen a threshold on your own: a tier-1 row cannot be relaxed at all, and the tier-1 rows `rows.json` marks `"relax": "ask"` are waived only by the user (`gate_profiles.py relax --user-approved`, which writes `"waiver": true`). A tier-2 row that matters asks the user first (CHECKLIST.md rule 20). Revising a certified piece: CHECKLIST.md rule 21 (a new part, a lifted EQ or a layered hit each move another row). | All gates pass |
| 8 | **Listen & deliver** | `python scripts/music_critique.py <score>` (does the hook return changed, one peak, phrases land, the bass moves, sections differ, the ending lands), then `python scripts/listen.py out/master.wav --direction direction/<sheet>.json`; put the listening questions of [`references/workflow/self-check.md`](references/workflow/self-check.md) to the person and keep what they liked with `python scripts/taste.py add` | Verify and report results; the person's answers recorded |
| 8b | **Exports (after certification)** | `python scripts/notation_export.py <score> --musicxml out/<p>.musicxml --midi out/<p>.mid`; `python scripts/adaptive_export.py <project> --verify`. Neither changes the verdict. | MusicXML/MIDI for a person; a validated manifest and clean loop seams for a game |

## Which rows may be relaxed

Every gate row has one of three jobs (`python3 scripts/gate_tiers.py list`, `row <id>`):

| Tier | What it is | What a profile or score may do |
|---|---|---|
| 1, invariant | a broken file, delivery or decode | nothing. Twelve rows are `protected`; the 17 marked `"relax": "ask"` (a bank, the engine or a codec can break them) may be waived by the user only, recorded as `"waiver": true` |
| 2, expressive | a judgement about the piece | relax or skip with a measurement, a reason and an `rca.py` verdict of `mismatch` |
| 3, advisory | telemetry | nothing to relax: it prints INFO or WARN and never FAILs |

`gate_profiles.py relax` enforces this itself: it refuses a tier-1 row with the reason, and refuses an `ask` row without `--user-approved`. The sheet's `predicted_gate_conflicts` is the one honest way to reach `mismatch` for a row you expect: written before the first render, with the score's sha256, so it cannot be added after the result is known.

## What the piece is: focus and intent

Notes alone do not say what a piece is for. Three declarations do, and all three are data:

| Declaration | Says | Where |
|---|---|---|
| `piece_type` | which rules judge it (`melodic`, `groove`, `texture`, `ambient`, `tense`, `dance`, `cinematic`, `effects_only`) | score and direction sheet |
| `focus` | what carries it: `melody`, `drone`, `groove`, `texture` or `gesture` | score; the gate profile carries the default |
| `intent` | what it is: emotions, register, scene, tensions, and what it must avoid | score `intent` |

```json
"piece_type": "cinematic", "focus": "drone",
"intent": {"emotions": ["grief"], "scenes": ["farewell"], "registers": ["cinematic"], "avoid": ["drums"]}
```

Every track role comes from one vocabulary (`scripts/roles.py`), and every intent word resolves to a concept in
`references/data/presets/intent/`: a word the engine has no meaning for is an error, not a silent default. The gate
rows `focus.declared`, `intent.vocabulary` and `intent.avoid` make a declaration a fact to be measured, so a piece
cannot pass by deleting its figure. `python scripts/intent.py check` validates the vocabulary; `compose.py` accepts
the same block in a brief and fills only what the brief left empty. Read
[`references/workflow/intent-and-focus.md`](references/workflow/intent-and-focus.md) before writing either.

## Scoring to picture

A film is a project type of its own: its unit of work is a **cue**, and each cue is a normal music project.

```bash
python scripts/setup_project.py --new-film films/glaciers --title "Glaciers" --fps 25
python scripts/video_score.py --video clips/reel1.mp4 --project films/glaciers/cues/M01_open --brief "calm documentary"
python video-mixer/deliver/reel.py films/glaciers --reel 1 --mux
```

Read [`references/scoring/video-scoring.md`](references/scoring/video-scoring.md) before the first cue: it holds
the three timescales, the five `film/*` presets, the hit classes and the twelve `video.*` gate rows. Film cues
default to 48 kHz / 24-bit BWF (with `bext` timecode) and export un-ducked dialogue-safe music stems (`stems_bwf/`,
checked by `delivery.stem_sum` and `delivery.speech_band` in the 1-4 kHz range). Picture rows
are certified inside the same `pipeline.py` run as the music rows, so one cue gets one verdict. Never attach rows
to a report that has already been certified.

## Scripts you run

One line each; every path is under `scripts/` unless it says otherwise.

| Script | What it does |
|---|---|
| `project_manifest.py` | the project manifest: `check`, `scan`, `adopt [--all]`, `upgrade`, `license <dir> <id> --words`, `licenses` |
| `schema_check.py` | the one JSON Schema validator (manifest editor, CLI, pipeline, gate) |
| `output_license.py` | the output licence choices, the sources a render uses, licence conflicts and credit lines (`list`, `check <dir>`) |
| `setup_project.py` | create a project (`--new-project`, `--new-film --fps`), uv venv, packages, SoundFont, `--ears` for earshot |
| `pipeline.py` | render and certify: stages 1-7, the gate, version files, tags |
| `compose.py` | brief to score; `--list`, `--render`, `--midi`, `--energy`, `--space`, `--voiceover` |
| `render_natural.py` | score to stems and master, per-note expression |
| `mixer.py` | the mix and master engine |
| `mix_diagnostics.py` | the mixing diagnostics table; reports, never edits the mix |
| `quality_gate.py` | the gate rows for a score and a rendered master |
| `gate_profiles.py` | gate profiles: `list`, `rows`, `explain`, `new`, `check` |
| `intent.py` | the intent vocabulary: `check`, `list`, `explain <word>`, `resolve "<free text>"` |
| `roles.py` | the one role vocabulary (`python scripts/roles.py` prints it) |
| `presets.py` | `list` (with each preset's origin: shipped / library / project), `show`, `validate`, `scaffold`, `ingest`, `to-project` and `to-library` (copy a preset between the project and the user's preset library, [`references/workflow/preset-library.md`](references/workflow/preset-library.md)) |
| `direct.py` | director edits on a score: pulse, lines, arcs, gains, tempo |
| `motivic.py` | theme transforms, development plans and motif economy (`--list`, `--plan`, `--json`) |
| `variation.py` | the variation engine: measures exact bar copies per part and varies the later returns at the plan's level (`measure`, `vary`, `check`); row `variation.repeats` |
| `section_feel.py` | which section parts render as several players and why (track, instrument preset or the family default) |
| `counterpoint.py` | voice-independence checks and a first-species counterline |
| `palette.py` | `--suggest "<brief>"` (anchors, colours, hybrids, wildcards, with scaffold commands), `--report <score>` (different instruments, custom share, reasons) |
| `meter.py` | `--suggest "<brief>"` (candidate bars by idiom), `meter_plan` validation, the shared bar map, metric modulation, tuplets |
| `plan_gate.py` | the person's plan: `new`, `show` (everyday words), `check`, `sheet` (rewrite `direction/plan_sheet.md`), `approve --words`, `skip --words`, `sketch --verdict go|change`; the render gate (pipeline stage 1c) and the `plan.*` gate rows |
| `sketch.py` | a piano draft of the tune, bass and chords (`--bars a:b`, `--render`) to play to the person before arranging |
| `music_critique.py` | advisory reading of the music: hook return, peak, cadences, bass motion, section contrast, ending |
| `raga.py` | raga data (`list`, `show`), `check <score>` against the raga's notes and direction, `ornament` (slides and kampita on the right notes); every raga file needs a Carnatic musician's check |
| `taste.py` | the person's taste across projects: `show`, `add --like/--dislike`, `forget` |
| `form.py` | sections, hook returns and the payoff check |
| `features_report.py` | the five structural rows (tier 3) for one score |
| `notation_export.py` | MusicXML and expressive MIDI export |
| `adaptive_export.py` | adaptive package manifest: build, validate, verify loop seams |
| `reference_match.py` | measure a mix against a reference master and propose (not apply) moves |
| `instrument_synth.py` | any pitched instrument declared in JSON, no SoundFont and no recording: `list`, `laws`, `check`, `note`, `export-sfz` (engine: `scripts/instrument_engine/`) |
| `model_check.py` | does a modelled instrument play like the thing it claims: peak, sustain, attack, velocity brightness, DC, folding; `--all`, `--preset`, `--json` |
| `orchestrate.py` | compile an orchestration recipe (`chase`, `trailer_build`, `emotional_lift`, `dread`) into an arrangement JSON for `arrange.py` |
| `library_catalog.py` | the library catalogue: `list` (`--installed`, `--commercial`), `show <id>`, `needs <instrument>`, `refresh`, `rebuild` |
| `library_fetch.py` | need-driven download: `--need`, `--part`, `--max-gb`, `--dry-run`; refuses unread licences and over-budget sizes |
| `library_ingest.py` | scan a downloaded library into a project `sfzlib` preset with a `patches` menu, a bank spec draft, and `--probe` to prove it renders |
| `listen.py` | earshot readings and measurements against a direction sheet |
| `research_kb.py` | knowledge-base sections into `reports/research_<topic>.md` |
| `find_references.py` | the reference finder: `--tags`, `--list`, `--check` |
| `soundbank.py` | SoundFont discovery, instrument names and drum keys (`--list`) |
| `soundbank_build.py` | assemble an SF2 from licensed sample sets, with round-robin variant banks, key-off and legato banks and microphone sets; writes `<bank>.features.json` |
| `soundbank_audit.py` | measure a bank family by family (`layers`, `centroid_ratio`, `air_db`, `rr_count`, `release_ok`, `legato_ok`, `mic_count`, `attack_ms`, `dynamic_range_db`) and pick a default from the numbers |
| `bank_performance.py` | the performance declaration: round robin, key-off, legato, microphones and a model's takes and joined notes, from `presets/performance/` |
| `world.py` | prints every scale, cycle and genre |
| `sfx.py` | one-hit effects from presets (`list`, `make`) |
| `environment.py` | ambience from presets and physical scenes; a `biome/1` preset goes to `scripts/biome/` |
| `env_migrate.py` | a layers environment preset to a skeleton biome, and what could not be carried |
| `physical.py` | the physical scene engine: `laws`, `check`, `render`, `verify` |
| `video_score.py` | score a video end to end inside a cue (`--selftest` proves every picture row can also fail) |
| `video-mixer/deliver/reel.py` | place certified cues on a reel, one program, one verdict (`--mux`) |
| `clone_instrument.py` | clone an instrument from a recording, export an SFZ |
| `extract_pipeline.py` | song to MIDI and stems: `setup`, `run`, `status`, `kb` |
| `sfz_libs.py`, `sfz_render.py`, `sfz_rs.py`, `sfz_py.py` | SFZ libraries (install per project) and the renderer that plays them: the Rust engine `sfz_rs.py` (crate `scripts/rust_engine/sfz_core`, built by `setup_skill.py`) by default, with `sfizz_render`, the Python engine `sfz_py.py` and `sfz_cpu` as selectable fallbacks (`sfz.engine`) |
| `part_profile.py` | per-track `sf2_dry` / `recorded_wet` resolver (explicit `library_profile`, `sfz` backend, library name, bank layers) and the project mode the render prints |
| `spectral_model.py` | `analyse` a recorded note into partials and noise; `spectral/1` presets resynthesise any pitch, length, dynamic and vibrato from recordings |
| `notes_plan.py` | the notes of every instrument from `direction/notes.json`: sections with declared tension and devices, checked (ranges, articulations, a tense section that sounds consonant) and built into the score |
| `phrase.py`, `idioms.py`, `candidates.py`, `composer_brief.py` | compose first: motifs and developments as phrases, orchestral figures varied on every repeat, ranked developments, the one-page brief and its check |
| `helpers/ir_convert.py`, `mix_engine/measured_ir.py` | a measured room impulse response as the shared reverb (array recordings decoded to a cardioid pair) |
| `sfz_catalog.py` | the catalog of 14 open SFZ libraries: list, search, recommend what a score is missing, install, `alternatives` fallback chain |
| `helpers/version_manager.py` | the delivery record (`list --project <dir>`) |
| `helpers/ingest_metadata.py` | rewrite the tags beside a master |
| `helpers/compress_mp3.py` | manual MP3 encode of a certified version |
| `theory_tables.py` | build and check the theory tables (`references/data/presets/theory/theory.json`) from formulas; `--check` fails on a hand edit |
| `low_end_check.py` | advisory low-end check on a stereo master: mono ratio and side level in the 20-120 Hz band; reports only, never fails a render |

## Delivery metadata and versions

Certification writes three things automatically, after the musical gate passes:

- **`out/master_vNN.wav`** — every certified render gets its own version file. Earlier versions are kept; a re-render never overwrites one.
- **`out/master.wav`** — a copy of the newest version, for tools that expect a single master.
- **`out/versions.json`** — each version with its timestamp, measurements and the **change** that earned it (the gate failures it cleared, or `first certified render`).
- **`out/master.json`** — the standard tags written beside the master.

Where the tags come from: defaults in `presets/metadata/metadata.json` (artist, album, rights holder, publisher, ISRC, language), then values derived from the score (title, genre from `piece_type`, year, a factual `key · BPM · piece_type` comment), then the `metadata` block of the project manifest. The copyright, licence and credit tags come from the manifest's **output licence** and from the sources the render used (see below). Write real values into the manifest (the mixer's Project manifest editor, or by hand) rather than into scripts.

## The project manifest and the output licence

A folder is a project of this DAW when it holds a valid **`project.mgproj.json`**: a fixed format name (`music-generator.project`), a format version, a unique id, its kind (piece, song, cue, film, game), title, created and updated times, the engine version that saved it, the delivery tags and the output licence. The format is [`references/schemas/project.mgproj.schema.json`](references/schemas/project.mgproj.schema.json); one validator (`scripts/schema_check.py`) checks it for the command line, the pipeline, the gate (`project.manifest`) and the mixer's editor. `setup_project.py` writes it; an older format version is upgraded on open (the old file is kept in `.mgproj_backups/`).

- **Older projects** (scores but no manifest) are not projects until they are adopted: `python scripts/project_manifest.py adopt <dir>` (or `adopt --all projects/`), or open the folder in the mixer and answer *Old project, adopt it?*. Adoption folds the old `metadata.json` into the manifest and leaves the output licence unchosen. After adoption only the manifest counts; there is no fallback to the old `scores/*.json` rule.
- `python scripts/project_manifest.py check <dir>` and `scan <folder>` show each folder as valid, needs upgrade, not adopted or broken (with the errors).
- **Output licence.** The audio is never AGPL by default. The person chooses in the plan step (step 0b); until they do, the pipeline stops before rendering (`The output licence is not chosen`). Never pick one for them. The choices and their plain-word meaning are in `references/data/licenses/output_licenses.json`; record a choice made outside the plan with `python scripts/project_manifest.py license <dir> <id> --words "their words"`, or in the mixer's licence chooser.
- The exporter writes the licence into the tags (`copyright`, `license`, `license_url`) and adds a credit line for every source that asks for one, such as the FABIAN head data (CC BY 4.0) and SADIE II (Apache 2.0) on a binaural render (`references/data/licenses/credits.json`).
- The gate row `license.output` warns when a soundfont, sample library or head data set's own licence does not sit with the chosen licence: a non-commercial source under a licence that lets the music be sold, a share-alike source, or a source whose licence was never read (`references/data/licenses/sources.json`). `python scripts/output_license.py check <dir>` shows the same check.

Rules for an agent:

- Never delete or overwrite a `master_vNN.wav` or a `versions.json` record. If a delivery needs a clean take, it becomes a new version.
- Check the record after a render: `python scripts/helpers/version_manager.py list --project <dir>`.
- MP3 compression is **manual**, never part of the pipeline: `python scripts/helpers/compress_mp3.py out/master_vNN.wav -o <file>.mp3 -b 320k`. It carries the sidecar tags into the MP3.
- The gate rows `meta.tags` and `meta.version` only trace this record. They warn, never fail, and are `INFO` on a piece's first render.

## Deliverable formats

A score names what it wants built; the engine builds only that, never every format at once.

```
"output_targets": "stereo"                     one target
"output_targets": ["immersive_7_1_4", "stereo"]  these, in order; the first is the certified master
"output_targets": "all"                       every target the engine can build
(absent)                                      the default (presets/outputs/_default.json)
```

| Target | Channels | Layout | Ceiling |
|---|---|---|---|
| `stereo` | 2 | direct L/R | -1.5 dBTP |
| `binaural` | 2 | headphone render (one head set for the whole piece, bass managed below 120 Hz, theatrical block applied, no mid/side width) | -1.5 dBTP |
| `immersive_7_1` | 8 | ITU-R BS.2051 System H | -3.0 dBTP |
| `immersive_7_1_4` | 12 | ITU-R BS.2051 System J | -3.0 dBTP |
| `immersive_7_1_2` | 10 | ITU-R BS.2051 System I | -3.0 dBTP |
| `ambix` | 36 | the mix as a fifth-order sound field (ACN, SN3D) | -3.0 dBTP |
| `adm_bw64` | one per object + 2 | ADM objects with positions over time, stereo bed | -3.0 dBTP |
| `immersive_5_1`, `immersive_5_1_2`, `immersive_5_1_4` | 6, 8, 10 | the 5.1 ring, alone or with two or four overhead speakers (ITU-R BS.2051 systems B, C, D) | -3.0 dBTP |
| `mono` | 1 | rendered from the mix without pan, width or head filter (not a sum of the stereo file) | -1.5 dBTP |
| `stereo_48k` | 2 | the stereo master at 48 kHz (`"rate_hz"` works on any target) | -1.5 dBTP |
| `stereo_mobile`, `stereo_night` | 2 | copies of the stereo master with the loudness range held to 9 LU (phone, plus harmonic bass) or 6 LU (night) | -1.5 dBTP |
| `stereo_xtc` | 2 | the stereo master with crosstalk cancelled for one seat at a +-30 deg speaker pair; never a default | -1.5 dBTP |
| `iamf` | 12, in four layers | the 7.1.4 bed as one stream with stereo, 3.1.2, 7.1.2 and 7.1.4 layers, each kept under the ceiling (external AOMedia iamf-tools, `IAMF_ENCODER`) | -1.0 dBTP |

A part's object settings (`spatial.object`: importance, size, diffuse, divergence), the stereo height and size cues
(mix preset `stereo_cues`) and the dip before a planned hit (mix preset `impact`) are off or empty until a preset sets
them; what each does and what measures it is in `references/spatial/immersive-spatial.md` (Objects) and
`references/spatial/immersive-deliverables.md`.

Every number lives in `references/data/presets/outputs/` (format) and `references/data/presets/layouts/` (speaker
positions, crossover, fold-down), loaded through `presets.py`, so a project can add its own format with two JSON files.
Every shipped target names a renderer the engine has (`mix_master`, `spatial`, `binaural`, `hoa`, `adm`, `adm_speakers`, `iamf`, `mono`). List `stereo` first: the `fold.mono` and `fold.timbre` rows compare each extra format with it (`references/spatial/immersive-deliverables.md`). A project's own target with
`"renderer": null` is described but cannot be built: naming it blocks the render (no silent downgrade), and `"all"`
reports it as skipped. When neither the user nor the score names a format, the default is `["stereo", "immersive_7_1"]`: the certified two-channel master and an 8-channel deliverable. Render only what was asked: `--only stereo`, or `--only stereo,immersive_7_1_4` (`--targets` is the same flag); the CLI overrides the score. `all` builds every format and takes a long time (the order-5 AmbiX and the ADM objects are the slowest), so use it only when asked. A loudspeaker format asked for alone is certified on its own channels: `--only immersive_7_1_2` renders and judges the 10-channel file, with loudness read on the basis the master was levelled on, `master.dc` on the programme channels only (never the sub channel), and the peak of its two-channel fold reported INFO because `delivery.true_peak` certifies every channel against the format's own ceiling. A genuinely clipped channel still fails.

`scripts/spatial_engine/` holds the model behind the multichannel targets: vector base amplitude panning over the
layout's own speakers (Pulkki 1997), a 4th-order Linkwitz-Riley crossover and low-frequency send (Linkwitz 1976),
all-pass decorrelation for the surround and height channels (Kendall 1995), and the ITU-R BS.775 two-channel fold.
The gate rows in `scripts/spatial_gate.py` run only for the formats that were requested. What each spatial route
measures, and what still needs enhancing in it, is in [`references/spatial/spatial-quality-audit.md`](references/spatial/spatial-quality-audit.md).

## References on demand

`references/` is bigger than any one piece needs. Do not open it file by file: ask the finder, which indexes
`references/**/*.md` at run time by keyword (no list of files is stored anywhere), and read only what comes back.

```
python scripts/find_references.py "carnatic violin over a lo-fi bed"
python scripts/find_references.py --tags immersive
python scripts/find_references.py --list      # every file, its summary and its tags
python scripts/find_references.py --check     # front-matter audit; CI runs this
```

Every reference file carries YAML front matter (`title`, `summary`, `tags`, `load_when`). The finder scores the
body, then the title and the tags, and prints the best section of each file with its line number: go to that line
instead of reading the whole page. A query that returns nothing means the words were too vague; use the words of
the brief, a culture, an instrument or a gate row.

Do not read a reference file that the finder did not return, and do not paste its text into an answer: the file
exists so the agent can decide values, not so it can be quoted.

## Key Principles

- **Modular**: Sound/space in `presets/`, notes in `scores/`, intent in `direction/`. No monolithic scripts.
- **Three preset layers**: shipped, then the user's library (`~/.config/music-generator/presets/`, `MUSICGEN_USER_PRESETS`), then the project. A delivered piece copies the library presets it plays into the project first (`presets.py to-project`), see [`references/workflow/preset-library.md`](references/workflow/preset-library.md), which also gives every kind's JSON box guide and strictness.
- **One vocabulary**: a track's `role` is a function from `scripts/roles.py`; synonyms live in its alias table only.
- **Declare the subject**: `piece_type` and `focus` say what the piece is, and `focus.declared` holds the promise.
- **Research-driven**: Every custom instrument/vocal/culture needs KB research citations.
- **Data over code**: New sounds use scene data (`"scene"`/`"scene_layers"`), not Python generators.
- **One change at a time**: When fixing gate failures, change exactly one parameter and re-measure.
- **Measure, don't guess**: Use pipeline metrics and diagnostics. Taste is not measured.
- **Every piece gets a mix preset**: Controls gain staging, dynamics, sidechain, mastering.
- **Film cues use the whole orchestra unless they say otherwise**: [`references/workflow/film-orchestra.md`](references/workflow/film-orchestra.md) gives the families, section sizes, seats, voicings and doublings; `preflight.film_sections` only warns, and `sections_omitted` with a reason quiets it.
- **Every piece says how it is miked**: the score's `mics` names a `mic_rigs` preset with a one-line `why` (heights and distances in metres), or is `false` with a `mics_reason`; `preflight.mics` blocks until it does. The orchestra always plays on the scoring stage; the story's place goes into environment and sound-design parts ([`references/spatial/mic-rigs.md`](references/spatial/mic-rigs.md)).
- **The mix moves with the form**: swells, rides, send throws and effect builds are the score's `automation` lanes, anchored to bars and sections (`references/mixing/automation.md`); the preset holds the static balance.
- **The form changes as whole sections**: a cut, a repeat or a reorder moves every part, lane, hit and marker of a section together (`scripts/score_ops.py`); then each join is rewritten and each copy developed (`references/scoring/form-edits.md`)
- **Fx is mandatory, not optional**: every stem and section gets a written fx decision (treat it, or stay dry with a `why`); every treatment is a project-authored chain in `presets/fx/` shaped to this piece's sections and hits — shipped chains are starting points to rewrite, never defaults to place as-is.

## Routes by Task

| Task | Key References |
|---|---|
| Cinematic, epic, trailer, hybrid orchestral, tense or hostile cue | [`references/scoring/cinematic-commercial-grade.md`](references/scoring/cinematic-commercial-grade.md), [`knowledgebase/genre-and-feel/cinematic-hybrid-scoring.md`](knowledgebase/genre-and-feel/cinematic-hybrid-scoring.md), `scripts/helpers/arc_report.py` |
| Video scoring/cuts | [`references/scoring/video-scoring.md`](references/scoring/video-scoring.md), `scripts/video_score.py` |
| Vocals/choirs/hums | [`references/instruments-and-vocals/vocals-and-choirs.md`](references/instruments-and-vocals/vocals-and-choirs.md), [`references/instruments-and-vocals/vocal-engine.md`](references/instruments-and-vocals/vocal-engine.md) |
| Voiceover, podcast, ads, dialogue, recorded or sung vocals | [`references/instruments-and-vocals/voice-tracks.md`](references/instruments-and-vocals/voice-tracks.md): a `voice:` part with a voice preset; the script or lyric sheet is approved in the person's words before it is placed (`scripts/voice_script.py`); read the `voice.*` gate rows, which say in words what is wrong |
| Cultural styles/fusion | [`knowledgebase/README.md`](knowledgebase/README.md), [`references/scoring/cultural-soul.md`](references/scoring/cultural-soul.md), [`references/scoring/genre-fusion.md`](references/scoring/genre-fusion.md) |
| A place by its physics (biome) | [`references/spatial/biomes.md`](references/spatial/biomes.md) |
| Effects on a part (riser, downlifter, tape stop, reverse swell, freeze, pass-by, Pedalboard plugins, a VST3) — **mandatory creative decision for every stem/section, always as a project-authored chain in `presets/fx/`, never a shipped default verbatim** | [`references/sound-design/fx-engine.md`](references/sound-design/fx-engine.md), `scripts/fx_engine/`; an installed plugin's effect is `plugin:<id>` ([`docs/PLUGINS.md`](docs/PLUGINS.md)) |
| A part that moves with the form (swell, ride under the lead, send throw, build, drop, clip fade) | [`references/mixing/automation.md`](references/mixing/automation.md), `scripts/automation.py` |
| Any setting by its path (part, bus, master, any effect, sends, mute, synth macros), its range, and the page's JSON commands | `scripts/params.py`, `mixer-ui/web/js/wiring/command-schema.json`, `docs/MIXER-UI.md` |
| Why a big score renders slowly (buses, modifiers, layers, lanes beyond the first page) | `scripts/render_budget.py`, `preflight.budget` (warnings only) |
| Cut, repeat or reorder sections; markers and the loop | [`references/scoring/form-edits.md`](references/scoring/form-edits.md), `scripts/score_ops.py` |
| SFX/ambience/foley | [`references/sound-design/sound-effects.md`](references/sound-design/sound-effects.md), [`references/spatial/physical-scene.md`](references/spatial/physical-scene.md), [`references/spatial/environments-as-presets.md`](references/spatial/environments-as-presets.md) |
| A measured room, a modelled body, a spectral model | [`references/spatial/measured-rooms.md`](references/spatial/measured-rooms.md) |
| Composing the piece | [`references/workflow/compose-first.md`](references/workflow/compose-first.md) |
| Instrument cloning/extraction | [`references/instruments-and-vocals/instrument-cloning.md`](references/instruments-and-vocals/instrument-cloning.md), [`references/workflow/extraction.md`](references/workflow/extraction.md) |
| Buses, groups, sends, bus-to-bus routing, sidechain keys on any effect | [`references/mixing/routing-graph.md`](references/mixing/routing-graph.md), `scripts/render_plan.py` |
| Mixing/mastering | [`references/mixing/mixing-and-mastering.md`](references/mixing/mixing-and-mastering.md), `scripts/mixer.py`, `scripts/mix_diagnostics.py` |
| A part sounds dull, flat or synthetic (corrective timbre) | `scripts/treatment.py`, `references/data/presets/treatment/treatment.json`, [`knowledgebase/sound-design/corrective-dsp-policy.md`](knowledgebase/sound-design/corrective-dsp-policy.md) |
| A library whose samples already carry the room (VSCO, a wet SFZ set, a multi-layer bank) | `scripts/part_profile.py`, the `recorded_wet` section of `references/data/mix_defaults.json`, [`references/mixing/mixing-and-mastering.md`](references/mixing/mixing-and-mastering.md) section 5 |
| Gate failures | [`references/mixing/quality-gate.md`](references/mixing/quality-gate.md), `scripts/gate_profiles.py` |
| Intent, mood words, focus | [`references/workflow/intent-and-focus.md`](references/workflow/intent-and-focus.md), `scripts/intent.py` |
| Instrument the bank does not have, a modelled colour, `synth:` | [`references/instruments-and-vocals/virtual-instruments.md`](references/instruments-and-vocals/virtual-instruments.md), `scripts/instrument_synth.py` (`laws` prints the schema), `scripts/instrument_engine/`, `references/data/presets/instruments/`, [`knowledgebase/sound-design/instrument-acoustics.md`](knowledgebase/sound-design/instrument-acoustics.md) |
| An invented or hybrid instrument (model + SoundFont in one stem) | [`references/instruments-and-vocals/virtual-instruments.md`](references/instruments-and-vocals/virtual-instruments.md) (hybrid section), `scripts/hybrid.py`, `references/data/presets/hybrids/` |
| Choosing what plays (every piece, before notes) | `python scripts/palette.py --suggest "<the brief>"`, then the sheet's `instrumentation.parts[]` with a `why` and two rejected instruments; `feature.palette` checks it |
| A world instrument (sitar, oud, kora, taiko...) | [`knowledgebase/world_instruments_db.md`](knowledgebase/world_instruments_db.md), `scripts/helpers/validate_world_instruments.py` (`--list`, `--scaffold <id>`), [`references/instruments-and-vocals/virtual-instruments.md`](references/instruments-and-vocals/virtual-instruments.md) |
| A default instrument or 4/4 chosen by habit | [`references/instruments-and-vocals/virtual-instruments.md`](references/instruments-and-vocals/virtual-instruments.md), [`references/workflow/music-direction.md`](references/workflow/music-direction.md) section 2.14, [`references/workflow/meter-and-tempo.md`](references/workflow/meter-and-tempo.md) |
| Theme development, form, counterpoint, harmony, meter | [`references/scoring/thematic-development.md`](references/scoring/thematic-development.md), [`references/scoring/theme-variation.md`](references/scoring/theme-variation.md), [`references/scoring/counterpoint.md`](references/scoring/counterpoint.md), [`references/scoring/harmonic-function.md`](references/scoring/harmonic-function.md), [`references/scoring/form-and-hook.md`](references/scoring/form-and-hook.md), [`references/workflow/meter-and-tempo.md`](references/workflow/meter-and-tempo.md), `scripts/features_report.py` |
| Scales, chords, keys, modes for any key | [`references/theory/scales-chords-and-keys.md`](references/theory/scales-chords-and-keys.md), `scripts/theory_tables.py` (builds and checks `references/data/presets/theory/theory.json` from formulas) |
| Note values, swing, tempo words, dynamics to velocity | [`references/theory/rhythm-note-values-and-tempo.md`](references/theory/rhythm-note-values-and-tempo.md) |
| EQ, compression, saturation starting settings by source | [`references/mixing/eq-compression-saturation-by-source.md`](references/mixing/eq-compression-saturation-by-source.md) |
| Pan law, mid/side, Haas delay, mono check, width by band | [`references/mixing/stereo-panning-and-width.md`](references/mixing/stereo-panning-and-width.md), `scripts/low_end_check.py` (advisory, not a gate row) |
| Delay and reverb times by BPM, sample rate and bit depth maths | [`references/mixing/delay-reverb-time-by-bpm.md`](references/mixing/delay-reverb-time-by-bpm.md) |
| Synth patch recipes (supersaw, Reese, wobble, pluck, pad, 808) | [`references/sound-design/synthesis-recipes.md`](references/sound-design/synthesis-recipes.md), `references/data/presets/production/production.json` |
| Groove patterns, 808 design, drum layering | [`references/scoring/groove-808-and-drums.md`](references/scoring/groove-808-and-drums.md) |
| Vocal chain order, settings by style, pitch and formant recipes | [`references/instruments-and-vocals/vocal-chain-and-pitch.md`](references/instruments-and-vocals/vocal-chain-and-pitch.md) |
| Pop and hip-hop forms in bars, arrangement energy | [`references/scoring/song-form-and-arrangement-energy.md`](references/scoring/song-form-and-arrangement-energy.md) |
| Microphone patterns and placement for recorded parts and mic arrays | [`references/instruments-and-vocals/microphones-for-recorded-parts.md`](references/instruments-and-vocals/microphones-for-recorded-parts.md) |
| Notation, MIDI, DAW handoff | [`references/workflow/notation-and-midi.md`](references/workflow/notation-and-midi.md), `scripts/notation_export.py` |
| DAW session export | [`references/workflow/daw-project-export.md`](references/workflow/daw-project-export.md), `scripts/daw_export.py` (map: `references/data/presets/daw/export.json`) |
| DAWproject import (round trip from Cubase) | [`references/workflow/daw-project-export.md`](references/workflow/daw-project-export.md#importing-it-back), `scripts/daw_import.py`, mixer Master > Import DAWproject… |
| Play or process with a real VST3 or CLAP plugin (Surge XT, Dexed, OB-Xf, Six Sines, Dragonfly, Airwindows, CHOW Tape): pick from the open-source catalog, drive params, automation, per-note modulation and state from JSON; downloaded on first use | [`docs/PLUGINS.md`](docs/PLUGINS.md#open-source-vst3-and-clap-plugins), `scripts/plugin_fetch.py list`, `scripts/clap_host.py params <id>`, `scripts/vst3_host.py params <id>` |
| Hear a VST3 or render-only effect while mixing; plugin updates; automatable plugin params; recorded UI actions | [`docs/LIVE-PLUGINS.md`](docs/LIVE-PLUGINS.md), [`docs/PLUGINS.md`](docs/PLUGINS.md#automation), `scripts/live_fx.py`, `scripts/plugin_updates.py`, `scripts/actions.py` |
| Game/adaptive delivery | [`references/workflow/delivery-adaptive.md`](references/workflow/delivery-adaptive.md), `scripts/adaptive_export.py` |
| Reference-track matching | [`references/mixing/reference-matching.md`](references/mixing/reference-matching.md), `scripts/reference_match.py` |

## Output Template

```
Done: out/master.wav (Xs, -X.X LUFS, -X.X dBTP), midi/<title>_score.mid + midi/stems/ (N per-part files), stems/ (N) and stems/components/ (N ambience/biome parts, N sfx hits), out/<project>.dawproject (N tracks, schema valid), reports/ci_report.json.
What it is: <feel, key, BPM, instruments, presets>.
Gates: <N pass, 0 fail after K attempts>; listen: <readings>.
- Sustained swells use `phase_align` (Rust `phase_align_blend_f32` for SFZ/hybrid layers, `spectral_bloom_f64` for procedural `synth:` expression curves) and are checked by `swell.phasing`.
- Trailer SFX (`trailer_hit`, `trailer_braam`, `trailer_riser`, `trailer_whoosh`) use 4-layer CC0/CC-BY recordings fetched via `scripts/trailer_fetch.py` and are checked by `sfx.trailer_weight`.
- Device chains support per-device modulators (`lfo`, `follower`, `step`, `random_sh`, `curve`, `math`), signal-splitting containers (`multiband`, `mid_side`, `layer`, `spectral_split` checked by `fx.container_balance`), `clip_layers` `stretch`, declarative `note_fx` + per-note MPE curves, `grid_engine` (`grid.stability`), and `session_launcher` / `comping` (`comp.seam`).
- Editing like a DAW, all as score JSON: **articulation maps** (`articulation_map`, names per note, keyswitch/CC/program/technique per name), **warp markers** on recorded clips (`kw.warp`, pitch-kept stretch, musical mode via `source_bpm`) and **take lanes** (`takes` + `comp_regions` with crossfades). `preflight.editing` checks them; [`references/workflow/articulations-warp-takes.md`](references/workflow/articulations-warp-takes.md).
- Not checked: taste, real-instrument realism, fit in final video.
Next: <one suggested change>.
```

## Notes

- Parts play their General MIDI program through the SoundFont, or their own model (`synth:`, `hybrid:`, spectral). No sung words in standard synthesis (choirs/hums are textures).
- A GM SoundFont carries one sample per key and velocity zone: round robin, key-off samples, legato transitions and microphone sets are declared in the piece's `presets/performance/performance.json` and laid out by a bank built with `soundbank_build.py`. A feature is inert until the bank holds its samples (`references/instruments-and-vocals/performance-features.md`).
- `listen.py` requires earshot model (`python scripts/setup_project.py --ears` to install).
- The stereo master (`master.wav`) is always the speaker decode; head filtering runs only in the headphone deliverable (`master_binaural.wav`). The AI decides 3D part by part. Every placed part says `"binaural": true` or `false` with a one-line `"binaural_why"` (on the track or in its `spatial`), next to its azimuth, elevation and distance; `preflight.spatial_3d` stops a piece with a part still on CHOOSE, a missing reason or an impossible placement. As advice, not a rule: bass, kick, a centred lead vocal and wide beds usually stay out (the head filters cost them punch and tone); ambience, effects, movers and off-centre colour parts usually go in. Older projects with no choice get a warning and the `immersive.binaural_off_roles` default. A part that renders its own room through the head set skips the shared reverb.
- A headphone deliverable is the same programme as the loudspeaker one: `immersive.bass_head` keeps the bottom octave
  out of the head filter (LR4 at 120 Hz, both ears keep one band, `imm.head_bass` measures the coherence), the master
  chain runs without its mid/side width and with the shared `theatrical` block, and one route (`hrtf` or `analytic`)
  serves every part - `immersive.hrtf.fallback` chooses what happens when the measured head data is missing, and no
  piece mixes both. The set is chosen with `python scripts/headsets.py measure <name>` (centre balance, ITD/ILD at
  60 deg, diffuse tilt) and reported; `immersive.hrtf.symmetrise` removes a dummy head's 1.6 dB centre offset,
  `immersive.hrtf.covariance_constraint` restores its interaural coherence at a low order, and a part with
  `spatial.render: "direct"` goes straight through the head set. Field dynamics (`immersive.field_dynamics`) need an
  AmbiX decode; `python scripts/spatial_map.py` checks where each source is heard (the mixer page draws the same map
  under Project, Delivery & space, and its Head menu turns the headphone preview).
  `references/spatial/spatial-quality-audit.md` holds the measurements behind each of those defaults.
- Mix diagnostics report but don't block gates (blocking gates are in quality gate).
- Each part is mixed for the sample it is: `sf2_dry` (family laws, `dynamic_tilt`, full room send - unchanged) or `recorded_wet` (a recorded hall/chamber library: send and stereo-room taps x `1 - input_dryness`, a 300 Hz-6 kHz reflection band, the baked tail gated, the synthetic one-layer laws skipped, stereo kept as a pair). Detection is per track (`scripts/part_profile.py`), the numbers are the `recorded_wet` section of `references/data/mix_defaults.json`, and the render logs `[mix] project mode sf2|vsco|hybrid`. Override a part with `library_profile` / `input_dryness` only on evidence.
- Corrective timbre is resolved in one place: `scripts/treatment.py` gives a part **one** brightness law, **one** saturator and **one** attack shaper. A family law replaces the stem-wide stand-in instead of stacking under it, a recorded library gets none, percussion keeps its front, and the stem is level-matched afterwards. Each stage used to be level-compensated on its own, so two laws could run on one part and no gate row could see it; the render prints `[treatment] <part>: ...` naming what each part got.
- The shipped mix defaults are chosen so a piece does not have to fight them (`presets.py scaffold mix --full` copies them out of `references/data/mix_defaults.json` rather than restating them, so a scaffold can never freeze an older, worse set): `gain_staging.strategy` is `adaptive` with a per-role reference and a crest guard, `auto_carve` and `sympathetic_resonance` are off, `stereo_room` is off, the room send is per role (`bass` and `sub` dry), `mastering.rest_dip` is null so a written rest is silent, and `mastering.crest_floor_db` 8 stops a loudness target from flattening the piece. `python scripts/mix_schema.py --defaults` prints them.
- The SFZ path needs no installed binary: it renders through `sfz_rs.py`, the Rust port of `sfz_py.py` (velocity layers, round robin, keyswitches, choke groups, release samples, loops, filters, envelopes, sustain pedal CC64 via `play.pedal`, per-note pitch bend via `c` cents, velocity remap via `play.vel_curve`), voices on every core, WAV decoded natively and other formats through soundfile. `sfz.engine` picks `sfz_rs` (default when `musicgen_dsp_rs` is built), `sfizz`, `sfz_py` or `sfz_cpu`. CC1/CC11 crossfade between layers (`xfin/xfout_locc/hicc`) follows the block's `cc_curves` (`{"1": [[0, 40], [6, 110]]}`, seconds and 0-127) or a note's own `cc` (seconds from its onset). The mixer's browser preview plays SFZ parts with the same engine in WASM. Say which backend ran.
- The gate stops warning about a missing reverb on a `recorded_wet` part, because its room is on the sample; it still expects a `space` decision and a mix preset of the project.
- See [`AGENTS.md`](AGENTS.md) for complete rules and [`references/workflow/troubleshooting-and-limits.md`](references/workflow/troubleshooting-and-limits.md) for full limits.

- The structural rows (`feature.*`) are tier 3: they report, never fail, and none of their numbers is calibrated.
- A `synth:` instrument is a physical model, not a recording: it reproduces the family (a violin, not one maker's), it has no player and no recorded room, and the shipped presets were measured but not auditioned. Say which model played and what was layered with it.
- An instrument is JSON, not code: exciter, resonator chain, velocity laws, vibrato and per-register overrides (`instrument/2`). No Python file names an instrument, and a preset without cited `sources` is refused. The facts behind the numbers are `knowledgebase/sound-design/instrument-acoustics.md`, `unconventional-instruments.md` and `modal-synthesis-limits.md`.
- MusicXML is monophonic per track and skips percussion; expressive MIDI carries CC11, pitch bends and the tempo map,
  not the renderer's per-note vibrato.
- The adaptive manifest is a JSON contract, not a Wwise or FMOD project; importing it is a runtime step.

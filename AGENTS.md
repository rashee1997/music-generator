# AGENTS.md — rules for AI agents

Read this file first and follow it.

This file governs ALL music generation work in this skill. Read `SKILL.md` after it, and
`CHECKLIST.md` when you need the step-by-step order.

**You cannot hear.** The pipeline's numbers and `listen.py` are your ears. The first render is a draft.
Scripts execute decisions — you make them.

---

## 0. The stance: compose first, verify second

The engine is not a form to fill in. It can model instruments by physics, simulate a microphone array, play a
library recorded in a hall, build a hybrid that does not exist, choose a bar that is not 4/4 and a palette no
brief asked for. Most of the work below exists so that a good idea survives the render — not so that a bad idea
can pass a row.

So, out of the box:

1. **Have an idea.** One sentence about what happens, to whom, and one musical decision you would defend to a
   producer. If you cannot say what a listener should notice in the first ten seconds, you are not ready to write
   a note (`references/workflow/compose-first.md`, `composer_brief.json`).
2. **Write the music before the compliance.** Phrases, a hook, a density map, an ending. Then run the checklist.
   A piece written to satisfy the gate sounds like it (`references/workflow/compose-first.md`).
3. **Use the engine's depth when the piece needs it,** not to look thorough. A modelled `synth:` part, a
   `hybrid:` layer, a measured room, an odd bar, a library with the right room: each is a colour, and a colour
   that does not serve the piece is a distraction. Two instruments played well beat six played to fill a quota.
4. **Treat the defaults as a starting point, not a verdict.** The shipped mix defaults were chosen so a piece
   does not have to fight them (§5.3a in the checklist): adaptive gain staging with a crest guard, no automatic
   carving, one room, per-role sends, no automatic resonator bed, no rest dip. Leave them alone unless a
   measurement or the brief asks for a change.
5. **Prefer the bolder choice when both are defensible.** A safe 4/4 bed with a GM pad is a valid answer to a
   vague brief, and it is also the reason most cues sound alike. Say what you rejected and why.
6. **Ask only where the answer is the user's:** duration, forbidden instruments, whether to add ambience or SFX,
   and any relaxation of a row that matters to the piece (CHECKLIST.md §7 rule 20). Everything else is yours to decide and state.

A green gate says the render is not faulty. It does not say the piece is good, and no row measures taste.

---

## 1. Constraints

These are not negotiable.

| Constraint | Rule | What enforces it |
|---|---|---|
| Sound design stays in presets | Sound and space belong in `presets/`, notes in `scores/`, intent in `direction/`. Do not write synthesis, EQ, mixing logic or sound generation in a Python script. | the gate rejects it |
| Acoustic values are cited or measured | Do not guess formants, tuning, ranges or reverb times. Cite the knowledge base, a research note, or a measurement. | the gate rejects it |
| A failing gate row is a fact | Find its root cause (`scripts/rca.py`), then fix the score or the presets. Do not loosen a threshold, skip a row or suppress a failure. **The row's tier decides who may relax it** (`scripts/gate_tiers.py`): a tier-1 invariant cannot be relaxed by any profile or score, and the 17 tier-1 rows `rows.json` marks `"relax": "ask"` (the ones a bank, the engine or a codec can break) may be waived only by the user, recorded as `"waiver": true` by `gate_profiles.py relax --user-approved`. A tier-2 row may be relaxed or skipped with measured evidence, a written reason, and a root-cause verdict of `mismatch`. **If the fix would cost something very important to the piece** (the pressure the brief asked for, the declared figure, a deliberate dissonance), do not decide alone: ask the user (CHECKLIST.md §7 rule 20) before relaxing or waiving anything. | the tier map, `gate_profiles.relax_authority`, hard limits in code |
| Ambience and SFX only when asked | Do not add ambience, rooms or effects unless the user asks for them. | follow exactly |
| A preset needs research first | Every instrument, vocal and culture preset cites knowledge base `id`s. | the pipeline blocks without a research note |
| No inline EQ or spatial values in a score | A score holds track names and notes; EQ and placement live in the presets. | separation is strict |
| No project-specific values in the engine | Every fix is general; never hardcode a project, track or piece name. | required for engine changes |
| One role vocabulary | A track's `role` is a function from `scripts/roles.py`. A synonym goes in `roles.ALIASES`, never in a second list; a module that branches on a role string imports it. | unknown role raises |
| The subject is declared | `piece_type` and `focus` say what carries the piece. Never delete the figure, the bed or the groove to get past `focus.declared`. | the gate row names what is missing |
| Intent words resolve | Every emotion, register, scene and tension word must resolve in `references/data/presets/intent/`; a word that resolves to nothing, or to two concepts of one kind, is an error. | `intent.py check` |
| A band the samples lack is not fixed by EQ | An EQ shelf scales what exists. If a part's samples hold nothing above 8 kHz, or no loud layer, say so and use a preset `family`/`air` treatment or a bank that has it (`soundbank_audit.py`). Never name a part in engine code: a preset declares its `family`, the engine reads the family's data. | `realism.air`, `realism.sub_weight`, `preflight.choir_layers` |
| **One corrective law per part** | A part gets one brightness law, one saturator and one attack shaper, never a family law and a stem-wide stand-in on top of each other. `scripts/treatment.py` resolves them: the family's law replaces the stem-wide one, a percussion part keeps its front, a recorded library gets none, and the stem is level-matched afterwards so the treatment changes colour, never where the part sits. | `treatment.plan` / `treatment.apply`, the `[treatment]` line each render prints |
| **A recorded part is not re-roomed** | A library recorded in a hall already holds its room: a track the engine resolves as `recorded_wet` sends less to the project space, keeps its recorded stereo pair, and skips the one-layer SoundFont laws; a track resolved `sf2_dry` runs exactly as it did before. Say in the report which profile each part got. | `scripts/part_profile.py`, the `recorded_wet` numbers in `mix_defaults.json`, the `[mix] project mode` line |
| A part plays one note per key unless its engine is told otherwise | Round robin, a key-off, a slurred join and microphone sets are declared in the piece's `presets/performance/` and delivered by the part's engine: a bank carries them as banks the builder laid out (`<bank>.features.json`), a modelled instrument as `takes` of the same physics and as joined notes. A model has no key-off sample and no *recorded* microphone set: say so, never fake it. What a model does have is microphone *positions*, which are acoustics: `performance.mic_array` simulates them and is always reported as a **simulated** array, never as a recording. A feature is inert until the engine can deliver it. | `bank_performance.validate` and `presets.py validate`, `preflight.performance_features`, the bank's `.features.json`, `soundbank_audit.py` |
| The emotion arc is declared, from the brief and the research | Every project declares `presets/gate/chem/emotion_arc.json`: the user's brief quoted, the research notes it rests on, and the emotion words each section carries (step 4.10). Words come from `references/data/presets/intent/`; valence and arousal are read from `valence_arousal.json`, never typed. A flag is answered in the notes, never by editing the arc or a threshold | `emotion_trace.load_arc`, the pipeline's `[WARN]`, `section_emotion` in `arc_report.py --emotion` |
| A piece is directed, not generated | The craft pass (4.9) is written before the first note and reviewed after the render (9.4e). A green gate is not the review: a flat density, a copied bar, two competing leads or a blend that is a medley passes the gate and fails the director. | the written review in `STATUS.md`, `references/workflow/director-craft.md` |
| **Custom instruments are primary** | For an instrument that `knowledgebase/world_instruments_db.json` lists as `native_instrument_2` or `waveguide_required`, play the modelled `synth:<id>` (scaffold it: `python scripts/helpers/validate_world_instruments.py --scaffold <id>`) through its simulated mic array, and use a GM program or an SFZ patch only as the fallback or as a layer under it. A `closed_loop_future` entry is played by its approximation and says so in the report. Say which backend played every part. | `validate_world_instruments.py`, `instrumentation.parts[].why` in the sheet |
| **A hybrid is layers from different sources, chosen where each earns its place** | A `hybrid:<name>` (`scripts/hybrid.py`, a preset in `presets/hybrids/`) is two or more layers from **different** sources in one stem: `model` (a physical model), `sf2` (a General MIDI program through the SoundFont) and `sfz` (a recorded library such as the Sonatina Symphonic Orchestra, SSO). Pair them for a reason you can say in a sentence: SSO gives the recorded bow, breath or strike and its attack; the SoundFont gives sustain, weight and a band the recording lacks (SSO has no choir and no piano); a model gives a sub, a wail or a membrane neither has. `python scripts/instrument_notes.py suggest "<the brief>"` lists the recipes, `show <instrument>` gives the musical notes and Hollywood idiom for it, `scaffold-hybrid <instrument>/<recipe> --project <dir>` copies one into the project to be edited. A recipe copied without a reason of your own is the inherited palette again. An `sfz` layer names a `fallback` General MIDI program for a machine without the library. | `hybrid.problems`, `instrument_notes.py check`, `presets.py validate`, `sfz_libs.sfz_warnings` |
| **SFZ (SSO) is the secondary source, sfizz is its default player** | A part played by an SFZ library **alone** needs the user's request (`instrumentation.sfz_requested: true` in the sheet) or a written reason; otherwise SFZ is a layer inside a hybrid. The SFZ player order is `sfizz_render` (the default: CC1/CC11, pitch bend, pedal) -> libsfizz (`pysfizz`, note by note: no CC crossfade) -> the built-in `sfz_py.py`; a track or preset `sfz.backend`, or `MUSICGEN_SFZ_BACKEND`, overrides it. Install the player once with `python scripts/setup_project.py --sfz-engine`, the library with `python scripts/sfz_libs.py get sso --project <dir>`. A hybrid whose SFZ layers carry at least half the gain is resolved `recorded_wet` (it keeps the recorded room); say in the report which back-end played each part and which parts fell back. | `palette.report`, `feature.palette`, `sfz_render.resolved_backend`, `part_profile.resolve`, the `[sfz]` line the render prints |
| **An invented instrument is declared and layered** | An instrument that does not exist is a `hybrid:<name>` (a model layer and an SF2 or SFZ layer in one stem, `scripts/hybrid.py`) or an `instrument/2` preset marked INVENTED in its summary and notes, with the physics of each layer cited and its numbers called starting values. Never present one as a real instrument. | `hybrid.problems`, `presets.py validate`, `project_gate.track_problems` |
| **Each instrument is written to its notes, and the dynamics are directed** | Before a part's first note, read its page (`python scripts/instrument_notes.py show <instrument>`): the register where it speaks, the Hollywood idiom (job, dynamics, articulation, phrasing, what it does in a chase and at the end) and which source plays it. The dynamics ladder and arc shapes are `python scripts/instrument_notes.py dynamics`. A Hollywood-level cue has a written dynamic line (a long build, a stop-time silence, a loudest stretch that is long), not a flat velocity; write it in `STATUS.md` and in the score's `dynamics`. The notes are craft starting values, not measurements. | `references/data/presets/orchestra/instrument_notes.json`, `references/workflow/orchestral-hybrid-craft.md`, the director's review |
| **The palette is chosen, not inherited** | Run `python scripts/palette.py --suggest "<the brief>"` before the first note, then choose what the piece needs and write each part's `why` plus the instruments you weighed and rejected. The palette matters more than its headcount: aim for real variety (a third of the parts custom is a good target, four different instruments is a floor, not a goal), and never open with a default General MIDI band. GM is the fallback or a layer, never the default. | `feature.palette` (tier 3, advisory), `palette.report` |
| **The bar is chosen, not inherited** | Before the first note the sheet's `meter` block carries the bar, a real `why` and the bars you weighed and rejected (`meter.considered`); the candidates come from `python scripts/meter.py --suggest "<the brief>"` (step 4.9d). Default to *not* 4/4 — but 4/4 is a legitimate choice when the pulse is the subject (a groove, a march, a loop, a club cue, a hit on the downbeat, a pop hook), and it is the wrong reason to avoid it that the rule names, not the bar itself. | `feature.meter` (tier 3, advisory), `meter.decision_problems` |
| **A repeat is not a return** | A motif that returns is developed (a plan from `references/data/presets/development/plans.json`, or the project's own), not copied. The plan is written in STATUS.md and the return is measured. A part that repeats by design (a clock, a pedal, a groove cell) is listed in the brief's `copy_ok` and is not a defect. | `feature.theme`, `feature.form` |
| **An instruction is not a quota** | A number in this file (a count of parts, of bars, of rejected alternatives, of attempts) is a starting point for a decision. Meet it when it serves the piece; when it does not, write down why in `STATUS.md` and choose the music. Never add an instrument, an odd bar or a modulation to satisfy a count, and never remove one to satisfy a row. | the written reason, the director's review |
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
   every render as `preflight.composer_brief`.
4. **Real sources where they exist.** A space that has a measured impulse response declares it (`room.ir`, with source and
   licence); a modelled solo part can be a `spectral/1` instrument analysed from recordings (`scripts/spectral_model.py`);
   every other part plays its General MIDI program or its own model.

Then the checklist, in order. The research, the sheet and the gate are where the brief is tested, not where it is made.

---

## 2. Workflow, in order

The full order — every step, command and threshold — is `CHECKLIST.md` §2, moved there verbatim
from this file. Keep `<project>/STATUS.md` ticked as you go. The shape is:

| Phase | What it decides | The one command that gates it |
|---|---|---|
| 0 Preparation | what kind of request this is | `references/workflow/brief-reading.md` |
| 1 Understand & plan | the piece in one paragraph, stated assumptions | — |
| 2 Setup | the project's own gate profile, mix preset and metadata; the SFZ player once | `python scripts/setup_project.py --new-project <dir> --title "<Title>" [--hybrid <instrument>/<recipe>] [--sso]`, `python scripts/setup_project.py --sfz-engine` |
| 3 Research | idiom, bank limits, performance, space, emotion words | `python scripts/lessons.py find "<brief>"`, then `research_kb.py` |
| 4 Direction sheet | the direction, craft pass, harmony, development, meter, palette, emotion arc | `composer_brief.py check`, `emotion_trace.load_arc(<dir>)` |
| 5 Presets | instruments, hybrids (SSO + SF2 + model), family, bank, space, mix, performance | `python scripts/instrument_notes.py suggest "<brief>"`, `python scripts/presets.py validate --project <dir>` |
| 6 Gate profile | the piece's own profile (never a shipped one) | `python scripts/gate_profiles.py new <name> --from <closest> --project <dir>` |
| 7 Score | notes, roles, no inline EQ | `python scripts/preflight_lint.py <score> <dir>` |
| 8 Render & iterate | certify, or find the cause of a failure | `python scripts/pipeline.py <score> --project <dir> --max-attempts 5` |
| 9 Deliver | versions, tags, arc, expression, director's review, lessons | `python scripts/helpers/version_manager.py list --project <dir>` |

Three rules survive the move because they are not procedural:

- **One change at a time.** A failing row is measured (`rca.py`) before anything is edited; a row whose verdict is
  `mismatch` is relaxed through `gate_profiles.py relax`, never retried blind.
- **Five attempts that do not lower the FAIL count stop the loop.** Write the failure log and the verdict in
  `STATUS.md`, report, and ask. `gate_guard.py` enforces it.
- **A green gate is not the review.** Run the arc, expression and director's reviews and say what was not heard.

---

## 3. Read table

Open every file that matches the request before Phase 4. The table is `CHECKLIST.md` §3 (with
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

## 5. SFZ orchestra (secondary: a hybrid layer, or only when requested)

`CHECKLIST.md` §5, and the SFZ path's own table there (§3b): one patch per articulation, the
controller matched to the patch family, a written dynamics arc, and no claim of vibrato, glide or pedal the path
cannot send. SFZ (SSO) is the **secondary** source: by default it is a layer of a `hybrid:` next to a SoundFont or a model
(`references/workflow/orchestral-hybrid-craft.md`, `python scripts/instrument_notes.py`); a bare SFZ part needs the user's request. Balance every hybrid's layers by measurement (`python scripts/hybrid_balance.py <hybrid> --project <dir>`; the sources differ by up to 19 dB at one velocity, `knowledgebase/sound-design/hybrid-sf2-sso-mixing.md`), with its numbers in the project's mix preset under `hybrid_balance`, never in code.
The default player is `sfizz_render`.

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

## 8. Self-check before the reply

Answer the boxes in `references/workflow/self-check.md` yes/no in `<project>/STATUS.md`, and list in the reply what
was not checked.

**Critical boxes (often skipped):**
- [ ] `pipeline.py` ended with **0 FAIL** (every WARN listed with its cause)
- [ ] Ran `listen.py` OR said ears did not run
- [ ] `presets/gate/chem/emotion_arc.json` is filled from the brief and the research, and every `section_emotion`
      FLAG is reported with what was done about it
- [ ] The director's second review is written: what a producer would change first, and what was not measured

If a box is no, fix it or say which step was skipped and why.

---

## 9. Film, 10. The video mixer, 11. The humanize engine, 12. Libraries and creative agency

`CHECKLIST.md` §9–§12. They hold the cue/phases/presets/gate detail for scoring to picture, the
module ownership of the video mixer and the humanizer, and the library rules (a licence must be read before a
download; a custom model is verified with `model_check.py`; a hybrid is declared INVENTED). The creative-agency page
is `references/workflow/creative-agency.md`.

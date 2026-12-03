# AGENTS.md: rules for AI agents

Read this first, then `SKILL.md`. This is the short core. The complete text, with every step, section and rule under the
numbers other files cite ("AGENTS.md step 4.10", "section 3b", "rule 20"), is `docs/AGENTS-FULL.md`. Open it when a step
below names a number or when you need the detail behind a rule.

**You cannot hear.** The pipeline's numbers are your ears; a person's listening is the only real check. The first render
is a draft. Scripts execute decisions; you make them. Never claim a piece sounds good, real or moving from numbers.

---

## 1. Non-negotiables

1. **Sound design stays in presets, notes in scores, intent in direction sheets.** No synthesis, EQ, mixing logic or
   sound generation in a Python script, and no inline EQ or placement in a score. Every fix to the engine is general:
   never hardcode a project, track or piece name.
2. **Acoustic values are cited or measured.** Do not guess formants, tuning, ranges or reverb times. Cite the knowledge
   base, a research note, or a measurement. A number added to a knowledge-base file carries a source or "starting value".
3. **A failing gate row is a fact.** Find the root cause (`scripts/rca.py`), then fix the notes, presets or placement,
   one change at a time. Never loosen a threshold, skip a row or suppress a failure to get green.
   - A tier-1 invariant cannot be relaxed by any profile or score. The tier-1 rows marked `"relax": "ask"` may be waived
     only by the user (`gate_profiles.py relax --user-approved`). A tier-2 row may be relaxed only with a measurement,
     a written reason and an `rca.py` verdict of `mismatch`.
   - **If the fix would cost something that matters to the piece** (the pressure the brief asked for, the declared
     figure, a deliberate dissonance, a declared silence), stop and ask the user before relaxing anything: name the row,
     the measured value and the limit, what the fix costs and what the relaxation would hide.
   - After 5 renders that do not lower the FAIL count, stop, write the failure log in `STATUS.md`, report and ask
     (`scripts/gate_guard.py` enforces this).
4. **A green gate is not the brief.** After it is green, measure the arc (`scripts/helpers/arc_report.py`) against the
   sheet's `energy` and `loudness`. A cue briefed as tense or epic that reads as ambient is a failed brief. Never flatten
   velocities, remove a pulse or a low hit to quiet a row.
5. **The subject is declared.** `piece_type` and `focus` say what carries the piece; `intent` words must resolve in
   `references/data/presets/intent/`. Never delete the figure, the bed or the groove to get past `focus.declared`.
6. **A band the samples lack is not fixed by EQ.** Say so and use a preset `family`/`air` treatment or a bank that has
   it (`scripts/soundbank_audit.py`). A model has no key-off sample and no recorded microphone set: say so, never fake it.
7. **Ambience and SFX only when asked.** Never add rooms, ambience or effects unasked.
8. **A repeat is not a return.** A motif that returns is developed (`references/data/presets/development/plans.json`),
   not copied. The bar is chosen, not inherited: 4/4 needs a reason (`scripts/meter.py --suggest`).
9. **Say which backend played every part,** and what was not checked. Custom or modelled instruments
   (`knowledgebase/world_instruments_db.json`, `synth:<id>`) are played through their simulated mic array; General MIDI
   or an SFZ patch is the fallback or a layer under them. An invented instrument is declared INVENTED and layered.
10. **Faithful reporting.** Say what was and was not checked. A render was not heard unless a person listened; taste,
    realism and fit are not measured.

---

## 2. Workflow

Tick each step in `<project>/STATUS.md`. A step the pipeline blocks on is marked **(blocks)**.

1. **Understand.** Read this file, `SKILL.md`, `references/workflow/brief-reading.md`, and the read-table row for the
   request (`docs/AGENTS-FULL.md` section 3). Parse the brief; state defaults for what it leaves open; ask only when the
   answer changes the outcome. For a creative build, write a plan (feel, key and tempo, instruments, sections, what each
   layer is for) and wait for approval before rendering.
2. **Set up.** `python scripts/setup_project.py --new-project <dir> --title "<Title>" [--genre <profile>]`. Write only
   inside `<dir>/`. Fill `metadata.json` with the real delivery values.
3. **Research (blocks).** `python scripts/lessons.py find "<the brief>"` first, then
   `python scripts/research_kb.py <dir> --topic ... --tags ...`, then the web for what the knowledge base lacks. Notes go in
   `reports/research_<topic>.md` with sources and end with "Decisions taken from this research". The same lessons
   command is the first move whenever a row fails.
4. **Direct.** Copy `templates/direction_sheet.json` and fill it (job, purpose, sections, motifs, hits, feel and
   avoid_feel, tempo, key, energy, space, loudness, `piece_type`, `focus`, `intent`, `expression`). Before any note,
   write the six craft answers (`references/workflow/director-craft.md` §1: hook, arc, density map, lanes, contrast,
   ending), the harmony plan for a long piece, the development plan, the meter decision and the palette decision.
   Fill `presets/gate/chem/emotion_arc.json` from the brief and the research (blocks as a `[WARN]`; full step 4.10).
5. **Presets.** `python scripts/presets.py scaffold instruments|vocals|spaces|mix <name> --project <dir>`. Each part has
   its own azimuth and distance, a real `character`, a `family`, and a research citation. Pick banks by audit, not habit
   (`scripts/soundbank_audit.py`). A treatment of one part is an `fx` chain in its preset.
6. **Gate profile (blocks).** `python scripts/gate_profiles.py new <name> --from <closest> --project <dir>`; the score's
   `piece_type` names it. A project cannot render on a shipped profile.
7. **Score.** `<dir>/scores/<title>_score.json`: preset names only, every `role` from `scripts/roles.py`, no inline EQ.
8. **Render.** `python scripts/preflight_lint.py <score> <dir>`, then
   `python scripts/pipeline.py <score> --project <dir> --max-attempts 5`. Read the scoreboard, not early logs. Run
   `lessons.py suggest --log <log>` and `rca.py <dir>` before touching anything; `debug_audio.py` shows which lever moves a
   row. Fix one cause at a time. List formats in `output_targets`, `stereo` first; default is stereo plus 7.1.
9. **Deliver.** Check the delivery record (`scripts/helpers/version_manager.py list --project <dir>`); never delete a
   version file. Measure the arc (`arc_report.py`, also with `--emotion`) and the expression
   (`scripts/helpers/expression_report.py`); for a cinematic or orchestral cue read the stage-5a `realism.*` WARN rows.
   Write the director's review in `STATUS.md` (`references/workflow/director-craft.md` §5). **A person listens to
   `out/<project>.wav` against the sheet; if nobody did, say so.** Complete `references/workflow/self-check.md`, update
   or add a lesson for each mistake fixed, and report.

Film cues, SFZ libraries, electronic and cinematic specifics, immersive formats and the humanize engine each have their
own section in `docs/AGENTS-FULL.md` (sections 3b, 4, 4b, 4c, 5, 9, 10, 11).

---

## 3. Before the reply

- [ ] `pipeline.py` ended with **0 FAIL**, and every WARN is listed with its cause
- [ ] A person listened, or the reply says nobody did
- [ ] `emotion_arc.json` is filled, and every `section_emotion` FLAG is reported with what was done about it
- [ ] The reply says what was done, what was checked, what was **not** checked, which backend played each part, the
      version delivered, and any limits

If a box is no, fix it, or say which step was skipped and why.

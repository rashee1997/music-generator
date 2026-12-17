# PR 9: every preset kind declared, guided and project-extensible

Status: done in PR 152 (9a-9g). The guide sits folded inside the JSON box; the test length range stays 30-180 s.
Date: 2026-12-17.

## Goal
Today an AI can write JSON for 7 kinds well (guides) while 25 kinds exist, and a project can override a preset's
values but not what a kind accepts. PR 9 makes **every kind flex**: each kind declares its fields, carries an AI
guide, can be extended per project, and every designer page offers the same box/template menu.

## Where we are (verified)
- `scripts/presets.py:85-114`: 25 kinds, each with only a `required` key list.
- `mixer-ui/api/guides.py`: `STRICTNESS` and field builders for 7 kinds (model, hybrid, vocal, sfx, environment,
  space, fx). The other 18 fall back to nothing.
- `scripts/preset_schema.py`: `fields(kind)` is declared for environments, fx, spaces, sfx, vocals only.
- Preset layers (`presets.roots()`, `:67-70`): shipped, the user's library, then project roots, merged by name
  (`load`, `:162-173`). A project can patch a preset's values, never a kind's schema.
- Designer pages: JSON box first on Vocal/Ambience/Room/SFX (PR 5); the "Load a template..." menu exists on the
  Presets page only. The Rust engines read JSON only for the SFZ track spec (`sfz_core::spec`) and the model voice.

## Scope, in phases (each its own commit, tests passing)

### 9a. Declare every kind's fields
- In each engine's schema module, call `preset_schema.register_fields(<kind>, rows)` (the pattern biome, fx,
  spaces, sfx and vocals already follow). Remaining kinds: instruments (done via instrument_engine), cultures,
  styles, soul, mix, voice, materials, calls, gate, outputs, layouts, sfzlib, performance, video, film, ear,
  humanize, intent, mic_models, mic_rigs, mics, chem.
- `preset_schema.fields(kind)` then answers for every kind, from the engine's own tables.

### 9b. A guide for every kind
- `guides.py`: one `STRICTNESS` entry and one field builder per kind, read from the engine's tables (as the 7 do).
- The `RULES` line states each kind's real strictness (refused / warned / ignored / clamped), taken from what its
  validator does, not assumed.

### 9c. Project-based preset schemas
- A project may extend a kind's declaration with `presets/<kind>/_fields.json` (the leading `_` keeps it out of
  `load`, whose files are presets by name). `preset_schema.fields(kind)` merges it over the shipped rows.
- The validators stay the source of truth: an extension documents fields the engine already reads; it cannot make
  an unread key render. `mixer-ui/api/presetlib.check` reports an extension naming a key the engine ignores.
- A project override of a *preset* keeps working as now (deep merge by name).

### 9d. Template menu on every designer page
- `jsonBox` already accepts `templates()`/`template(name)` (PR 5). Wire them into the Vocal, Ambience, Room and SFX
  pages (the Presets page has it), from `designer.templates`.

### 9e. UI enhancement
- The guide is shown inside the box (a foldable "Guide" above the textarea), not only in the copied JSON.
- A "Copy for an AI" button (guide + preset together).
- The strictness line under the box, in plain words, per kind.

### 9f. Preflight and QA gate
The gate machinery already exists per feature (`preflight_lint.py` rows like `preflight.range`, `preflight.fx_project`,
`preflight.sfx_length`; `lint_coverage.py` maps each gate row to what catches it before a render; `project_gate.py`
checks a track's sfx/vocal/environment/space preset; `presets.preset_problems` is the per-kind validator). PR 9
extends it rather than adding a second system:
- `preflight.preset_fields`: WARN when a project's `presets/<kind>/_fields.json` names a key the engine's own
  declaration does not read (so an AI's typo in a project schema is visible before a render, not silent).
- `preflight.preset_keys`: WARN when a track's preset carries a top-level key its kind ignores (the strictness table
  already says which kinds ignore: spaces, vocals, voice), so "ignored" is reported once per preset.
- `lint_coverage.py`: one entry per new row (what catches it, or why only audio can).
- The quality gate (`quality_gate.py`) is unchanged: no new audio row is claimed; the two above are pre-render rows.
- The strictness a guide states must match the gate: a test compares `guides.STRICTNESS[kind]` with the policy the
  kind's validator and these rows actually implement.

### 9g. Skills, AGENTS, KB and references
- `SKILL.md` / `AGENTS.md` (300-line cap: replace, do not append): the JSON box is the way to author any kind, and
  the per-kind guide is where an AI learns its fields and strictness.
- Knowledge base: a new `knowledgebase/musicology/`-style note is not needed; instead add the strictness table to
  `references/workflow/preset-library.md` (one row per kind).
- References: the six kind pages already say their strictness (PR 151); add the project `_fields.json` extension to
  `references/workflow/preset-library.md`.

### 9g. New presets, only where there is a gap
- A template for each kind that has none (the `templates()` list says which): a shipped, check-passing example so
  "Load a template..." is never empty.

## Python engine updates
- `scripts/preset_schema.py` (project merge of fields), the per-engine schema modules (9a), and no renderer change:
  this PR changes what is declared and shown, not what is rendered.

## Rust engine updates
- Needed only if 9c/9e touches what the wasm engines read. `sfz_core::spec` and `model_voice` read a track/preset
  spec through `sfz_core::json`; a `_fields.json` is never part of those. Expected: **no Rust change**. If a
  designer needs the field list in wasm, `sfz_core::json` already exposes `keys()` to do it.

## Tests
- `tests/test_preset_schema.py`: a project `_fields.json` extends and overrides a kind, and nothing unread is promised.
- `tests/test_guides.py`: every kind in `presets.KINDS` has a guide with all sections, and its strictness matches the
  validator (a model of each validator's policy).
- `tests/js`: the template menu and guide fold call their callbacks.
- Parity: the preset validation output stays byte-identical (the PR 2/3 method).

## Risks
- 18 new guides is a lot of text; they are generated from engine tables, so correctness beats length.
- A project `_fields.json` could promise a field the engine ignores: `presetlib.check` reports it.
- The AGENTS.md cap means a real replacement, not an addition.

## Open choices for you
1. Do all 25 kinds in one PR, or split (9a-9b first, then 9c-9e)?
2. Should a project `_fields.json` also carry the `for_an_ai` guide text (so a project can teach its own vocabulary)?
3. UI: the guide inside the box, or a separate panel?

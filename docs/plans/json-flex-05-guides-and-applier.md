# PR 5: AI guides + the JSON preset applier on every designer

Status: plan only. No code changed.

## Problem (verified)
Every designer already has the shared JSON box (`mixer-ui/web/js/jsonbox.js`, PR 125), but:
- "Show an example" returns a bare shipped preset: no field list, ranges or rules;
- there is no "Load a template..." menu (only the instrument page has one);
- the box sits low on the page (the instrument page moved it to the top);
- the fx kind has no example at all (`EXK` in `presetsview.js:13` skips it) and nothing to hear it on.

## Changes

### New `mixer-ui/api/guides.py`
One function per kind, each returning JSON-carryable lines in the shape of `testbed.single_guide`
(`testbed.py:472-501`):
`GOAL`, `RESEARCH FIRST`, `CHOOSE`, `WRITE`, `RULES`, `LISTEN`, `EXAMPLE`.
- The `WRITE` field list comes from `preset_schema.fields(kind)` (PR 2), i.e. from the engine's own tables:
  `instrument_engine.schema` (TOP_V2, VOICE_V2, EXCITE_PARAMS, RESONATOR_PARAMS), the vocal schema and clamp
  ranges (`V.schema`, `V.ranges`), `fx_engine.spec.library()`, `environment.PRIMITIVES/_params/LAYER_KEYS`,
  `sfx.PRESET_KEYS/MIX_KEYS/GENERATORS`, rooms materials/limits, biome schema.
- `RULES` states the kind's real strictness:

| Kind | Unknown key | Out of range |
|---|---|---|
| instruments | error (`schema._unknown:107-111`) | error |
| fx | error (`spec.py:244-246`) | error (`spec.py:239-240`) |
| sfx | error (`sfx.py:514`) | error |
| ambience scene/biome | error | error |
| ambience layers | problem, warn (error in project mode, `environment.py:820-823`) | per primitive |
| vocals | warn + ignored (`config.py:120-121`) | clamped with a warning (`config.py:222-233`) |
| spaces | silently ignored | ignored |
| voice | ignored | error (`voice_engine/preset.py:86-97`) |

- `CHOOSE` pushes creativity: combine layers, stack effects, offset bells and strings a few degrees, use an
  installed plugin when the engine lacks an effect, try an odd meter - while `RULES` holds quality (cite only
  what was read, mark guesses "starting values, not measured", no ambience/sfx unless asked).

### API
- `designer.example()` (`designer.py:629-706`): add the `fx` kind; attach `for_an_ai` for every kind.
- Strip `for_an_ai` before every check and on save (`presetlib.check`, `ambience.check`, `rooms.analyze`,
  vocal check, save), as `testbed.py:43` already documents.

### Pages
- `vocaldesigner.js`, `roomdesigner.js`, `ambdesigner.js`, `sfxdesigner.js`, `presetsview.js`: box at the top
  (folded `details`, closed by default), a "Load a template..." menu (shipped presets that pass their check,
  smallest first), and "Copy for an AI" (guide + current preset together). `jsonbox.js` gets the two menu actions
  once, so each page only passes its callbacks.

## Tests
- New `tests/test_guides.py`: for every kind, the guide's `WRITE` keys are a subset of the keys the kind's own
  check accepts (a guide may not promise what the engine ignores); every guide has all seven sections; the
  `EXAMPLE` preset passes the kind's check.
- `tests/test_mixer_*.py` for the API stripping (`for_an_ai` never reaches a validator or a saved file).
- `tests/js`: the template menu and copy action call the right callbacks.

## Agent instructions
- `AGENTS.md`: one line that a designer page's JSON box carries the AI guide and that `for_an_ai` is ignored on
  Apply and dropped on save. (AGENTS.md is capped at 300 lines; trim an older line if needed.)
- `CHECKLIST.md`: in the preset-authoring step, use the page's guide and template menu instead of hand-writing JSON.
- `SKILL.md`: keep to the existing pointer style; add the guide to the designer's description only if it changes
  the user-facing workflow (it does not).

## References
- `references/workflow/preset-library.md`: how the guide, template menu and Copy-for-an-AI work.
- `references/instruments-and-vocals/natural-instruments.md`, `references/sound-design/fx-engine.md`,
  `references/spatial/environments-as-presets.md`, `references/spatial/room-engine.md`,
  `references/sound-design/sound-effects.md`, `references/instruments-and-vocals/vocal-engine.md`: each gets a
  short "writing this kind as JSON" section pointing at its guide and its strictness line.

## Risks
- Guides for big kinds (biome, physical rooms) will be long; they are generated, so correctness beats length.

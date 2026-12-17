# PR 7: fx chain preview (new work)

Status: plan only. No code changed.

## Problem (verified)
The FX tab plays a chain on a stem that exists in a project, but the Presets page has nothing to play a chain on
(`presetsview.js:263` literally says "An fx chain is heard on a part"), and the fx kind has no example
(`EXK` at `presetsview.js:13`).

## Changes
1. New endpoint `presetlib.fx_preview {chain, source}`: render a short built-in test clip
   (`source`: `piano` phrase, `pad`, `drum` loop, `voice`) and run it through `fx_engine.apply`
   (`fx_engine/__init__.py:196-248`), returning a WAV plus the chain check.
2. The test clips are shipped small WAV/JSON fixtures (chosen once, cached), so no project is needed.
3. Presets page, fx kind: a Play button and a source picker, plus "Show an example" now that `EXK` covers `fx`.
4. Route in `mixer-ui/api/server.py` next to the other preset routes.

## Tests
- `tests/test_mixer_*.py`: the endpoint refuses a bad chain with the `fx_engine` problems; a valid chain returns
  audio of the clip's length; an unknown source is refused.
- `tests/test_presetlib*.py` if present, else a new focused test file.

## Agent instructions
- The fx guide (`guides.py`) says how to hear a chain on the Presets page, and that a pedalboard plugin effect
  works only where pedalboard is installed.

## References
- `references/sound-design/fx-engine.md`: the preview endpoint and the test clips, and what a chain preview can and
  cannot show.

## Risks
- Depends on the test clips being representative, and on pedalboard being installed for plugin effects (not in CI).

# Handover: designer pages (layered SFX, ambience timeline, room audition, singers, naming)

Branch: `claude/epic-heisenberg-kq0eep`. Written 2026-12-17 for the next agent picking this work up.

## What the user asked for

Messages from the user, in order (paraphrased where the original was typed fast):

1. Make the Rust and wasm engines faster. Done in earlier commits: 5ac7665, f94b305, f4c5e03.
2. Make live preview fast and faithful to the final render. Same earlier commits.
3. Rust SFZ engine and faster effect prints. Same earlier commits.
4. "Designer page has lots of issues": they want
   - multi-singer vocals with a timeline UI,
   - SFX that is seriously flexible, not a toy,
   - the same for ambience.
5. "Implement all, and update the JSON instructions UI for the new multilayered vocals, SFX and ambience."
6. The room designer has no way to test room physics on live or sample audio.
7. Preset names must be real names, not `my_sfx`. Inside ambience, use real element names (`dawn_chorus_robin`), never `bird2`.
8. SFX could only use predefined recipes, and the AI instructions only listed predefined SFX. Some presets show "no file available". Keep an FX designer in the studio as well.
9. In the instrument designer:
   - a saved preset could not be replaced,
   - "New design" still loaded the same preset,
   - pasted JSON did not apply,
   - a single instrument made no sound,
   - the JSON schema had no proper AI instructions.

## Done and verified (browser runs with Playwright against `mixer-ui/api/server.py`, plus the test suite)

| Area | Where | What was checked |
|---|---|---|
| Layered SFX engine | `scripts/sfx_engine/layers.py`, `oneshot.py`, `sfx.py` | `tests/test_sfx_layers.py` (9 tests); a starter passes the hit check |
| SFX layered editor | `mixer-ui/web/js/sfxdesigner.js`, `mixer-ui/api/sfxdesign.py` | drag, render, fx chain; "⚠ files" on presets whose files are missing (the 4 `trailer_*` ones) |
| Shared timeline | `mixer-ui/web/js/tlkit.js` | used by SFX, ambience and singers |
| Ambience timeline | `scripts/environment.py`, `mixer-ui/api/ambience.py`, `mixer-ui/web/js/ambdesigner.js` | see the details below |
| Room audition | `mixer-ui/api/rooms.py`, `mixer-ui/web/js/roomdesigner.js` | see the details below |
| Naming | `mixer-ui/web/js/naming.js`, all designers, `guides.py` | see the details below |
| FX tab in the studio | `app.js` (second `createFxPanel`), `fxpanel.js` | the tab opens and shows the rack |
| Instrument designer | `designer.js`, `designer.py`, `guides.py` | see the details below |
| Singers (vocal arranger) | `mixer-ui/api/vocalarr.py`, `mixer-ui/web/js/vocalarranger.js`, routes in `server.py` and `api.js` | see the details below |

Details for the rows that needed more room:

- **Ambience timeline**
  - Layer windows: `start_s`, `end_s`, `fade_s`.
  - A new `sfx_hits` primitive.
  - Old environments render bit-identical.
  - A render started mid-piece matches the full render.
- **Room audition**
  - New sources to hear the room with: your own file (`upload`), an engine instrument played dry (`instrument`), and the raw IR (`ir_only`) for a live convolver.
  - The **Live** button sends the microphone, or the loaded file on a loop, through the engine's IR. The IR re-fetches after every edit.
  - Tested in `tests/test_mixer_roomdesigner.py`.
- **Naming**
  - Placeholder names are refused at save.
  - The guides carry NAMING lines.
- **Instrument designer**
  - A reopened project preset saves in place.
  - The left list offers "Blank physical model", which renders.
  - A refused audition shows the engine's reason in the page.
  - `MODEL_SKELETON` in `guides.py` passes the engine check.
  - Single keys play: tested on theremin, bonang, violin, flute and guitar.
- **Singers (vocal arranger)**
  - It is the studio tab "Singers" and is also in the design menu.
  - Format `vocal_arrangement/1`, saved in `presets/vocal_arrangements/`.
  - Lyrics map to engine syllables (`lyric` is what is shown, `syl` is what is sung).
  - Diatonic harmony helper.
  - Each singer renders through `designer.audition`.
  - Play all places the parts with level and pan in the browser.
  - Send to score writes each part's notes and voice, without pan or gain.
  - Tested in `tests/test_vocalarr.py`, and in the browser: example trio, play all (3 renders), fit words, add a harmony, typing keeps focus, save.

## Done after this handover (2026-12-17)

- `guides.py`: the environment guide describes the layer window and `sfx_hits`; `guide('singers')` (also `vocal_arrangement(s)`) returns `vocalarr.guide()`, and the Singers JSON box shows it and copies it like the other designers.
- `docs/MIXER-UI.md`: a short "The other designers" section.
- Singers: the dynamics lane draws a line at 1.0 (and an empty list draws at 1.0, not at the 1.5 top). Send to score checked on a scratch copy of `jaguar_chase` (writes, refuses a clash until replace, backs up, leaves the score's other keys alone); it now says when the score's tempo differs from the arranger's.
- Play all stays one render at a time: the page already asks in parallel, but `designer.audition` runs inside `ENGINE_LOCK` (the presets' project roots and the render report are global), so parallel renders would need that state made per call first.

## Not done (pick up here)

1. **Guides and docs (task #8)**
   - `mixer-ui/api/guides.py` `_environment_fields` does not yet describe the layer window (`start_s`/`end_s`/`fade_s`) or `sfx_hits` (keys `at_s, sfx, seconds, gain_db`).
   - The singers guide only exists inside the arranger example: `vocalarr.guide()`, exposed through the `for_an_ai` key that `vocals/example` returns. It is not wired into `guides.guide(kind)`, because an arrangement is not a preset kind.
   - `docs/MIXER-UI.md` does not yet cover layered SFX, the ambience timeline, room Live and upload, the FX tab, Singers, or the naming rule.
2. **Singers, follow-ups**
   - Send to score is tested only via the API code path. It has not been clicked through in the browser against a real score: try it on a scratch copy of a project, because it writes the score (backed up to `.ui_backups/`).
   - Play all renders the singers one after another on the server: about 12 s for 3 singers the first time, cached afterwards. Parallel renders would need a look at the server's render lock.
   - The `sung_as` spelling rule is a starting value, not a dictionary ("love" becomes "lov", "break" becomes "bik"). The user corrects these per note.
   - The dynamics lane's default line draws near the top of its lane. Check `tlkit` curve scaling with `max: 1.5`.
3. **Pre-existing failures, not caused by this work** (checked on stashed code):
   - `test_mixer_sfxdesign::test_every_starter_renders_and_passes_the_hit_check`: the trailer source files are not downloaded.
   - `test_biome_baseline.py`, 2 tests: the baseline lacks newer environments.
   - `test_fx_engine`: defaults and reverse swell.
   - `test_rust_parity`: doppler, because `sounddevice` is missing.
4. Nothing was heard by ear: every audio check is a level or peak measurement, or a check that a buffer started.

## How to run what was used

```bash
.venv/bin/python mixer-ui/api/server.py --port 8801 --projects projects --no-state
```

Restart the server after any API Python edit.

- The test project is `jaguar_chase`, with pid `5e99ac3139b5` (the pid is derived from the path).
- Playwright scripts in a page test must wait for `window.__mixer.audio.session && window.__mixer.studio` before calling `window.__mixer.studio.open('<view>', {from})`.
- View ids: `presets compose room ambience instrument vocal singers sfx fx project`.

Rules that shaped the code (see AGENTS.md):

- No project names in engine code.
- Sound design stays in presets.
- The arranger's pan and gain are heard in the arranger only; the mix preset places parts.
- Never loosen a gate.

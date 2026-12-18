# Plan: one plugin engine for VST3 (and CLAP), readable by an AI

Status: plan only. No code changed.
Date: 2026-12-18. Asked for by Rasheedh on 2026-12-18 (voice call): research the code and the web, plan well, one PR.
Starts after SFZ A6-A8 are merged (his order: "SFZ A6 to A8 must be implemented first, then this").

## In plain words

Today the repo can already load a VST3 through DawDreamer and a CLAP through the Rust engine, but the pieces sit in
seven separate files, and an AI cannot tell what a plugin like BBC Symphony Orchestra Discover has inside it or how
to play it. This plan puts every plugin piece into **one package, `scripts/plugin_engine/`, with one small API**.
It then adds five things, in small PRs:

1. **Scan**: find every VST3 installed on the PC (the standard Windows folders), once, and keep a list.
2. **Knob list as JSON**: for each plugin, write out every knob with its name, range, default and text values, so an
   AI can read it and set knobs by name ("Reverb" to 0.3, or a dropdown by its text).
3. **A small MIDI map file per instrument plugin**, written once from the maker's manual: which CC is dynamics (BBC:
   CC1), which is expression (CC11), and which key switches each playing technique. The knob list cannot show these,
   because they go in as MIDI, not as knobs.
4. **A template and a worked example for our own MGP plugins**, so an AI can make a new effect by copying it.
5. **Presets and web sliders**: save the plugin's full state plus the named key knobs into the preset JSON, and show
   the knobs as sliders in the mixer page. The real plugin window opens on your PC with one button; the browser never
   runs the plugin itself (it can't).

Decisions he made on the call: **DawDreamer, kept inside the package, no new Rust** ("Rust vendaam, DawDreamer
better"). The existing CLAP code moves into the same package unchanged and gets no new work now. Pedalboard stays for
its own built-in effects, not for loading third-party plugins.

## What is there today (checked in the code, master 7df2a69)

| Piece | File | What it does | Gap found |
|---|---|---|---|
| VST3 host | `scripts/vst3_host.py` (176 lines) | DawDreamer: effect over a stem, instrument from events, `params` CLI, state file load/save, automation 0..1 | sends **notes only**: no CC, no key switches; no pre-roll, so a sample library can start silent; latency not trimmed; output cut to 2 channels without picking a bus |
| CLAP host | `scripts/clap_host.py` + `scripts/rust_engine/src/clap_host.rs` (clack-host 0.2, feature `clap`) | same shape for CLAP, per-note modulation | none needed now |
| Catalog + download | `scripts/plugin_fetch.py`, `references/plugins/open-source-plugins.json` | open-source plugins fetched on demand, SHA-256 checked; also the folder search and the state-file helpers | `SYSTEM_DIRS` is a second copy of the folder list in `plugin_updates.py` |
| Folder scan | `scripts/plugin_updates.py` `scan_vst3()` | finds `.vst3` bundles and reads their version | knows nothing about instrument vs effect or parameters |
| Pedalboard VST door | `scripts/fx_engine/host.py` `external()` | `pb.load_plugin(path)`, params in the plugin's own units, 256-sample blocks | he finds it unreliable for VST; a third way to load the same plugin |
| fx entries `vst3`/`clap` | `scripts/fx_engine/host.py` `vst3()`, `clap()`; checks in `fx_engine/spec.py:272-290` | route to the two hosts | fine |
| Instrument tracks | `scripts/render_natural.py:1113-1123` (`vst3:` / `clap:`) | humanise, then call the host | `_prepare_editing` (`render_natural.py:915-930`) **drops key-switch notes for every part that is not SFZ**, although `articulation_map.py` says key switches are for "samplers and VST3 instruments" |
| MGP plugins (the repo's own format) | `scripts/plugin_host.py` (676 lines), `plugins/` | Python/WASM effects, panels, manager | fine; folds in so "plugins" means one place |
| Live preview | `scripts/mixing/live_fx.py` `OFFLINE` | which effects need a print | `vst3` and `clap` are missing from `OFFLINE`, so "Print for preview" is never offered for them (fx.js already treats unknown types as offline) |
| Web | `mixer-ui/api/plugins.py`, `mixer-ui/web/js/pluginmgr.js` | MGP manager, catalog tab, updates | no knob view for VST3/CLAP |
| Articulation maps | `scripts/rendering/articulation_map.py`, `references/data/presets/articulation_maps/sampler_keyswitch.json` | Cubase-style expression maps: `keyswitch`, `cc`, `program`, `channel` per technique | already the right format for key switches; the VST3 host ignores what it produces |
| SFZ dynamics → CC | `scripts/sfz_render.py:23,148,307` (`"cc": "expression"` → CC11/CC7/CC1) | turns the dynamics curve into a controller lane | reuse the same rule for plugins (import, don't edit) |

`requirements.txt:61` has `# dawdreamer==0.9.0` commented out: DawDreamer is an optional install today and stays one.

## What the web research says

- **DawDreamer 0.9.0 API** (read from the installed wheel's own docstrings and `Source/PluginProcessor.cpp` on
  GitHub, Oct 2026): `make_plugin_processor`, `get_parameters_description()` returns per knob `index, name, label,
  category, numSteps, isBoolean, isDiscrete, text, defaultValue, defaultValueText, min, max` (min/max as text) and the
  list of value strings; `get_parameter_range(i)` maps 0..1 to text; `set_parameter(i, 0..1)`; `set_automation`;
  `save_state/load_state(file)` (the whole plugin state, DawDreamer's own file format); `load_vst3_preset(.vstpreset)`;
  `add_midi_note` (notes only); `load_midi(file, all_events=True)` (every MIDI event, so CCs too);
  `get_latency_samples()` ("DawDreamer doesn't compensate this"); `set_bus`, `enable_all_buses`;
  `open_editor()` is blocking and **only works on the main thread with a display**. Python 3.11-3.14, Windows x64
  supported. GPLv3. <https://github.com/DBraun/DawDreamer>, <https://dirt.design/DawDreamer/user_guide/plugin_processor.html>
- **Compatibility** (<https://dirt.design/DawDreamer/compatibility.html>): Windows is "best compatibility overall";
  "some .vst3 plugins work, some don't (test individually)"; "some plugins require GUI interaction for
  initialization ... may need open_editor() before use". Spitfire LABS is listed as working; on macOS it "might need
  time.sleep(1)". Issue #78 (<https://github.com/DBraun/DawDreamer/issues/78>): LABS rendered empty or dropped notes;
  workarounds were waiting before render, taking two channels of its 32, and opening the editor once and saving a
  state. No clean fix. So **BBC SO Discover through DawDreamer is unproven until we try it on his PC** (PR 2 ends
  with that test).
- **BBC SO Discover manual** (Spitfire, <https://www.spitfireaudio.com/cdn/shop/files/BBC_Symphony_Orchestra_Discover_User_Manual.pdf>):
  CC1 Dynamics, CC11 Expression, CC7 gain, CC10 pan, CC19 reverb (Appendix C, p. 23). 35 instruments, 47 techniques,
  one mix signal (p. 3); each instrument is a preset with its techniques (p. 8); techniques switch by key switches you
  can move and show with "SHOW KEYSWITCHES" (pp. 10, 12); **the manual does not print the key-switch note numbers**,
  so the map's notes are filled once on his PC from the plugin's own display. Installed through the Spitfire app;
  library and plugin must sit in the same folder or the preset list is empty (pp. 4-5, 19). VST3 is one of its
  formats (p. 6).
- **VST3 folders** (Steinberg, <https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical+Documentation/Locations+Format/Plugin+Locations.html>):
  Windows user `%LOCALAPPDATA%\Programs\Common\VST3\`, global `C:\Program Files\Common Files\VST3\`; macOS
  `~/Library/Audio/Plug-ins/VST3/`, `/Library/Audio/Plug-ins/VST3/`; Linux `~/.vst3/`, `/usr/lib/vst3/`,
  `/usr/local/lib/vst3/` (and the lib64 twins).
- **Licences**: VST3 SDK is MIT since 3.8 (<https://steinbergmedia.github.io/vst3_dev_portal/pages/VST+3+Licensing/VST3+License>);
  we don't use it directly anyway. DawDreamer is GPLv3, and GPLv3/AGPLv3 section 13 lets the two be combined, AGPL
  terms applying to our part (<https://en.wikipedia.org/wiki/AGPLv3>). So the core stays
  AGPL. BBC SO is proprietary: the repo never ships it, its samples or its state files; the map file holds only CC
  numbers and technique names, which are facts from the manual. Not legal advice.

## Decision: DawDreamer inside one package, no new Rust

- DawDreamer already works in the repo, hosts VST3 (and VST2/AU), reads every knob, saves state, opens the plugin
  window and takes CCs through a MIDI file. That covers everything asked.
- A Rust VST3 host would be new code to write and maintain; he ruled it out.
- CLAP: the clack-host code already exists and works; it moves into the package as the `clap` backend, unchanged.
  DawDreamer does not host CLAP (no CLAP code in its `Source/` folder), so new CLAP features (scan, knob JSON, maps) wait until he asks.
- Pedalboard keeps its built-in effects (compressor, EQ and the rest). Its `external` door stays working for old
  projects, unchanged in sound, but new projects and the AI guide use `vst3`, and the gate warns on `external` in a
  new project.

## The one package: `scripts/plugin_engine/`

```
scripts/plugin_engine/
  __init__.py     the API below, nothing else is imported from outside
  vst3.py         DawDreamer backend          (from scripts/vst3_host.py)
  clap.py         Rust clack-host backend      (from scripts/clap_host.py, unchanged)
  pedalboard.py   the old `external` door      (from fx_engine/host.py external(), _load(), _external_curves())
  catalog.py      open-source catalog/download (from scripts/plugin_fetch.py)
  state.py        state files + preset blocks  (project_file/load_state_bytes/save_state_bytes from plugin_fetch.py)
  scan.py         one folder list, one scan    (SYSTEM_DIRS + scan_vst3 from plugin_fetch.py and plugin_updates.py)
  midi.py         notes + key switches + CC lanes into one MIDI file for load_midi   (new, PR 3)
  maps.py         per-plugin MIDI map files    (new, PR 3)
  worker.py       a child process that holds one loaded plugin for the web page    (new, PR 5)
  mgp.py          the MGP format               (from scripts/plugin_host.py)
  updates.py      what changed                 (from scripts/plugin_updates.py)
  __main__.py     python -m plugin_engine scan | params | probe | edit
```

The API every caller uses:

```python
plugin_engine.scan(formats=('vst3',))               # installed plugins: name, vendor, format, kind, path, version
plugin_engine.describe(ref)                          # the knob JSON (cached), see PR 2
plugin_engine.effect(x, sr, entry)                   # fx entry {"type": "vst3"|"clap"|"external", ...}
plugin_engine.instrument(track, events, sr)          # a vst3:/clap: part
plugin_engine.map_for(ref)                           # the MIDI map, see PR 3
plugin_engine.save_preset(ref, state_file, params)   # see PR 4
```

Old module names (`vst3_host`, `clap_host`, `plugin_fetch`, `plugin_updates`, `plugin_host`) stay as thin shims that
import from the package, each with a removal note, following `scripts-modularization.md` (shim only when needed, owner
and removal condition stated). `fx_engine/host.py` `vst3()`, `clap()`, `external()` become one-line calls into the
package. `render_natural.py:1113-1123` calls `plugin_engine.instrument`.

## Testing order (VST3 first)

DawDreamer hosts VST3, so every test uses the VST3 build of a plugin.

1. Free open plugins already in `references/plugins/open-source-plugins.json`, fetched with `scripts/plugin_fetch.py`:
   **Surge XT** (instrument) and **Dragonfly Reverb** (effect). They prove scan, knobs, an effect chain and a MIDI
   render before any paid or closed plugin.
2. **BBC Symphony Orchestra Discover** (free from Spitfire, a small download, about 200 MB), then optionally
   **Spitfire LABS**. Both run in Spitfire's own player and are installed by him through the Spitfire app. We never
   bundle, fetch or redistribute them; the engine only finds them in the VST3 folders.

## Hybrid orchestra: BBC parts with our SFZ parts

One arrangement can mix BBC Discover parts (their hall sound) with our SFZ parts (legato and vibrato control).

- BBC samples already carry their hall (Maida Vale Studio 1). Adding our room on top gives two halls and a muddy
  sound. So a BBC part gets **no room or only a light one**: PR 3 marks `vst3:` parts whose map says
  `"recorded_room": true` as `recorded_wet` in `scripts/mixing/part_profile.py`, with `input_dryness` from the map
  (1.0 = no send, about 0.7 = light), and keeps the plugin's own reverb knob (Discover's CC19) at 0 unless he asks.
- Our SFZ parts get the shared room, chosen to **match the BBC hall** (a large studio hall, similar decay), so both
  sit in one space.
- `bbc-so-discover.json` (PR 3) carries `"recorded_room": true`.

## The PRs (one at a time, each merged on his word)

### PR 1: gather into `scripts/plugin_engine/`, plus the MGP template (M, no sound change)
- Move the files as listed above; shims at the old names; one folder list (Steinberg's, plus `MUSICGEN_VST3_PATH`
  and `MUSICGEN_CLAP_PATH`) used by download search, updates and scan.
- Add `vst3` and `clap` to `live_fx.OFFLINE` so "Print for preview" is offered for them (`test_live_fx.py` keeps
  the list equal to fx.js, which already treats them as offline).
- **A new-plugin template and one worked example for our own MGP format** (asked for on 2026-12-18: "a template and
  example make it useful for an AI that has to create a new plugin"). Today `docs/PLUGINS.md` "Writing one" only says
  to copy `plugins/tilt/` or `plugins/meter/` and edit it.
  - One skeleton, `templates/mgp/processor/`: `plugin.json` with every field filled by a placeholder, and a
    `plugin.py` with `TODO` only where the DSP goes. It sits outside `plugins/`, so discovery never loads it.
  - One worked example, `plugins/drive/`: a one-knob soft-clip drive with a Python twin and a short `README.md`
    that walks from an empty folder to `{"type": "plugin:drive"}` in a chain. No Rust/WASM build: `tilt` already
    shows that.
  - No new command and no analyzer template: copy the skeleton folder, then `check` as today.
  - `docs/PLUGINS.md` "Writing one" points to the skeleton and the example.
- Tests: existing `test_plugin_fetch.py`, `test_live_fx.py`, `test_fx_engine.py` pass unchanged; a test that every
  old import name still works; a render of a chain with a `vst3` entry is skipped when DawDreamer is missing; `drive`
  passes `check` and runs in a chain.

### PR 2: scan, knob JSON, and the probe on his PC (M, no sound change)
- `python -m plugin_engine scan`: walks the folders, reads `Contents/Resources/moduleinfo.json` for name, vendor,
  version and category (Instrument or Fx), writes `~/.config/music-generator/plugins/index.json`. Each plugin is
  loaded in a **child process with a timeout**, so a plugin that crashes or hangs never takes down a render or the
  page.
- `python -m plugin_engine params <ref>` writes `~/.config/music-generator/plugins/<slug>.params.json`:
  every knob with DawDreamer's fields (index, name, label, category, default, discrete, steps, min/max text, value
  strings) plus a short text table from `get_parameter_range`, so a knob can be set by number (`0.35`), by name or
  `#index`, or by its own text (`"Hall"`, `"-12 dB"`). Meter parameters are left out.
- `python -m plugin_engine probe "BBC Symphony Orchestra"`: loads it, prints channels and latency, plays a scale with
  a CC1 rise, renders 10 s, and reports silent output, missing notes, NaN or channels beyond two. **This is the go or
  no-go for BBC SO Discover through DawDreamer**, run by him on his PC (the cloud has no Windows plugins). If it
  fails: try the `open_editor` + save-state workaround from issue #78; if that fails too, BBC stays out and the
  plan still holds for plugins that load.
- Tests: the JSON shape against a stub processor; the child-process timeout.

### PR 3: MIDI maps and the instrument render (M, sound change for `vst3:` parts only)
- Map files: shared ones in `references/data/presets/plugin_maps/<slug>.json`, a project copy in the project's
  `presets/plugin_maps/` wins. Shape:
  ```json
  {"plugin": "BBC Symphony Orchestra", "format": "vst3",
   "source": "Spitfire BBC SO Discover manual, Appendix C p. 23",
   "dynamics_cc": 1, "expression_cc": 11,
   "cc": {"gain": 7, "pan": 10, "reverb": 19},
   "articulation_map": {"default": "long",
     "articulations": {"long": {"keyswitch": null}, "spiccato": {"keyswitch": null}}},
   "preroll_s": 2.0, "range": [21, 108]}
  ```
  `articulation_map` is the existing Cubase-style format (`articulation_map.py`), so key switches have one format in
  the whole repo. `null` notes are filled once on his PC from the plugin's "SHOW KEYSWITCHES"; a `null` the score
  needs stops the render with a clear message, never a silent wrong technique.
- `midi.py` writes one MIDI file per part with `mido` (already in requirements): the humanised notes, the key-switch
  notes (keep them for `vst3:`/`clap:` parts in `_prepare_editing`, not only SFZ), each note's `cc` from its
  articulation, and the part's dynamics curve as a `dynamics_cc` lane (the same rule as `sfz_render.py`'s `"cc"`).
  The host loads it with `load_midi(..., all_events=True, beats=False)`.
- Render fixes: a silent pre-roll before the first note (`preroll_s`, sample libraries load in the background) then
  cut away; trim `get_latency_samples()`; pick the first stereo pair explicitly; a part that renders silent stops with
  the plugin's name instead of a silent stem.
- Ships one map: `bbc-so-discover.json`, with the CCs above and the technique names from the manual's Appendix B,
  key-switch notes `null`.
- Tests: the MIDI file holds the notes, key switches and CC lane in the right order and times; key-switch notes reach
  `vst3:` parts; old `vst3:` projects with no map render as before.

### PR 4: presets and the plugin window (S-M)
- Preset `plugin` block (already used by tracks and fx entries) gains a named-knob snapshot next to the blob:
  `{"plugin": "...", "state": "plugin_states/strings.bin", "params": {"Reverb": 0.2}, "map": "bbc-so-discover"}`.
  On load: the blob first, then `params` on top, so an AI can read and change the knobs that matter while the blob
  keeps everything else (mic mix, techniques chosen in the GUI). "Key knobs" are the ones that differ from default,
  plus any the map lists.
- `python -m plugin_engine edit <ref> --state <file>` opens the real plugin window on his PC (`open_editor`, main
  thread, blocking) and saves the state when he closes it. The page's button runs this as a separate process on his
  PC; on a machine with no display it says so.
- "Save as new state" writes a new file (the current rule "an existing state is never overwritten" stays).
- Third-party paid plugins' state files are git-ignored by default (`plugin_states/*` under projects, catalog
  plugins excepted), so nothing of a paid product lands in the public repo.
- Tests: blob + params order; a preset with a missing blob still loads its params.

### PR 5: knobs as sliders in the mixer page (M)
- In the existing plugin manager (`pluginmgr.js`, `mixer-ui/api/plugins.py`), not a new panel: an **Installed**
  list from the scan, and per plugin a knob view built from the knob JSON: sliders for continuous knobs (showing the
  plugin's own text, like "-6 dB"), dropdowns for stepped ones, a search box for plugins with hundreds of knobs.
  Buttons: **Hear** (renders 6 s of a test phrase, or the selected part's stem for an effect), **Open plugin window**
  (PR 4, his PC only), **Save preset**.
- The server keeps one `worker.py` child process per open plugin, so BBC SO loads once, not on every slider move, and
  is closed when idle. The browser never runs the plugin; in the live preview a plugin part plays its print (PR 1).
- Avoids `designer.js` and `pianoroll.js` (A6 touches them).
- Tests: the routes with a stub worker; the worker restarts after a crash.

### PR 6: AI guide and gate (S, after A8 is merged)
- `mixer-ui/api/guides.py` and the co-pilot: how to read the knob JSON and the map, set knobs by name or text, pick
  techniques by articulation name, send dynamics, make a new MGP plugin from the PR 1 skeleton, and follow the plugin-part rules under Agent instructions (VST3 first, no Spitfire downloads, no double hall). The preflight gate: plugin installed, map present for an
  instrument plugin, no `null` key switch that the score uses, `external` warned in a new project.
- Touches `guides.py`, which A7 and A8 also change, so it waits for A8.

## Order and collisions

- A6-A8 first, as he said. None of PRs 1-5 edit an A6-A8 file (`sfz_py.py`, `sfz_render.py`, `sfz_libs.py`,
  `preflight_lint.py`, `preset_schema.py`, `setup_project.py`, `designer.js`, `pianoroll.js`, `guides.py`,
  `gatepanel.py`, `sfzpreview.py`); PR 3 imports the CC rule from `sfz_render.py` without editing it. Only PR 6
  shares files (`guides.py`, the gate), so it comes after A8.
- PR 2's probe needs his PC and BBC SO Discover installed through the Spitfire app.

## What a plugin can't do here

- No plugin runs in the browser or in the WASM preview: the page hears a print, or a short server render.
- DawDreamer can't read key-switch notes or MIDI CCs from a plugin: that is what the map file is for.
- Some VST3s won't load in DawDreamer at all (its own compatibility page). The probe finds out per plugin.
- No new CLAP features, and no Rust host, unless he asks.

## Agent instructions (what PR 6 teaches an AI)

Read `plugins/index.json` to see what is installed; read `<slug>.params.json` before setting any knob; set knobs by
name, never guess an index; for an instrument plugin, read its map, choose techniques by articulation name, and shape
dynamics with the part's dynamics curve (it becomes the map's `dynamics_cc`); keep the state blob and change only named
knobs; never write a key-switch note number that the map doesn't give. To make a new effect of our own, copy
`templates/mgp/processor/` and follow `plugins/drive/README.md`.

Rules for plugin parts:
- Use the VST3 build. Test new setups with Surge XT and Dragonfly Reverb first, then BBC Discover.
- Never download, bundle or copy Spitfire plugins or samples; he installs them through the Spitfire app.
- A plugin part whose map says `recorded_room: true` (BBC Discover) gets no room or a light one, and its own reverb
  knob stays at 0. Never put a second hall on it.
- In a hybrid piece, give the SFZ parts the shared room matched to the BBC hall, so all parts sound like one space.

## References updated with the code

`docs/PLUGINS.md` (one section for the package and its API), `docs/LIVE-PLUGINS.md` (prints for vst3/clap; the
DawDreamer row of its table changes from "more than this needs" to "the VST3 host"), `references/workflow/custom-scripts.md`
(CLI), and a new `references/instruments-and-vocals/plugin-maps.md` (how to write a map from a manual).

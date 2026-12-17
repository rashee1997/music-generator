# Mixer UI

The browser-based mixer for the music-generator engine. It lets you load a rendered project, edit the mix (levels, pans, EQ, fx, placement, notes), hear it in a 3D stage, flag problems ("is it a mess?"), design instruments (hybrids or physical models), and re-render.

## Start

```bash
python mixer-ui/api/server.py
```

Then open http://127.0.0.1:8765/ in a browser.

Options (from `mixer-ui/api/server.py`):

- `--port 9000` — bind a different port.
- `--host 0.0.0.0` — bind beyond loopback (default is `127.0.0.1`).
- `--projects ~/work --projects /mnt/cues` — scan folders whose children are projects (repeatable; `$MIXER_UI_PROJECTS` also works, os.pathsep-separated).
- `--open ~/work/my_cue` — open a specific project folder (repeatable; remembered as recent).
- `--api-only` — serve only the API; host `mixer-ui/web/` yourself (set `window.MIXER_API` in `mixer-ui/web/config.js` or `?api=<url>`).
- `--no-state` — don't read/write the recent-projects state file.
- `MIXER_UI_VERBOSE=1` — verbose request logging.
- `MIXER_UI_STATE=/path/to/state.json` — override the state file location.

The page is served from `mixer-ui/web/` by default. Three.js is loaded from unpkg (the only third-party dependency); without it the stage falls back to a flat top view.

## Requirements

- Python 3 with the engine's dependencies (numpy, etc.). Engine modules under `scripts/` are imported lazily, so the API still answers notes/presets on a machine missing numpy/pedalboard.
- A project: any folder with a valid `project.mgproj.json` (the project manifest, `references/schemas/project.mgproj.schema.json`). A folder with `scores/*.json` but no manifest is an older project: it is listed apart and asks *Old project, adopt it?* before it opens. The server scans `projects/` and the current directory by default.

## Projects

A project is addressed by an opaque 12-char id (hash of its absolute path), never by path in a URL. Projects arrive four ways:

1. **Scan roots** — folders whose child folders are projects (`--projects`, `$MIXER_UI_PROJECTS`).
2. **Opened folders** — `--open <dir>` or `POST /api/open {path}` from the page's "Open folder…" menu. A project folder is opened and remembered; a folder of projects becomes a scan root.
3. **Browse folders** — ⋯ → **Browse folders…** lists any folder's child folders (`GET /api/browse?path=`), each marked as a project, needing an upgrade (opening it upgrades the manifest, keeping the old file in `.mgproj_backups/`), an older project not yet adopted, or a broken manifest with its errors. A project made offline (by Claude Code, Codex or by hand) opens the same way.
4. **Recent** — previously opened folders, kept in `~/.config/music-generator/mixer_ui.json` (or `$MIXER_UI_STATE`).

Opening an older project never happens silently: the page asks *Old project, adopt it?*, and only the person's yes writes the manifest (`POST /api/adopt`), folding the old `metadata.json` into it and leaving the output licence unchosen. A broken manifest shows its errors and does not open.

The Project view's **Project manifest** page is a form built from the manifest's JSON Schema (`GET /api/schema/project.mgproj`); every change is checked by the server's validator (`POST /api/validate`, `scripts/schema_check.py`, the same one the command line and the gate use), and the engine-written fields are read only. The output licence is set only through its chooser (`GET /api/licenses`, `POST /api/project/<p>/license`), which shows every choice in plain words with the suggestion marked; the page never picks one.

State survives restarts. "Forget" removes a project from the recent list without touching disk.

## Using the page

Top bar:

- **Project / Score** selects which project and which score to mix. The score whose parts match the rendered stems is chosen first; otherwise the one with the most notes.
- **Play / Stop / transport** — play, pause, scrub. Shows bar.beat.sixteenth, time, BPM, meter, key.
- **Workspaces** (Mix / Arrange / Console / Timeline / Film, Alt+1..5) — switch the layout.
- **Panels** (Stage ▣ / Issues ⚠ / Dock ▤ / Inspector ◧) — show/hide.
- **Undo / Redo**, **A/B** compare (your changes A vs saved mix B), **Master** settings, **Save** (writes edits into the project's presets and score), **Render** (runs `pipeline.py` and opens the render window), **Gate** (the render window on the last quality report).

Main area:

- **Stage** — 3D placement of parts; drag to move, Shift+drag for height, right-drag to turn. Loudspeaker-layout tabs audition on real layouts.
- **Issues ("Is it a mess?")** — lights for Fighting (clash), Crowded (crowd), Echo bleed, Too busy (clutter), and Speakers (rig). Plus a fix bar.
- **Timeline** — parts over time.
- **Dock** — tabs: Editor (notes of the selected part, or clips for a recorded part), Mixer (channel strips with live meters), Spectrum (live spectrum of master + selected part), Design (instrument designer).
- **Inspector (strip)** — part/master settings. **3-D object** sets a part's `spatial.object` block (importance, width, height size, depth, diffuse, split and split angle; `spatial_engine/objects.py` checks it on Save, and **Clear** removes it). The preview plays a point source, so render to hear it. With the mix's `stereo_cues` on, the speaker preview adds the same height band the stereo render does (`preview_dsp.wasm` ABI 6).
- **Voice** — Browser > **Voice presets** lists the voice presets (podcast host, radio ad, trailer narrator, audiobook, dialogue, lead and backing vocal, telephone, megaphone). Drag one onto a recorded part, or select the part and press **Use**: the part becomes a voice part with that preset's repair, tone, loudness and duck, heard after the next render. A dropped audio file is put in a lane (voice, music, SFX or ambience) from how it sounds, its name and tags and a sidecar; when the guess is under 60 % the mixer asks which lane, and the clip editor's **Lane** moves it later (the choice is saved on the part). The preview ducks the music under the voice with the render's own curve (`preview_dsp.wasm` ABI 8). An empty SFX lane is hidden.
- **Buses and routing** — **+ Aux**, **+ Group** and **+ VCA** add bus strips; a part's **Route** button sets its group, VCA and a send to any aux or group (pre or post). A bus's **FX** rack holds its effects, a **Key** per effect (a part or another bus: a compressor or gate listens to it, any other effect dips its wet under it) and the bus's own sends into other auxes and groups. Saving refuses only a loop or a missing name (`references/mixing/routing-graph.md`). The preview runs the graph in `preview_dsp.wasm` (ABI 10): levels, mutes, sends, aux rooms and the effects marked **live** on their cards; the ones marked **render**, and effect time ranges, are heard in a render.
- **Headphones** — the speakers/headphones switch picks the preview's monitor. On headphones the WASM engine (`preview_dsp.wasm` ABI 7) encodes every part it plays into an order-3 sound field and decodes it with the piece's own MagLS filters, fetched once per saved version from `spatial/headphone-filters`, so the preview uses the head set and decoder settings the binaural render uses. The **Head** menu beside the switch says which decoder is playing and turns the field: yaw, pitch and roll sliders (the scene's turn, `immersive.rotation`'s convention), a flip per axis for a tracker that turns the wrong way, and **Follow this device** (a phone or tablet's orientation; **Recentre** makes where it points the front). A rotation change glides across one 128-sample block, so a tracker's many small turns make no zipper noise. A head tracker that speaks OSC drives the same turn through `python scripts/osc_head_bridge.py --port 9000` (`/ypr`, `/yaw`, `/pitch`, `/roll`, `/quaternion`, `/recentre`). Nothing in the menu is saved into the project. Until the filters arrive, or when the head data is not installed (`python -m spatial_hrtf.data`), headphone parts play through the browser's own HRTF panner.
- **Where the sound is** (Project, Delivery & space) — maps a rendered AmbiX deliverable in `out/` per band (`scripts/spatial_map.py`): an azimuth/elevation image with the right on the right, its strongest peaks as circles and every placed part as a cross, the band's direction and diffuseness, and a table of each part's placed direction against the nearest heard peak (more than 20° off is marked).
- **Plugins** (Project, Plugins) — the installed MGP plugins ([PLUGINS.md](PLUGINS.md)): what each is, whether its effect plays live (a WebAssembly build, run in `plugin-worklet.js`) or only in a render, **Analyze** for an analyzer (the newest WAV in `out/`), **Open panel** for a plugin's own page, and **Rescan** after adding one. A processor's effect `plugin:<id>` appears in the FX library beside the built-in effects, with knobs from its manifest. Commands: `plugin.list`, `plugin.analyze`, `plugin.panel`.
- **Plugins tab** (bottom panel) — the plugin manager ([PLUGINS.md](PLUGINS.md#the-plugin-manager)): every plugin with an on/off switch, its version, kind and source, **Settings** (description, parameters, latency, corrective law, folder), **Open panel** and **Analyze**; **Add folder** (an absolute path, read in place; its plugins start off) and **Remove**; **Rescan**. Turning a plugin on or adding a folder asks first. Commands: `plugin.manager`, `plugin.info`, `plugin.enable`, `plugin.folders`, `plugin.add_folder`, `plugin.remove_folder`, `plugin.rescan`, `plugin.files`. The shipped `qc` panel runs the checks on a render in one click and plays the mix from a failing check; the `compare` panel shows two renders side by side.
- **Plugin updates** (Plugins tab) — what changed among the plugins and VST3 bundles since you last looked: new, updated (with the changelog), changed without a new version, removed, and WebAssembly builds older than their source. A changed plugin from a folder you added stays off until you accept it. Checked when the tab opens and every two minutes while it is open ([PLUGINS.md](PLUGINS.md#updates)).
- **Print for preview** (Inspector, a part with a stem) — when the part's chain has something the page cannot play (a VST3, a render-only effect such as convolution or the spectral ones, a plugin with no WebAssembly), **Print** renders that part's chain once with the engine and the page plays the printed file instead of its own effects. **Play the print / Play page effects** switches between them, **Clear** removes the print, and a print that no longer matches the chain, the stem or a plugin's version is marked old. The render never uses a print. See [LIVE-PLUGINS.md](LIVE-PLUGINS.md).
- **Actions ▾** (top bar) — **Record** remembers what you do (every command the page runs, and clicks and changes on its controls), **Stop** names it and saves it, and ▶ plays it back. Actions are kept in `~/.config/music-generator/actions` (or `MUSICGEN_ACTIONS_DIR`), one JSON file each, shared by every project. Commands: `action.record`, `action.stop {name}`, `action.save {name, steps}`, `action.list`, `action.show {name}`, `action.run {name}`, `action.delete {name}`, `fx.print {track, act?: print|clear|toggle}`. An action can call another, four deep at most.
- **Import DAWproject…** (Master, beside the export) — reads a `.dawproject` from Cubase (or any DAW that writes the format), matches its tracks to the parts by name, and shows what it would change before anything is saved: levels (the staging gain the export wrote is taken back off), sends, notes on the `(notes)` tracks, markers, and volume, pan and send automation as score lanes. Pan becomes a held lane, and a spatial part keeps its own place. Tempo changes, mutes and tracks the project does not have are listed as dropped. **Replace lanes** swaps lanes for the imported ones; otherwise only missing lanes are added. The file is kept in the project's `imports/` folder.
- **Commands** — `monitor.route`, `monitor.rotate`, `monitor.flip` and the `monitor` state drive the headphone monitor; `spatial.map` returns the band summaries and the placed-versus-heard table.

## Film workspace

For a cue scored against picture. Press **Film** in the top bar (or Film in the Layout menu, Alt+5; press Film again to go back to Mix).

- **A film** — ⋯ → **New film…** makes a film folder next to your projects (`setup_project.py --new-film`: `film.json`, `spotting/` with the cut list, cue sheet and notes, `deliver/`, and one music project per cue under `cues/<id>/`) and opens its first cue. The project list shows a film's cues together under **Film: <title>**. Opening a film folder by path (⋯ → Open folder) opens its cues the same way.
- **Adding the picture** — with no picture yet, the Picture panel offers **Upload video…**: pick a video file on your computer (or drop it on the Picture panel) and it is sent to the mixer, with its progress and a **Cancel upload** button, and kept in the film's `picture/` folder under its own name (an identical file already there is reused, a different one with the same name gets `-2`). Nothing is kept from an upload that stops short or from a file that has no picture in it. The file can also be named by its path on the machine the mixer runs on: **Add video** records it once as the film's picture (`film.json` `video`, relative when it sits inside the film folder, with its length, its own frame rate and its start timecode tag), then runs the analysis as a job (`video_score.py --analyse-only`: probe, speech, context, hits; no score is written and nothing renders) and prepares the playback copy. In a project that is not a film, the file becomes that project's picture. **Video…** in the panel head changes it later.
- **A cue's window** — each cue scores only its own part of the film, `[in_s, out_s)` in reel time from `spotting/cuesheet.json`: it is cut frame-exact into the cue's `analysis/window.mov`, so the cue's probe, hits, timecode and lanes start at the cue's own zero and `deliver/reel.py` places its master back at `in_s`. An `out_s` left empty means "to the end of the picture" (a fresh film scores the whole picture, as before). The cue's `reel` and its `no_music` windows (`[[a, b], ...]`, reel time) come from the same entry. When the cue sheet moves a cue, the panel says the analysis is out of date and **Analyse again** redoes it. The panel head shows the film, the cue, its reel and its window.

- **Picture** (top) — the cue's picture, played from a low-res all-intra proxy that **Prepare picture** makes once with ffmpeg into `analysis/picture/`. The audio is the clock: the picture follows it (rate nudged up to 2% within a frame, seeked past a frame). Paused, the frame on screen is an exact still cut from the original. Timecode counts from `film.json` `timecode_start` (or the file's own timecode tag); 29.97 and 59.94 use drop-frame when the start timecode has `;`. **offset** moves the picture on the timeline in frames (kept per project in the browser). `,` and `.` step one frame. **Sync check** flashes every kept cut; **Streamers** draws a 2 s streamer and a punch for each hit. The video.* gate rows are listed under the picture.
- **Picture tab** (bottom panel) — the film's lanes on the timeline's time axis: timecode ruler, filmstrip, cuts, scenes and no-music windows, motion, speech with the guide sound's level, hits with their class window (a hit drawn red sits outside its window).
- **Cut review** (Picture tab toolbar) — the scdet candidates from the probe, a score slider for sensitivity, keep or drop, a one-frame nudge, a cut at the playhead, before and after stills of the selected cut, then **Save cut list**, which writes `spotting/cutlist.json` (the film's, for a cue under `cues/`) with provenance. A cue's cuts are stored in reel time and replace only the cuts inside its own window. The probe's own candidate list is not changed.
- **Hit review** (Picture tab, second toolbar) — drag a hit's diamond on the hits lane to move its placement (it stays inside its class window, in quarter frames), switch the selected hit between dead on and reaction, drop it, or add a dead-on hit at the playhead. **Save hits** writes them into the cue sheet as the cue's own spotted hits (reel time); the next analysis places exactly these, with no minimum gap or budget. **Picture's hits** removes them, so the analysis places hits from the cuts and motion again.
- **Fit bar** (Hit review) — puts a bar line on the selected hit: the nearest bar's downbeat moves onto the hit, the bar line at or before the previous hit stays where it is (bar 1 for the first hit), and the tempo between them becomes the one constant tempo that lands it, with the written tempo coming back after the bar. Work from left to right and each hit keeps its bar. The times are the engine's own tempo map (rubato, wander and ritardando included), so the bar lands where it is heard, to well under a millisecond. The picture's own sounds (role `sfx`, the `hit_NN` stingers) move to the beats that keep them on their frames. It is staged like any tempo edit, as one undo step: **Save** writes the tempo points and the moved notes, the bars move on the timeline, and a render plays it. A change of more than 8 % is named, since it is heard as a tempo change; an earlier anchor bar spreads it.
- **Spotting tab** (bottom panel) — the film's cue sheet. The reel strip shows every cue in reel time, coloured by state (certified, has a master, spotted, nothing yet), with no-music windows and overlaps in red; click a cue to open it, drag its edge to move its in or out, or drag its body to move the whole cue (on whole frames). The table edits each cue's title, reel, in and out (the film's timecode, or seconds), and no-music windows (`12-14.5, 20-22`), and under each row what the music is for, what it is, and **silence** for a planned silence; for the open cue **In ⇤**, **Out ⇥** and **+ no music** take the playhead. The film's title and start timecode are edited in the tab's head. **Save** snaps to whole frames, checks each window against the picture and writes the cue sheet and `film.json` together (a refused edit writes neither). **Remove** takes a cue off the sheet; its folder and music stay, and the tab lists it as not on the sheet, so **Add cue** with its id puts it back. **Add cue** scaffolds `cues/<id>/` and its sheet entry. **Build reel N** runs `video-mixer/deliver/reel.py` as a job, placing the certified masters on the reel.
- **Commands** — `film.picture`, `film.add_video`, `film.upload` (opens the file picker), `film.cancel_upload`, `film.analyse`, `film.hits`, `film.fit_bar {hit | time_s, bar?, anchor_bar?}`; `spotting.list`, `spotting.set_cue`, `spotting.set_film`, `spotting.save`, `spotting.add_cue`, `spotting.remove_cue` (`mixer-ui/web/js/wiring/filmcommands.js`).
- **Program strip** (under the picture) — **Listen as the program** plays the mix through the same duck, speech-band carve and swell as the render, live in the browser (the program bus in `preview_dsp.wasm`, ABI 6), with the guide voice levelled as the render hears it. **Duck** switches the duck off and on (A/B); the bed and guide trims are ±12 dB. The meters are BS.1770 momentary, short-term, integrated (gated) and sample peak, with the short-term loudness drawn against the delivery profile's target. What the live path leaves out (the master limiter, the dialogue-gated correction, anything pedalboard is missing for) is listed under it. The curves follow timeline time; a picture offset is not applied to them.
- Needs ffmpeg and ffprobe on the PATH.

Menu (⋯):

- Open a folder, add a recorded part (WAV/FLAC/OGG/AIFF, or drop on the timeline), export edits as JSON, forget a project, measure stems (computes telemetry).

## Save vs Render

- **Save** writes your edits into the project's presets and score (via `edits.save`). It does not re-render audio.
- **Render** starts `pipeline.py` on the project's score. Use after saving to regenerate stems/mix.

### The render window

**Render** opens a window that follows the run and then shows the verdict (`mixer-ui/web/js/renderdialog.js`):

- **While it runs:** seven steps (read the score, pre-flight checks and phrasing, render the stems, stem gate, mix and master, quality gate, package the release) with the current one marked and a progress bar. The steps are read from the `[CI/CD Stage <n>: ...]` lines `pipeline.py` prints; a step the run went past without printing (a quality-check-only run) shows as skipped, and the step a failed run stopped at is marked.
- **When it ends:** the rows of `reports/ci_report.json` (`GET /api/project/<p>/gate`, now with every row in `rows`), grouped as **Failed**, **Warnings** and **Passed** (folded). Each row keeps the gate's own words; a row whose message quotes a part's name, or whose id names it, has a link that selects that part in the mixer. The window re-judges nothing: a musical row the gate reports as a warning stays a warning. When the run stopped before the gate wrote a new report, the window says so and dates the rows it shows.
- **Show log** opens the raw engine log. Esc or Close hides the window; a render that is still running keeps going, and **Render** opens the window on it again.

**Gate** in the top bar opens the same window on the last report alone, with the root-cause notes and the installed SFZ libraries. In the Render tab, **Details** on a queue item opens it for that item: the engine's steps when it runs the engine first, then the files being written.

## Instrument designer

The Design tab (and `/api/project/<p>/design/*`) lets you design an instrument:

- `kind`: `model` (physical model) or `hybrid` (layers).
- Start from a world instrument, a blank, or an existing preset.
- `check` reports the engine's problems and the project's rules.
- `audition` renders a short phrase to a WAV you can hear.
- `save` writes `presets/instruments/<name>.json` or `presets/hybrids/<name>.json`, optionally assigning/adding a track.

## The other designers

The studio's full-screen views (`presets compose room ambience instrument vocal singers sfx fx project`) each check with the engine before a save. Every JSON box has **Copy for an AI**: the kind's guide (`mixer-ui/api/guides.py`) and the JSON in one copy.

- **Naming.** A save is refused under a placeholder name (`my_*`, `new_*`, `untitled`, `*_copy`, `*_2`, ...) and asks for a real one (`naming.js`). Inside a preset, name each element after what it is: `dawn_chorus_robin`, `oak_body_crack`, never `bird2` or `layer2`.
- **SFX, layered.** **Layered** puts several sources on one timeline (a sub, a body, a transient, a tail), each a scene, a model, a spec, a recording or another sfx preset. Each layer is placed, pitched, filtered, faded, drawn and varied on its own, with its own fx chain (`scripts/sfx_engine/layers.py`). A preset whose recorded files are missing shows "⚠ files".
- **Ambience timeline.** Under the map, each layer is a lane on the piece's own clock. Drag a layer's block to set when it sounds (`start_s`, `end_s`) and pull its edges for the fade (`fade_s`, 2 s by default). A layer with no window sounds the whole time. A `sfx_hits` layer places one-shot effects at set times (`hits: [{at_s, sfx, seconds, gain_db}]`): thunder at 0:42, a branch crack at 1:10. A preview started mid-piece matches the full render.
- **Room: hear it.** Besides the IR, a clap and a stem, the room's signal menu adds your own recording (a file you load) and an engine instrument played dry. **● Live** sends the microphone, or the loaded file on a loop, through the engine's IR of this room, and the IR is fetched again after every edit. Use headphones with a microphone.
- **FX.** The mixer's FX rack is also a studio view: a chain per part under its own name, heard on the part, and put on the part in the mix from there.
- **Singers.** Several singers on one timeline (`vocal_arrangement/1`, saved in `presets/vocal_arrangements/`). Each singer is a vocals preset singing its own line and words: `lyric` is what is shown, `syl` what the engine sings. Fit words to the notes, add a harmony along the key, and Play all to hear the singers together. Level and pan are heard in the arranger only. **Send to score** writes each unmuted singer's notes, voice, role and dynamics into the score (backed up to `.ui_backups/`), and the mix preset places the parts.

## AI co-pilot

**Co-pilot** in the top bar (or Alt+I) opens a chat panel on the right. Ask it for a change in plain words ("duck the strings under the vocal in the chorus", "write a cello counter-line for verse 2", "make the hall darker") and it does the work through the page's own commands, the same ones the buttons call (`web/js/copilot.js`).

- **Any model.** Settings picks the service: OpenAI, Anthropic (Claude), Google Gemini, OpenRouter, Groq, Ollama or LM Studio on this computer, or any other OpenAI-style service by its address. Claude and Gemini use their own APIs so tool calls come back whole; everything else uses the OpenAI chat format. **List** asks the service which models it has. A model without tool calling works with *Tool calls in text*.
- **Keys stay on your computer.** A key typed in Settings is kept in `%APPDATA%\music-generator\copilot.json` on Windows or `~/.config/music-generator/copilot.json` elsewhere (readable by you only; `MUSICGEN_COPILOT_CONFIG` moves it), or comes from `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`/`GOOGLE_API_KEY`, `OPENROUTER_API_KEY` or `GROQ_API_KEY`. The server makes the model calls (`mixer-ui/api/copilot.py`); the page is only told whether a key is set. Nothing is written into the project or the repository.
- **What it knows.** The project (parts, form and markers, chords, patterns, buses and routing, modulation and macros, the render window and queue, the undo history, the designers) and the latest quality report with its root causes, plus the skill's rules: it reads the sections of `AGENTS.md`, `SKILL.md`, `CHECKLIST.md` and `references/` it needs before writing notes, and its instructions carry AGENTS.md's stance and constraints. It also reads the project's own files (`project_files`, served read-only by `mixer-ui/api/agentctx.py`): the plan sheet the person approved, the direction documents, the research notes, the presets by kind, `STATUS.md` and the latest quality report from `reports/ci_report.json`.
- **What it can do.** Any mixer command, including the full-screen designers: `studio.open {view, from?, with?}`, `studio.get {path?}` (the open design as JSON, with its problems), `studio.set {design | patch | path+value}` (drawn, checked and previewed like an edit by hand), `studio.save`, `studio.revert`. The tab or designer a command belongs to opens before it runs, so you see each change. It can render, read the quality report and fix what failed, then render again.
- **How much it does alone.** The dial in the panel's header sets it:
  - **Suggest:** it reads and answers; nothing changes.
  - **Review:** every change is staged as a change set. Each step shows its title, its arguments and the agent's reason; untick any you don't want, then **Apply ticked** or **Discard**. In Review it may also use `ui.click` and `ui.set`, which reach any control on the page, because you see each one before it runs.
  - **Ask** (the default, as before): changes run at once; saving, rendering, placing a new part, saving a design and clearing the undo history ask first. `ui.click` and `ui.set` are refused.
  - **Auto:** changes run with no asks, page controls included.
- **Seeing its work.** For a request of three steps or more it posts its own checklist and ticks it off as it goes. Every command shows as a line with its reason and its result (✓ done, ◌ staged, ✗ failed).
- **Safety.** Every edit is an undo step. **Undo this reply** steps back over all of a reply's edits, and an applied change set has its own undo. **Stop** ends a reply after the step running now; Settings sets the most steps a reply may take (40 by default). A plan that waits for your yes still holds notes, new parts and renders in every mode.
- **The command adapter.** The panel reaches the page through `web/js/agentbridge.js`. Commands that exist are used directly (the `param.*`, `automation.*` and `fx.*` commands below included). Those still to come (`track.add/remove/duplicate/rename/move/color`, `send.add/remove`, `automation.add_lane`) are reported as pending, and the agent reaches them through `ui.elements` + `ui.click` / `ui.set` until they exist. See [`docs/plans/agent-panel.md`](plans/agent-panel.md).
- **Every setting by one path.** `param.list`, `param.get`, `param.set`, `automation.lanes`, `automation.get`, `automation.set` and `fx.list|insert|set|remove|move|bypass` (a part's chain or `master`) are defined in one file, `web/js/wiring/command-schema.json` (envelope, argument types, the parameter path grammar `part.<name>.<param>`, `bus.<name>.<param>`, `master.<param>`); `web/js/wiring/paramcmds.js` registers them from it, and `GET /api/ui/schema` serves it. The co-pilot, a script and a person's button reach the same settings.
- **Commands.** `copilot.toggle`, `copilot.ask {text}` (returns the answer), `copilot.stop`, `copilot.state`, `copilot.clear`, `copilot.mode {mode?}` (suggest, review, ask, auto), `copilot.changes` (the waiting change set), `copilot.apply {skip?}`, `copilot.discard`. The chat is kept per project in the browser.

## API

Standard-library HTTP server on `127.0.0.1:8765`. All routes under `/api`. See `mixer-ui/api/server.py` docstring for the full route table. Cross-origin requests are answered only for loopback origins.

Key endpoints:

- `GET /api/projects` — list projects.
- `POST /api/open {path, adopt?}` — open a folder (an older project answers `{kind: "old", question}` until `adopt: true`).
- `POST /api/adopt {path}` — adopt an older project or film and open it.
- `GET /api/browse?path=&hidden=` — a folder's child folders with their project status.
- `GET /api/schema/<name>`, `POST /api/validate {schema, data}` — a schema and the shared validator.
- `GET /api/licenses`, `POST /api/project/<p>/license {license, words?}` — the output licence choices and the person's choice.
- `GET /api/project/<p>[?score=<file>]` — session (the thing the page edits).
- `GET /api/project/<p>/stem/<track>.wav` — a stage-4 stem (pre mix bus).
- `GET /api/project/<p>/telemetry` / `POST .../telemetry` — read or compute stem telemetry.
- `POST /api/project/<p>/save` — write edits (`dry_run` for plan only, `score` to pick score).
- `POST /api/project/<p>/render` — start a render job.
- `GET /api/jobs/<id>` — job state + log tail.
- `GET /api/fx-library` — effect library (with installed processor plugins as `plugin:<id>`) + shipped chain presets.
- `GET /api/plugins` — the installed MGP plugins; `GET /api/plugins/<id>/file/<name>` one file of a plugin's folder (its `.wasm`, panel and panel assets only); `GET /api/project/<p>/plugins/files` the renders an analyzer can read (with version and kind) and the stems; `POST /api/project/<p>/plugins/<id>/analyze {file?, params?}` an analyzer's report on a WAV in `out/` (or on the stems); `POST /api/plugins/<id>/enable {on}`, `POST /api/plugins/folders {add|remove}`, `POST /api/plugins/rescan` the manager's switches and folders. No route installs, copies or writes a plugin's files.
- `POST /api/plugins/updates`, `POST /api/plugins/updates/accept {ids?}` — what changed among the plugins since the last accept, and accepting it.
- `GET /api/project/<p>/live/<track>.wav`, `POST .../live/print {track, chain?, seed?}`, `POST .../live/clear {track}` — a part's printed chain for the preview.
- `GET /api/actions`, `GET /api/actions/<name>`, `POST /api/actions/save {name, steps, text?}`, `POST /api/actions/delete {name}` — recorded actions.
- `POST /api/project/<p>/dawproject/import?filename=` (the `.dawproject` as the raw body) → `{file, report: {exact, approximate, dropped}, changes, plan}`; `POST .../dawproject/apply {file, replace_lanes?, base_version?}` saves it through the same path as Save (409 when the project moved on).
- `POST /api/project/<id>/upload?name=&role=&start=&source=&licence=` — add a recorded part (raw audio body).
- `GET /api/project/<p>/design/catalog` — what an instrument design can be made of.
- `GET /api/ui/commands`, `POST /api/ui/command {name, args, wait}`, `GET /api/ui/schema` — drive the open page by named commands (`api/uibridge.py`); the schema file says how every setting is named.
- `GET|POST /api/copilot/settings`, `POST /api/copilot/models`, `POST /api/copilot/chat {messages, tools, system?}`, `GET /api/copilot/rules` — the AI co-pilot's model side (no route returns a key).
- `GET /api/copilot/project/<pid>[?part=&file=&offset=]` — the project's plan sheet, direction documents, research notes, presets, STATUS.md and quality report for the agent panel; read-only, `.md` and `.json` inside the project only.
- `GET /api/project/<p>/picture` — the Film workspace's picture facts; `POST .../picture/prepare` makes the proxy, filmstrip and guide envelope; `GET .../picture/proxy.mp4` (Range requests served), `.../picture/filmstrip.jpg`, `.../picture/frame?n=` (an exact still); `POST .../picture/cuts {cuts, threshold?}` writes the reviewed cut list; `POST .../picture/add {path}` makes a video file the picture and starts the analysis job, `POST .../picture/upload?filename=` does the same for a video sent as the raw request body (streamed to the film's `picture/` folder, up to 64 GB), `POST .../picture/analyse` reruns it (both answer 202 with the job, followed at `GET /api/jobs/<id>`).
- `GET /api/project/<p>/spotting` — the film's cue sheet and reels; `POST .../spotting {cues, film?}` saves windows, titles, reels, `purpose`, `music`, `silence`, and the film's `title` and `timecode_start`, `POST .../spotting/remove {id}` takes a cue off the sheet (its folder stays; `loose` lists such folders), `POST .../spotting/add {id, title?, in_s, out_s}` adds a cue, `POST .../spotting/reel {reel?}` builds a reel (202, a job); `POST .../picture/hits {hits | null}` saves or clears the cue's spotted hits; `POST .../picture/fit {t, bar?, anchor_bar?, after_t?, tempo_points?, keep?}` answers the tempo points that put a bar line on timeline second `t` and the beats that keep `keep`'s notes on their seconds (writes nothing); `GET .../program?sr=` the program bus curves (cached in `analysis/picture/program.json`, guide in `program_voice.wav`).
- `POST /api/films/new {name, title, fps, cues}` — a new film (`setup_project.py --new-film`), opened as its cues.
- `POST /api/project/<p>/spatial/map {file?, expect?: [[az, el, label]]}` — where an AmbiX file in `out/` (the newest by default) puts its sound: per-band maps in dB (`maps_db`), peaks, direction and diffuseness, and the placed-versus-heard rows. Cached in `analysis/spatial/<file>.map.json` by the file's size and time.
- `POST /api/project/<p>/spatial/headphone-filters {sr?, order?}` — the piece's headphone decoder as little-endian float32 `[2][(order+1)²][taps]` (`sr` 44100 or 48000, `order` 1–3, default 3); the `X-Filters` header carries `{order, channels, taps, sr, head_set}`.

## Notes

- The server binds to loopback only by default; pass `--host` to expose it.
- `ENGINE_LOCK` serializes project access because presets/project roots are process-global: one project at a time.
- The page reads the API base from `?api=<url>` or `mixer-ui/web/config.js`, default same origin.

## References

- `mixer-ui/api/server.py` — routes and CLI.
- `mixer-ui/api/common.py` — paths, engine import path, lock, file helpers.
- `mixer-ui/api/projects.py` — project discovery.
- `mixer-ui/api/session.py`, `edits.py`, `jobs.py` — read/write/render.
- `mixer-ui/web/index.html`, `mixer-ui/web/js/app.js` — the page.

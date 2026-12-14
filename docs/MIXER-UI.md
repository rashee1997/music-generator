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
- A project: any folder containing `scores/*.json`. The server scans `projects/` and the current directory by default.

## Projects

A project is addressed by an opaque 12-char id (hash of its absolute path), never by path in a URL. Projects arrive three ways:

1. **Scan roots** — folders whose child folders are projects (`--projects`, `$MIXER_UI_PROJECTS`).
2. **Opened folders** — `--open <dir>` or `POST /api/open {path}` from the page's "Open folder…" menu. A project folder is opened and remembered; a folder of projects becomes a scan root.
3. **Recent** — previously opened folders, kept in `~/.config/music-generator/mixer_ui.json` (or `$MIXER_UI_STATE`).

State survives restarts. "Forget" removes a project from the recent list without touching disk.

## Using the page

Top bar:

- **Project / Score** selects which project and which score to mix. The score whose parts match the rendered stems is chosen first; otherwise the one with the most notes.
- **Play / Stop / transport** — play, pause, scrub. Shows bar.beat.sixteenth, time, BPM, meter, key.
- **Workspaces** (Mix / Arrange / Console / Timeline / Film, Alt+1..5) — switch the layout.
- **Panels** (Stage ▣ / Issues ⚠ / Dock ▤ / Inspector ◧) — show/hide.
- **Undo / Redo**, **A/B** compare (your changes A vs saved mix B), **Master** settings, **Save** (writes edits into the project's presets and score), **Render** (runs `pipeline.py`).

Main area:

- **Stage** — 3D placement of parts; drag to move, Shift+drag for height, right-drag to turn. Loudspeaker-layout tabs audition on real layouts.
- **Issues ("Is it a mess?")** — lights for Fighting (clash), Crowded (crowd), Echo bleed, Too busy (clutter), and Speakers (rig). Plus a fix bar.
- **Timeline** — parts over time.
- **Dock** — tabs: Editor (notes of the selected part, or clips for a recorded part), Mixer (channel strips with live meters), Spectrum (live spectrum of master + selected part), Design (instrument designer).
- **Inspector (strip)** — part/master settings. **3-D object** sets a part's `spatial.object` block (importance, width, height size, depth, diffuse, split and split angle; `spatial_engine/objects.py` checks it on Save, and **Clear** removes it). The preview plays a point source, so render to hear it. With the mix's `stereo_cues` on, the speaker preview adds the same height band the stereo render does (`preview_dsp.wasm` ABI 6).
- **Headphones** — the speakers/headphones switch picks the preview's monitor. On headphones the WASM engine (`preview_dsp.wasm` ABI 7) encodes every part it plays into an order-3 sound field and decodes it with the piece's own MagLS filters, fetched once per saved version from `spatial/headphone-filters`, so the preview uses the head set and decoder settings the binaural render uses. The **Head** menu beside the switch says which decoder is playing and turns the field: yaw, pitch and roll sliders (the scene's turn, `immersive.rotation`'s convention), a flip per axis for a tracker that turns the wrong way, and **Follow this device** (a phone or tablet's orientation; **Recentre** makes where it points the front). A rotation change glides across one 128-sample block, so a tracker's many small turns make no zipper noise. A head tracker that speaks OSC drives the same turn through `python scripts/osc_head_bridge.py --port 9000` (`/ypr`, `/yaw`, `/pitch`, `/roll`, `/quaternion`, `/recentre`). Nothing in the menu is saved into the project. Until the filters arrive, or when the head data is not installed (`python -m spatial_hrtf.data`), headphone parts play through the browser's own HRTF panner.
- **Where the sound is** (Project, Delivery & space) — maps a rendered AmbiX deliverable in `out/` per band (`scripts/spatial_map.py`): an azimuth/elevation image with the right on the right, its strongest peaks as circles and every placed part as a cross, the band's direction and diffuseness, and a table of each part's placed direction against the nearest heard peak (more than 20° off is marked).
- **Plugins** (Project, Plugins) — the installed MGP plugins ([PLUGINS.md](PLUGINS.md)): what each is, whether its effect plays live (a WebAssembly build, run in `plugin-worklet.js`) or only in a render, **Analyze** for an analyzer (the newest WAV in `out/`), **Open panel** for a plugin's own page, and **Rescan** after adding one. A processor's effect `plugin:<id>` appears in the FX library beside the built-in effects, with knobs from its manifest. Commands: `plugin.list`, `plugin.analyze`, `plugin.panel`.
- **Commands** — `monitor.route`, `monitor.rotate`, `monitor.flip` and the `monitor` state drive the headphone monitor; `spatial.map` returns the band summaries and the placed-versus-heard table.

## Film workspace

For a cue scored against picture. Press **Film** in the top bar (or Film in the Layout menu, Alt+5; press Film again to go back to Mix).

- **A film** — ⋯ → **New film…** makes a film folder next to your projects (`setup_project.py --new-film`: `film.json`, `spotting/` with the cut list, cue sheet and notes, `deliver/`, and one music project per cue under `cues/<id>/`) and opens its first cue. The project list shows a film's cues together under **Film: <title>**. Opening a film folder by path (⋯ → Open folder) opens its cues the same way.
- **Adding the picture** — with no picture yet, the Picture panel asks for the video file's path on this computer: **Add video** records it once as the film's picture (`film.json` `video`, relative when it sits inside the film folder, with its length, its own frame rate and its start timecode tag), then runs the analysis as a job (`video_score.py --analyse-only`: probe, speech, context, hits; no score is written and nothing renders) and prepares the playback copy. In a project that is not a film, the file becomes that project's picture. **Video…** in the panel head changes it later.
- **A cue's window** — each cue scores only its own part of the film, `[in_s, out_s)` in reel time from `spotting/cuesheet.json`: it is cut frame-exact into the cue's `analysis/window.mov`, so the cue's probe, hits, timecode and lanes start at the cue's own zero and `deliver/reel.py` places its master back at `in_s`. An `out_s` left empty means "to the end of the picture" (a fresh film scores the whole picture, as before). The cue's `reel` and its `no_music` windows (`[[a, b], ...]`, reel time) come from the same entry. When the cue sheet moves a cue, the panel says the analysis is out of date and **Analyse again** redoes it. The panel head shows the film, the cue, its reel and its window.

- **Picture** (top) — the cue's picture, played from a low-res all-intra proxy that **Prepare picture** makes once with ffmpeg into `analysis/picture/`. The audio is the clock: the picture follows it (rate nudged up to 2% within a frame, seeked past a frame). Paused, the frame on screen is an exact still cut from the original. Timecode counts from `film.json` `timecode_start` (or the file's own timecode tag); 29.97 and 59.94 use drop-frame when the start timecode has `;`. **offset** moves the picture on the timeline in frames (kept per project in the browser). `,` and `.` step one frame. **Sync check** flashes every kept cut; **Streamers** draws a 2 s streamer and a punch for each hit. The video.* gate rows are listed under the picture.
- **Picture tab** (bottom panel) — the film's lanes on the timeline's time axis: timecode ruler, filmstrip, cuts, scenes and no-music windows, motion, speech with the guide sound's level, hits with their class window (a hit drawn red sits outside its window).
- **Cut review** (Picture tab toolbar) — the scdet candidates from the probe, a score slider for sensitivity, keep or drop, a one-frame nudge, a cut at the playhead, before and after stills of the selected cut, then **Save cut list**, which writes `spotting/cutlist.json` (the film's, for a cue under `cues/`) with provenance. A cue's cuts are stored in reel time and replace only the cuts inside its own window. The probe's own candidate list is not changed.
- **Hit review** (Picture tab, second toolbar) — drag a hit's diamond on the hits lane to move its placement (it stays inside its class window, in quarter frames), switch the selected hit between dead on and reaction, drop it, or add a dead-on hit at the playhead. **Save hits** writes them into the cue sheet as the cue's own spotted hits (reel time); the next analysis places exactly these, with no minimum gap or budget. **Picture's hits** removes them, so the analysis places hits from the cuts and motion again. Fitting a bar line to a hit is not done here yet.
- **Spotting tab** (bottom panel) — the film's cue sheet. The reel strip shows every cue in reel time, coloured by state (certified, has a master, spotted, nothing yet), with no-music windows and overlaps in red; click a cue to open it. The table edits each cue's title, in and out (the film's timecode, or seconds), and no-music windows (`12-14.5, 20-22`); for the open cue **In ⇤**, **Out ⇥** and **+ no music** take the playhead. **Save** snaps to whole frames and checks each window against the picture. **Add cue** scaffolds `cues/<id>/` and its sheet entry. **Build reel N** runs `video-mixer/deliver/reel.py` as a job, placing the certified masters on the reel.
- **Program strip** (under the picture) — **Listen as the program** plays the mix through the same duck, speech-band carve and swell as the render, live in the browser (the program bus in `preview_dsp.wasm`, ABI 6), with the guide voice levelled as the render hears it. **Duck** switches the duck off and on (A/B); the bed and guide trims are ±12 dB. The meters are BS.1770 momentary, short-term, integrated (gated) and sample peak, with the short-term loudness drawn against the delivery profile's target. What the live path leaves out (the master limiter, the dialogue-gated correction, anything pedalboard is missing for) is listed under it. The curves follow timeline time; a picture offset is not applied to them.
- Needs ffmpeg and ffprobe on the PATH.

Menu (⋯):

- Open a folder, add a recorded part (WAV/FLAC/OGG/AIFF, or drop on the timeline), export edits as JSON, forget a project, measure stems (computes telemetry).

## Save vs Render

- **Save** writes your edits into the project's presets and score (via `edits.save`). It does not re-render audio.
- **Render** starts `pipeline.py` on the project's score and streams the log in the log box. Use after saving to regenerate stems/mix.

## Instrument designer

The Design tab (and `/api/project/<p>/design/*`) lets you design an instrument:

- `kind`: `model` (physical model) or `hybrid` (layers).
- Start from a world instrument, a blank, or an existing preset.
- `check` reports the engine's problems and the project's rules.
- `audition` renders a short phrase to a WAV you can hear.
- `save` writes `presets/instruments/<name>.json` or `presets/hybrids/<name>.json`, optionally assigning/adding a track.

## AI co-pilot

**Co-pilot** in the top bar (or Alt+I) opens a chat panel on the right. Ask it for a change in plain words ("duck the strings under the vocal in the chorus", "write a cello counter-line for verse 2", "make the hall darker") and it does the work through the page's own commands, the same ones the buttons call (`web/js/copilot.js`).

- **Any model.** Settings picks the service: OpenAI, Anthropic (Claude), Google Gemini, OpenRouter, Groq, Ollama or LM Studio on this computer, or any other OpenAI-style service by its address. Claude and Gemini use their own APIs so tool calls come back whole; everything else uses the OpenAI chat format. **List** asks the service which models it has. A model without tool calling works with *Tool calls in text*.
- **Keys stay on your computer.** A key typed in Settings is kept in `%APPDATA%\music-generator\copilot.json` on Windows or `~/.config/music-generator/copilot.json` elsewhere (readable by you only; `MUSICGEN_COPILOT_CONFIG` moves it), or comes from `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`/`GOOGLE_API_KEY`, `OPENROUTER_API_KEY` or `GROQ_API_KEY`. The server makes the model calls (`mixer-ui/api/copilot.py`); the page is only told whether a key is set. Nothing is written into the project or the repository.
- **What it knows.** The project (parts, form and markers, chords, patterns, buses and routing, modulation and macros, the render window and queue, the undo history, the designers) and the latest quality report with its root causes, plus the skill's rules: it reads the sections of `AGENTS.md`, `SKILL.md`, `CHECKLIST.md` and `references/` it needs before writing notes, and its instructions carry AGENTS.md's stance and constraints.
- **What it can do.** Any mixer command, including the full-screen designers: `studio.open {view, from?, with?}`, `studio.get {path?}` (the open design as JSON, with its problems), `studio.set {design | patch | path+value}` (drawn, checked and previewed like an edit by hand), `studio.save`, `studio.revert`. The tab or designer a command belongs to opens before it runs, so you see each change. It can render, read the quality report and fix what failed, then render again.
- **Safety.** Every edit is an undo step, and **Undo this reply** steps back over all of a reply's edits. Saving, rendering, placing a new part, saving a design and clearing the undo history ask first (Settings can turn that off). `ui.click` and `ui.set` are not offered to the model. **Stop** ends a reply after the step running now; Settings sets the most steps a reply may take (40 by default).
- **Commands.** `copilot.toggle`, `copilot.ask {text}` (returns the answer), `copilot.stop`, `copilot.state`, `copilot.clear`. The chat is kept per project in the browser.

## API

Standard-library HTTP server on `127.0.0.1:8765`. All routes under `/api`. See `mixer-ui/api/server.py` docstring for the full route table. Cross-origin requests are answered only for loopback origins.

Key endpoints:

- `GET /api/projects` — list projects.
- `POST /api/open {path}` — open a folder.
- `GET /api/project/<p>[?score=<file>]` — session (the thing the page edits).
- `GET /api/project/<p>/stem/<track>.wav` — a stage-4 stem (pre mix bus).
- `GET /api/project/<p>/telemetry` / `POST .../telemetry` — read or compute stem telemetry.
- `POST /api/project/<p>/save` — write edits (`dry_run` for plan only, `score` to pick score).
- `POST /api/project/<p>/render` — start a render job.
- `GET /api/jobs/<id>` — job state + log tail.
- `GET /api/fx-library` — effect library (with installed processor plugins as `plugin:<id>`) + shipped chain presets.
- `GET /api/plugins` — the installed MGP plugins; `GET /api/plugins/<id>/file/<name>` one file of a plugin's folder (its `.wasm`, panel and panel assets only); `POST /api/project/<p>/plugins/<id>/analyze {file?, params?}` an analyzer's report on a WAV in `out/`. No route installs or changes a plugin.
- `POST /api/project/<id>/upload?name=&role=&start=&source=&licence=` — add a recorded part (raw audio body).
- `GET /api/project/<p>/design/catalog` — what an instrument design can be made of.
- `GET|POST /api/copilot/settings`, `POST /api/copilot/models`, `POST /api/copilot/chat {messages, tools, system?}`, `GET /api/copilot/rules` — the AI co-pilot's model side (no route returns a key).
- `GET /api/project/<p>/picture` — the Film workspace's picture facts; `POST .../picture/prepare` makes the proxy, filmstrip and guide envelope; `GET .../picture/proxy.mp4` (Range requests served), `.../picture/filmstrip.jpg`, `.../picture/frame?n=` (an exact still); `POST .../picture/cuts {cuts, threshold?}` writes the reviewed cut list; `POST .../picture/add {path}` makes a video file the picture and starts the analysis job, `POST .../picture/analyse` reruns it (both answer 202 with the job, followed at `GET /api/jobs/<id>`).
- `GET /api/project/<p>/spotting` — the film's cue sheet and reels; `POST .../spotting {cues}` saves windows, `POST .../spotting/add {id, title?, in_s, out_s}` adds a cue, `POST .../spotting/reel {reel?}` builds a reel (202, a job); `POST .../picture/hits {hits | null}` saves or clears the cue's spotted hits; `GET .../program?sr=` the program bus curves (cached in `analysis/picture/program.json`, guide in `program_voice.wav`).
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

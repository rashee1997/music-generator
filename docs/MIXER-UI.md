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
- **Inspector (strip)** — part/master settings.

## Film workspace

For a cue scored against picture (`scripts/video_score.py --video <file> --project <cue>`). Choose **Film** in the Layout menu (Alt+5).

- **Picture** (top) — the cue's picture, played from a low-res all-intra proxy that **Prepare picture** makes once with ffmpeg into `analysis/picture/`. The audio is the clock: the picture follows it (rate nudged up to 2% within a frame, seeked past a frame). Paused, the frame on screen is an exact still cut from the original. Timecode counts from `film.json` `timecode_start` (or the file's own timecode tag); 29.97 and 59.94 use drop-frame when the start timecode has `;`. **offset** moves the picture on the timeline in frames (kept per project in the browser). `,` and `.` step one frame. **Sync check** flashes every kept cut; **Streamers** draws a 2 s streamer and a punch for each hit. The video.* gate rows are listed under the picture.
- **Picture tab** (bottom panel) — the film's lanes on the timeline's time axis: timecode ruler, filmstrip, cuts, scenes and no-music windows, motion, speech with the guide sound's level, hits with their class window (a hit drawn red sits outside its window).
- **Cut review** (Picture tab toolbar) — the scdet candidates from the probe, a score slider for sensitivity, keep or drop, a one-frame nudge, a cut at the playhead, before and after stills of the selected cut, then **Save cut list**, which writes `spotting/cutlist.json` (the film's, for a cue under `cues/`) with provenance. The probe's own candidate list is not changed.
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
- `GET /api/fx-library` — effect library + shipped chain presets.
- `POST /api/project/<id>/upload?name=&role=&start=&source=&licence=` — add a recorded part (raw audio body).
- `GET /api/project/<p>/design/catalog` — what an instrument design can be made of.
- `GET /api/project/<p>/picture` — the Film workspace's picture facts; `POST .../picture/prepare` makes the proxy, filmstrip and guide envelope; `GET .../picture/proxy.mp4` (Range requests served), `.../picture/filmstrip.jpg`, `.../picture/frame?n=` (an exact still); `POST .../picture/cuts {cuts, threshold?}` writes the reviewed cut list.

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

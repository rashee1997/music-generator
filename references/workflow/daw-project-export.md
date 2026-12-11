---
title: DAW session export (.dawproject)
summary: Hand a whole session to a DAW - tracks, clips, levels, pan, sends, EQ, markers, tempo and meter - and say exactly which parts of the engine the format cannot carry.
tags: [dawproject, daw, export, handoff, session, stems, mixing]
load_when:
  - a person has to open the piece in a DAW, re-mix it, or edit a part
  - the delivery asks for a session file, not stems and a MIDI
  - a project's ambience or biome parts have to be editable
---

# DAW session export

`.dawproject` is the open session exchange format (Bitwig, MIT). A certified WAV plus a MIDI plus a folder of stems
still leaves the recipient rebuilding the session by hand; this writes the session itself. It is a **deliverable**:
it reads the score, the stems and the presets, writes a file, and cannot change a render's verdict.

```bash
python scripts/daw_export.py <project>              # -> <project>/out/<project>.dawproject
python scripts/daw_export.py <project> --check      # what would be written, and from which files
python scripts/daw_export.py <project> --embed      # copy the audio in (portable, much larger)
python scripts/daw_export.py <project> --notes      # also write the written notes as muted notes tracks
```

Beside the file go `<name>.daw.export.json` (what was mapped, and what was not) and `<name>.spatial.json` (the room
and the 3D, which have nowhere to go in the format).

## What the format can and cannot carry

| Carried | Not carried |
|---|---|
| Tracks, groups, mixer roles, colours | any room, IR, reverb-device definition |
| Clips with fades and their exact start time | any spatial/3D/binaural concept (no azimuth, height or distance) |
| Channel volume (dB), pan, mute, solo | stereo width, bass-mono |
| Sends (pre/post) to a return track | saturation, ducking, the lead carve |
| Generic EQ, compressor, gate, limiter | our biquads' exact filter shape |
| Markers, tempo map, meter map | the renderer's per-note expression |
| Notes lanes, VST2/VST3/CLAP/AU state blobs | (blobs need the plugin installed at the other end) |

So the 3D and the room are **already in the audio** and stay there: they were rendered into the stems and the master.
The export documents them, it does not transfer them. Writing a plugin reference instead would open an empty slot in
any DAW that does not own that plugin, which is worse than a comment that tells the truth.

## The map, as data

`references/data/presets/daw/export.json` holds the whole translation: `eq_band_types` (engine `hp`/`peak`/
`highshelf` → DAWproject `highPass`/`bell`/`highShelf`), `default_q` per band type, `track_colors` per role, the
return and reference track names, `approximations` and `no_equivalent` (the list the report prints). A new device or a
new DAW quirk is an edit there, not in the engine.

## What the numbers are

The session reads the **same resolver the render used** (`mix_engine.placement.default_spec` under this piece's
`mix_context`), then adds the mix preset's `inst_eq` entry, which the render applies as a separate stage. That is why
`-5.0 dB`, `pan 0.375`, `send 0.12` and the two EQ bands in the session are the render's numbers and not a second
opinion about them.

- **Clip placement** comes from `stems/<name>.wav` + `stems.json`: `start_s` and `length_s` are written as the
  clip's `time` and `duration`, so a stem that starts at 3.707 s lands at 3.707 s. A DAW that ignores an offset is the
  one bug this avoids by construction.
- **Ambience and biome parts** (`stems/components/` + `components.json`) become one track each, named
  `<bed> - <part>`, so a layer can be edited without re-rendering the piece.
- **Effects hits** (`kind` `sfx_hit` in `components.json`) go on one track per effects part, `<part> - hits`, one clip
  per hit at its own onset: a hit can be moved, muted or replaced on its own, the way a DAW holds one-shots.
- **The master** rides on its own track, `MASTER (reference render)`, muted: a picture of the certified render.
- **The score** is picked by which one plays the stems this project has (a folder can hold several scores, and the
  newest is not always the rendered one); every choice is listed in the report's `sources`.

## Fallbacks, not failures

Nothing here refuses a project for being incomplete:

| Missing | What happens |
|---|---|
| no score | tracks and roles come from the stem names (`guess_role`), levels from the mix preset |
| no mix preset | the shipped defaults resolve; the report says defaults were used |
| no stems | a notes-only session (`--notes` implied by the piece having nothing else) |
| no master in `out/` | no reference track; the rest is unchanged |
| no score, no stems | still a valid file, with a warning naming the reason |

## Web DAWs (OpenDAW and friends)

Some DAWs run in the browser and cannot reach files on disk. OpenDAW's importer asserts `external !== true`
("File cannot be external"), so a default (external) export imports with an empty timeline and no clip timestamps
there, even though the same file loads fine in Bitwig, Studio One or Cubase. For those targets use `--embed`
(or `--web`, which implies it):

```bash
python scripts/daw_export.py <project> --web
```

Two further OpenDAW-specific limits are on the DAW's side and cannot be fixed in the exporter: its generic
`Equalizer` device is recognised (`BuiltinDevices.equalizer`) but how many bands and which types it accepts is
OpenDAW's mapping, so an EQ with bands OpenDAW does not expect may come in empty; and OpenDAW does not appear to
import markers, so section/hit markers will not show up as a marker track there (they are still in the file and
load in desktop DAWs).

## Verification

`scripts/daw_export.py` validates `project.xml` and `metadata.xml` against the DAWproject XSD **from this repository**
(`references/data/presets/daw/schema/`, MIT, taken from `bitwig/dawproject`), then reloads the archive through
`dawproject-py` and reports the track count. That is schema validity and round-trip, nothing more: whether a given DAW
imports markers, automation or the generic devices as intended is that DAW's behaviour and cannot be proven here.

Known, documented behaviour of the readers: Bitwig 5.0.9 and Studio One 6.5 support tracks, sends, markers and
automation; Studio One took the generic devices later than 6.5; Cubase 14 imports tracks, groups, sends, levels, pan
and colours, and has been reported losing markers, automation and plugin settings from Cubasis exports. Target the
safe subset (`target: safe` in the map) and say which reader the file is for.

## Dependency

`dawproject-py` is **not on PyPI**, so `requirements.txt` pins one commit of it by hash (no floating branch: this
project has already had a broken build backend upstream once). It needs `lxml` only. Its own `DawProject.validate`
looks for `Project.xsd` beside `site-packages`, which pip never installs, so the exporter validates with this
repository's copy (`references/data/presets/daw/schema/`) instead of patching the package or the venv.

## What not to do

- Do not read the mix preset a second time in the exporter to get a number; call the resolver.
- Do not invent a pan or a level when the mix did not resolve one: write unity and say so.
- Do not put the master clip on the master channel, and do not leave it unmuted: it is a reference, not a second mix.
- Do not present the spatial sidecar as importable state.

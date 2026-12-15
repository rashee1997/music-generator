---
title: DAW session export (.dawproject)
summary: Hand a whole session to a DAW - tracks, clips, levels, pan, sends, EQ, automation, markers, tempo and meter, with parts that use the engine's own effects bounced - and say exactly which parts of the engine the format cannot carry.
tags: [dawproject, daw, export, handoff, session, stems, mixing]
load_when:
  - a person has to open the piece in a DAW, re-mix it, or edit a part
  - the delivery asks for a session file, not stems and a MIDI
  - a project's ambience or biome parts have to be editable
  - a piece with automation lanes, modifiers or effect chains has to open elsewhere with its moves
---

# DAW session export

`.dawproject` is the open session exchange format (MIT). A certified WAV plus a MIDI plus a folder of stems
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
| Automation of volume, pan and send level (`linear`/`hold` points) | an effect parameter as a device lane (printed instead) |
| Sends (pre/post) to a return track | saturation, ducking, the lead carve |
| Generic EQ, compressor, gate, limiter | our biquads' exact filter shape, our `fx` chain (bounced instead) |
| Markers, tempo map, meter map | the renderer's per-note expression |
| Notes lanes, VST2/VST3/CLAP/AU state blobs | (blobs need the plugin installed at the other end) |

So the 3D and the room are **already in the audio** and stay there: they were rendered into the stems and the master.
The export documents them, it does not transfer them. Writing a plugin reference instead would open an empty slot in
any DAW that does not own that plugin, which is worse than a comment that tells the truth.

## Automation

The score's moving settings (`references/mixing/automation.md`) go across as automation on the channel
(`scripts/daw_automation.py`):

| Lane | Becomes | Value |
|---|---|---|
| `gain_db` | the channel's Volume | the channel level (dB) plus the lane |
| `pan` | the channel's Pan | `(balance + 1) / 2`, 0..1 |
| `send` | the room send's Volume | the part's send times the lane's factor, 0..1 |
| `fx.<i>.<p>` | printed into the part's bounce | (below) |

- **Times are seconds on the render's clock** (`humanize.tempo_map_for`, the one the mix uses), so a move lands on
  the audio it moved, rubato and tempo points included. Without the humanize engine the lanes fall back to beats on
  the session's tempo map, and the report's `automation.time_unit` says `beats`.
- **Shapes:** the format has `linear` and `hold` only. `step` is a `hold` point; `exp`, `log` and `s` are sampled
  into straight pieces that stay within 0.1 dB (0.005 for pan and send) of the curve.
- **Modifiers and macros** (`modifiers.py`) are added to the lanes as the render adds them, followers included, and
  their 50-a-second curve is thinned to the same tolerance.
- **Not written, and said so** in `automation.tracks.<part>.skipped`: a pan lane on a part placed by its `spatial`
  block (the render does not play it either), a send lane on a part with no send, a lane on a part with no audio.
- A track with lanes gets its own `Lanes` (track=it) holding its clips and its `Points`, the layout the DAWproject
  reference writes.

## Bounces: parts with the engine's own effects

The format has no device for the `fx` chain or saturation, and a plugin reference would open an empty slot. So a part
that uses them (or has `fx.<i>.<p>` lanes) is **bounced**: its stem is put back on the piece's clock and run through
`mix_engine.chains.process_chain`, the render's own chain, up to the fader: gain staging, EQ, dynamics, saturation,
the `fx` chain with its lanes, low-end hygiene. The fader is at 0 dB and fades are off, because the channel carries
the level, the pan, the send and their automation, live. A tail (`tail_s`, 6 s) lets a delay or a shimmer ring out;
the part of it that stays silent is trimmed.

The printed files go beside the export in `<name>.bounced/<part>.wav` (or into the archive with `--embed`), the
track's comment says what was printed, and the part has no EQ device (its EQ is in the audio). The report lists them
under `bounced`. An ambience or biome part and an effects part's hits are never bounced: the render levels them on
their own path.

## The channel level

The render brings every stem to its level before anything else (`chains.staged_gain`: the gain staging), then adds
the part's mix level. The stems in `stems/` are pre-mix, so the session's channel level is both: the mix level plus
the staging gain, read from the same function the render calls. The report lists the staging per part in
`staging_db`. A bounced part has its staging printed, so its channel is the mix level alone.

## The map, as data

`references/data/presets/daw/export.json` holds the whole translation: `eq_band_types` (engine `hp`/`peak`/
`highshelf` → DAWproject `highPass`/`bell`/`highShelf`), `default_q` per band type, `track_colors` per role, the
return and reference track names, `approximations` and `no_equivalent` (the list the report prints). A new device or a
new DAW quirk is an edit there, not in the engine.

## What the numbers are

The session reads the **same resolver the render used** (`mix_engine.placement.default_spec` under this piece's
`mix_context`), then adds the mix preset's `inst_eq` entry, which the render applies as a separate stage. That is why
`-5.0 dB` (plus the staging gain), `pan 0.375`, `send 0.12` and the two EQ bands in the session are the render's
numbers and not a second opinion about them.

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
there, even though the same file loads fine in Studio One or Cubase. For those targets use `--embed`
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
(`references/data/presets/daw/schema/`, MIT, see its LICENSE), then reloads the archive through
`dawproject-py` and reports the track count. That is schema validity and round-trip, nothing more: whether a given DAW
imports markers, automation or the generic devices as intended is that DAW's behaviour and cannot be proven here.

Known, documented behaviour of the readers: Studio One 6.5 supports tracks, sends, markers and
automation; Studio One took the generic devices later than 6.5; Cubase 14 imports tracks, groups, sends, levels, pan
and colours, and has been reported losing markers, automation and plugin settings from Cubasis exports. Target the
safe subset (`target: safe` in the map) and say which reader the file is for.

## Dependency

`dawproject-py` is **not on PyPI**, so `requirements.txt` pins one commit of it by hash (no floating branch: this
project has already had a broken build backend upstream once). It needs `lxml` only. Its own `DawProject.validate`
looks for `Project.xsd` beside `site-packages`, which pip never installs, so the exporter validates with this
repository's copy (`references/data/presets/daw/schema/`) instead of patching the package or the venv.

## Importing it back

`scripts/daw_import.py` reads a `.dawproject` (the same zip of `project.xml` and `metadata.xml`, read with the standard
library, so the import does not need `dawproject-py`) and turns it into one Save payload. Nothing is written until the
person accepts the report; the mixer's Master > **Import DAWproject…** shows it, and the CLI only prints it.

| Comes back | How |
|---|---|
| a part's level | the track's volume less the staging gain this exporter wrote in its comment, so an untouched round trip changes nothing |
| the room send | the send's level |
| notes | a `<part> (notes)` track's notes, in beats; a note at the same start and pitch keeps its old articulation and keywords |
| markers | the person's markers; the section and hit markers the exporter wrote are recognised and left alone |
| volume, pan and send automation | score lanes, seconds turned into beats at the score's tempo; pan as a held lane, never on a spatial part |
| dropped, and listed | tempo and meter changes, mutes, plugin states, tracks the project does not have |

**Replace lanes** swaps existing lanes for the imported ones; left off, only lanes the score lacks are added.

```
python scripts/daw_import.py <project> <file.dawproject> [--replace-lanes]
```

## What not to do

- Do not read the mix preset a second time in the exporter to get a number; call the resolver.
- Do not invent a pan or a level when the mix did not resolve one: write unity and say so.
- Do not put the master clip on the master channel, and do not leave it unmuted: it is a reference, not a second mix.
- Do not present the spatial sidecar as importable state.
- Do not write an effect parameter as a plugin lane, and do not print the fader into a bounce: the level, pan and send
  stay live so their automation still moves them.

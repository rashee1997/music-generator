# Articulation maps, warp markers and take lanes

Three editing tools in the style of Cubase expression maps, Cubase and Ableton warp markers, and Cubase lanes / Logic
take folders. Each is plain JSON in the score, so a person on the mixer page and an agent writing the score (or calling
the page's commands) make the same thing. A score that uses none of them renders exactly as before.

## 1. Articulation maps (`scripts/articulation_map.py`)

A part names its articulations once, and each note says which one it plays by name (`art`). The map says what each
name sends to the engine:

```json
{"name": "Violins", "articulation_map": "orchestral_strings",
 "notes": [{"t": 0, "d": 1, "p": 67, "v": 90, "art": "staccato"},
           {"t": 1, "d": 2, "p": 69, "v": 80, "art": "legato+sul_pont"}]}
```

- `articulation_map` is a shipped name (`references/data/presets/articulation_maps/`: `orchestral_strings`,
  `sampler_keyswitch`; a project's own `presets/articulation_maps/` and the shared library work too) or an object
  `{"extends": "<name>", "default": "<name>", "articulations": {"<name>": {...}}}`.
- Per articulation: `art` (the engine technique: staccato, spiccato, pizzicato, tremolo, marcato, sul_pont, flautando,
  or an SFZ articulation), `group` (1-4) and `type` (`attribute`: this note only; `direction`: holds until another of
  its group), `length` and `velocity` (factors), `transpose` (semitones), `keyswitch` (MIDI note sent just before),
  `program`, `cc` ({"32": 2}), `channel`.
- `"a+b"` plays two groups at once (legato with sul ponticello): the engine gets both techniques.
- A note with no `art` plays the map's `default`. An unknown name fails `preflight.editing` with the nearest names.
- Keyswitch notes go to SFZ parts only (they would sound on any other engine).
- On the page: the editor's Art menu lists the map's names; the Lanes button picks or writes the map.
  Commands: `art.map.get`, `art.map.set`, `notes.art`.

## 2. Warp markers (`scripts/warp.py`)

A recorded clip pins moments of its file to beats; the render stretches the audio between them (WSOLA, pitch kept):

```json
{"t": 8, "d": 4, "p": 60, "v": 1.0,
 "kw": {"offset_s": 1.2, "warp": {"markers": [[0.48, 1.0], [0.97, 2.0]], "source_bpm": 96}}}
```

- A marker is `[seconds into the clip's audio (from offset_s), beat of the clip (from its start)]`; both rise.
- After the last marker the audio plays at its own speed, or follows the tempo map at `source_bpm`.
  `source_bpm` alone is musical mode: the clip follows ritardando and accelerando in the tempo map.
- A clip has warp or a varispeed layer, not both (`preflight.clips` fails both). Splitting a warped clip keeps each
  half's markers and the sound where it was.
- On the page: the clip editor's Warp section (markers, file tempo, a marker at the playhead). The page plays a warped
  clip at the file's own speed; the render stretches it. Commands: `clip.warp.get`, `clip.warp.set`.

## 3. Take lanes and comping (`scripts/comping.py`)

A part keeps every take, and `comp_regions` says which take plays where:

```json
{"name": "Lead", "instrument": "audio:lead_vox",
 "takes": [{"name": "Take 1", "notes": [...]}, {"name": "Take 2", "notes": [...]}],
 "comp_regions": [{"from": 0, "to": 8, "take": 1}, {"from": 8, "to": 16, "take": 0, "xfade_s": 0.02}]}
```

- Beats; take numbers start at 0. The older form `[from, to, take]` still reads.
- A note part plays the notes of each region's take that start inside it. A recorded part cuts its clips at the
  region edges without moving their sound and crossfades each join over the region's `xfade_s` (0.01 s by default).
  `comp.seam` measures the join.
- The key is `comp_regions`, not `comp` (a part's `comp` is its compressor).
- The page and the commands write the part's `notes` as the comp plays them on every save, so a reader of `notes`
  hears what plays. Takes with no `comp_regions` are kept alternatives.
- On the page: the editor's Lanes button (keep the current notes as a take, use a take, comp regions, crossfades).
  Commands: `take.list`, `take.add`, `take.remove`, `comp.set`, `lanes.open`.

## Checks

`preflight.editing` fails a map with an unknown key or name and a comp region that points at a missing take or
overlaps the one before. `preflight.clips` checks warp markers. Tests: `tests/test_articulation_warp_takes.py`.

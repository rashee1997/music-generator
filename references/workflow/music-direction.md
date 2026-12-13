---
title: Music direction
summary: The director's loop: brief, direction sheet, draft, listen, judge, change one lever.
tags: [direction, sheet, spotting, hits, sections, revision, judge]
load_when:
  - before rendering any piece
  - a target misses and one lever must change
---

# Music direction: decide what the piece must do, then judge what you made

A generator makes something and hands it over. A director decides what the piece has to do, makes a draft,
listens to it against that decision, changes one thing, and listens again. This file is the director's side of
the skill. The scripts only carry the decisions out.

The rule: **the first render is a draft.** Never deliver it on the strength of the code having run.

## 1. The loop

\`\`\`
brief (what, for whom, where it plays)
  -> spotting (only with a picture: watch once, mark starts, ends, hits, and what to remember)
  -> direction sheet (job, sections, motifs, hits, feel, avoid, tempo, mode, staging, delivery, video)
     templates/direction_sheet.json
  -> draft (scripts/compose.py from a brief, or a custom script from templates/custom_score_template.py)
  -> direct (scripts/direct.py: add a pulse, a fanfare, a bass line, change a tempo or an arc)
  -> render (scripts/render_natural.py score.json, which masters too)
  -> listen (scripts/listen.py cue.wav --direction sheet.json)    measurements + earshot
  -> judge (each target PASS / CHECK / FAIL, with the numbers)
  -> revise ONE lever (section 6), render, listen again
  -> deliver (the file, the sheet, the report, what still misses)
\`\`\`

Stop when every target passes, or when two revisions in a row do not move the failing target. Then say what
is left, and do not hide it.

## 2. Write the direction sheet the way a cue is decided

The sheet is the brief turned into things that can be checked, in the order a cue is decided: `templates/direction_sheet.json`,
copied to `<dir>/direction/direction_<title>.json` and filled. The project gate rejects overlapping `sections`, `hits`
that disagree with `hits_at`, or a `video` block naming a picture it cannot find.

### 2.1 Decide in this order

Feel first, fit to the picture second, thematic unity third: music in the wrong mood is worthless whatever else it
gets right.

1. **The job** (`purpose`, `job`, `audience`): decide what the music must do, then write it down. A cue that does two
   jobs badly is worse than one that does a single job precisely.
2. **What the music knows** (`point_of_view`): the camera knows only what it has seen, the music may foreshadow. The
   same happy figure that sets up a character's fall is foreshadowing, one scene later it is a spoiler.
3. **Start and stop** (`in_point_s`, `out_point_s`, `duration_s`): start on the effect, not on a bar line; a cue may
   sneak in behind sound effects rather than announce itself.
4. **The arc** (`sections`): form separates film music from concert music; when the drama shifts, the music shifts.
   Mark sections in seconds, with what the picture does and what the music does, and let the sync points be the
   section starts.
5. **The palette, then the motif** (`instruments`, `avoid_sounds`, then `motifs`): a motif in the wrong instrument is
   a costume change, not an idea.

### 2.2 Spotting: the four markers

With a picture, watch it once end to end and mark four things. The notes are the sheet:

| Marker | Goes into | What it is |
|---|---|---|
| start | `sections[0].start_s`, `in_point_s` | where the cue enters, chosen for the effect (sneak in, or land on the cut) |
| end | `out_point_s`, `ending` | where it leaves, and how: `hard_out`, `tail_out` or `combination` |
| hit | `hits_at` + `hits` | a moment the music must land; hard (a cut, an explosion) or soft (a head turn, a line ending) |
| descriptive | `sections[].action`, `notes` | a line of dialogue, a look, a shape in the frame - a reminder, not a sync point |

A **hard sync point** must land on a specific frame (an explosion, a punch, a cut); a **soft** one may drift. The same split is `hits[].sync`, and the cut-sync window versus motion hits in the picture path.
A `sync: hard` hit also opens a +-150 ms gate window where the level drop is not a defect; as `kind: cut` it stops the sustained voices on a 15 ms ramp (`quality-gate-rows.md` section 8); a hard accent over held strings is `kind: musical`.

Endings: a **hard out** ends on an accent and hands the frame to the sound effects; a **tail out** fades on a long
note so the music leaves unnoticed, which is what most cues do; a **combination** accents then fades, so an editor
can extend the scene later. Film underscore almost never uses the repeat-and-fade of a pop song.

**Err toward more sync points, then thin them.** A chord change on time is enough to acknowledge a moment; a cue
afraid of "Mickey Mousing" ends up hitting too little and the music barely feels like it belongs. Do not echo what the
audience can already see: hit the structure, not the emotion the actor is playing. No cut? Spot what you have - a
script, a scene list, a mood brief - one sheet per cue, seconds written out; for a game the sheet describes states
instead of timecode (section 5).

### 2.3 The fields

The core targets. `listen.py` reads these directly, so fill them with words and numbers, not intentions.

| Field | What to write | Example |
|---|---|---|
| `brief` | a refined, meaningful production brief distilled from the user's raw request — never a verbatim copy of vague or typo-ridden chat wording | "60 s on a stream bank at first light: water as the constant floor, night layers cross-fading to the dawn chorus, wind only in soft low-band passes, three sparse modelled instruments underneath, stereo+binaural; losses: chopped notes, an abrupt ending, continuous wind" |
| `purpose` | where it plays and what job it does | "45 s trailer opener; quiet start, hit at 24 s, reveal" |
| `medium` | what it is for | `film`, `ad`, `game`, `album`, `social`, `installation` |
| `audience` | who hears it, where, what they already know | "a festival audience, no narration, played loud" |
| `point_of_view` | whose ears we are in, and what that forbids | "the character's: no music she cannot hear" |
| `feel` | 1-3 plain words the listener must hear | `["epic", "triumphant"]` |
| `avoid_feel` | words that must lose, the nearest wrong feel | `["sad", "calm"]` |
| `instruments` | what must be audible | `["taiko", "brass", "strings"]` |
| `avoid_sounds` | what must never appear | `["drums", "choir", "bell"]` |
| `pulse` | `steady`, `loose` or `none` | `steady` for a trailer, `none` for a sad solo piano |
| `tempo_bpm` | the range the score should be in; one number only when a cut fixed it | `[96, 112]` |
| `key`, `mode` | the key, and major or minor (the strongest cue) | `D`, `dorian` |
| `energy` | 0..1 how hard it pushes, relative to the mood's own band (0.5 = midpoint, calm 0.40, epic 0.68) | `0.6` for a confident build, `0.35` for reflective |
| `space` | `dry`, `studio`, `hall`, `large_hall`, `cathedral`, or the project space preset | `large_hall` for landscape or "reverb mix" |
| `loudness_lufs` | integrated loudness for the destination | `-16` (web/video), `-18` to `-16` (film underscore), `-20` to `-18` (bed under a voice) |
| `true_peak_max` | ceiling in dBTP | `-1.0` |
| `hits_at` | seconds where a hit, a cut or a reveal must land | `[24.0, 38.0]` |
| `duration_s` | length the picture needs | `45` |
| `spatial_staging` | each part's azimuth, elevation and distance; the presets must match | `{"flute": {"azimuth": 0, "distance": 1.4}}` |
| `idiom` | the tradition this piece writes in, the conventions it follows, the clichés it must not do, and the cues that carry it (`tradition`, `why`, `conventions`, `avoid_conventions`, `cues`, `sources`) | `{"tradition": "western art-music adagio", "avoid_conventions": ["a four-on-the-floor pulse as shorthand for epic"]}` |
| `instrumentation` | one entry per part: why it carries what it carries, and the `preset`, `family`, `bank`, `role`, `articulations` and `range` that let it | a part whose samples hold nothing above 8 kHz is declared here, not discovered at `realism.air` |
| `acoustics` | why the space does the job, the room's geometry/`rt60_s`/materials (numbers live in the preset), and the sources or measurement behind them | `{"space": "valley", "room": {"rt60_s": [2.4, 3.2]}, "sources": ["references/spatial/acoustic-laws.md"]}` |
| `predicted_gate_conflicts` | the rows this brief is expected to disagree with, written **before the first render**, with `why`, `expected` and the score's `score_sha256` | `{"row": "shape.contrast", "why": "the brief holds one mood on purpose", "expected": "~14 dB against a 12 dB floor", "score_sha256": "<64 hex>"}` |
| `piece_type` | which gate profile judges it; declare it rather than letting keywords guess | `cinematic`, `groove`, `ambient` |
| `focus` | what carries the piece: a line, a bed, a groove, a surface or a gesture | `drone` for a farewell, `groove` for a beat with no tune |
| `intent` | what it is, in words the engine owns: emotions, register, scene, tensions, what to avoid | `{"emotions": ["grief"], "scenes": ["farewell"]}` |

`listen.py` checks `feel` against `avoid_feel` as a forced choice and looks for an onset within 0.3 s of every
`hits_at`; nothing else is a gate row, which is why the blocks below stop a green cue from being the wrong cue.

**The director's blocks.** Each one answers a question a composer is asked out loud before writing:

| Block | The question it answers |
|---|---|
| `job` | what must the music do, in order of importance? (a list, not a sentence) |
| `story` | the cue in one sentence, first moment to last |
| `sections` | the arc in seconds: `name`, `start_s`, `end_s`, `energy`, `action` (picture), `music` (what enters and does what), `role` (`place`, `establish`, `build`, `peak`, `transition`, `button`, and `release`/`resolve` or `rupture` for a cue that resolves or breaks) |
| `motifs` | the theme plan: `name`, `first_at_s`, `shape` (its few notes), `returns` (where it comes back and how it changed) |
| `hits` | the same moments as `hits_at`, each with `kind` (`cut`, `motion`, `musical`), `sync` (`hard`, `soft`), `sound`, and `why` - the reason the moment needs an accent |
| `ending` | how it leaves: `hard_out`, `tail_out`, `combination` |
| `mix_intent` | `hero`, `support`, `sits_under` (what must win), `must_hear` (audible by when), `leave_free_hz` |
| `expression` | how it is played and heard: `sonic_picture`, `performer`, `producer_moves`, `anti_generic`, `cues`, `theme` (2.11) |
| `immersive` | whether the field is doing a job, and how: `why`, `engine`, `anchors`, `movers`, `height`, `room_changes`, `objects`, `make_way_for`, `deliverables` (2.10) |
| `delivery` | `format`, `sample_rate`, `bit_depth`, `stage` (`web`, `broadcast`, `cinema`), `output_targets` (the score names the same set) |
| `references` | the reference in words, never a track (2.5) |
| `video` | the picture this cue was written against, when there is one (2.6) |

**Sheet internal consistency (check before writing the score):**
- **Bar-grid and timestamp math:** at `BPM` in `N/4` time one bar is `N * (60.0 / BPM)` seconds. Put section boundaries
  and structural hits on bar lines, and give every event one timestamp across `motifs[].first_at_s`, `hits[].t`,
  `hits_at` and `mix_intent.must_hear`.
- **One canonical track name:** `spatial_staging` keys match the score's track names one to one.
- **No false `avoid_sounds` collisions:** do not write a forbidden sound word into `sections[].action` or `music`.
- **`leave_free_hz` is for speech only:** set the pocket (`[250, 3800]`) only when `video.dialogue.present` is `true`
  or a voice-over runs; for pure music leave it empty (`[]`) so the midrange is not hollowed out.

### 2.4 and after: picture, space, expression, palette

The rest of the sheet's fields are `references/workflow/music-direction-fields.md` (§2.4 to §2.14): size and ending
for a picture, references in words, the `video` block, staging, what the piece is, the SFZ palette, directing in
space, the `expression` block, the craft pass, the section `role`, and the palette and bar decisions. Read that file
while filling the sheet; this one is the loop, the order, spotting and the fields.

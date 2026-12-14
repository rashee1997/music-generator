---
title: Direction sheet fields
summary: The direction sheet after spotting - picture size, space, expression, the craft pass, the palette and the bar.
tags: [direction, sheet, video, staging, expression, craft, palette, meter, role]
load_when:
  - filling the direction sheet beyond the sections and hits
  - a sheet needs its expression block, staging or video block written
  - choosing the palette and the bar
---

# Direction sheet fields (§2.4-§2.14)

The continuation of `references/workflow/music-direction.md`. Section numbers are kept from that page.

### 2.4 Size and ending follow the picture

**The further the camera is from the subject, the bigger the music may be.** A wide of a mountain can hold a lot of
orchestra; a close-up of a hand cannot. The reason is dialogue: the score drops in size whenever the camera is inside,
because that is where the talking happens, and a cue that does not soften for the quiet moments is pulled down by the
dubbing mixer at the dub, losing its climax with nobody hearing why. Write the shot into `sections[].action` and let
`energy` follow it.

### 2.5 References in words, never a temp track

A temp track is reference music laid under the cut to test the mood. It causes "temp love": the attachment that makes
an original score feel wrong by comparison, and the reason composers are asked to imitate it.

- `references` takes **words**: "a slow cello line over a soft pulse, like the opening of a documentary", never a
  track name and never a melody that belongs to someone. The writing has to be original for legal reasons and because
  a copy is a locked door.
- **A film composer's or a film's style is a list of devices, not a name.** Write what the sound is made of: "a sustained
  pipe-organ pedal under a rising pulsed arpeggio, low brass swells at the turning points, a simple theme that returns
  larger, a hard cut into silence". Do not write the composer, the film or a melody of theirs into the sheet or the score
  (the sheet is words, the writing is original). A "like X" brief is read into those devices in the craft pass
  (`references/workflow/director-craft.md` section 1) and the research note.
- With a temp track, read what the brief wants from it (texture, tempo, space), write that into the sheet, and judge
  the draft against the sheet.

**Read the brief's words before the sheet.** Separate the mood ("motivational", "adventure", "melancholy") from the way
of playing it ("slow", "reverb", "sparse", "driving"): the mood sets mode and tempo, the modifiers set energy, room and
density. When mood and genre disagree on tempo, the mood wins 2:1; check `meta.mood_notes` (mapping:
`emotion-and-scoring.md` section 1a).

### 2.6 Direction to picture: the `video` block

Against a cut, the picture decides six of the sheet's values and the rest stay hand decisions. `scripts/video_score.py`
probes the file and fills the sheet: the median cut interval sets `tempo_bpm` (1, 2, 4 or 8 beats, frame-locked), cuts
become `hits` with `kind: cut, sync: hard`, movement inside a shot becomes `kind: motion, sync: soft` and is never
judged against cuts, mean luminance picks the mode (dark reads minor, bright reads major), the horizontal centre of
motion sets the lead and pad azimuth, and motion binned into sections labels `sections`.

| Key | Holds |
|---|---|
| `enabled` | `false` for a music-only piece; `true` only when a picture exists |
| `source`, `in_s`, `out_s`, `fps`, `duration_s` | which file, and the part of it this cue covers |
| `cuts`, `cuts_count`, `cut_source`, `motion_hits` | the candidate cut list, and which detector produced it |
| `cut_sync` | `early_ms`, `late_ms` - the sync window the hits are judged in (ITU-R BT.1359) |
| `dialogue` | `present`, `duck_db`, `snr_min_db` - whether the music has to get out of the way, and by how much |
| `master_profile`, `deliverable` | `streaming`, `broadcast` or `cinema`, and the container/codec the mux writes |

A music-only sheet keeps `enabled: false` and nulls; with `enabled: true` it must name `source`, `fps`, `master_profile`
and the sync window. The picture rows (`video.duration_lock`, `video.cut_sync`, `video.dialogue_snr`,
`video.master_compliance`) run beside every music row; the full path and its limits are in `video-scoring.md`.

### 2.7 Stage the ensemble in 3D space and spectrum

Parts that share the midrange (`500-4000 Hz`) during the climax turn muddy when they sit in the same place. Stage
`spatial_staging`, and the matching instrument presets, by the rules in `references/spatial/immersive-spatial.md`
(what may be lifted, what stays on the floor) and the `spatial.z_separation` row in `references/mixing/quality-gate.md`
§5d (25 deg azimuth or 15 deg elevation between competing pairs). Give the sub-bass (`< 120 Hz`) to one foundation
part and high-pass the higher parts so low end does not accumulate.

### 2.8 Declare what the piece is, then what it plays

A sheet that names only notes and tempo can be played correctly and still be the wrong piece. Three fields prevent
that, and they are checked rather than trusted:

- **`piece_type`** picks the gate profile: which rules apply, and what the subject is expected to be.
- **`focus`** names the subject: `melody` (a figure the ear follows), `drone` (a held centre), `groove` (kick, bass and
the cell), `texture` (a surface), `gesture` (events in space). The profile carries a default; write it when the piece is
not that default. `focus.declared` FAILs if the type expects a line and none is there, and names what the piece has.
- **`intent`** is the meaning, as data: `emotions`, `registers`, `scenes`, `tensions`, `avoid`, `must_hear`, `words`.

Every word resolves through `references/data/presets/intent/synonyms.json` to a concept the engine owns, so "heartbroken"
or "funeral" works and an invented mood name is an error that lists the closest words. A concept carries its forbidden
gestures with it (`grief` forbids a major cadence), which `intent.avoid` measures against the notes. The vocabulary, the
row behaviour and how to add a word: [`intent-and-focus.md`](intent-and-focus.md).

### 2.9 When the palette is sampled (SFZ): direct for naturalness, not for realism

An SFZ library sounds recorded and still sounds played by a machine, because the machine part is what the renderer sends it.
The SFZ path carries **one MIDI channel**: timing, velocity, strum and the articulation gate are humanized exactly as on the
GM path, and one controller curve carries dynamics every 15 ms. It does not send per-note vibrato, a per-note expression
arch, a pitch scoop or a glide (`CHECKLIST.md` 3b lists the whole split). So direction moves the arc into the places the sheet
already controls:

| The sheet says | What the SFZ path turns it into |
|---|---|
| `instruments` naming a patch family per part | which sample set plays: sustain, staccato, marcato, pizzicato, tremolo, legato or key-switch |
| `sections[].music` naming articulation | every note's `"art"` - the attack of a staccato chord and a sustained line are different recordings, not one sample at two lengths |
| `energy` and the score `dynamics` arc | the one continuous controller curve; without it the part holds one level from first note to last |
| `space` | the room the dry free sets have none of; a dry SFZ stem is a bug, not a close sound |
| `spatial_staging` | azimuth and distance per part, so sampled and procedural stems sit in one room |

Two consequences for the direction sheet itself:

- **Write the articulation plan, not just the notes.** A cue that wants a soaring line and a chattering accompaniment needs
  two patches and an `art` on the notes; asking one sustain patch to do both is the single most audible sample tell.
- **A sustained solo is a declared limit.** Nothing in the SFZ path shapes inside a note, so a long solo flute or violin note
  keeps its looped sample level. If that flatness is exposed in the mix, direct that line to the GM path (it gets per-note
  vibrato and an envelope) or the vocal engine, and write which ran in the sheet's `notes`.

Judging it: `listen.py` still judges mood, pulse and form (it cannot hear sample looping), so add the measurements that can -
`naturalness_check.py` reports `spec_flux` and warns when the timbre is static, and the `modulation_flutter` gate row reports
6-25 Hz choppiness on pad, melody, lead and counter stems. Both are proxies: a WARN on a sampled stem is a question about
articulation and patch choice, not a number to lower.

### 2.10 Directing in space: Immersive 2.0

Whether the field does a job, which parts move and why, the height plan, the room changes and the deliverables
that carry them are decided in [`directing-space.md`](directing-space.md); the numbers they describe live in the
presets, never in this sheet.

### 2.11 How the music is played and heard: the `expression` block

This is the entry point of the whole piece. A sheet that says what the cue must do (`job`, `energy`, `feel`) still leaves
the agent to invent what it sounds like, and an agent left to invent writes the generic version: a pad, an arpeggio and a
drum loop in the right key. A human producer decides how the music is *played* before a note exists. Write these
before the score; they are read by `quality_gate.direction_rows` and by `scripts/helpers/expression_report.py`.

| Field | Decide | The test it can fail |
|---|---|---|
| `sonic_picture` | stand in the room: what the listener hears in the first ten seconds, in the middle and in the last note, in plain physical words (distance, size, materials, who is near) | the score's first ten seconds contain what it says |
| `performer` | who plays each part and what a human does: where the player breathes, leans on a beat, lets a note die, plays slightly behind or ahead; how many players share a section part, and whether the same player is the same player all piece | `humanize`, `mood`, `articulation` and, for a section, `ensemble` are set to say it |
| `producer_moves` | what a producer does that a score does not say: a filter that opens over sixteen bars, a full stop before a hit, a reverb throw on the last note | each move has a preset key or a score event |
| `anti_generic` | the generic version of this cue in one sentence, and the one thing that stops this cue being it | the sentence names a measurable difference (a pulse that changes, a leap on a weak beat) |
| `cues` | per section: `arousal` (low, mid, high), `mode_register`, `tempo_trend`, `dynamics`, `articulation`, `timbre` (what changes in the colour when the section gets loud, not only how much louder it gets) | `expression.arousal_order` compares the written notes with the sections' `energy`; realism report dimension 1 measures the colour |
| `theme` | the melody's identity: `contour`, `interval_character`, `rhythm_cell`, `why_memorable`, `variation_plan` (how it changes each time it returns) | `melody.variety` measures interval entropy, range, leaps and bars that repeat exactly |

The cue table follows the research on what carries emotion in music: mode, tempo, register, dynamics, articulation
and timbre, acting mostly additively (`knowledgebase/genre-and-feel/emotion-cues.md`). Decide all six per section; a
section that leaves one open gets the default of the last section, which is how a tense cue ends up calm.

Rules:

**Theatrical realism is decided here, not fixed in the mix.** Three declarations carry it and all three are read by
the engine: a part whose colour changes with loudness says so with `timbre_dynamics`; a section says how many
players it has with `ensemble`; the score says how the bar breathes with `elastic`. If the sheet's `performer` field
cannot say which of those applies, the piece has not decided how it is played. The facts and the working figures are
in `knowledgebase/sound-design/theatrical-realism.md`; the rules and the blocks are in
[`theatrical-realism.md`](../mixing/theatrical-realism.md). Measure the result with
`python scripts/realism_report.py` after the render, and put its WARNs in the director's second review.

1. **Write the theme as a shape, not a mood.** "Heroic" is not a theme. "A rise of a fifth, a step back, then a fall,
   long-short-short-long, the leap on the weak beat, inverted at the return" is one. A melody an agent writes without a shape
   is the average of every melody it has seen.
2. **Every return of a motif changes one thing** (interval, rhythm, register, harmony, instrument) and keeps another. The
   plan says which, in `theme.variation_plan` and in `motifs[].returns`. Name it as one of the three returns the engine can
   play: `transpose` (the same contour, moved), `invert` (the contour mirrored around the phrase's first degree) or
   `displace` (the phrase moved across the barline the first statement sat on) - `theory.vary_phrase(transform=...)`.
3. **Name the human act.** "Violins sustain" is a patch. "The violins enter late, swell with the bow and drop off before the
   change" is a performance, and it becomes `dynamics` in the score and `articulation` on the notes.
4. **The generic version is named so it can be refused.** If the score's first idea is the sentence in `anti_generic`, rewrite it.
5. **What the metrics cannot say stays said.** `expression_report.py` measures arousal cues and melodic variety from notes.
   It does not measure valence, taste or whether the theme is good; say so in the report.

### 2.12 The craft pass

After the sheet is filled and before any note, answer the six questions in [`director-craft.md`](director-craft.md) section 1:
the hook, the arc, the density map, the lanes, the contrast and the ending. Each answer goes into a field above
(`motifs`, `sections`, `mix_intent`, `expression`), so nothing new is added to the sheet. The same file lists the
failures that make a piece read as generated and the counter for each, the rules for blending traditions, and the review
after the render. A ringtone, alert or loop adds [`short-form-and-ringtones.md`](../scoring/short-form-and-ringtones.md).

Sections 3-8 (cue order, picture moments, adaptive music, revision levers, earshot, delivery): [`music-direction-revision.md`](music-direction-revision.md).

### 2.13 The section `role` is a checked field, not a label

`role` on a section is read by the gate when the piece's profile declares a `scene` block
(`references/mixing/quality-gate-scenes.md`). It must be one of the roles in
`references/data/presets/gate/data/scene_roles.json` (`place`, `establish`, `build`, `transition`, `peak`, `release` or
its spelling `resolve`, `rupture`, `button`); a typo is `scene.preset` FAIL, never a silent default. The role decides
which of its own windows may waive a whole-piece ceiling (`waive_ceiling`), which band the groove is judged in
(`bsi_mode`), whether an unresolved tension is allowed (`huron_resolution_gravity`) and where the piece must actually be
silent. So write the role you mean: a section called `peak` that is quieter than its build is a promise the music
breaks.

### 2.14 The palette and the bar are decisions

Two defaults decide a piece before the first note: the General MIDI program that was easiest to name, and 4/4. Both
are legitimate. Neither is a decision until the sheet says why.

**The palette: think wide before you choose.** The first instrument that comes to mind is the General MIDI program a model has seen most. Counter it on purpose:
run `python scripts/palette.py --suggest "<the brief>"` (anchors the brief names, colours whose sound fits its feel, hybrids, and wildcards it never asked for), then
write down for each part the instrument you chose, why, and the ones you rejected. Aim for real variety — about a third of the parts custom (a model, a hybrid or a
database instrument) is a good target and four different instruments is a common start, not a floor (a duo can be the right answer, with a why) — and one colour that surprises: an invented hybrid under the lead, a world
instrument doing a Western job, a struck string where a pad would have been. Think in roles, not names: who carries the figure, who is the bed, who is the pulse, who is the colour, and make at least two of them different from the
default. A surprise is justified by the brief (the desert wants reeds and buzz, not strings), never by novelty alone. `feature.palette` flags an inherited all-GM palette.

**The palette.** Choose in this order, and write the reason in `instrumentation.parts[]`:

1. **The sound the brief names.** A duduk is a duduk; a pad is not.
1b. **A custom instrument of the database** (`knowledgebase/world_instruments_db.md`): for a named instrument it lists as modelled, scaffold `synth:<id>` and use it as the primary, through the simulated mic array; GM and SFZ come after it.
2. **A project preset** in `<project>/presets/instruments/`. A colour the piece needs twice is a preset, not a tweak.
3. **A shipped virtual instrument** (`python scripts/instrument_synth.py list`): a pitched model with no SoundFont and
   no recording, played as `synth:<name>`. `handpan` and `glass_harmonica` ship; a project adds its own from a similar
   instrument's measured physics and says it is an invention.
4. **An SFZ library**, when the brief asks for real samples.
5. **A GM program**, when it is the right sound and not merely the first one.

A piece needs one colour it did not inherit. One is enough: a palette of novelties is a medley. Layer the model with
a real section (a sampled marimba, a bowed line) so room and noise come from players, and never leave a synth part
alone in a band - it has no body of its own. Seat it by register (top mode under about 8 kHz), then space, then
velocity; a dry model is a plugin and a flat-velocity model is a test tone.

**The bar.** 4/4 is right when the pulse is the subject: a groove, a march, a loop, a four-on-the-floor cue. It is
wrong by default for a cue whose job is breath, hesitation, folk idiom or a chase.

| Bars | When it earns its place |
|---|---|
| 4/4 | the groove is the piece; a trailer hit on the downbeat; a loop that must line up with picture |
| 3/4 | a waltz, a lullaby, a carousel, a memory; a phrase that turns every three beats |
| 6/8 | a barcarolle, a jig, a rocking or limping gait; two groups of three, not three of two |
| 5/4 | one extra beat that will not resolve; a limp, a threat, a dance that never settles |
| 7/8 | a chase, a ritual, an asymmetric ostinato (2+2+3 or 3+2+2) |
| 9/8 | 3+3+3 a wide compound sway (a chase in slow threes); 2+2+2+3 aksak, a limp that lands late |
| 12/8 | a slow blues, a processional, a wide swing |
| mixed | a form that changes with its sections: state it as a `meter_plan` |

**A bar that changes, and two bars at once.** A `meter_plan` at section turns is how a cue changes air (4/4 stare,
9/8 chase, 4/4 climax). The performance layer reads it: the metric accent, the bar breath and the anticipation follow
the plan's own bar lines, so a 9/8 bar is accented 3+3+3, not at the half of a 4/4 bar. A part may declare its own
`"meter": [num, den]` on the track — polymeter — but only with an anchor part keeping the piece's bar and cycles chosen
to re-align (6/8 against 9/8 every two bars), never two long odd cycles that phase into a near-miss. See
`references/workflow/meter-and-tempo.md`.

Write the choice in the sheet's `meter` block (`{"plan": "4/4 for the statement, 7/8 from bar 9", "why": "..."}`) and,
when it changes, as the score's `meter_plan` (`scripts/meter.py` validates it). Change meter at a section turn, not
mid-phrase, unless the phrase is built to be cut. A metric modulation (a dotted quarter becoming the new beat) is a
transition, not an accident: name the old and the new pulse in `why`.

**The three-bars procedure (mandatory, before any note).** 4/4 is what a piece falls into when nobody chooses, so choosing is a written act:

1. `python scripts/meter.py --suggest "<the brief in plain words>"` lists bars by the brief's own words (and always at least three distinct meters, 4/4 only when the idiom makes the pulse the subject).
2. Pick one and write it in `meter.plan` with a `why` that says what the bar does to *this* brief: the limp, the sway, the lean, the breath, never "it fits".
3. List two bars you weighed and rejected under `meter.considered` (`meter`, `rejected_because`). A 4/4 piece does the same: a groove, a march or a loop says so in `why`, and still lists two.
4. Odd inside a square bar is also a decision: a 3+3+2 accent grid in 4/4, a 2+2+3 ostinato under 7/8, a 3+2 phrase over 5/4. Write the grouping, not just the bar.
5. Change at a section turn with a `meter_plan`; a metric modulation names the old and the new pulse.

`feature.meter` (`features_report.py`) warns when a 4/4 piece has no recorded decision or a non-4/4 piece has no reason. Idioms and groupings:
`knowledgebase/genre-and-feel/meter-idioms.md`; the candidates are data in `references/data/presets/meter/idioms.json` (a project extends it with its own meter idioms file under its presets).

Do not write a 4/4 piece with a 3/4 bridge because the form needed a change of air: that is a bar decision the sheet
never made. `references/workflow/meter-and-tempo.md` has the numbers and the notation/bar-map consequences.

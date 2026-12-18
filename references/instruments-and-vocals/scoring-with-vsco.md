---
title: Scoring with VSCO
summary: How to write, voice, balance and space a score for VSCO 2 Community Edition so its recorded chamber sound reads as an orchestra.
tags: [vsco, sfz, orchestra, scoring, recorded, wet, articulation, velocity, doubling]
load_when:
  - a score names a vsco2_ce instrument
  - choosing articulation or velocity for a recorded library part
  - grading a VSCO-rendered piece before delivery
---

# Scoring with VSCO

VSCO 2 Community Edition is a recorded chamber orchestra. The sample already carries its room, its
bow, its breath and its microphone. Do not re-room it, re-bow it or re-voice it as if it were a
single-layer SoundFont. The engine resolves every VSCO part as `recorded_wet` for exactly this reason.

## Choosing the backend

The engine resolves a part from how it is declared; write the choice in the part's `why` and the sheet's backend, not after the render. `part_profile` reads the same declaration, so the log, the gate and the mixer agree.

| The part needs | Backend | Why |
|---|---|---|
| a real recorded string, brass or woodwind line with velocity layers, round-robin and per-articulation recordings, inside VSCO's ranges | **VSCO (`recorded_wet`)** | the only sampled path with real layers; the room is in the sample and the engine leaves it alone |
| a drum kit, a tuned percussion, or an instrument VSCO does not record (no choir, no woodwinds beyond the menu) | **SF2/GM (`sf2_dry`)** | the bank has the part; velocity is gain only, so the family laws and `velocity_timbre` carry the dynamics |
| a synth, a struck/buzzed tone, or an invented sound | **model (`synth:<id>`)** | velocity, takes and a placed room through the mic array; no recorded body, so say what it is |
| a smooth, even sustain over a recorded body, or a gliding line over a recorded attack | **hybrid (model + sfz)** | the model is continuous where the library's velocity layers step; see "When to hybridise" |
| a recorded attack with a dry body, or a bright transient under a wet sustain | **hybrid (sfz + sf2)** | layers are banded (`hpf_hz`/`lpf_hz`) so each keeps its own register; never let both hold the same octave at full gain |

More than one backend in a piece is normal: `project mode` reads `hybrid` from the set of resolved parts and each part keeps its own profile. The one thing that is never right is copying a part across backends and keeping its `gain_db` (E21): the banks are recorded at different levels and the rooms differ. Measure wet RMS and set the trim from measurement.

## When to hybridise

A recorded library is continuous in time but stepped in dynamics: velocity picks a layer, and a note between layers takes the nearest recording. A modelled instrument is the opposite: continuous in velocity, thin in body. A hybrid puts the model's continuity under the library's body.

- **Smoothing a steppy line.** Layer a quiet model sustain under the sfz part, 6-12 dB down, banded to the register the part lives in (`hpf_hz` below its fundamental, `lpf_hz` above its presence). The library keeps the attack and the room; the model fills the gaps between its velocity layers.
- **A gliding line.** A portamento or theremin-like figure over a recorded texture: the model carries the glide, the library carries the grain.
- **Invented instruments.** The same shape as always: mark `invention: true` and say which layers played. A `hybrid:` preset takes 2-4 layers of different kinds (`model`, `sf2`, `sfz`); the gate refuses one kind alone, a library it does not know, or an instrument the library does not list.

```json
{"character": "...", "invention": true, "sustain": true, "range": [36, 96],
 "layers": [{"name": "glass", "source": "model", "instrument": "glass_harmonica",
             "gain_db": -4, "pitch_range": [60, 96], "why": "the continuous shimmer the layers step over"},
            {"name": "body", "source": "sfz", "library": "vsco2_ce", "instrument": "celli",
             "gain_db": -3, "hpf_hz": 80, "why": "the recorded body, attack and room"}],
 "sources": ["the physics each model layer rests on"]}
```

Every layer plays the same humanized performance (one seed), so they move like one player. An sfz layer's notes keep their `art`.

## Arranging so parts do not clash or sound cheap

1. **One owner per register.** Two parts holding the same octave at full level is a clash, not width. Put one at the octave below and let the upper answer a third or a fifth away. Unison doubling is reserved for the climax.
2. **Separate by velocity, then by pan, then by octave.** A clash that is only level is fixed by level; a clash that is also in the same seat is fixed by moving one part a third or a fifth, not by EQ.
3. **Write the crescendo as velocities.** A constant velocity is a constant sample: that is the flat, "cheap" sound whatever the backend. Every phrase wants a written arc (8-15 velocity points across its length), and every climax wants the loud layer reached.
4. **Vary every repeat.** A copied bar is the second giveaway. Develop the figure (sequence, inversion, register shift, articulation change) before you repeat it; list deliberate repeats in `copy_ok`.
5. **Leave one voice resting.** The lead rests while the pad carries, the pad thins while the lead sings. Continuous everything is mud, and mud reads as cheap.
6. **Breathe.** Rests between phrases let recorded tails go. Write the gap; do not duck it.

## Setup (once per project)

```bash
python scripts/sfz_libs.py get vsco2_ce --project <dir>
python scripts/sfz_libs.py engine --project <dir>
python scripts/sfz_libs.py check vsco2_ce
```

Name the part through its instrument, never by typing a patch path:

```json
{"sfz": {"library": "vsco2_ce", "instrument": "celli"}}
```

Each note's `art` picks its patch from that instrument's `articulations` menu in
`references/data/presets/sfzlib/vsco2_ce.json`. The preset carries the play options the library
needs (`auto_loop`, `min_release_s`, `sub_hp`). Copy them into the part only when a measurement
tells you the default is wrong for this piece.

## The instrument menu

Play inside the sampled range or the patch is silent. These are the recorded ranges, not the
ranges written for a live player.

| Instrument | Range (MIDI) | Articulations | Watch for |
|---|---|---|---|
| `violins` | 55-86 | sustain, sustain_soft, spiccato, staccato, pizz, tremolo | Section top is D6. Above it, use `solo_violin` or double with flute/piccolo. |
| `violas` | 48-86 | sustain, sustain_soft, spiccato, staccato, pizz, tremolo | Section register. Keep below the violins' top so the section reads. |
| `celli` | 36-77 | sustain, sustain_soft, spiccato, staccato, pizz, tremolo | The low-string voice. Carry the ostinato here. |
| `contrabass` | 24-60 | sustain, sustain_nv, sustain_soft, spiccato, staccato, pizz, tremolo | A solo bass, not a section. Double it or layer celli an octave up for weight. |
| `solo_violin` | 55-96 | sustain, sustain_soft, spiccato, staccato, pizz, tremolo | The exposed line. To C7. Use for solos, not for the section. |
| `harp` | 28-101 | pluck | Cross-staff arpeggios belong in the score, not in a reverb tail. |
| `horn` | 33-77 | sustain, staccato, marcato, muted, stopped | Eight velocity layers. The brassy top layer sounds only at velocity `>= 95`. A climax written at 80 never reaches it. |
| `trumpet` | 52-84 | sustain, sustain_vib, staccato, marcato, muted, harmon | Open and muted are separate recordings. Use the muted patch for a quiet answer. |
| `trombone` | 34-70 | sustain, sustain_vib, staccato, marcato | The bass voice of the brass. Its swell is the performer's; do not flatten it to reach a number. |
| `tuba` | 29-62 | sustain, staccato, marcato | The floor. Prefer it over doubling contrabass at the same pitch. |
| `piccolo` | 67-94 | sustain, staccato | High colour and climax lift. |
| `flute` | 60-96 | sustain, sustain_nv, expressive, staccato | `expressive` is the phrase voice; `sustain_nv` is for a line under strings. |
| `oboe` | 58-89 | sustain, sustain_nv, staccato | Keep the line exposed. It carries under the strings better than it carries over them. |
| `clarinet` | 50-90 | sustain, staccato | Middle colour. |
| `bassoon` | 34-75 | sustain, sustain_vib, staccato | Low woodwind floor. |
| `timpani` | 36-60 | hit, roll | `roll` is the crescendo swell. Build hits from the engine's hit shape, not from a long note. |
| `glockenspiel` / `marimba` / `tubular_bells` | see preset | hit | High colour and impact shine. |
| `orch_perc` | 32-104 | hit | GM-style kit map. Bass drum 35/36, snare 38, crash 49. `sub_hp` is off here by design. |
| `piano` | 24-103 | sustain, sustain_soft | An upright, not a concert grand. Say so in the report. |
| `organ` | 36-96 | sustain, sustain_soft | One velocity layer each. Velocity changes level only. |
| `organ_pedal` | 36-66 | sustain, sustain_soft | Default is the quiet stop. The loud stop carries the organ's wind noise as a floor and belongs only under a short, loud swell. |

## Write dynamics as velocity

VSCO is a velocity-layer library. Velocity selects a recorded dynamic, it does not turn a gain knob.

1. Write the arc in the score. A constant velocity is a constant recorded sample, which is the
   organ-like sustain. The crescendo has to exist as higher velocities, not as a controller alone.
2. Write climaxes at top velocity. Horn at `>= 95` or the brassy layer never sounds. Sections at
   100-127 or the loud layer is a rumour.
3. Write quiet passages low and intended low. Do not write 64 and ask gain staging to make it `pp`;
   that leaves the middle layer playing and puts more room under it.
4. Use `sus_soft` / `Quiet` patches for a softer colour at the same velocity. They are different
   recordings, not a lower gain.

When a line must reach a layer its written velocity cannot reach, use the remap in the part's
`play` block rather than a second gain stage:

```json
"play": {"vel_curve": [[0, 0], [96, 127], [127, 127]]}
```

or `"vel_curve": {"gamma": 1.6}` for a smooth lift. `"vel_curve": false` keeps the written value
unchanged. Never borrow a `gain_db` from an SF2 version of the same cue: the banks are recorded at
different levels, and the copy is the fault named E21.

## Write the articulation

A note and its articulation are one recording. Changing the patch changes the sound, not the envelope.

| You want | Mark each note | Why |
|---|---|---|
| held tone | `sustain` | the sustained recording |
| softer held tone | `sustain_soft` | the quiet recording, same pitch |
| detached note | `staccato` | the sample is spiccato on this library; do not expect a true staccato |
| pizzicato | `pizz` | the pizzicato recording |
| tremolo | `tremolo` | the tremolo recording |
| muted brass | `muted` | the straight-mute recording |
| single hit | `hit` | the hit recording on percussion |
| roll / swell | `roll` | the timpani roll recording |

One sustain patch across a whole phrase is the strongest sample tell there is. Mark the notes, do not
give the articulation its own track unless the part truly needs a second `trim_db`.

### Legato

Mark only contiguous conjunct runs as `"art": "legato"`. Two or more in a row become one bow stroke:
a short overlap, a softened velocity and a small pitch glide on the continuation. The first note of
the phrase keeps its real bow bite. Keep staccato, marcato, pizzicato, tremolo and harmonics out of
the run. State in the report that the join is a glide, not a recorded transition: this library has
no transition sample and the engine does not invent one.

VSCO has no `trigger=first`/`legato` regions, so the slur join above stays the way to phrase it: the
engine's `legato_overlap_s` join and the softened attack are the transition. SSO's Legato patches are
the ones that pick their own transitions (PR A5).

### Long notes

Nothing is looped in the recordings. A note longer than its recording needs `auto_loop`; the preset
already sets it. A note far longer than the recording still needs a phrase break in the score. If a
held tone dies or repeats audibly, shorten the note or give it a breath rather than stretching it.

### Pedal

VSCO has no sustain-pedal sample. `play.pedal` in the preset's play block holds releases across
the phrase until the gap, where it lifts. Set it on a piano or harp line that is written legato; do
not set it on a staccato line.

### Pitch

A per-note cent offset is written as `c`. The bend is a pitch shift on the patch; it is not a
microtonal performance. Use it for a scoop or a deliberate colour, not to carry a phrase.

## Make a chamber library read as an orchestra

VSCO is chamber-sized. Weight is made by writing, not by room.

1. **Double at the octave.** Contrabass with celli an octave up. Violins with flute or solo violin
   on the top line. Tuba under trombone. The doubling is the section.
2. **Write the loud layer.** This is the doubling rule and the dynamics rule at once: the top
   velocity layer on the doubled notes, or the weight never arrives.
3. **Give the floor one owner.** Bass, tuba and pedal organ do not share the same octave at the
   same time. One low-end owner per bar.
4. **Use the space the sample already has.** The project `space` is an arrangement decision; a wet
   library needs less of it, not none. Keep `reverb` small on a VSCO part and let the recorded room
   do the work. Check the part's profile in the log (`[mix] project mode ... recorded_wet`).
5. **Seat the parts.** Give every part a distinct azimuth and distance. Follow the seating template
   in `references/data/mix_defaults.json` (`hollywood_seating`) when the piece asks for a wide
   ensemble; the image is the tree, the close parts are the spots.
6. **Leave rests between phrases.** A recorded tail needs somewhere to go. A continuous line with no
   gap is not ducked and does not breathe.

Close intervals below the middle register are an arrangement fault, not a room fault. Voice the
low strings in open position before changing a preset.

## Mixing a VSCO part

| Tool | What it does here | What not to do |
|---|---|---|
| `trim_db` | Set by measurement from active-frame RMS on the same notes, per part | Never copy it from the SF2 twin or from another library |
| `reverb` / `space` | Small send. The room is in the sample; the engine scales the send by `1 - input_dryness` | Do not add a hall per part. One room for the piece |
| `spatial` | azimuth and distance per part. The recorded stereo pair is kept as a pair | Do not collapse the part to mono or force a narrow width |
| family laws | Skipped on `recorded_wet`. The library already performs velocity brightness and attack | Do not re-add a velocity law or a synthetic bow-noise layer |
| tail gate | Runs on wet parts only, before loudness. It closes the recorded tail between phrases | Do not test it with a DC signal; it never crosses zero and the test proves nothing |
| `sub_hp` | One octave under the fundamental, on pitched voices only. It takes the recording's low floor out from under the note | Do not use a master high-pass instead. It cuts the real bass |

Judge a VSCO stem with `naturalness_check.py` and the `modulation_flutter` gate row. Report what
was measured; nothing was heard unless `listen.py` ran, and `listen.py` is measurement only.

## Genre shapes that use this library well

| Shape | Writes |
|---|---|
| Cinematic trailer | Contrabass + tuba floor, celli ostinato, horn at top velocity on the swell, timpani roll to the hit, rests between hits |
| Emotional lift | Violins sustain, celli pulse, solo violin on the top line, oboe answer in the violins' rests, harp arpeggio |
| Game loop | Four-bar ostinato with a variation on the fourth bar. The fourth bar is not a copy of the first |
| Chamber | Section sustains, solo violin for the line, one woodwind at a time, upright piano. Do not double everything |
| World / odd meter | Drum kit and low woodwinds in the meter the piece chose. Orchestral parts answer, they do not lead the groove |
| Film / TV cue | Dialogue-safe level, the lead clear in the middle band, stems per section. The upright piano is a colour, not a grand |

Pick the idiom from `references/data/presets/idioms/` and vary it on every repeat. A copied bar is a
defect unless the brief names it in `copy_ok`.

## What this library cannot do

| Missing | Say it, then choose |
|---|---|
| Choir | VSCO has no choir. A sung part is a modelled `synth:` vocal or another library from the catalogue |
| True legato-transition samples | Write `legato` runs. The join is a glide. For recorded transitions, choose a library that has them |
| Multiple microphone positions | The recording is one position with its room in it. Weight and closeness come from writing and seating, not from a spot microphone that was never recorded |
| Release samples | The preset's `min_release_s` shapes the release. Do not describe a release sample |
| A concert grand | The keyboard is the upright in the preset. State it in the report |

When a part needs one of these, say so in the report, double at the octave with the loud layer
written, or choose a different library through `library_fetch.py` / `library_ingest.py` and record
the choice in the direction sheet. EQ is not a substitute for a missing band.

## Before delivery

1. `preflight_lint.py` the score against the project. No inline EQ in the score; EQ and placement live in presets.
2. Render with `pipeline.py --max-attempts 5`. A failing gate row is a fact: measure it with `rca.py`
   before editing anything, and ask the user before relaxing a row that matters to the piece.
3. Check the part profiles in the render log: every VSCO part reads `recorded_wet`.
4. Run the arc, expression and director's reviews in STATUS.md. A green gate is not the review.

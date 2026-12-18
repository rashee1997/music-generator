---
title: Making a SoundFont sound natural (velocity, layering, space)
summary: The levers that take a General MIDI SoundFont part from a sample player toward an orchestral sound, and the limits that stay.
tags: [soundfont, sf2, sf3, velocity, orchestra, realism, layering, articulation, cinematic]
load_when:
  - a brief asks for an orchestral, cinematic or acoustic sound played by the SoundFont
  - a SoundFont part sounds flat, the same loud and soft, or like a sample player
---

# Making a SoundFont sound natural

Facts, with their status: `knowledgebase/sound-design/soundfont-velocity-and-realism.md`. A free General MIDI SoundFont
has one sample per key and cannot sound like a commercial multisampled library. These levers close part of the gap; say
what remains in the report.

## 1. Where the realism is lost

| Loss | Why | Lever |
|---|---|---|
| A soft note is the same colour as a hard one | the engine maps velocity to gain only; the SF2 velocity-to-cutoff modulator is not applied | `velocity_timbre` (section 2) |
| The front of a note is soft | one sample, no attack layer | `enhance_sf2_dynamics` (always on), `onset_fade_ms` only to remove a click |
| A held note is a flat loop | no per-note evolution | a written dynamics arc, and for sustained parts `per_note_channels` with an `expression` shape and vibrato from the preset |
| Every note of a line is as if one player | no per-part variation | one track per part (a section is several tracks, each with its own humanise and its own `lean`) |
| A repeated note is the same recording twice | the format has no round-robin generator | a bank built with variant banks, and `round_robin` in `presets/performance/` (`performance-features.md`) |
| A released note stops dead | the format has no note-off trigger | a key-off set in its own bank, and `release` in `presets/performance/` (`performance-features.md`) |
| A slurred pair re-attacks | the format has no legato trigger | interval transitions in their own bank, and `legato` in `presets/performance/` (`performance-features.md`) |
| It is dry | a sample is recorded close | one shared room for every part with the send per role in the mix preset, or a bank with several microphone sets (`mics`) |

## 2. Velocity as brightness: `velocity_timbre`

An instrument preset (or a track) can declare:

```json
"velocity_timbre": {"points": [[25, 1800], [60, 3200], [100, 6500], [127, 9500]], "bands": 4}
```

The notes are played in `bands` groups by written velocity (equal counts), each group is low-passed at the cutoff
`points` give for its mean velocity (log-frequency interpolation), and the groups are summed. A soft note is warmer, a
hard one open. Rules:

- `points` are `[velocity, low-pass Hz]` pairs in rising velocity order; every number carries a source or "starting
  value" in the preset's `sources` (the knowledge-base file lists starting figures).
- It is for a plain SoundFont track. An SFZ track has real velocity layers and a clone, effect, environment or voice has
  none to emulate: asking for it there is an error.
- Write the velocities: a part whose notes are all at one velocity is one band, and nothing changes. A phrase that swells
  needs written velocities that rise and fall; the engine cannot invent them.
- A note's neighbours in another band are invisible to the humanizer, so a slur across two bands does not overlap. Keep
  a legato line within a narrow velocity range, or give it its own track.
- It cannot add a real second layer: the attack and the harmonic series stay those of the one sample. Say so.
- To read like an SFZ library's layers, give the block fixed zones and a velocity-to-attack ramp:
  `"velocity_timbre": {"points": [[25, 1800], [60, 3400], [100, 6500], [127, 9500]], "zones": 12, "attack_ms": [[25, 28], [127, 4]]}`.
  `zones` (2-16) replaces the equal-count `bands`: a note's layer depends on its own velocity only. `attack_ms` is the onset ramp of each
  zone (a soft note begins more slowly). Neither adds a real second sample; the numbers are starting values (`knowledgebase/sound-design/soundfont-velocity-and-realism.md`, section 5).

## 2c. The family laws: `velocity_brightness` and `velocity_attack` (on by default for a declared family)

`velocity_timbre` and `timbre_dynamics` are opt-in blocks. The family laws need no block: a preset that declares a `family`
(`references/data/presets/families/families.json`) gets, per note and from the score's written velocities,

- `velocity_brightness`: each note's cutoff is the h-th harmonic of its own fundamental, `fc = clip(f0 * h(v), fc_min, fc_max)` with
  `h(v) = h_lo * (h_hi / h_lo) ** (v ** gamma)`, after a velocity-driven saturator (`drive_k`) that gives a hard note the overtones a
  one-layer sample lacks; the level is restored so the dynamics are kept, and `jitter_oct` makes two takes of a note differ;
- `velocity_attack`: a soft note rises over `ms_soft`, a hard one over `ms_hard` (`dsp.soften_onsets`, one length per onset).

A preset or a track overrides a field with a block of the same name, or switches the law off with `null`. A part that declares the older
`velocity_timbre` block keeps that one and the family law stays out, so they never stack. Check it with
`python scripts/realism_report.py` (`velocity_response`, floor 0.30: on a random-velocity line it moved cello -0.12 to 0.77, violin
0.03 to 0.48, flute 0.08 to 0.75, horn -0.16 to 0.41, piano 0.17 to 0.35). Equations, sources and what stays open (legato transitions,
real round robins, ensemble spread, pitch-dependent attack): `knowledgebase/sound-design/sample-realism-equations.md`.

## 2d. Strike response per note: pitch droop and CC74 (`strike_response`)

A per-note part (microtones, glides, sustained patches, or `per_note_channels: true`) also gets, from each note's written velocity (data:
`references/data/presets/strike/strike_response.json`, code `scripts/sounddesign/strike_response.py`):

- **Pitch droop.** For a struck or plucked role (`pluck`, `arp`, `ostinato`, `melody`, `lead`, `bass`, or `expression` `pluck` / `mallet`; never a bowed or
  breath-driven note) above velocity 0.55 the note starts up to `cents` (6.5) sharp and settles with a 45 ms constant:
  `droop = cents * ((v - 0.55) / 0.45)^2 * exp(-(t - t_on) / 0.045)`. `pitch_droop_cents` on a track or preset overrides the size; `0.0` switches it off.
- **CC74.** The brightness controller is sent at `floor + span * v^exp` (38 + 89 v^0.85) at the note-on, held until the note's level peaks, then eased
  down by `decay` as the level falls, on the 6 ms grid and only when the integer changes.

**Measured limit: TinySoundFont ignores CC74** (centroid 2215.93 Hz at CC74 10 and 2215.92 Hz at 127, peak sample difference 3e-5), so on the default GM path the
per-note brightness is the family's `velocity_brightness` law (section 2c), and CC74 only reaches a patch that maps it (an SFZ with `cutoff_cc74`). Switch it off with
`"strike_response": {"cutoff_cc74": false}` on a track. The droop is real on both paths (pitch bend). Do not claim a brighter GM note from CC74.

## 2b. A continuous loudness-timbre coupling: `timbre_dynamics`

`velocity_timbre` splits written velocities into bands. A part whose written velocities already move can instead
ask for a continuous coupling: the rendered level of the stem controls a nonlinear residue and a high shelf, so a
swell gets brighter as it rises and a quiet passage keeps its body.

```json
"timbre_dynamics": {"drive": 0.5, "tilt_db": 2.0, "tilt_hz": 2800, "band_hz": [140, 7000],
                    "amount": 0.6, "smooth_s": 0.35}
```

It is level-compensated: colour, not pattern level. The sub is excluded from the nonlinear band so the low end
stays clean. A stem with no dynamic range is returned unchanged. Do not put it on `sfx:`, `env:` or `clone:` tracks.
Facts: `knowledgebase/sound-design/theatrical-realism.md` section 1. It cannot add the missing fortissimo sample;
say so in the report.

For layered SFZ and hybrid swells, enable `phase_align` so `sfz_py` and Rust `phase_align_blend_f32` align note
onsets and periodic cycles with correlation-aware crossfades (checked by `swell.phasing`). Procedural `synth:`
instruments drive harmonic tilt continuously from the expression curve (`expression_bloom`) with zero phasing.

## 3. Layering and articulation

- A sustained part gets a short attack under it: `timpani` or `pizzicato` under `strings`, a staccato `horn` under a
  pad, a `harp` or `piano` arpeggio under a held chord. The attack is a separate track with its own preset.
- Use the articulation the music means: `pizzicato` for plucked, `tremolo_strings` for tension that builds,
  `string_ensemble` for a legato body. One sustain patch for a whole part is the sample-player tell.
- Choose the SoundFont by instrument, not by size: MuseScore General (MIT) is a general-MIDI bank, GeneralUser GS is
  the engine's default. A better orchestral source is an SFZ library (`AGENTS.md` section 5).

## 4. Dynamics: velocity versus the controller

Velocity decides how a note begins; the CC11 (expression) curve decides how it evolves. The engine writes the score's
`dynamics` as CC11, so a crescendo exists in the score's `dynamics` and in written velocities, not in the mix. A held
note that must swell needs `per_note_channels` and an `expression` shape (`bow` or `breath`).

## 4b. Write what an orchestra could play

A SoundFont plays any note, so a line no player could play still renders and reads as a mock-up. Run
`python scripts/orch_rows.py <score> --project <dir>` before a render (stage 2 runs it too): it flags a note outside the
instrument's range (`orch.range`), parallel fifths between two lines (`orch.voice_leading`), more simultaneous notes,
a faster repeated-note run or a longer breathless phrase than a player or section has (`orch.playable`), and a gap between
notes marked legato (`orch.legato`). A section is a track named for one (`strings`, `horns`) or an `ensemble` block;
mark a deliberate extreme with `"extended_range": true`. Rows and limits: `quality-gate-rows.md` section 7; facts and their
status: `knowledgebase/genre-and-feel/orchestral-writing.md`.

## 4c. Performance features the format has no generator for

Round robin, key-off samples, legato transitions and microphone sets are declared in the piece's
`<project>/presets/performance/performance.json`, laid out in the bank by `soundbank_build.py`, and reported by `soundbank_audit.py`
(`rr_count`, `release_ok`, `legato_ok`, `mic_count`). `references/instruments-and-vocals/performance-features.md` has the
declaration, the grid the builder writes, what the renderer sends and what a bank with no such samples does (nothing).

## 5. Report

Say which SoundFont played, which parts used `velocity_timbre` and with what points, which attacks were layered, and
that nothing was auditioned unless `listen.py` ran.

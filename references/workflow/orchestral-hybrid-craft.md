---
title: Orchestral hybrid craft
summary: How to choose, per part, between a SoundFont, an SFZ library (SSO) and a model, build the hybrid, write each instrument to its notes, and direct Hollywood-level dynamics.
tags: [hybrid, sso, sfz, sf2, sfizz, orchestra, dynamics, hollywood, cinematic, instrument-notes, recipes, palette]
load_when:
  - an orchestral, cinematic, trailer or action brief
  - a part could be played by an SFZ library, a SoundFont or a model and the choice is open
  - a hybrid instrument is being written or scaffolded
  - the dynamics of a cue need a plan
---

# Orchestral hybrid craft

The engine can play a part from three sources. Choosing between them, and layering them where one is not enough, is a musical decision.
This page is the order of that decision. The data is `references/data/presets/orchestra/instrument_notes.json`; the tool is `scripts/instrument_notes.py`.

## 1. The three sources and what each is for

| Source | What it gives | What it lacks | Where it sits in the skill |
|---|---|---|---|
| `sf2`: a General MIDI program through the SoundFont | sustain that never runs out, a pitch on every key, weight and low end, a program for every instrument | a recorded attack and bow, velocity layers (one layer per key), air above the sample's band | the **default** source and the safe fallback |
| `sfz`: a recorded library (Sonatina Symphonic Orchestra, SSO) played by `sfizz_render` | the recorded bow, breath or strike; real velocity layers; legato and staccato patches; a room already in the sample | low-end weight in some patches, a thin top above 8 kHz, **no choir and no piano in the parts `sfz_libs.py get sso` installs** (newer upstream releases list a chorus and a piano: audit what is installed with `sfz_libs.py find sso choir` before relying on either), looped sustains | the **secondary** source: a layer of a hybrid, or a part the user asked for |
| `model`: a physical model (`synth:<id>`, a layer) | a sub, a wail, a membrane, a bowed noise that neither bank has; microphone positions as acoustics | recorded realism | a layer where the physics earns it, never a stand-in for a section |

SFZ is secondary on purpose: a bare SFZ part needs the user's request (`instrumentation.sfz_requested: true`) or a written reason, and the palette
report flags it otherwise. The pairing is where it earns its place.

## 2. Choose per part (the question to ask)

1. **Does the part's attack or bow need to be heard?** (strings spiccato, brass marcato, a flute staccato, a harp pluck, a timpani strike) -> put an SSO layer on top
   at about -2 dB and the SoundFont layer 9 to 14 dB under it for sustain and weight.
2. **Does the part need weight or a band the recording lacks?** (the bottom of the basses, trombones in the 80 to 200 Hz range, a choir, a piano) -> the SoundFont layer carries it; the
   SSO layer is the colour. If SSO has no such instrument, the part is `sf2` + `model`, and the preset says why.
3. **Does it need something neither bank can make?** (a sub drop under a timpani, a theremin wail over a choir, a glassy air over a flute) -> add a `model` layer, mark an invented
   instrument INVENTED, cite the physics and call its numbers starting values.
4. **Is it a bed that nobody will pick out?** A single `sf2` layer is enough. Two instruments played well beat six played to fill a quota.

Scaffold what you chose, then edit it: `python scripts/instrument_notes.py scaffold-hybrid <instrument>/<recipe> --project <dir>`
(or `setup_project.py --new-project <dir> --hybrid <instrument>/<recipe>`). Write each part's `why` and two instruments you rejected in the sheet's
`instrumentation.parts[]`. A recipe copied without a reason of your own is the inherited palette again.

## 3. Every instrument has a page

`python scripts/instrument_notes.py show <instrument>` prints, for one instrument: the register where it speaks (sweet range and limits), the musical notes
(what to write), the Hollywood idiom (job, dynamics, articulation, phrasing, what it does in a chase and at the end), the SSO patches and the GM program that play it,
what SSO gives against what the SF2 gives, the mix note, and its hybrid recipes with `use_when` and `avoid_when`.
`list` shows every instrument; `suggest "<the brief>"` ranks recipes whose tags the brief hits; `check` validates every recipe as a real hybrid.
A project may add or override an instrument in `<project>/presets/orchestra/instrument_notes.json`.

Read the page of every part before its first note. The notes are craft starting values, not measurements; the choice and the reason are yours.

## 4. Hollywood-level dynamics

`python scripts/instrument_notes.py dynamics` prints the ladder (ppp 20-30 to fff 120-127) and the arc shapes. The ideas that make a cue feel large:

- **Terraced crescendo.** Add instruments in steps (strings, then horns, then trombones, then timpani). The ear counts voices as loudness.
- **Pressure by density.** Stay at mf and add notes per beat (sixteenths for eighths, a second voice doubling the first) before adding dB.
- **Breath before the hit.** The bar before an impact thins to one held note or nothing; the hit then needs fewer dB to land.
- **Stop-time slam and the eye.** Everything stops inside maximum pressure; a deliberate lull or a bar of silence makes the next climax a change, not a louder copy.
- **A loud stretch that is long.** The knowledge-base finding: a cue whose loudest stretch is a few seconds long has pressure only in those seconds.
  Plan the loud sections to carry a third or more of the piece.
- **Use the whole velocity range.** SSO "Notation" patches switch layers with velocity; a note at 40 and one at 110 are different recordings. A written velocity that
  never moves is an arranging fault; draw it to the phrase (rise to the beat that matters, fall away after it).
- **CC11 and CC1 on the SSO layer.** With `sfizz_render` a dynamics curve is a controller stream; with libsfizz it is a level curve; CC74 does nothing on the SoundFont (lesson E06).

Write the dynamic line of the cue (section by section, in words) in `STATUS.md` and in the sheet's `expression.cues`, then draw velocities and the score's `dynamics` to it.

## 4b. Balance the layers by measurement, not by the recipe

The sources do not play at the same level. Measured here (`knowledgebase/sound-design/hybrid-sf2-sso-mixing.md`): the SoundFont layer is a median
6 dB hotter than the SSO layer at the same velocity (range -4 to +19 dB), and the SSO layer changes level twice as fast with velocity (15 dB
against 8 from velocity 45 to 110). A written "SSO -2, SoundFont -10" is therefore not an 8 dB gap. Before the first render:

```
python scripts/hybrid_balance.py <hybrid> --project <dir> [--score <score>] [--velocities 45,110] [--apply]
```

It renders each layer alone through the engine the piece renders with and prints raw level, the slope across velocities, the written gain, the
effective level and a suggested gain that makes the measured gap equal the written one; `--apply` writes it into the project's own hybrid preset.
Everything the measurement uses is the `hybrid_balance` section of the mix defaults (`references/data/mix_defaults.json`); the piece overrides it in its
own mix preset (probe velocities near the ones the part really plays, a tolerance, which layer is the anchor). The tool says `plays nothing at MIDI [..]`
where an SSO patch has no sample, and warns when the layers' slopes differ by more than `slope_spread_warn_db` (the balance then holds at one dynamic only: narrow
it with a `velocity_scale` on the steeper layer, or keep the loud and quiet bars where the balance was set). It measures single notes, not a mix; the
ear and `listen.py` decide.

## 5. What the engine does for you, and what it does not

- **The back-end** is `sfizz_render` unless you force another; the render prints a `[sfz]` line when it fell through. Report which back-end played each part.
- **The room.** A hybrid whose SFZ layers carry at least half the gain is `recorded_wet`: it keeps the recording's room and sends less to the project space. A lighter one is `sf2_dry`.
  Say which profile each part got.
- **The cache** keys on the library, patch, the back-end and the hybrid's layers: change a layer and only that stem re-renders.
- **A missing library** plays each layer's General MIDI `fallback` and warns; a published piece should say so.
- The engine does **not** make a hybrid sound good: it does not choose the pairing, the dynamic line or the writing. Those are the composer's.

## 6. Checks

`python scripts/instrument_notes.py check`, `python scripts/hybrid_balance.py <hybrid> --project <dir>` (every layer `balanced`), `python scripts/presets.py validate --project <dir>`, `python scripts/palette.py <score> --project <dir>` (the report names bare SFZ parts, the
custom share and the hybrid combos), and the `[sfz]` / `[mix] project mode` lines of the render.

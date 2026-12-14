---
title: Notation and expressive MIDI export
summary: Handing a certified piece to a person - MusicXML parts with real measures, and MIDI that carries the tuning and dynamics the render used.
tags: [notation, musicxml, midi, export, handoff, daw]
load_when:
  - a person has to play, engrave, edit or re-orchestrate the piece
  - the delivery asks for sheet music, MIDI or a DAW session
  - microtonal or gliding notes must survive export
---

# Notation and expressive MIDI export

A certified WAV is not a handoff. A composer needs notation, a player needs a part, and a DAW needs the performance
data. A MIDI file that carried only pitch, velocity, start and end was enough to re-play the notes and not enough to
edit them: no bar lines the score agrees with, no sections, no dynamics. What the pipeline writes now is the handoff.

## MusicXML (`scripts/notation_export.py`)

```bash
python scripts/notation_export.py scores/theme_score.json --musicxml out/theme.musicxml --midi out/theme.mid
```

- One part per pitched track; percussion, environment and SFX tracks are skipped (unpitched notation needs a drum map).
- Measures come from `meter.bar_map`, so a changed time signature is notated where it changes.
- Key signature from the key and mode (relative major's place on the circle of fifths), time signature, clef chosen by
  average register, tempo marking.
- Rests fill silence, dotted values are written as dotted, and a note across a barline is split with ties.
- Output is partwise MusicXML 4.0, which MuseScore, Dorico, Sibelius, Finale and Logic all import.

A track is written monophonically: two simultaneous notes in one track become one line. Split a chordal part into
parts before exporting if the voicing must survive.

## Expressive MIDI

`write_midi(score, path, expressive=True, split_dir=None)` writes one SMF **type 1**: one named track per pitched or
drum track, on the preset's General MIDI program, so a DAW opens the arrangement rather than a single baked line.
Environment and SFX tracks have no pitch and are skipped.

- notes with velocities (a 0..1 velocity is scaled to 127; a 0..127 velocity is used as is);
- a time signature per entry of `meter.plan_for(score)` — a `meter_plan` or the score's one `ts` — so a 6/8 piece is
  not imported as 4/4 and every bar line lands where the score says (this is the one thing a DAW cannot fix later);
- the key signature, from the key and mode;
- the score's `tempo_points` as `set_tempo` events at their beats. The notes are written on the beat grid (a beat is
  `60/bpm` seconds at the nominal tempo, so one beat is exactly 960 ticks) and the tempo map is added afterwards, so a
  ritardando changes playback while no bar line moves;
- one marker per `plan.sections` entry, named, at its `start_bar`, and one per `hits_at` beat, so the form is on the
  timeline;
- CC11 from the score's `dynamics` curve at each note onset;
- pitch bends for a note's `c` cents (microtonal tuning) and for a `gl` glide, returning to centre.

`split_dir` (the pipeline passes `midi/stems/`) writes one file per part beside the full one, each with the same
tempo map, meter plan, key and markers, named `<score>__<track>.mid`. That is the per-part handoff: a player takes one
line, and it still lines up on its own.

What MIDI still cannot carry is the renderer's per-note vibrato and articulation synthesis; those are controller
streams the engine generates, not score data. Say so when delivering the file.

## MPE (per-note expression)

`python scripts/notation_export.py score.json --midi out/score_mpe.mid --mpe` writes MIDI
Polyphonic Expression: one channel per note, so one note bends while another stays
flat. A note carries its curves as `mpe` (`bend` in cents, `pressure`, `timbre`, each a
list of `[beat_offset, value]`). Bend range is 48 semitones (the MPE spec default) on the
master channel. The mixer's MIDI import reads such a take back as one part with its
curves. An `sfz:` track cannot play per-note bends and `mpe.problems` says so. The
default export is unchanged; `--mpe` is opt-in. Details: `references/workflow/midi-mpe.md`.

## What the file does not carry

- The renderer's per-note vibrato, articulation and attack shaping: those are controller streams the engine
  generates, not score data.
- A modelled instrument's microphone array, a bank's round robin or key-off: the performance layer lives in the part's
  engine and its preset, not in the score (see `AGENTS.md` on performance features).
- Mix: EQ, space sends and level live in the presets; the MIDI is pre-mix by design.

## When to export

After certification, alongside the master and the stems. The exports read the score, not the audio, so they can be
produced before or after a render and cannot change its verdict. They are deliverables, not inputs. The pipeline
writes `midi/<title>_score.mid` and `midi/stems/<title>_score__<track>.mid` at stage 7.

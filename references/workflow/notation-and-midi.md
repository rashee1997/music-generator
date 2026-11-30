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
data. `compose.export_midi` wrote pitch, velocity, start and end: enough to re-play the notes, not enough to re-play
the performance, and no notation at all.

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

`write_midi(score, path, expressive=True)` writes:

- notes with velocities (a 0..1 velocity is scaled to 127; a 0..127 velocity is used as is);
- the score's `tempo_points` as tempo events, so a ritardando lands where it sounds;
- CC11 from the score's `dynamics` curve at each note onset;
- pitch bends for a note's `c` cents (microtonal tuning) and for a `gl` glide, returning to centre.

What MIDI still cannot carry is the renderer's per-note vibrato and articulation synthesis; those are controller
streams the engine generates, not score data. Say so when delivering the file.

## When to export

After certification, alongside the master and the stems. The exports read the score, not the audio, so they can be
produced before or after a render and cannot change its verdict. They are deliverables, not inputs.

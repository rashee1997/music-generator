---
title: MPE (MIDI Polyphonic Expression)
summary: Per-note pitch bend, pressure and timbre curves on score notes, MPE MIDI export and import with scripts/mpe.py, and its limits.
tags: [mpe, midi, pitch bend, per-note, pressure, timbre, expression, export]
load_when:
  - a note needs its own pitch bend, pressure or timbre curve
  - exporting or importing MPE MIDI
  - a part must bend one note while another stays flat
---

# MPE (MIDI Polyphonic Expression)

Each note has its own channel. So one note bends while another stays flat.

## Data

A score note may carry:

```json
{"t": 0, "d": 2, "p": 60, "mpe": {"bend": [[0, 0], [1, 200]], "pressure": [[0, 0.5]], "timbre": [[0, 0.5]]}}
```

Times are beat offsets from the note start. Bend is in cents. Pressure and
timbre are 0-1. A note with no `mpe` has no curves. Old scores load.

## Files

`scripts/mpe.py` writes and reads MPE with mido. Master channel 0 carries
setup. Bend range is 48 semitones, the MPE spec default. Note channels are
1-15 and are reused after note-off.

```bash
python scripts/notation_export.py score.json --midi out/score_mpe.mid --mpe
```

`mpe.read_mpe(path)` reads a file back into notes with curves.
`mpe.problems(score)` names tracks MPE cannot play.

## Limits

- SFZ tracks cannot play per-note bends. `mpe.problems` says so. Do not fake it.
- The default MIDI export is unchanged. Use `--mpe` to ask for MPE.
- Renderers that read per-note curves: the synth and vocal engines read
  note `c`/`gl` today; MPE curves are the export/import path in this build.

## Sources

- Avid, Pro Tools 2026.11: MPE support, per-note pitch/timbre/pressure,
  per-note lanes. https://kb.avid.com/pkb/articles/en_US/Knowledge/Pro-Tools-2026-11-Release-Notes
- MIDI-CI Profile for MIDI Polyphonic Expression v2.0.3: per-note pitch
  bend, channel pressure, CC74, bend range default 48. https://amei-music.github.io/midi2.0-docs/amei-pdf/M2-120-UM_v2-0-3_MIDI_Polyphonic_Expression_Profile.pdf

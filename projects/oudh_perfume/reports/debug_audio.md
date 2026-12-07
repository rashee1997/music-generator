# Debug autopsy - oudh_perfume

20261206T022515  ·  level FAIL  ·  plan nothing to move
sources: score=/workspace/chats/9a0e452336cd8eacf4456fb3/projects/oudh_perfume/scores/oudh_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=6 processed stems from .cache/mix, master=out/_draft_oudh_perfume.wav, verdict=2026-12-06T02:21:54Z

## In question (1)
- **dropout**: 25.000000000000355 ms against 20.0 -> FAILS by 0.25 tolerance units
  - longest hole 25 ms (limit 20-1000 ms), floor -66.7 dBFS; 1 hole(s)
  - transient attributed to oudh_choir 94%, oud 6%, ney 0%

## Domains
ran: master
not run (nothing in question): stems (8 rows)
advisory, never binding: 8 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  dropout::-: -0.25    -0.25
  clicks::-: +0.00    +0.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'dropout has 1 event(s) at 5.270s; the transient is oudh_choir 94%, oud 6%, ney 0%'


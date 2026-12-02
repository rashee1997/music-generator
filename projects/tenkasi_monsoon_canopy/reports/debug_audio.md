# Debug autopsy - tenkasi_monsoon_canopy

20261202T111352  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/tenkasi_monsoon_canopy/scores/tenkasi_monsoon_canopy_score.json, gate_data=['attempts.json', 'emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_tenkasi_monsoon_canopy.wav, verdict=2026-12-02T09:56:41Z

## In question (1)
- **dropout**: 99.99999999999432 ms against 20.0 -> FAILS by 4.00 tolerance units
  - longest hole 100 ms (limit 20-1000 ms), floor -82.8 dBFS; 2 hole(s)
  - transient attributed to bowl 51%, monsoon 31%, tanpura 18%

## Domains
ran: master
not run (nothing in question): stems (16 rows)
advisory, never binding: 16 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  dropout::-: -4.00    -4.00
  clicks::-: +0.00    +0.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'dropout has 2 event(s) at 89.025s, 89.360s; the transient is bowl 51%, monsoon 31%, tanpura 18%'


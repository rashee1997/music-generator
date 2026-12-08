# Debug autopsy - tornado_escape

20261208T181858  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=15 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T18:14:55Z

## In question (2)
- **dropout**: 700.0000000000028 ms against 20.0 -> FAILS by 34.00 tolerance units
  - longest hole 700 ms (limit 20-1000 ms), floor -72.2 dBFS; 6 hole(s)
  - transient attributed to lonely_reed 61%, bowed_silk 20%, floor_shaker 7%
- **tempo.audio**: 4.643836823600651 BPM against 2.88 -> FAILS by 1.76 tolerance units
  - measured 148.6 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 6.0x the median); beat tracker said 139.7; four-quarter drift 96.6 BPM reported, not decisive

## Domains
ran: master
not run (nothing in question): stems (18 rows)
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  dropout::-: -34.00    -34.00
  clicks::-: +0.00    +0.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.01    +0.01
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'dropout has 6 event(s) at 57.660s, 59.670s, 61.185s, 62.635s; the transient is lonely_reed 61%, bowed_silk 20%, floor_shaker 7%'
- 'tempo.audio: no domain module examines this row yet'


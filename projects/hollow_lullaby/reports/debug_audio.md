# Debug autopsy - hollow_lullaby

20261206T042655  ·  level FAIL  ·  plan no rows
sources: score=/home/user/music-generator/projects/hollow_lullaby/scores/hollow_lullaby_score.json, gate_data=['attempts.json', 'emotion.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_hollow_lullaby.wav, verdict=2026-12-06T04:17:58Z

## In question (1)
- **tempo.audio**: 140.33203125 BPM against 2.0 -> FAILS by 138.33 tolerance units
  - measured 215.3 BPM vs 75.0 (tolerance 2.0) from the onset-envelope autocorrelation (peak 14.2x the median); beat tracker said 103.4; four-quarter drift 41.5 BPM reported, not decisive

## Domains
ran: none
not run (nothing in question): stems (18 rows)
advisory, never binding: 18 row(s) - stem.dc, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'tempo.audio: no domain module examines this row yet'


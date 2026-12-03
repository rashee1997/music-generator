# Debug autopsy - world_dawn_90

20261203T093403  ·  level FAIL  ·  plan no rows
sources: score=/home/user/music-generator/projects/world_dawn_90/scores/world_dawn_score.json, gate_data=['emotion.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=18 processed stems from .cache/mix, master=out/_draft_world_dawn_90.wav, verdict=2026-12-03T09:27:54Z

## In question (1)
- **tempo.audio**: 64.03815298451929 BPM against 2.56 -> FAILS by 61.48 tolerance units
  - measured 64.0 BPM vs 128.0 (tolerance 2.6) from the onset-envelope autocorrelation (peak 4.2x the median); beat tracker said 129.2; four-quarter drift 0.4 BPM reported, not decisive

## Domains
ran: none
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'tempo.audio: no domain module examines this row yet'


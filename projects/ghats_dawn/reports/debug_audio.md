# Debug autopsy - ghats_dawn

20261203T080236  ·  level FAIL  ·  plan no rows
sources: score=/home/user/music-generator/projects/ghats_dawn/scores/ghats_dawn_score.json, gate_data=['emotion.json', 'level.json', 'rows.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=10 processed stems from .cache/mix, master=out/_draft_ghats_dawn.wav, verdict=unknown

## In question (1)
- **tempo.audio**: 32.06275917201452 BPM against 2.0 -> FAILS by 30.06 tolerance units
  - measured 63.9 BPM vs 96.0 (tolerance 2.0) from the onset-envelope autocorrelation (peak 4.7x the median); beat tracker said 94.0; four-quarter drift 0.2 BPM reported, not decisive

## Domains
ran: none
not run (nothing in question): stems (8 rows)
advisory, never binding: 9 row(s) - section.energy, stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'tempo.audio: no domain module examines this row yet'


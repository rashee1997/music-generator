# Debug autopsy - antigravity_vsco

20261209T112429  ·  level FAIL  ·  plan no rows
sources: score=/home/user/music-generator/projects/antigravity_vsco/scores/antigravity_score.json, gate_data=['emotion.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=23 processed stems from .cache/mix, master=out/_draft_antigravity_vsco.wav, verdict=2026-12-09T10:59:50Z

## In question (1)
- **tempo.audio**: 58.744051316109534 BPM against 2.0 -> FAILS by 56.74 tolerance units
  - measured 122.7 BPM vs 64.0 (tolerance 2.0) from the onset-envelope autocorrelation (peak 6.5x the median); beat tracker said 129.2; four-quarter drift 65.2 BPM reported, not decisive

## Domains
ran: none
not run (nothing in question): stems (22 rows)
advisory, never binding: 22 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'tempo.audio: no domain module examines this row yet'


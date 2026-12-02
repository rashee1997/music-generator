# Debug autopsy - antigravity_theme

20261130T204005  ·  level FAIL  ·  plan no rows
sources: score=D:\Vasima\.agents\skills\music-generator\projects\antigravity_theme\scores\antigravity_score.json, gate_data=['emotion.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out\_draft_antigravity_theme.wav, verdict=2026-11-30T14:28:36Z

## In question (1)
- **tempo.audio**: 64.47165743855095 BPM against 2.0 -> FAILS by 62.47 tolerance units
  - measured 128.5 BPM vs 64.0 (tolerance 2.0) from the onset-envelope autocorrelation (peak 6.0x the median); beat tracker said 63.8; four-quarter drift 16.4 BPM reported, not decisive

## Domains
ran: none
not run (nothing in question): stems (16 rows)
advisory, never binding: 16 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'tempo.audio: no domain module examines this row yet'


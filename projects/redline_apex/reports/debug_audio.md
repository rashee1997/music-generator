# Debug autopsy - redline_apex

20261204T210807  ·  level FAIL  ·  plan nothing to move
sources: score=/workspace/chats/f98a598139417a0de056e02f/projects/redline_apex/scores/redline_apex_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=10 processed stems from .cache/mix, master=out/_draft_redline_apex.wav, verdict=2026-12-04T20:56:11Z

## In question (2)
- **end.abrupt**: 3.3558011422961016 dB against 12.0 -> passes with 1.44 units of room
  - end level -30.5 dBFS (limit -45), decay over final 300 ms 3.4 dB (limit 12); abrupt
  - transient attributed to drive 89%, pulse 4%, hits 3%
- **tempo.audio**: 100.8162848134879 BPM against 3.36 -> FAILS by 97.46 tolerance units
  - measured 67.2 BPM vs 168.0 (tolerance 3.4) from the onset-envelope autocorrelation (peak 3.6x the median); beat tracker said 112.3; four-quarter drift 55.5 BPM reported, not decisive

## Domains
ran: master
not run (nothing in question): stems (20 rows)
advisory, never binding: 20 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: +0.00    +0.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10
  dropout::-: +1.00    +1.00
  end.abrupt::-: +1.44    +1.44

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
end.abrupt - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'end.abrupt has 1 event(s) at 60.000s; the transient is drive 89%, pulse 4%, hits 3%'
- 'tempo.audio: no domain module examines this row yet'


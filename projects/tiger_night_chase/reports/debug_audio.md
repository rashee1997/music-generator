# Debug autopsy - tiger_night_chase

20261206T132108  ·  level FAIL  ·  plan nothing to move
sources: score=/workspace/chats/7e2459aef32291aa853636a8/projects/tiger_night_chase/scores/tiger_night_chase_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_tiger_night_chase.wav, verdict=2026-12-06T13:10:15Z

## In question (1)
- **clicks**: 81.0 events against 0.0 -> FAILS by 81.00 tolerance units
  - 81 clustered impulse event(s) (MAD), 80 LPC frame(s); 1608 event(s) rejected as a dense burst, 195 as a steep attack; max cluster span 1.497 ms
  - transient attributed to pursuit_kit 100%

## Forensics (signal level)
- **12.120s** single source: pursuit_kit 100%; step 0.0288 vs threshold 0.0204 (+3.0 dB over, z 11.3)
- **12.281s** single source: pursuit_kit 98%; step 0.0210 vs threshold 0.0204 (+0.2 dB over, z 8.2)
- **12.765s** single source: pursuit_kit 100%; step 0.0246 vs threshold 0.0204 (+1.6 dB over, z 9.7)
- **12.867s** single source: pursuit_kit 99%; step 0.0556 vs threshold 0.0204 (+8.7 dB over, z 21.8)
- **13.191s** single source: pursuit_kit 100%; step 0.0345 vs threshold 0.0204 (+4.5 dB over, z 13.5)
- **13.408s** single source: pursuit_kit 99%; step 0.0274 vs threshold 0.0204 (+2.5 dB over, z 10.7)
- **13.725s** single source: pursuit_kit 100%; step 0.0511 vs threshold 0.0204 (+8.0 dB over, z 20.0)
- **13.773s** single source: pursuit_kit 95%; step 0.0223 vs threshold 0.0204 (+0.8 dB over, z 8.7)

## Domains
ran: master
not run (nothing in question): stems (14 rows)
advisory, never binding: 14 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -81.00    -81.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.pursuit_kit -9 dB: 81 -> 6 (better)
- hf.pursuit_kit -9 dB: 81 -> 6 (better)
- hf.pursuit_kit -12 dB: 81 -> 14 (better)
- hf.pursuit_kit -6 dB: 81 -> 18 (better)
- hf.pursuit_kit -3 dB: 81 -> 50 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 81 vs gate 8; missing at [], extra at [14.049, 14.482, 14.842]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 2.2 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.86); gains braam_hits 1.94, dread_strings 1.63, forest_bed 0.44, paw_pipa 1.84, pressure_pulse 3.45, pursuit_bass 1.09, pursuit_kit 2.39, tiger_vocal -0.07'
- 'event 12.120s [single source] pursuit_kit 100%; step 0.0288 vs threshold 0.0204 (+3.0 dB over)'
- 'event 12.281s [single source] pursuit_kit 98%; step 0.0210 vs threshold 0.0204 (+0.2 dB over)'
- 'event 12.765s [single source] pursuit_kit 100%; step 0.0246 vs threshold 0.0204 (+1.6 dB over)'
- 'event 12.867s [single source] pursuit_kit 99%; step 0.0556 vs threshold 0.0204 (+8.7 dB over)'
- 'event 13.191s [single source] pursuit_kit 100%; step 0.0345 vs threshold 0.0204 (+4.5 dB over)'
- 'event 13.408s [single source] pursuit_kit 99%; step 0.0274 vs threshold 0.0204 (+2.5 dB over)'
- 'event 13.725s [single source] pursuit_kit 100%; step 0.0511 vs threshold 0.0204 (+8.0 dB over)'
- 'event 13.773s [single source] pursuit_kit 95%; step 0.0223 vs threshold 0.0204 (+0.8 dB over)'
- 'clicks: cutting the band of pursuit_kit is NOT monotone (replay: -9 dB -> 6 event(s), -12 dB -> 14 event(s), -6 dB -> 18 event(s), -3 dB -> 50 event(s) against 81 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (81, 76, 70, 71) -> (6, 10, 9, 12) after pursuit_kit -9 dB'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

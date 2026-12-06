# Debug autopsy - tiger_night_chase

20261206T133020  ·  level FAIL  ·  plan nothing to move
sources: score=/workspace/chats/7e2459aef32291aa853636a8/projects/tiger_night_chase/scores/tiger_night_chase_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_tiger_night_chase.wav, verdict=2026-12-06T13:21:08Z

## In question (1)
- **clicks**: 60.0 events against 0.0 -> FAILS by 60.00 tolerance units
  - 60 clustered impulse event(s) (MAD), 58 LPC frame(s); 510 event(s) rejected as a dense burst, 159 as a steep attack; max cluster span 1.497 ms
  - transient attributed to pursuit_kit 100%

## Forensics (signal level)
- **12.265s** single source: pursuit_kit 96%; step 0.0326 vs threshold 0.0299 (+0.7 dB over, z 8.7) - decomposition fit 0.38x, treat as indicative
- **12.867s** single source: pursuit_kit 96%; step 0.0570 vs threshold 0.0299 (+5.6 dB over, z 15.2)
- **13.191s** single source: pursuit_kit 99%; step 0.0340 vs threshold 0.0299 (+1.1 dB over, z 9.1)
- **13.725s** single source: pursuit_kit 100%; step 0.0510 vs threshold 0.0299 (+4.6 dB over, z 13.6)
- **14.049s** single source: pursuit_kit 95%; step 0.0325 vs threshold 0.0299 (+0.7 dB over, z 8.7)
- **14.482s** single source: pursuit_kit 100%; step 0.0313 vs threshold 0.0299 (+0.4 dB over, z 8.4)
- **14.585s** single source: pursuit_kit 95%; step 0.0596 vs threshold 0.0299 (+6.0 dB over, z 15.9)
- **15.122s** single source: pursuit_kit 96%; step 0.0301 vs threshold 0.0299 (+0.1 dB over, z 8.1)

## Domains
ran: master
not run (nothing in question): stems (14 rows)
advisory, never binding: 14 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -60.00    -60.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.pursuit_kit -6 dB, layer.forest_bed.stridulation_far -6 dB: 60 -> 4 (better)
- hf.pursuit_kit -6 dB: 60 -> 11 (better)
- hf.pursuit_kit -3 dB: 60 -> 25 (better)
- hf.pursuit_kit -9 dB: 60 -> 29 (better)
- hf.pursuit_kit -12 dB: 60 -> 29 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 60 vs gate 8; missing at [], extra at [15.764, 16.621, 17.576]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 2.2 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.86); gains braam_hits 1.77, dread_strings 1.55, forest_bed 2.47, paw_pipa 1.95, pressure_pulse 3.43, pursuit_bass 1.08, pursuit_kit 2.39, tiger_vocal -0.08'
- 'event 12.265s [single source] pursuit_kit 96%; step 0.0326 vs threshold 0.0299 (+0.7 dB over)  (fit unreliable)'
- 'event 12.867s [single source] pursuit_kit 96%; step 0.0570 vs threshold 0.0299 (+5.6 dB over)'
- 'event 13.191s [single source] pursuit_kit 99%; step 0.0340 vs threshold 0.0299 (+1.1 dB over)'
- 'event 13.725s [single source] pursuit_kit 100%; step 0.0510 vs threshold 0.0299 (+4.6 dB over)'
- 'event 14.049s [single source] pursuit_kit 95%; step 0.0325 vs threshold 0.0299 (+0.7 dB over)'
- 'event 14.482s [single source] pursuit_kit 100%; step 0.0313 vs threshold 0.0299 (+0.4 dB over)'
- 'event 14.585s [single source] pursuit_kit 95%; step 0.0596 vs threshold 0.0299 (+6.0 dB over)'
- 'event 15.122s [single source] pursuit_kit 96%; step 0.0301 vs threshold 0.0299 (+0.1 dB over)'
- 'clicks: cutting the band of pursuit_kit is NOT monotone (replay: -6 dB -> 11 event(s), -3 dB -> 25 event(s), -9 dB -> 29 event(s), -12 dB -> 29 event(s) against 60 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (60, 67, 76, 69) -> (4, 10, 10, 18) after pursuit_kit -6 dB, forest_bed/stridulation_far -6 dB'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

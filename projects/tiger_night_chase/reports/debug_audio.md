# Debug autopsy - tiger_night_chase

20261206T143817  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/workspace/chats/7e2459aef32291aa853636a8/projects/tiger_night_chase/scores/tiger_night_chase_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_tiger_night_chase.wav, verdict=2026-12-06T14:34:32Z

## In question (1)
- **clicks**: 7.0 events against 0.0 -> FAILS by 7.00 tolerance units
  - 7 clustered impulse event(s) (MAD), 7 LPC frame(s); 81 event(s) rejected as a dense burst, 15 as a steep attack; max cluster span 1.497 ms
  - transient attributed to pursuit_kit 97%, forest_bed/stridulation_far 3%

## Forensics (signal level)
- **26.905s** single source: pursuit_kit 98%; step 0.0288 vs threshold 0.0200 (+3.2 dB over, z 15.3)
- **28.621s** single source: pursuit_kit 96%; step 0.0235 vs threshold 0.0200 (+1.4 dB over, z 12.5)
- **36.117s** single source: pursuit_kit 95%; step 0.0227 vs threshold 0.0200 (+1.1 dB over, z 12.1)
- **40.616s** single source: pursuit_kit 91%; step 0.0266 vs threshold 0.0200 (+2.5 dB over, z 14.1)
- **42.646s** single source: pursuit_kit 86%; step 0.0285 vs threshold 0.0200 (+3.1 dB over, z 15.2)
- **52.295s** single source: pursuit_kit 99%; step 0.0332 vs threshold 0.0200 (+4.4 dB over, z 17.7)
- **53.266s** single source: pursuit_kit 78%, forest_bed/stridulation_far 22%; step 0.0240 vs threshold 0.0200 (+1.6 dB over, z 12.8)
  - under it: forest_bed is a continuous bed with no onset, so the step is in its texture, not on a note
    - impulsive layer in its preset: `owl_far` (animal_call, -32.0 dB) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `moan_left` (animal_call, -22.0 dB) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `answer_back` (animal_call, -28.0 dB) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `the_pass` (animal_call, -8.0 dB) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `far_behind` (animal_call, -24.0 dB) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `last_chuff` (animal_call, -30.0 dB) - a candidate for the transient, not a measurement

## Domains
ran: master
not run (nothing in question): stems (14 rows)
advisory, never binding: 14 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
- `hf.pursuit_kit` -12.00 dB pursuit_kit high shelf at 5500 Hz: inst_eq["orchestral"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.pursuit_kit` -12.00 dB pursuit_kit high shelf at 5500 Hz: inst_eq["orchestral"]

  clicks::-: -7.00    -7.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.pursuit_kit -12 dB: 7 -> 0 (clears, 0 dB clear of the threshold)
- hf.pursuit_kit -9 dB, layer.forest_bed.stridulation_far -6 dB: 7 -> 1 (better)
- hf.pursuit_kit -9 dB, layer.forest_bed.stridulation_far -9 dB: 7 -> 1 (better)
- hf.pursuit_kit -9 dB: 7 -> 2 (better)
- hf.pursuit_kit -9 dB, layer.forest_bed.stridulation_far -3 dB: 7 -> 2 (better)
- hf.pursuit_kit -3 dB, layer.forest_bed.stridulation_far -3 dB: 7 -> 3 (better)
- hf.pursuit_kit -3 dB: 7 -> 3 (better)
- hf.pursuit_kit -3 dB, layer.forest_bed.stridulation_far -3 dB: 7 -> 3 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 7 event(s) exactly (decomposition R^2 0.816); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 3.1 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.82); gains braam_hits 1.11, dread_strings 0.97, forest_bed 2.93, paw_pipa 0.35, pursuit_bass 1.53, pursuit_kit 1.91'
- 'event 26.905s [single source] pursuit_kit 98%; step 0.0288 vs threshold 0.0200 (+3.2 dB over)'
- 'event 28.621s [single source] pursuit_kit 96%; step 0.0235 vs threshold 0.0200 (+1.4 dB over)'
- 'event 36.117s [single source] pursuit_kit 95%; step 0.0227 vs threshold 0.0200 (+1.1 dB over)'
- 'event 40.616s [single source] pursuit_kit 91%; step 0.0266 vs threshold 0.0200 (+2.5 dB over)'
- 'event 42.646s [single source] pursuit_kit 86%; step 0.0285 vs threshold 0.0200 (+3.1 dB over)'
- 'event 52.295s [single source] pursuit_kit 99%; step 0.0332 vs threshold 0.0200 (+4.4 dB over)'
- 'event 53.266s [single source] pursuit_kit 78%, forest_bed/stridulation_far 22%; step 0.0240 vs threshold 0.0200 (+1.6 dB over); nearest onset forest_bed pNone vNone +0 ms'
- 'clicks: cutting the band of pursuit_kit is NOT monotone (replay: -12 dB -> 0 event(s), -9 dB -> 2 event(s), -3 dB -> 3 event(s), -6 dB -> 5 event(s) against 7 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'
- 'clicks: cutting the band of forest_bed/stridulation_far is NOT monotone (replay: -3 dB -> 7 event(s), -6 dB -> 8 event(s), -9 dB -> 8 event(s), -12 dB -> 8 event(s) against 7 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (7, 13, 22, 35) -> (3, 4, 3, 4) after pursuit_kit -3 dB, forest_bed/stridulation_far -3 dB'

## Solver
- best candidate clears the modelled row with 0 dB of margin but the model's own error is 3.1 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

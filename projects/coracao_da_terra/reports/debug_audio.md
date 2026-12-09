# Debug autopsy - coracao_da_terra

20261208T212610  ·  level FAIL  ·  plan nothing to move
sources: score=/workspace/chats/2581b444ced1291e97721569/projects/coracao_da_terra/scores/coracao_da_terra_score.json, gate_data=['attempts.json', 'emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=10 processed stems from .cache/mix, master=out/_draft_coracao_da_terra.wav, verdict=2026-12-08T21:19:49Z

## In question (1)
- **clicks**: 11.0 events against 0.0 -> FAILS by 11.00 tolerance units
  - 11 clustered impulse event(s) (MAD), 11 LPC frame(s); 163 event(s) rejected as a dense burst, 33 as a steep attack; max cluster span 1.474 ms
  - transient attributed to kit_mata 100%

## Forensics (signal level)
- **10.870s** single source: kit_mata 95%; step 0.0389 vs threshold 0.0200 (+5.8 dB over, z 17.5)
- **16.693s** single source: kit_mata 96%; step 0.0343 vs threshold 0.0200 (+4.7 dB over, z 15.4)
- **18.350s** single source: kit_mata 99%; step 0.0382 vs threshold 0.0200 (+5.6 dB over, z 17.2)
- **18.913s** single source: kit_mata 91%; step 0.0400 vs threshold 0.0200 (+6.0 dB over, z 18.0)
- **24.996s** single source: kit_mata 99%; step 0.0375 vs threshold 0.0200 (+5.5 dB over, z 16.8)
- **25.554s** single source: kit_mata 93%; step 0.0361 vs threshold 0.0200 (+5.1 dB over, z 16.2)
- **30.838s** single source: kit_mata 93%; step 0.0437 vs threshold 0.0200 (+6.8 dB over, z 19.6)
- **31.390s** single source: kit_mata 97%; step 0.0384 vs threshold 0.0200 (+5.7 dB over, z 17.3)

## Domains
ran: master
not run (nothing in question): stems (14 rows)
advisory, never binding: 14 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -11.00    -11.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
clicks - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 11 vs gate 8; missing at [], extra at [35.011, 55.055, 61.961]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 4.0 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.90); gains abismo_low 2.86, bussola_quena 2.36, corda_pulse 1.99, golpe_hits 1.53, kit_mata 2.41, mata_bed 3.02, mata_strings 0.89, metal_brass 2.33, ouro_shimmer 1.01, pedra_horn 1.93'
- 'event 10.870s [single source] kit_mata 95%; step 0.0389 vs threshold 0.0200 (+5.8 dB over)'
- 'event 16.693s [single source] kit_mata 96%; step 0.0343 vs threshold 0.0200 (+4.7 dB over)'
- 'event 18.350s [single source] kit_mata 99%; step 0.0382 vs threshold 0.0200 (+5.6 dB over)'
- 'event 18.913s [single source] kit_mata 91%; step 0.0400 vs threshold 0.0200 (+6.0 dB over)'
- 'event 24.996s [single source] kit_mata 99%; step 0.0375 vs threshold 0.0200 (+5.5 dB over)'
- 'event 25.554s [single source] kit_mata 93%; step 0.0361 vs threshold 0.0200 (+5.1 dB over)'
- 'event 30.838s [single source] kit_mata 93%; step 0.0437 vs threshold 0.0200 (+6.8 dB over)'
- 'event 31.390s [single source] kit_mata 97%; step 0.0384 vs threshold 0.0200 (+5.7 dB over)'
- 'clicks: cutting the band of kit_mata is NOT monotone (replay: -6 dB -> 20 event(s), -3 dB -> 22 event(s), -9 dB -> 24 event(s), -12 dB -> 28 event(s) against 11 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'


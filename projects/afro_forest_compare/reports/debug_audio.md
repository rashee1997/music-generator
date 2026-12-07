# Debug autopsy - afro_forest_compare

20261201T223127  ·  level FAIL  ·  plan nothing to move
sources: score=D:\Vasima\.agents\skills\music-generator\projects\afro_forest_compare\scores\main_score.json, gate_data=['attempts.json', 'emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=7 processed stems from .cache/mix, master=out\_draft_afro_forest_compare.wav, verdict=2026-12-01T16:59:48Z

## In question (1)
- **clicks**: 6.0 events against 0.0 -> FAILS by 6.00 tolerance units
  - 6 clustered impulse event(s) (MAD), 6 LPC frame(s); 64 event(s) rejected as a dense burst, 29 as a steep attack; max cluster span 1.451 ms
  - transient attributed to shekere 100%

## Forensics (signal level)
- **9.755s** single source: shekere 99%; step 0.0668 vs threshold 0.0200 (+10.5 dB over, z 42.9)
- **12.286s** single source: shekere 97%; step 0.0290 vs threshold 0.0200 (+3.2 dB over, z 18.6) - decomposition fit 0.54x, treat as indicative
- **12.911s** single source: shekere 96%; step 0.0308 vs threshold 0.0200 (+3.7 dB over, z 19.7)
- **14.767s** single source: shekere 95%; step 0.0222 vs threshold 0.0200 (+0.9 dB over, z 14.2) - decomposition fit 0.48x, treat as indicative
- **15.378s** single source: shekere 100%; step 0.0740 vs threshold 0.0200 (+11.4 dB over, z 47.5)
- **16.649s** single source: shekere 94%; step 0.0281 vs threshold 0.0200 (+2.9 dB over, z 18.0) - decomposition fit 0.56x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (16 rows)
advisory, never binding: 16 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -6.00    -6.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.shekere -12 dB: 6 -> 1 (better)
- hf.shekere -9 dB: 6 -> 3 (better)
- hf.shekere -6 dB: 6 -> 4 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Prediction record: 1 settled, 0 held, 1 did not
- `hf.shekere`: replay predicted 0 event(s), the render said no change

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 6 event(s) exactly (decomposition R^2 0.489); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 7.1 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.49); gains balafon 0.86, cello 1.81, djembe 1.53, forest 0.18, kora 4.20, shekere 1.18, violin 1.03'
- 'event 9.755s [single source] shekere 99%; step 0.0668 vs threshold 0.0200 (+10.5 dB over)'
- 'event 12.286s [single source] shekere 97%; step 0.0290 vs threshold 0.0200 (+3.2 dB over)  (fit unreliable)'
- 'event 12.911s [single source] shekere 96%; step 0.0308 vs threshold 0.0200 (+3.7 dB over)'
- 'event 14.767s [single source] shekere 95%; step 0.0222 vs threshold 0.0200 (+0.9 dB over)  (fit unreliable)'
- 'event 15.378s [single source] shekere 100%; step 0.0740 vs threshold 0.0200 (+11.4 dB over)'
- 'event 16.649s [single source] shekere 94%; step 0.0281 vs threshold 0.0200 (+2.9 dB over)  (fit unreliable)'


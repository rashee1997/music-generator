# Debug autopsy - panther_igapo

20261206T061137  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/panther_igapo/scores/eyes_in_the_igapo_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=23 processed stems from .cache/mix, master=out/_draft_panther_igapo.wav, verdict=2026-12-06T05:55:33Z

## In question (2)
- **clicks**: 4.0 events against 0.0 -> FAILS by 4.00 tolerance units
  - 4 clustered impulse event(s) (MAD), 4 LPC frame(s); 5839 event(s) rejected as a dense burst, 283 as a steep attack; max cluster span 1.497 ms
  - transient attributed to igapo_night 76%, steps_water 18%, breath 5%
- **tempo.audio**: 131.33203125 BPM against 2.0 -> FAILS by 129.33 tolerance units
  - measured 215.3 BPM vs 84.0 (tolerance 2.0) from the onset-envelope autocorrelation (peak 3.8x the median); beat tracker said 156.6; four-quarter drift 39.7 BPM reported, not decisive

## Forensics (signal level)
- **18.116s** single source: igapo_night 100%; step 0.0239 vs threshold 0.0200 (+1.6 dB over, z 14.6) - decomposition fit -0.03x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note
- **35.883s** single source: igapo_night 76%, breath 21%; step 0.0259 vs threshold 0.0200 (+2.2 dB over, z 15.8) - decomposition fit 0.0x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note
- **90.226s** single source: steps_water 72%, igapo_night 22%; step 0.0202 vs threshold 0.0200 (+0.1 dB over, z 12.3) - decomposition fit 0.02x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note
- **113.402s** single source: igapo_night 100%; step 0.0215 vs threshold 0.0200 (+0.6 dB over, z 13.1) - decomposition fit -0.03x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note

## Domains
ran: master
not run (nothing in question): stems (90 rows)
advisory, never binding: 90 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -4.00    -4.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.igapo_night -3 dB: 4 -> 4 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 4 event(s) exactly (decomposition R^2 0.031); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 56.4 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.03); gains branch 1.95, cat_cough 0.40, cat_paws 0.11, cat_roar -0.11, contact_sub 0.07, eye_shine -0.17, heartbeat 0.13, igapo_night 3.92, jaguar_throat -0.31, manguare 1.90, manguare_far 1.91, steps_litter 0.18, steps_water 0.28, uru_a 0.06, uru_b 0.06'
- 'event 18.116s [single source] igapo_night 100%; step 0.0239 vs threshold 0.0200 (+1.6 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'
- 'event 35.883s [single source] igapo_night 76%, breath 21%; step 0.0259 vs threshold 0.0200 (+2.2 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'
- 'event 90.226s [single source] steps_water 72%, igapo_night 22%; step 0.0202 vs threshold 0.0200 (+0.1 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'
- 'event 113.402s [single source] igapo_night 100%; step 0.0215 vs threshold 0.0200 (+0.6 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (4, 6, 2, 6) -> (4, 5, 3, 5) after igapo_night -3 dB'
- 'tempo.audio: no domain module examines this row yet'


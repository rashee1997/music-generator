# Debug autopsy - ghats_black_panther

20261206T092418  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/ghats_black_panther/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=22 processed stems from .cache/mix, master=out/_draft_ghats_black_panther.wav, verdict=2026-12-06T08:58:17Z

## In question (2)
- **clicks**: 37.0 events against 0.0 -> FAILS by 37.00 tolerance units
  - 37 clustered impulse event(s) (MAD), 34 LPC frame(s); 3040 event(s) rejected as a dense burst, 362 as a steep attack; max cluster span 1.497 ms
  - transient attributed to violins_spic 48%, violin_tense 30%, snare 10%
- **tempo.audio**: 71.94250770574827 BPM against 2.88 -> FAILS by 69.06 tolerance units
  - measured 72.1 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.5x the median); beat tracker said 143.6; four-quarter drift 64.7 BPM reported, not decisive

## Forensics (signal level)
- **14.281s** mixed: violins_spic 53%; step 0.0296 vs threshold 0.0200 (+3.4 dB over, z 40.5) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 107, event is +31 ms from that note's onset (written 0.12 beats)
- **15.746s** mixed: violin_tense 45%, violins_spic 31%; step 0.0232 vs threshold 0.0200 (+1.3 dB over, z 31.7) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 86 vel 106, event is -4 ms from that note's onset (written 0.12 beats)
  - under it: violin_tense pitch 93 vel 71, event is +121 ms from that note's onset (written 0.25 beats)
- **18.862s** mixed: snare 42%; step 0.0251 vs threshold 0.0200 (+2.0 dB over, z 34.3) - decomposition fit 0.0x, treat as indicative
  - under it: snare pitch 60 vel 94, event is +112 ms from that note's onset (written 0.2 beats)
- **19.429s** mixed: violins_spic 69%; step 0.0209 vs threshold 0.0200 (+0.4 dB over, z 28.6) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 100, event is +179 ms from that note's onset (written 0.12 beats)
- **19.451s** mixed: tuba_stac 32%, solo_spic 24%; step 0.0269 vs threshold 0.0200 (+2.6 dB over, z 36.9) - decomposition fit 0.0x, treat as indicative
- **20.111s** mixed: violins_spic 59%; step 0.0279 vs threshold 0.0200 (+2.9 dB over, z 38.2) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 75 vel 100, event is +111 ms from that note's onset (written 0.12 beats)
- **20.683s** mixed: violin_tense 33%; step 0.0226 vs threshold 0.0200 (+1.1 dB over, z 30.9) - decomposition fit 0.0x, treat as indicative
- **20.706s** mixed: violin_tense 53%; step 0.0273 vs threshold 0.0200 (+2.7 dB over, z 37.4) - decomposition fit 0.0x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -37.00    -37.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.violins_spic -3 dB: 37 -> 37 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 37 vs gate 8; missing at [], extra at [21.143, 21.725, 21.748]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 70.4 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.05); gains bass_drum -0.06, basses_sus -0.29, braam 2.04, cellos_trem 0.31, chenda_veekku 0.09, contact_sub -0.69, ghats_night 0.32, horns_sus 0.46, solo_spic 0.11, solo_trem 1.26, trombones_sus -0.41, tuba_stac 0.36, tuba_sus -0.54, violin_tense -0.11, violins_spic 0.15'
- 'event 14.281s [mixed] violins_spic 53%; step 0.0296 vs threshold 0.0200 (+3.4 dB over); nearest onset violins_spic p82 v107 +31 ms  (fit unreliable)'
- 'event 15.746s [mixed] violin_tense 45%, violins_spic 31%; step 0.0232 vs threshold 0.0200 (+1.3 dB over); nearest onset violins_spic p86 v106 -4 ms  (fit unreliable)'
- 'event 18.862s [mixed] snare 42%; step 0.0251 vs threshold 0.0200 (+2.0 dB over); nearest onset snare p60 v94 +112 ms  (fit unreliable)'
- 'event 19.429s [mixed] violins_spic 69%; step 0.0209 vs threshold 0.0200 (+0.4 dB over); nearest onset violins_spic p82 v100 +179 ms  (fit unreliable)'
- 'event 19.451s [mixed] tuba_stac 32%, solo_spic 24%; step 0.0269 vs threshold 0.0200 (+2.6 dB over)  (fit unreliable)'
- 'event 20.111s [mixed] violins_spic 59%; step 0.0279 vs threshold 0.0200 (+2.9 dB over); nearest onset violins_spic p75 v100 +111 ms  (fit unreliable)'
- 'event 20.683s [mixed] violin_tense 33%; step 0.0226 vs threshold 0.0200 (+1.1 dB over)  (fit unreliable)'
- 'event 20.706s [mixed] violin_tense 53%; step 0.0273 vs threshold 0.0200 (+2.7 dB over)  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (37, 17, 16, 14) -> (37, 17, 15, 15) after violins_spic -3 dB'
- 'tempo.audio: no domain module examines this row yet'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

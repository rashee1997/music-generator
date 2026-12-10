# Debug autopsy - ares_iron_rain

20261209T203702  ·  level FAIL  ·  plan solved
sources: score=D:\Vasima\.agents\skills\music-generator\projects\ares_iron_rain\scores\ares_iron_rain_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=12 processed stems from .cache/mix, master=out\_draft_ares_iron_rain.wav, verdict=2026-12-09T17:20:16Z

## In question (2)
- **clicks**: 17.0 events against 0.0 -> FAILS by 17.00 tolerance units
  - 17 clustered impulse event(s) (MAD), 10 LPC frame(s); 1069 event(s) rejected as a dense burst, 60 as a steep attack; max cluster span 1.497 ms
  - transient attributed to percussion_march 100%
- **tempo.audio**: 36.82043686431989 BPM against 2.24 -> FAILS by 34.58 tolerance units
  - measured 75.2 BPM vs 112.0 (tolerance 2.2) from the onset-envelope autocorrelation (peak 5.5x the median); beat tracker said 76.0; four-quarter drift 2.3 BPM reported, not decisive

## Forensics (signal level)
- **31.614s** single source: percussion_march 100%; step 0.0272 vs threshold 0.0200 (+2.7 dB over, z 33.4)
  - under it: percussion_march pitch 38 vel 74, event is +114 ms from that note's onset (written 0.5 beats)
- **33.523s** single source: percussion_march 100%; step 0.0302 vs threshold 0.0200 (+3.6 dB over, z 37.1)
  - under it: percussion_march pitch 38 vel 76, event is +23 ms from that note's onset (written 0.5 beats)
- **39.106s** single source: percussion_march 99%; step 0.0243 vs threshold 0.0200 (+1.7 dB over, z 29.8)
  - under it: percussion_march pitch 38 vel 68, event is +106 ms from that note's onset (written 0.5 beats)
- **40.995s** single source: percussion_march 97%; step 0.0301 vs threshold 0.0200 (+3.5 dB over, z 36.9) - decomposition fit 0.58x, treat as indicative
  - under it: percussion_march pitch 38 vel 70, event is -5 ms from that note's onset (written 0.5 beats)
- **44.715s** single source: percussion_march 99%; step 0.0268 vs threshold 0.0200 (+2.5 dB over, z 32.9)
  - under it: percussion_march pitch 38 vel 68, event is +215 ms from that note's onset (written 0.5 beats)
- **50.086s** single source: percussion_march 96%; step 0.0334 vs threshold 0.0200 (+4.5 dB over, z 41.0) - decomposition fit 0.58x, treat as indicative
  - under it: percussion_march pitch 38 vel 84, event is +86 ms from that note's onset (written 0.5 beats)
- **50.145s** single source: percussion_march 93%; step 0.0215 vs threshold 0.0200 (+0.6 dB over, z 26.3)
  - under it: percussion_march pitch 38 vel 84, event is +145 ms from that note's onset (written 0.5 beats)
- **51.171s** single source: percussion_march 98%; step 0.0341 vs threshold 0.0200 (+4.6 dB over, z 41.8) - decomposition fit 0.58x, treat as indicative
  - under it: percussion_march pitch 38 vel 92, event is +171 ms from that note's onset (written 0.5 beats)

## Domains
ran: master, stems
advisory, never binding: 22 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -17.00    -17.00
  clipping::-: +0.00    +0.00
  stem.clipping::percussion_march: +0.00    +0.00
  stem.clicks::percussion_march: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.percussion_march -12 dB: 17 -> 1 (better)
- hf.percussion_march -12 dB: 17 -> 1 (better)
- hf.percussion_march -6 dB: 17 -> 3 (better)
- hf.percussion_march -9 dB: 17 -> 3 (better)
- hf.percussion_march -3 dB: 17 -> 10 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.percussion_march` (percussion_march high shelf at 5500 Hz: inst_eq["percussion_march"]): percussion_march high shelf at 5500 Hz: inst_eq["percussion_march"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +17.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +17.00 (safety now -17.00)

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 17 vs gate 8; missing at [], extra at [61.34, 62.46, 66.201]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 20.7 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.45); gains celli_pulse 3.28, contrabass_low 3.18, horn_theme 3.08, percussion_march 1.72, rail_harp_iron 1.83, solo_violin_signal 2.30, theremin_scan 0.33, timpani_hits 3.23, trombone_weight 2.10, trumpet_signal 1.78, tuba_foundation 2.21, violins_air 1.84'
- 'event 31.614s [single source] percussion_march 100%; step 0.0272 vs threshold 0.0200 (+2.7 dB over); nearest onset percussion_march p38 v74 +114 ms'
- 'event 33.523s [single source] percussion_march 100%; step 0.0302 vs threshold 0.0200 (+3.6 dB over); nearest onset percussion_march p38 v76 +23 ms'
- 'event 39.106s [single source] percussion_march 99%; step 0.0243 vs threshold 0.0200 (+1.7 dB over); nearest onset percussion_march p38 v68 +106 ms'
- 'event 40.995s [single source] percussion_march 97%; step 0.0301 vs threshold 0.0200 (+3.5 dB over); nearest onset percussion_march p38 v70 -5 ms  (fit unreliable)'
- 'event 44.715s [single source] percussion_march 99%; step 0.0268 vs threshold 0.0200 (+2.5 dB over); nearest onset percussion_march p38 v68 +215 ms'
- 'event 50.086s [single source] percussion_march 96%; step 0.0334 vs threshold 0.0200 (+4.5 dB over); nearest onset percussion_march p38 v84 +86 ms  (fit unreliable)'
- 'event 50.145s [single source] percussion_march 93%; step 0.0215 vs threshold 0.0200 (+0.6 dB over); nearest onset percussion_march p38 v84 +145 ms'
- 'event 51.171s [single source] percussion_march 98%; step 0.0341 vs threshold 0.0200 (+4.6 dB over); nearest onset percussion_march p38 v92 +171 ms  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (17, 13, 9, 4) -> (1, 4, 8, 10) after percussion_march -12 dB'
- 'percussion_march: the tightest gap in the score is 10714 ms at beat spacing 0.536 s (112 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'percussion_march: the tightest gap in the score is 10714 ms at beat spacing 0.536 s (112 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to percussion_march, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

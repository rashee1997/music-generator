# Debug autopsy - tornado_escape

20261208T193215  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T19:27:54Z

## In question (2)
- **clicks**: 2.0 events against 0.0 -> FAILS by 2.00 tolerance units
  - 2 clustered impulse event(s) (MAD), 2 LPC frame(s); 384 event(s) rejected as a dense burst, 112 as a steep attack; max cluster span 1.497 ms
  - transient attributed to wail_choir 51%, gale_tremolo 49%
- **tempo.audio**: 38.87453692706285 BPM against 2.88 -> FAILS by 35.99 tolerance units
  - measured 105.1 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.5x the median); beat tracker said 105.5; four-quarter drift 86.1 BPM reported, not decisive

## Forensics (signal level)
- **77.247s** single source: gale_tremolo 95%; step 0.0259 vs threshold 0.0200 (+2.2 dB over, z 44.9)
- **84.680s** single source: wail_choir 100%; step 0.0386 vs threshold 0.0200 (+5.7 dB over, z 67.0)

## Domains
ran: master, stems
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.wail_choir` -9.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]
- `hf.gale_tremolo` -3.00 dB gale_tremolo high shelf at 5500 Hz: inst_eq["gale_tremolo"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.wail_choir` -9.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]
- `hf.gale_tremolo` -3.00 dB gale_tremolo high shelf at 5500 Hz: inst_eq["gale_tremolo"]

  clicks::-: -2.00    -2.00
  clipping::-: +0.00    +0.00
  stem.clipping::wail_choir: +0.00    +0.00
  stem.clicks::wail_choir: +0.00    +0.00
  stem.vocal::wail_choir: +0.00    +0.00
  true peak::-: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.wail_choir -9 dB, hf.gale_tremolo -3 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.wail_choir -9 dB, hf.gale_tremolo -6 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.wail_choir -9 dB, hf.gale_tremolo -9 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.wail_choir -6 dB, hf.gale_tremolo -6 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.wail_choir -6 dB, hf.gale_tremolo -3 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.wail_choir -6 dB, hf.gale_tremolo -9 dB: 2 -> 0 (clears, 0 dB clear of the threshold)
- hf.gale_tremolo -3 dB: 2 -> 1 (better)
- hf.wail_choir -6 dB: 2 -> 1 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.wail_choir` (wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]): wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +18.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +18.00 (safety now -2.00)

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 2 event(s) exactly (decomposition R^2 0.811); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 5.6 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.81); gains blast_trombones 1.52, bowed_silk 1.49, debris_snap 0.40, floor_shaker 1.29, frost_piccolo 1.21, gale_tremolo 1.60, glass_arp 1.24, grit_viola 1.71, gust_flutes 1.63, ice_shimmer 1.65, lonely_reed 1.63, ostinato_engine 1.60, siren_horns 1.48, snap_staccato 1.66, thunder_timpani 1.06, wail_choir 1.57'
- 'event 77.247s [single source] gale_tremolo 95%; step 0.0259 vs threshold 0.0200 (+2.2 dB over)'
- 'event 84.680s [single source] wail_choir 100%; step 0.0386 vs threshold 0.0200 (+5.7 dB over)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (2, 4, 3, 4) -> (2, 3, 1, 1) after bowed_silk -3 dB'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to wail_choir, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- best candidate clears the modelled row with 0 dB of margin but the model's own error is 5.6 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

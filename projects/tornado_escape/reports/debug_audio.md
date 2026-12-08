# Debug autopsy - tornado_escape

20261208T192753  ·  level FAIL  ·  plan best admissible set (row not cleared)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T19:21:31Z

## In question (3)
- **clicks**: 5.0 events against 0.0 -> FAILS by 5.00 tolerance units
  - 5 clustered impulse event(s) (MAD), 5 LPC frame(s); 519 event(s) rejected as a dense burst, 125 as a steep attack; max cluster span 1.497 ms
  - transient attributed to gale_tremolo 36%, wail_choir 22%, bowed_silk 21%
- **dropout**: 195.0000000000074 ms against 20.0 -> FAILS by 8.75 tolerance units
  - longest hole 195 ms (limit 20-1000 ms), floor -74.1 dBFS; 17 hole(s)
  - transient attributed to bowed_silk 100%, floor_shaker 0%, glass_arp 0%
- **tempo.audio**: 47.25463595298851 BPM against 2.88 -> FAILS by 44.37 tolerance units
  - measured 96.7 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 6.5x the median); beat tracker said 95.7; four-quarter drift 60.8 BPM reported, not decisive

## Forensics (signal level)
- **46.846s** single source: bowed_silk 92%; step 0.0203 vs threshold 0.0200 (+0.1 dB over, z 36.6)
- **67.091s** single source: ice_shimmer 92%; step 0.0469 vs threshold 0.0200 (+7.4 dB over, z 84.7)
- **67.315s** mixed: gale_tremolo 66%; step 0.0204 vs threshold 0.0200 (+0.2 dB over, z 36.9)
- **77.247s** single source: gale_tremolo 95%; step 0.0263 vs threshold 0.0200 (+2.4 dB over, z 47.5)
- **84.680s** single source: wail_choir 100%; step 0.0393 vs threshold 0.0200 (+5.9 dB over, z 70.9)

## Domains
ran: master, stems
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.wail_choir` -12.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]
- `hf.ice_shimmer` -12.00 dB ice_shimmer high shelf at 5500 Hz: inst_eq["ice_shimmer"]

**no admissible value clears the failing row**: the levers this project declares cannot reach it, so the change belongs in the score, the sample or the density

  dropout::-: -8.75    -8.75
  clicks::-: -5.00 -> -7.67
  clipping::-: +0.00    +0.00
  stem.clipping::ice_shimmer: +0.00    +0.00
  stem.clicks::ice_shimmer: +0.00    +0.00
  stem.clipping::wail_choir: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.bowed_silk -6 dB, hf.gale_tremolo -3 dB, hf.ice_shimmer -6 dB: 5 -> 1 (better)
- hf.gale_tremolo -3 dB, hf.bowed_silk -3 dB: 5 -> 2 (better)
- hf.gale_tremolo -3 dB, hf.wail_choir -6 dB: 5 -> 2 (better)
- hf.gale_tremolo -3 dB, hf.bowed_silk -6 dB: 5 -> 2 (better)
- hf.gale_tremolo -3 dB, hf.ice_shimmer -6 dB: 5 -> 2 (better)
- hf.bowed_silk -3 dB, hf.ice_shimmer -6 dB: 5 -> 2 (better)
- hf.gale_tremolo -3 dB, hf.wail_choir -9 dB: 5 -> 2 (better)
- hf.gale_tremolo -3 dB, hf.bowed_silk -9 dB: 5 -> 2 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.wail_choir` (wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]): wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +45.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +45.00 (safety now -5.00)
- `hf.ice_shimmer` (ice_shimmer high shelf at 5500 Hz: inst_eq["ice_shimmer"]): ice_shimmer high shelf at 5500 Hz: inst_eq["ice_shimmer"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +45.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +45.00 (safety now -5.00)

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 5 event(s) exactly (decomposition R^2 0.782); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 8.9 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.78); gains blast_trombones 1.62, bowed_silk 1.51, debris_snap 0.45, floor_shaker 1.06, frost_piccolo 1.23, gale_tremolo 1.63, glass_arp 1.27, grit_viola 1.75, gust_flutes 1.67, ice_shimmer 1.42, lonely_reed 1.69, ostinato_engine 1.57, siren_horns 1.52, snap_staccato 1.69, thunder_timpani 1.05, wail_choir 1.61'
- 'event 46.846s [single source] bowed_silk 92%; step 0.0203 vs threshold 0.0200 (+0.1 dB over)'
- 'event 67.091s [single source] ice_shimmer 92%; step 0.0469 vs threshold 0.0200 (+7.4 dB over)'
- 'event 67.315s [mixed] gale_tremolo 66%; step 0.0204 vs threshold 0.0200 (+0.2 dB over)'
- 'event 77.247s [single source] gale_tremolo 95%; step 0.0263 vs threshold 0.0200 (+2.4 dB over)'
- 'event 84.680s [single source] wail_choir 100%; step 0.0393 vs threshold 0.0200 (+5.9 dB over)'
- 'clicks: cutting the band of gale_tremolo is NOT monotone (replay: -3 dB -> 3 event(s), -6 dB -> 4 event(s), -9 dB -> 5 event(s), -12 dB -> 5 event(s) against 5 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (5, 4, 3, 2) -> (1, 3, 2, 1) after bowed_silk -6 dB, gale_tremolo -3 dB, ice_shimmer -6 dB'
- 'dropout has 8 event(s) at 87.705s, 87.915s, 88.000s, 88.105s; the transient is bowed_silk 100%, floor_shaker 0%, glass_arp 0%'
- 'ice_shimmer: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'ice_shimmer: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to ice_shimmer, wail_choir, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible combination clears clicks, dropout; the best set leaves it at safety -8.75. The rows that limit it have no lever here - fix those first, or change the piece rather than the knob

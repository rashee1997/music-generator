# Debug autopsy - tornado_escape

20261208T183101  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=15 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T18:26:51Z

## In question (2)
- **clicks**: 3.0 events against 0.0 -> FAILS by 3.00 tolerance units
  - 3 clustered impulse event(s) (MAD), 3 LPC frame(s); 225 event(s) rejected as a dense burst, 59 as a steep attack; max cluster span 1.497 ms
  - transient attributed to snap_staccato 65%, wail_choir 35%
- **dropout**: 745.0000000000045 ms against 20.0 -> FAILS by 36.25 tolerance units
  - longest hole 745 ms (limit 20-1000 ms), floor -72.6 dBFS; 3 hole(s)
  - transient attributed to bowed_silk 58%, lonely_reed 37%, floor_shaker 3%

## Forensics (signal level)
- **49.022s** single source: snap_staccato 96%; step 0.0246 vs threshold 0.0200 (+1.8 dB over, z 49.2)
- **55.030s** single source: snap_staccato 87%; step 0.0274 vs threshold 0.0200 (+2.7 dB over, z 54.8)
- **84.680s** single source: wail_choir 100%; step 0.0309 vs threshold 0.0200 (+3.8 dB over, z 61.8)

## Domains
ran: master, stems
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.wail_choir` -12.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.wail_choir` -9.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]
- `hf.snap_staccato` -6.00 dB snap_staccato high shelf at 5500 Hz: inst_eq["snap_staccato"]

  dropout::-: -36.25    -36.25
  clicks::-: -3.00 -> -4.33
  clipping::-: +0.00    +0.00
  stem.clipping::wail_choir: +0.00    +0.00
  stem.clicks::wail_choir: +0.00    +0.00
  stem.vocal::wail_choir: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.snap_staccato -6 dB, hf.wail_choir -9 dB: 3 -> 0 (clears, 2 dB clear of the threshold)
- hf.snap_staccato -9 dB, hf.wail_choir -9 dB: 3 -> 0 (clears, 2 dB clear of the threshold)
- hf.snap_staccato -6 dB, hf.wail_choir -6 dB: 3 -> 0 (clears, 2 dB clear of the threshold)
- hf.snap_staccato -9 dB, hf.wail_choir -6 dB: 3 -> 0 (clears, 2 dB clear of the threshold)
- hf.snap_staccato -3 dB, hf.wail_choir -9 dB: 3 -> 0 (clears, 1 dB clear of the threshold)
- hf.snap_staccato -3 dB, hf.wail_choir -6 dB: 3 -> 0 (clears, 1 dB clear of the threshold)
- hf.snap_staccato -6 dB: 3 -> 1 (better)
- hf.snap_staccato -3 dB: 3 -> 1 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.wail_choir` (wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]): wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +27.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +27.00 (safety now -3.00)

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 3 event(s) exactly (decomposition R^2 0.569); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 17.2 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.57); gains blast_trombones 2.12, bowed_silk 2.10, debris_snap 0.26, floor_shaker 2.21, gale_tremolo 2.23, glass_arp 1.71, grit_viola 2.40, gust_flutes 2.26, ice_shimmer 1.25, lonely_reed 2.22, ostinato_engine 2.30, siren_horns 2.15, snap_staccato 2.33, thunder_timpani 2.06, wail_choir 2.21'
- 'event 49.022s [single source] snap_staccato 96%; step 0.0246 vs threshold 0.0200 (+1.8 dB over)'
- 'event 55.030s [single source] snap_staccato 87%; step 0.0274 vs threshold 0.0200 (+2.7 dB over)'
- 'event 84.680s [single source] wail_choir 100%; step 0.0309 vs threshold 0.0200 (+3.8 dB over)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (3, 1, 1, 4) -> (1, 1, 1, 3) after snap_staccato -6 dB'
- 'dropout has 3 event(s) at 57.620s, 85.330s, 85.505s; the transient is bowed_silk 58%, lonely_reed 37%, floor_shaker 3%'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'wail_choir: the tightest gap in the score is 42 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to wail_choir, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible combination clears clicks, dropout; the best set leaves it at safety -36.25. The rows that limit it have no lever here - fix those first, or change the piece rather than the knob
- best candidate clears the modelled row with 2 dB of margin but the model's own error is 17.2 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

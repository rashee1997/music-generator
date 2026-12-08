# Debug autopsy - tornado_escape

20261208T181054  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=15 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T18:06:45Z

## In question (3)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 1 LPC frame(s); 408 event(s) rejected as a dense burst, 105 as a steep attack; max cluster span 1.497 ms
  - transient attributed to bowed_silk 100%
- **dropout**: 25.000000000005684 ms against 20.0 -> FAILS by 0.25 tolerance units
  - longest hole 25 ms (limit 20-1000 ms), floor -76.0 dBFS; 1 hole(s)
  - transient attributed to siren_horns 99%, bowed_silk 1%, floor_shaker 0%
- **tempo.audio**: 47.860013757890485 BPM against 2.88 -> FAILS by 44.98 tolerance units
  - measured 96.1 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 9.6x the median); beat tracker said 139.7; four-quarter drift 60.0 BPM reported, not decisive

## Forensics (signal level)
- **76.197s** single source: bowed_silk 96%; step 0.0209 vs threshold 0.0200 (+0.4 dB over, z 54.2)

## Domains
ran: master, stems
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.bowed_silk` -9.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.bowed_silk` -9.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"]

  clicks::-: -1.00    -1.00
  dropout::-: -0.25    -0.25
  clipping::-: +0.00    +0.00
  stem.clipping::bowed_silk: +0.00    +0.00
  stem.clicks::bowed_silk: +0.00    +0.00
  true peak::-: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.bowed_silk -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -6 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.bowed_silk` (bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"]): bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +9.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +9.00 (safety now -1.00)

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.612); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 12.2 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.61); gains blast_trombones 2.34, bowed_silk 2.41, debris_snap -0.76, floor_shaker 2.76, gale_tremolo 2.62, glass_arp 1.96, grit_viola 2.71, gust_flutes 2.09, ice_shimmer 0.34, lonely_reed 1.93, ostinato_engine 2.54, siren_horns 1.81, snap_staccato 2.52, thunder_timpani 0.81, wail_choir 1.50'
- 'event 76.197s [single source] bowed_silk 96%; step 0.0209 vs threshold 0.0200 (+0.4 dB over)'
- 'dropout has 1 event(s) at 87.270s; the transient is siren_horns 99%, bowed_silk 1%, floor_shaker 0%'
- 'bowed_silk: the tightest gap in the score is 8 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'bowed_silk: the tightest gap in the score is 8 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to bowed_silk, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- best candidate clears the modelled row with 3 dB of margin but the model's own error is 12.2 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

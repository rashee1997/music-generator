# Debug autopsy - mars_war_red_dust

20261206T191610  ·  level FAIL  ·  plan solved
sources: score=/workspace/chats/bdf0bf9e20fdfb83e135ba7a/projects/mars_war_red_dust/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=11 processed stems from .cache/mix, master=out/_draft_mars_war_red_dust.wav, verdict=2026-12-06T19:12:12Z

## In question (2)
- **clicks**: 69.0 events against 0.0 -> FAILS by 69.00 tolerance units
  - 69 clustered impulse event(s) (MAD), 69 LPC frame(s); 36 event(s) rejected as a dense burst, 10 as a steep attack; max cluster span 1.497 ms
  - transient attributed to drums 100%
- **dropout**: 20.000000000000018 ms against 20.0 -> FAILS by 0.00 tolerance units
  - longest hole 20 ms (limit 20-1000 ms), floor -63.7 dBFS; 1 hole(s)
  - transient attributed to anchor 97%, drums 3%, lead 0%

## Forensics (signal level)
- **20.458s** single source: drums 100%; step 0.0580 vs threshold 0.0200 (+9.2 dB over, z 1251.8)
- **21.387s** single source: drums 100%; step 0.0629 vs threshold 0.0200 (+9.9 dB over, z 1357.0)
- **22.307s** single source: drums 100%; step 0.0577 vs threshold 0.0200 (+9.2 dB over, z 1245.4)
- **23.424s** single source: drums 100%; step 0.0526 vs threshold 0.0200 (+8.4 dB over, z 1136.1)
- **25.272s** single source: drums 100%; step 0.0524 vs threshold 0.0200 (+8.4 dB over, z 1131.4)
- **26.909s** single source: drums 100%; step 0.0646 vs threshold 0.0200 (+10.2 dB over, z 1394.6)
- **26.991s** single source: drums 100%; step 0.0593 vs threshold 0.0200 (+9.4 dB over, z 1280.2)
- **27.836s** single source: drums 100%; step 0.0643 vs threshold 0.0200 (+10.1 dB over, z 1388.1)

## Domains
ran: master, stems
advisory, never binding: 9 row(s) - section.energy, stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -69.00    -69.00
  dropout::-: -0.00    -0.00
  clipping::-: +0.00    +0.00
  stem.clipping::drums: +0.00    +0.00
  stem.clicks::drums: +0.00    +0.00
  true peak::-: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.drums -9 dB: 69 -> 0 (clears, 3 dB clear of the threshold)
- hf.drums -9 dB: 69 -> 0 (clears, 3 dB clear of the threshold)
- hf.drums -12 dB: 69 -> 0 (clears, 3 dB clear of the threshold)
- hf.drums -6 dB: 69 -> 0 (clears, 0 dB clear of the threshold)
- hf.drums -3 dB: 69 -> 13 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.drums` (drums high shelf at 5500 Hz: inst_eq["orchestral"]): drums high shelf at 5500 Hz: inst_eq["orchestral"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +47.77 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +47.77 (safety now -69.00)

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 69 vs gate 8; missing at [], extra at [28.766, 29.678, 29.688]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 1.1 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.99); gains bass 1.62, drums 1.57, horn 1.60, lead 1.62, pad 1.48, timpani 1.48, violins 1.53'
- 'event 20.458s [single source] drums 100%; step 0.0580 vs threshold 0.0200 (+9.2 dB over)'
- 'event 21.387s [single source] drums 100%; step 0.0629 vs threshold 0.0200 (+9.9 dB over)'
- 'event 22.307s [single source] drums 100%; step 0.0577 vs threshold 0.0200 (+9.2 dB over)'
- 'event 23.424s [single source] drums 100%; step 0.0526 vs threshold 0.0200 (+8.4 dB over)'
- 'event 25.272s [single source] drums 100%; step 0.0524 vs threshold 0.0200 (+8.4 dB over)'
- 'event 26.909s [single source] drums 100%; step 0.0646 vs threshold 0.0200 (+10.2 dB over)'
- 'event 26.991s [single source] drums 100%; step 0.0593 vs threshold 0.0200 (+9.4 dB over)'
- 'event 27.836s [single source] drums 100%; step 0.0643 vs threshold 0.0200 (+10.1 dB over)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (69, 74, 82, 89) -> (0, 0, 0, 0) after drums -9 dB'
- 'dropout has 1 event(s) at 0.730s; the transient is anchor 97%, drums 3%, lead 0%'
- 'drums: the tightest gap in the score is 23 ms at beat spacing 0.462 s (130 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'drums: the tightest gap in the score is 23 ms at beat spacing 0.462 s (130 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to drums, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

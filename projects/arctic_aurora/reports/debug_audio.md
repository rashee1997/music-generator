# Debug autopsy - arctic_aurora

20261130T090622  ·  level FAIL  ·  plan replay-proved
sources: score=/workspace/chats/aa69261da1f050d957c1512a/projects/arctic_aurora/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'rows.json', 'stem_gate.json', 'waveform.json'], stems=8 processed stems from .cache/mix, master=out/_draft_arctic_aurora.wav, verdict=2026-11-30T09:04:50Z

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 356 event(s) rejected as a dense burst, 48 as a steep attack; max cluster span 1.474 ms
  - transient attributed to ice 78%, lead 22%

## Forensics (signal level)
- **21.064s** single source: ice 78%, lead 22%; step 0.0336 vs threshold 0.0269 (+1.9 dB over, z 10.0)

## Domains
ran: master, stems
advisory, never binding: 31 row(s) - section.energy, stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.ice` -9.00 dB ice high shelf at 5500 Hz: inst_eq["synth:ice_glass"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.ice` -9.00 dB ice high shelf at 5500 Hz: inst_eq["synth:ice_glass"]

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  stem.clipping::ice: +0.00    +0.00
  stem.clicks::ice: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.ice -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.lead -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.ice -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.ice -6 dB, hf.lead -6 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.ice -9 dB, hf.lead -3 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.ice -6 dB, hf.lead -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.ice -9 dB, hf.lead -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.lead -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.ice` (ice high shelf at 5500 Hz: inst_eq["synth:ice_glass"]): ice high shelf at 5500 Hz: inst_eq["synth:ice_glass"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +9.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +9.00 (safety now -1.00)

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.988); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 0.6 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.99); gains choir 0.85, harp 2.57, ice 2.67, lead 2.62, low 2.62, pan 2.72, strings 2.71, timpani 2.74'
- 'event 21.064s [single source] ice 78%, lead 22%; step 0.0336 vs threshold 0.0269 (+1.9 dB over)'
- 'risk closure: the levers that move this row belong to ice, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- clearing set read from a replay through the gate's own checker, not from the linear model; the next render is the measurement

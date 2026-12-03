# Debug autopsy - antigravity_theme_after

20261203T021927  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/antigravity_theme_after/scores/antigravity_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'realism.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out/_draft_antigravity_theme_after.wav, verdict=2026-12-03T01:59:50Z

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 1 LPC frame(s); 598 event(s) rejected as a dense burst, 83 as a steep attack; max cluster span 1.497 ms
  - transient attributed to strings_theme 100%

## Forensics (signal level)
- **51.740s** single source: strings_theme 83%; step 0.0302 vs threshold 0.0200 (+3.6 dB over, z 95.9) - decomposition fit 0.25x, treat as indicative

## Domains
ran: master, stems
advisory, never binding: 16 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
- `hf.strings_theme` -12.00 dB strings_theme high shelf at 5500 Hz: inst_eq["strings_theme"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.strings_theme` -12.00 dB strings_theme high shelf at 5500 Hz: inst_eq["strings_theme"]

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  stem.clipping::strings_theme: +0.00    +0.00
  stem.clicks::strings_theme: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.strings_theme -12 dB: 1 -> 0 (clears, 1 dB clear of the threshold)
- hf.strings_theme -9 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
- hf.strings_theme -6 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
- hf.strings_theme -3 dB: 1 -> 1 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.strings_theme` (strings_theme high shelf at 5500 Hz: inst_eq["strings_theme"]): strings_theme high shelf at 5500 Hz: inst_eq["strings_theme"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +9.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +9.00 (safety now -1.00)

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.277); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 41.9 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.28); gains brass_low 2.00, cello_pulse 2.33, choir_oohs 1.56, glass_debris -0.06, harp_arp 1.72, horn_theme 2.44, organ_chords 2.20, organ_pedal -1.40, pan_clock 3.15, piano_arp 2.33, piano_theme 3.91, strings_bed 1.89, strings_theme 1.47, taiko_hits 1.21, timpani_hits 1.96, violin_runs 0.12'
- 'event 51.740s [single source] strings_theme 83%; step 0.0302 vs threshold 0.0200 (+3.6 dB over)  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (1, 1, 1, 1) -> (1, 1, 1, 0) after strings_theme -3 dB'
- 'strings_theme: the tightest gap in the score is 3750 ms at beat spacing 0.938 s (64 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'strings_theme: the tightest gap in the score is 3750 ms at beat spacing 0.938 s (64 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to strings_theme, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- best candidate clears the modelled row with 1 dB of margin but the model's own error is 41.9 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

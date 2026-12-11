# Debug autopsy - jaguar_vsco

20261211T103112  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=D:\Vasima\.agents\skills\music-generator\projects\jaguar_vsco\scores\main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'realism.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=21 processed stems from .cache/mix, master=out\_draft_jaguar_vsco.wav, verdict=2026-12-11T06:17:24Z

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 1 LPC frame(s); 230 event(s) rejected as a dense burst, 82 as a steep attack; max cluster span 1.497 ms
  - transient attributed to jag_violins_trem 100%

## Forensics (signal level)
- **52.014s** single source: jag_violins_trem 71%; step 0.0282 vs threshold 0.0200 (+3.0 dB over, z 15.9) - decomposition fit -0.01x, treat as indicative
  - under it: jag_violins_trem pitch 74 vel 50, event is +14 ms from that note's onset (written 4.0 beats)

## Domains
ran: master, stems
advisory, never binding: 42 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
- `hf.jag_violins_trem` +2.50 dB jag_violins_trem high shelf at 5500 Hz: inst_eq["jag_violins_trem"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.jag_violins_trem` -9.00 dB jag_violins_trem high shelf at 5500 Hz: inst_eq["jag_violins_trem"]

  clicks::-: -1.00 -> -0.72
  clipping::-: +0.00    +0.00
  stem.clipping::jag_violins_trem: +0.00    +0.00
  stem.clicks::jag_violins_trem: +0.00    +0.00
  loudness::-: +0.02    +0.02
  true peak::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.jag_violins_trem -9 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
- hf.jag_violins_trem -12 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.jag_violins_trem` (jag_violins_trem high shelf at 5500 Hz: inst_eq["jag_violins_trem"]): jag_violins_trem high shelf at 5500 Hz: inst_eq["jag_violins_trem"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +9.00 .. +2.50 dB within bounds -12.00 .. +2.50
  - clicks needs +9.00 (safety now -1.00)

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.025); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 47.3 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.03); gains forest_night 1.56, jag_bassdrum 0.16, jag_basses_stac 0.25, jag_basses_sus -0.60, jag_celli_legno 0.13, jag_celli_marc 0.13, jag_celli_sus 0.21, jag_conga 0.08, jag_flutes_run 0.20, jag_horns_marc -0.52, jag_horns_sus -0.58, jag_synth_cluster -0.07, jag_timpani -0.07, jag_trombones_marc 0.15, jag_trombones_sus -0.32, jag_violins_stac 0.11, jag_violins_trem 0.23'
- 'event 52.014s [single source] jag_violins_trem 71%; step 0.0282 vs threshold 0.0200 (+3.0 dB over); nearest onset jag_violins_trem p74 v50 +14 ms  (fit unreliable)'
- 'jag_violins_trem: the tightest gap in the score is 448 ms at beat spacing 0.448 s (134 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'jag_violins_trem: the tightest gap in the score is 448 ms at beat spacing 0.448 s (134 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to jag_violins_trem, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible combination clears clicks; the best set leaves it at safety -0.72. The rows that limit it have no lever here - fix those first, or change the piece rather than the knob
- best candidate clears the modelled row with 0 dB of margin but the model's own error is 47.3 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

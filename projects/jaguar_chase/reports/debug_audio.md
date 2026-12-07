# Debug autopsy - amazon-jaguar-sf2

20261207T162611  ·  level FAIL  ·  plan replay-proved
sources: score=D:\Vasima\test-sfx\amazon-jaguar-sf2\scores\chase_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=21 processed stems from .cache/mix, master=out\_draft_amazon_jaguar_sf2.wav, verdict=2026-12-07T09:30:39Z

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 167 event(s) rejected as a dense burst, 64 as a steep attack; max cluster span 1.338 ms
  - transient attributed to jag_conga 71%, jag_violins_stac 29%

## Forensics (signal level)
- **63.017s** coincident transients: jag_conga 57%, jag_violins_stac 23%; step 0.0220 vs threshold 0.0214 (+0.2 dB over, z 8.2)
  - under it: jag_conga pitch 63 vel 80, event is -2 ms from that note's onset (written 0.2 beats)
  - under it: jag_violins_stac pitch 81 vel 64, event is +17 ms from that note's onset (written 0.3 beats)

## Domains
ran: master, stems
advisory, never binding: 42 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
- `hf.jag_conga` -3.00 dB jag_conga high shelf at 5500 Hz: inst_eq["jag_conga"]
- `hf.jag_violins_stac` -3.00 dB jag_violins_stac high shelf at 5500 Hz: inst_eq["jag_violins_stac"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.jag_conga` -3.00 dB jag_conga high shelf at 5500 Hz: inst_eq["jag_conga"]
- `hf.jag_violins_stac` -3.00 dB jag_violins_stac high shelf at 5500 Hz: inst_eq["jag_violins_stac"]

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  stem.clipping::jag_violins_stac: +0.00    +0.00
  stem.clicks::jag_violins_stac: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.jag_conga -3 dB, hf.jag_violins_stac -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -3 dB, hf.jag_violins_stac -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -6 dB, hf.jag_violins_stac -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -3 dB, hf.jag_violins_stac -9 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -6 dB, hf.jag_violins_stac -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -9 dB, hf.jag_violins_stac -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -6 dB, hf.jag_violins_stac -9 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_conga -9 dB, hf.jag_violins_stac -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.jag_violins_stac` (jag_violins_stac high shelf at 5500 Hz: inst_eq["jag_violins_stac"]): jag_violins_stac high shelf at 5500 Hz: inst_eq["jag_violins_stac"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +9.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +9.00 (safety now -1.00)

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.95); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 1.4 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.95); gains forest_night 13.76, jag_bassdrum 1.20, jag_basses_stac 1.74, jag_basses_sus 1.58, jag_celli_legno 2.10, jag_celli_marc 1.75, jag_celli_sus 1.56, jag_conga 0.96, jag_flutes_run 1.35, jag_horns_marc 1.00, jag_horns_sus 1.05, jag_synth_breath 0.21, jag_synth_cluster 0.07, jag_timpani 0.86, jag_trombones_marc 1.03, jag_trombones_sus 1.01, jag_violas_stac 1.50, jag_violins_harm 1.33, jag_violins_stac 1.83, jag_violins_trem 1.52'
- 'event 63.017s [coincident transients] jag_conga 57%, jag_violins_stac 23%; step 0.0220 vs threshold 0.0214 (+0.2 dB over); nearest onset jag_conga p63 v80 -2 ms'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (1, 2, 4, 3) -> (0, 1, 0, 0) after jag_conga -3 dB, jag_bassdrum -3 dB'
- 'jag_violins_stac: the tightest gap in the score is 4 ms at beat spacing 0.448 s (134 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'jag_violins_stac: the tightest gap in the score is 4 ms at beat spacing 0.448 s (134 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to jag_violins_stac, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- clearing set read from a replay through the gate's own checker, not from the linear model; the next render is the measurement

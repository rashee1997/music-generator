# Debug autopsy - tornado_escape

20261208T182651  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=15 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T18:22:59Z

## In question (2)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 1 LPC frame(s); 79 event(s) rejected as a dense burst, 26 as a steep attack; max cluster span 1.429 ms
  - transient attributed to wail_choir 100%
- **dropout**: 714.9999999999964 ms against 20.0 -> FAILS by 34.75 tolerance units
  - longest hole 715 ms (limit 20-1000 ms), floor -71.8 dBFS; 3 hole(s)
  - transient attributed to bowed_silk 49%, lonely_reed 26%, wail_choir 15%

## Forensics (signal level)
- **84.680s** single source: wail_choir 100%; step 0.0209 vs threshold 0.0200 (+0.4 dB over, z 62.3) - decomposition fit 0.51x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (18 rows)
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.wail_choir` -12.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.wail_choir` -12.00 dB wail_choir high shelf at 5500 Hz: inst_eq["wail_choir"]

  dropout::-: -34.75    -34.75
  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  true peak::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.wail_choir -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.wail_choir -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.wail_choir -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.wail_choir -9 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.wail_choir -3 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.362); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 27.0 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.36); gains blast_trombones 0.94, bowed_silk 1.26, debris_snap 0.29, floor_shaker 1.15, gale_tremolo 1.31, glass_arp 0.94, grit_viola 1.44, gust_flutes 1.02, ice_shimmer 0.32, lonely_reed 0.98, ostinato_engine 1.32, siren_horns 0.95, snap_staccato 1.35, thunder_timpani 0.80, wail_choir 0.80'
- 'event 84.680s [single source] wail_choir 100%; step 0.0209 vs threshold 0.0200 (+0.4 dB over)  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (1, 1, 1, 1) -> (0, 0, 0, 1) after wail_choir -6 dB'
- 'dropout has 3 event(s) at 57.645s, 59.670s, 85.135s; the transient is bowed_silk 49%, lonely_reed 26%, wail_choir 15%'

## Solver
- best candidate clears the modelled row with 3 dB of margin but the model's own error is 27.0 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

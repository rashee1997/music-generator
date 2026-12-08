# Debug autopsy - tornado_escape

20261208T192131  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T19:17:38Z

## In question (3)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 631 event(s) rejected as a dense burst, 129 as a steep attack; max cluster span 1.497 ms
  - transient attributed to bowed_silk 100%
- **dropout**: 800.0000000000043 ms against 20.0 -> FAILS by 39.00 tolerance units
  - longest hole 800 ms (limit 20-1000 ms), floor -74.3 dBFS; 5 hole(s)
  - transient attributed to wail_choir 58%, bowed_silk 37%, ice_shimmer 2%
- **tempo.audio**: 14.692058941334636 BPM against 2.88 -> FAILS by 11.81 tolerance units
  - measured 129.3 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.7x the median); beat tracker said 139.7; four-quarter drift 78.5 BPM reported, not decisive

## Forensics (signal level)
- **53.816s** single source: bowed_silk 94%; step 0.0208 vs threshold 0.0200 (+0.3 dB over, z 28.5) - decomposition fit 0.6x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (18 rows)
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.bowed_silk` -3.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["bowed_silk"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.bowed_silk` -3.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["bowed_silk"]

  dropout::-: -39.00    -39.00
  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.bowed_silk -3 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -6 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.673); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 23.4 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.67); gains blast_trombones 1.59, bowed_silk 1.49, debris_snap -0.08, floor_shaker 1.03, frost_harmonics 1.41, frost_piccolo 1.29, gale_tremolo 1.59, glass_arp 1.22, grit_viola 1.72, gust_flutes 1.60, ice_shimmer 0.82, lonely_reed 1.62, ostinato_engine 1.64, siren_horns 1.52, snap_staccato 1.64, thunder_timpani 1.66, wail_choir 1.60'
- 'event 53.816s [single source] bowed_silk 94%; step 0.0208 vs threshold 0.0200 (+0.3 dB over)  (fit unreliable)'
- 'dropout has 5 event(s) at 57.585s, 59.745s, 86.025s, 86.785s; the transient is wail_choir 58%, bowed_silk 37%, ice_shimmer 2%'
- 'tempo.audio: no domain module examines this row yet'

## Solver
- best candidate clears the modelled row with 3 dB of margin but the model's own error is 23.4 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

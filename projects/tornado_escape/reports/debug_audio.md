# Debug autopsy - tornado_escape

20261208T175631  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/tornado_escape/scores/tornado_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=15 processed stems from .cache/mix, master=out/_draft_tornado_escape.wav, verdict=2026-12-08T17:36:04Z

## In question (2)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 1 LPC frame(s); 260 event(s) rejected as a dense burst, 69 as a steep attack; max cluster span 1.474 ms
  - transient attributed to bowed_silk 100%
- **dropout**: 300.0000000000003 ms against 20.0 -> FAILS by 14.00 tolerance units
  - longest hole 300 ms (limit 20-1000 ms), floor -76.4 dBFS; 20 hole(s)
  - transient attributed to floor_shaker 50%, glass_arp 30%, lonely_reed 20%

## Forensics (signal level)
- **52.993s** single source: bowed_silk 97%; step 0.0275 vs threshold 0.0200 (+2.8 dB over, z 111.5)

## Domains
ran: master
not run (nothing in question): stems (18 rows)
advisory, never binding: 18 row(s) - stem.cut, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
- `hf.bowed_silk` -9.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.bowed_silk` -9.00 dB bowed_silk high shelf at 5500 Hz: inst_eq["hybrid:bowed_silk"]

  dropout::-: -14.00    -14.00
  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.bowed_silk -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.bowed_silk -6 dB: 1 -> 0 (clears, 1 dB clear of the threshold)
- hf.bowed_silk -3 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.661); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 9.5 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.66); gains blast_trombones 2.05, bowed_silk 2.61, debris_snap 2.02, floor_shaker 2.44, gale_tremolo 2.68, glass_arp 1.97, grit_viola 2.93, gust_flutes 2.28, lonely_reed 1.00, ostinato_engine 2.70, siren_horns 2.06, snap_staccato 2.80, thunder_timpani 1.72, wail_choir 1.48'
- 'event 52.993s [single source] bowed_silk 97%; step 0.0275 vs threshold 0.0200 (+2.8 dB over)'
- 'dropout has 8 event(s) at 1.225s, 1.335s, 1.740s, 2.330s; the transient is floor_shaker 51%, glass_arp 30%, lonely_reed 20%'

## Solver
- best candidate clears the modelled row with 3 dB of margin but the model's own error is 9.5 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

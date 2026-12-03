# Debug autopsy - world_dawn_90

20261203T101442  ·  level FAIL  ·  plan replay-direction (inside model error)
sources: score=/home/user/music-generator/projects/world_dawn_90/scores/world_dawn_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=18 processed stems from .cache/mix, master=out/_draft_world_dawn_90.wav, verdict=2026-12-03T09:44:41Z

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 868 event(s) rejected as a dense burst, 89 as a steep attack; max cluster span 1.497 ms
  - transient attributed to stage_kit 100%

## Forensics (signal level)
- **88.241s** single source: stage_kit 87%; step 0.0398 vs threshold 0.0273 (+3.3 dB over, z 11.7)

## Domains
ran: master
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
- `hf.stage_kit` -9.00 dB stage_kit high shelf at 5500 Hz: inst_eq["stage_kit"]

clearing set (smallest total move that puts every judged row at zero or better):
- `hf.stage_kit` -9.00 dB stage_kit high shelf at 5500 Hz: inst_eq["stage_kit"]

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.stage_kit -9 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
- hf.stage_kit -12 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
- hf.stage_kit -3 dB: 1 -> 0 (clears, 0 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 1 event(s) exactly (decomposition R^2 0.961); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 0.3 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.96); gains accordion 1.46, bagpipe_highland 1.65, balafon 1.05, bass_groove 0.25, bodhran 2.14, brass_choir 0.77, clarinet 1.92, djembe 0.06, fiddle 2.88, harmonium 1.15, piano_stage 1.95, stage_kit 0.87, strings_swell 0.91, tabla 1.55, tuba 2.19, world_air 2.69, world_chant 2.28, world_choir 0.85'
- 'event 88.241s [single source] stage_kit 87%; step 0.0398 vs threshold 0.0273 (+3.3 dB over)'
- 'clicks: cutting the band of stage_kit is NOT monotone (replay: -3 dB -> 0 event(s), -9 dB -> 0 event(s), -12 dB -> 0 event(s), -6 dB -> 2 event(s) against 1 now): its highs set the floor the threshold is taken against, so the lever is priced at zero and the cut belongs on the part that makes the transient'

## Solver
- best candidate clears the modelled row with 0 dB of margin but the model's own error is 0.3 dB: this is a direction, not a proof, and the next render is the test (it will be recorded against this prediction)

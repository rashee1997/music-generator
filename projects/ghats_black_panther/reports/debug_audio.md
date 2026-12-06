# Debug autopsy - ghats_black_panther

20261206T105010  ·  level FAIL  ·  plan solved
sources: score=/home/user/music-generator/projects/ghats_black_panther/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=22 processed stems from .cache/mix, master=out/_draft_ghats_black_panther.wav, verdict=2026-12-06T10:38:27Z

## In question (2)
- **clicks**: 27.0 events against 0.0 -> FAILS by 27.00 tolerance units
  - 27 clustered impulse event(s) (MAD), 25 LPC frame(s); 1626 event(s) rejected as a dense burst, 68 as a steep attack; max cluster span 1.497 ms
  - transient attributed to violins_spic 66%, trombones_stac 20%, horns_stac 7%
- **tempo.audio**: 72.10766343439794 BPM against 2.88 -> FAILS by 69.23 tolerance units
  - measured 71.9 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.0x the median); beat tracker said 143.6; four-quarter drift 120.0 BPM reported, not decisive

## Forensics (signal level)
- **10.942s** mixed: violins_spic 65%; step 0.0227 vs threshold 0.0200 (+1.1 dB over, z 51.0) - decomposition fit 0.01x, treat as indicative
  - under it: violins_spic pitch 86 vel 106, event is +192 ms from that note's onset (written 0.12 beats)
- **10.952s** mixed: violins_spic 48%; step 0.0309 vs threshold 0.0200 (+3.8 dB over, z 69.4) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 86 vel 106, event is +202 ms from that note's onset (written 0.12 beats)
- **18.858s** mixed: violins_spic 38%, trombones_stac 27%; step 0.0261 vs threshold 0.0200 (+2.3 dB over, z 58.5) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 75 vel 108, event is +108 ms from that note's onset (written 0.12 beats)
- **19.453s** mixed: violins_spic 60%; step 0.0265 vs threshold 0.0200 (+2.4 dB over, z 59.4) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 99, event is +203 ms from that note's onset (written 0.12 beats)
- **20.679s** mixed: violins_spic 36%; step 0.0243 vs threshold 0.0200 (+1.7 dB over, z 54.6) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 101, event is +179 ms from that note's onset (written 0.12 beats)
- **20.691s** mixed: horns_stac 30%; step 0.0209 vs threshold 0.0200 (+0.4 dB over, z 47.0) - decomposition fit 0.0x, treat as indicative
- **21.154s** coincident transients: trombones_stac 37%, violins_spic 32%; step 0.0279 vs threshold 0.0200 (+2.9 dB over, z 62.7) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 86 vel 100, event is +154 ms from that note's onset (written 0.12 beats)
- **22.765s** coincident transients: tuba_stac 28%, trombones_stac 20%; step 0.0241 vs threshold 0.0200 (+1.6 dB over, z 54.2) - decomposition fit 0.0x, treat as indicative

## Domains
ran: master, stems
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -27.00    -27.00
  clipping::-: +0.00    +0.00
  stem.clipping::violins_spic: +0.00    +0.00
  stem.clicks::violins_spic: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.violins_spic -9 dB: 27 -> 26 (better)
- hf.violins_spic -12 dB: 27 -> 26 (better)
- hf.violins_spic -9 dB, hf.horns_stac -3 dB: 27 -> 26 (better)
- hf.violins_spic -9 dB, hf.tuba_stac -3 dB: 27 -> 26 (better)
- hf.violins_spic -9 dB, hf.tuba_stac -6 dB: 27 -> 26 (better)
- hf.violins_spic -9 dB, hf.tuba_stac -9 dB: 27 -> 26 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.violins_spic` (violins_spic high shelf at 5500 Hz: inst_eq["orch_violins_spic"]): violins_spic high shelf at 5500 Hz: inst_eq["orch_violins_spic"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +243.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +243.00 (safety now -27.00)

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 27 vs gate 8; missing at [], extra at [27.574, 36.162, 43.406]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 71.9 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.09); gains bass_drum -0.08, basses_sus -0.35, braam -1.31, cellos_trem 0.21, chenda_veekku 0.08, contact_sub -13.25, ghats_night 0.14, horns_sus 0.21, solo_spic 0.08, solo_trem 1.34, trombones_sus -0.09, tuba_stac 0.37, tuba_sus -2.68, violin_tense 0.05, violins_spic 0.17'
- 'event 10.942s [mixed] violins_spic 65%; step 0.0227 vs threshold 0.0200 (+1.1 dB over); nearest onset violins_spic p86 v106 +192 ms  (fit unreliable)'
- 'event 10.952s [mixed] violins_spic 48%; step 0.0309 vs threshold 0.0200 (+3.8 dB over); nearest onset violins_spic p86 v106 +202 ms  (fit unreliable)'
- 'event 18.858s [mixed] violins_spic 38%, trombones_stac 27%; step 0.0261 vs threshold 0.0200 (+2.3 dB over); nearest onset violins_spic p75 v108 +108 ms  (fit unreliable)'
- 'event 19.453s [mixed] violins_spic 60%; step 0.0265 vs threshold 0.0200 (+2.4 dB over); nearest onset violins_spic p82 v99 +203 ms  (fit unreliable)'
- 'event 20.679s [mixed] violins_spic 36%; step 0.0243 vs threshold 0.0200 (+1.7 dB over); nearest onset violins_spic p82 v101 +179 ms  (fit unreliable)'
- 'event 20.691s [mixed] horns_stac 30%; step 0.0209 vs threshold 0.0200 (+0.4 dB over)  (fit unreliable)'
- 'event 21.154s [coincident transients] trombones_stac 37%, violins_spic 32%; step 0.0279 vs threshold 0.0200 (+2.9 dB over); nearest onset violins_spic p86 v100 +154 ms  (fit unreliable)'
- 'event 22.765s [coincident transients] tuba_stac 28%, trombones_stac 20%; step 0.0241 vs threshold 0.0200 (+1.6 dB over)  (fit unreliable)'
- 'violins_spic: the tightest gap in the score is 54 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'violins_spic: the tightest gap in the score is 54 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to violins_spic, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

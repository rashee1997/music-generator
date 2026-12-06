# Debug autopsy - ghats_black_panther

20261206T110131  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/ghats_black_panther/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=22 processed stems from .cache/mix, master=out/_draft_ghats_black_panther.wav, verdict=2026-12-06T10:50:10Z

## In question (2)
- **clicks**: 35.0 events against 0.0 -> FAILS by 35.00 tolerance units
  - 35 clustered impulse event(s) (MAD), 30 LPC frame(s); 1519 event(s) rejected as a dense burst, 69 as a steep attack; max cluster span 1.497 ms
  - transient attributed to violins_spic 72%, trombones_stac 18%, solo_spic 6%
- **tempo.audio**: 72.11620802537702 BPM against 2.88 -> FAILS by 69.24 tolerance units
  - measured 71.9 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.2x the median); beat tracker said 143.6; four-quarter drift 120.0 BPM reported, not decisive

## Forensics (signal level)
- **7.396s** mixed: solo_spic 27%, violins_spic 21%; step 0.0224 vs threshold 0.0200 (+1.0 dB over, z 51.1) - decomposition fit -0.0x, treat as indicative
- **7.406s** mixed: trombones_stac 24%; step 0.0322 vs threshold 0.0200 (+4.1 dB over, z 73.4) - decomposition fit -0.0x, treat as indicative
- **18.858s** mixed: violins_spic 44%, trombones_stac 31%; step 0.0251 vs threshold 0.0200 (+2.0 dB over, z 57.4) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 75 vel 108, event is +108 ms from that note's onset (written 0.12 beats)
- **19.430s** single source: violins_spic 75%; step 0.0218 vs threshold 0.0200 (+0.7 dB over, z 49.7) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 99, event is +180 ms from that note's onset (written 0.12 beats)
- **19.453s** mixed: violins_spic 62%; step 0.0256 vs threshold 0.0200 (+2.2 dB over, z 58.5) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 99, event is +203 ms from that note's onset (written 0.12 beats)
- **20.108s** mixed: violins_spic 52%, trombones_stac 24%; step 0.0283 vs threshold 0.0200 (+3.0 dB over, z 64.6) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 75 vel 101, event is +108 ms from that note's onset (written 0.12 beats)
  - under it: trombones_stac pitch 62 vel 115, event is +108 ms from that note's onset (written 0.45 beats)
- **20.679s** mixed: violins_spic 38%; step 0.0237 vs threshold 0.0200 (+1.5 dB over, z 54.0) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 101, event is +179 ms from that note's onset (written 0.12 beats)
- **20.702s** mixed: violins_spic 24%, horns_stac 20%; step 0.0295 vs threshold 0.0200 (+3.4 dB over, z 67.3) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 101, event is +202 ms from that note's onset (written 0.12 beats)

## Domains
ran: master
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -35.00    -35.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.violins_spic -3 dB: 35 -> 35 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 35 vs gate 8; missing at [], extra at [21.154, 22.765, 27.574]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 72.5 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.09); gains bass_drum -0.07, basses_sus -0.34, braam -1.32, cellos_trem 0.21, contact_sub -14.29, ghats_night 0.14, horns_sus 0.20, solo_spic 0.10, solo_trem 1.33, trombones_sus -0.09, tuba_stac 0.27, tuba_sus -2.64, violin_tense 0.05, violins_spic 0.17'
- 'event 7.396s [mixed] solo_spic 27%, violins_spic 21%; step 0.0224 vs threshold 0.0200 (+1.0 dB over)  (fit unreliable)'
- 'event 7.406s [mixed] trombones_stac 24%; step 0.0322 vs threshold 0.0200 (+4.1 dB over)  (fit unreliable)'
- 'event 18.858s [mixed] violins_spic 44%, trombones_stac 31%; step 0.0251 vs threshold 0.0200 (+2.0 dB over); nearest onset violins_spic p75 v108 +108 ms  (fit unreliable)'
- 'event 19.430s [single source] violins_spic 75%; step 0.0218 vs threshold 0.0200 (+0.7 dB over); nearest onset violins_spic p82 v99 +180 ms  (fit unreliable)'
- 'event 19.453s [mixed] violins_spic 62%; step 0.0256 vs threshold 0.0200 (+2.2 dB over); nearest onset violins_spic p82 v99 +203 ms  (fit unreliable)'
- 'event 20.108s [mixed] violins_spic 52%, trombones_stac 24%; step 0.0283 vs threshold 0.0200 (+3.0 dB over); nearest onset violins_spic p75 v101 +108 ms  (fit unreliable)'
- 'event 20.679s [mixed] violins_spic 38%; step 0.0237 vs threshold 0.0200 (+1.5 dB over); nearest onset violins_spic p82 v101 +179 ms  (fit unreliable)'
- 'event 20.702s [mixed] violins_spic 24%, horns_stac 20%; step 0.0295 vs threshold 0.0200 (+3.4 dB over); nearest onset violins_spic p82 v101 +202 ms  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (35, 22, 8, 19) -> (35, 22, 7, 18) after violins_spic -3 dB'
- 'tempo.audio: no domain module examines this row yet'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

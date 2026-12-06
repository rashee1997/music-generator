# Debug autopsy - ghats_black_panther

20261206T103827  ·  level FAIL  ·  plan solved
sources: score=/home/user/music-generator/projects/ghats_black_panther/scores/main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=22 processed stems from .cache/mix, master=out/_draft_ghats_black_panther.wav, verdict=2026-12-06T10:28:04Z

## In question (2)
- **clicks**: 30.0 events against 0.0 -> FAILS by 30.00 tolerance units
  - 30 clustered impulse event(s) (MAD), 28 LPC frame(s); 1591 event(s) rejected as a dense burst, 55 as a steep attack; max cluster span 1.497 ms
  - transient attributed to violins_spic 30%, violin_tense 27%, solo_trem 16%
- **tempo.audio**: 72.10170276620721 BPM against 2.88 -> FAILS by 69.22 tolerance units
  - measured 71.9 BPM vs 144.0 (tolerance 2.9) from the onset-envelope autocorrelation (peak 4.2x the median); beat tracker said 143.6; four-quarter drift 119.7 BPM reported, not decisive

## Forensics (signal level)
- **14.281s** mixed: violins_spic 56%; step 0.0307 vs threshold 0.0200 (+3.7 dB over, z 68.7) - decomposition fit 0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 107, event is +31 ms from that note's onset (written 0.12 beats)
- **15.746s** mixed: violin_tense 49%, violins_spic 31%; step 0.0247 vs threshold 0.0200 (+1.8 dB over, z 55.2) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 86 vel 106, event is -4 ms from that note's onset (written 0.12 beats)
  - under it: violin_tense pitch 93 vel 71, event is +121 ms from that note's onset (written 0.25 beats)
- **17.417s** single source: solo_trem 86%; step 0.0244 vs threshold 0.0200 (+1.7 dB over, z 54.7) - decomposition fit -0.04x, treat as indicative
- **18.862s** coincident transients: snare 44%, trombones_stac 24%; step 0.0260 vs threshold 0.0200 (+2.3 dB over, z 58.2) - decomposition fit 0.0x, treat as indicative
  - under it: snare pitch 60 vel 94, event is +112 ms from that note's onset (written 0.2 beats)
- **19.429s** single source: violins_spic 70%; step 0.0220 vs threshold 0.0200 (+0.8 dB over, z 49.2) - decomposition fit -0.0x, treat as indicative
  - under it: violins_spic pitch 82 vel 100, event is +179 ms from that note's onset (written 0.12 beats)
- **19.451s** mixed: solo_spic 30%, tuba_stac 23%; step 0.0278 vs threshold 0.0200 (+2.9 dB over, z 62.3) - decomposition fit 0.0x, treat as indicative
- **20.683s** coincident transients: violin_tense 36%, trombones_stac 24%; step 0.0236 vs threshold 0.0200 (+1.4 dB over, z 52.7) - decomposition fit 0.0x, treat as indicative
- **20.706s** mixed: violin_tense 57%; step 0.0289 vs threshold 0.0200 (+3.2 dB over, z 64.7) - decomposition fit 0.0x, treat as indicative

## Domains
ran: master, stems
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -30.00    -30.00
  clipping::-: +0.00    +0.00
  stem.clipping::solo_trem: +0.00    +0.00
  stem.clicks::solo_trem: +0.00    +0.00
  stem.clipping::trombones_stac: +0.00    +0.00
  stem.clicks::trombones_stac: +0.00    +0.00

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.violins_spic -6 dB, hf.trombones_stac -6 dB: 30 -> 27 (better)
- hf.violins_spic -6 dB, hf.trombones_stac -9 dB: 30 -> 27 (better)
- hf.violins_spic -9 dB, hf.trombones_stac -6 dB: 30 -> 27 (better)
- hf.violins_spic -9 dB, hf.solo_trem -9 dB: 30 -> 27 (better)
- hf.violins_spic -9 dB, hf.trombones_stac -9 dB: 30 -> 27 (better)
- hf.violins_spic -9 dB: 30 -> 28 (better)
- hf.violins_spic -3 dB, hf.trombones_stac -6 dB: 30 -> 28 (better)
- hf.violins_spic -6 dB, hf.trombones_stac -3 dB: 30 -> 28 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.violins_spic` (violins_spic high shelf at 5500 Hz: inst_eq["orch_violins_spic"]): violins_spic high shelf at 5500 Hz: inst_eq["orch_violins_spic"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +270.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +270.00 (safety now -30.00)
- `hf.solo_trem` (solo_trem high shelf at 5500 Hz: inst_eq["orch_violin_solo_trem"]): solo_trem high shelf at 5500 Hz: inst_eq["orch_violin_solo_trem"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +270.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +270.00 (safety now -30.00)
- `hf.trombones_stac` (trombones_stac high shelf at 5500 Hz: inst_eq["orch_trombones_stac"]): trombones_stac high shelf at 5500 Hz: inst_eq["orch_trombones_stac"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +270.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +270.00 (safety now -30.00)

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 30 vs gate 8; missing at [], extra at [21.143, 21.725, 21.736]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 74.9 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.09); gains bass_drum -0.08, basses_sus -0.55, braam -0.09, cellos_trem 0.07, chenda_veekku 0.08, contact_sub 4.17, ghats_night 0.13, horns_sus 0.62, solo_spic 0.12, solo_trem 1.31, tuba_stac 0.23, tuba_sus -2.03, violin_tense -0.11, violins_spic 0.15'
- 'event 14.281s [mixed] violins_spic 56%; step 0.0307 vs threshold 0.0200 (+3.7 dB over); nearest onset violins_spic p82 v107 +31 ms  (fit unreliable)'
- 'event 15.746s [mixed] violin_tense 49%, violins_spic 31%; step 0.0247 vs threshold 0.0200 (+1.8 dB over); nearest onset violins_spic p86 v106 -4 ms  (fit unreliable)'
- 'event 17.417s [single source] solo_trem 86%; step 0.0244 vs threshold 0.0200 (+1.7 dB over)  (fit unreliable)'
- 'event 18.862s [coincident transients] snare 44%, trombones_stac 24%; step 0.0260 vs threshold 0.0200 (+2.3 dB over); nearest onset snare p60 v94 +112 ms  (fit unreliable)'
- 'event 19.429s [single source] violins_spic 70%; step 0.0220 vs threshold 0.0200 (+0.8 dB over); nearest onset violins_spic p82 v100 +179 ms  (fit unreliable)'
- 'event 19.451s [mixed] solo_spic 30%, tuba_stac 23%; step 0.0278 vs threshold 0.0200 (+2.9 dB over)  (fit unreliable)'
- 'event 20.683s [coincident transients] violin_tense 36%, trombones_stac 24%; step 0.0236 vs threshold 0.0200 (+1.4 dB over)  (fit unreliable)'
- 'event 20.706s [mixed] violin_tense 57%; step 0.0289 vs threshold 0.0200 (+3.2 dB over)  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (30, 15, 14, 16) -> (29, 13, 14, 16) after violins_spic -3 dB, solo_trem -3 dB'
- 'solo_trem: the tightest gap in the score is 7350 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'trombones_stac: the tightest gap in the score is 21 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'violins_spic: the tightest gap in the score is 54 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'solo_trem: the tightest gap in the score is 7350 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'trombones_stac: the tightest gap in the score is 21 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'violins_spic: the tightest gap in the score is 54 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'tempo.audio: no domain module examines this row yet'
- 'risk closure: the levers that move this row belong to solo_trem, trombones_stac, violins_spic, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

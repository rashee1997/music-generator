# Debug autopsy - panther_igapo

20261206T075511  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/panther_igapo/scores/eyes_in_the_igapo_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=29 processed stems from .cache/mix, master=out/_draft_panther_igapo.wav, verdict=2026-12-06T07:38:02Z

## In question (1)
- **clicks**: 5.0 events against 0.0 -> FAILS by 5.00 tolerance units
  - 5 clustered impulse event(s) (MAD), 4 LPC frame(s); 812 event(s) rejected as a dense burst, 102 as a steep attack; max cluster span 1.474 ms
  - transient attributed to violins_trem 61%, igapo_night 31%, violin_tense 8%

## Forensics (signal level)
- **74.990s** mixed: violins_trem 62%; step 0.0214 vs threshold 0.0200 (+0.6 dB over, z 59.2) - decomposition fit -0.0x, treat as indicative
- **82.457s** mixed: violins_trem 60%; step 0.0212 vs threshold 0.0200 (+0.5 dB over, z 58.5) - decomposition fit 0.0x, treat as indicative
- **87.438s** mixed: violins_trem 34%, violin_tense 25%; step 0.0229 vs threshold 0.0200 (+1.2 dB over, z 63.2) - decomposition fit -0.0x, treat as indicative
- **94.946s** mixed: violins_trem 47%, igapo_night 34%; step 0.0282 vs threshold 0.0200 (+3.0 dB over, z 77.9) - decomposition fit 0.0x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note
- **96.380s** mixed: igapo_night 69%; step 0.0283 vs threshold 0.0200 (+3.0 dB over, z 78.1) - decomposition fit 0.0x, treat as indicative
  - under it: igapo_night is a continuous bed with no onset, so the step is in its texture, not on a note

## Domains
ran: master
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -5.00    -5.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  true peak::-: +0.03    +0.03
  master.dc::-: +0.10    +0.10

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
clicks - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 5 event(s) exactly (decomposition R^2 0.049); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 49.1 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.05); gains bass_drum -0.10, basses_spic -0.07, basses_sus -0.23, braam -0.69, cellos_sus -2.86, contact_sub 0.96, eye_shine 0.24, horns_sus -0.17, igapo_night 1.48, log_drums -0.08, manguare 0.08, manguare_far -0.48, manguare_low -2.23, piano_cell 1.02, piano_lead 0.06, solo_spic -0.21, solo_trem 1.02, trombones_sus 0.20, tuba_stac -0.86, tuba_sus -0.94, violin_tense 0.23, violins_spic 0.13, violins_trem 0.07'
- 'event 74.990s [mixed] violins_trem 62%; step 0.0214 vs threshold 0.0200 (+0.6 dB over)  (fit unreliable)'
- 'event 82.457s [mixed] violins_trem 60%; step 0.0212 vs threshold 0.0200 (+0.5 dB over)  (fit unreliable)'
- 'event 87.438s [mixed] violins_trem 34%, violin_tense 25%; step 0.0229 vs threshold 0.0200 (+1.2 dB over)  (fit unreliable)'
- 'event 94.946s [mixed] violins_trem 47%, igapo_night 34%; step 0.0282 vs threshold 0.0200 (+3.0 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'
- 'event 96.380s [mixed] igapo_night 69%; step 0.0283 vs threshold 0.0200 (+3.0 dB over); nearest onset igapo_night pNone vNone +0 ms  (fit unreliable)'


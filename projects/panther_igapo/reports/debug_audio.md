# Debug autopsy - panther_igapo

20261206T080852  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/panther_igapo/scores/eyes_in_the_igapo_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'rca.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=29 processed stems from .cache/mix, master=out/_draft_panther_igapo.wav, verdict=2026-12-06T07:58:57Z

## In question (2)
- **clicks**: 8.0 events against 0.0 -> FAILS by 8.00 tolerance units
  - 8 clustered impulse event(s) (MAD), 8 LPC frame(s); 164 event(s) rejected as a dense burst, 3 as a steep attack; max cluster span 0.181 ms
  - transient attributed to violins_trem 36%, violins_spic 33%, tuba_stac 13%
- **dropout**: 30.00000000000003 ms against 20.0 -> FAILS by 0.50 tolerance units
  - longest hole 30 ms (limit 20-1000 ms), floor -67.7 dBFS; 4 hole(s)
  - transient attributed to igapo_night 100%, violin_tense 0%, manguare 0%

## Forensics (signal level)
- **72.518s** mixed: violins_trem 54%; step 0.0208 vs threshold 0.0200 (+0.3 dB over, z 212.5) - decomposition fit -0.0x, treat as indicative
- **77.447s** mixed: violins_trem 55%; step 0.0228 vs threshold 0.0200 (+1.1 dB over, z 232.8) - decomposition fit -0.0x, treat as indicative
- **91.343s** single source: violins_spic 81%; step 0.0203 vs threshold 0.0200 (+0.1 dB over, z 207.5) - decomposition fit -0.0x, treat as indicative
- **93.137s** mixed: violins_trem 52%; step 0.0219 vs threshold 0.0200 (+0.8 dB over, z 223.4) - decomposition fit 0.0x, treat as indicative
- **93.891s** mixed: violins_spic 64%; step 0.0229 vs threshold 0.0200 (+1.2 dB over, z 234.0) - decomposition fit 0.0x, treat as indicative
- **94.951s** mixed: tuba_stac 36%; step 0.0281 vs threshold 0.0200 (+3.0 dB over, z 286.9) - decomposition fit 0.0x, treat as indicative
- **96.380s** mixed: bass_drum 23%, tuba_stac 22%; step 0.0224 vs threshold 0.0200 (+1.0 dB over, z 228.8) - decomposition fit -0.0x, treat as indicative
- **97.491s** mixed: horns_stac 55%; step 0.0218 vs threshold 0.0200 (+0.8 dB over, z 222.9) - decomposition fit -0.0x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (32 rows)
advisory, never binding: 32 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -8.00    -8.00
  dropout::-: -0.50    -0.50
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  true peak::-: +0.05    +0.05

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Closed rows
clicks, dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- "clicks: sham replay (no change) reproduces the gate's 8 event(s) exactly (decomposition R^2 0.117); counterfactuals below are priced on a model that passes its own test"
- "clicks: model resolution 73.6 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.12); gains bass_drum -0.06, basses_sus -0.10, braam 1.33, cellos_sus -0.46, cellos_trem -0.09, contact_sub 1.24, hand_drums -0.06, horns_sus -0.26, igapo_night 0.16, log_drums -0.06, manguare -2.48, manguare_far -0.07, manguare_low -0.48, piano_cell -0.99, solo_spic -0.25, solo_trem 0.98, trombones_sus 0.13, tuba_stac -0.40, tuba_sus -0.13, violin_tense 0.18, violins_spic 0.12, violins_trem 0.06'
- 'event 72.518s [mixed] violins_trem 54%; step 0.0208 vs threshold 0.0200 (+0.3 dB over)  (fit unreliable)'
- 'event 77.447s [mixed] violins_trem 55%; step 0.0228 vs threshold 0.0200 (+1.1 dB over)  (fit unreliable)'
- 'event 91.343s [single source] violins_spic 81%; step 0.0203 vs threshold 0.0200 (+0.1 dB over)  (fit unreliable)'
- 'event 93.137s [mixed] violins_trem 52%; step 0.0219 vs threshold 0.0200 (+0.8 dB over)  (fit unreliable)'
- 'event 93.891s [mixed] violins_spic 64%; step 0.0229 vs threshold 0.0200 (+1.2 dB over)  (fit unreliable)'
- 'event 94.951s [mixed] tuba_stac 36%; step 0.0281 vs threshold 0.0200 (+3.0 dB over)  (fit unreliable)'
- 'event 96.380s [mixed] bass_drum 23%, tuba_stac 22%; step 0.0224 vs threshold 0.0200 (+1.0 dB over)  (fit unreliable)'
- 'event 97.491s [mixed] horns_stac 55%; step 0.0218 vs threshold 0.0200 (+0.8 dB over)  (fit unreliable)'
- 'dropout has 4 event(s) at 0.300s, 0.365s, 0.420s, 0.475s; the transient is igapo_night 100%, violin_tense 0%, manguare 0%'


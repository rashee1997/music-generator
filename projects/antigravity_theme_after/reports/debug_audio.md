# Debug autopsy - antigravity_theme_after

20261203T065547  ·  level FAIL  ·  plan nothing to move
sources: score=/home/user/music-generator/projects/antigravity_theme_after/scores/antigravity_score.json, gate_data=['attempts.json', 'emotion.json', 'feedback.json', 'level.json', 'rca.json', 'realism.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=17 processed stems from .cache/mix, master=out/antigravity_theme_after.wav, verdict=2026-12-03T06:39:17Z, drift=the presets or score changed after this master was rendered: presets/instruments/brass_low.json, presets/instruments/cello_pulse.json, presets/instruments/debris_harp.json, presets/instruments/harp_arp.json - the autopsy describes the previous mix until you re-render
**inputs changed after this render** (presets/instruments/brass_low.json, presets/instruments/cello_pulse.json, presets/instruments/debris_harp.json, presets/instruments/harp_arp.json, presets/instruments/horn_theme.json, presets/instruments/organ_chords.json): the rows and stems below describe the previous mix, so no proposal is settled and a lever read from the presets may already be applied

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 316 event(s) rejected as a dense burst, 110 as a steep attack; max cluster span 1.429 ms
  - transient attributed to strings_theme 100%

## Forensics (signal level)
- **96.273s** mixed: strings_theme 37%; step 0.0240 vs threshold 0.0200 (+1.6 dB over, z 85.5) - decomposition fit 0.0x, treat as indicative

## Domains
ran: master
not run (nothing in question): stems (16 rows)
advisory, never binding: 16 row(s) - stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  true peak::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.strings_theme -3 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.strings_theme -6 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.strings_theme -9 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
- hf.strings_theme -12 dB: 1 -> 0 (clears, 3 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 0 vs gate 1; missing at [96.2725], extra at []): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 73.8 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.00); gains brass_low 0.28, cello_pulse 0.10, choir_oohs 0.96, glass_debris -0.05, harp_arp 0.33, horn_theme 0.07, organ_chords 0.86, organ_pedal 3.61, pan_clock 3.85, piano_arp -0.56, piano_theme 0.11, taiko_hits 1.28'
- 'event 96.273s [mixed] strings_theme 37%; step 0.0240 vs threshold 0.0200 (+1.6 dB over)  (fit unreliable)'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

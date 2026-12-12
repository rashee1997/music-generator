# Debug autopsy - jaguar_vsco

20261211T201055  ·  level FAIL  ·  plan nothing to move
sources: score=D:\Vasima\.agents\skills\music-generator\projects\jaguar_vsco\scores\main_score.json, gate_data=['emotion.json', 'feedback.json', 'level.json', 'realism.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=21 processed stems from .cache/mix, master=out\jaguar_vsco.wav, verdict=2026-12-11T15:56:37Z, drift=the presets or score changed after this master was rendered: presets\environments\amazon_night_forest.json, presets\mix\amazon_jaguar__vsco_mix.json, presets\spaces\amazon_jaguar__vsco_room.json, scores\main_score.json - the autopsy describes the previous mix until you re-render
**inputs changed after this render** (presets\environments\amazon_night_forest.json, presets\mix\amazon_jaguar__vsco_mix.json, presets\spaces\amazon_jaguar__vsco_room.json, scores\main_score.json): the rows and stems below describe the previous mix, so no proposal is settled and a lever read from the presets may already be applied

## In question (1)
- **clicks**: 1.0 events against 0.0 -> FAILS by 1.00 tolerance units
  - 1 clustered impulse event(s) (MAD), 0 LPC frame(s); 52 event(s) rejected as a dense burst, 38 as a steep attack; max cluster span 1.497 ms
  - transient attributed to forest_night/insect_wall_high 41%, jag_violins_trem 38%, forest_night/insect_wall_low 21%

## Forensics (signal level)
- **10.056s** mixed: forest_night/insect_wall_high 39%, jag_violins_trem 36%, forest_night/insect_wall_low 20%; step 0.0086 vs threshold 0.0200 (-7.4 dB over, z 5.2) - decomposition fit -0.06x, treat as indicative
  - under it: forest_night is a continuous bed with no onset, so the step is in its texture, not on a note
    - impulsive layer in its preset: `canopy_drips` (impulse_cluster, -35.0 dB, 2.0 events/s) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `owl_calls` (fm_chirp_cluster, -39.0 dB, 0.08 events/s) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `bamboo_rat` (impulse_cluster, -40.0 dB, 0.05 events/s) - a candidate for the transient, not a measurement
    - impulsive layer in its preset: `far_bird` (fm_chirp_cluster, -37.0 dB, 0.12 events/s) - a candidate for the transient, not a measurement
  - under it: jag_violins_trem pitch 81 vel 68, event is +56 ms from that note's onset (written 4.0 beats)

## Domains
ran: master
not run (nothing in question): stems (94 rows)
advisory, never binding: 94 row(s) - stem.cut, stem.dc, stem.dropout, stem.edge, stem.flatness, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -1.00    -1.00
  clipping::-: +0.00    +0.00
  loudness::-: +0.02    +0.02
  end.abrupt::-: +0.02    +0.02
  master.dc::-: +0.10    +0.10
  true peak::-: +0.40    +0.40

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- layer.forest_night.insect_wall_high -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_violins_trem -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- layer.forest_night.insect_wall_low -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- layer.forest_night.insect_wall_high -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- hf.jag_violins_trem -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- layer.forest_night.insect_wall_low -6 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- layer.forest_night.insect_wall_high -3 dB, hf.jag_violins_trem -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
- layer.forest_night.insect_wall_high -3 dB, layer.forest_night.insect_wall_low -3 dB: 1 -> 0 (clears, 2 dB clear of the threshold)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
none found in the levers this project declares

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 0 vs gate 1; missing at [10.0581], extra at []): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 51.3 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.03); gains forest_night 1.44, jag_bassdrum -0.30, jag_basses_stac 0.86, jag_basses_sus 0.51, jag_celli_legno 0.11, jag_celli_marc -0.13, jag_celli_sus 0.11, jag_conga -0.11, jag_flutes_run -0.05, jag_horns_marc 0.43, jag_horns_sus -0.54, jag_synth_drone 0.06, jag_timpani -0.23, jag_trombones_marc -1.06, jag_trombones_sus -4.26, jag_violas_stac 0.53, jag_violins_trem 0.11'
- 'event 10.056s [mixed] forest_night/insect_wall_high 39%, jag_violins_trem 36%, forest_night/insect_wall_low 20%; step 0.0086 vs threshold 0.0200 (-7.4 dB over); nearest onset forest_night pNone vNone +0 ms  (fit unreliable)'

## Solver
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan

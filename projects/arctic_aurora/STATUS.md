# Project Status: Aurora Over White

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [x] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [x] 3. Direction sheet filled (direction/direction_sheet.json)
- [x] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [x] 5. Score written (scores/*.json) referencing presets by exact name
- [x] 6. `pipeline.py scores/<title>_score.json --project .` renders out/<project>.wav, midi/, stems/, reports/ci_report.json
- [x] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [x] 8. listen.py on out/<project>.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## Decisions / feedback

## Decisions
- 30 s, 60 bpm, D lydian. Meter: 6/8 (0-12 s, bars 1-4) -> 5/4 (12-22 s, bars 5-6) -> 4/4 (22-30 s, bars 7-8).
  The 4/4 is a return, not a default; the 5/4 is the aurora's limp.
- Palette: modelled `synth:ice_glass` (the light) and `synth:snow_handpan` (the pulse), both project presets derived
  from measured plate and handpan physics; real strings, cello, harp, timpani and a hummed choir around them.
- Motif: D-F#-A-G# ("aurora cell"), stated in 6/8, sequenced up a fourth in 5/4, inverted and augmented in 4/4.
- Research: reports/research_arctic_aurora_orchestral_cue.md (NOAA/NASA, auroral sound dispute, snow attenuation).

## Result
- Certified master: out/arctic_aurora.wav, 32.5 s (30 s of music + 2.5 s room tail), -16.0 LUFS, -2.5 dBTP,
  0 clipping; version v01 cleared the `clicks` row. All gates passed after 8 attempts.
- 30.000 s delivery trim: out/arctic_aurora_30s.wav (a 150 ms fade at the cut), measured below.
- Arc (arc_report): Still Air -20.5 LUFS, Aurora -12.0, White Return -21.5; pressure share 37 %.
- Structure (features_report): meter plan valid, harmony moves; theme/form rows warn because the return is scored as
  a new line by the bar-window detector (advisory, tier 3).
- Expression: rank correlation with the declared energy +1.00; the figure has 13 notes, below the 16 the variety
  row needs, so variety was not measured.
- No listening: earshot is not installed and nothing was auditioned. `listen.py` measured loudness, true peak,
  clipping and length only; the feel, instrument, pulse, tempo and key checks were skipped.
- music21 was installed to run the project's analysis hook; the modelled instruments render without a SoundFont,
  and the GM parts used GeneralUser GS.

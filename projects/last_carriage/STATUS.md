# Project Status: Last Carriage

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [ ] 1b. Plan approved by the person (direction/plan.json, references/workflow/intake.md): their words, or their words
      asking to skip it (`plan_gate.py approve | skip`); then the piano sketch and their verdict (`sketch.py`, step 4.9a)
- [ ] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [ ] 3. Direction sheet filled (direction/direction_sheet.json)
- [ ] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [ ] 5. Score written (scores/*.json) referencing presets by exact name
- [ ] 6. `pipeline.py scores/<title>_score.json --project .` renders out/<project>.wav, midi/, stems/, reports/ci_report.json
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/<project>.wav; deliver


## Lessons first (step 0)
Applied lesson ids: E07, E20, E26 (choir layers: narrow formant_scale 1.05/0.92, wide velocity steps, ragged entries), E25 (timpani model MIDI >= 38; VSCO celli bow lead-in vs stem.edge: ask the user before any relax), A06 (meter chosen, not inherited).
Backends: VSCO 2 CE SFZ (recorded_wet, CC0, rendered by the Rust sampler sfz_core: no prebuilt sfizz_render exists for linux, the Rust engine is the default); hybrid: presets (model + SF2/SFZ layer); synth: models; vocal engine for the choir and solo voice; GM SF2 only as a fallback/layer.
listen.py: measurement only (earshot not installed) - nothing in this project is heard by ears.
Research: reports/research_hybrid_action_train_fight.md (KB ids cinematic-hybrid-scoring, tension-orchestration, psychoacoustic-genre + web sources; TinyFish unavailable, ordinary web search used).

## Draft casting (shown to the person with the plan; final after approval)
Tempo 136 BPM in 4/4 (rail-joint rate at ~98 km/h on 12 m rail), 51 bars = 90.0 s. Register lanes so nothing clashes:
| # | Part | Backend | Kind | Lane |
|---|---|---|---|---|
| 1 | rail clock (wheel ticks) | hybrid:rail_marimba | invented | C5-C6, short |
| 2 | heartbeat pulse | hybrid:hybrid_pulse | invented hybrid | D3 eighths, gated |
| 3 | low string engine | VSCO celli+basses spiccato | natural | D2-A3 |
| 4 | high strings (endless rise, tremolo clusters) | hybrid:hollywood_strings | hybrid | G4-A6 |
| 5 | survivors' call | hybrid:hollywood_brass | hybrid | F3-D5 |
| 6 | low brass stabs | VSCO trombones + tuba | natural | D2-A3, on hits only |
| 7 | BRAAM | hybrid:braam | invented | 4 turning points |
| 8 | impacts + sub drop | hybrid:trailer_impact | invented | hits |
| 9 | risers | hybrid:riser | invented | into the twists |
| 10 | the dead (one scraped note) | hybrid:glass_cello | invented | G#3 sliding up |
| 11 | drum ensemble | hybrid:epic_percussion_ensemble | hybrid | percussion |
| 12 | timpani | synth:timpani | modelled natural | D2/G#2 pedal rolls |
| 13 | low piano | VSCO keys | natural | D1-D2, lights-out only |
| 14 | sub bass | synth sub (GM fallback layer) | electronic | D1-D2, the one low-end owner |
| 15 | breathing choir | hybrid:breath_choir | invented | lights-out |
| V1 | full choir | vocal engine classical_choir + powerful | voices | A3-A5, last stand |
| V2 | solo voice | vocal engine bulgarian_chant + cinematic | voice | D5-A5, the hook |
Rejected vocal casting: gregorian_monastic (too ritual/static for a fight; the brief needs a cry, not a chant).

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## fx_plan (mandatory, CHECKLIST.md 4.9g)
TODO: one line per stem x section - the treatment (project chain in presets/fx/, start_s/end_s from the sheet's sections/hits)
or `dry` with a `why`. A shipped chain is a starting point to copy, rename, retime and restate, never to place verbatim.
- TODO: <stem> / <section>: <project_chain> @ <start_s>-<end_s>s; why: <the section's job>
- TODO: <stem> / <section>: dry; why: <recorded_wet room already on the sample / one corrective law already covers it / ...>

## Decisions / feedback

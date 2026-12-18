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
Sections (s): clock 0-12.35, fight 12.35-38.60, lights out 38.60-43.01, horde 43.01-61.54, cut 61.54-63.31,
last stand 63.31-80.96, out 80.96-90.0. Hits: 12.35, 38.60, 63.31, 80.96, 87.79. Every chain below is authored for this
piece in presets/fx/ (lc_*), timed from the meter plan; none is a shipped chain. No drive or distortion anywhere (the
user asked for organic instruments); no ambience or SFX (not asked).

- rail_clock / all sections: lc_clock_steel (slap echo at a sixteenth, 0.110 s; the clock's last tick now falls on the final downbeat) @ 0-38.60 at -14 dB, 38.60-43.01 at -20 dB (the dark closes in), 43.01-end at -12 dB; why: the second axle hit thrown back off the tunnel wall. In the cut (61.54-63.31) the clock is silent, so the echo has nothing to throw.
- heartbeat / clock, lights out, out: dry; why: a heartbeat is inside the listener, a room on it would place it outside. Not playing in the other sections.
- string_engine (VSCO celli) / all sections: dry; why: recorded in a hall (recorded_wet), it already carries its room, and the project space adds the stage.
- sub_bass (VSCO contrabass) / all sections: lc_sub_weight (tilt -3 dB, pivot 200 Hz) via lc_sub preset fx; why: deep clean weight under 80 Hz for the heartbeat, the 0:28 turn and the 1:03 entrance, without muddying 200-350 Hz; no second room on a recorded part.
- high_strings (hollywood_strings) / all sections: lc_strings_bite (transient +1.5 dB, air 6 kHz at -28 dB) via lc_strings preset fx; why: bow bite and rosin air so held chords and the 1:14 line do not read as a flat pad; the shared stage reverb is still enough.
- tune_horns (hollywood_brass) / fight, last stand: lc_brass_bite (transient +2 dB, air 5 kHz at -26 dB) via lc_brass preset fx; why: blown attack and rasp for the 0:15 call so it does not read as a key press; recorded horns with their room.
- tune_voice (lc_solo_voice) / horde: lc_voice_cry (mix-preset fx table) delay 0.331 s at -20 dB @ 43.01-61.54, plus air 5 kHz at -28 dB and tilt +1.5 dB @ 1800 Hz; why: the cry carries over the drums without washing, with breath and throat so it does not read as a ROMpler patch.
- voice_descant (lc_solo_descant) / last stand: lc_voice_cry delay 0.441 s at -17 dB @ 63.31-end, plus the same air and tilt; why: the descant soars above the choir, a little longer and wetter, with air at the 1:14 peak.
- choir (lc_choir) / last stand: lc_choir_air (air 4.5 kHz at -28 dB) via the mix preset fx table; why: vocal air and staggered entrances (timing 70 ms, onset 80 ms, cohesion 0.32) so the choir does not snap in as one block; the stage reverb places it.
- glass_cello (lc_glass_dead) / clock, lights out, out: lc_glass_dread reverse swell (2.4 s, -10 dB), tape wobble (0.35 Hz/22 c, 7 Hz/8 c), ring mod 37 Hz, air 4.5 kHz at -26 dB, over a new violin scrape layer (HPF 2600 Hz, attack model, sul ponticello colour) in lc_glass_dead; no pitch glide (the written A4 then G#4 move it); why: raw metallic scrape, never a smooth pad.
- trombones / fight, horde, last stand, out: lc_brass_tap (transient +2 dB attack only) via lc_trombones preset fx; why: the 0:28 and 1:03 stabs need a blown attack, not a key press; recorded brass with its hall, dry and hard.
- tuba / fight, last stand, out: lc_brass_tap (transient +2 dB attack only) via lc_tuba preset fx; why: same as trombones; low brass under a reverb clouds the sub.
- braam (lc_braam) / hits at 12.35, 63.31, 87.79: lc_braam_grit transient attack +1.5 dB, sustain +1.5 dB, air 5 kHz at -24 dB, low-pass opening 700 Hz to 5.5 kHz @ 12.35-14.0, to 6 kHz @ 63.31-65.5 and to 5 kHz @ 87.79-89.2; why: brass blooming out of a dark room with rasp, no drive.
- impacts (lc_door_impact) / hits at 12.35, 38.60, 63.31, 80.96, 87.79: lc_impact_bloom transient attack 0 dB, sustain -2 dB, dark reverb 2.2 s at -12 dB, air 5.5 kHz at -26 dB, plus a pitched shimmer wash (octave down, -14 dB) @ 80.96-83.0 (edge 60 ms) across the 1:20.8-1:21.5 seam only; why: hard front, dark bloom, and one low wash joining the last stand to the out section; the 61.54 silence gets no wash.
- riser (lc_riser) / clock (8.82-12.35), horde (55.37-61.54): lc_riser_suck low-pass 400 Hz to 9 kHz @ 8.82-12.35, 300 Hz to 12 kHz @ 55.37-61.54; cut (61.54-63.31): nothing (the reverse swell was removed, the producer heard it fill the silence); why: the endless rise, then dead air.
- drums (lc_drums) / fight, horde: lc_drums_punch transient +3 dB @ 0-63.31; last stand: slow-attack compressor 3:1 @ 63.31-80.96; out: dry after 80.96; why: clear 2+2+3 groups, then a wall in the square bar without drive.
- timpani (synth:timpani model) / all sections: dry; why: a modelled membrane with no room of its own, placed by the project's stage reverb only, so the rolls stay defined.
- low_piano (VSCO piano) / lights out, out: dry; why: one close struck instrument in the dark, already recorded in its room.
- breath (lc_breath_dark) / lights out 38.60-43.01: lc_breath_dark close damped reverb 0.9 s at -20 dB plus tremolo at one cycle per 5/4 bar (0.453 Hz), ring mod 213 Hz and tape wobble, over a violin bow layer (replacing the flute jet) in lc_breath_dark; why: string friction in the black carriage, far left at -60 deg, close to the ear.
- master / all: no mastering fx and fade_out 0.6 s (was 2.0); why: the shipped theatrical tone and limiter are enough, the dynamics between the cut and the last stand are the point, and the final chord flares (+1.5 dB automation) then chops, not fades.

## Decisions / feedback

## Credits
- VSCO 2 Community Edition, Versilian Studios LLC, CC0 1.0 (recorded strings, brass, flute, marimba, piano, percussion).
- SADIE II head-related transfer functions (H11), University of York, for the binaural render.
- FABIAN head-related transfer functions, TU Berlin, CC BY 4.0 (installed head data for the immersive cue rows).

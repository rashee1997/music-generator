# Project Status: Tenkasi Monsoon Canopy

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [x] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [x] 3. Direction sheet filled (direction/direction_sheet.json)
- [x] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [x] 5. Score written (scores/*.json) referencing presets by exact name
- [ ] 6. `pipeline.py scores/<title>_score.json --project .` renders out/<project>.wav, midi/, stems/, reports/ci_report.json
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/<project>.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## Decisions / feedback
- Lessons applied (3.0): X02 (a continuous bed must stay below the strings at 1-4 kHz: rain is -20 dB, the wind is band-limited to 120-1800 Hz and the birds sit above the instruments' body), E01 (the env track holds one note and is not harmony).
- Research (3.1-3.7): reports/research_tenkasi_santoor_tabla_idiom.md, research_tenkasi_monsoon_ambience.md, research_tenkasi_birds.md (each ends with its Decisions). Hosts for bird measurements (xeno-canto.org, archive.org, bioone.org, pmc.ncbi.nlm.nih.gov) were not reachable: every bird number is an ESTIMATE.
- Brief decisions: Megh (Sa Re Ma Pa ni = D E G A C) on D; Teental as 4/4 x4 bars at 64 bpm (1 avartan = 15 s, 6 avartans = 24 bars = 90.0 s); tihai lands on sam at beat 80 = 75.0 s; no flute, nadaswaram, bansuri, shehnai or any aerophone.
- Craft pass (4.9): hook = the first santoor note at 11.25 s over the weather; arc = mist, alap, tabla_enters, jod, jhala_tihai (peak at 75 s), release; density = 1 voice in the alap, 3 at the crest; lanes = santoor melody D4-D5, glass santoor an octave over it only in the jhala and release, tabla below, tanpura/gong floor; contrast = the alap is unmetred and the tihai is the one tight event; ending = the tonic held, the forest remaining.
- Development plan (4.9c): statement (alap, Sa Re Ma Re Sa) -> sequence (tabla_enters, jod: the cell climbs a step each bar) -> fragmentation (jhala: the fall Pa Ma Re Sa) -> unison as the tihai phrase -> return (release: glass santoor, an octave up, slower and sparser).
- Palette (4.9e): palette.py --suggest was run; every part is a custom model (7 modelled instruments + a physics-built environment), one INVENTED colour (glass santoor); the tanpura is an APPROXIMATION (jivari not modelled). Backend per part: tenkasi_santoor, tenkasi_glass_santoor, tenkasi_tabla_dayan, tenkasi_tabla_bayan, tenkasi_tanpura, tenkasi_gong, tenkasi_bowl all `synth:` (instrument/2, simulated mic array); no GM program and no SF2 plays anything.
- Environment: a biome/1 preset was tried first and measured: its rain had -26 dB below 100 Hz against -70 dB at 2-4 kHz (a rumble, not rain), so the layers engine (rain_physical on leaf, water_flow, noise_bed, stridulation_bed, animal_call) is used. Thunder was not added: the shipped thunder recipe always has a near-strike crack and the brief did not ask for it.
- Not built from a model: stroke types of the tabla (Na/Tin/Dha differ by duration, damping and velocity only, not by timbre).

## Failure log
Renders 1-7 (stem gate blocks the mix; no master exists yet).
- R1: 6 FAIL (stem.edge x4, stem.dead x2): note lengths longer than the audible ring; gong and bowl silent in sections. Fix: lengths to audible spans, strikes in every section.
- R2: 4 FAIL: santoor/monsoon/bowl did not follow the section energy at the 60 s crest. Fix: louder jhala, rising gain_curve on rain/waterfall/wind, bowl velocities by section.
- R3: 3 FAIL (bowl dropout and cut, santoor 30 ms hole). Fix: bowl notes 12 beats and overlapping.
- R4-R7: 1-2 FAIL, all on santoor in the release (stem.dropout 35-40 ms near 86 s; stem.edge: last note audible 0.8 s shorter than written). Lever tried each time: add or move the bridging strike, shorten the last note. Result: the same two rows (gate_guard: [STOP], nothing learned). rca verdict: unknown (analyzer needs the processed stem). Not relaxed; rule 20: user to decide.

- R8 (stem gate 0 FAIL after the release-strike fix; the santoor stem rows are cleared). Full gate: 97 PASS, 20 WARN, 6 FAIL, built as an uncertified draft (out/_draft_*.wav). gate_guard: STOP after 8 attempts.
  - `pattern` and `pattern.track_flags_max`: glass_santoor carries 2 repetition/flatness flags (rca: not yet read). Lever: vary its 12 notes.
  - `silence`: gap of 1 s or more at 86.8 s (under -60 dBFS), and `dropout`: 50 and 100 ms holes at 89.0 and 89.4 s. rca verdict FAULT (tail): the decay of the last sounds crosses the floor 1 s before the end. Lever: a longer final note or the bed level; not a relaxation.
  - `ambient_bed` x2: the monsoon stem drops to silence at 8.0 s, and a 5.1 dB jump at 10.5 s (limit 4.2). Lever: the environment's first seconds (gain_curve start and the first call layers), not the threshold.
  - Awaiting the user before a ninth attempt (gate_guard rule).

- R9-R10: R9 cleared the ending, the monsoon bed level (+8 dB; birds -6 dB so no call jumps more than the 4.2 dB limit) and the glass santoor (notes climb with the tihai instead of repeating a pitch); two stem.edge rows (last notes 38 and 101 ms too long) were trimmed to the measured ring in R10. **R10: 100 PASS, 17 WARN, 0 FAIL, CERTIFIED PASS** -> out/tenkasi_monsoon_canopy.wav (v01), 91.0 s (the 90 s of music plus the 1 s fade tail; the sheet says 90.0 s).
- Lessons: added in lessons/gate-stem-rows.md (stem.edge/stem.dropout on a modelled strike).

## Delivery report (9.x)
- Arc (arc_report): mist -48.8 LUFS mean, alap -31.1, tabla_enters -25.3, jod -22.3, jhala_tihai -23.8, release -38.0; integrated -24.0 LUFS (film_underscore band -30 to -22), LRA 16.9 LU. The jhala_tihai is NOT the loudest section (jod is, by 1.4 LU): the sheet's crest at 75 s is not a measured peak. Quiet stretches 0-11.5 s, 76-83 s, 83.5-90.5 s.
- Emotion trace: FLAG hit_response: no rise after the 75.0 s hit (rise +0.01 z); FLAG section_emotion: arousal rank correlation +0.43 (want 0.6), valence sign opposite in tabla_enters and jod. Audio-only valence is a weak measure. The arc and thresholds were not edited; the answer is in the music: the crest is not louder than the jod. Not fixed.
- Ears (listen.py): earshot not installed; feel, instrument, pulse, tempo and key checks skipped. NOTHING WAS AUDITIONED.
- WARNs worth reading: witek_groove_curve (syncopation index 0; a tala, not a groove), preflight.roughness_partials (19 frames, e.g. 294 vs 330 Hz santoor against tanpura at 32 s), expr.surprise_grounded on glass_santoor (36 %).
- Self-check: gate 0 FAIL yes; ears no; emotion arc filled yes (FLAGs reported, not edited).
- Honest limits: every bird, rain, waterfall and RT60 number is an ESTIMATE; the santoor is a starting-value waveguide model (one strike type, generic sympathetic ring); tanpura has no jivari; tabla strokes differ by length, damping and velocity only; glides move all partials together; no thunder.

## Failure log, render 11 (crest and release revision; NOT certified)
Score change (notes only, commit "raise the jhala/tihai crest"): jod velocities x0.8-0.88, jhala x1.15-1.3, sam strokes 0.95-0.97, gong swells at beats 72/84/90, release santoor/glass/bowl/tanpura lifted x1.25-1.6, dynamics curve [48:0.55, 64:0.95, 80:0.7, 88:0.4]. Built as an uncertified draft (out/_draft_*.wav), 2 FAIL, gate_guard [STOP]. Nothing auditioned.
- Measured gain: jhala_tihai is now the loudest section (-22.4 LUFS mean vs jod -24.1, was -23.8 vs -22.3); section.energy rho 0.94; arousal rank vs asked order +0.49 (was +0.43, want 0.6); release mean -34.2 (was -38.0).
- Not fixed: FLAG hit_response at 75.0 s (rise +0.04 z): the tihai crescendo is already loud in the 3 s before the sam, so the sam is not a rise. Quiet stretch 84-91 s remains (0-11.5 s is the mist, by design). chem.reward_arrival WARN: the hit changes the level by -5.7 dB.
- FAIL `intent.avoid` sudden_loud: tabla_dayan damped ghosts (63.5, 63.75, 67.5, 79.5 beats) to accents (64, 68, 80) jump 0.40-0.52 of velocity within a beat (limit 0.4). Cause: I scaled accents x1.18 and the sam to 0.97 but left the ghosts. rca not run (fault by the score table; the declaration stays).
- FAIL `dropout` (tier 1): 25 ms hole at 90.47 s in the master, floor -82 dBFS. Cause not measured: probably the new gong at beat 90 (d 4.0, audible to 90.24 s) and the bowl ring (to 90.78 s) crossing the floor at different times.
- Proposed next render (not applied; gate_guard stops after attempts that do not lower the count): raise the dayan ghosts to accent minus 0.36; thin the last tihai cycle (drop santoor 79/79.5 and dayan/bayan 79/79.5) so the sam follows a one-beat hush and is not a continuation; gong 80 d 3.9, 84 d 5.9, 90 d 5.0 (clears note_collision) ; a santoor tonic at beat 93 (d 3.0) to carry 84-91 s. Rule 20 does not apply: no row is relaxed.
- Environment note: this checkout had no venv; created .venv (requirements.txt) and `uv pip install --no-deps tinysoundfont` so the pipeline can run. lessons.py needs pyyaml (not installed).

## Renders 12-13 (crest and release revision) - CERTIFIED PASS, render 13
- R11 (2 FAIL, uncertified): `intent.avoid` sudden_loud (score: dayan ghost strokes x accents scaled up; adjacent written-velocity jump > 0.4) and `dropout` (rca FAULT, tail: the last bowl ring wobbled across the -82 dBFS floor 0.57 s before the end). Both were score issues; the engine check behaved as documented.
- R12 (stem gate, 2 FAIL): bowl hole 225 ms at 78.6 s (the beat-72 bowl rang out before the beat-84 bowl started; the humanizer's onset shift moved when notes were added) and santoor stem.edge (the new last note written 0.57 s longer than its ring). Fix: bowl moved to beat 83 (overlaps the earlier ring), last santoor d 3.0 -> 2.4.
- R13: **100 PASS, 19 WARN, 0 FAIL, CERTIFIED PASS** (289 s), out/tenkasi_monsoon_canopy.wav (-24.0 LUFS, -4.0 dBTP, now 92.0 s: the final bowl/santoor tonic at beat 93 carries the ending).
- Changes in the notes: jod velocities x0.8-0.88; jhala x1.15-1.3; sam strokes 0.95-0.97 after a one-beat hush (santoor 79/79.5, dayan 79/79.5, bayan 79 removed); adjacent velocity jumps clamped to 0.38; gong swells at beats 72/84/90; release santoor/glass/bowl/tanpura lifted; closing tonic bowl + santoor at beat 93.
- Arc (arc_report): mist -48.4, alap -29.8, tabla_enters -24.8, jod -24.4, jhala_tihai -22.2 (loudest, +2.2 LU over jod), release -32.2 (was -38.0); LRA 12.4 LU (was 16.9). Quiet stretches 0-11.5 s (mist, by design) and 87.5-92.0 s (the closing fade).
- Emotion: hit_response now ok (75.0 s rise +1.67 z, was +0.04). FLAG section_emotion remains: arousal rank vs the asked order +0.37 (want 0.6; was +0.43), valence opposite in tabla_enters and jod. Audio-only valence is weak; the arc and thresholds were not edited. The rank is not met: jod and tabla_enters measure low arousal for what their words ask, and the release is louder than it was. Not fixed.
- Other WARNs unchanged in kind: roughness_partials (santoor against tanpura), expr.surprise_grounded (glass santoor), witek_groove_curve (a tala), note_collision on gong. 
- Not checked: nothing was auditioned (earshot not installed); no exports (notation/MP3) were made.
- Environment: .venv created from requirements.txt (numba 0.68.1 active) plus `tinysoundfont` installed with --no-deps; lessons.py needs pyyaml (not installed).

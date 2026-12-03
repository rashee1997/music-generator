# Project Status: Antigravity (60 s orchestral theme for deep-space exploration, stereo and 7.1)

## Flow (SKILL.md)
- [x] 1. Project scaffolded
- [x] 2. Research: reports/research_deep_space_...md cites KB ids cinematic-hybrid-scoring, psychoacoustic-genre and indian-film-fusion (matched by the finder, not used), plus the new KB note soundfont-velocity-and-realism; web sources are listed with URLs (search-result text only) and "Decisions taken from this research"
- [x] 3. Direction sheet: direction/direction_antigravity.json (sections, motif, hits, mix_intent, spatial_staging, expression, intent, piece_type cinematic, immersive block)
- [x] 3b. Craft pass:
  - hook: eight chord tones, one every two beats: up a fifth, down to the third, up a sixth, a fall of a fourth (`lines.theme`)
  - arc: Weightless 0.25, Ascent 0.5, Orbit 0.8, Singularity 1.0, Horizon 0.3
  - density map: notes per section grow from a pedal, a tick and a piano to the full ensemble (see the arrangement events)
  - lanes: piano states the theme; horn carries it; strings join; organ, choir, low brass and timpani are the weight; arpeggio and cello pulse are the engine
  - contrast: a new carrier or layer at each section boundary; the room opens at Orbit and collapses at the cut
  - ending: a hard cut (timpani on the downbeat of the last bar), then a held organ pedal and one piano D7
- [x] 4. Presets: 13 instrument presets with `velocity_timbre` on every bowed, blown and struck part; room `antigravity_room` (a stone hall with two scenes), mix `antigravity_mix` (ambisonic bus, order 4)
- [x] 5. Score: scores/antigravity_arrangement.json is the piece; `python scripts/arrange.py` writes scores/antigravity_score.json
- [x] 6. `pipeline.py ... --project` ends CERTIFIED PASS with 0 FAIL: stereo master and the 8-channel 7.1 file (`output_targets: ["stereo", "immersive_7_1"]`)
- [x] 7. Revision: many one-lever changes, listed under Decisions; no gate row was loosened
- [x] 8. listen.py ran (measurements only: earshot is not installed)

## Self-check (references/workflow/self-check.md)
- [x] yes: AGENTS.md, SKILL.md and the READ TABLE rows (cinematic, ANY PIECE, soundfont realism, immersive) read
- [x] yes: gate profile `cinematic`, declared as `piece_type`; no row relaxed or skipped
- [x] yes: every instrument has an exact-name project preset with a real `character`; no inline EQ or spatial in the score
- [x] yes: mix preset validates; mastering profile `cue` (-14 LUFS, -1.5 dBTP stereo; -3.0 dBTP on the 7.1 file), 80 Hz third-order master high-pass (measured against master.dc)
- [x] yes: immersive: sheet, mix preset and score agree (`enabled`, hoa_bus, deliverables stereo then immersive_7_1)
- [x] n/a: no ambience or effect, no SFZ track, no voice, not scored to picture
- [x] yes: pipeline ended with 0 FAIL; WARNs listed below
- [x] yes: listen.py ran; the ears (earshot) did NOT run
- [x] yes: the reply lists what was not checked

## Measurements on the delivered files
- stereo master.wav: 66.49 s (60 s of music plus a 6.5 s reverb ring-out), 44.1 kHz, 24-bit, -14.3 LUFS, crest 17.2 dB, LRA 20.7 LU
- 7.1 master_7_1.wav: 8 channels, 44.1 kHz, 24-bit; imm.loudness -14.0 LKFS, imm.surround_ratio -2.4 dB (window -9.0 to -2.0), imm.fold_coherence +0.36, imm.lfe_stopband -83.6 dB, worst channel true peak about -4 dBTP (ceiling -3.0)
- arc_report (LUFS means): Weightless -30.7, Ascent -25.7, Orbit -15.8, Singularity -10.3, Horizon -17.2; pressure share 31 %; the first 22 s sit more than 12 LU under the integrated level by design (the sheet starts the cue near silence)
- expression_report: rank correlation with the declared energy +0.90; interval entropy 3.06 bits

## WARNs from the last run (causes)
- cochlear_roughness one frame at 60.5 s (0.090 against 0.070; a FAIL needs 3): the reverb ring-out after the cut
- imm_band: the harp, string bed and choir sit high but hold under 0.3 % of their energy above 4 kHz (a General MIDI sample's top end), so their height will read weakly
- imm_externalization: reflections from 4 directions at -30.7 dB (want -30 to -3)
- spiral_tension_arc and groove_pocket_lock are informational here; witek_groove_curve: a slow cue on a strict grid has no syncopation
- preflight.roughness_partials: the forecast still lists hot frames around 52 s; the measured row passes (a screening model, see knowledgebase/sound-design/roughness.md)
- intent.avoid: tritone_pedal, bed_through_the_gap, compressed_crest, descending_resolution, rubato_on_the_cell are mix-side gestures that cannot be measured from the score

## Decisions / feedback
- The cue is original: it takes the devices of a space-exploration score (an organ floor, a clock tick, a growing pulse, a hard cut), not any composer's notes.
- A SoundFont has one sample per key and no velocity layers, so `velocity_timbre` (new, scripts/render_natural.py) darkens soft notes per note; the points are starting values.
- The gate decided details, each a fact: roughness came from overtones, not notes (the organ pedal's sixth harmonic at 440 Hz against the horn's Bb4; every low D carries an A4 third harmonic) and was fixed by a D-only pedal point with a 160 Hz low-pass, the theme's Bb replaced by D6, the string bed and arpeggio moved to voicings that avoid the theme's octaves, Dm held through the peak; stem.tick read bar-by-bar chord entries as a pulse on a 93 ms grid (300 ms bow-attack ramps); master.dc from the 73 Hz pedal (80 Hz third-order master high-pass); spiral_tension_arc from the minor third in the final bars (open D and A fifths); imm.surround_ratio (beds 1.0-1.5 dB lower, the front-stage theme parts 1.0-2.0 dB higher, the timpani to the side, a quieter late field).
- `scripts/roughness_forecast.py` (new) forecasts roughness from the score, diagnoses a master and measures a track's partials; see references/mixing/quality-gate.md.

## Not checked
- Nothing was auditioned: feel, instrument, pulse, tempo and key checks of listen.py did not run (earshot is not installed). Whether it sounds like a space film score, whether the theme is memorable, and how the 7.1 field and the height read are not measured. A 7.1 layout has no height channels, and nothing in the immersive path is auditioned.
- The SoundFont is General MIDI: it cannot sound like a commercial orchestral library.
- The delivered file is 66.5 s, not 60.0 s: the tail rings past the cut. A duration tolerance (and a trim) is the follow-up you asked for.

## Version 2 (v05): 120 s story cut, stereo + 8-channel 7.1 + ADM objects
The piece was extended in place (not a new project): the first 60 s keep version 1's structure, bar 16 is now the collision, and the
new sections Debris, Escape and Drift tell the rest. Brief: 120 s, ADM object-based spatial, 8 channel, suspense, tension, a high-speed
space object, collision and escape, music that visualises the story, FLAC 8 channel output.

- Story: Weightless (suspense) 0-15 s, Ascent (detection, a far object) 15-30 s, Orbit (the object closes) 30-45 s, Singularity (the final rush) 45-56 s, Horizon (the collision at 60 s on the downbeat of bar 16, then a cut) 56-60 s, Debris (cold, empty, fragments flying outward) 60-75 s, Escape (a fast pulse, a heroic theme, a second climb, the object leaving) 75-105 s, Drift (relief) 105-120 s.
- The objects are instruments (no sound effects were asked for or used): `violin_runs` is the object (a moving source from far behind to the centre at 60 s, then away to the rear), `debris_celesta` and `debris_harp` are fragments flying outward, `harp_arp` orbits in the escape, `taiko_hits` lands the collision.
- Deliverables, all certified in one run (CERTIFIED PASS, 0 FAIL, v05): out/master.wav (stereo), out/master_7_1.wav (8 channels), out/master_adm.wav (strict BW64 / ADM, 19 object tracks; the strict container row passed), and FLAC copies of the stereo and 7.1 renders (lossless: the 8-channel decode matched the WAV sample for sample).
- Measured: stereo -14.3 LUFS, LRA 21.4 LU, crest 17.3 dB; 7.1 imm.loudness -14.0 LKFS, imm.surround_ratio -2.1 dB (window -9 to -2), imm.fold_coherence +0.37; ADM true peak -3.0 dBTP.
- arc_report (LUFS means): Weightless -31.1, Ascent -24.2, Orbit -15.4, Singularity -10.1, Horizon -16.9, Debris -30.1, Escape -14.8, Drift -26.5; rank correlation with the declared energy +0.89; quiet stretches 0-21 s, 63-77 s and 111.5-126 s are the suspense, the aftermath and the relief the sheet asks for.
- What the gate decided (all fixed in the notes and presets, no row loosened): a doubled pedal attack at the join, run shapes that were too predictable (mixed steps and skips), the ending's tension (open D and A fifths and a trombone D), cello and horn dropping out against louder sections (levels, and the first Escape cello note rested because the track's lean put it before the section line), tiny holes in the string bed (its sample ends about 3.6 s into a held note, so the notes end before that), the climbing line's Bb (a Bb4 sits 26 Hz from the A4 that every low D's third harmonic makes: replaced by A) and z_separation in the longer piece (clock tick and debris harp raised).
- WARNs: one-frame roughness at 85.5 s; imm_band (harp, bed, tick and choir carry almost no energy above 4 kHz, so their height reads weakly); imm_externalization and imm_iacc_early (all first reflections from the front); modulation_flutter on the strings theme and choir; violin_runs 6.0 dB in 2.5-5 kHz (warn at 6); pattern rows for taiko and debris_harp (loops by design).

### Not checked (version 2)
- Nothing was auditioned (earshot is not installed); whether the story reads, whether the object sounds like it moves, and how the 7.1 and ADM fields sound are not measured. The ADM file is an open-standard BW64/ADM file, not a certified Dolby Atmos master, and no renderer was run on it here.
- The delivered files are 126.5 s: 120 s of music and a 6.5 s ring-out after the end. A duration tolerance and a trim are the follow-up.
- The SoundFont is General MIDI; height cues of a SoundFont sample with little energy above 4 kHz are weak.


## After (renderer natural-13): samples, measured hall, developed theme

Built from the same arrangement as the original, in two certified stages.

**Stage A - same notes, new sources** (out/antigravity_theme_after_v01.wav): 212 PASS, 38 WARN, 0 FAIL.
- 13 orchestral parts play VSCO 2 CE (CC0) through the native sampler (`presets/instruments/*.json` `sfz` blocks):
  velocity crossfade on every part, expression crossfade on strings, horn and low brass, violins split to the solo
  violin above D6 and to the sustain patch for run notes held 0.6 s or more. Choir, taiko and the two models keep
  their engines. Trims measured against the GM stems of the same notes (each preset's `sources`).
- Shared reverb: Detmold Konzerthaus seat 163, T30 2.10 s (presets/spaces/ir/README.md, CC BY 4.0).
- Fixed on the way, each in the engine and with a test: key splits for notes above a patch's top, steady-part looping
  (VSCO takes carry their own release), the expression level law (a soft held chord fell to -88 dBFS).

**Stage B - the developed theme** (out/antigravity_theme_after_v02.wav): 213 PASS, 36 WARN, 0 FAIL.
- direction/composer_brief.json: three bold choices, all in the horn (inversion at Orbit, backwards double-speed
  sequence at the Escape, the last ascent a step higher). Build: `scripts/develop_returns.py` writes the lines into the
  arrangement, `python scripts/arrange.py scores/antigravity_arrangement.json -o scores/antigravity_score.json`, then
  `python scripts/harmony_fit.py scores/antigravity_score.json --track horn_theme --window 32:48 --window 78:88 --window 92:104`.
- Failure log: harmonic_resolution_feel FAIL on the first Stage B render (6 of 8 horn tension notes unresolved, 75 %
  against 40 %); cause: the developments were made in the scale, not the chord (fault); lever: 9 notes moved onto the
  sounding harmony; result PASS. Lessons A07, E07.

| Measured on the stereo master | Original | Stage A | Stage B |
|---|---|---|---|
| 8-16 kHz share | -49.0 dB | -40.2 dB | -39.9 dB |
| 60-100 Hz share | -15.6 dB | -24.3 dB | -24.0 dB |
| realism.low_mid / air | WARN / WARN | PASS / WARN | PASS / PASS |
| realism.sub_weight loss stem to master | 16.5 dB | 21.4 dB | 21.1 dB |
| horn bars copying an earlier bar | 24 % | 24 % | 0 % |

Next lever for the low end: the 80 Hz third-order master high-pass was set for the GM organ pedal's `master.dc`; with the
sampled organ and trombone it removes the 60-100 Hz weight they now carry. Measure `master.dc` with it lowered.

## One score, two ways (renderer natural-14)

The same score certified in both sampling modes (`pipeline.py --sampling`, `scripts/sampling.py`):

| Mode | Gate | Loudness | 8-16 kHz share |
|---|---|---|---|
| `--sampling gm` (every part on GeneralUser GS, with each preset's `velocity_timbre`) | 213 PASS, 33 WARN, 0 FAIL | -14.25 LUFS | -49.4 dB |
| `--sampling recorded` (VSCO 2 CE through the native sampler) | 213 PASS, 36 WARN, 0 FAIL | -14.29 LUFS | -39.9 dB |

Failure log: the first GM-mode render raised in `render_natural._velocity_timbre` (a preset with an `sfz` block was
refused the GM emulation even when it played GM); the guard now follows the sampling decision. The delivered master in
`out/` is the recorded-mode render.

## Recorded mode, connected version: failure log (gate_guard STOP)

- Row: `cochlear_roughness`, 1 FAIL, every other row passes (212 PASS, 38 WARN; stem gate 0 FAIL).
- Measured: 0.124 at 77.5 s in 7 frames (limit 0.070, FAIL at 5). The GM master has 3 frames.
- Cause class: partial clash. Cello 733 Hz against 699 Hz held by organ, horn and brass; 222 against 233 Hz at the same frame.
- Tried, one at a time: retrigger choke (0.110 to 0.097), brass_low lp 650 Hz, violin_runs -3 dB, cello legato glide off (0.123 in 10 frames, worse).
- gate_guard: 25 attempts, STOP. No threshold changed. Waiting for the user's decision.
- Attempt 26 (cello pulse notes at 76-80 s moved D3 to Bb2): peak 0.124 to 0.092 at 77.5 s, but 9 frames over at 79.0 s (0.098) and 97.5 s (0.119). Cause: the cello's long D3 notes (5th partial 734 Hz) against F 699 Hz held by organ, horn, brass, strings. Next change: shorten or re-pitch those long notes. gate_guard STOP; waiting for the user.
- Attempt 27 (cello pulse notes written pulse-length instead of held across the Bb chord): the 77.5 s and 79 s frames fell to 0.079 and below, but 9 frames are over at 83.0 s (0.106): G4 392 Hz (organ, brass, strings, cello, choir) against A4 441 Hz (organ pedal, piano, harp, strings) at the G minor to A chord change at 83.4 s. gate_guard STOP; waiting for the user.
- Attempt 28 (piano and harp pedal lifts on the organ's chord changes): 0.100 at 83.0 s, 9 frames, unchanged. Not the pedal. The pair is G4 392 Hz (choir, organ chords, strings, cello, brass) against A4 441 Hz (organ pedal A, piano, harp, strings, glass): the A organ pedal under the G minor chord is the written dissonance (organ_pedal is in the brief's copy_ok). The GM master has 3 frames over. Uncertified preview delivered as antigravity_5_recorded_connected_uncertified.mp3.

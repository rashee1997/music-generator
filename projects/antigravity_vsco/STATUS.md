# Project Status: Antigravity (VSCO) - the 120 s deep-space theme re-orchestrated on a recorded orchestra

Copied from projects/antigravity_theme_after (which keeps its GM render and history below, unchanged as a record).

## VSCO re-orchestration (this project)
- [x] Library: VSCO 2 CE (CC0), SFZ branch, fetched into libs/sfz/vsco2_ce (strings, brass, woodwinds, percussion, keys; git-ignored, never committed)
- [x] Every sampled part names a VSCO instrument (`sfz.instrument`), no GM fallback: organ_pedal -> organ_pedal, organ_chords -> organ (quiet),
      piano_theme/piano_arp -> piano (upright VSUpright1), harp_arp/debris_harp -> harp, horn_theme -> horn, strings_theme/violin_runs -> violins,
      strings_bed -> violas (quiet), cello_pulse -> celli (spiccato; held notes sustain), brass_low -> trombone, timpani_hits -> timpani (rolls on the roll patch),
      taiko_hits -> orch_perc bass drum (key 36: VSCO has no taiko)
- [x] choir_oohs is the vocal engine's layered choir on "oo" (presets/vocals/choir_oohs.json): VSCO has no choir; modelled singers, not samples
- [x] Kept: synth:antigravity_pan and synth:antigravity_glass (project models)
- [x] direction/notes.json: tension written per instrument. `notes_plan.py report .` measures Singularity 14% -> 100% tense, Debris 0% -> 83%;
      the calm sections are unchanged (Weightless 0%, Drift 0%)
- [x] Build order: `python ../../scripts/arrange.py scores/antigravity_arrangement.json -o scores/antigravity_base.json`, then `python ../../scripts/harmony_fit.py scores/antigravity_base.json --track horn_theme --window 32:52 --window 78.5:106.5 -o scores/antigravity_base.json` (reproduces the original score exactly), then
      `python ../../scripts/notes_plan.py build . --out scores/antigravity_score.json` (the plan's `into` keeps the arranged tracks)
- [x] composer_brief.py check passes (a new bold choice: the Singularity is a cluster, not a chord)

## "Bare mic in heavy wind" - root-cause log (renders 6-8, 2026-12-09)
The user heard render 5's draft as "recorded on a bare mic in heavy wind". Nobody here can listen: everything below is measured.

Fixed (committed, general engine/library fixes, no project names in the engine):
- [x] organ_pedal played OrganLoudPedal, whose own sample is wind noise (inter-harmonic share -10.5 dB): now `sustain_soft`
      (OrganQuietPedal, -33.9 dB). Stem noise share -10.5 -> -32.0 dB. Master moved only 2-3 dB, so not the main cause.
- [x] VSCO samples carry their recording room's low rumble (upright piano floor median 75 Hz). sfz_py `play.sub_hp` 0.5 high-passes every
      pitched voice an octave under its fundamental (4th-order Butterworth); on in vsco2_ce.json, off for the drum map.
      piano_theme 60-300 Hz floor -62 -> -79 dBFS. Lesson E16.
- [x] The modelled choir breathed `inhale_floor_db` through its 30 s rest (a -63 dBFS hiss bed from 0 s; first note at 30 s).
      `breathing.inhale_floor_hold_s` 1.5 s keeps the floor near phrases only; the choir stem now starts at 27.9 s. Lesson E17.
- [x] Engine bug found on the way: the stem cache key did not cover sfz_py.py, a library preset's `play` options or the vocal
      defaults, so a fix to them returned stale stems. All three are now in the key (tests in test_audit_render.py).

A/B on a 10 s clip (30-40 s, loudness matched to -20 LUFS; scratchpad, not committed). Flutter = 4-30 Hz amplitude
modulation of the band (wind on a microphone is this), floor = 20th-percentile inter-harmonic share:

| version | flutter 60-300 | flutter 300-1.5k | floor | >4 kHz | L/R corr |
|---|---|---|---|---|---|
| A plain SFZ stems, summed | -7.9 | -14.0 | -21.1 | -20.8 | 0.44 |
| B A + the same measured hall IR, -8 dB send | -9.0 | -15.2 | -20.8 | -21.5 | 0.41 |
| C full pipeline (draft) | -7.6 | -12.3 | -17.1 | -18.5 | 0.59 |
| D pipeline before the master chain | -7.5 | -12.3 | -16.9 | -19.0 | 0.60 |
| E per-stem chains + placement only | -6.4 | -10.0 | -18.6 | -15.7 | 0.22 |
| F pipeline without the ambisonic bus | -6.8 | -10.0 | -18.8 | -15.4 | 0.18 |

Reading: the samples and the hall are not the cause (A and B keep clean harmonic lines). The SF2-era mix processing is:
1. the per-stem chains/placement (E): +4 dB mid-band flutter, +5 dB hiss above 4 kHz, the image decorrelated to 0.2 (the "bare mic");
2. the order-4 ambisonic bus that the stereo master is decoded from (C/D vs F): smears the 60-300 Hz harmonic lines into a
   pitchless rumble and lifts the floor ~2 dB (the "wind").
The master chain changes little (C vs D).

ROOT CAUSE (found by running each chain stage on one stem): `wet_tail_gate`, the expander that runs only on recorded_wet
parts, read the raw sample instead of an envelope. Every zero crossing dropped its gain to nothing for 120 ms. Measured
on the stems (10 s at 30-40 s, 4-30 Hz flutter):

| stem | raw | old gate | fixed gate | level lost by the old gate |
|---|---|---|---|---|
| strings_bed 60-300 | -13.8 | -5.0 | -13.8 | 4.9 dB |
| piano_arp 300-1.5k | -10.3 | -2.8 | -10.3 | 6.9 dB |
| cello_pulse 300-1.5k | -2.5 | -0.8 | -2.1 | 12.4 dB |
| horn_theme 300-1.5k | -26.4 | -5.5 | -26.4 | 6.8 dB |
| organ_chords 60-300 | -21.4 | -2.5 | -21.3 | 11.7 dB |

- [x] Fixed in mix_engine/dsp_utils.py (envelope detector, smoothed gain), tone tests that fail on the old code, lesson E18.
- [x] Render 9 with the fix (draft only; Stage 6 segfaulted again). Same 10 s A/B, loudness-matched, old pipeline -> render 9:
      flutter 60-300 -7.6 -> -9.0 (plain SFZ + hall: -9.0), flutter 300-1.5k -12.3 -> -16.1 (plain: -14.0),
      floor -17.1 -> -18.9 (plain: -21.1), >4 kHz -18.5 -> -20.6 (plain: -20.8). The flutter is gone; the floor is still ~2 dB over plain.
- [ ] The ambisonic bus still smears 60-300 Hz (C vs F above); re-measure after render 9 before touching it.
- [ ] Stage 6 (gate suite) segfaults on every render since render 5 (dmesg: python3 segfault): find the module; the master is
      not certified, only drafts exist.
- [ ] listen.py has not run (earshot is not installed): nothing was heard.

## After render 9: numba fix, the vocal dynamics row, spatial separation, the hard note-to-note cut (2026-12-09)

- [x] Stage 6's segfault was a stale numba cache shipped inside site-packages/librosa, not this project's code:
      `scripts/numba_cache.py` points `NUMBA_CACHE_DIR` at a fresh repo-local directory before pipeline.py and
      quality_gate.py import numpy. Lesson E19. Stage 6 now completes (render 10).
- [x] Render 10: 2 FAIL. `spatial.z_separation` (two climax pairs 9-15 deg apart, one height) fixed in the instrument
      presets and the direction sheet (cello_pulse elevation 0 -> 25, sing_violins_cluster 14 -> 34); commit history
      above. `vocal.dynamics` on choir_oohs read 0.49 (min 0.5) though the line follows velocity by ear of the
      numbers: root cause was `performance.render_phrase`'s own measurement, not the singing - `note_rms` was taken
      from `pre_contour` (already built before the phrase arc and breath pressure) and then divided by
      `arc*press` again, putting the arc's inverse on the reading. Fixed; new test
      `tests/test_vocals_engine.py test_note_level_reading_is_not_moved_by_the_phrase_arc` fails on the old code.
      Lesson E20. The choir alone now reads 0.70-0.98 depending on the section playing.
- [x] A 20 s A/B (five parts, SF2 vs VSCO, identical notes, plain sum) found the project's "velocity clash" /
      "not clear" complaint is mostly VSCO's own setup, not the engine or the five-part arrangement: `gain_db` was
      copied from the SF2 presets onto a differently-recorded bank (a harp 6 dB too loud on SF2's scale, a trombone
      that doesn't move with velocity at all), and the slow trombone attack (552 ms) is the recorded player's swell.
      `projects/antigravity_vsco/ab_20s/README.md` and `analysis.json` have the numbers; `LISTENING_PROMPT.md` and
      a blind listening pass (X/Y/Z) by a multimodal model confirmed the balance finding and surfaced a second,
      real one below. Lesson E21. gain_db has not been re-measured and fixed project-wide yet (next step).
- [x] **Root cause of "hard transitions between two strokes" (user, and confirmed by the blind listening test on
      two independent models):** `sfz_py.py`'s CPU path - the one actually rendering here, since `sfizz_render` is
      not installed - read a note's `art` only to pick a keyswitch. It never joined two notes the way
      `sfz_render.py`'s sfizz path already does for `art: "legato"` (a softened second attack, a short pitch
      glide, the first note's tail overlapping into the second). Every legato-worthy pair in this piece was
      therefore two separate full-velocity attacks at a fixed pitch, which is exactly what both models described.
      Fixed: `sfz_py.render_track` now does its own join (same `slur_overlap_s`/`slur_glide_cents`/`slur_glide_s`/
      `slur_vel_scale` keys `sfz_render.py` uses), skipped for a staccato/marcato/pizz/tremolo/spiccato/harmonics
      patch name. New tests `tests/test_sfz_py_v2.py LegatoSlur` (4, fail on the old code). Lesson E22.
      `horn_theme`, `strings_theme` and `violin_runs` now carry `art: "legato"` on their contiguous conjunct runs
      (36/38, 26/26, 118/118 notes) so the engine's new capability is actually used; `cello_pulse` (ostinato),
      `harp_arp` (plucked, doesn't slur) and the percussion were left alone on purpose.
      `python scripts/preflight_lint.py` reports 0 FAIL on the updated score; one `orch.legato` WARN remains on
      `violin_runs` (a genuine 0.625-beat rest between two runs, under the linter's 2.0-beat "clearly a rest"
      cutoff) - advisory only, not a gate row, and the engine's own join window (0.15 s) does not bridge it.
- [ ] Not yet re-rendered with the legato join and the spatial fix together; not yet re-measured against the
      5-part A/B. gain_db has not been remeasured project-wide from the full SF2/VSCO comparison.
- [ ] listen.py has not run (earshot is not installed): nothing in this section was heard by this agent; the two
      "hard transition" diagnoses above are two different multimodal models' listening, read and acted on, not this
      agent's own hearing.

# Earlier history (copied from antigravity_theme_after)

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


## After: developed theme, measured hall, General MIDI SoundFont (renderer natural-18)

What this version keeps from the work on the "after" cue:
- the composer brief (`direction/composer_brief.json`), checked on every render by `preflight.composer_brief`;
- the developed theme (`scripts/develop_returns.py`, `harmony_fit` landing each development on the harmony under it);
- the measured Detmold Konzerthaus as the room (`presets/spaces/antigravity_room.json`, `room.ir`);
- the General MIDI SoundFont for every orchestral part, with the family and `velocity_timbre` treatments of the "before" cue.

Tried and removed: orchestral parts played from recorded sample libraries (VS Chamber Orchestra 2 CE) through a native CPU
sampler, with velocity and expression crossfades, legato joins, the sustain pedal and a re-strike choke. It rendered a
full piece and passed the gate in a first version, but the result was judged less crisp and clear than the SoundFont, so
the sampler, the sampling modes and the `sfz` blocks were taken out. The last recorded render stopped at one open row
(`cochlear_roughness` at 83.0 s, 0.100 over 0.070, in 9 frames) after 28 attempts. Not rendered again since the removal.

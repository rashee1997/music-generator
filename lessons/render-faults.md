---
section: render-faults
title: Faults heard in a finished render (noise, pumping, level readings) and their root causes
lessons:
- id: E16
  title: A recorded library's room rumble sums into "a microphone in the wind"
  keywords: [noise, rumble, wind, bare mic, VSCO, upright piano, sub_hp, high-pass, room noise, hiss]
  symptom: A VSCO render sounded like a bare microphone in heavy wind; the master's spectrogram showed a pitchless, turbulent 60-300 Hz band under every quiet passage while the notes sat at 600-1000 Hz.
  cause: The samples carry their recording room's low-frequency floor (upright piano floor median 75 Hz, 90 % under 520 Hz; contrabass tremolo and trombone floors almost all under 200 Hz). Each note plays it for its whole length, and twenty parts sum it.
  check: Spectrogram the master on a log axis under the lowest written note; per stem, a 60-300 Hz floor under 10 dB below its band level is a source.
  fix: sfz_py play option sub_hp (a ratio of the played note's fundamental; VSCO sets 0.5, one octave under it, true 4th-order Butterworth) on every pitched voice; a drum map opts out with play.sub_hp null.
  avoid: A master high-pass or a broadband denoiser (the first cuts the real bass, the second smears the notes), or an EQ shelf per part.
  evidence: tests/test_sfz_py_v2.py test_sub_hp_removes_rumble_under_the_fundamental_and_keeps_the_note; projects/antigravity_vsco render 7 against render 6.
- id: E17
  title: A modelled choir that rests for 30 s breathes a hiss bed the whole time
  keywords: [choir, breath, hiss, wind, airflow, inhale_floor_db, rest, vocal engine]
  symptom: The choir stem was broadband noise from 0 s though its first note was at 30 s, 31 dB under its singing level; twelve voices of it under the orchestra read as wind on a microphone.
  cause: breath.airflow_env held inhale_floor_db (-44 dB re the voice) across the whole line, before the first phrase and through every rest, for each of the twelve singers.
  check: Plot the vocal stem's spectrogram before its first note; per-second RMS there should be silence, not a flat level.
  fix: breathing.inhale_floor_hold_s (default 1.5 s, an estimate) keeps the floor only that long around a phrase, ramped; null keeps the old behaviour.
  avoid: Lowering inhale_floor_db for every voice (the air in a one-second gap is right), or gating the stem in the mix.
  evidence: tests/test_vocals_engine.py test_a_long_rest_is_silent_not_a_hiss_bed; projects/antigravity_vsco render 8.
- id: E18
  title: The recorded-part tail gate read the raw sample and pumped every VSCO part
  keywords: [wind, bare mic, flutter, pumping, tail gate, expander, recorded_wet, VSCO, zero crossing]
  symptom: A VSCO render sounded like a bare microphone in heavy wind, though the plain stems summed (even through the same hall IR) sounded clean.
  cause: mix_engine wet_tail_gate (runs only on recorded_wet parts) compared each raw sample with -55 dBFS. A waveform crosses zero every cycle, so the gain fell to nothing there and spent 120 ms recovering; on the real stems that added 4-19 dB of 4-30 Hz flutter and cost 5-12 dB of level, which gain staging then lifted back up with the noise.
  check: A/B the same 10 s as plain summed stems against the pipeline mix; measure 4-30 Hz modulation per band; then run each chain stage on one stem.
  fix: The gate follows an envelope (block peaks at the control rate, 5/80 ms follower) and smooths its gain (20 ms down, release_ms up). Tests use sine tones, not DC, which never cross zero.
  avoid: Turning the gate off, or a master-side fix; test a level detector with DC only.
  evidence: tests/test_recorded_wet_dsp.py TailGate tone tests (fail on the old code); organ_chords flutter -21.4 -> -2.5 dB old, -21.3 new.
- id: E19
  title: The gate suite segfaulted on a numba cache shipped with librosa
  keywords: [segfault, Stage 6, numba, librosa, localmax, estimate_tuning, cache, NUMBA_CACHE_DIR]
  symptom: Stage 6 died silently on every render (dmesg segfault); test_tempo_octave segfaulted and test_chroma_analysis failed on a clean tree.
  cause: librosa compiles with cache=True and the installed package carried .nbi/.nbc files built elsewhere; loading them crashed librosa.util.localmax (estimate_tuning -> piptrack). NUMBA_DISABLE_JIT does not help.
  check: python3 -X faulthandler on the crashing entry point; repeat the call with NUMBA_CACHE_DIR set to a fresh directory.
  fix: scripts/numba_cache.py sets NUMBA_CACHE_DIR to the repo's .cache/numba unless the user set one; pipeline.py, quality_gate.py and tests/conftest.py import it first.
  avoid: Deleting files in site-packages (a new container brings them back) or skipping the chroma rows.
  evidence: tests/test_tempo_octave.py and tests/test_chroma_analysis.py pass (15); the standalone gate's traceback in STATUS.md.
- id: E20
  title: The vocal dynamics row failed a choir whose level followed velocity
  keywords: [choir, vocal, dynamics, dyn_corr, velocity, note_rms, phrase arc, breath pressure, measurement]
  symptom: vocal row "note level vs velocity correlation 0.49 (min 0.5)" on a layered choir; one note at velocity 41 read 3.8 dB above a velocity 40 note of the same pitch and vowel.
  cause: performance.render_phrase took note_rms from pre_contour (made before the phrase arc and breath pressure are applied) and still divided it by arc * press, so the reading carried the inverse of the arc. The choir rendered alone read 0.70 because the full score's coupling changed its phrasing, not its velocities.
  check: Log each note's sig, cal, level, accent and gate in dB beside note_rms; if their sum matches across two notes and note_rms does not, the reading is wrong, not the singing.
  fix: note_rms is the RMS of pre_contour over the note's middle, with no division.
  avoid: Lowering vocal.dynamics min_corr, or flattening the arc to pass the row.
  evidence: tests/test_vocals_engine.py test_note_level_reading_is_not_moved_by_the_phrase_arc (fails on the old code); projects/antigravity_vsco choir_oohs per-note log.
- id: E21
  title: A VSCO reorchestration kept SF2 part levels and lost velocity brightness
  keywords: [VSCO, SF2, gain_db, velocity, velocity_timbre, balance]
  symptom: 'A VSCO reorchestration of an SF2 cue is not clear: backgrounds buried or too loud, loud/soft notes alike or backwards, the bass swells slowly, cello pulses smear.'
  cause: 'gain_db was copied from the SF2 presets, but the banks are recorded at different levels (a 20 dB RMS spread where parts should differ by ~6 dB). VSCO 2 CE has one velocity layer per patch, so velocity moves level, never tone; velocity_timbre is refused on an sfz: track by design. The slow trombone attack is the player''s swell, not a default.'
  check: 'A/B the SF2 and VSCO projects on identical notes: compare active-frame RMS and level-vs-velocity correlation; read the SFZ region''s ampeg_attack and lovel/hivel before asking for a velocity layer.'
  fix: 'Measure each VSCO part''s active-frame RMS against its SF2 twin on the same notes; set gain_db from that offset, never by ear. For an sfz: track with a velocity problem, pick a patch with real velocity layers, or say the bank only moves level.'
  avoid: 'Adding velocity_timbre to an sfz: track (blocked by design); changing a deliberate swell to fix attack time without asking.'
  evidence: projects/antigravity_vsco/ab_20s/ (README.md, analysis.json, LISTENING_PROMPT.md)
- id: E22
  title: sfz_py's CPU path never joined legato notes; every one was a re-bow
  keywords: [legato, slur, hard cut, re-bow, sfz_py, attack, portamento]
  symptom: 'Two conjunct notes sound like two players stopping and restarting: a fresh full-bite attack on every note even when they overlap.'
  cause: sfz_py.render_track (the CPU path, used whenever sfizz_render is missing) reads a note's art only for a keyswitch; it never joins two notes the way sfz_render.py's sfizz path does for art=legato. sfizz_render is not installed here, so VSCO always played the unjoined path.
  check: 'grep art in sfz_py.py: before the fix it appears only in the keyswitch branch. Render two sustain notes marked legato close together and look for a second fixed-pitch attack.'
  fix: 'sfz_py.render_track now joins notes itself, reading sfz_render.py''s own blk keys (slur_overlap_s, slur_glide_cents/_s, slur_vel_scale): a softened velocity and a short pitch glide in _render_voice, skipped for staccato/marcato/pizz/tremolo/spiccato/harmonics.'
  avoid: Fixing this with reverb or a room tail (a filter, not a time-domain join); loosening orch.legato's gap limit instead of tagging only contiguous conjunct runs.
  evidence: tests/test_sfz_py_v2.py LegatoSlur (fails on the old code); antigravity_vsco score's horn_theme/strings_theme/violin_runs now carry art=legato on conjunct runs
- id: E23
  title: A listening review's stereo/EQ claims need checking against measurement
  keywords: [listening claim, stereo width, lead_carve, pitch_salience, masking]
  symptom: A review of a render names 3 mix problems (200-400Hz buildup at tutti, lead buried at climax, left-heavy stereo); none match the gate's own measured rows.
  cause: 'Audio-only listening claims are a weak measure (same caveat as valence_sign). 2 of 3 did not hold: measured L/R differed only 0.3-0.6dB, and 200-400Hz was no higher relatively at tutti than in quiet sections. The 3rd was real: ear.pitch_salience already measured horn_theme keeping pitch in 22% of frames (want 50%).'
  check: 'Before editing a preset for a reviewed defect, measure it: L/R band RMS per section for width, band RMS vs broadband across sections for buildup, and check an existing gate row for the same measurement.'
  fix: 'Fixed only what measured true: enabled mix.lead_carve (mode masking, source horn_theme), citing the ear.pitch_salience number. It ducks a bed only where it collides with the horn, not a fixed dip.'
  avoid: 'Applying all 3 fixes on the review alone: no return-bus EQ hook exists for the first, no measured support for the third.'
  evidence: antigravity_mix.json lead_carve block; render 13 ear.pitch_salience horn_theme 22%; ad-hoc L/R measurement of _draft_antigravity_vsco.wav
- id: E29
  title: the project gate names the wrong direction file and the relax tool cannot see quality-gate rows
  keywords: [project gate, variation.json, direction sheet, hits_at, hits, masked error, relax refused, did not fail, quality gate rows, presets/gate/data]
  symptom: '''variation.json: missing title...'' blocks a render after an edit to direction_sheet.json; gate_profiles.py relax says a row that failed in stage 6 ''did not fail in the last render'''
  cause: direction_problems returns the last sheet's error, so a shape problem in direction_sheet.json (hits and hits_at disagreeing) is reported as variation.json missing every field; stage 6 rows are not written to presets/gate/data, so relax finds only stem rows
  check: run project_gate.sheet_shape_problems on direction_sheet.json directly
  fix: add a new hit to both hits and hits_at; for a stage-6 mismatch row, write the bounded relax into the project gate profile by hand with the measured value in the reason
  evidence: last_carriage 2026-12-18 render 10
---

---
section: engine-notes
title: Engine faults found and the workarounds in force
lessons:
- id: E01
  title: sfx trigger notes were read as harmony
  keywords: [spiral_tension_arc, trigger note, MIDI 60, sfx, env, pitch audit, roles.is_sound_effect, harmony, Chew]
  symptom: a tonal-tension row gives the same values whatever chords are written
  cause: every sfx track holds one note at MIDI 60 for the whole effect, which counted as a sustained C
  fix: 'fixed in pattern_audit._spiral_series and gate_profiles._drone_ratio with roles.is_sound_effect; any new pitch audit must skip sfx: and env: tracks'
  evidence: tests/test_sfx_not_harmony.py
- id: E02
  title: family saturator can mute the first note after a rest
  keywords: [family_dsp, velocity_brightness, drive_k, restoration, first note after rest, 35 ms, hole]
  symptom: S06
  cause: not found
  fix: workaround S06; to find it, reproduce on a real stem with real events and compare the saturator's level-restore gain before and after the note
  evidence: open
- id: E03
  title: gate_profiles.py relax refuses a row that only failed in a delivery format
  keywords: [gate_profiles relax, did not fail in the last render, format, immersive_7_1, score gate, one-off exception]
  symptom: '''"channel.bars" did not fail in the last render recorded'''
  cause: the recorded gate data is the stereo stem and master stage
  fix: the score gate block with mode relax, a bounded value and the measurement (the gate message names it)
  evidence: M08
- id: E04
  title: importing a project script runs it
  keywords: [import, make_sfx, side effect, rewrote presets, top-level code, main guard]
  symptom: presets rewritten while a render was reading them
  cause: make_sfx.py writes at import
  fix: read values with a throwaway script that parses the file, or put a main guard in the project script
  evidence: '2026-11-28'
- id: E05
  title: soundbank_build wrote per-instrument generator indices
  keywords: [soundbank_build, ibag, igen, generator base, silent preset, segfault, sf2 builder]
  symptom: a bank built from several programs played the first instrument only; later programs were silent and the player crashed on some
  cause: each instrument's ibag entries were written with local generator indices, so every program after the first pointed at the first instrument's generators
  check: render each built program alone and compare its peak with the source's, before trusting a multi-program bank
  fix: pass the running generator count into the per-instrument writer (gen_base=len(igen)); tests/test_sf2_performance.py renders a bank with several programs
  avoid: indexing a global table with a list-local index
  evidence: tests/test_sf2_performance.py, probe of (0,42),(1,42),(2,42) all sounding
- id: E06
  title: CC74 does nothing in TinySoundFont
  keywords: [CC74, filter cutoff, brightness, TinySoundFont, velocity, SF2, SFZ, sfizz, inert]
  symptom: a per-note CC74 cutoff envelope is sent and the GM note does not get brighter
  cause: TinySoundFont does not implement CC74; only a patch that maps cutoff to CC74 (an SFZ) responds
  check: render one note with CC74 10 and 127 and compare the spectral centroid (2215.93 vs 2215.92 Hz measured)
  fix: per-note brightness on GM comes from family velocity_brightness; CC74 is delivered to SFZ; say which ran
  avoid: claiming a brighter GM note from CC74
  evidence: natural-12 strike_response
- id: E07
  title: 'vocal choir layers: formant shifts widen vocal.ring and flatten level'
  keywords: [vocal.ring, F3-F5, formant_scale, singer_formant, level vs velocity, choir layers]
  rows: [vocal.ring, vocal]
  symptom: 'vocal choir FAIL: singer-formant cluster spans 747 Hz (limit 720) and note level vs velocity correlation 0.46 (min 0.5)'
  cause: layers with formant_scale 1.12 and 0.86 pull F3-F5 apart; small velocity steps between bars give the level row little to read
  check: the vocal rows in the render log
  fix: narrow the layer formant_scales (1.05 and 0.92), set technique.singer_formant 0.9 and write bar velocities in wide steps (34 to 118)
  avoid: relaxing the vocal rows
  evidence: 'ghats_dawn render 11: both vocal rows cleared after the fix'
- id: E09
  title: 'odd meters: a bar is num*4/den quarter beats'
  keywords: [odd meter bug, bar length, beats per bar, pattern_audit, section_stats, shape contrast spread, 6/8 density]
  rows: [shape.contrast]
  symptom: 'a 7/8 piece read as 7 quarter beats per bar: section bounds doubled and shape.contrast compared 77 vs 79 instead of the real bar counts'
  cause: pattern_audit._beats_per_bar returned the time signature numerator, and audit_detail/section_stats used it
  check: 'tests/test_spiral_series.py BarLength: 7/8 = 3.5, 6/8 = 3.0, 4/4 = 4.0'
  fix: return num*4/den from _beats_per_bar and call it from section_stats and audit_detail, so odd meters keep their real length
  avoid: using ts[0] as the bar length; it is the numerator, not the beat count
  evidence: 'projects/redline_apex, 2026-12-04, 7/8 at 168 BPM: 48 bars = 60.0 s'
- id: E10
  title: a loop fold defeats end.abrupt; deliver a fixed-length tail-out
  keywords: [loop fold, loop_seconds, end.abrupt tail, 67 BPM artifact, tempo.audio periodicity, game loop, seamless loop, tail-out]
  rows: [end.abrupt, tempo.audio]
  symptom: 'a 60 s cue with loop_seconds:60 folded a 10.5 s room tail onto the start: end -29.2 dBFS (limit -45), 4.4 dB decay, and the fold created a 2.5-beat period that tempo.audio read as 67 BPM'
  cause: loop_seconds superimposes the tail on the head to make a seamless loop; the gate has no loop-aware end row, so the folded file cannot pass end.abrupt
  fix: remove loop_seconds; cut the master at duration_s with a short squared fade (60.0 s, -80.6 dBFS, 52.5 dB decay). The 48-bar arrangement can still be looped by an engine at 60 s
  avoid: using loop_seconds on a cue with a long reverb tail; the fold moves the tail into the first bar
  evidence: projects/redline_apex, render4.log, 2026-12-04
- id: E11
  title: 'VSCO sounds like a weak FM radio: random round-robin takes stacked'
  keywords: [VSCO, lorand, hirand, random round robin, phasing, comb filter, chorus, FM radio, sfz_py, stacked takes]
  symptom: staccato, spiccato and pizzicato VSCO parts sound hollow, chorused and phasey, like a detuned radio
  cause: sfz_py ignored lorand/hirand, so both takes of every random round robin played on every note (40 regions in VSCO 2 CE)
  check: sfz_py.STATS rand_selected counts one per note; tests/test_sfz_py_v2.py test_lorand_plays_one_take_per_note
  fix: 'fixed in sfz_py 2.0: one seeded random draw per note-on selects one take'
  evidence: tests/test_sfz_py_v2.py; 2026-12-09
- id: E12
  title: a long VSCO note stops dead in the middle
  keywords: [VSCO, abrupt silence, sample ran out, no loop, auto_loop, sustain, dropout, DC hold, smpl chunk]
  rows: [stem.dropout, stem.dead]
  symptom: a held string or horn note goes silent after 4-15 s, sometimes with a thump at the release
  cause: VSCO samples have no loops; sfz_py held the last sample value past the end of the file, and WAV smpl loops were never read
  check: sfz_py.STATS sample_ran_out > 0 in the render log
  fix: sfz_py reads smpl loops, fades a run-out sample, and the vsco2_ce preset sets play.auto_loop (crossfaded loop of the steady middle)
  evidence: tests/test_sfz_py_v2.py; horn 20 s note holds -26 dB
- id: E13
  title: VSCO library had no patches at all
  keywords: [vsco2_ce, ref master, SFZ branch, no .sfz, find_patch, library_fetch, sparse checkout]
  symptom: every vsco2_ce patch lookup fails and parts fall back or error
  cause: the shipped sfzlib preset cloned ref master, which holds only WAV files; the 75 .sfz patches live on the SFZ branch
  fix: vsco2_ce.json source.ref is SFZ, root empty, a core part fetches /*.sfz; play an instrument by name (sfz.instrument), never guess a patch
  evidence: 2026-12-09 git ls-tree of both branches
- id: E14
  title: a keyswitch patch is silent
  keywords: [keyswitch, sw_default, sw_last, KS patch, silent, Violin-KS, articulation]
  symptom: a *-KS.sfz part renders silence until some note in the keyswitch range is played
  cause: sfz_py ignored sw_default, so no region matched before a keyswitch
  fix: sfz_py 2.0 starts from sw_default; a note's art picks a keyswitch from the block's keyswitches map. Prefer sfz.instrument (one patch per articulation) on VSCO
  evidence: tests/test_sfz_py_v2.py test_sw_default_sounds_before_any_keyswitch
- id: E15
  title: A rebuilt score is not the delivered score until every post-step is replayed
  keywords: [arrange, harmony_fit, rebuild, copy project, horn, resolution]
  rows: [harmonic_resolution_feel]
  symptom: A copied project rebuilt from its arrangement failed harmonic_resolution_feel on the horn (6 of 8 unresolved), while the delivered score passed the same row.
  cause: The delivered score had a harmony_fit pass on the horn after arrange.py (STATUS said so in prose; no command was recorded), so arrange.py alone gave 9 different horn notes.
  check: Diff the rebuilt score against the delivered one track by track before changing anything; only the post-processed tracks differ.
  fix: Find the post-step from the diff (beats 32-52 and 78.5-106.5 on horn_theme), replay it, confirm the rebuild equals the delivered score exactly, and write the full build command in STATUS.md.
  avoid: Relaxing the row, or editing the horn by hand to pass it.
  evidence: projects/antigravity_vsco STATUS.md build order; harmony_fit.py --window 32:52 --window 78.5:106.5 reproduces antigravity_theme_after's score byte for byte.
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
---

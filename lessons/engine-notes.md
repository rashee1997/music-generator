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
  title: a missing SFZ library with fallback gm crashed in the bank lookup
  keywords: [sfz fallback, fallback gm, unknown instrument sfz, resolve_track, hybrid sfz layer, missing library, KeyError]
  rows: [preflight.sfz]
  symptom: 'a track "sfz:<lib>/<patch>" with sfz.fallback "gm" and the library absent printed "played by the GM SoundFont instead" and then raised KeyError: unknown instrument "sfz:<lib>/<patch>"'
  cause: _render_track set raw_inst to the GM stand-in but soundbank.resolve_track read the track's own instrument, still the sfz name; the test that covered it was skipped on every host without sfizz_render
  check: run tests/test_sfz_libs.py with SFIZZ_RENDER pointing at a real binary, so the Engine class is not skipped
  fix: after the fallback, render with tr = dict(tr, instrument=<the GM name>); a hybrid sfz layer names it in fallback_gm
  avoid: trusting a test class that skips when the engine is missing; run it once with the engine present
  evidence: tests/test_sfz_libs.py Engine.test_fallback_gm_plays_the_soundfont_and_says_so, 2026-12-08
- id: E12
  title: libsfizz (pysfizz) plays notes one at a time; only sfizz_render sends CC1/CC11
  keywords: [pysfizz, libsfizz, render_note, sfizz_render, cc11 crossfade, dynamics arc, backend order, sso, secondary source]
  rows: [preflight.sfz]
  symptom: 'an SSO "Performance" patch that crossfades on CC1 sounded at one dynamic when the part was played by pysfizz'
  cause: pysfizz exposes render_note only, so there is no controller stream, bend or pedal; the dynamics arc becomes a level curve over each note
  check: render the same two-bar swell with sfizz_render and with MUSICGEN_SFZ_BACKEND=libsfizz and compare the second-half RMS (tests/test_sfizz_hybrid.py, real engine)
  fix: install sfizz_render (setup_project.py --sfz-engine, built from the pinned source on Linux); use "Notation" patches (velocity layers) where only libsfizz is available
  avoid: claiming a CC swell the player cannot send; say which back-end played each part
  evidence: scripts/sfz_render.py backend_order, 2026-12-08
- id: E13
  title: written hybrid layer gains do not give the written gaps; the sources play at different levels
  keywords: [hybrid, gain_db, gap_db, sso, sf2, model layer, layer balance, velocity slope, hybrid_balance, thunder_timpani]
  symptom: a hybrid recipe wrote "SSO -2 dB, SoundFont -9 dB, model -10 dB" and the timpani stem held 97-99 % of its energy under 150 Hz, the model layer carrying it
  cause: the layer gain is applied to a layer whose raw level was never compared; measured here the SoundFont layer is a median 6 dB hotter than the SSO layer at one velocity (range -4 to +19 dB) and the SSO layer is twice as steep across velocity
  check: python scripts/hybrid_balance.py <hybrid> --project <dir>; every layer should say balanced and the slope warning should be read
  fix: state the intended gap per layer (gap_db) and let hybrid_balance.py --apply set gain_db from the measured raw levels at the velocities the score uses; a re-run on its output changes nothing
  avoid: copying a recipe's gain_db into a piece without measuring it; applying a suggestion that moves a gain outside the layer range (the tool refuses)
  evidence: knowledgebase/sound-design/hybrid-sf2-sso-mixing.md, tests/test_hybrid_balance.py, 2026-12-08
---

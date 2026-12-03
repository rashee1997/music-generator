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
  title: An expression crossfade must not take the level from the moved velocity
  keywords: [sampler, native, sfz, dyn_xfade, expression, decrescendo, dropout, held chord]
  rows: [stem.dropout]
  symptom: 'stem.dropout on a sampled pad: a soft held chord under a falling dynamics curve sinks to about -88 dBFS'
  cause: the dynamics curve moved the layer position and the level was read from (position/127)^2, so a soft note under a decrescendo fell 20-40 dB
  check: render the held note with the curve and read its level against the curve's expression range (DYN_RANGE_DB)
  fix: the curve moves the timbre layer; the level follows the CC11 expression law (scripts/sampler_engine/engine.py)
  avoid: raising the stem trim or relaxing stem.dropout
  evidence: 'antigravity_theme_after strings_bed: -88.7 dBFS hole at 106 s -> stem gate 0 FAIL'
- id: E08
  title: A re-struck key must replace the earlier strike
  keywords: [sampler, native, retrigger, stack, same pitch, held notes, cello, ostinato, cochlear_roughness, polyphony]
  rows: [cochlear_roughness]
  symptom: cochlear_roughness 0.110 over 0.070 at one bar of a recorded render whose GM render is clean; the part sounds louder and thicker than in GM
  cause: 'a pulse written as notes held to the end of the bar and struck again every beat: GM replaces the voice on a re-struck key, the native sampler stacked three or four out-of-phase copies of one pitch (the sfizz path already guards this case in midi_for)'
  check: count notes struck again while still down per part from the score; roughness_forecast.py diagnose names the partials, the notes list shows the held durations
  fix: 'retrigger_release_s in sampler.json: a key struck again lets the earlier note go over 40 ms (scripts/sampler_engine/engine.py); re-measure the part''s trim, it was measured with the stack'
  avoid: 'lowering the part or low-passing it: the stack is the fault; relaxing cochlear_roughness'
  evidence: 'antigravity_theme_after cello_pulse, bar 22: five held notes struck again, up to 5.2 s deep'
---

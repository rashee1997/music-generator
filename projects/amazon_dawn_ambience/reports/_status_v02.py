import pathlib
p = pathlib.Path('projects/amazon_dawn_ambience/STATUS.md')
t = p.read_text(encoding='utf-8', errors='ignore')
add = """

## v01 CERTIFIED 2026-12-12 (render f, reports/render_2026-12-12f.log)
- Scoreboard: 73 PASS, 10 WARN, 0 FAIL. ambient_bed PASS (max 3.3 dB), clicks PASS.
- PIPELINE COMPLETE -> STEREO CERTIFIED, 2 FORMAT(S) FAILED: extras immersive_7_1_4 (imm.surround_ratio -22.5 dB vs -9..-2 window) + one other extra; certified stereo is unaffected. User decision: immersive stereo is enough, extras dropped for v02.
- Certified: out/amazon_dawn_ambience.wav + copy out/amazon_dawn_ambience_v01.wav (16040450 bytes each). Binaural/ambix drafts also written that run; 7.1.4/atmos remain drafts only.
- Fixes that cleared it: river_main -19->-17.5 dB, dawn_chorus_under -30->-26->-22 dB, leaf_gusts peak softened.

## v02 PREPARED (not yet rendered) 2026-12-12
- Score: scores/main_score_v02.json = v01 + woody_piano track (synth:woody_felt_piano, role melody, 5 single notes: A2@6s, D3@18s, F#3@29s, A3@41s, D3@52s, vel 32-36, dur 6-7 beats). No chords/arpeggios.
- Deliverables: [stereo, binaural] only (immersive stereo immersive). 7.1.4/ambix/atmos removed per user.
- Instrument preset: presets/instruments/woody_felt_piano.json (modelled piano physics retuned: tau 0.004/0.006 felt contact, hammer band 300-2800 Hz -42 dB, partials 5-6, t60 2.4-3.2 s, brightness 0.18, gain -9 dB, reverb 0.30, az -18 dist 4 m).
- Glue fx: presets/fx/amazon_dawn_woody_glue.json (delay 0.42s fb0.38 damp2.8k wet-16 + reverb decay1.6 predelay28 damp3.2k wet-15 + tilt -1.5dB@3.5k), wired in mix preset fx table keyed woody_felt_piano 0-60s so v01 unaffected.
- Validate: presets.py validate PASS; preflight_lint no FAIL (synth: path avoids bank round_robin/release FAIL; release/mics WARN-only for models per lint code); composer_brief check PASS (woody_piano 0% repeat).
- Next: on user go, render v02 draft, rename to out/amazon_dawn_ambience_v02.wav, A/B vs v01. Director review + listen.py still pending for both.
- Not heard: no listening pass yet (no listen.py run); what was not checked is stated, not claimed.
"""
if 'v01 CERTIFIED' not in t:
    p.write_text(t.rstrip() + '\n' + add, encoding='utf-8')
    print('appended')
else:
    print('already present')

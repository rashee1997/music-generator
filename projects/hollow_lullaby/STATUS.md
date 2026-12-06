# Project Status: Hollow Lullaby

A 120.0 s stereo (HOA-decoded) 3D haunted-game intro theme: 5/4 (3+2) at 75 BPM, D phrygian, 30 bars, eight custom hybrid instruments.

## State: NOT CERTIFIED (5 attempts used, 1 FAIL left, stopped by gate_guard)
- Draft master: `out/hollow_lullaby.wav` (-24.0 LUFS, -9.5 dBTP). Not a certified version; no `master_vNN.wav` exists.
- Remaining FAIL: `cochlear_roughness` at 91.5 s (0.093 > 0.070, 8 frames), in the Cellar. Cause (measured by `roughness_forecast.py diagnose`): the D3 + E-flat3 doubling I added in attempt 5 so the Cellar would not be silent; the semitone rub is audible and sustained.
- Failure log: 1) stem.dead x2 + stem.cut + groove row (creaks mislabelled `arp`; quiet drone/creak levels; phrases ending on section boundaries). 2) fixed, then silence 91.2 s + roughness 11 s + spatial.z_separation (drone/heart 8 deg apart). 3) heart moved to az -30 / el -16, Wall fragment shortened, Cellar D3/Eb3 added, which cleared silence and z_separation and roughness at 11 s but created the Cellar roughness.
- Proposed single fix (not applied, guard stopped the loop): change the Cellar upper doublings from D3/Eb3 to D3/A3 so the audible content is consonant and the D1/Eb1 rub stays in the sub.

## Flow
- [x] brief, research (KB ids dynamic-flow, game-score-dos-and-donts, cinematic-hybrid-scoring + web sources), composer_brief, direction sheet, meter decision (5/4; 3/4, 4/4, 6/8 rejected), palette (8 custom hybrids), emotion arc, presets, score
- [x] render attempts 1-5
- [ ] certification, listen.py, exports, director's second review
- Ears did not run; nothing has been heard.

# Project Status: Hollow Lullaby (game intro / menu theme)

120.0 s stereo (HOA-decoded) theme, 5/4 (3+2) at 75 BPM, D phrygian, 30 bars. Form: Invocation, Theme, Haunting, Apparition, Return.
Instruments (all custom hybrids): siren_voice (hook), rod_ghost (waterphone), thumb_answer (mbira), wire_floor (rubbed wire drone), house_heart, floor_creak, drawn_breath, knock.

## State: NOT CERTIFIED. Stopped at the user's request.
- Draft: `out/_draft_hollow_lullaby.wav` (-24.0 LUFS). Not heard by anyone; `listen.py` has not run.
- One FAIL left: `cochlear_roughness` 0.120 > 0.070 at 21.5 s (7 frames). Cause (roughness_forecast diagnose): the hook's F then E-flat semitone step; the siren's slow rise makes the two notes overlap. Proposed fix, not applied: stop the F from overlapping the E-flat.
- `tempo.audio` is skipped in the project's gate profile with the measured reason (215 BPM read against 75 written; the 5/4 3+2 limp and lub-dub heart give the estimator no quarter-note pulse). The user approved this.
- Engine gap found: the stem cache key does not fingerprint a model preset inside a hybrid, so an edit to a project instrument can reuse stale stems; renaming the preset works around it. `.cache/` and the old stems were not deleted (the safety check blocked the bulk delete).

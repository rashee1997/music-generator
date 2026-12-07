# Arabian Oudh Perfume — STATUS

Project: 60-second Arabian oudh perfume commercial. D Hijaz, 90 bpm, 4/4, majlis room.
Pipeline: `pipeline.py` ended with **0 FAIL** (106 PASS / 18 WARN / 0 FAIL), certified master v01.

## Workflow boxes

- [x] 0.x Read AGENTS.md, SKILL.md
- [x] 3.0 Lessons: `lessons.py find "arabian oudh perfume commercial cinematic"` — no matches (new piece); `lessons.py suggest` on failure logs used during stem/mix fixes.
- [x] 3.2–3.5 Research: reports/research_arabian_oudh.md (KB ids arabic, arabic-desert-vocal, cinematic-hybrid-scoring) with web URL + decisions. Research produces: D Hijaz scale, doum-tak rhythm, heterophony, desert bloom formants, pressure via constant pulse.
- [x] 4.x Direction sheet, composer brief, emotion arc (Reveal mysterious/calm, Approach dreamy/mysterious, Desire passionate/dreamy, Climax majestic/passionate, Button calm/majestic).
- [x] 4.9 Craft pass (below), harmony plan, development, meter (4/4 chosen: pulse is the subject from Desire; 12/8 and 6/8 rejected), palette (oud, ney, qanun, darbuka modelled; strings GM layer; choir vocal).
- [x] Phase 5 presets + performance.json (all off per one-variant bank), space oudh_room, mix oudh_mix.
- [x] Phase 6 own gate profile arabian_oudh_perfume (extends cinematic).
- [x] Phase 7 score with no inline EQ; `preflight_lint.py` shows 0 FAIL before each render attempt.
- [x] Phase 8 render & iterate (6 attempts, gate_guard): see failure log.
- [x] `listen.py` ran measurement only (earshot not installed): loudness -16.1 LUFS PASS, true peak -1.5 PASS, clipping 0; length 61.9 s CHECK vs 60.0 target (tail_out overrun by 1.9 s).
- [ ] MP3: not made — ffmpeg not on PATH (manual step per SKILL.md).

## Craft pass (director's six answers)

- **Hook**: oud at bar 1, D-Eb-F#-G-A-Bb-A-G-F#-Eb-D — a perfume arc that opens, blooms and settles. Ney doubles it (heterophony) from Approach; ney carries it in Desire.
- **Arc**: Reveal (1 voice) → Approach (3) → Desire (5) → Climax (full) → Button (oud + strings). Energy 0.3/0.55/0.75/1.0/0.4.
- **Density map**: oud alone; +ney drone; +qanun pools; +pad; +darbuka; +choir hums. No more than 6 voices, each with a job.
- **Lanes**: oud (centre, hero) carries the tune; ney left answers in its rests; qanun right shimmers under; darbuka centre pulses only in Desire–Climax; strings wide-ren-t behind; choir top hums only at climax. 250–3800 Hz left free for VO.
- **Contrast**: silence → bloom → pulse → full → final D. The darbuka entering at beat 40 is the contrast (luxury first, groove second).
- **Ending**: oud final D (beat 82) + octave, strings tail on the room. The ad ends where it began.

## Development plan

Statement (bar 1 oud hook) → answer motif (bar 3, calmer, resolves to D) → sequence (bar 7 oud, bar 8 ney, each varied velocity/ornament, not copies) → fragmentation (qanun pools, darbuka ghost triplet fills) → liquidated pad bridge (36–44) → return (climax full oud, then button D alone). No exact bar copies; `pattern` = 0 flags.

## Backends (which engine played every part)

- oud: synth:oud (modelled waveguide, primary)
- ney: synth:ney (modelled, primary)
- qanun: synth:qanun (modelled, primary)
- darbuka: synth:darbuka (modelled, primary)
- strings_swell: GM string ensemble (layer under custom parts)
- oudh_choir: vocal engine hum (vocal_choir_cinematic project copy)
- All custom instruments are primary; GM is the fallback/layer as the palette rule requires. Models are physical families, not recordings; no recorded room was claimed.

## Failure log

- Attempt 1: project gate BLOCKED (research TODO, instrument/2 without voices, vocal spatial missing) → scaffolded oud/ney/qanun/darbuka with `--project`, copied choir preset with spatial, filled research web URL + decisions.
- Attempt 2: stem.dropout FAIL ney 735 ms / oud 345 ms (long modelled plucks decaying inside sounding notes — tier 1, fix in score) → capped oud/ney durations to ≤0.45 beats, added soft bridge holds; harmonic_resolution fixed by key "D hijaz" so theory reads Hijaz pcs (Eb is scale tone, not chromatic).
- Attempt 3: pattern 7 flags (single note lengths, march grid, flat strings, looped darbuka) → varied lengths/offbeats/velocity arches, ghost fills; ney narrowed for band_fold; choir arch for vocal correlation. New fails: harmonic_resolution (ney duplicate at beat 48) + stem.dropout 50 ms → removed duplicate held note at beat 48.
- Attempt 4: master dropout 8 holes (45 ms, clustered 27.8–29.2 s = pad gap 36–44) → bridged pad 36–44 + 8–12; introduced spiral_tension_arc teleport (Eb at beat 40) + 1 hole at 5.27 s → changed beat-40 pad to D (common tone), added pad from beat 4. **0 FAIL, certified v01: -16.1 LUFS / -1.5 dBTP, 61.9 s, 6 stems, MIDI.**

## Emotion arc

presets/gate/chem/emotion_arc.json filled from brief + research; no section_emotion FLAG reported in the pipeline output (0 FAIL includes arc loader check).

## Director's second review

What a producer would change first: the darbuka ghost fills at beats 52/60/68/76 are quiet (vel 38–42) and may read as just clicks — lift 3–4 dB if the groove feels thin under the oud. What was not measured: taste, oud realism (modelled, not a recording), fit under the final voice-over, and the room's 1.4 s tail (ESTIMATE, no measured majlis IR).
Not checked: listen.py earshot (not installed), MP3 (no ffmpeg), 7.1/immersive (only stereo was asked).

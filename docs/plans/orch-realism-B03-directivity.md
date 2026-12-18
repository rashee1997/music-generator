# Track B, PR B3: instrument directivity on the room send

Status: plan only. No code changed.

## Problem (verified)
- `mix_engine/mic_rig.py` places a source on the stage and models microphone polar response (`mic_response`,
  line 64), but every source radiates the same spectrum in every direction. Real instruments do not: a trumpet's
  highs go forward, a horn's go backward to the wall, cello highs go up. This is a large part of why a sampled
  section sounds pasted onto a room.

## Changes
- Data: `references/data/directivity/<family>.json`, octave bands 125 Hz-8 kHz, gain (dB) for 6 directions
  (front, back, left, right, up, down) per instrument family (violin, viola, cello, bass, flute, oboe, clarinet,
  bassoon, horn, trumpet, trombone, tuba, timpani), derived from the TU Berlin directivity database (SOFA files,
  CC BY-SA 4.0: keep the licence note and attribution in the JSON). A small script
  `scripts/tools/directivity_from_sofa.py` does the reduction so it can be re-run; it runs on his PC (the SOFA
  files are not vendored).
- `mic_rig.py`: for each source, the direct path uses the gain toward each mic; the room send uses a power average
  weighted by the directions that reach the main reflecting surfaces (front wall, side walls, ceiling); each as a
  6-band shelf/peak EQ (cheap, static per part).
- Part family from the instrument's existing `family` field (PR 104 instrument families); unknown family = flat.
- Ownership (2026-12-18): this PR owns radiation and the track's placement keys own position. SFZ fix files (A8)
  may not carry `x_pos` / `directivity_profile` style opcodes, so one value never comes from two places.

## Schema
- Part key `directivity: true|false|"<family>"`: default false for projects made before this PR, true after.
  Row via `register_fields('sfz', ...)`.

## UI
- None beyond the JSON key. (He asked for no extra panels.)

## Agent instructions
- `microphones-for-recorded-parts.md`: one paragraph on why horns face back and what `directivity` does.
- `hollywood-scoring.md`: horns placed with bells toward the back wall sound right only with `directivity` on.

## References
- Ackermann et al., directivity database of 41 instruments (TU Berlin): https://arxiv.org/html/2307.02110v1
  (data on DepositOnce, CC BY-SA 4.0).
- Meyer, "Acoustics and the Performance of Music", Springer 2009 (instrument radiation chapters).

## Tests
- `tests/test_directivity.py`: the trumpet table gives front > back above 2 kHz; the horn's room send has more
  high-band energy than its front direct path; `directivity: false` gives today's numbers exactly.

## Risks
- The licence is share-alike: the derived JSON carries the same licence and attribution.

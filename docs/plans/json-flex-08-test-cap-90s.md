# PR 8: a settable test length (30-180 s), and 20 instruments per arrangement

Status: plan only. No code changed.

## Problem (verified)
Each test cap is a separate literal: instrument audition 16 s (`mixer-ui/api/designer.py:33`
`MAX_NOTES, MAX_SECONDS = 96, 16.0`), arrangement 32 s (`testbed.py:28`), ambience preview 30 s
(`ambience.py:32`), SFX hit 20 s (`sfxdesign.py:25`), Presets preview 12 s (`presetlib.py:38`).
The arrangement also caps its inline instruments at 6 (`testbed.py:28`
`MAX_FX, MAX_PARTS, MAX_NOTES, MAX_SECONDS, MAX_INSTRUMENTS = 3, 8, 256, 32.0, 6`).

## Changes
- One range in `mixer-ui/api/common.py`: `TEST_SECONDS = (30.0, 90.0, 180.0)` (minimum, default, maximum).
  A request's length is clamped to it and a value outside it is refused with the range named, so a caller
  can ask for anything from 30 s to 180 s (default 90 s) instead of each designer having its own fixed cap.
- The five files (designer audition, testbed arrangement, ambience preview, SFX hit, Presets preview) use
  the range instead of their own literal.
- Note limits rise with the maximum: arrangement `MAX_NOTES` 256 -> 1024, audition 96 -> 512 (a 180 s
  arrangement needs them; a shorter one is unaffected).
- The arrangement's `MAX_INSTRUMENTS` 6 -> 20 (the user asked for up to 20 instruments), checked in
  `testbed.problems` (`:275-276`) and stated in its guide (`:54`, `:547`).
- Room impulse responses stay at 12 s (that is the IR length, not a test).

## Tests
- `tests/test_mixer_*.py`: each endpoint accepts its minimum (30 s), its default, its maximum (180 s), and
  refuses one second over the maximum, with the range in the message.
- A page check that a long preview still stops cleanly.

## Agent instructions
- `CHECKLIST.md`: the test length is one range (30-180 s); a designer's limit is not its own number.
- The in-page hint for each designer shows the range from the API, not a hardcoded string.

## References
- `references/workflow/troubleshooting-and-limits.md`: the range per kind and why they are tests, not IRs.

## Risks
- A 180 s render takes much longer on the user's PC and uses more browser memory for the arrangement mix; the
  progress bar covers it. The minimum (30 s) is kept so a short preview still says something.

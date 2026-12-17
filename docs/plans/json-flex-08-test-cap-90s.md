# PR 8: 90 s test cap

Status: plan only. No code changed.

## Problem (verified)
Each test cap is a separate literal: instrument audition 16 s (`mixer-ui/api/designer.py:33`
`MAX_NOTES, MAX_SECONDS = 96, 16.0`), arrangement 32 s (`testbed.py:27`), ambience preview 30 s
(`ambience.py:32`), SFX hit 20 s (`sfxdesign.py:25`), Presets preview 12 s (`presetlib.py:38`).

## Changes
- One constant `TEST_MAX_S = 90` in `mixer-ui/api/common.py`, used by those five files.
- Note limits rise with it: arrangement `MAX_NOTES` 256 -> 1024, audition 96 -> 512.
- Room impulse responses stay at 12 s (that is the IR length, not a test).

## Tests
- `tests/test_mixer_*.py`: each endpoint accepts its cap and refuses one second over, with the same message shape.
- A page check that a long preview still stops cleanly.

## Agent instructions
- `CHECKLIST.md`: the test caps are one constant; a designer's limit is not its own number.
- The in-page hint for each designer shows its cap from the API, not a hardcoded string.

## References
- `references/workflow/troubleshooting-and-limits.md`: the caps per kind and why they are tests, not IRs.

## Risks
- 90 s renders take much longer on the user's PC and use more browser memory for the arrangement mix; the progress
  bar covers it. A lower per-kind cap is possible when the user sees it.

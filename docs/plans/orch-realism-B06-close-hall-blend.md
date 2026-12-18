# Track B, PR B6: close + hall blend (VSCO as close mics, SSO as the tree)

Status: plan only. No code changed. Needs B1 and B2.

## Problem (verified)
- BBC SO's depth comes from mixing close and room microphones of the same players. We have two libraries that sound
  like those two positions (VSCO close, SSO hall) but a part can play only one (`sfz_render.py` one block per part;
  hybrids can layer, `designer.js` hybrid SFZ layers around line 417, but with no timing or phase alignment between
  two libraries).

## Changes
- `sfz` block key `blend`: a second library/patch played from the same notes, mixed under the main one.
  - Both renders share the humanised notes (same `t`, `v`, `c`), so the players match.
  - Per note, the second render is aligned to the first by onset (first sample over -40 dBFS, ±5 ms max shift) and
    the overall polarity checked (sign of the cross-correlation peak over the first 50 ms of a mid-range note).
  - Level by `blend.mix` (0 = main only, 1 = blend only), equal-power.
  - Typical use: VSCO violins as main ("close"), SSO 1st violins as blend ("tree"), the B2 hall match applied only
    to the VSCO side.
- Velocity mapping between the two libraries: each side keeps its own layer logic (`layer_span`) so both sit on
  their own safe layers.

## Schema
- `sfz.blend: {"library": "sso", "patch": "...", "mix": 0.4, "trim_db": 0}`; default absent. Row via
  `register_fields('sfz', ...)`.

## UI
- The mixer's mic position control (micpanel.js), when a part has `blend`, shows one slider "close <-> hall" bound
  to `blend.mix`. Nothing for parts without it.

## Agent instructions
- `microphones-for-recorded-parts.md` and `scoring-with-vsco.md`: when to use `blend` (exposed lines, strings at
  piano) and when not (fast passages: two sample sets smear).

## References
- Sound On Sound, BBC Symphony Orchestra review (mic positions and mixes):
  https://www.soundonsound.com/reviews/spitfire-audio-bbc-symphony-orchestra

## Tests
- `tests/test_sfz_layers.py`: a blend of a fixture with itself delayed 3 ms renders aligned (correlation > 0.99) and
  `mix: 0.5` gives equal-power level; a polarity-flipped copy is flipped back.

## Risks
- Two libraries tuned differently beat; measure each patch's mean pitch at ingest (YIN on the sustain) and correct
  the blend side by `tune` cents.

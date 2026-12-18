# Track B, PR B5: smooth VSCO velocity-layer seams

Status: plan only. No code changed.

## Problem (verified)
- VSCO patches with 2-4 layers jump in tone between adjacent velocities across a seam. `sfz_render.py` already keeps
  a part off seams (`layer_span`, `layer_span_hysteresis`, docstring lines 28-30), but a crescendo has to cross them.
- `sfz_core/src/blend.rs:97` `phase_align_blend` exists (used for hybrids) and is not used across velocity layers.

## Changes
- In `sfz_core` `plan_track` / `make_layer` (`render.rs:423`): optional `vel_xfade` band around each seam
  (default ±8 velocity steps). A note inside the band plays both layers, phase-aligned with `phase_align_blend`
  (cross-correlation over the first 50 ms, max lag 2 ms), equal-power crossfade by position in the band. Outside
  the band nothing changes.
- When the patch already has `xfin_*vel` / `xfout_*vel` crossfades, skip (the library did it).
- Round robin: both layers take the same `seq_position` so the pair stays matched.

## Schema
- `sfz.vel_xfade: 0..20` (velocity steps either side; 0 = off). Default 0 for old projects, 8 for new.

## UI
- None.

## Agent instructions
- `scoring-with-vsco.md`: "With `vel_xfade` on, `layer_span` can stay `trim`; crescendos may cross seams."

## References
- Phase-aligned crossfading of sampled layers: the method and its tests in `sfz_core/src/blend.rs` (PR 132).

## Tests
- Fixture with two layers (sine at different amplitudes and a phase offset): a velocity in the band gives a level
  between the two, no comb dip (spectrum flat within 1 dB), and correct alignment lag.
- Patch with `xfin_lovel`: `vel_xfade` ignored.

## Risks
- Doubles voices inside the band (CPU); bounded by the band width.

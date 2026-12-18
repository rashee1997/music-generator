# Track B, PR B4: per-voice spectral dynamics (brightness that follows the dynamic, brass "brassiness")

Status: plan only. No code changed. Needs Track A A1/A2 (filters and CC gain) merged first.

## Problem (verified)
- With few velocity layers (VSCO: 15 patches have one layer, 39 have two) a crescendo is only louder, not brighter.
  Real instruments get brighter as they get louder; brass adds high harmonics nonlinearly (wave steepening in the
  bore) above about mezzo-forte.
- `swell.rs:15` `spectral_bloom` exists but the SFZ path does not use it; `dsp.dynamic_tilt` (`scripts/dsp.py:592`)
  is a whole-track tilt and is off for wet parts.

## Changes
- In `sfz_core` (so the browser preview gets it): an optional per-voice "dynamic spectrum" stage after the region
  filters, driven by the same dynamic value that picks layers (velocity at note-on, CC curve while it plays):
  - Tilt: a first-order shelf pair around 1 kHz, `tilt_db = k * (dyn - dyn_layer)` where `dyn_layer` is the centre
    of the velocity layer actually playing, so it only fills the gap between layers (no double brightening when a
    patch has many layers). `k` per family: strings 6 dB, woodwinds 5, brass 9 (over the full 0-127 span).
  - Brass only: a mild waveshaper on the voice above `dyn` 80 (`y = x + a*x^3`, `a` rising from 0 to 0.15,
    oversampled x2, level-matched), which adds odd harmonics like nonlinear propagation does.
- Move `spectral_bloom` (`swell.rs`) into a shared function both crates can call; use it for held notes that swell
  (CC rising during the note) so the onset of brightness lags the level slightly (30-80 ms), as players do.

## Schema
- `sfz.spectral: {"on": true, "tilt_db": 6, "brass_drive": 0.15}`; default off for old projects, on (family values)
  for new. Rows via `register_fields('sfz', ...)`.

## UI
- None (JSON key only).

## Agent instructions
- `sfz-libraries.md` / `scoring-with-vsco.md`: "VSCO crescendos: keep `spectral` on; write the dynamic as a CC
  curve, not stepped velocities."
- Guide row text for `spectral`.

## References
- Stevenson and Campbell, nonlinear propagation and brass timbre (IOA):
  https://www.ioa.org.uk/system/files/proceedings/s_stevenson_dm_campbell_effects_of_non-linear_propagation_on_timbre_of_brass_instruments.pdf
- Hirschberg et al., "Shock waves in trombones", JASA 1996:

## Tests
- `tests/test_sfz_rs.py`: one-layer fixture, CC ramp 0->127 with `spectral.on`: centroid rises; with it off,
  centroid flat. Many-layer fixture: tilt stays within ±1 dB of zero at layer centres.
- `cargo test -p sfz_core spectral`: waveshaper output level matched within 0.5 dB; no aliasing above -80 dB for a
  4 kHz sine at 48 kHz.

## Risks
- Overdone brightness on loud string parts; family values are starting points to be tuned by his ear.

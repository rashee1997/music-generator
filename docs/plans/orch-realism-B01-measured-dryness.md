# Track B, PR B1: measured dryness per patch (VSCO gets its room, SSO keeps its hall)

Status: plan only. No code changed. Needs Track A (A0 at least) merged first.

## Problem (verified)
- `scripts/part_profile.py:46` puts `vsco`, `versilian`, `sonatina`, `sso` in `library_names`, so every part from
  either library resolves to `recorded_wet` (`resolve`, line 160): `input_dryness` 0.75 (line 39) cuts the room send
  to x0.25, and `render_natural.py:783` skips `dynamic_tilt` for wet tracks (`_is_wet_track`, line 711).
- That is right for SSO (recorded in a hall, about 2 s of tail in the samples) and wrong for VSCO 2 CE (close mics,
  little room): VSCO parts reach the stage almost dry, which is why they sound raw next to SSO.

## Changes
- New `scripts/sample_room.py`: measures a patch's own room from its samples, offline, once per patch, cached in
  `libs/sfz/<library>/.room_cache.json` keyed by patch path + mtime:
  - Pick up to 6 long notes (sustain or the longest staccato) across the range at mid velocity.
  - Tail: Schroeder backward integration of the release tail after the sample's own note-off or the end of its
    loudest 200 ms; T20 from -5 to -25 dB, reported as T60. (Reuse `mix_engine/measured_ir.py:88` `t30` maths.)
  - Direct-to-reverberant ratio (DRR): energy in the first 2.5 ms after onset over the rest, A-weighted.
  - Result: `{"t60_s": .., "drr_db": .., "dryness": 0..1}` where dryness maps DRR -> 0..1 linearly from -5 dB (wet,
    0) to +15 dB (dry, 1). Tune the two ends after measuring SSO and VSCO on his PC.
- `part_profile.resolve`: when a part plays SFZ and has no explicit `input_dryness`, use the measured dryness
  (fallback to the library default when the cache cannot be built). `library_names` stays only as the fallback.
- `render_natural.py:783`: `dynamic_tilt` runs when measured dryness > 0.5 (VSCO), stays off when below (SSO).

## Schema
- Part profile key `input_dryness` keeps its meaning and range; new value `"measure"` (default for SFZ parts) and a
  number still overrides. Row added through `preset_schema.register_fields('sfz', ...)` from A0:
  `room: {"dryness": "measure"|0..1}`.

## UI
- Mixer part panel (where `input_dryness` already sits, `app.js` EDIT_KEYS line 79): show "Measured: 0.82" beside the
  field when the value is `measure`. No new panel.

## Agent instructions
- `references/instruments-and-vocals/scoring-with-vsco.md`: "VSCO is close-miked: it gets the hall from the stage.
  Do not set `input_dryness` for VSCO parts; the engine measures it."
- `sfz-libraries.md`: SSO and VSCO lines say "room measured from the samples".
- `references/data/mix_defaults.json` notes on `recorded_wet` updated.

## References
- Schroeder, "New method of measuring reverberation time", JASA 1965:
- ISO 3382-1 (T20/T30, DRR terms).

## Tests
- `tests/test_part_profile.py`: a fixture dry sample (sine burst) measures dryness > 0.8; the same convolved with a
  synthetic 2 s exponential tail measures < 0.3; explicit `input_dryness: 0.4` wins.
- `tests/test_sample_room.py`: cache reused when mtime is unchanged, rebuilt when it changes.

## Risks
- Samples with baked-in fades can fool the tail fit: require at least 20 dB of decay to fit, else report and fall back.

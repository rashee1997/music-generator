# Track A, PR A2: amplitude, gain and pan controllers; volume hierarchy

Status: plan only. No code changed.

## Problem (verified)
- Only `volume`, `amplitude`, `amp_veltrack`, `pan` are parsed (`parse.rs:586` area). Velocity gain is
  `(vel/127)^(2*amp_veltrack/100)` (`render.rs:520`); there is no `amp_velcurve_N`, no key tracking, no CC gain.
- SSO: `gain_cc1` on 582 lines (every Performance patch: CC1 is the dynamic), `group_volume` on 452,
  `master_volume`, `width`, `amplitude_cc1`. Today CC1 moves only crossfades, so an SSO swell written as CC1 is flat.
- VSCO: patches read fine, but a project's CC11/CC7 curve reaches only a crossfade if the patch uses one.

## Changes (Rust `sfz_core` and `sfz_py.py`)
- Parse and apply, all time-varying from `Event.cc` with the 5 ms smoother from A1:
  `gain_onccN` / `gain_ccN` / `volume_onccN` (dB at CC 127, linear in CC), `amplitude_onccN` / `amplitude_ccN`
  (percent, multiplies), `pan_onccN`, `position`, `position_onccN`, `width`, `width_onccN` (stereo width of the
  sample, -100..100 %, M/S per sfzformat), `amp_keytrack` (dB per key) with `amp_keycenter`, `amp_velcurve_N`
  (points; linear between them, as sfzformat says; overrides `amp_veltrack` shape), `amp_random` (dB, per note),
  `pan_random`, `pan_veltrack`, `pan_keytrack` / `pan_keycenter`.
- Volume hierarchy: `global_volume`, `master_volume`, `group_volume` (dB, added) and `global_amplitude`,
  `master_amplitude`, `group_amplitude` (%, multiplied), read at their header level and not inherited as region
  `volume` (today an inherited `volume` on a `<group>` already works; the named ones do not).
- MIDI CC7 and CC10 default behaviour as sfizz: CC7 = volume curve, CC10 = pan, unless the patch maps them itself.
  Check sfizz's current behaviour with the A0 harness before choosing; document the choice in the status table.
- The per-voice gain becomes a per-block array (32 samples) rather than one number per note.

## Schema
- No project key. `sfz.cc` ("expression"/"volume"/"modwheel"/"none") keeps its meaning; the guide row says which
  controller each library reads (SSO: CC1, VSCO: CC11/CC7 per patch).

## UI
- None.

## Agent instructions
- `sfz-libraries.md`: "SSO Performance patches: set `"cc": "modwheel"` so the dynamics curve drives CC1." Check
  `references/data/sfz_libs.json` (or wherever `sso` defaults live) and set that default for SSO Performance
  instruments if it is not already.
- `guides.py` sfz rows: `cc` doc lists what each value sends.

## References
- https://sfzformat.com/opcodes/gain_onccN , /amplitude_onccN , /amp_velcurve_N , /width , /group_volume

## Tests
- Fixtures: sine, `gain_cc1=-24` with CC1 at 0 then 127: levels differ by 24 dB ±0.2. `amp_velcurve_64=0.25`:
  vel 64 measures -12 dB ±0.2 against vel 127. `width=0` on a stereo sample gives L == R.
  `group_volume=-6`: -6 dB ±0.1.
- Rust/Python parity in `tests/test_sfz_rs.py`.
- Conformance on SSO "1st Violins Performance Legato" with a CC1 swell: envelope correlation with sfizz >= 0.95.

## Risks
- SSO Performance parts get louder at high CC1 than today; trim stays per part.

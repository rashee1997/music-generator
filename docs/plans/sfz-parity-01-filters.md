# Track A, PR A1: filter opcodes (velocity, key centre, CC, second filter, random)

Status: plan only. No code changed.

## Problem (verified)
- `render.rs:523-531`: `fc = cutoff * 2^((pitch-60)*fil_keytrack/1200)`. The key centre is hard-coded to 60 and
  velocity never moves the cutoff.
- SSO: `fil_veltrack` on 358 lines (values 4800-11000 cents), `fil_keycenter` on 414, `cutoff_cc1` on 121,
  `fil2_type` / `cutoff2_cc1` in the Performance patches. None are parsed (`parse.rs:596-599` reads only
  `fil_type`, `cutoff`, `resonance`, `fil_keytrack`). A 1st-violins note stays near 1.1 kHz at every velocity, where
  sfizz opens it to about 17.6 kHz at velocity 127. This is the main reason SSO sounds muffled here.

## Changes (Rust `sfz_core` and `sfz_py.py`, same arithmetic)
- Parse: `fil_veltrack` (cents, default 0), `fil_keycenter` (default 60), `fil_random` (cents),
  `cutoff_onccN` / `cutoff_ccN` (cents at CC 127), `resonance_onccN` (dB), `fil_gain` (dB, for peaking/shelf
  types), and the same set with `2` (`fil2_type`, `cutoff2`, `resonance2`, `fil2_keytrack`, `fil2_keycenter`,
  `fil2_veltrack`, `cutoff2_onccN`).
- Cutoff per voice:
  `fc = cutoff * 2^( (key - fil_keycenter)*fil_keytrack/1200 + fil_veltrack*vel/127/1200 + rand(fil_random)/1200
  + sum_N cutoff_onccN * cc_N(t)/127 / 1200 )`, clamped to 20 Hz .. 0.45 sr.
- CC-driven cutoff is time-varying: the filter coefficients are recomputed every 32 samples from the note's CC curve
  (`Event.cc`, `render.rs:48`) with a one-pole smoother (time constant 5 ms) so a CC1 swell does not zipper.
  `dsp.rs:8` `biquad` becomes a stateful struct with `set_coeffs` so coefficients can change without resetting state.
- Filter types: add `lpf_1p`, `hpf_1p`, `bpf_1p`, `lpf_4p`, `hpf_4p`, `lpf_6p`, `pkf_2p`, `lsh`, `hsh`, `pink`
  (per sfzformat `fil_type`); unknown type -> the opcode report, region plays unfiltered (today it silently plays
  `lpf_2p`).
- Two filters in series when `fil2_type` is set.

## Schema
- Engine opcodes only; no project key. The status table (A0) moves these rows to "played".

## UI
- None. The browser preview gets it for free (`wasm_preview` uses `sfz_core`).

## Agent instructions
- `references/instruments-and-vocals/sfz-libraries.md`, SSO section: "SSO shapes dynamics with filter velocity
  tracking: play SSO dynamics with velocity (layer) and CC1 together; do not add an extra low-pass or tilt."
- Remove any guide text that told agents to brighten SSO by EQ (search `sfz-libraries.md`, `scoring-with-sso` notes).

## References
- https://sfzformat.com/opcodes/fil_veltrack , /fil_keycenter , /cutoff_onccN , /fil_type , /fil2_type
- Biquad formulas: RBJ Audio EQ Cookbook, https://www.w3.org/TR/audio-eq-cookbook/

## Tests
- Fixtures (A0 analytic): white noise, `cutoff=1000 fil_veltrack=2400`: -3 dB point 1000 Hz at vel 0 and 4000 Hz
  at vel 127 (±5 %). `fil_keycenter=72 fil_keytrack=100`: key 84 doubles the cutoff. `cutoff_cc1=1200` with a CC1
  ramp: centroid rises monotonically, no click (max sample-to-sample step below the noise floor + 6 dB).
- `tests/test_sfz_py_v2.py` + `tests/test_sfz_rs.py`: Rust and Python renders of the fixtures match within 1e-4.
- Conformance (A0) on SSO 1st Violins Sustain and Performance Legato: bands within ±1.5 dB of sfizz.
- `cargo test -p sfz_core filter`.

## Risks
- Every SSO render gets brighter at forte. That is the fix, but old SSO projects will change sound; the PR text says
  so. No opt-out key (it was a bug).

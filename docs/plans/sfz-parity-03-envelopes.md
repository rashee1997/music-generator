# Track A, PR A3: envelope generators (amp, filter, pitch) with velocity and CC modulation

Status: plan only. No code changed.

## Problem (verified)
- Parsed: `ampeg_delay/hold/attack/decay/sustain/release`, `ampeg_vel2attack`, `ampeg_vel2release` (`parse.rs`).
  Missing: `ampeg_start`, `ampeg_vel2delay/hold/decay/sustain`, every `ampeg_*_onccN`, `ampeg_dynamic`, release and
  decay shapes, and no filter or pitch envelope at all.
- SSO uses `ampeg_vel2decay` on 98 lines (short notes decay faster when loud); VSCO uses `ampeg_dynamic` (its one
  unread opcode).

## Changes (Rust `voice.rs` / `render.rs` and `sfz_py.py`)
- Amp EG: add `ampeg_start` (%), `ampeg_vel2delay/hold/decay/sustain` (added at vel 127, linear in vel), and
  `ampeg_<stage>_onccN` for every stage (seconds or % at CC 127). `ampeg_dynamic=1` re-reads the CC-driven stage
  values while the note plays (stage lengths follow CC); `=0` (default) samples them at note-on.
- Shapes: `ampeg_attack_shape`, `ampeg_decay_shape`, `ampeg_release_shape` (sfz v2 / ARIA: 0 linear, positive and
  negative bend). Default decay and release stay exponential as today; check sfizz's default with A0 first.
- `fileg_*` (filter EG: delay, start, attack, hold, decay, sustain, release, depth in cents, vel2depth, and the
  `_onccN` forms) acting on the A1 cutoff, and `pitcheg_*` (same stages, depth in cents) acting on the read rate.
  One `Envelope` struct serves all three.
- Envelope runs per 32-sample block with exact stage boundaries (no block-rounding of short attacks: compute the
  sample index of each stage start).

## Schema
- None at project level.

## UI
- None.

## Agent instructions
- `sfz-opcode-status.md` regenerated. No guide change: these are library behaviours an AI does not write.

## References
- https://sfzformat.com/opcodes/ampeg_vel2decay , /ampeg_dynamic , /fileg_depth , /pitcheg_depth , /ampeg_attack_shape

## Tests
- Fixtures: `ampeg_vel2decay=-0.5 ampeg_decay=1 ampeg_sustain=0`: decay time to -60 dB is 1.0 s at vel 0 and 0.5 s
  at vel 127 (±3 %). `fileg_depth=2400 fileg_attack=0.5` on noise: centroid rises over 0.5 s then holds.
  `pitcheg_depth=100 pitcheg_decay=0.2`: first 10 ms read one semitone sharp. `ampeg_attack_oncc1=1`: attack 0 s at
  CC1=0 and 1 s at CC1=127.
- `tests/test_sfz_rust_voice.py` updated for the new `Envelope`; Rust/Python parity.
- Conformance on SSO staccato patches (vel2decay) and a VSCO patch with `ampeg_dynamic`.

## Risks
- Envelope code is on the hot path; keep the per-block cost under 5 % of current render time (measure with
  `cargo bench` or a timed render of the probe score).

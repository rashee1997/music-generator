# Track A, PR A6: curves, controller defaults, pitch opcodes, and closing the gap list

Status: plan only. No code changed.

## Problem (verified)
- Not parsed: `<curve>` headers and `curveccN` / `amp_velcurve` points by curve index, `set_ccN` / `set_hdccN`
  (controller power-on defaults: SSO `set_cc1` on 212 lines, `set_cc21` on 64), `smoothccN`, `stepccN`,
  `label_ccN` / `label_keyN` / `sw_label` (labels; SSO `sw_label` 480 lines, VSCO `group_label`), `pitch_veltrack`,
  `pitch_random`, `bend_up` / `bend_down` / `bend_step`, `pitch_onccN`, `tune_onccN`, `group_tune` /
  `master_tune` / `global_tune`, `note_offset`, `octave_offset`, `rt_dead`, `amp_veltrack` negative values (check).
- Today a CC that the score never sends takes MIDI's power-on value (`render.rs:16`), not the patch's `set_ccN`,
  so SSO starts at the wrong CC1 position when a part sends no dynamics curve.

## Changes (Rust and `sfz_py.py`)
- `set_ccN` / `set_hdccN`: the patch's default for controller N, used when the note has no curve for N and the
  track has no constant `controls` entry (order becomes: note curve, track `controls`, patch `set_ccN`, MIDI default).
- `<curve>` headers with `curve_index` and `vNNN` points; any `_curveccN` opcode on gain, cutoff, pitch, pan, eq uses
  that curve; built-in curves 0-6 as sfzformat lists them.
- `smoothccN` (ms, one-pole on that controller, replaces the 5 ms default for it), `stepccN` (quantise).
- Pitch: `pitch_veltrack` (cents at vel 127), `pitch_random` (cents, per note), `pitch_onccN` / `tune_onccN`,
  `bend_up` / `bend_down` (cents; when a patch sets them they override `play.bend_range_cents`), `bend_step`,
  `group_tune` / `master_tune` / `global_tune`, `note_offset`, `octave_offset`.
- Labels: `label_ccN`, `label_keyN`, `sw_label`, `group_label`, `master_label`: parsed and exposed by
  `sfz_libs.py opcodes` (and the piano roll's Art menu, `mixer-ui/web/js/pianoroll.js:34`) so an AI can see what CC21
  or key 24 does in a patch.
- `rt_dead` (release trigger skipped when the attack voice already ended).
- Final sweep: run `sfz_libs.py opcodes` over SSO and VSCO and every other library registered in `references/data/presets/sfzlib/` (the list `sfz_libs.py` reads);
  every remaining unread opcode gets a row in the status table with "not planned" and a reason, or a follow-up
  issue. Target: zero unread opcodes in SSO and VSCO.

## Schema
- `sfz.controls` guide row: "overrides the patch's own `set_ccN` defaults".

## UI
- The piano roll's existing Art menu (`mixer-ui/web/js/pianoroll.js:34`) shows `sw_label` names next to the key
  numbers where the patch has them; the designer's SFZ instrument picker (`mixer-ui/web/js/designer.js:434-436`)
  has no keyswitch list, so nothing is added there. No new panel.

## Agent instructions
- `sfz-libraries.md`: "Each patch's controller labels: `python scripts/sfz_libs.py opcodes <lib> --patch <p>
  --labels`. Read them before writing `controls`."
- Co-pilot guide: same line.

## References
- https://sfzformat.com/headers/curve , /opcodes/set_ccN , /smoothccN , /pitch_veltrack , /bend_up , /label_ccN

## Tests
- Fixtures: `set_cc1=96` with `gain_cc1=-24` and no CC sent: level is -24 x 96/127 = -18.1 dB ±0.2 (A2 formula,
  linear in CC). A `<curve>` with v000=0 v127=1 v064=0.8 applied by
  `amp_velcurve`-style curve index: vel 64 at 0.8 ±0.01. `pitch_random=20`: 32 notes, SD of pitch between 8 and 14
  cents, same on re-render. `bend_up=1200` beats `play.bend_range_cents`.
- `tests/test_sfz_libs.py`: `opcodes --status-table` lists no "unread" row for SSO or VSCO fixtures.

## Coordination with [shared scripts modularization](scripts-modularization.md)

The shared `scripts/` modularization may proceed in unrelated domains while A6 is in flight, but A6's public
command and implementation paths are held stable for this PR: `scripts/sfz_libs.py`, `scripts/sfz_py.py`,
`scripts/sfz_render.py`, `scripts/preflight_lint.py`, `scripts/rust_engine/`, and their tests/fixtures. Do not
move these files or change how the native/WASM build finds them as part of A6. Keep the documented
`python scripts/sfz_libs.py opcodes ...` command working.

If a shared non-SFZ module needs to move, preserve its existing import/CLI path with a thin compatibility wrapper
and test both the wrapper and the new package import. Update documentation paths alongside that independent move.
After A8, the SFZ files can be assessed as a separate modularization slice; this plan does not pre-emptively
specify their destination package.

## Risks
- `set_ccN` changes the starting sound of every SSO part that sends no curve (it now starts where SSO meant).

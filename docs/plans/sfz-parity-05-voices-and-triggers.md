# Track A, PR A5: voice management and triggers (legato triggers, choke, delay, offsets, polyphony)

Status: implemented and merged as PR #171 (`5c8f2b23`, 2026-12-18).

## Problem (verified)
- `render.rs:704`: a region plays at note-on only when `trigger == "attack"`. Regions with `trigger=first` or
  `trigger=legato` never play. SSO has 93 of each (its legato patches pick the first-note and the connected-note
  samples this way), so SSO "Legato" patches lose their designed transitions here; the engine's own slur join
  (`render.rs:43`, `legato_overlap_s`) stands in for them.
- Choke: the parser reads a non-standard `off_group` (`parse.rs:601`, `render.rs:590`). Standard SFZ is `group` +
  `off_by` + `off_mode` (`fast` / `normal` / `time` with `off_time`). SSO uses `off_by` on 188 lines and
  `off_mode` on 186, so its legato self-choke and keyswitch chokes do not happen.
- Not parsed: `delay` / `delay_random` / `delay_onccN` (SSO staccato patches use `delay=0.04`), `offset_random`
  (72 SSO groups, `=10000`), `offset_onccN`, `polyphony` / `note_polyphony` / `note_selfmask`, `sustain_cc` /
  `sustain_sw` / `sostenuto_*` (pedal is a fixed CC64 rule, `render.rs:651`), `count`, `sw_up` / `sw_down` /
  `sw_previous` / `sw_vel`, `lochan`/`hichan`, `lobend`/`hibend`, `lobpm`/`hibpm`, `on_loccN`/`on_hiccN`
  (CC-triggered regions), `lohdccN`/`hihdccN`, `loprog`/`hiprog`.

## Changes (Rust `render.rs` `plan_track` and `sfz_py.py` in step)
- Triggers, following sfzformat `trigger`:
  - `first`: plays only when no other note is held on this part (mono line view of held notes, pedal ignored).
  - `legato`: plays only when another note is held at this note-on.
  - `release_key`: keep as today; `release`: add the sustain-pedal hold rule (plays at pedal-up if the key was
    released under the pedal).
  - A part's `legato: true` articulation (engine slur join) and a patch with `first`/`legato` regions: when the patch
    has them, the slur join's overlap logic is skipped and the patch's own regions decide; the join stays for patches
    without them. This is the behaviour change SSO legato needs.
- Choke: `group`, `off_by`, `off_mode` (`fast` = 6 ms fade as today's `off_group`, `normal` = the region's own
  release, `time` = `off_time`), `off_shape` (ARIA, linear default). Keep `off_group` as a read-only alias, with a
  report line, so no existing patch breaks.
- Note start: `delay` (s), `delay_random` (uniform 0..value), `delay_onccN`; `offset_random` (samples, uniform
  0..value), `offset_onccN`. Random draws use the existing per-track seeded stream (`render.rs:7`) so a render repeats.
- Loops: `loop_crossfade` (s, equal-power across the loop seam, using the existing `dsp.rs` `xfade_loop`), which A8's
  `loop_auto` writes; today only the auto-loop path crossfades.
- Polyphony: `polyphony` (per region/group, oldest voice stolen with a 6 ms fade), `note_polyphony` with
  `note_selfmask` (on = a new same-key note steals only quieter or equal voices). Keep the track-level
  `polyphony=256` cap (`render.rs:83`).
- Pedal: `sustain_cc` (default 64), `sustain_sw` (off = the region ignores the pedal), `sustain_lo` threshold.
  The existing pedal rule (`render.rs:651`) reads the chosen controller.
- Keyswitch variants: `sw_up`, `sw_down`, `sw_previous`, `sw_vel` (`current`/`previous`), `sw_lolast`/`sw_hilast`
  ranges; `count` (play N times then stop); `on_loccN`/`on_hiccN` (a CC crossing into range triggers the region,
  e.g. pedal noise), `lohdccN`/`hihdccN` (0..1 high-definition range), `lobend`/`hibend`, `lochan`/`hichan` (we send
  channel 1; report regions on other channels), `lobpm`/`hibpm` (project tempo at the note).

## Schema
- `sfz.legato_overlap_s` stays; its guide row says "ignored when the patch has its own legato triggers".
- No new keys.

## UI
- None.

## Agent instructions
- `sfz-libraries.md`, SSO section: "SSO Legato patches choose transitions themselves (first/legato triggers). Write
  slurred notes with a small overlap (the default) and articulation `legato`; do not add portamento bends."
- `scoring-with-vsco.md`: VSCO has no legato triggers; the slur join stays the way to phrase it (until Track B PR B8).

## References
- https://sfzformat.com/opcodes/trigger , /off_by , /off_mode , /delay_random , /offset_random , /note_polyphony ,
  /sustain_cc , /on_loccN , /sw_previous

## Tests
- Fixtures: two regions `trigger=first` (sine 440) and `trigger=legato` (sine 880): a detached pair plays 440, 440;
  an overlapped pair plays 440, 880. `group=1 off_by=1 off_mode=time off_time=0.1`: the first note is gone 0.1 s
  after the second starts (±5 ms). `delay=0.04`: onset 40 ms late ±1 ms. `offset_random=1000` with 16 hits: start
  offsets spread over 0..1000 samples, the same spread on a second render.
- `tests/test_sfz_slur_and_env.py`: a patch with legato triggers skips the slur join; a patch without keeps it.
- Conformance: SSO "1st Violins Legato" legato phrase, onsets ±2 ms and band levels against sfizz.

## Risks
- SSO legato patches change audibly (now as designed). Old projects that relied on the slur join through SSO legato
  patches will sound different; the PR text says so.

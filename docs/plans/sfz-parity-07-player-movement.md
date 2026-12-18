# Track A, PR A7: player movement in the SFZ engine (delayed vibrato, bow attack and release, legato blend)

Status: plan only. No code changed. Needs A1-A5 merged (filters, CC gain, envelopes, LFOs, triggers).
Asked for by Rasheedh on 2026-12-18. sfizz and sforzando do not do this; it goes beyond parity, so it is off for old
projects and on for new ones.

## What he asked for
1. **Delayed vibrato and pitch drift**: a pitch LFO of 4.5-6 Hz, ±8-15 cents, fading in 300-600 ms after note-on,
   with tiny random micro-tuning per note.
2. **Bowed attack and release shaping**: a gentle low-pass sweep and a small level swell over the first
   100-250 ms (bow pressure engaging the string), and a -5 to -10 cent pitch dip in the release tail (bow lifting).
3. **Legato transition blending**: when a new note starts while the previous one is held, crossfade the two over
   40-80 ms with a fast pitch glide, so two separate samples sound like one bow stroke or breath.
And: **it must not clash with the humaniser or render_natural.**

## Who already does what today (verified)
| Movement | Already done by | Where |
|---|---|---|
| Per-note micro-tuning (phrase drift, just intonation, high-note sharpening) | humaniser, note field `c` (cents) | `sfz_render.py:392-396`; `sfz_py` reads `c` itself |
| Optional extra per-onset detune | `sfz.bend_wander_cents` (default 0) | `sfz_render.py:137`, `:214`, `:346-347` |
| Vibrato with delayed onset, random rate/depth per note | render_natural, track `vibrato` (`depth_cents`, `rate_hz`, `delay_ms`) | `render_natural.py:1441-1600`; **GM/SF2 path only**: an SFZ track returns at `render_natural.py:1166` before it |
| Per-note level arch on a mono line (hold decay, release dip) | `sfz.note_dyn` | `sfz_render.py:66-84` |
| Glide into a slurred note (-20 cents to 0 over 40 ms) and slur overlap | `sfz.slur_glide_cents`, `slur_glide_s`, `legato_overlap_s` | `sfz_render.py:321-322`, `:311` |
| Score glides / meend (`gl`, `gs`) | humaniser / score; bowed strings clamped to ±200 cents | `render_natural.py:1528-1531` |
| Timing and velocity spread | humaniser, before any engine | `sfz_render.py` docstring "Humanization ... happens before this" |
| Recorded vibrato | the samples themselves: VSCO has `...SusVib` and `...SusNV` pairs (e.g. `OboeSusVib` / `OboeSusNV`, `ContrabassSusVB` / `ContrabassSusNV`); SSO sustains carry vibrato, SSO adds more on CC21 (A4) | library files |

## The no-clash rule: one owner per movement
A new `player` stage in `sfz_core` owns only what nobody owns on the SFZ path, and reads the same keys the GM path
already reads instead of inventing new ones:
- **Micro-tuning**: owned by the humaniser (`c`). The player stage adds no per-note random tuning. When the
  humaniser is off for the part, it still adds none; `bend_wander_cents` stays the only extra, as today.
- **Delayed vibrato**: owned by the player stage on SFZ parts, configured by the track's existing `vibrato` object
  (same keys and same `VIBRATO_DEFAULT` table, `render_natural.py:102`), so a project gets the same vibrato whether a
  part plays GM or SFZ. It never stacks on recorded vibrato:
  - patch with a vibrato and a non-vibrato twin (VSCO `...Vib` / `...NV`): play the NV sample at the onset and
    crossfade (equal power, phase-aligned with `blend.rs:97`) into the Vib sample over `delay_ms` to `delay_ms + 300`
    ms. That is a real delayed vibrato from real samples, no LFO.
  - non-vibrato patch with no twin: the LFO you described (rate from `vibrato.rate_hz`, default 4.5-6 Hz by family;
    depth `vibrato.depth_cents`, default 8-15; fade-in starting at `delay_ms`, 300-600 ms; rate and depth wander per
    note with the same 1/f drift `humanize.rs:33` already uses, seeded per track).
  - vibrato sample with no twin, or SSO with CC21 vibrato in use: player-stage vibrato off (the sample or the
    patch already has it). The renders report which case each part got.
  - `vibrato: false` on the track turns the stage off, as on the GM path.
- **Bow attack**: owned by the player stage, but only as a per-voice envelope inside the voice (gain and A1 filter
  offset), never by writing CC, so it multiplies with the part's dynamics curve instead of fighting it. Applies to
  sustain and legato articulations of bowed strings and winds, notes longer than 300 ms; the sweep is
  `cutoff_offset` from -1200 cents to 0 over 100-250 ms and level from -3 dB to 0 over the same time (scaled by
  velocity: softer = slower). Skipped when the sample's own attack already rises slower than the sweep (measured
  once per sample: time to -3 dB of its first 500 ms peak, cached with the B1 room cache) and on SSO Performance
  patches whose CC1 already shapes the attack.
- **Release dip**: owned by the player stage: -5 to -10 cents over the release stage, bowed strings only, skipped
  when the note has a score glide (`gl`) or the next note is slurred (the legato blend handles that join).
  `note_dyn` keeps the level side of the release; the player stage adds only pitch.
- **Legato blend**: owned by the SFZ engine, one implementation:
  - patch with its own legato triggers (SSO, A5): the patch decides; the player stage adds nothing.
  - other patches (VSCO): replaces today's `slur_glide_*` + `legato_overlap_s` join when `player.legato` is on.
    The new note starts while the old one is held; the two are crossfaded over 40-80 ms (shorter for faster
    passages: `min(80, 0.25 x the new note's length)` ms, never under 40), phase-aligned at the crossfade start.
    The glide is a fraction of the interval, not the whole interval: the new note starts
    `min(0.3 x interval, 100 cents)` flat or sharp and settles over the crossfade, and the old note bends the same
    way during its fade. Full-interval portamento only when the score asks for it (`gl`, `art: "portamento"`),
    where the humaniser's glide and its ±200-cent clamp for bowed strings already apply.
  - When `player.legato` is off, today's slur join stays exactly as it is.
- **Timing**: untouched. The player stage never moves a note start or changes velocity (the humaniser owns that).

## Changes
- `sfz_core/src/player.rs` (new): the stage above, run per voice per 32-sample block after the A3 envelopes and
  before the B4 spectral stage. Inputs: the voice, its note event (`c`, `gl`, `legato`, articulation), the track's
  `vibrato` object, the patch's twin map, the cached sample-attack measure.
- Vib/NV twin map: `sfz_libs.py` builds it at ingest from file names (`Vib`/`VB` vs `NV`, same instrument stem) and
  stores it in the library registry; an instrument preset can set it by hand (`"vib_twin": "<patch>"`).
- `sfz_py.py`: the same stage in numpy (it is the reference), same arithmetic.
- `sfz_render.py`: passes the track `vibrato` object and `art` into the block for SFZ parts; `slur_glide_*` stays
  for `player.legato: false`.
- `render_natural.py`: no behaviour change. One assert: an SFZ track never reaches the GM vibrato code.

## Schema
- `sfz.player: {"vibrato": true, "attack": true, "release_dip_cents": -7, "legato": true}`; `false` = whole
  stage off. Default: off for projects made before this PR, on for new. Rows via
  `preset_schema.register_fields('sfz', ...)` (A0; the function lives in
  `scripts/quality/preset_schema.py:64`, the root `scripts/preset_schema.py` is an import alias).
- The track `vibrato` object is unchanged (`depth_cents`, `rate_hz`, `delay_ms`, `model`); its guide row now says
  "also drives SFZ parts".
- Instrument preset key `vib_twin` (string, patch path) for libraries whose file names do not show the pair.

## UI
- None on screen. (His rule: no extra panels.) The designer's SFZ layer ⋯ menu "Opcodes this engine skips" (A0)
  also prints the player case per patch: "delayed vibrato: NV->Vib crossfade" / "LFO" / "off (recorded vibrato)".

## Agent instructions
- `AGENTS.md` / `CHECKLIST.md` (trim to stay at 300 lines): "SFZ parts: vibrato is the track `vibrato` object, same
  as GM. Do not add `bend_wander_cents` or CC21 vibrato on top of `player.vibrato`. Micro-tuning comes from the
  humaniser only."
- `references/mixing/humanization.md` and `references/mixing/humanization-model.md`: the owner table above, short.
- `sfz-libraries.md` and `scoring-with-vsco.md`: VSCO Vib/NV pairs give a real delayed vibrato; SSO uses CC21.
- Co-pilot and JSON box guides (`mixer-ui/api/guides.py`): the `player` rows and the one-owner rule in one line.

## References
- Delayed vibrato onset and rate/extent in string playing: Geringer and Allen, "An analysis of vibrato among high school
  and university violin and cello students", JRME 2004, and Mellody and Wakefield,
  "The time-frequency characteristics of violin vibrato", JASA 2000. Read them
  before fixing the family defaults; his numbers (4.5-6 Hz, ±8-15 cents, 300-600 ms) are the starting values.
- Bow attack transients: Guettler and Askenfelt, "Acceptance limits for the duration of pre-Helmholtz transients in
  bowed string attacks", JASA 1997.
- Sample-based legato and transition modelling: Lindemann, "Music synthesis with reconstructive phrase modeling",
  IEEE Signal Processing Magazine 2007.

## Tests
- `tests/test_sfz_player.py` (Python reference) and `cargo test -p sfz_core player`:
  - NV/Vib twin fixture (sine vs 5 Hz FM sine): pitch-modulation depth near 0 for the first `delay_ms`, full after
    `delay_ms + 300` ms.
  - LFO case: depth reaches the set cents ±10 % after the fade, rate within ±0.2 Hz, two notes differ in rate/depth.
  - Recorded-vibrato patch: player adds no modulation (pitch track identical to the stage off).
  - A note with humaniser `c = +12`: its mean pitch offset is +12 ±1 cents with the stage on and off (no second
    micro-tuning).
  - Attack: centroid and level rise over the sweep on a fast-attack fixture; unchanged on a slow-attack fixture.
  - Release dip: -7 cents ±1 at the end of the release; none on a slurred note or a note with `gl`.
  - Legato: two overlapped notes a major third apart, crossfade length 40-80 ms, glide starts 100 cents away and
    settles, no level dip deeper than 1.5 dB in the join; a patch with `trigger=legato` regions gets no player legato.
  - `player: false` renders bit-identical to before this PR.
- `tests/test_sfz_slur_and_env.py`: `player.legato: false` keeps today's slur join.
- `tests/test_sfz_rs.py`: Rust and Python renders of the fixtures match within 1e-4.

## Coordination with [shared scripts modularization](scripts-modularization.md)

Keep the SFZ player boundary stable while A7 is active: `scripts/sfz_render.py` continues to own SFZ track setup,
`scripts/sfz_py.py` remains the Python reference, and `scripts/rust_engine/sfz_core/` remains the shared native
and WASM implementation. Do not relocate these files, alter their build paths, or combine player movement with a
package move. The unrelated `scripts/` domains can be modularized independently.

Preserve `render_natural.py`'s documented behavior and its GM/SFZ dispatch boundary. If the general refactor moves
the track `vibrato` contract or any shared humanizer helper, keep the current import/API available and run both
the GM vibrato tests and A7's SFZ movement tests; no new per-note movement owner may be introduced by the
reorganization. Once A8 is complete, review the SFZ group for a dedicated migration slice with compatibility
wrappers for existing imports and commands.

## Risks
- Twin detection by file name can pair the wrong files; the ingest report lists every pair it made.
- A fixed attack sweep on every note becomes its own pattern; the sweep length and depth take small per-note
  variation from the same seeded stream.

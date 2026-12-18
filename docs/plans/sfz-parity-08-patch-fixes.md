# Track A, PR A8: fix SFZ patches once, per project (JSON fix presets)

Status: plan only. No code changed. Separate from A0-A7; needs A0 (its conformance report finds what to fix).
Asked for by Rasheedh on 2026-12-18: change the SFZ files once to get what we want, instead of changing it at every
render, wherever a fixed change is enough. Revised the same day on his word: **the fixes are project presets**, so
each project keeps its own fix list and its own fixed copies; the library itself carries only true library mistakes.

## Is it worth it (the answer he asked for first)
Yes, as one small PR, for changes that stay the same on every render of a project. No, as a stand-in for the engine PRs.
- **Presets do not do this today (verified).** A library preset (`references/data/presets/sfzlib/<lib>.json`,
  keys `LIB_KEYS` at `sfz_libs.py:59`) holds playback options (`play`: auto_loop, min_release_s, same_key, interp,
  sub_hp) and `instruments` (articulation -> patch). `sso.json` has neither. Nothing edits a patch's opcodes.
- **What a one-time fix can do:** velocity-layer crossfades (opcodes the sampler already reads, `parse.rs:551`
  `xfin_lovel` ...), a delayed vibrato built from VSCO's no-vibrato / vibrato sample pairs with envelopes, tuning,
  level and loop corrections the A0 harness finds, controller defaults and labels. A fixed patch plays the same in
  sfizz, the Rust sampler and the browser preview.
- **What it cannot do:** anything that changes per note or per project (vibrato LFO wander, legato joins, the
  humaniser, room, sections), and it cannot make the sampler read an opcode it skips. SSO stays muffled until A1.

## Problem (verified)
- `sfz_libs.find_patch` (`sfz_libs.py:633`) returns the library's own file; there is no place to correct a patch.
- Fixes wanted in one project but not another (a softer vibrato delay for one score) have no home at all.
- Several Track B and A7 steps compute per render what never changes per render: B5 crossfades layer seams per note
  (`render.rs:423` `make_layer`); A7 pairs VSCO `...NV` / `...Vib` patches at render. Both can be written once.
- Library mistakes found by A0 (a sample a few cents off, a loop that clicks, one region 3 dB hot) have nowhere to be
  fixed except as a render setting in every project.

## Changes
1. **A new preset kind, `sfz_fixes`**, one file per library: `<kind>/<library>.json` =
   `{"library": "vsco2_ce", "rules": [...]}`. It uses the existing three preset layers (`scripts/presets.py:18-22`,
   later wins, merged key by key):
   - **skill** (`references/data/presets/sfz_fixes/`): only true library mistakes every project wants (a sample
     out of tune, a clicking loop, a region 3 dB hot), each with `why` and `found_by`. Shipped empty until A0 finds
     some.
   - **the user's library** (`~/.config/music-generator/presets/sfz_fixes/`, PR 103): fix lists he saved to reuse.
     Read by every project but applied only where the project opts in (below); it never overrides a shipped name.
   - **project** (`<project>/presets/sfz_fixes/<library>.json`): the project's own fixes. This is where an AI writes
     them.
   A project file can turn off a skill rule by its `id` (`"off": ["vsco2_ce/loop-oboe-c4"]`) and pull in a saved
   user-library list (`"use": ["my_vsco_strings"]`). `presets.copy_preset('sfz_fixes', name, ...)`
   (`presets.py:194`) copies a project's list into the user library and back, as for other kinds.
   Each rule: `{"id": "...", "match": "<glob on patch path>", "op": "...", ..., "why": "..."}`.
   Ops (closed list; an unknown op is an error):
   - `set` / `remove`: opcodes on headers matched by `where` (`{"header": "region", "has": {"lokey": 60}}`).
   - `vel_xfade`: `{"width": 8}` writes `xfin_lovel`/`xfin_hivel`/`xfout_lovel`/`xfout_hivel` and widens each
     region's `lovel`/`hivel` by the width so adjacent layers overlap; `xf_velcurve=power`. Skips patches that
     already have velocity crossfades.
   - `vib_twin`: `{"nv": "OboeSusNV", "vib": "OboeSusVib", "delay_ms": 350, "fade_ms": 300}` writes one new patch
     (`OboeSusDelayedVib`) holding both: NV regions with `ampeg_hold` = delay and `ampeg_decay` = fade
     (`ampeg_sustain=0`), Vib regions with `ampeg_delay` = delay and `ampeg_attack` = fade. Same `seq_*` on both so
     round robins stay paired. Linear fades until A3 adds envelope shapes, then equal-power.
   - `tune`: cents per patch or per region (from A0's measured mean pitch).
   - `level`: dB per region (from A0's level map), `loop`: replacement `loop_start`/`loop_end`.
   - `defaults`: `set_ccN` values; `labels`: `label_ccN` / `sw_label` text.
2. **Applier** `scripts/sfz_patchfix.py` (Python, one implementation): reads the patch with the existing parser path
   that resolves `#include` / `#define` (`sfz_py.py`), applies the skill rules, then the used user-library lists,
   then the project's rules, in that order, and writes the fixed copy into the **project**:
   `<project>/libs/sfz/_fixed/<library>/<same relative path>.sfz`, with `<control> default_path=` pointing back at
   the original sample folder, so no sample is copied and the installed library (checksums in `lock.json`,
   `sfz_libs.py verify`) is never touched. Two projects can fix the same patch differently. Skill-only fixes (no
   project file) go to the skill's `libs/sfz/_fixed/` and are shared. Each fixed file starts with a comment block
   listing the rules applied, their layer and `why`.
   Runs before a render when the merged rules' signature or the source file's mtime changed (signature in
   `_fixed/<library>/fixes.json`), so editing the project file is enough; `python scripts/sfz_libs.py fix <library>
   --project <dir>` runs it by hand, `--dry-run` lists every patch and rule first.
3. **Lookup**: `find_patch` (`sfz_libs.py:633`) takes the project and returns that project's `_fixed` copy when one
   exists, else the skill's, else the original; a block with `"fixed": false` gets the original. The mixer server
   serves the same copy to the browser preview (`mixer-ui/api/sfzpreview.py`), so sfizz, the Rust sampler and the
   WASM preview all play the project's fixed patch.
4. **Rust**: no engine change. `sfz_core` gets one test that parses every fixed fixture and checks the written
   crossfade and envelope opcodes are read (so a fix never relies on an opcode the sampler skips; the applier also
   refuses an op whose opcodes are on the A0 "unread" list and says which PR adds them).
5. **One owner per change** (the A7 rule): a baked fix wins over the render-time version of the same thing.
   B5 already skips patches with velocity crossfades; A7 uses a `vib_twin` patch when present and adds no vibrato
   to it; the renders report "fixed patch" in the opcode line.

## Schema
- New preset kind `sfz_fixes` (`library`, `rules`, `off`, `use`; rule keys `id`, `match`, `where`, `op`, op
  arguments, `why`, `found_by`), validated by `sfz_patchfix.problems()` and declared with
  `preset_schema.register_fields('sfz_fixes', ...)`; added to the kinds list in `presets.py`'s docstring.
  The library preset (`sfzlib`) gets no new key.
- `sfz` block: `fixed: true|false` (default true), row via `register_fields('sfz', ...)` (A0).
- Instrument articulation maps may name a written patch (`"sustain": "OboeSusDelayedVib"`).

## UI
- None on screen. The designer's SFZ layer ⋯ menu "Opcodes this engine skips" (A0) also lists the fixes applied to
  the selected patch.

## Agent instructions
- `AGENTS.md` / `CHECKLIST.md` (keep the 300-line cap): "To change how an SFZ patch plays in a project (layer seam,
  delayed vibrato pair, tuning, level, loop, controller default), write a rule in the project's
  `presets/sfz_fixes/<library>.json` with `why`; it applies before the next render. Only a true library mistake goes
  in the skill's `sfz_fixes`, with `found_by`. Do not work round a patch with per-part trims or EQ."
- `references/instruments-and-vocals/sfz-libraries.md`: the op list with one example each, and the line on what a
  fix cannot do (per-note movement, room, opcodes the sampler skips).
- `scoring-with-vsco.md`: the delayed-vibrato patches the VSCO fix list writes, by name.
- Co-pilot and JSON box guides (`mixer-ui/api/guides.py`): the `fixed` row.

## References
- sfzformat: https://sfzformat.com/opcodes/xfin_lovel , /xf_velcurve , /ampeg_hold , /default_path , /set_ccN
- Licences: fixed copies are derived files and stay on the user's machine (never committed); the library's
  `share_alike` flag and `LICENCES.md` (`sfz_libs.py:353`) cover them.

## Tests
- `tests/test_sfz_patchfix.py`:
  - `vel_xfade` on a two-layer fixture writes overlapping ranges and crossfade opcodes; a render at the seam is
    between the two layer levels; a patch that already crossfades is left alone.
  - `vib_twin` on a sine (NV) / FM-sine (Vib) pair: no pitch modulation before `delay_ms`, full after
    `delay_ms + fade_ms`, level within 1 dB through the fade.
  - `tune` -4 cents measures -4 ±0.5; `set` / `remove` on a `where` match touch only matching regions.
  - The library folder's checksums are unchanged after `fix`; a second `fix` with no changes writes nothing.
  - An op that needs an unread opcode is refused with the PR that adds it.
- `tests/test_sfz_libs.py`: `find_patch` returns the project's fixed copy; two projects with different rules get
  different copies; a project `off` id drops a skill rule; `use` pulls in a user-library list; `fixed: false` gives
  the original.
- `cargo test -p sfz_core fixed_fixtures`.

## Risks
- A glob can match more patches than meant; `fix --dry-run` lists every patch and rule before writing.
- Per-project copies cost disk only for the .sfz text (samples are never copied).
- The `vib_twin` fade is not phase-aligned (A7's render-time crossfade is); on solo lines A7 may still sound
  smoother. The fix report says which pairs were baked.

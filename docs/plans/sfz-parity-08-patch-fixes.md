# Track A, PR A8: fix SFZ patches once, per project (JSON fix presets)

Status: plan only. No code changed. Separate from A0-A7; needs A0 (its conformance report finds what to fix) and A5 (`loop_crossfade` for `loop_auto`).
Asked for by Rasheedh on 2026-12-18: change the SFZ files once to get what we want, instead of changing it at every
render, wherever a fixed change is enough. Revised the same day on his word: **the fixes are project presets**, so
each project keeps its own fix list and its own fixed copies; the library itself carries only true library mistakes.
Revised again on his word: **the fix step is mandatory and gated**. Every SFZ library a project plays has a reviewed
fix preset, and turning fixes off needs a written reason, the same way `mics: false` needs `mics_reason` (PR 107).
Revised a third time on his design (2026-12-18): the fixes are an **opcode-level overlay on the parsed patch**
(selectors by key range, group, sample name; overrides before the region table is built), with loop and tail repair
computed once and stored in the project file. His divisi and stage-position ideas are owned by B7 and the track's
placement keys (item 6 says why).

## Is it worth it (the answer he asked for first)
Yes, as one small PR, for changes that stay the same on every render of a project. No, as a stand-in for the engine PRs.
- **Presets do not do this today (verified).** A library preset (`references/data/presets/sfzlib/<lib>.json`,
  keys `LIB_KEYS` at `sfz_libs.py:60`) holds playback options (`play`: auto_loop, min_release_s, same_key, interp,
  sub_hp) and `instruments` (articulation -> patch). `sso.json` has neither. Nothing edits a patch's opcodes.
- **What a one-time fix can do:** velocity-layer crossfades (opcodes the sampler already reads, `parse.rs:1051`
  `xfin_lovel` ...), a delayed vibrato built from VSCO's no-vibrato / vibrato sample pairs with envelopes, tuning,
  level and loop corrections the A0 harness finds, controller defaults and labels. A fixed patch plays the same in
  sfizz, the Rust sampler and the browser preview.
- **What it cannot do:** anything that changes per note or per project (vibrato LFO wander, legato joins, the
  humaniser, room, sections), and it cannot make the sampler read an opcode it skips. SSO stays muffled until A1.

## Problem (verified)
- `sfz_libs.find_patch` (`sfz_libs.py:633`) returns the library's own file; there is no place to correct a patch.
- Fixes wanted in one project but not another (a softer vibrato delay for one score) have no home at all.
- Several Track B and A7 steps compute per render what never changes per render: B5 crossfades layer seams per note
  (`render.rs:696` `make_layer`); A7 pairs VSCO `...NV` / `...Vib` patches at render. Both can be written once.
- Library mistakes found by A0 (a sample a few cents off, a loop that clicks, one region 3 dB hot) have nowhere to be
  fixed except as a render setting in every project.

## Changes
1. **A new preset kind, `sfz_fixes`**, one file per library: `<kind>/<library>.json` =
   `{"library": "vsco2_ce", "review": "...", "rules": [...]}`. It uses the existing three preset layers (`scripts/presets.py:19-23`,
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
   Each rule: `{"id": "...", "match": "<glob on patch path>", "where": {...}, "op": "...", ..., "why": "..."}`.
   **Selectors** (`where`, all given must hold; none = every region of the matched patches): `"key": "60..72"`
   (region key range overlaps it; note names allowed), `"vel": "1..64"`, `"group": 2` (the SFZ `group` number),
   `"sample": "<regex on the sample path>"`, `"header": "global|master|group|region"` (default region),
   `"has": {"opcode": value}` (exact opcode match), `"trigger": "attack|release|first|legato"`.
   Ops (closed list; an unknown op is an error):
   - `set` / `remove`: inject, override or delete opcodes on the selected regions, e.g. `tune`, `amp_veltrack`,
     `ampeg_attack`, `loop_start`, `xfin_locc1` (the sampler already reads `xfin_loccN` / `xf_cccurve`,
     `parse.rs:1047,1056`).
   - `vel_xfade`: `{"width": 8}` writes `xfin_lovel`/`xfin_hivel`/`xfout_lovel`/`xfout_hivel` and widens each
     region's `lovel`/`hivel` by the width so adjacent layers overlap; `xf_velcurve=power`. Skips patches that
     already have velocity crossfades.
   - `vib_twin`: `{"nv": "OboeSusNV", "vib": "OboeSusVib", "delay_ms": 350, "fade_ms": 300}` writes one new patch
     (`OboeSusDelayedVib`) holding both: NV regions with `ampeg_hold` = delay and `ampeg_decay` = fade
     (`ampeg_sustain=0`), Vib regions with `ampeg_delay` = delay and `ampeg_attack` = fade. Same `seq_*` on both so
     round robins stay paired. Uses A3 segment shapes (`ampeg_decay_shape` / `ampeg_attack_shape`) for equal-power
     envelope curves once A3 is active (linear fallback otherwise). Note: because `vib_twin` uses `ampeg` envelopes
     rather than `xfin_*`/`xfout_*` crossfade opcodes, `render.rs` (`any_xf`) does not automatically trigger
     `phase_align_blend` across the NV/Vib overlap unless opted in (see item 5 and Risks).
   - `tune`: cents per patch or per region (from A0's measured mean pitch).
   - `level`: dB per region (from A0's level map), `loop`: replacement `loop_start`/`loop_end`.
   - `defaults`: `set_ccN` values in `<control>` (paired with `<control>` `set_ccN` initial value support in
     `parse.rs` so patches play with expected controller defaults on load); `labels`: `label_ccN` / `sw_label` text.
   - `loop_auto` (his loop repair): for regions with no usable sustain loop, `sfz_patchfix.py analyse` reads the WAV
     once, hashes the decoded audio PCM frames (so container/metadata tag edits never trigger false invalidations),
     finds a loop between zero crossings in the steady part (RMS within 1 dB, autocorrelation peak above 0.9 at the
     period, loop at least 0.5 s) and **writes the numbers into the project rule**:
     `"computed": {"<sample>": {"loop_start": n, "loop_end": n, "loop_crossfade": s, "pcm_sha1": "..."}}`, emitted as
     `loop_mode=loop_continuous` + those opcodes. Renders read the stored numbers and never re-analyse. A sample
     whose PCM checksum no longer matches is skipped with a gate WARN until `analyse` is run again. Needs
     `loop_crossfade` in the sampler (added in A5); until then the applier refuses it, as for any unread opcode.
   - `tail_match` (his uneven releases): `analyse` measures each region's release tail (time from note-off level to
     -60 dB on the RMS envelope) and stores a per-region `ampeg_release` that brings every region of the patch to
     the patch's median tail time, clamped to 0.5x-2x of the measured value. Stored and reused the same way
     (keyed with `pcm_sha1`).
   Output is deterministic: rules apply in file order (skill, used user lists, project), regions are written in the
   patch's order, numbers with fixed precision, so the same rules give byte-identical fixed files.
2. **Applier** `scripts/sfz_patchfix.py` (Python, one implementation), an overlay on the parsed tree, not a text
   edit: it parses the patch with the existing parser path (`sfz_py.py`: `#include`, `#define`, `\` to `/`,
   `/* ... */` and `//` comments, `<control>` / `<global>` / `<master>` / `<group>` / `<region>` inheritance,
   including `<control>` `default_path` resets), so each region carries every opcode it inherits; applies the skill
   rules, then the used user-library lists, then the project's rules, in that order, to that tree; then writes the
   result **flattened** (one `<control>` block if needed, followed by one `<region>` per region with all its opcodes,
   no includes) into the **project**. It is written to a file rather than handed to the Rust engine in memory so the
   same fixed patch plays in sfizz (the A0 conformance check), the Rust sampler and the browser preview:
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
4. **Mandatory, with a gate** (`scripts/sfz_fixes_gate.py`, row `preflight.sfz_fixes`, wired into
   `scripts/preflight_lint.py` next to `mics_gate.rows`, line 1046; same style as `scripts/quality/mics_gate.py:83`; the root
   `scripts/mics_gate.py` is now an import alias, and `sfz_fixes_gate.py` stays at the root as
   `scripts-modularization.md` promises until A8 lands):
   - For every SFZ library the score's tracks play (`sfz:<lib>/...`, an `sfz` block, or a hybrid's SFZ layer), the
     project has `presets/sfz_fixes/<library>.json` with a `review` line: one sentence on what was checked and what
     the rules do, e.g. `"review": "A0 report: no faults; vel_xfade on VSCO strings for the crescendos"`. A file
     with `"rules": []` is fine when its `review` says why nothing is needed.
   - Or the score (or one track) says `"sfz_fixes": false` with `"sfz_fixes_reason": "<one line>"`; a part block's
     `"fixed": false` needs `"fixed_reason"` the same way.
   - FAIL: `review` or a reason missing, under 3 characters, or still `CHOOSE`; a rule without `why`; a rule the
     applier rejects (unknown op, bad glob, an op that needs an opcode the sampler skips, from A0's list); a fix
     file for a library the score does not play is a WARN (left over).
   - PASS lines name the library, the rule count and the `review` text, so the render report shows what was changed.
   - Old projects (no `sfz_fixes` file and no key, made before this PR): WARN only, the original patches play, as
     the mics gate does for scores with no `mics`.
   - New projects: `scripts/setup_project.py` (beside the `mics` placeholder, line 451) and the mixer's instrument
     assign (`mixer-ui/api/gatepanel.py:135` `assign_instrument`) write `presets/sfz_fixes/<library>.json` with
     `"review": "CHOOSE"` the first time a library is used, so the preflight stops until an agent reviews it.
   - The gate judges whether the choice is recorded and the rules are valid, never whether they suit anyone's taste.
5. **Rust (`sfz_core`) alignment & tests**:
   - No AST-overlay engine change in Rust (fixes arrive as standard flattened `.sfz` files).
   - Ensure `parse.rs` parity items needed by fixed patches are covered by A0-A7 before A8 lands: `Patch::cc_used`
     includes audio/filter CC maps (`gain_cc`, `amplitude_cc`, `pan_cc`, `width_cc`, `cutoff_cc`, `resonance_cc`,
     `cutoff2_cc`, `resonance2_cc`); `<control>` parses `set_ccN` defaults and allows empty `default_path=` resets;
     `off_by` is accepted alongside `off_group`; `loop_crossfade` is read (A5); and `blend.rs` hoists `raw_w`
     allocation out of the per-sample loop.
   - `sfz_core` gets a `fixed_fixtures` test that parses every fixed fixture and checks that all written crossfade,
     `<control>` `set_ccN`, loop, and envelope opcodes are read (`Patch::unread` is empty), so a fix never relies on
     an opcode the sampler skips; the applier also refuses an op whose opcodes are on the A0 "unread" list and names
     which PR adds them.
6. **One owner per change** (the A7 rule): a baked fix wins over the render-time version of the same thing.
   B5 already skips patches with velocity crossfades; A7 uses a `vib_twin` patch when present and adds no vibrato
   to it; the renders report "fixed patch" in the opcode line. Two of his overlay ideas belong elsewhere:
   - **Virtual layers and divisi** (duplicate regions with their own `tune`, `offset`, `pan`, `delay`): owned by B7.
     Fixed duplicates in a patch give every player the same offset and detune on every note, which is the chorus
     sound B7 replaces; B7 builds the extra players as in-memory copies of the regions at load (no WAV copied) with
     a fresh seeded draw per note. A8 has no duplicate op, and the gate refuses rules that add regions (except
     `vib_twin`, which merges two existing patches).
   - **Stage position and radiation** (`x_pos`, `y_pos`, `z_pos`, `directivity_profile`): the position is owned by
     the track's placement keys (`azimuth`, `distance`, `elevation`, read by `mic_rig.seat_of`, `mic_rig.py:78`),
     which already load with the project every time; directivity is owned by B3 (from the instrument family, or the
     track's `directivity` key). Writing them into a patch would give each two owners, so the gate refuses
     `x_` opcodes in fix rules and names the track key to use instead.

## Schema
- New preset kind `sfz_fixes` (`library`, `review`, `rules`, `off`, `use`; rule keys `id`, `match`, `where`, `op`,
  op arguments, `computed`, `why`, `found_by`), validated by `sfz_patchfix.problems()` and declared with
  `preset_schema.register_fields('sfz_fixes', ...)` (`scripts/quality/preset_schema.py:64`); added to the kinds list in `presets.py`'s docstring.
  The library preset (`sfzlib`) gets no new key.
- `sfz_fixes` file key `review` (string, required; `CHOOSE` fails).
- Rule keys added: `where` selectors (`key`, `vel`, `group`, `sample`, `header`, `has`, `trigger`) and the
  `computed` map (`loop_start`, `loop_end`, `loop_crossfade`, `ampeg_release`, `pcm_sha1`) that `loop_auto` /
  `tail_match` fill (written by `analyse`, never by hand).
- Score and track keys `sfz_fixes: false` + `sfz_fixes_reason` (string, required with false), in `mix_schema.py`
  beside `mics` / `mics_reason`.
- `sfz` block: `fixed: true|false` (default true) + `fixed_reason` (required with false), rows via
  `register_fields('sfz', ...)` (A0).
- Instrument articulation maps may name a written patch (`"sustain": "OboeSusDelayedVib"`).

## UI
- None on screen. The designer's SFZ layer `...` menu "Opcodes this engine skips" (A0) also lists the fixes applied to
  the selected patch.

## Agent instructions
- `AGENTS.md` rules table (beside the "Every score chooses its microphones" row, line 141), keeping the 300-line cap:
  **"Every SFZ library is reviewed for fixes"**: each library a score plays has `presets/sfz_fixes/<lib>.json` with a
  `review` line (rules may be empty), or `sfz_fixes: false` / `fixed: false` with a reason. `CHOOSE`, an empty
  `review`, a missing reason or an invalid rule fails `preflight.sfz_fixes`; old projects warn.
- `CHECKLIST.md`: a numbered step after "Microphones chosen" (line 472): run `python scripts/sfz_conformance.py` on
  each patch the score plays (A0), read the report, write the project's fix file with `review`, run
  `python scripts/sfz_libs.py fix <lib> --project <dir> --dry-run`, and check `preflight.sfz_fixes` passes. The
  plan's instrument line says in plain words what was fixed.
- Also in `AGENTS.md` / `CHECKLIST.md`: "To change how an SFZ patch plays in a project (layer seam,
  delayed vibrato pair, tuning, level, loop, controller default), write a rule in the project's
  `presets/sfz_fixes/<library>.json` with `why`; it applies before the next render. Only a true library mistake goes
  in the skill's `sfz_fixes`, with `found_by`. Do not work round a patch with per-part trims or EQ."
- `CHECKLIST.md` step: for a library with clicking or missing loops or uneven releases, add `loop_auto` /
  `tail_match` rules and run `python scripts/sfz_patchfix.py analyse <lib> --project <dir>` once; commit nothing
  from `_fixed/`, the numbers live in the project's fix file.
- `references/instruments-and-vocals/sfz-libraries.md`: the op list with one example each, and the line on what a
  fix cannot do (per-note movement, room, opcodes the sampler skips).
- `scoring-with-vsco.md`: the delayed-vibrato patches the VSCO fix list writes, by name.
- Co-pilot and JSON box guides (`mixer-ui/api/guides.py`): the `sfz_fixes` file shape, the `review` line and the
  `fixed` / `sfz_fixes: false` reason rule, so an outside AI writing JSON meets the gate first time.
- `references/spatial/mic-rigs.md` style: a short `references/instruments-and-vocals/sfz-fixes.md` with the rule,
  three example files (VSCO strings with `vel_xfade`, a VSCO oboe `vib_twin`, an SSO file with `"rules": []` and a
  review line) and what each gate message means.

## References
- sfzformat: `xfin_lovel`, `xf_velcurve`, `ampeg_hold`, `default_path`, `set_ccN`, `loop_crossfade`, `off_by`
- Licences: fixed copies are derived files and stay on the user's machine (never committed); the library's
  `share_alike` flag and `LICENCES.md` (`sfz_libs.py:353`) cover them.

## Tests
- `tests/test_sfz_patchfix.py`:
  - `vel_xfade` on a two-layer fixture writes overlapping ranges and crossfade opcodes; a render at the seam is
    between the two layer levels; a patch that already crossfades is left alone.
  - `vib_twin` on a sine (NV) / FM-sine (Vib) pair: no pitch modulation before `delay_ms`, full after
    `delay_ms + fade_ms`, level within 1 dB through the fade (using equal-power A3 envelope shapes).
  - `tune` -4 cents measures -4 +/- 0.5; `set` / `remove` on a `where` match touch only matching regions.
  - The library folder's checksums are unchanged after `fix`; a second `fix` with no changes writes nothing.
  - An op that needs an unread opcode is refused with the PR that adds it.
  - Selectors: `key: "60..72"`, `group: 2`, `sample` regex and `trigger` each touch only matching regions on a
    fixture with inherited `<master>` / `<group>` opcodes; the flattened copy renders the same as the original
    (null test below -90 dB) when the rule list is empty; two runs give byte-identical files.
  - `loop_auto` on a sine with a clicking loop: the stored loop renders with no step above -60 dB at the seam;
    metadata-only WAV header edits keep `pcm_sha1` valid, while changing the audio PCM frames makes the rule a WARN
    and leaves the old numbers unused. `tail_match`: two regions with 0.4 s and 1.2 s tails end within 10 % of the
    median. A rule that adds arbitrary regions or sets an `x_` opcode is refused.
- `tests/test_sfz_libs.py`: `find_patch` returns the project's fixed copy; two projects with different rules get
  different copies; a project `off` id drops a skill rule; `use` pulls in a user-library list; `fixed: false` gives
  the original.
- `tests/test_sfz_fixes_gate.py`: a score with an SFZ part and no fix file fails (new project) or warns (old
  project); `review: "CHOOSE"` fails; a filled `review` with empty rules passes; `sfz_fixes: false` without a
  reason fails and with one passes; `fixed: false` needs `fixed_reason`; a rule without `why` fails; an unused
  library's file warns; a hybrid's SFZ layer counts as playing that library.
- `tests/test_setup_project_fx.py` (setup) and a new `tests/test_gatepanel_sfz_fixes.py` (mixer assign): first use
  of a library writes the `CHOOSE` file, a second use does not overwrite it.
- `cargo test -p sfz_core fixed_fixtures`.

## Coordination with [shared scripts modularization](scripts-modularization.md)

A8's SFZ tools are a single user-facing workflow and must not be stranded by the broader `scripts/` restructuring.
Keep these root command/import paths stable through A8: `scripts/sfz_libs.py`, `scripts/sfz_patchfix.py`,
`scripts/sfz_fixes_gate.py`, `scripts/preflight_lint.py`, `scripts/setup_project.py`, `scripts/presets.py`,
`scripts/sfz_render.py`, and `scripts/rust_engine/`. New commands remain invocable as written in this plan
(`python scripts/sfz_libs.py fix ...` and `python scripts/sfz_patchfix.py analyse ...`).

Implementation helpers may live in a cohesive package only if the existing root modules stay as thin, tested
entrypoints/facades and the SFZ workflow does not acquire another overlay or registry layer. The parser,
patch applier, gate, preset loading, and preview/native lookup must have one clear owner each. Keep project-local
fixed files and preset paths unchanged. The broader modularization's SFZ migration happens after A8, in a
separate change that updates imports, references, instructions, and CI path filters together.

## Risks
- A glob can match more patches than meant; `fix --dry-run` lists every patch and rule before writing.
- A mandatory gate adds a step to every new SFZ project; the `CHOOSE` file and a one-line `review` keep it short,
  and old projects only warn.
- Per-project copies cost disk only for the `.sfz` text (samples are never copied).
- The `vib_twin` envelope fade does not trigger `render.rs`'s `any_xf` phase-aligned blend (`phase_align_blend` only
  activates on `cc_driven` or `xfin_*`/`xfout_*` crossfade opcodes); on exposed solo lines A7's render-time
  phase-aligned crossfade may sound smoother than baked `vib_twin` envelopes unless `render.rs` is opted in for
  overlapping twin regions. The fix report notes which pairs were baked.

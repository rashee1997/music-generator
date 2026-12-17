# PR 4: one shared Rust JSON decoder and curve helper for the wasm engines

Status: plan only. No code changed.

## Problem (verified)
- Two hand-rolled JSON parsers that are near-clones: `wasm_preview/src/mjson.rs:1-227` and
  `sfz_core/src/spec.rs:20-195` (same `Json` enum shape, same escape table, same number scan at `mjson.rs:220`
  and `spec.rs:185`). They differ: `spec.rs:179-182` accepts `NaN` as null; `mjson.get` returns `&NULL` while
  `spec.get` returns `Option`.
- Four `points`/`interp` copies: `model_voice.rs:216-227`, `spec.rs:201-212`, `sfz_core/src/dsp.rs:173-191`,
  `src/clap_host.rs:218-234`.
- Four getter spellings: `mjson.rs:66-69`, `model_voice.rs:321-323`, `spec.rs:197-199`, `parse.rs:478-480`.

## Changes
1. New `sfz_core/src/json.rs` (dependency-free; the crate already compiles to pyo3 and wasm32):
   `Json` enum, `parse`, the union API (`get -> Option`, `path(&[&str])`, `has`, `num(k, d)`, `as_f64`,
   `as_str`, `as_arr`, `is_null`, `truthy`, `set`, `keys`, `merged`), plus `points(&Json) -> Vec<(f64, f64)>` and
   `interp(&[(f64, f64)], f64) -> f64`.
2. `sfz_core/src/spec.rs`: re-export the shared type, keep only `read_spec` (`:230-327`).
3. `wasm_preview/src/mjson.rs`: becomes `pub use sfz_core::json::*;` (wasm_preview already depends on sfz_core,
   `wasm_preview/Cargo.toml:14`). `model_voice.rs` call sites move to the shared accessors.
4. `sfz_core/src/dsp.rs:173-191`, `voice.rs`'s test helper and `src/clap_host.rs:218-234` delegate to `interp`
   (clap_host converts its serde value to pairs first).
5. Documented behaviour: the merged parser accepts `NaN` as null (as `spec.rs` did) and returns the first
   duplicate key (as both did; Python keeps the last - pre-existing, noted, not changed).

## Tests
- `cargo test` in `sfz_core`, `wasm_preview` (host target) and `spatial_core`.
- New parser tests in `sfz_core`: escapes, `\u`, UTF-8, numbers, `NaN`, duplicate keys, trailing text.
- A cross-check test that `sfz_core::json::parse` and the old `mjson` behaviour agree on a fixture set
  (kept as a test file before deleting the old code).
- `python scripts/setup_skill.py --check`: `preview_dsp.wasm current ABI 13` still passes (no exported signature
  changes).

## Agent instructions
- `references/workflow/custom-scripts.md` (if it speaks about the Rust engines) and `docs/system_architecture.md`:
  the Rust crates share `sfz_core::json`; a new preset field decodes through its accessors, not a new parser.

## References
- `references/instruments-and-vocals/sfz-libraries.md`: one line that the browser preview and the native engine
  read the same JSON decoder.
- `references/plugins/README`-level docs only if the CLAP host's helper changes are user-visible (they are not).

## Risks
- The merged parser is slightly more permissive (`NaN`): documented and tested.

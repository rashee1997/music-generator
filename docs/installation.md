# Installation & Environment Setup

Everything lives inside the skill folder and is gitignored (`.venv/`, `libs/`, `mixer-ui/web/wasm/*.wasm`, `scripts/rust_engine/target/`, `scripts/rust_engine/wasm_preview/target/`). No symlinks or junctions are required.

## One-Command Setup

Run from the skill root:

```bash
python scripts/setup_skill.py
```

What `scripts/setup_skill.py` does automatically:
1. Creates `.venv/` inside the skill folder and installs `requirements.txt` (pass `--with-ears` to also install `requirements-ears.txt`).
2. Checks for `cargo` / `rustup`; if missing, downloads and installs `rustup` non-interactively, then ensures the `wasm32-unknown-unknown` target is installed.
3. Installs `maturin` into `.venv/` (if needed) and builds + installs `musicgen_dsp_rs` into `.venv/` (`maturin develop --release`).
4. Builds `wasm_preview` (`wasm32-unknown-unknown`) and copies `preview_dsp.wasm` to `mixer-ui/web/wasm/preview_dsp.wasm`.
5. Downloads `sfizz_render` into `libs/engine/` and the default SFZ library (`vsco2_ce`) into `libs/sfz/`.

### Useful Flags

- `python scripts/setup_skill.py --sfz vsco2_ce,vpo` — install specific SFZ libraries into `libs/sfz/`.
- `python scripts/setup_skill.py --sfz none` — install `sfizz_render` without downloading SFZ sample libraries.
- `python scripts/setup_skill.py --skip-sfz` — set up `.venv/`, Python deps, and both Rust engines only.
- `python scripts/setup_skill.py --skip-rust` — set up `.venv/`, Python deps, and SFZ assets only.

## How to Check Your Installation

Run the built-in health check:

```bash
python scripts/setup_skill.py --check
```

This verifies:
- `.venv` Python exists and `numpy`, `scipy`, `soundfile`, `mido` import cleanly.
- `musicgen_dsp_rs` is installed in `.venv` and reports `musicgen_dsp_rs.version()`.
- `musicgen_dsp_rs current`: the installed build exports every kernel its source registers. An old build still
  imports after a `git pull`, and each caller then falls back to numpy (SFZ voices about 4x slower), so rerun
  `setup_skill.py` when this row fails.
- `cargo` + `wasm32-unknown-unknown` target are available.
- `mixer-ui/web/wasm/preview_dsp.wasm` exists and is non-empty, and is not older than its source
  (`preview_dsp.wasm current`); an out-of-date build is refused by the mixer, which then previews with Web Audio.
- The mixer asks the same questions at startup (`scripts/engine_build_check.py`, `GET /api/startup`) and shows a
  notice when either build is out of date.
- `sfizz_render` exists in `libs/engine/`.
- At least one SFZ library exists in `libs/sfz/`.

### Manual Verification Commands

- Rust offline engine tests: `cargo test --manifest-path scripts/rust_engine/Cargo.toml`
- Rust WASM preview tests: `cargo test --manifest-path scripts/rust_engine/wasm_preview/Cargo.toml`
- Python + Rust parity & mixer API tests: `.venv/Scripts/python.exe -m pytest tests/test_rust_parity.py tests/test_rust_streaming.py tests/test_rust_wire.py tests/test_mixer_stems_only.py`

## Shared `libs/` Discovery (No Symlinks)

`scripts/sfz_libs.py` (`find_engine()`, `find_patch()`, `resolve_entry_dir()`) and `mixer-ui/api/gatepanel.py` automatically search:
1. The active project's `libs/sfz/` and `libs/engine/` (if present), then
2. The skill's shared `libs/sfz/` and `libs/engine/`.

Projects no longer need `mklink /J` or `ln -s` to share SFZ libraries or `sfizz_render`.

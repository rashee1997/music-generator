"""engine_build_check.py - is the compiled engine as new as its source?

Two compiled pieces ship with the skill and are rebuilt by `python scripts/setup_skill.py`:
  musicgen_dsp_rs     the PyO3 extension (scripts/rust_engine). Every caller falls back to numpy when a function is
                      missing, so an old build after a pull renders correctly but slower (SFZ voices about 4x).
  preview_dsp.wasm    the mixer's realtime preview (scripts/rust_engine/wasm_preview). The worklet refuses a build whose
                      ABI it does not speak and the mixer drops to the slower Web Audio path.

Neither failure is loud on its own, so `setup_skill.py --check` and the mixer's startup both ask here. The list of
what the extension must export is read from its own source (the `wrap_pyfunction!` / `add_class::<>` lines of
rust_engine/src/lib.rs, with `#[pyfunction(name = ...)]` renames), so a new kernel needs no edit here. Standard library only.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST_LIB = ROOT / 'scripts' / 'rust_engine' / 'src' / 'lib.rs'
WASM_SRC = ROOT / 'scripts' / 'rust_engine' / 'wasm_preview' / 'src' / 'lib.rs'
WASM_OUT = ROOT / 'mixer-ui' / 'web' / 'wasm' / 'preview_dsp.wasm'
WORKLET = ROOT / 'mixer-ui' / 'web' / 'js' / 'preview-worklet.js'
REBUILD = 'run python scripts/setup_skill.py'


def rust_exports(lib_rs: Path = RUST_LIB) -> list[str]:
    """The Python names musicgen_dsp_rs registers, from its lib.rs."""
    try:
        src = lib_rs.read_text(encoding='utf-8')
    except OSError:
        return []
    names = re.findall(r'wrap_pyfunction!\(\s*(?:[A-Za-z_][\w]*::)*([A-Za-z_]\w*)\s*,', src)
    names += re.findall(r'add_class::<\s*(?:[A-Za-z_][\w]*::)*([A-Za-z_]\w*)\s*>', src)
    # a function registered under another Python name: #[pyfunction(name = "version")] fn version_py
    renamed = {}
    for f in [lib_rs, *sorted(lib_rs.parent.glob('*.rs'))]:
        try:
            text = f.read_text(encoding='utf-8')
        except OSError:
            continue
        for py, rs in re.findall(r'#\[pyfunction\(\s*name\s*=\s*"(\w+)"[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*'
                                 r'(?:pub(?:\([^)]*\))?\s+)?fn\s+(\w+)', text):
            renamed[rs] = py
    return [renamed.get(n, n) for n in dict.fromkeys(names)]


def rust_status() -> dict:
    """{ok, installed, missing, message}: whether the importable musicgen_dsp_rs has everything its source exports."""
    want = rust_exports()
    try:
        import musicgen_dsp_rs as ext                      # noqa: PLC0415 - optional, and only asked here
    except ImportError as exc:
        return dict(ok=False, installed=False, missing=want,
                    message=f'the Rust engine (musicgen_dsp_rs) is not installed ({exc}): renders use the slower '
                            f'numpy paths; {REBUILD}')
    missing = [n for n in want if not hasattr(ext, n)]
    if missing:
        shown = ', '.join(missing[:4]) + (f' and {len(missing) - 4} more' if len(missing) > 4 else '')
        return dict(ok=False, installed=True, missing=missing,
                    message=f'the Rust engine build is older than its source (missing {shown}): renders use the '
                            f'slower numpy paths for those steps; {REBUILD}')
    return dict(ok=True, installed=True, missing=[], message='')


def _int_after(pattern: str, path: Path):
    try:
        m = re.search(pattern, path.read_text(encoding='utf-8'))
    except OSError:
        return None
    return int(m.group(1)) if m else None


def wasm_status(wasm_out: Path = WASM_OUT) -> dict:
    """{ok, built, abi_source, abi_worklet, message}: whether preview_dsp.wasm exists and is not older than its source.

    The built file's ABI cannot be read without a wasm runtime, so "older" is by modification time: a pull that
    changes the engine's source touches it, a rebuild rewrites the .wasm after it."""
    abi_src = _int_after(r'fn\s+abi_version\s*\(\s*\)\s*->\s*u32\s*\{\s*(\d+)', WASM_SRC)
    abi_js = _int_after(r'const\s+ABI\s*=\s*(\d+)', WORKLET)
    out = dict(ok=True, built=wasm_out.is_file(), abi_source=abi_src, abi_worklet=abi_js, message='')
    if abi_src is not None and abi_js is not None and abi_src != abi_js:
        out.update(ok=False, message=f'preview-worklet.js speaks ABI {abi_js} but wasm_preview is ABI {abi_src}')
        return out
    if not out['built']:
        out.update(ok=False, message=f'preview_dsp.wasm is not built: the mixer previews with Web Audio; {REBUILD}')
        return out
    # the preview crate and the cores it links (spatial, SFZ): any of their sources newer than the module means a rebuild
    crates = [WASM_SRC.parent.parent, ROOT / 'scripts' / 'rust_engine' / 'spatial_core',
              ROOT / 'scripts' / 'rust_engine' / 'sfz_core']
    srcs = [p for c in crates for p in [c / 'Cargo.toml', *sorted((c / 'src').glob('*.rs'))]]
    newest = max((os.path.getmtime(p) for p in srcs if p.is_file()), default=0.0)
    if newest > os.path.getmtime(wasm_out) + 1.0:
        out.update(ok=False, message=f'preview_dsp.wasm is older than its source: the mixer may refuse it and '
                                     f'preview with Web Audio; {REBUILD}')
    return out


def status() -> dict:
    """Both checks, and the messages of the failing ones."""
    r, w = rust_status(), wasm_status()
    return dict(ok=r['ok'] and w['ok'], rust=r, wasm=w, messages=[m for m in (r['message'], w['message']) if m])


if __name__ == '__main__':
    import json
    print(json.dumps(status(), indent=2))

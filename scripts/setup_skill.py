#!/usr/bin/env python3
"""Unified skill environment bootstrap & health check.

Sets up everything inside the skill folder (gitignored, zero symlinks):
  1. `.venv/` + `requirements.txt` (and optional `requirements-ears.txt`)
  2. Rust toolchain (`rustup` auto-installed if missing) + `wasm32-unknown-unknown`
  3. `musicgen_dsp_rs` PyO3 extension installed into `.venv/` (`maturin develop --release`)
  4. `preview_dsp.wasm` (`wasm_preview`) built and copied to `mixer-ui/web/wasm/preview_dsp.wasm`, and every plugin's
     Rust source in `plugins/` built to its `.wasm` (`scripts/plugin_host.py build`, docs/PLUGINS.md)
  5. `sfizz_render` engine -> `<skill>/libs/engine/` and SFZ library -> `<skill>/libs/sfz/`

Usage:
  python scripts/setup_skill.py              # full install (venv + rust + wasm + sfizz + vsco2_ce)
  python scripts/setup_skill.py --check      # verify all components without modifying anything
  python scripts/setup_skill.py --sfz none   # skip SFZ sample download
  python scripts/setup_skill.py --sfz vsco2_ce,vpo
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = SKILL_ROOT / '.venv'
RUST_ENGINE_DIR = SKILL_ROOT / 'scripts' / 'rust_engine'
WASM_PREVIEW_DIR = RUST_ENGINE_DIR / 'wasm_preview'
WASM_OUT = SKILL_ROOT / 'mixer-ui' / 'web' / 'wasm' / 'preview_dsp.wasm'
LIBS_SFZ = SKILL_ROOT / 'libs' / 'sfz'
LIBS_ENGINE = SKILL_ROOT / 'libs' / 'engine'


def venv_python() -> Path:
    if os.name == 'nt':
        return VENV_DIR / 'Scripts' / 'python.exe'
    return VENV_DIR / 'bin' / 'python'


def venv_bin_dir() -> Path:
    return VENV_DIR / ('Scripts' if os.name == 'nt' else 'bin')


def cargo_bin_dir() -> Path:
    home = Path(os.environ.get('CARGO_HOME') or (Path.home() / '.cargo'))
    return home / 'bin'


def build_env() -> dict:
    env = os.environ.copy()
    paths = [str(venv_bin_dir()), str(cargo_bin_dir())]
    if env.get('PATH'):
        paths.append(env['PATH'])
    env['PATH'] = os.pathsep.join(paths)
    env['VIRTUAL_ENV'] = str(VENV_DIR)
    return env


def run(cmd, cwd=None, env=None, check=True):
    print(f'  $ {" ".join(str(c) for c in cmd)}', flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd or SKILL_ROOT), env=env, check=check)


def ensure_venv(with_ears=False):
    py = venv_python()
    if not py.exists():
        print(f'[1/5] Creating virtual environment at {VENV_DIR} ...', flush=True)
        run([sys.executable, '-m', 'venv', str(VENV_DIR)])
    else:
        print(f'[1/5] Using existing virtual environment at {VENV_DIR}', flush=True)

    env = build_env()
    has_pip = subprocess.run([str(py), '-m', 'pip', '--version'], env=env, capture_output=True).returncode == 0
    if not has_pip:
        subprocess.run([str(py), '-m', 'ensurepip', '--upgrade'], env=env, capture_output=True)
        has_pip = subprocess.run([str(py), '-m', 'pip', '--version'], env=env, capture_output=True).returncode == 0

    def pip_install(*args):
        if has_pip:
            run([py, '-m', 'pip', 'install', *args], env=env)
        elif shutil.which('uv'):
            run(['uv', 'pip', 'install', '--python', str(py), *args], env=env)
        else:
            raise RuntimeError('Neither pip (in .venv) nor uv is available to install packages')

    if has_pip:
        run([py, '-m', 'pip', 'install', '--upgrade', 'pip'], env=env)
    req = SKILL_ROOT / 'requirements.txt'
    if req.exists():
        pip_install('-r', str(req))
    if with_ears:
        req_ears = SKILL_ROOT / 'requirements-ears.txt'
        if req_ears.exists():
            pip_install('-r', str(req_ears))


def _find_tool(name, env):
    w = shutil.which(name, path=env.get('PATH'))
    if w:
        return w
    cand = cargo_bin_dir() / (f'{name}.exe' if os.name == 'nt' else name)
    return str(cand) if cand.exists() else None


def ensure_rust():
    print('[2/5] Checking Rust toolchain & wasm32-unknown-unknown target ...', flush=True)
    env = build_env()
    if not (_find_tool('cargo', env) and _find_tool('rustup', env)):
        print('  Rust not found — downloading and installing rustup ...', flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            if os.name == 'nt':
                installer = Path(tmp) / 'rustup-init.exe'
                urllib.request.urlretrieve('https://win.rustup.rs/x86_64', installer)
                run([installer, '-y', '--default-toolchain', 'stable', '--default-host', 'x86_64-pc-windows-gnu'], env=env)
            else:
                installer = Path(tmp) / 'rustup-init.sh'
                urllib.request.urlretrieve('https://sh.rustup.rs', installer)
                run(['sh', str(installer), '-y'], env=env)
        env = build_env()

    rustup = _find_tool('rustup', env)
    if not rustup:
        raise RuntimeError('rustup installation failed or not on PATH')
    targets = subprocess.check_output([rustup, 'target', 'list', '--installed'], env=env, text=True)
    if 'wasm32-unknown-unknown' not in targets.split():
        print('  Installing wasm32-unknown-unknown target ...', flush=True)
        run([rustup, 'target', 'add', 'wasm32-unknown-unknown'], env=env)
    else:
        print('  wasm32-unknown-unknown already installed', flush=True)


def build_rust_engines():
    print('[3/5] Building & installing musicgen_dsp_rs into .venv ...', flush=True)
    env = build_env()
    py = venv_python()
    chk = subprocess.run([str(py), '-m', 'maturin', '--version'], env=env, capture_output=True, text=True)
    if chk.returncode != 0:
        run([py, '-m', 'pip', 'install', 'maturin'], env=env)
    run([py, '-m', 'maturin', 'develop', '--release', '--manifest-path', str(RUST_ENGINE_DIR / 'Cargo.toml')],
        cwd=RUST_ENGINE_DIR, env=env)

    print('[4/5] Building preview_dsp.wasm -> mixer-ui/web/wasm/preview_dsp.wasm ...', flush=True)
    cargo = _find_tool('cargo', env) or 'cargo'
    run([cargo, 'build', '--manifest-path', str(WASM_PREVIEW_DIR / 'Cargo.toml'),
         '--target', 'wasm32-unknown-unknown', '--release'], cwd=WASM_PREVIEW_DIR, env=env)
    built = WASM_PREVIEW_DIR / 'target' / 'wasm32-unknown-unknown' / 'release' / 'preview_dsp.wasm'
    WASM_OUT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built, WASM_OUT)
    print(f'  Wrote {WASM_OUT} ({WASM_OUT.stat().st_size} bytes)', flush=True)
    print('  Building the plugins\' WebAssembly (plugins/*/Cargo.toml) ...', flush=True)
    run([venv_python(), str(SKILL_ROOT / 'scripts' / 'plugin_host.py'), 'build'], cwd=SKILL_ROOT, env=env)


def ensure_sfz(sfz_libs_arg):
    print('[5/5] Setting up SFZ engine & libraries inside <skill>/libs/ ...', flush=True)
    env = build_env()
    py = venv_python()
    sfz_script = SKILL_ROOT / 'scripts' / 'sfz_libs.py'

    exe_name = 'sfizz_render.exe' if os.name == 'nt' else 'sfizz_render'
    has_engine = LIBS_ENGINE.is_dir() and any(LIBS_ENGINE.rglob(exe_name))
    if not has_engine:
        run([py, str(sfz_script), 'engine', '--project', str(SKILL_ROOT)], env=env)
    else:
        print(f'  sfizz_render already present in {LIBS_ENGINE}', flush=True)

    if not sfz_libs_arg or sfz_libs_arg.lower() == 'none':
        print('  Skipping SFZ sample library download (--sfz none)', flush=True)
        return
    for lib in [x.strip() for x in sfz_libs_arg.split(',') if x.strip()]:
        run([py, str(sfz_script), 'get', lib, '--project', str(SKILL_ROOT), '--yes'], env=env)


def check_all() -> int:
    print(f'Checking skill environment at {SKILL_ROOT} ...')
    env = build_env()
    py = venv_python()
    results = []

    def record(name, ok, detail):
        results.append((name, ok, detail))
        tag = 'PASS' if ok else 'FAIL'
        print(f'  [{tag}] {name:24s} {detail}')

    record('.venv python', py.exists(), str(py) if py.exists() else 'missing (run setup_skill.py)')

    if py.exists():
        r = subprocess.run([str(py), '-c', 'import numpy, scipy, soundfile, mido; print("ok")'],
                           env=env, capture_output=True, text=True)
        record('python deps', r.returncode == 0, 'numpy/scipy/soundfile/mido ok' if r.returncode == 0 else r.stderr.strip())

        r_rs = subprocess.run([str(py), '-c', 'import musicgen_dsp_rs; print(musicgen_dsp_rs.version())'],
                              env=env, capture_output=True, text=True)
        record('musicgen_dsp_rs', r_rs.returncode == 0,
               r_rs.stdout.strip() if r_rs.returncode == 0 else 'not installed in .venv')
        if r_rs.returncode == 0:
            # an old build imports fine and quietly renders the newer kernels' steps in numpy: compare it with its source
            probe = ('import json, sys; sys.path.insert(0, sys.argv[1]); import engine_build_check as e; '
                     'print(json.dumps(e.rust_status()))')
            r_up = subprocess.run([str(py), '-c', probe, str(SKILL_ROOT / 'scripts')], env=env, capture_output=True, text=True)
            try:
                st = json.loads(r_up.stdout.strip().splitlines()[-1])
                record('musicgen_dsp_rs current', st['ok'], 'every kernel in its source is built' if st['ok'] else st['message'])
            except (ValueError, IndexError, KeyError):
                record('musicgen_dsp_rs current', False, (r_up.stderr or r_up.stdout).strip()[-300:] or 'check failed')
    else:
        record('python deps', False, 'no .venv')
        record('musicgen_dsp_rs', False, 'no .venv')

    cargo = _find_tool('cargo', env)
    rustup = _find_tool('rustup', env)
    has_wasm_target = False
    if rustup:
        t = subprocess.run([rustup, 'target', 'list', '--installed'], env=env, capture_output=True, text=True)
        has_wasm_target = 'wasm32-unknown-unknown' in (t.stdout or '').split()
    record('rust + wasm32 target', bool(cargo and has_wasm_target),
           'cargo + wasm32-unknown-unknown' if (cargo and has_wasm_target) else 'missing')

    record('preview_dsp.wasm', WASM_OUT.is_file() and WASM_OUT.stat().st_size > 0,
           f'{WASM_OUT.stat().st_size} bytes' if WASM_OUT.is_file() else 'missing')
    if WASM_OUT.is_file():
        sys.path.insert(0, str(SKILL_ROOT / 'scripts'))
        import engine_build_check
        ws = engine_build_check.wasm_status(WASM_OUT)
        record('preview_dsp.wasm current', ws['ok'], f"ABI {ws['abi_source']}" if ws['ok'] else ws['message'])

    exe_name = 'sfizz_render.exe' if os.name == 'nt' else 'sfizz_render'
    hits = sorted(LIBS_ENGINE.rglob(exe_name)) if LIBS_ENGINE.is_dir() else []
    record('sfizz_render (libs/)', bool(hits), str(hits[0]) if hits else f'not found in {LIBS_ENGINE}')

    sfz_dirs = sorted(p.name for p in LIBS_SFZ.iterdir() if p.is_dir() and not p.name.startswith('.')) if LIBS_SFZ.is_dir() else []
    record('sfz libraries (libs/)', bool(sfz_dirs), ', '.join(sfz_dirs) if sfz_dirs else f'none in {LIBS_SFZ}')

    fails = sum(1 for _, ok, _ in results if not ok)
    print(f'\nSummary: {len(results) - fails}/{len(results)} passed')
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true', help='Verify installation without modifying anything')
    ap.add_argument('--with-ears', action='store_true', help='Also install requirements-ears.txt')
    ap.add_argument('--skip-rust', action='store_true', help='Skip Rust/WASM build')
    ap.add_argument('--skip-sfz', action='store_true', help='Skip sfizz_render and SFZ library downloads')
    ap.add_argument('--sfz', default='vsco2_ce', help='Comma-separated SFZ libraries to install into <skill>/libs/sfz (or "none")')
    ap.add_argument('--trailer-kit', action='store_true', help='Fetch CC0/CC-BY trailer sound kit sources into libs/sfx/trailer/')
    a = ap.parse_args()

    if a.check:
        sys.exit(check_all())

    ensure_venv(with_ears=a.with_ears)
    if not a.skip_rust:
        ensure_rust()
        build_rust_engines()
    if not a.skip_sfz:
        ensure_sfz(a.sfz)
    print('\nDone. Running health check ...')
    sys.exit(check_all())


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""run_all.py - one run: get the repo, install every requirement, check the machine, render a project, write setup.json.

Standard library only, so it starts on any Python 3.10+ before anything is installed. It changes no engine file.

    python run_all.py --project tenkasi_monsoon_canopy
    python run_all.py --project tenkasi_monsoon_canopy --repo https://github.com/rashee1997/music-generator --branch master

Colab: one cell, `!python run_all.py ...` (see colab/render.ipynb). Anywhere else: the same command; a private virtual
environment `.musicgen-venv` is made so nothing global is touched (Colab installs into its own Python, which is
disposable). Output: <project>/out/ (the master and its versions) and <out-dir>/setup.json, which records the machine, the
packages, the SoundFont, each step's time and the gate's verdict. Nothing is auditioned: the verdict is the gate's numbers.
"""
import argparse
import glob
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_REPO = 'https://github.com/rashee1997/music-generator'
MIN_PY = (3, 10)
STEPS = []          # [{step, ok, seconds, note}] written to setup.json


def log(msg):
    print(f'[run_all] {msg}', flush=True)


def step(name):
    """Decorator: time a step, record it, and stop the run at the first failure with its name."""
    def deco(fn):
        def run(*a, **k):
            t0 = time.time()
            rec = {'step': name, 'ok': False, 'seconds': 0.0, 'note': ''}
            STEPS.append(rec)
            log(f'{name} ...')
            try:
                out = fn(*a, **k)
                rec['ok'] = True
                if isinstance(out, str):
                    rec['note'] = out
                return out
            except Exception as e:                      # recorded, then re-raised: setup.json says where it stopped
                rec['note'] = f'{type(e).__name__}: {e}'
                raise
            finally:
                rec['seconds'] = round(time.time() - t0, 1)
        return run
    return deco


def sh(cmd, cwd=None, env=None, check=True, capture=False, tee=None):
    """Run a command; stream its output (and copy it to the `tee` file) unless `capture`."""
    if capture:
        p = subprocess.run(cmd, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if check and p.returncode:
            raise RuntimeError(f'{" ".join(map(str, cmd))} failed ({p.returncode}): {p.stdout[-800:]}')
        return p.returncode, p.stdout
    fh = open(tee, 'w', encoding='utf-8') if tee else None
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        lines = []
        for line in p.stdout:
            lines.append(line)
            if fh:
                fh.write(line)
            yield_line(line)
        p.wait()
    finally:
        if fh:
            fh.close()
    if check and p.returncode:
        raise RuntimeError(f'{" ".join(map(str, cmd))} failed ({p.returncode})')
    return p.returncode, ''.join(lines)


QUIET_PREFIXES = ('[WARN]', '[INFO]', '  [PASS]', '  [INFO]', '  [WARN] staging')


def yield_line(line):
    """Print the lines that matter; the full log goes to the tee file."""
    s = line.rstrip('\n')
    if re.search(r'\[(FAIL|BLOCKED|TIME|EMOTION|STOP|bank)\]|Scoreboard|CERTIFIED|Master:|PIPELINE|Stage|stage', s) or \
            s.startswith(('[setup]', '[run_all]')):
        print(s, flush=True)


def on_colab():
    return 'google.colab' in sys.modules or os.path.isdir('/content') and bool(os.environ.get('COLAB_RELEASE_TAG'))


def venv_python(venv):
    return venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


@step('locate or clone the repository')
def get_repo(args):
    here = Path(__file__).resolve().parent.parent
    if (here / 'scripts' / 'pipeline.py').exists() and not args.fresh_clone:
        return str(here)
    work = Path(args.workdir).expanduser().resolve()
    target = work / 'music-generator'
    if not (target / 'scripts' / 'pipeline.py').exists():
        token = args.token or os.environ.get('GITHUB_TOKEN') or ''
        if not token and on_colab():
            try:
                from google.colab import userdata
                token = userdata.get('GITHUB_TOKEN') or ''
            except Exception:
                token = ''
        url = args.repo.replace('https://', f'https://x-access-token:{token}@') if token else args.repo
        work.mkdir(parents=True, exist_ok=True)
        sh(['git', 'clone', '--depth', '1', '--branch', args.branch, url, str(target)], capture=True)
        sh(['git', '-C', str(target), 'remote', 'set-url', 'origin', args.repo], capture=True, check=False)  # no token left on disk
    else:
        sh(['git', '-C', str(target), 'pull', '--ff-only'], capture=True, check=False)
    return str(target)


@step('choose the Python environment')
def choose_python(repo, args):
    if sys.version_info < MIN_PY:
        raise RuntimeError(f'Python {sys.version.split()[0]} is too old: need {MIN_PY[0]}.{MIN_PY[1]} or newer')
    if args.no_venv or (on_colab() and not args.venv):
        return sys.executable                           # Colab's runtime is disposable: install into it
    venv = Path(args.venv_dir or (Path(repo) / '.musicgen-venv'))
    if not venv_python(venv).exists():
        sh([sys.executable, '-m', 'venv', str(venv)], capture=True)
    return str(venv_python(venv))


@step('install the requirements')
def install(repo, py):
    sh([py, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'], capture=True, check=False)
    req = Path(repo) / 'requirements.txt'
    rc, out = sh([py, '-m', 'pip', 'install', '-q', '-r', str(req)], capture=True, check=False)
    note = 'pinned versions'
    if rc:
        relaxed = Path(repo) / '.requirements.relaxed.txt'
        relaxed.write_text(req.read_text().replace('==', '>='))
        sh([py, '-m', 'pip', 'install', '-q', '-r', str(relaxed)], capture=True)
        relaxed.unlink()
        note = 'pins relaxed to >= (the pinned install failed on this Python)'
    sh([py, '-m', 'pip', 'install', '-q', '--no-deps', 'tinysoundfont'], capture=True)
    return note


def ffmpeg_info():
    exe = shutil.which('ffmpeg')
    return {'found': bool(exe), 'path': exe or '', 'needed_for': 'video scoring and MP3 only, not the render'}


def gpu_info():
    smi = shutil.which('nvidia-smi')
    if not smi:
        return {'cuda': False}
    rc, out = sh([smi, '--query-gpu=name,memory.total', '--format=csv,noheader'], capture=True, check=False)
    return {'cuda': rc == 0, 'device': out.strip().splitlines()[0] if rc == 0 and out.strip() else ''}


PROBE = r'''
import importlib, importlib.metadata as md, json, sys
sys.path.insert(0, "scripts")
out = {"python": sys.version.split()[0], "packages": {}, "missing": []}
for m, dist in (("numpy", "numpy"), ("scipy", "scipy"), ("soundfile", "soundfile"), ("pedalboard", "pedalboard"),
                ("pyloudnorm", "pyloudnorm"), ("librosa", "librosa"), ("pretty_midi", "pretty_midi"),
                ("matplotlib", "matplotlib"), ("tinysoundfont", "tinysoundfont"), ("numba", "numba")):
    try:
        importlib.import_module(m)
        out["packages"][dist] = md.version(dist)
    except Exception as e:
        out["missing"].append(f"{m}: {e}")
try:
    import jit_compat
    out["numba_jit"] = bool(jit_compat.HAVE_NUMBA)
except Exception as e:
    out["missing"].append(f"jit_compat: {e}")
try:
    import soundbank
    sf = soundbank.ensure_soundfont()
    import hashlib
    h = hashlib.sha256(open(sf, "rb").read()).hexdigest()
    out["soundfont"] = {"path": sf, "sha256": h}
except Exception as e:
    out["missing"].append(f"soundfont: {e}")
print(json.dumps(out))
'''


@step('check the machine and fetch the SoundFont')
def probe(repo, py):
    rc, out = sh([py, '-c', PROBE], cwd=repo, capture=True, check=False)
    last = [l for l in out.splitlines() if l.startswith('{')]
    if rc or not last:
        raise RuntimeError(f'the probe failed: {out[-600:]}')
    info = json.loads(last[-1])
    if info['missing']:
        raise RuntimeError('missing: ' + '; '.join(info['missing']))
    return info


def find_score(repo, project, score):
    if score:
        return Path(score)
    found = sorted(glob.glob(str(Path(repo) / 'projects' / project / 'scores' / '*_score.json')))
    if len(found) != 1:
        raise RuntimeError(f'projects/{project}/scores has {len(found)} score file(s); pass --score')
    return Path(found[0])


@step('render the project')
def render(repo, py, project, score, attempts, log_path):
    cmd = [py, 'scripts/pipeline.py', str(score), '--project', str(Path('projects') / project), '--max-attempts', str(attempts)]
    rc, _ = sh(cmd, cwd=repo, check=False, tee=log_path)
    STEPS[-1]['rc'] = rc
    return f'exit code {rc}: ' + ' '.join(cmd[1:])


@step('fetch the measured head data (immersive projects, about 150 MB once)')
def head_data(repo, py):
    rc, out = sh([py, '-m', 'spatial_hrtf.data'], cwd=str(Path(repo) / 'scripts'), capture=True, check=False)
    if rc:
        raise RuntimeError('the head data did not download (offline?): ' + out[-300:])
    return out.strip().splitlines()[-1] if out.strip() else ''


def needs_head_data(log_path):
    text = Path(log_path).read_text(encoding='utf-8', errors='replace') if Path(log_path).exists() else ''
    return 'spatial_hrtf.data' in text and '[BLOCKED]' in text


def read_verdict(log_path, repo, project):
    text = Path(log_path).read_text(encoding='utf-8', errors='replace') if Path(log_path).exists() else ''
    v = {'certified': 'CERTIFIED PASS' in text}
    m = re.search(r'Scoreboard: (\d+) PASS, (\d+) WARN, (\d+) FAIL', text)
    if m:
        v.update(pass_=int(m.group(1)), warn=int(m.group(2)), fail=int(m.group(3)))
    m = re.search(r'\[TIME\] total\s+([\d.]+) s', text)
    if m:
        v['render_seconds'] = float(m.group(1))
    m = re.search(r'Master: (\S+) \((-?[\d.]+) LUFS, (-?[\d.]+) dBTP\)', text)
    if m:
        v.update(master=m.group(1), lufs=float(m.group(2)), true_peak_dbtp=float(m.group(3)))
    v['fail_rows'] = re.findall(r'^\s*\[FAIL\]\s+(\S+)', text, flags=re.M)[:20]
    v['blocked'] = [l.strip() for l in text.splitlines() if '[BLOCKED]' in l][:5]
    out = Path(repo) / 'projects' / project / 'out'
    v['outputs'] = sorted(p.name for p in out.glob('*')) if out.exists() else []
    return v


def git_commit(repo):
    rc, out = sh(['git', '-C', repo, 'rev-parse', 'HEAD'], capture=True, check=False)
    return out.strip() if rc == 0 else ''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', required=True, help='folder name under projects/')
    ap.add_argument('--score', default='', help='score path; default the project\'s only scores/*_score.json')
    ap.add_argument('--repo', default=DEFAULT_REPO)
    ap.add_argument('--branch', default='master')
    ap.add_argument('--token', default='', help='GitHub token for a private repo (or GITHUB_TOKEN, or a Colab secret)')
    ap.add_argument('--workdir', default='/content' if os.path.isdir('/content') else str(Path.home() / 'music-generator-work'))
    ap.add_argument('--fresh-clone', action='store_true', help='clone even when this script sits inside a checkout')
    ap.add_argument('--venv', action='store_true', help='use a private virtual environment even on Colab')
    ap.add_argument('--no-venv', action='store_true', help='install into the current Python')
    ap.add_argument('--venv-dir', default='')
    ap.add_argument('--attempts', type=int, default=1, help='pipeline --max-attempts (default 1)')
    ap.add_argument('--skip-render', action='store_true', help='install and check only')
    ap.add_argument('--out-dir', default='', help='where setup.json and render.log go (default <project>/out)')
    ap.add_argument('--copy-to', default='', help='also copy <project>/out here (a Drive folder on Colab)')
    args = ap.parse_args()

    result = {'schema': 'music-generator/setup/1', 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
              'platform': {'system': platform.system(), 'release': platform.release(), 'machine': platform.machine(),
                           'python': sys.version.split()[0], 'cpus': os.cpu_count(), 'colab': on_colab()},
              'ffmpeg': ffmpeg_info(), 'gpu': gpu_info(), 'steps': STEPS}
    repo = ''
    try:
        repo = get_repo(args)
        result.update(repo=repo, commit=git_commit(repo), project=args.project)
        py = choose_python(repo, args)
        result['interpreter'] = py
        install(repo, py)
        result['environment'] = probe(repo, py)
        if not args.skip_render:
            score = find_score(repo, args.project, args.score)
            out_dir = Path(args.out_dir) if args.out_dir else Path(repo) / 'projects' / args.project / 'out'
            out_dir.mkdir(parents=True, exist_ok=True)
            log_path = out_dir / 'render.log'
            render(repo, py, args.project, score, args.attempts, str(log_path))
            STEPS[-1]['ok'] = STEPS[-1].pop('rc', 1) == 0           # the step ran; ok only if the pipeline exited 0
            if not STEPS[-1]['ok'] and needs_head_data(log_path):   # an immersive project: fetch what it names, once, and retry
                head_data(repo, py)
                render(repo, py, args.project, score, args.attempts, str(log_path))
                STEPS[-1]['ok'] = STEPS[-1].pop('rc', 1) == 0
            result['score'] = str(score)
            result['verdict'] = read_verdict(log_path, repo, args.project)
            if args.copy_to:
                dst = Path(args.copy_to).expanduser() / f'{args.project}_out'
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copytree(Path(repo) / 'projects' / args.project / 'out', dst, dirs_exist_ok=True)
                result['copied_to'] = str(dst)
        result['ok'] = bool(result.get('verdict', {}).get('certified', args.skip_render))
    except Exception as e:
        result['ok'] = False
        result['error'] = f'{type(e).__name__}: {e}'
        log(f'STOPPED: {result["error"]}')
    result['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    where = Path(args.out_dir) if args.out_dir else (Path(repo) / 'projects' / args.project / 'out' if repo else Path.cwd())
    where.mkdir(parents=True, exist_ok=True)
    (where / 'setup.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    log(f'setup.json -> {where / "setup.json"}')
    v = result.get('verdict')
    if v:
        log(f'verdict: certified={v["certified"]} pass={v.get("pass_")} warn={v.get("warn")} fail={v.get("fail")} '
            f'master={v.get("master", "-")}')
    sys.exit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()

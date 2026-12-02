#!/usr/bin/env python3
"""export_colab.py - turn the engine plus one project into a single file that renders it anywhere.

    python scripts/export_colab.py <project>                  # writes <project>/out/<project>_colab.ipynb and .py
    python scripts/export_colab.py <project> --format ipynb   # or py

The file carries the engine (scripts, presets, references, knowledgebase, templates, lessons, video-mixer), the project's
own scores, direction sheet, presets and research notes, and `colab/run_all.py`, as one compressed archive inside it. No
GitHub clone, no token, no separate upload. Run it once (Colab: Run all; elsewhere: `python <file>.py`): it unpacks, installs
requirements.txt into a private environment (Colab: its own Python), fetches the SoundFont, renders the project with the
repository's own pipeline and writes `setup.json` (machine, package versions, SoundFont hash, step timings, the gate's
verdict). It also writes `<project>_bundle.json`, the list of files it carried with their hashes.

Nothing is rendered by this exporter and no engine behaviour changes. A bundle is a snapshot: re-export after any change.
"""
import argparse
import base64
import hashlib
import io
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIRS = ('scripts', 'references', 'knowledgebase', 'presets', 'templates', 'lessons', 'video-mixer', 'assets/soundfonts')
ENGINE_FILES = ('requirements.txt', 'SKILL.md', 'AGENTS.md', 'colab/run_all.py')
SKIP_PARTS = {'__pycache__', '.git', '.venv', '.musicgen-venv', 'node_modules'}
SKIP_SUFFIX = ('.pyc', '.png', '.mp3', '.sf2', '.sf3')
PROJECT_SKIP = ('/out/', '/stems/', '/midi/', '/presets/gate/figures/', '/reports/debug_audio', '/reports/ci_report.json',
                '/reports/music21_analysis.txt')
CHUNK = 76 * 4          # base64 characters per line in the file (keeps lines short)


def tracked(prefix):
    """The files under `prefix` that belong to the repository: tracked or new (a project not yet committed is carried), never
    git-ignored ones; every file when this is not a git checkout."""
    try:
        out = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '--cached', '--others', '--exclude-standard', '--', prefix],
                             text=True, capture_output=True, check=True).stdout
        names = [n for n in out.splitlines() if n]
        if names:
            return names
    except Exception:
        pass
    base = ROOT / prefix
    if base.is_file():
        return [prefix]
    return sorted(str(p.relative_to(ROOT)).replace('\\', '/') for p in base.rglob('*') if p.is_file())


def wanted(name, project):
    parts = set(name.split('/'))
    if parts & SKIP_PARTS or name.endswith(SKIP_SUFFIX):
        return False
    if name.startswith('projects/'):
        if not name.startswith(f'projects/{project}/'):
            return False
        return not any(s in '/' + name for s in PROJECT_SKIP)
    return True


def pick_score(project, score):
    """The score the bundle renders: --score, or the project's only scores/*_score.json. Several: the user must say which."""
    found = sorted(p.name for p in (ROOT / 'projects' / project / 'scores').glob('*_score.json'))
    if score:
        name = Path(score).name
        if name not in found:
            raise SystemExit(f'--score {score}: projects/{project}/scores has {", ".join(found) or "no score"}')
        return name
    if len(found) != 1:
        raise SystemExit(f'projects/{project}/scores has {len(found)} scores ({", ".join(found) or "none"}): pass --score <file>')
    return found[0]


def collect(project):
    proj_dir = ROOT / 'projects' / project
    if not (proj_dir / 'scores').is_dir():
        raise SystemExit(f'projects/{project}/scores not found (projects: {", ".join(sorted(p.name for p in (ROOT / "projects").iterdir() if p.is_dir()))})')
    names = []
    for d in ENGINE_DIRS:
        names += tracked(d)
    for f in ENGINE_FILES:
        names += tracked(f)
    names += tracked(f'projects/{project}')
    seen, files = set(), []
    for n in names:
        if n in seen or not wanted(n, project) or not (ROOT / n).is_file():
            continue
        seen.add(n)
        files.append(n)
    return sorted(files)


def build_zip(files):
    buf = io.BytesIO()
    manifest = []
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in files:
            data = (ROOT / n).read_bytes()
            z.writestr(zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
            manifest.append({'path': n, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
    return buf.getvalue(), manifest


# The code both formats run. It needs only the standard library; PAYLOAD and PAYLOAD_SHA256 are defined above it.
RUNNER = r'''
import base64, hashlib, io, os, subprocess, sys, zipfile
from pathlib import Path

PROJECT = {project!r}
SCORE = {score!r}
raw = base64.b64decode("".join(PAYLOAD.split()))
if hashlib.sha256(raw).hexdigest() != PAYLOAD_SHA256:
    raise SystemExit("the bundled archive is damaged (hash mismatch): download the file again")
work = Path(os.environ.get("MUSICGEN_WORK") or ("/content" if os.path.isdir("/content") else str(Path.home() / "music-generator-work")))
root = work / ("music-generator-" + PAYLOAD_SHA256[:10])
if not (root / "scripts" / "pipeline.py").exists():
    root.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(raw)).extractall(root)
    print("[bundle] unpacked", len(raw) // 1024, "KiB to", root, flush=True)
args = [sys.executable, str(root / "colab" / "run_all.py"), "--project", PROJECT, "--score", str(root / "projects" / PROJECT / "scores" / SCORE)] + sys.argv[1:]
sys.exit(subprocess.call(args, cwd=str(root)))
'''


def py_file(project, score, payload_b64, sha):
    lines = '\n'.join(payload_b64[i:i + CHUNK] for i in range(0, len(payload_b64), CHUNK))
    head = (f'#!/usr/bin/env python3\n"""Self-contained render of "{project}": run `python {project}_colab.py` '
            f'(any extra arguments go to colab/run_all.py: --skip-render, --attempts N, --copy-to DIR)."""\n'
            f'PAYLOAD_SHA256 = "{sha}"\nPAYLOAD = """\n{lines}\n"""\n')
    return head + RUNNER.format(project=project, score=score)


def ipynb_file(project, score, payload_b64, sha, summary):
    lines = '\n'.join(payload_b64[i:i + CHUNK] for i in range(0, len(payload_b64), CHUNK))
    md = (f'# Render "{project}" in one run\n'
          f'{summary}\n\n'
          'Run all. The next cell unpacks the engine and the project from this notebook, installs the requirements, '
          'fetches the SoundFont, renders with the repository\'s own pipeline and writes `setup.json`. '
          'It needs no GitHub access. Nothing is auditioned: the verdict is the gate\'s numbers.')
    payload_cell = f'PAYLOAD_SHA256 = "{sha}"\nPAYLOAD = """\n{lines}\n"""\n'
    run_cell = (RUNNER.format(project=project, score=score).replace(' + sys.argv[1:]', '')      # a notebook kernel's argv is not ours
                .replace('sys.exit(subprocess.call(args, cwd=str(root)))', 'rc = subprocess.call(args, cwd=str(root))\nprint("exit code", rc)'))
    after = (f'import json, glob\nfrom pathlib import Path\n'
             f'out = Path(root) / "projects" / PROJECT / "out"\n'
             f'print(json.dumps(json.load(open(out / "setup.json")).get("verdict", {{}}), indent=1))\n'
             f'try:\n    from IPython.display import Audio, display\n'
             f'    wavs = sorted(out.glob(PROJECT + ".wav")) or sorted(out.glob("_draft_*.wav"))\n'
             f'    display(Audio(str(wavs[0]))) if wavs else print("no master written")\nexcept Exception as e:\n    print("player:", e)\n')

    def md_cell(s): return {'cell_type': 'markdown', 'metadata': {}, 'source': s.splitlines(True)}

    def code_cell(s, hide=False):
        meta = {'cellView': 'form', 'collapsed': True} if hide else {}
        return {'cell_type': 'code', 'metadata': meta, 'execution_count': None, 'outputs': [], 'source': s.strip('\n').splitlines(True)}
    nb = {'cells': [md_cell(md), code_cell('#@title 1. Bundled engine and project (do not edit)\n' + payload_cell, hide=True),
                    code_cell('#@title 2. Install, render, write setup.json\n' + run_cell),
                    code_cell('#@title 3. Verdict and listen\n' + after)],
          'metadata': {'colab': {'name': f'{project}_colab.ipynb'}, 'kernelspec': {'name': 'python3', 'display_name': 'Python 3'},
                       'language_info': {'name': 'python'}},
          'nbformat': 4, 'nbformat_minor': 5}
    return json.dumps(nb, indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project', help='folder name under projects/ (or its path)')
    ap.add_argument('--score', default='', help='score file name; needed when the project has more than one')
    ap.add_argument('--format', choices=['both', 'ipynb', 'py'], default='both')
    ap.add_argument('--out-dir', default='')
    a = ap.parse_args()
    a.project = Path(a.project).name            # a name or a path: projects/<name>
    score = pick_score(a.project, a.score)
    files = collect(a.project)
    raw, manifest = build_zip(files)
    sha = hashlib.sha256(raw).hexdigest()
    b64 = base64.b64encode(raw).decode()
    out = Path(a.out_dir) if a.out_dir else ROOT / 'projects' / a.project / 'out'
    out.mkdir(parents=True, exist_ok=True)
    try:
        commit = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True, capture_output=True).stdout.strip()
    except Exception:
        commit = ''
    summary = f'Score `{score}`. Engine commit `{commit[:10] or "unknown"}`, {len(files)} files, {len(raw) // 1024} KiB compressed (sha256 `{sha[:12]}`).'
    written = []
    if a.format in ('both', 'ipynb'):
        p = out / f'{a.project}_colab.ipynb'
        p.write_text(ipynb_file(a.project, score, b64, sha, summary), encoding='utf-8')
        written.append(p)
    if a.format in ('both', 'py'):
        p = out / f'{a.project}_colab.py'
        p.write_text(py_file(a.project, score, b64, sha), encoding='utf-8')
        written.append(p)
    meta = out / f'{a.project}_bundle.json'
    meta.write_text(json.dumps({'schema': 'music-generator/bundle/1', 'project': a.project, 'commit': commit,
                                'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'archive_sha256': sha,
                                'archive_bytes': len(raw), 'files': manifest}, indent=1), encoding='utf-8')
    for p in written + [meta]:
        print(f'{p}  {p.stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()

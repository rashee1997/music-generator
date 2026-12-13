"""jobs.py - long work started from the page: a pipeline render (then stem telemetry) and a telemetry pass alone."""
import os
import subprocess
import sys
import threading
import time
import uuid

from common import ENGINE_LOCK, ROOT, SCRIPTS, _show, _write_json, backup, project_lock
from projects import pick_score, project_dir

JOBS = {}


def _run_job(job_id, cmd, cwd, after=None, label=('computing stem telemetry', 'telemetry written', 'telemetry failed')):
    job = JOBS[job_id]
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        job['pid'] = p.pid
        for line in p.stdout:
            job['log'].append(line.rstrip('\n'))
            if len(job['log']) > 4000:
                del job['log'][:1000]
        job['returncode'] = p.wait()
        if job['returncode'] == 0 and after:
            job['log'].append(f'[ui] {label[0]} ...')
            try:
                after()
                job['log'].append(f'[ui] {label[1]}')
            except Exception as exc:
                job['log'].append(f'[ui] {label[2]}: {exc}')
        job['state'] = 'done' if job['returncode'] == 0 else 'failed'
    except Exception as exc:
        job['log'].append(f'[ui] could not start: {exc}')
        job['state'] = 'failed'


def render_cmd(pid, payload):
    """(pipeline command, project folder, track list) for a render of the project's score; shared with the render queue."""
    pdir = project_dir(pid)
    name = os.path.basename(pdir)
    score_path, _lst = pick_score(pdir, payload.get('score'))
    if not score_path:
        raise KeyError(f'{name}: no score to render')
    cmd = [sys.executable, os.path.join(SCRIPTS, 'pipeline.py'), score_path, '--project', pdir]
    if payload.get('draft', True):
        cmd.append('--draft')
    if payload.get('stems_only'):
        cmd.append('--stems-only')
    tracks = payload.get('tracks')
    if tracks:
        if isinstance(tracks, str):
            tracks = [t.strip() for t in tracks.split(',') if t.strip()]
        if tracks:
            cmd += ['--tracks', ','.join(str(t) for t in tracks)]
    targets = payload.get('targets')
    if targets:
        cmd += ['--targets', ','.join(str(t) for t in targets)]
    return cmd, pdir, (list(tracks) if tracks else None)


def start_render(pid, payload):
    cmd, pdir, tracks = render_cmd(pid, payload)
    name = os.path.basename(pdir)
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = dict(id=job_id, project=name, path=pdir, cmd=cmd,
                        stems_only=bool(payload.get('stems_only')),
                        tracks=tracks,
                        state='running', returncode=None, log=[], started=time.time())

    def telemetry():
        with ENGINE_LOCK:
            import presets
            presets.reset_projects()
            presets.add_project(pdir)
            import stem_telemetry
            stem_telemetry.build(pdir)
    threading.Thread(target=_run_job, args=(job_id, cmd, ROOT, telemetry), daemon=True).start()
    return JOBS[job_id]


def start_picture(pid, video=None, after=None):
    """scripts/video_score.py --analyse-only on the project: the picture, speech, context and hits, no render.
    A film cue needs no `video` (the film's picture, its own window); any other project is given one."""
    pdir = project_dir(pid)
    cmd = [sys.executable, os.path.join(SCRIPTS, 'video_score.py'), '--project', pdir, '--analyse-only']
    if video:
        cmd += ['--video', video]
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = dict(id=job_id, project=os.path.basename(pdir), path=pdir, cmd=cmd, kind='picture',
                        state='running', returncode=None, log=[], started=time.time())
    threading.Thread(target=_run_job, args=(job_id, cmd, ROOT, after,
                                            ('preparing the picture', 'picture ready', 'preparing the picture failed')),
                     daemon=True).start()
    return JOBS[job_id]


def start_reel(pid, film_dir, reel):
    """video-mixer/deliver/reel.py on a film: its cues' certified masters placed on one reel."""
    cmd = [sys.executable, os.path.join(ROOT, 'video-mixer', 'deliver', 'reel.py'), film_dir, '--reel', str(reel)]
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = dict(id=job_id, project=os.path.basename(film_dir), path=film_dir, cmd=cmd, kind='reel',
                        state='running', returncode=None, log=[], started=time.time())
    threading.Thread(target=_run_job, args=(job_id, cmd, ROOT, None,
                                            (f'building reel {reel}', f'reel {reel} built', f'building reel {reel} failed')),
                     daemon=True).start()
    return JOBS[job_id]


def compute_telemetry(pid):
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        import stem_telemetry
        out, path = stem_telemetry.build(pdir)
    return dict(path=_show(path, pdir), stems=len(out['stems']))



def export_dawproject(pid, payload):
    pdir = project_dir(pid)
    name = os.path.basename(pdir)
    score_path, _lst = pick_score(pdir, payload.get('score')) if isinstance(payload, dict) else pick_score(pdir, None)
    # daw_export takes the project dir (positional) and --score
    cmd = [sys.executable, os.path.join(SCRIPTS, 'daw_export.py'), pdir, '--web']
    if score_path:
        cmd += ['--score', score_path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    if r.returncode != 0:
        raise ValueError('daw_export failed: ' + (r.stderr or r.stdout)[-800:])
    out = os.path.join(pdir, 'out', name + '.dawproject')
    return dict(file=_show(out, pdir), ok=True, log=(r.stdout or '')[-500:])


def list_versions(pid):
    pdir = project_dir(pid)
    out_dir = os.path.join(pdir, 'out')
    with ENGINE_LOCK:
        from helpers import version_manager
        idx = version_manager.load(out_dir)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'helpers', 'version_manager.py'),
                        'list', '--project', pdir], capture_output=True, text=True, timeout=30, cwd=ROOT)
    return dict(
        project=os.path.basename(pdir),
        versions=idx.get('versions') or [],
        latest=idx.get('latest', 0),
        output=(r.stdout or r.stderr or '').strip(),
        ok=r.returncode == 0,
    )


def tag_version(pid, payload):
    pdir = project_dir(pid)
    out_dir = os.path.join(pdir, 'out')
    ver = int(payload.get('version') or 0)
    if ver <= 0:
        raise ValueError('version must be > 0')
    fields = {}
    if 'tag' in payload:
        fields['tag'] = str(payload['tag'] or '').strip()
    if 'note' in payload:
        fields['note'] = str(payload['note'] or '').strip()
    with ENGINE_LOCK:
        from helpers import version_manager
        entry = version_manager.update_entry(out_dir, ver, **fields)
    if not entry:
        raise KeyError(f'version {ver} not found')
    return dict(ok=True, entry=entry)


def rollback_version(pid, payload):
    import shutil
    from common import backup
    pdir = project_dir(pid)
    out_dir = os.path.join(pdir, 'out')
    ver = int(payload.get('version') or 0)
    if ver <= 0:
        raise ValueError('version must be > 0')
    with ENGINE_LOCK:
        from helpers import version_manager
        data = version_manager.load(out_dir)
        entry = next((v for v in data.get('versions', []) if v.get('version') == ver), None)
        if not entry:
            raise KeyError(f'version {ver} not found')
        src = os.path.join(out_dir, entry['file'])
        dst = os.path.join(out_dir, entry.get('master') or f'{os.path.basename(pdir)}.wav')
        if not os.path.isfile(src):
            raise KeyError(f'version file missing: {entry["file"]}')
        bdir = backup(pdir, [dst] if os.path.exists(dst) else [])
        shutil.copy2(src, dst)
        data['active_version'] = ver
        version_manager.save(out_dir, data)
    return dict(ok=True, version=ver, master=_show(dst, pdir), backup=bdir)


def version_audio_path(pid, filename):
    pdir = project_dir(pid)
    out_dir = os.path.abspath(os.path.join(pdir, 'out'))
    target = os.path.abspath(os.path.join(out_dir, os.path.basename(filename or '')))
    if not target.startswith(out_dir + os.sep) or not os.path.isfile(target):
        raise KeyError('version audio not found')
    return target


_SIDECAR_SEQ = {}          # (project folder, kind) -> the newest page sequence number written


def save_sidecar(pid, kind, data, seq=None):
    """automation.json / clip_fades.json, written whole (atomically) as the page holds them. The page numbers its posts:
    one older than the last written (a slow request overtaken by a newer one) is dropped, never written over it.
    The first write of a page session backs up the file it replaces."""
    pdir = project_dir(pid)
    if kind not in ('automation', 'clip_fades'):
        raise ValueError('unknown sidecar')
    if not isinstance(data, dict):
        raise ValueError('sidecar data must be a JSON object')
    path = os.path.join(pdir, kind + '.json')
    key = (os.path.abspath(pdir), kind)
    bshown = None
    with project_lock(pdir):
        if seq is not None:
            # {page: "<load time ms>-<random>", n}: pages are ordered by when they loaded, posts of one page by n
            try:
                page = str(seq.get('page')) if isinstance(seq, dict) else ''
                started = int(page.split('-', 1)[0]) if page and page.split('-', 1)[0].isdigit() else 0
                n = int(seq.get('n') if isinstance(seq, dict) else seq)
            except (TypeError, ValueError):
                raise ValueError('seq is {page, n}')
            mine, last = (started, page, n), _SIDECAR_SEQ.get(key)
            stale = bool(last) and (n <= last[2] if page == last[1] else started < last[0])
            if stale:          # a post this page already overtook, or a page older than the one writing now
                return dict(file=_show(path, pdir), ok=True, kind=kind, stale=True)
            if not last or last[1] != page:
                bshown = backup(pdir, [path])          # a new page session: keep what was there before it
            _write_json(path, data)
            _SIDECAR_SEQ[key] = mine                   # only once written: a failed write can be retried
        else:
            _write_json(path, data)
    return dict(file=_show(path, pdir), ok=True, kind=kind, backup=bshown)

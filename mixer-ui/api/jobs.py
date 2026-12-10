"""jobs.py - long work started from the page: a pipeline render (then stem telemetry) and a telemetry pass alone."""
import os
import subprocess
import sys
import threading
import time
import uuid

from common import ENGINE_LOCK, ROOT, SCRIPTS, _show
from projects import project_dir

JOBS = {}


def _run_job(job_id, cmd, cwd, after=None):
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
            job['log'].append('[ui] computing stem telemetry ...')
            try:
                after()
                job['log'].append('[ui] telemetry written')
            except Exception as exc:
                job['log'].append(f'[ui] telemetry failed: {exc}')
        job['state'] = 'done' if job['returncode'] == 0 else 'failed'
    except Exception as exc:
        job['log'].append(f'[ui] could not start: {exc}')
        job['state'] = 'failed'


def start_render(pid, payload):
    pdir = project_dir(pid)
    name = os.path.basename(pdir)
    import daw_session
    _score, score_path = daw_session.newest_score(pdir)
    if not score_path:
        raise KeyError(f'{name}: no score to render')
    cmd = [sys.executable, os.path.join(SCRIPTS, 'pipeline.py'), score_path, '--project', pdir]
    if payload.get('draft', True):
        cmd.append('--draft')
    targets = payload.get('targets')
    if targets:
        cmd += ['--targets', ','.join(str(t) for t in targets)]
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = dict(id=job_id, project=name, path=pdir, cmd=cmd, state='running', returncode=None, log=[], started=time.time())

    def telemetry():
        import stem_telemetry
        stem_telemetry.build(pdir)
    threading.Thread(target=_run_job, args=(job_id, cmd, ROOT, telemetry), daemon=True).start()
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


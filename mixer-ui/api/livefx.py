"""livefx.py - "print for preview": a part's whole effect chain run once by the engine, so the page can play a VST3, an
offline effect or a Python-only plugin live (scripts/live_fx.py, docs/LIVE-PLUGINS.md).

  POST /api/project/<p>/live/print  {track, chain}  -> {file, key, seconds, effects, state}
  POST /api/project/<p>/live/clear  {track}         -> {cleared, state}
  GET  /api/project/<p>/live/<track>.wav            the print the page plays in place of the stem
"""
import concurrent.futures as cf
import json
import multiprocessing
import os
import threading

import live_fx
from common import ENGINE_LOCK
from projects import project_dir


def url(pid, track):
    return f'/api/project/{pid}/live/{track}.wav'


def state(pid, pdir, track, chain):
    try:
        return live_fx.state(pdir, track, chain, url(pid, track))
    except Exception as exc:                            # never break the session over a preview helper
        return dict(needed=False, offline=[], printed=False, current=False, url=url(pid, track), error=str(exc))


def _track_chain(body):
    track = str(body.get('track') or '')
    if not track or '/' in track or '\\' in track or track.startswith('.'):
        raise ValueError('track: the name of a part')
    chain = body.get('chain') or []
    if not isinstance(chain, list):
        raise ValueError('chain: the list of effects the part plays (fx_preset, shared, fx_mix)')
    return track, chain


_POOL = None
_POOL_LOCK = threading.Lock()
_PART_LOCKS = {}


def _workers():
    try:
        return max(0, int(os.environ.get('MIXER_PRINT_WORKERS', 3)))
    except ValueError:
        return 3


def _init_worker(scripts, api):
    import sys
    for d in (api, scripts):
        if d not in sys.path:
            sys.path.insert(0, d)


def _pool():
    """A few worker processes that print parts side by side (a print is one stem through fx_engine: nothing shared).
    A worker is replaced after many tasks, so a plugin that changed on disk is never served from its old load."""
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            n = max(1, min(_workers(), (os.cpu_count() or 2)))
            _POOL = cf.ProcessPoolExecutor(max_workers=n, mp_context=multiprocessing.get_context('spawn'),
                                           initializer=_init_worker, initargs=(os.path.dirname(live_fx.__file__), os.path.dirname(os.path.abspath(__file__))),
                                           max_tasks_per_child=60)
        return _POOL


def warm():
    """Start the workers now (a spawned worker imports the engine: seconds), so the first print is not the one that pays."""
    if _workers() == 0:
        return
    try:
        pool = _pool()
        for f in [pool.submit(int, 0) for _ in range(max(1, min(_workers(), os.cpu_count() or 2)))]:
            f.result(timeout=120)
    except Exception:
        pass


def _drop(pool):
    global _POOL
    with _POOL_LOCK:
        if _POOL is pool:
            _POOL = None
    pool.shutdown(wait=False, cancel_futures=True)


def _part_lock(pdir, track):
    with _POOL_LOCK:
        return _PART_LOCKS.setdefault((pdir, track), threading.Lock())


def _print_isolated(pdir, track, chain):
    pool = _pool()
    try:
        return pool.submit(live_fx.print_part_isolated, pdir, track, chain).result(timeout=900)
    except cf.BrokenExecutor:
        _drop(pool)
        raise


def print_part(pid, body):
    track, chain = _track_chain(body)
    pdir = project_dir(pid)
    with _part_lock(pdir, track):                      # one print of a part at a time; different parts run side by side
        if _workers() == 0:                            # the old path: in this process, one project at a time
            with ENGINE_LOCK:
                res = live_fx.print_part(pdir, track, chain)
        else:
            res = _print_isolated(pdir, track, chain)
    res['file'] = os.path.relpath(res['file'], pdir)
    return dict(res, state=state(pid, pdir, track, chain))


def print_page(pid, data):
    """A part the page rendered itself (an SFZ part: no stem on disk) printed with the engine's effects.
    `data` is 4 bytes (big-endian N), N bytes of JSON {track, chain, seed?}, then the part's audio as a WAV. Returns the
    printed WAV. Nothing is kept on the project: the two files live in a temp folder for the call."""
    import struct
    import tempfile
    if len(data) < 8:
        raise ValueError('a print request is the chain and the part\'s audio')
    n = struct.unpack('>I', data[:4])[0]
    head = json.loads(data[4:4 + n].decode('utf-8'))
    track, chain = _track_chain(head)
    wav = data[4 + n:]
    pdir = project_dir(pid)
    with tempfile.TemporaryDirectory(prefix='livepage_') as td:
        src, dst = os.path.join(td, 'in.wav'), os.path.join(td, 'out.wav')
        with open(src, 'wb') as f:
            f.write(wav)
        with _part_lock(pdir, track):
            if _workers() == 0:
                with ENGINE_LOCK:
                    import presets
                    presets.reset_projects()
                    presets.add_project(pdir)
                    live_fx.print_file(pdir, src, dst, chain, seed=int(head.get('seed') or 0))
            else:
                pool = _pool()
                try:
                    pool.submit(live_fx.print_file_isolated, pdir, src, dst, chain, int(head.get('seed') or 0)).result(timeout=900)
                except cf.BrokenExecutor:
                    _drop(pool)
                    raise
        with open(dst, 'rb') as f:
            return f.read()


def clear(pid, body):
    track, chain = _track_chain(body)
    pdir = project_dir(pid)
    return dict(live_fx.clear(pdir, track), state=state(pid, pdir, track, chain))


def file_path(pid, name):
    d = os.path.join(project_dir(pid), 'stems', 'live')
    if name not in (os.listdir(d) if os.path.isdir(d) else []) or not name.endswith('.wav'):
        raise KeyError('no such print')
    return os.path.join(d, name)

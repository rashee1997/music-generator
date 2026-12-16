"""sfzpreview.py - an SFZ part rendered in the browser (preview_dsp.wasm ABI 11, web/js/sfz-worker.js).

  spec(pid, body)              POST /api/project/<p>/sfz/preview {track, score?, sr?, notes?}: what the page's sampler needs to
                               play one part, prepared by the render's own code. The part's notes go through the same
                               path a render takes (render_natural._sfz_track: humanisation, the dynamics curve, the
                               articulation map, divisi), and each patch it plays becomes one entry of `parts`:
                               {library, patch (its path inside the library), text (the .sfz with #include and #define
                               resolved), spec (sfz_core::spec JSON), dyn_hop, dyn and rand (base64 little-endian float64)}.
                               `gain` multiplies their sum (divisi). Nothing is rendered here.
  sample_file(pid, lib, path)  GET /api/project/<p>/sfz/sample?lib=&path=: one sample file of an installed library,
                               only from inside that library's folder (a path that leaves it is refused).

What the browser stem leaves out is listed in `differences`, never hidden: the stem stages a render runs after the
sampler (the dynamic tilt of a one-layer library, the part's timbre and variety stages, the DC block, onset alignment
and the direction sheet's hard cuts) are not applied, and sfizz_render, when a block names it, is not what plays.
"""
import base64
import math
import os
import re

from common import ENGINE_LOCK, _load_json
from projects import pick_score, project_dir

LIB_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 _.+-]{0,79}$')
AUDIO_EXT = ('.wav', '.flac', '.ogg', '.aif', '.aiff')
MIN_HOP = 128                   # the dynamics curve sent to the page: one point every ~3 ms is enough to ride
DIFFERENCES = [
    'the stem stages after the sampler (one-layer tilt, timbre, variety, DC block, onset alignment, hard cuts) are not '
    'applied in the browser',
    'the browser plays the Rust sampler (sfz_core); a block that asks for sfizz_render is heard that way only in a render',
]


def _b64(a):
    import numpy as np
    return base64.b64encode(np.ascontiguousarray(np.asarray(a, dtype='<f8')).tobytes()).decode('ascii')


def _lib_dirs(lib, project):
    import sfz_libs
    out = []
    for pr in sfz_libs.search_roots(project):
        d = os.path.realpath(str(sfz_libs.lib_dir(sfz_libs.libs_root(pr), lib)))
        if os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def _inside(path, root):
    try:
        return os.path.commonpath([os.path.realpath(path), root]) == root
    except ValueError:                          # another drive (Windows)
        return False


def spec(pid, body):
    """The request's entry: the work runs in a pool worker process (its own presets and renderer, so several parts are
    prepared at once); MIXER_PRINT_WORKERS=0 keeps the old in-process path behind ENGINE_LOCK."""
    pdir = project_dir(pid)
    import livefx
    if livefx._workers() == 0:
        with ENGINE_LOCK:
            return _spec(pdir, body)
    pool = livefx._pool()
    try:
        return pool.submit(_spec, pdir, dict(body)).result(timeout=900)
    except livefx.cf.BrokenExecutor:
        livefx._drop(pool)
        raise


def _edited_notes(tr, notes):
    """The track's notes with the page's edits applied: [t, d, p, v, idx, off, art, kw] per note (beats), as the save
    sends them. A note with an idx starts from that score note (so what the page does not edit stays), the rest is new.
    Only what a sampler plays is read (time, length, pitch, velocity, articulation, cc11, bend, glide)."""
    if not isinstance(notes, list) or len(notes) > 20000:
        raise ValueError('notes: a list of up to 20000 notes')
    old = list(tr.get('notes') or [])
    gain_scale = bool(old) and all(float(n.get('v', 80)) <= 1.0 for n in old if isinstance(n, dict))
    out = []
    for n in notes:
        t_b, d_b, p, v = float(n[0]), float(n[1]), int(n[2]), float(n[3])
        if not (t_b >= 0 and 0 < d_b <= 4096 and 0 <= p <= 127 and 1 <= v <= 127):
            raise ValueError(f'note {list(n[:4])} out of range')
        idx = n[4] if len(n) > 4 else None
        base = dict(old[idx]) if isinstance(idx, int) and 0 <= idx < len(old) and isinstance(old[idx], dict) else {}
        base.update(t=round(t_b, 4), d=round(d_b, 4), p=p, v=round(v / 127.0, 4) if gain_scale else int(round(v)))
        if len(n) > 6:
            if n[6]:
                base['art'] = str(n[6])
            else:
                base.pop('art', None)
        if len(n) > 7 and (n[7] is None or isinstance(n[7], dict)):
            kw = dict(base.get('kw') or {})
            sent = n[7] or {}
            for ek in ('cc11', 'bend_cents', 'gl'):
                if sent.get(ek) is None:
                    kw.pop(ek, None)
                else:
                    kw[ek] = round(float(sent[ek]), 3)
            if kw:
                base['kw'] = kw
            else:
                base.pop('kw', None)
        out.append(base)
    out.sort(key=lambda n: (n['t'], n['p']))
    return out


def _spec(pdir, body):
    import sfz_libs
    import sfz_py
    import sfz_render
    import sfz_rs
    import presets
    import numpy as np
    import render_natural as rn

    name = str(body.get('track') or '')
    path, _ = pick_score(pdir, body.get('score'))
    score = _load_json(path, {}) or {}
    tracks = score.get('tracks') or []
    tr = next((t for t in tracks if t.get('name') == name), None)
    if tr is None:
        raise KeyError(f'no track {name!r} in the score')
    if body.get('notes') is not None:         # the page's unsaved edits to this part, in the save payload's encoding
        tr = dict(tr)
        tr['notes'] = _edited_notes(tr, body['notes'])
        tracks = [tr if t.get('name') == name else t for t in tracks]
    sr = int(body.get('sr') or 48000)
    if not 8000 <= sr <= 192000:
        raise ValueError(f'sr {sr} is out of range')

    parts = []

    def capture(ev, offs, tm, blk, dyn_level, _sr, project=None, quality=10, polyphony=256):
        blk = sfz_libs.effective_block(blk, project)
        got = sfz_rs.build_spec(ev, offs, blk, dyn_level, sr, project=project, polyphony=polyphony)
        parts.append((blk, got))
        return np.zeros((1, 2), np.float32)

    if True:                                   # (was `with ENGINE_LOCK`: the caller isolates the process-global state)
        presets.reset_projects()
        presets.add_project(pdir)
        if not rn._is_sfz_track(tr):          # after add_project: the project's own instrument presets must be visible
            presets.reset_projects()
            raise ValueError(f'track {name!r} is not played by an SFZ library')
        real = sfz_render._render_one
        sfz_render._render_one = capture
        try:
            seed0 = score.get('seed', 7)
            ts = score.get('ts', [4, 4])
            tm = rn.hz.tempo_map_for(score, seed=seed0)
            cfg = score.get('humanize', 'natural')
            t = rn._mark_accompanied(tr, tracks)
            t = rn._prepare_editing(t, tm)
            raw_inst = str(t.get('instrument', 'piano'))
            inst_cfg = rn._inst_cfg_for(t)
            seed = rn._track_seed(name, t, tm, cfg)
            blk0 = sfz_render.expand_block(sfz_render.block_of(raw_inst, t, inst_cfg) or {})
            rn._sfz_track(t, tm, cfg, seed, ts, score.get('swing', 0.5), score.get('dynamics'), raw_inst, inst_cfg)
            out = []
            for blk, got in parts:
                patch = os.path.realpath(str(got['patch_path']))
                lib = str(blk.get('library'))
                root = next((d for d in _lib_dirs(lib, pdir) if _inside(patch, d)), None)
                if root is None:
                    raise ValueError(f'{os.path.basename(patch)} is not inside the {lib} library folder')
                vals = np.asarray(got['dyn_vals'], dtype=np.float64)
                hop = int(got['dyn_hop'] or 0)
                if hop > 0 and len(vals):
                    k = max(1, math.ceil(MIN_HOP / hop))
                    vals, hop = vals[::k], hop * k
                out.append(dict(library=lib, patch=os.path.relpath(patch, root).replace(os.sep, '/'),
                                text='\n'.join(sfz_py._read_lines(patch)), spec=got['spec'], dyn_hop=hop,
                                dyn=_b64(vals), rand=_b64(got['rand'])))
        finally:
            sfz_render._render_one = real
            presets.reset_projects()
    div = blk0.get('divisi') if isinstance(blk0, dict) else None
    players = min(6, int(div.get('players', 1))) if isinstance(div, dict) else 1
    return dict(track=name, sr=sr, gain=(1.0 / math.sqrt(players)) if players >= 2 else 1.0, parts=out,
                differences=DIFFERENCES)


def sample_file(pid, lib, rel):
    """The absolute path of one sample of library `lib`, only from inside that library's folder."""
    pdir = project_dir(pid)
    lib = str(lib or '')
    if not LIB_NAME.match(lib):
        raise KeyError('not a library name')
    rel = str(rel or '').replace('\\', '/')
    if not rel or rel.startswith('/') or ':' in rel.split('/')[0] or not rel.lower().endswith(AUDIO_EXT):
        raise KeyError('not a sample path')
    for root in _lib_dirs(lib, pdir):
        cand = os.path.normpath(os.path.join(root, rel))
        if _inside(cand, root) and os.path.isfile(cand):
            return cand
    raise KeyError(f'no sample {rel!r} in {lib}')

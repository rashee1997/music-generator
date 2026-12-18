#!/usr/bin/env python3
"""sfz_rs.py - the SFZ renderer in Rust: `sfz_py.render_track`, same interface, same notes, on every core.

The sampler itself lives in `scripts/rust_engine/sfz_core` (parser, WAV decoder, voice and track planner) and is called
through `musicgen_dsp_rs.sfz_render_track`, built by `python scripts/setup_skill.py`. The browser preview runs the same
crate in WASM (`mixer-ui/web/js/sfz-worker.js`), fed by `build_spec` below, so a preview and a render play the same
voices.

What stays in Python is what needs Python: finding the patch (`sfz_libs`), the play options (`sfz_py.play_options`),
the round-robin random stream (numpy's default_rng with sfz_py's seed, so both engines pick the same takes), the track's
dynamics curve (`dyn_level` is a Python callable; it is sampled every `DYN_HOP` frames, and exactly at each note-on), and
decoding a sample that is not WAV (soundfile). Everything else runs in Rust.

Not covered, so `available_for(blk)` says no and sfz_render plays sfz_py instead: `play.interp` "linear" and
`play.python_voice` (both are sfz_py's numpy voice).
"""
import json
import math
import zlib
from pathlib import Path

import numpy as np

import sfz_py

DYN_HOP = 16                 # frames between two points of the dynamics curve (0.33 ms at 48 kHz)
CCN = {'expression': 11, 'volume': 7, 'modwheel': 1}

try:
    import musicgen_dsp_rs as _RS
    if not hasattr(_RS, 'sfz_render_track'):
        _RS = None
except Exception:              # not built: sfz_render falls back to sfizz_render / sfz_py
    _RS = None


class SfzRsUnavailable(sfz_py.SfzPyUnavailable):
    """The library, the patch or a sample is missing, or the Rust engine is not built."""


def available():
    return _RS is not None


def available_for(blk):
    """True when the Rust engine is built and plays everything this block asks for."""
    if _RS is None:
        return False
    try:
        opts = sfz_py.play_options(blk)
    except ValueError:
        return False                                    # sfz_py reports the bad option with its own message
    return opts.get('interp', 'cubic') == 'cubic' and not opts.get('python_voice')


def clear_cache():
    if _RS is not None:
        _RS.sfz_clear_cache()


def _dyn_at(dyn_level, t):
    try:
        return float(dyn_level(float(t)))
    except Exception:
        return float('nan')


def _dyn_grid(dyn_level, n, sr, hop=DYN_HOP):
    """The dynamics curve every `hop` frames from 0 to past frame n (empty when the callable fails)."""
    m = n // hop + 2
    t = np.arange(m, dtype=np.float64) * (hop / float(sr))
    try:
        v = np.asarray(dyn_level(t), dtype=np.float64)
        if v.shape != t.shape:
            v = np.full(m, float(np.mean(v)))
        return v
    except Exception:
        return np.zeros(0, np.float64)


def _vel_curve(c):
    if not c:
        return None
    if isinstance(c, dict):
        return {'gamma': float(c.get('gamma', 1.0) or 1.0)}
    if isinstance(c, (list, tuple)) and len(c) >= 2:
        return [[float(p[0]), float(p[1])] for p in c]
    return None


def _curves(obj):
    """{"1": [[t, v], ...]} with numbers only (the JSON the engine reads)."""
    out = {}
    for k, pts in (obj or {}).items() if isinstance(obj, dict) else ():
        try:
            out[str(int(k))] = [[float(a), float(b)] for a, b in pts]
        except (TypeError, ValueError):
            continue
    return out


def build_spec(ev, offs, blk, dyn_level, sr, project=None, tail_s=None, polyphony=256, hop=DYN_HOP):
    """Everything the engine needs for one track: {patch_path, spec (JSON), dyn_hop, dyn_vals, rand}.
    Also used by the mixer page (`mixer-ui/api/sfzpreview.py`) for the browser preview."""
    import sfz_libs

    try:
        patch_path = sfz_libs.find_patch(blk['library'], blk['patch'], project)
    except (LookupError, SystemExit) as ex:
        raise SfzRsUnavailable(str(ex))
    sr = int(sr)
    opts = sfz_py.play_options(blk)
    tail = float(blk.get('tail_s', 3.0) if tail_s is None else tail_s)
    arch = blk.get('note_dyn')
    if arch is None:
        arch = {'release_db': 2.5, 'release_s': 0.12}
    arch_v = None
    if arch and arch.get('enabled', True):
        arch_v = [float(arch.get('release_db', 0.0) or 0.0), float(arch.get('release_s', 0.0) or 0.0)]
    al = opts.get('auto_loop')
    play = {
        'min_release_s': float(opts.get('min_release_s') or 0.0),
        'sample_end_fade_s': float(opts.get('sample_end_fade_s') or 0.0),
        'same_key': opts['same_key'],
        'same_key_release_s': float(opts['same_key_release_s']),
        'auto_loop': {k: float(v) for k, v in al.items()} if al else None,
        'sub_hp': float(opts['sub_hp']) if opts.get('sub_hp') else None,
        'pedal': bool(opts.get('pedal')),
        'vel_curve': _vel_curve(opts.get('vel_curve')),
        'bend_range_cents': float(opts.get('bend_range_cents', 200.0)),
    }
    ks = {str(k): int(sfz_py._pitch(v, v)) for k, v in (blk.get('keyswitches') or {}).items()}
    events, note_cc = [], []
    for i, e in enumerate(ev):
        art = e.get('art')
        k = ks.get(str(art), -1) if art is not None else -1
        events.append([float(e['t']), int(e['p']), float(e['v']), float(offs[i]), float(e.get('c', 0.0) or 0.0),
                       int(k), 1 if art == 'legato' else 0, _dyn_at(dyn_level, e['t'])])
        for num, pts in _curves(e.get('cc')).items():
            note_cc.append([i, int(num), pts])
    entry = sfz_libs.registry().get(blk['library'], {})
    spec = {
        'sr': sr, 'tail_s': tail, 'arch': arch_v, 'play': play,
        'pedal_gap_s': float(blk.get('pedal_gap_s', 0.25)),
        'polyphony': max(1, int(polyphony or 256)),
        'ccn': CCN.get(str(blk.get('cc', 'expression'))),
        'controls': {str(int(k)): float(v) for k, v in (blk.get('controls') or {}).items()},
        'set_cc': {},
        'cc_curves': _curves(blk.get('cc_curves')),
        'patch_name': str(blk.get('patch', '')),
        'legato_overlap_s': float(blk.get('legato_overlap_s', 0.04)),
        'slur': [float(blk.get('slur_overlap_s', 0.025)), float(blk.get('slur_glide_cents', -20.0)),
                 float(blk.get('slur_glide_s', 0.04)), float(blk.get('slur_vel_scale', 0.88))],
        'phase_align': bool(blk.get('phase_align', True)),
        'dc_hp_hz': float(blk.get('dc_hp_hz', 0.0) or 0.0),
        'player': blk.get('player'),
        'spectral': blk.get('spectral'),
        'vel_xfade': blk.get('vel_xfade'),
        'formant_fix': bool(blk.get('formant_fix', False)),
        'release_ring': bool(blk.get('release_ring', False)),
        'player_noise_db': blk.get('player_noise_db'),
        'trim_db': float(blk.get('trim_db', entry.get('trim_db', 0.0))),
        'events': events,
        'note_cc': note_cc,
    }
    try:
        import importlib
        _sfzpy = importlib.import_module('sfz_py')
        _sc = {}
        for _r in _sfzpy.parse_patch(patch_path).regions:
            for _k, _v in (_r.get('set_cc') or {}).items():
                _sc.setdefault(int(_k), float(_v))
        spec['set_cc'] = {str(k): v for k, v in _sc.items()}
    except Exception:
        pass
    t_end = (max(float(o) for o in offs) + tail) if len(offs) else tail
    n = max(1, int(math.ceil(max(0.0, t_end) * sr)) + 1)
    seed = zlib.crc32(f'{Path(patch_path).name}|{blk.get("seed", 0)}|{blk.get("rr_seed", 0)}'.encode())
    # the same draws, in the same order, as sfz_py: one round-robin draw, one delay_random, one offset_random
    rand = np.random.default_rng(seed).random(len(ev) * 3)
    text = json.dumps(spec, allow_nan=True)
    return {'patch_path': str(patch_path), 'spec': text, 'dyn_hop': int(hop),
            'dyn_vals': _dyn_grid(dyn_level, n, sr, hop), 'rand': rand}


def _load_other(path):
    """A sample that is not WAV (FLAC, Ogg, AIFF): (float32 [n, ch], rate, smpl loop or None)."""
    import soundfile as sf
    data, fs = sf.read(str(path), dtype='float32', always_2d=True)
    loop = sfz_py.smpl_loop(path) if str(path).lower().endswith('.wav') else None
    return np.ascontiguousarray(data), float(fs), loop


_OPCODE_REPORTED = set()     # patch paths already reported (a render logs one line per patch, A0)


def opcode_report(patch_path):
    """One log line per patch: opcodes the patch carries that this engine does not play, or '' when there are none
    (A0). The count comes from the Python parser (`sfz_py.parse_patch(...).unread`), which reads the same opcodes
    as the Rust one (READ_OPCODES in both)."""
    try:
        unread = sfz_py.parse_patch(patch_path).unread
    except Exception:
        return ''
    if not unread:
        return ''
    parts = ', '.join(f'{k} x{v}' for k, v in sorted(unread.items(), key=lambda kv: -kv[1]))
    return f'  [sfz] {Path(patch_path).name}: {sum(unread.values())} opcode(s) not played ({parts})'


def render_track(ev, offs, blk, dyn_level, sr, project=None, tail_s=None, quality=10, polyphony=256):
    """Stereo float32 stem for one track (see `sfz_py.render_track`). Raises SfzRsUnavailable."""
    if _RS is None:
        raise SfzRsUnavailable('the Rust SFZ engine is not built: run python scripts/setup_skill.py')
    if not len(ev):
        try:
            import sfz_libs
            sfz_libs.find_patch(blk['library'], blk['patch'], project)
        except (LookupError, SystemExit) as ex:
            raise SfzRsUnavailable(str(ex))
        return np.zeros((0, 2), np.float32)
    s = build_spec(ev, offs, blk, dyn_level, sr, project=project, tail_s=tail_s, polyphony=polyphony)
    if s['patch_path'] not in _OPCODE_REPORTED:
        line = opcode_report(s['patch_path'])
        if line:
            print(line, flush=True)
        _OPCODE_REPORTED.add(s['patch_path'])
    try:
        y, stats = _RS.sfz_render_track(s['patch_path'], s['spec'], s['dyn_hop'], s['dyn_vals'], s['rand'], _load_other)
    except ValueError as ex:
        raise SfzRsUnavailable(str(ex))
    for k, v in stats.items():
        if str(k).startswith('unread:'):
            sfz_py._count('unread_opcode_regions', int(v))
            continue
        sfz_py._count(k, int(v))
    pdb = blk.get('player_noise_db')
    if pdb is not None:
        try:
            pdb = float(pdb)
        except (TypeError, ValueError):
            pdb = None
    if pdb is not None and y.shape[0] > 0:
        # player noise bed: shaped noise at the requested level relative to the part
        rng = np.random.default_rng(int(blk.get('seed', 0)) ^ 0x5a5a)
        noise = rng.standard_normal((y.shape[0], 2)).astype(np.float32) * 0.1
        # gentle lowpass shaping via moving average
        k = 8
        kernel = np.ones(k, dtype=np.float32) / k
        for c in range(2):
            noise[:, c] = np.convolve(noise[:, c], kernel, mode='same')
        part_rms = float(np.sqrt(np.mean(y.astype(np.float64) ** 2) + 1e-30))
        noise_rms = part_rms * (10.0 ** (pdb / 20.0))
        cur = float(np.sqrt(np.mean(noise.astype(np.float64) ** 2) + 1e-30))
        if cur > 0:
            noise = noise * (noise_rms / cur)
        y = (y.astype(np.float32) + noise.astype(np.float32)).astype(np.float32)
    return y


def info():
    return f'sfz_rs (Rust, sfz_core) {"built" if _RS is not None else "not built"}'


if __name__ == '__main__':
    print(info())

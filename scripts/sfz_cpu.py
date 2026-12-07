"""sfz_cpu.py - play a track through an SFZ library on the CPU, with no external binary.

`sfz_render.py` plays an SFZ library through `sfizz_render`, an external process. That binary is pinned to 1.2.3 and
prebuilt for Windows only, so on Linux and macOS the SFZ path simply fails with "the sfizz engine is not installed"
even though the library is there and the machine could render it. This module is the CPU path it falls back to.

The engine is `pysfizz` (Python bindings to libsfizz, BSD-2-Clause, a manylinux/macOS/Windows wheel). Its Python API
is narrower than the C++ library: the wheel exposes `load_sfz_file()`, `get_note_info()` and
`render_note(pitch, vel, note_on_dur, render_dur)`, not a timeline. It is therefore used as a *voice sampler*: every
note of the score is rendered on its own (the library still parses the whole `.sfz`: key and velocity layers,
round-robin, keyswitches via the region map, loops, filters, `ampeg_*`), and the voices are summed at their onsets
into one stereo stem. libsfizz applies the region's own gain, pan, filter and envelope, so the timbre is the
library's; only the per-note MIDI controller stream is not available (see the limits below).

Limits, stated rather than hidden:

  * CC1 / CC11 crossfades cannot be sent. Dynamics are applied as a relative level curve over each note's rendered
    audio (the shape of the score's arc and the preset's per-note arch), not as a sample crossfade. A library that
    changes *timbre* with the modwheel will sound like its base layer at that dynamic.
  * No pitch bend and no sustain pedal (render_note starts a note and releases it once).
  * Playback is deterministic: the same score and library give the same samples, in the same order.

Nothing here writes a file or opens an audio device: it returns a stereo float32 array at the project sample rate,
with each note's release tail rendered past its note-off.
"""
import os

import numpy as np

CACHE_MAX = 4                     # loaded synths kept alive: one library is usually shared by several tracks
_SYNTHS = {}                      # (sfz path, sr, block) -> pysfizz.Synth


class SfzCpuUnavailable(RuntimeError):
    """pysfizz, the library or the patch is missing. The message says what fixes it."""


def info():
    """What the CPU path found: {engine, version, path} or {engine: None, why}."""
    try:
        import pysfizz
    except Exception as ex:
        return {'engine': None, 'why': f'pysfizz is not installed ({ex}); pip install pysfizz'}
    return {'engine': 'pysfizz', 'version': getattr(pysfizz, '__version__', '?'),
            'path': getattr(pysfizz, '__file__', '')}


def available():
    """True when the CPU SFZ engine can be used on this host."""
    return info().get('engine') is not None


def _synth(sfz_path, sr, block=1024):
    """A loaded pysfizz synth for this patch (cached: loading a library costs seconds)."""
    key = (str(sfz_path), int(sr), int(block))
    got = _SYNTHS.get(key)
    if got is not None:
        return got
    try:
        import pysfizz
    except Exception as ex:
        raise SfzCpuUnavailable(f'the CPU SFZ engine is unavailable: {ex}; run pip install pysfizz')
    if len(_SYNTHS) >= CACHE_MAX:
        _SYNTHS.pop(next(iter(_SYNTHS)))
    s = pysfizz.Synth(sample_rate=int(sr), block_size=int(block))
    try:
        ok = s.load_sfz_file(str(sfz_path))
    except Exception as ex:
        raise SfzCpuUnavailable(f'{os.path.basename(str(sfz_path))} could not be loaded by pysfizz: {ex}')
    if not ok:
        raise SfzCpuUnavailable(f'{os.path.basename(str(sfz_path))} has no playable region: sfizz read the file '
                                f'but found nothing to play (a missing sample shows up the same way)')
    _SYNTHS[key] = s
    return s


def clear_cache():
    _SYNTHS.clear()


def _level_at(dyn_level, t):
    try:
        v = float(dyn_level(float(t)))
    except Exception:
        return 1.0
    return float(np.clip(v, 1e-3, 8.0))


def render_track(ev, offs, blk, dyn_level, sr, project=None, tail_s=None, quality=10, polyphony=256):
    """Stereo float32 stem for one track, rendered on the CPU through `pysfizz`.

    `ev` are the humanised events (t, p, v 1-127, optional art), `offs` their note-off times, `blk` the resolved
    `sfz` block. Raises SfzCpuUnavailable when the library or the engine is missing, so the caller reports it the
    same way it reports a missing sfizz_render.
    """
    import sfz_libs

    try:
        patch = sfz_libs.find_patch(blk['library'], blk['patch'], project)
    except (LookupError, SystemExit) as ex:
        raise SfzCpuUnavailable(str(ex))
    sr = int(sr)
    tail = float(blk.get('tail_s', 3.0) if tail_s is None else tail_s)
    if not len(ev):
        return np.zeros((0, 2), np.float32)
    synth = _synth(patch, sr, block=1024)

    # The stem runs from the first onset to the last note-off plus its release. Nothing is padded at the front:
    # the caller positions the stem on the timeline by its own onsets.
    t0 = 0.0                                        # the stem starts at the timeline's zero, as the sfizz path's does
    t_end = max(float(o) for o in offs) + tail
    n = max(1, int(np.ceil(max(0.0, t_end - t0) * sr)) + 1)
    out = np.zeros((n, 2), np.float32)

    # Dynamics: the score's curve is a controller stream in the binary path. Here it becomes a relative level over
    # each note's own audio (the arc inside a note survives; the library's crossfade timbre does not).
    arch_cfg = blk.get('note_dyn')
    taper_db, taper_s = 0.0, 0.0
    if isinstance(arch_cfg, dict):
        taper_db = float(arch_cfg.get('release_db', 0.0) or 0.0)
        taper_s = max(0.0, float(arch_cfg.get('release_s', 0.0) or 0.0))
    elif arch_cfg is not False:
        taper_db, taper_s = 2.5, 0.12                     # the shipped NOTE_DYN defaults in sfz_render

    for e, off in zip(ev, offs):
        start = float(e['t'])
        dur = max(0.02, float(off) - start)
        seg_note_on = int(np.clip(round(dur * sr), 1, n))
        seg_render = int(np.clip(round((dur + tail) * sr), seg_note_on + 1, 20 * sr))
        try:
            y = np.asarray(synth.render_note(int(e['p']), int(np.clip(round(float(e['v'])), 1, 127)),
                                             seg_note_on / sr, seg_render / sr), dtype=np.float32)
        except Exception as ex:
            raise SfzCpuUnavailable(f'pysfizz failed on note {int(e["p"])} of {patch.name}: {ex}')
        if y.ndim == 2 and y.shape[0] <= 2 and y.shape[1] > y.shape[0]:
            y = y.T                                        # pysfizz returns (channels, samples)
        if y.ndim == 1:
            y = np.repeat(y[:, None], 2, axis=1)
        y = y[:, :2]
        if not y.size:
            continue
        # relative dynamics: the curve at this moment over the curve at the onset, so the written arc's shape is
        # kept and the note's absolute level is not counted twice (velocity already chose the layer)
        lv0 = _level_at(dyn_level, start)
        if abs(lv0 - 1.0) > 1e-6:
            t_axis = start + np.arange(len(y), dtype=np.float32) / sr
            try:
                curve = np.asarray(dyn_level(t_axis), dtype=np.float32)
                if curve.shape != t_axis.shape:
                    curve = np.full(len(t_axis), float(np.mean(curve)), np.float32)
                y = y * np.clip(curve / lv0, 0.05, 4.0)[:, None]
            except Exception:
                y = y * np.float32(1.0 / lv0)
        if taper_db > 0 and taper_s > 0:                   # the phrase-end taper the CC path sends
            k = min(len(y), int(taper_s * sr))
            if k > 1:
                ramp = np.linspace(0.0, 1.0, k, dtype=np.float32)
                y[-k:] *= (10.0 ** (-taper_db * ramp / 20.0))[:, None]
        i0 = int(round((start - t0) * sr))
        if i0 < 0:
            y, i0 = y[-i0:], 0
        seg = y[:max(0, n - i0)]
        out[i0:i0 + len(seg)] += seg

    hp_hz = float(blk.get('dc_hp_hz', 0.0) or 0.0)
    if hp_hz > 0:
        from scipy.signal import butter, sosfilt
        out = sosfilt(butter(2, hp_hz, btype='highpass', fs=sr, output='sos'), out, axis=0).astype(np.float32)
    entry = sfz_libs.registry().get(blk['library'], {})
    trim = float(blk.get('trim_db', entry.get('trim_db', 0.0)))
    return (out * 10 ** (trim / 20.0)).astype(np.float32)


def selftest(sfz_path, sr=44100):
    """(ok, detail): load a patch and render one note. Used by the tests and by `sfz_render --probe`."""
    try:
        s = _synth(sfz_path, sr)
        y = np.asarray(s.render_note(60, 100, 0.2, 0.5), dtype=np.float32)
    except SfzCpuUnavailable as ex:
        return False, str(ex)
    peak = float(np.abs(y).max()) if y.size else 0.0
    frames = max(y.shape) if y.ndim == 2 else len(y)
    return (peak > 1e-6), f'peak {peak:.4f} over {frames} samples'

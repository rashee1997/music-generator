# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""genericfx.py - the standard processors every piece reaches for, plus `custom`, a data-driven catch-all.

`reverb`, `delay`, `chorus`, `flanger`, `phaser`, `autopan`, `distortion`, `bitcrush`, `stereo_width`, `exciter` and
`compressor` are the generic shapes that used to be missing (they were only reachable as Pedalboard plugins). `custom`
builds any of the same shapes from data (`mode` + parameters, no code), so a project can create an fx that does not
exist in the library yet: pick the closest `mode`, set its numbers, and it is a project chain preset like any other.

Same contract as modfx.py: `fn(x, sr, p, rng) -> y`, same length and channels. Every default, range and character is
in references/data/presets/fx/effects.json; nothing here holds a number.
"""
import numpy as np
from scipy import signal

from . import core

BLOCK = 512


def _sub(x, p, sr):
    n = len(x)
    i0, i1 = core.span(p, n, sr)
    return i0, i1, x[i0:i1]


def _ir(sr, decay_s, rng, shape=(0, 2)):
    ln = max(16, int(round(float(decay_s) * sr)))
    t = np.arange(ln) / sr
    env = 10.0 ** (-3.0 * t / max(0.01, float(decay_s)))
    ir = rng.standard_normal((ln, 2)) * env[:, None]
    return ir


def reverb(x, sr, p, rng):
    """A generated room: a noise impulse response decaying 60 dB in decay_s, predelayed and damped by a lowpass on the tail."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 64:
        return y
    ir = _ir(sr, float(p['decay_s']), rng)
    if float(p['damp_hz']) < 0.49 * sr:
        b, a = signal.butter(1, float(p['damp_hz']) / (0.5 * sr), btype='low')
        ir = np.stack([signal.lfilter(b, a, ir[:, c]) for c in range(2)], axis=1)
    predelay = int(round(float(p['predelay_ms']) * sr / 1000.0))
    wet = np.stack([signal.fftconvolve(sub[:, c].astype(np.float64), ir[:, c])[:len(sub) + len(ir)] for c in range(2)], axis=1)
    # A predelay DELAYS the tail (silence first, then the room), so the wet is pushed later and the last samples fall off
    # the end of the stem.
    wet = np.concatenate([np.zeros((predelay, 2)), wet])[:len(sub)].astype(np.float32) if predelay else wet[:len(sub)].astype(np.float32)
    wet = core.match_rms(wet, core.rms(sub) * core.db(p['wet_db']))
    y[i0:i1] = sub + wet
    return y


def delay(x, sr, p, rng):
    """A feedback delay: repeats every time_s, each quieter by feedback and darker by damp_hz."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    step = max(1, int(round(float(p['time_s']) * sr)))
    fb = float(p['feedback'])
    wet = np.zeros_like(sub)
    cur = sub.astype(np.float64).copy()
    if float(p['damp_hz']) < 0.49 * sr:
        b, a = signal.butter(1, float(p['damp_hz']) / (0.5 * sr), btype='low')
        cur = np.stack([signal.lfilter(b, a, cur[:, c]) for c in range(2)], axis=1)
    gain = fb
    while gain > 0.01:
        at = step
        if at >= len(sub):
            break
        wet[at:] += gain * cur[:len(sub) - at]
        cur = np.stack([signal.lfilter(b, a, cur[:, c]) for c in range(2)], axis=1) if float(p['damp_hz']) < 0.49 * sr else cur
        gain *= fb
    wet = core.match_rms(wet.astype(np.float32), core.rms(sub) * core.db(p['wet_db']))
    y[i0:i1] = sub + wet
    return y


def _lfo_delay(x, sr, p, feedback=0.0):
    n = len(x)
    rate = float(p['rate_hz'])
    depth = float(p['depth_ms']) * sr / 1000.0
    base = float(p.get('base_ms', 20.0)) * sr / 1000.0
    t = np.arange(n) / sr
    lfo = np.sin(2.0 * np.pi * rate * t)
    lfo = 0.5 + 0.5 * lfo
    pos = np.arange(n) - (base + depth * lfo)
    wet = core.read_at(x, pos)
    if feedback > 0.0:
        # One feedback pass through the same modulated tap: the classic flanger comb.
        wet = wet + np.float32(feedback) * core.read_at(wet, np.arange(n) - (base + depth * lfo))
    return wet


def chorus(x, sr, p, rng):
    """A chorus: a modulated short delay mixed under the dry stem."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    wet = _lfo_delay(sub, sr, p)
    wet = core.match_rms(wet, core.rms(sub) * core.db(p['wet_db']))
    y[i0:i1] = sub + wet
    return y


def flanger(x, sr, p, rng):
    """A flanger: a faster, shallower modulated delay with feedback, the comb sweeping through the spectrum."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    wet = _lfo_delay(sub, sr, p, feedback=float(p['feedback']))
    wet = core.match_rms(wet, core.rms(sub) * core.db(p['wet_db']))
    y[i0:i1] = sub + wet
    return y


def phaser(x, sr, p, rng):
    """A phaser: a series of allpass sections whose frequencies sweep with the LFO."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    stages = max(1, int(p['stages']))
    rate = float(p['rate_hz'])
    t = np.arange(len(sub)) / sr
    lfo = 0.5 + 0.5 * np.sin(2.0 * np.pi * rate * t)
    # First-order allpass per block via lfilter: y[n] = -g*x[n] + x[n-1] + g*y[n-1], g from the LFO in [0.1, 0.9].
    from spatial_hrtf import _rust_ops
    g_blocks = np.array([0.1 + 0.8 * float(np.mean(lfo[s:min(len(sub), s + BLOCK)]))
                         for s in range(0, len(sub), BLOCK)], dtype=np.float64)
    out = _rust_ops.phaser_allpass_f64(sub.astype(np.float64), g_blocks, BLOCK, stages)
    if out is None:
        out = sub.astype(np.float64).copy()
        zi = np.zeros((stages, 1, sub.shape[1]))       # lfilter's state: (max(len(a), len(b)) - 1) rows per channel
        for b_idx, s in enumerate(range(0, len(sub), BLOCK)):
            e = min(len(sub), s + BLOCK)
            g = float(g_blocks[b_idx])
            b, a = np.array([-g, 1.0]), np.array([1.0, g])
            seg = out[s:e].copy()
            for k in range(stages):
                seg, zi[k] = signal.lfilter(b, a, seg, axis=0, zi=zi[k])
            out[s:e] = seg
    y[i0:i1] = out.astype(np.float32)
    return y


def autopan(x, sr, p, rng):
    """Auto-pan: the stereo image walks left and right with the LFO; depth 1 reaches the edges."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    t = np.arange(len(sub)) / sr
    pan = np.sin(2.0 * np.pi * float(p['rate_hz']) * t) * float(p['depth'])
    theta = (pan + 1.0) * np.pi / 4.0
    gl = np.cos(theta)[:, None]
    gr = np.sin(theta)[:, None]
    y[i0:i1] = sub * np.concatenate([gl, gr], axis=1) * np.float32(1.4142)
    return y


def distortion(x, sr, p, rng):
    """Distortion: a tanh waveshaper driven `drive` times harder, darkened by `tone_hz`, level restored."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    drive = float(p['drive'])
    wet = np.tanh(drive * sub.astype(np.float64)).astype(np.float32)
    if float(p['tone_hz']) < 0.49 * sr:
        b, a = signal.butter(1, float(p['tone_hz']) / (0.5 * sr), btype='low')
        wet = np.stack([signal.lfilter(b, a, wet[:, c]) for c in range(2)], axis=1).astype(np.float32)
    wet = core.match_rms(wet, core.rms(sub) * core.db(p['level_db']))
    y[i0:i1] = wet
    return y


def bitcrush(x, sr, p, rng):
    """A bitcrush: quantised to `bits` bits and downsampled by `rate_factor`, the classic lo-fi staircase."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    bits = max(1, int(p['bits']))
    levels = float(2 ** bits)
    q = np.round(np.clip(sub, -1.0, 1.0) * (levels / 2.0)) / (levels / 2.0)
    factor = max(1, int(p['rate_factor']))
    if factor > 1:
        n = len(q)
        idx = np.arange(n) // factor
        q = q[idx * factor]
    y[i0:i1] = q.astype(np.float32)
    return y


def stereo_width(x, sr, p, rng):
    """Stereo width: the mid/side balance scaled by `width` (0 mono, 1 unchanged, 2 twice as wide)."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    w = float(p['width'])
    mid = (sub[:, 0] + sub[:, 1]) * 0.5
    side = (sub[:, 0] - sub[:, 1]) * 0.5 * w
    y[i0:i1, 0] = mid + side
    y[i0:i1, 1] = mid - side
    return y


def exciter(x, sr, p, rng):
    """An exciter: the band above corner_hz is saturated and added back, for air the samples lack."""
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    b, a = signal.butter(2, float(p['corner_hz']) / (0.5 * sr), btype='low')
    low = np.stack([signal.lfilter(b, a, sub[:, c].astype(np.float64)) for c in range(2)], axis=1)
    high = sub.astype(np.float64) - low
    wet = np.tanh(float(p['drive']) * high).astype(np.float32)
    wet = core.match_rms(wet, core.rms(sub) * core.db(p['amount_db']))
    y[i0:i1] = sub + wet
    return y


def compressor(x, sr, p, rng):
    """A plain peak compressor: above threshold_db the gain falls by (1 - 1/ratio), with makeup_db added back."""
    from .mixfx import _ctrl_env
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    det = p['_key'][i0:i1] if p.get('_key') is not None else sub          # a key input (sidechain) replaces the detector
    mono = np.max(np.abs(det.astype(np.float64)), axis=1)
    env = _ctrl_env(mono, sr, float(p['attack_ms']), float(p['release_ms']))
    thr = 10.0 ** (float(p['threshold_db']) / 20.0)
    ratio = max(1.0, float(p['ratio']))
    over = np.maximum(env, thr) / thr
    gr = over ** (1.0 / ratio - 1.0)
    y[i0:i1] = (sub * gr[:, None] * core.db(p['makeup_db'])).astype(np.float32)
    return y


def custom(x, sr, p, rng):
    """A project-built fx from data: `mode` picks the shape, the same numbers shape it. No code, no new effect name needed.

    mode `modulate`: LFO on level and pan. `shape`: a waveshape curve with drive. `echo`: a feedback delay.
    `space`: a generated reverb tail. `pan`: auto-pan. Any standard fx is one of these with the right numbers.
    """
    mode = p.get('mode', 'modulate')
    if mode == 'echo':
        return delay(x, sr, dict(p, time_s=p.get('time_s', 0.25), feedback=p.get('feedback', 0.35),
                                 damp_hz=p.get('damp_hz', 8000.0), wet_db=p.get('wet_db', -12.0)), rng)
    if mode == 'space':
        return reverb(x, sr, dict(p, decay_s=p.get('decay_s', 1.5), predelay_ms=p.get('predelay_ms', 10.0),
                                  damp_hz=p.get('damp_hz', 8000.0), wet_db=p.get('wet_db', -12.0)), rng)
    if mode == 'pan':
        return autopan(x, sr, dict(p, rate_hz=p.get('rate_hz', 0.5), depth=p.get('depth', 0.8)), rng)
    i0, i1, sub = _sub(x, p, sr)
    y = x.copy()
    if len(sub) < 8:
        return y
    if mode == 'shape':
        drive = float(p.get('drive', 2.0))
        curve = p.get('curve', 'tanh')
        s = sub.astype(np.float64) * drive
        if curve == 'hardclip':
            wet = np.clip(s, -1.0, 1.0)
        elif curve == 'fold':
            wet = 1.0 - np.abs(1.0 - np.abs(s))
        elif curve == 'square':
            wet = np.sign(s) * np.minimum(1.0, np.abs(s))
        else:
            wet = np.tanh(s)
        y[i0:i1] = wet.astype(np.float32)
        return y
    # modulate: LFO on level (and pan when depth pans)
    t = np.arange(len(sub)) / sr
    lfo = np.sin(2.0 * np.pi * float(p.get('rate_hz', 1.0)) * t)
    depth = float(p.get('depth', 0.5))
    gain = (1.0 - depth * 0.5 + depth * 0.5 * lfo)[:, None]
    pan = (lfo * depth * 0.5)[:, None]
    wet = sub * gain
    wet[:, 0] = wet[:, 0] * (1.0 - pan[:, 0] * 0.5)
    wet[:, 1] = wet[:, 1] * (1.0 + pan[:, 0] * 0.5)
    y[i0:i1] = wet.astype(np.float32)
    return y

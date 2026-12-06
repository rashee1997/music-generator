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

"""sfz_py.py - play a track through an SFZ library with a renderer written here, in numpy.

`sfz_render.py` prefers the `sfizz_render` binary, which is pinned to 1.2.3 and prebuilt for Windows. On Linux and
macOS that binary is missing while the library is present, so this module is the engine that plays it: it reads the
`.sfz` itself and renders the regions, instead of handing the file to another sampler. No binary, no libsfizz, no
optional dependency beyond numpy, scipy and soundfile, which the skill already needs.

What it implements (the SFZ v1/v2 opcodes a multisampled library uses):

  * headers and inheritance - `<global>`, `<master>`, `<group>`, `<region>`, `<control>` (with `default_path`),
    `#include`, `#define $name value` and `$name` substitution;
  * mapping - `key`, `lokey`/`hikey` (numbers or note names), `lovel`/`hivel`, `pitch_keycenter`, `pitch_keytrack`,
    `tune`, `transpose`, `offset`, `end`, `direction=reverse`;
  * round robin - `seq_length`/`seq_position`; keyswitches - `sw_last`, `sw_lokey`, `sw_hikey`;
  * release samples - `trigger=release` (with `rt_decay`), played and panned from the note-off;
  * choke groups - `group`, `off_group`, `off_time`;
  * sample playback - `loop_mode` (`no_loop`, `one_shot`, `loop_continuous`, `loop_sustain`), `loop_start`,
    `loop_end`, with linear interpolation and playback-rate pitch;
  * envelopes - `ampeg_delay/hold/attack/decay/sustain/release` (seconds or `%` of the sample), `ampeg_vel2attack`,
    `ampeg_vel2release`, `amp_veltrack` (the documented gain of `20*log10((v/127)^2)`), `amplitude`, `volume`;
  * filters - `fil_type` (`lpf_1p`, `lpf_2p`, `hpf_1p`, `hpf_2p`, `bpf_2p`, `brf_2p`), `cutoff`, `resonance`,
    `fil_keytrack`, as an RBJ biquad per voice;
  * output - one stereo float32 stem, each voice placed at its onset and summed.

Limits, stated rather than hidden (sfizz_render still does these):

  * no CC1/CC11 crossfade. The dynamics arc is a relative level curve over the rendered note (the same compromise the
    previous CPU path made), so a modwheel patch keeps its base timbre;
  * no pitch bend, no sustain pedal: the score's own note lengths are what sounds;
  * loop points stored in the audio file's metadata are not read (soundfile does not expose them): a looping region
    needs `loop_start`/`loop_end`, otherwise the sample plays whole;
  * the `xfade_*`, `lorand`/`hirand` and ARIA-only modulations are not applied; a region that depends on one plays
    without it.

Nothing here writes a file or opens an audio device. Output is deterministic: the same events and the same library
give the same samples, in the same order.
"""
import math
import os
import re
from pathlib import Path

import numpy as np

VERSION = '1.0'
_SAMPLE_CACHE = {}
_CACHE_MAX = 8                       # loaded samples kept alive; one patch reuses a few
_PATCH_CACHE = {}                    # (path, mtime, size) -> Patch


class SfzPyUnavailable(RuntimeError):
    """The patch, one of its samples or its regions cannot be played. The message says what to fix."""


def info():
    """What this engine is: always present, because it ships with the skill."""
    return {'engine': 'sfz_py', 'version': VERSION, 'path': os.path.abspath(__file__)}


def available():
    return True


def clear_cache():
    _SAMPLE_CACHE.clear()
    _PATCH_CACHE.clear()


# ------------------------------------------------------------------ parsing
_HDR = re.compile(r'<\s*([A-Za-z0-9_]+)\s*>')
_DEFINE = re.compile(r'^\s*#define\s+\$([A-Za-z0-9_]+)\s+(.+?)\s*$')
_INCLUDE = re.compile(r'^\s*#include\s+"([^"]+)"\s*$')
_TOKEN = re.compile(r'([A-Za-z_$][A-Za-z0-9_$]*)\s*=')
_NOTE = re.compile(r'^([a-gA-G])([#b]?)(-?\d+)$')


def _strip_comments(text):
    """`//` comments, but not the `//` of a URL inside a value."""
    return re.sub(r'(?<!:)//[^\n]*', '', text)


def _subst(text, macros):
    if not macros or '$' not in text:
        return text
    return re.sub(r'\$([A-Za-z0-9_]+)', lambda m: macros.get(m.group(1), m.group(0)), text)


def _read_lines(path, macros=None, seen=None, depth=0):
    """Every line of the patch with #include and #define resolved, in file order."""
    path = Path(path)
    if depth > 8 or not path.exists():
        return []
    key = path.resolve()
    seen = set() if seen is None else seen
    if key in seen:
        return []
    seen.add(key)
    macros = {} if macros is None else macros
    out = []
    for line in _strip_comments(path.read_text(encoding='utf-8', errors='replace')).splitlines():
        m = _INCLUDE.match(line)
        if m:
            inc = path.parent / _subst(m.group(1), macros).replace('\\', '/')
            out.extend(_read_lines(inc, macros, seen, depth + 1))
            continue
        d = _DEFINE.match(line)
        if d:
            macros[d.group(1)] = _subst(d.group(2), macros)
            continue
        out.append(_subst(line, macros))
    return out


def _segments(lines):
    """[(header, opcode text)] in file order."""
    segs, header, buf = [], None, []
    for line in lines:
        pos = 0
        for m in _HDR.finditer(line):
            buf.append(line[pos:m.start()])
            if header is not None:
                segs.append((header, ' '.join(buf)))
            header, buf, pos = m.group(1).lower(), [], m.end()
        buf.append(line[pos:])
    if header is not None:
        segs.append((header, ' '.join(buf)))
    return segs


def _ops(text):
    """[(opcode, value)] from one section's text. A value runs to the next `name=` token, so a sample path may hold
    spaces; surrounding quotes are removed."""
    ms = list(_TOKEN.finditer(text))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        raw = text[m.end():end].strip()
        if len(raw) >= 2 and raw[0] == raw[-1] == '"':
            raw = raw[1:-1]
        out.append((m.group(1).lower(), raw))
    return out


def _pitch(value, default):
    """A MIDI key from a number or a note name (c4 = 60, c#4 = 61, bb3 = 58)."""
    if value is None:
        return default
    m = _NOTE.match(str(value).strip())
    if m:
        base = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}[m.group(1).lower()]
        return base + {'#': 1, 'b': -1, '': 0}[m.group(2)] + (int(m.group(3)) + 1) * 12
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _num(raw, key, default=0.0):
    try:
        return float(raw[key])
    except (KeyError, TypeError, ValueError):
        return float(default)


def _time(raw, key, default=0.0):
    """An envelope time: seconds, or ('pct', fraction) when the patch writes `40%`."""
    v = str(raw.get(key, '')).strip()
    if not v:
        return default
    if v.endswith('%'):
        try:
            return ('pct', float(v[:-1]) / 100.0)
        except ValueError:
            return default
    try:
        return float(v)
    except ValueError:
        return default


def _seconds(value, sample_s):
    return max(0.0, float(value[1]) * sample_s) if isinstance(value, tuple) else max(0.0, float(value))


class Patch:
    """One .sfz file: its regions with every inherited opcode resolved, and its `<control>` block."""

    def __init__(self, path, regions, control, base):
        self.path = Path(path)
        self.regions = regions
        self.control = control
        self.base = Path(base)

    @property
    def name(self):
        return self.path.name

    def playable(self):
        return [r for r in self.regions if r.get('sample') is not None]


def _sample_path(value, base):
    if not value:
        return None
    p = str(value).strip().replace('\\', '/')
    if '$' in p:
        return None                    # an unexpanded macro: the region cannot be played
    path = Path(p)
    return path if path.is_absolute() else (base / path)


def _region(raw, base):
    """One region's opcodes as typed values, with the format defaults applied."""
    g = raw.get
    key = _pitch(g('key'), None)
    lokey = _pitch(g('lokey'), key if key is not None else 0)
    hikey = _pitch(g('hikey'), key if key is not None else 127)
    center = _pitch(g('pitch_keycenter'), key if key is not None else 60)
    loop_mode = str(g('loop_mode', 'no_loop')).strip().lower()
    return {
        'sample': _sample_path(g('sample'), base),
        'lokey': min(lokey, hikey), 'hikey': max(lokey, hikey),
        'lovel': int(_num(raw, 'lovel', 0)), 'hivel': int(_num(raw, 'hivel', 127)),
        'pitch_keycenter': center,
        'pitch_keytrack': _num(raw, 'pitch_keytrack', 100.0),
        'tune': _num(raw, 'tune', 0.0),
        'transpose': _num(raw, 'transpose', 0.0),
        'offset': int(_num(raw, 'offset', 0)),
        'end': int(_num(raw, 'end', 0)) or None,
        'loop_mode': loop_mode,
        'loop_start': int(_num(raw, 'loop_start', 0)),
        'loop_end': int(_num(raw, 'loop_end', 0)),
        'volume': _num(raw, 'volume', 0.0),
        'amplitude': _num(raw, 'amplitude', 100.0),
        'amp_veltrack': _num(raw, 'amp_veltrack', 100.0),
        'pan': _num(raw, 'pan', 0.0),
        'delay': _time(raw, 'ampeg_delay', 0.0),
        'hold': _time(raw, 'ampeg_hold', 0.0),
        'attack': _time(raw, 'ampeg_attack', 0.0),
        'decay': _time(raw, 'ampeg_decay', 0.0),
        'sustain': _num(raw, 'ampeg_sustain', 100.0),
        'release': _time(raw, 'ampeg_release', 0.0),
        'vel2attack': _num(raw, 'ampeg_vel2attack', 0.0),
        'vel2release': _num(raw, 'ampeg_vel2release', 0.0),
        'fil_type': str(g('fil_type', 'lpf_2p')).strip().lower(),
        'cutoff': _num(raw, 'cutoff', 0.0),
        'resonance': _num(raw, 'resonance', 0.0),
        'fil_keytrack': _num(raw, 'fil_keytrack', 0.0),
        'group': int(_num(raw, 'group', 0)) or None,
        'off_group': int(_num(raw, 'off_group', 0)) or None,
        'off_time': _num(raw, 'off_time', 0.006),
        'seq_length': int(_num(raw, 'seq_length', 0)) or None,
        'seq_position': int(_num(raw, 'seq_position', 0)) or None,
        'sw_last': _pitch(g('sw_last'), None),
        'sw_lokey': _pitch(g('sw_lokey'), None),
        'sw_hikey': _pitch(g('sw_hikey'), None),
        'trigger': str(g('trigger', 'attack')).strip().lower(),
        'rt_decay': _num(raw, 'rt_decay', 0.0),
        'reverse': str(g('direction', '')).strip().lower() == 'reverse',
    }


def parse_patch(path):
    """Parse an .sfz into a Patch (cached by path, mtime and size). Raises SfzPyUnavailable if it cannot be read."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError as ex:
        raise SfzPyUnavailable(f'{path} cannot be read: {ex}')
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    got = _PATCH_CACHE.get(key)
    if got is not None:
        return got
    lines = _read_lines(path)
    if not lines:
        raise SfzPyUnavailable(f'{path.name} is empty or unreadable')
    control, glob, master, group = {}, {}, {}, {}
    base = path.parent
    regions = []
    for header, text in _segments(lines):
        ops = _ops(text)
        if not ops:
            continue
        if header == 'control':
            control.update(ops)
            if control.get('default_path'):
                base = path.parent / control['default_path'].strip().replace('\\', '/')
        elif header == 'global':
            glob.update(ops)
            master, group = {}, {}
        elif header == 'master':
            master.update(ops)
            group = {}
        elif header == 'group':
            group = {}
            group.update(ops)
        elif header == 'region':
            raw = dict(glob)
            raw.update(master)
            raw.update(group)
            raw.update(ops)
            regions.append(_region(raw, base))
        # <curve>, <effect>, <midi> and ARIA headers carry no playable region
    patch = Patch(path, regions, control, base)
    if len(_PATCH_CACHE) > 64:
        _PATCH_CACHE.clear()
    _PATCH_CACHE[key] = patch
    return patch


# ------------------------------------------------------------------ samples and filters
def _load_sample(path):
    """(stereo float32 array, file rate, source frame axis), cached."""
    key = str(path)
    got = _SAMPLE_CACHE.get(key)
    if got is not None:
        return got
    import soundfile as sf
    try:
        data, fs = sf.read(str(path), dtype='float32', always_2d=True)
    except Exception as ex:
        raise SfzPyUnavailable(f'sample {Path(path).name} could not be read: {ex}')
    if not len(data):
        raise SfzPyUnavailable(f'sample {Path(path).name} is empty')
    data = np.ascontiguousarray(data)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    elif data.shape[1] > 2:
        data = data[:, :2]
    if len(_SAMPLE_CACHE) >= _CACHE_MAX:
        _SAMPLE_CACHE.pop(next(iter(_SAMPLE_CACHE)))
    got = (data, float(fs), np.arange(len(data), dtype=np.float64))
    _SAMPLE_CACHE[key] = got
    return got


def _biquad(kind, fc, q, sr):
    """RBJ cookbook coefficients: one biquad is a 2-pole filter, two in series a 4-pole one."""
    fc = float(np.clip(fc, 20.0, sr * 0.49))
    w0 = 2.0 * math.pi * fc / sr
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2.0 * max(1e-3, q))
    if kind.startswith(('lpf', 'lp')):
        b = [(1.0 - cw) / 2.0, 1.0 - cw, (1.0 - cw) / 2.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('hpf', 'hp')):
        b = [(1.0 + cw) / 2.0, -(1.0 + cw), (1.0 + cw) / 2.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('bpf', 'bp')):
        b = [alpha, 0.0, -alpha]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('brf', 'br', 'notch')):
        b = [1.0, -2.0 * cw, 1.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    else:
        return None
    a0 = a[0]
    return np.array(b, float) / a0, np.array(a, float) / a0


def _filter_fft(y, b, a, sr):
    """Apply one biquad to each channel in the frequency domain: the same spectral shape as the difference
    equation, with no scipy and no per-sample loop. Padded so the ringing of a note does not wrap to its start."""
    if len(y) < 8:
        return y
    n = 1 << int(np.ceil(np.log2(len(y) + 1024)))
    w = np.fft.rfftfreq(n, 1.0 / sr)
    z = np.exp(-2j * np.pi * w / sr)
    h = (b[0] + b[1] * z + b[2] * z * z) / (1.0 + a[1] * z + a[2] * z * z)
    for c in range(y.shape[1]):
        y[:, c] = np.fft.irfft(np.fft.rfft(y[:, c], n) * h, n)[:len(y)]
    return y


def _apply_filter(y, reg, pitch, sr):
    cutoff = reg['cutoff']
    if not cutoff or cutoff <= 0:
        return y
    fc = cutoff * 2.0 ** ((pitch - 60.0) * reg['fil_keytrack'] / 1200.0)
    q = 0.7071 * 10.0 ** (reg['resonance'] / 20.0)       # resonance in dB: 0 is a Butterworth response
    passes = 1 if reg['fil_type'].endswith('_1p') else 2
    for _ in range(passes):
        ba = _biquad(reg['fil_type'], fc, q, sr)
        if ba is None:
            break
        y = _filter_fft(y, ba[0], ba[1], sr)
    return y


def _highpass(y, hz, sr):
    """A 4-pole Butterworth-shaped high-pass, for a track's optional `dc_hp_hz`."""
    for _ in range(2):
        ba = _biquad('hpf_2p', hz, 0.7071, sr)
        y = _filter_fft(y, ba[0], ba[1], sr)
    return y


def _pan_gains(pan):
    """Equal-power pan: -100 hard left, 0 centre, 100 hard right."""
    th = (float(np.clip(pan, -100.0, 100.0)) + 100.0) / 200.0 * (math.pi / 2.0)
    return math.cos(th) * math.sqrt(2.0), math.sin(th) * math.sqrt(2.0)


def _env_gain(times, delay, hold, attack, decay, sustain):
    """The amp envelope's gain before release at each time (s) from the note's start."""
    d = max(0.0, delay)
    h = max(0.0, hold)
    a = max(1e-6, attack)
    dec = max(0.0, decay)
    sus = float(np.clip(sustain, 0.0, 100.0)) / 100.0
    xp = np.array([0.0, d, d + a, d + a + h, d + a + h + dec, 1e9], float)
    yp = np.array([0.0, 0.0, 1.0, 1.0, sus, sus], float)
    return np.interp(times, xp, yp)


# ------------------------------------------------------------------ one voice
def _render_voice(reg, pitch, vel, on_s, off_s, sr, dyn_level):
    """(audio [n,2] float32, onset seconds) for one region playing one note."""
    data, fs, axis = _load_sample(reg['sample'])
    n_src = len(data)
    start = int(np.clip(reg['offset'], 0, n_src - 1))
    stop = int(np.clip(reg['end'] or n_src, start + 1, n_src))
    sample_s = (stop - start) / fs

    cents = (pitch - reg['pitch_keycenter']) * reg['pitch_keytrack'] + reg['tune'] + 100.0 * reg['transpose']
    step = (fs / float(sr)) * (2.0 ** (cents / 1200.0))

    # one_shot (and every release sample) plays the whole sample and ignores note-off; the rest hold until the
    # note ends, then take their release
    one_shot = reg['loop_mode'] == 'one_shot' or reg['trigger'].startswith('release')
    if one_shot:
        n_hold = max(1, int(round((stop - start) / step)))
        n_rel = 0
    else:
        dur = max(0.02, float(off_s) - float(on_s))
        n_hold = max(1, int(round(dur * sr)))
        rel_s = _seconds(reg['release'], sample_s) + max(0.0, reg['vel2release']) * max(0.0, (127 - vel) / 127.0)
        n_rel = int(round(rel_s * sr)) if rel_s * sr > 8 else 0

    mode = reg['loop_mode']
    looping = mode in ('loop_continuous', 'loop_sustain')
    ls = max(0, reg['loop_start'])
    le = reg['loop_end'] if reg['loop_end'] > 0 else stop - 1
    le = int(min(max(le, ls), n_src - 1))
    looping = looping and le > ls
    span = float(le - ls + 1)

    idx = start + step * np.arange(n_hold, dtype=np.float64)
    if reg['reverse']:
        idx = (stop - 1) - (idx - start)
    if looping:
        over = idx > le
        idx[over] = ls + np.mod(idx[over] - ls, span)
    else:
        np.minimum(idx, stop - 1, out=idx)

    if n_rel:
        if looping:                                   # the loop keeps turning while the release fades it
            rel_pos = ls + np.mod((idx[-1] - ls) + step * np.arange(1, n_rel + 1), span)
        elif reg['reverse']:
            rel_pos = np.maximum(idx[-1] - step * np.arange(1, n_rel + 1), start)
        else:
            rel_pos = np.minimum(idx[-1] + step * np.arange(1, n_rel + 1), stop - 1)
        pos = np.concatenate([idx, rel_pos])
    else:
        pos = idx

    attack = _seconds(reg['attack'], sample_s) + max(0.0, reg['vel2attack']) * max(0.0, (127 - vel) / 127.0)
    gain_pre = _env_gain(np.arange(n_hold, dtype=np.float64) / sr, _seconds(reg['delay'], sample_s),
                         _seconds(reg['hold'], sample_s), attack, _seconds(reg['decay'], sample_s), reg['sustain'])
    if n_rel:
        gain = np.concatenate([gain_pre, np.linspace(gain_pre[-1], 0.0, n_rel)])
    else:
        gain = gain_pre

    y = np.empty((len(pos), 2), np.float32)
    for c in range(2):
        y[:, c] = np.interp(pos, axis, data[:, c])
    y *= gain[:, None].astype(np.float32)

    vg = (max(0.0, float(vel)) / 127.0) ** (2.0 * max(0.0, reg['amp_veltrack']) / 100.0)
    y *= np.float32(vg * (reg['amplitude'] / 100.0) * (10.0 ** (reg['volume'] / 20.0)))

    if reg['cutoff']:
        y = _apply_filter(y, reg, pitch, sr)

    gl, gr = _pan_gains(reg['pan'])
    y[:, 0] *= np.float32(gl)
    y[:, 1] *= np.float32(gr)

    # dynamics: a relative level curve over the note (this engine has no CC crossfade)
    lv0 = _level(dyn_level, on_s)
    if abs(lv0 - 1.0) > 1e-6:
        t_axis = float(on_s) + np.arange(len(y), dtype=np.float64) / sr
        try:
            curve = np.asarray(dyn_level(t_axis), dtype=np.float64)
            if curve.shape != t_axis.shape:
                curve = np.full(len(t_axis), float(np.mean(curve)))
            y *= np.clip(curve / lv0, 0.05, 4.0)[:, None].astype(np.float32)
        except Exception:
            y *= np.float32(1.0 / lv0)
    return y, float(on_s)


def _level(fn, t):
    try:
        return float(np.clip(fn(float(t)), 1e-3, 8.0))
    except Exception:
        return 1.0


def _arch_gain(y, sr, cfg):
    """The phrase-end taper the CC path sends, applied to the end of the voice when the preset asks for it."""
    if not cfg or not cfg.get('enabled', True):
        return y
    db = float(cfg.get('release_db', 0.0) or 0.0)
    s = float(cfg.get('release_s', 0.0) or 0.0)
    k = min(len(y), int(s * sr))
    if db > 0 and k > 1:
        ramp = np.linspace(0.0, 1.0, k, dtype=np.float32)
        y[-k:] *= (10.0 ** (-db * ramp / 20.0))[:, None]
    return y


# ------------------------------------------------------------------ region selection
def _sw_range(patch):
    los, his = [], []
    for r in patch.regions:
        if r['sw_last'] is not None:
            if r['sw_lokey'] is not None:
                los.append(r['sw_lokey'])
            if r['sw_hikey'] is not None:
                his.append(r['sw_hikey'])
    if not his:
        return None
    return (min(los) if los else 0, max(his))


def _candidates(patch, pitch, vel, last_sw):
    out = []
    for r in patch.regions:
        if r['trigger'] != 'attack' or r['sample'] is None:
            continue
        if not (r['lokey'] <= pitch <= r['hikey'] and r['lovel'] <= vel <= r['hivel']):
            continue
        if r['sw_last'] is not None and last_sw != r['sw_last']:
            continue
        out.append(r)
    return out


def _release_candidates(patch, pitch, vel):
    return [r for r in patch.regions
            if r['trigger'] in ('release', 'release_key') and r['sample'] is not None
            and r['lokey'] <= pitch <= r['hikey'] and r['lovel'] <= vel <= r['hivel']]


# ------------------------------------------------------------------ track
def render_track(ev, offs, blk, dyn_level, sr, project=None, tail_s=None, quality=10, polyphony=256):
    """Stereo float32 stem for one track, rendered by this module.

    `ev` are the humanised events (t, p, v 1-127, optional art), `offs` their note-off times, `blk` the resolved
    `sfz` block. Raises SfzPyUnavailable when the library, the patch or a sample is missing, so the caller reports it
    the same way it reports a missing sfizz_render.
    """
    import sfz_libs

    try:
        patch_path = sfz_libs.find_patch(blk['library'], blk['patch'], project)
    except (LookupError, SystemExit) as ex:
        raise SfzPyUnavailable(str(ex))
    patch = parse_patch(patch_path)
    if not patch.playable():
        raise SfzPyUnavailable(f'{Path(patch_path).name} has no playable region: every region lacks a sample=, '
                               f'or names a file this engine could not resolve')
    if not len(ev):
        return np.zeros((0, 2), np.float32)

    sr = int(sr)
    tail = float(blk.get('tail_s', 3.0) if tail_s is None else tail_s)
    t0 = 0.0                                        # the stem starts at the timeline's zero, as the sfizz path's does
    t_end = max(float(o) for o in offs) + tail
    n = max(1, int(np.ceil(max(0.0, t_end - t0) * sr)) + 1)
    out = np.zeros((n, 2), np.float32)
    arch = blk.get('note_dyn')
    if arch is None:
        arch = {'release_db': 2.5, 'release_s': 0.12}

    order = sorted(range(len(ev)), key=lambda i: float(ev[i]['t']))
    last_sw, counters, active = None, {}, []
    onset_fade = float(blk.get('onset_fade_ms', 0.0) or 0.0) / 1000.0
    sw = _sw_range(patch)

    def place(voice):
        i0 = int(round((voice['at'] - t0) * sr))
        y = voice['y']
        if i0 < 0:
            y, i0 = y[-i0:], 0
        seg = y[:max(0, n - i0)]
        if len(seg):
            out[i0:i0 + len(seg)] += seg

    def flush(upto):
        keep = []
        for v in active:
            if v['end'] <= upto:
                place(v)
            else:
                keep.append(v)
        active[:] = keep

    for i in order:
        e = ev[i]
        p, vel, on = int(e['p']), int(np.clip(round(float(e['v'])), 1, 127)), float(e['t'])
        off = max(float(offs[i]), on + 0.02)
        flush(on)
        if sw and sw[0] <= p <= sw[1]:
            last_sw = p
        cands = _candidates(patch, p, vel, last_sw)
        by_seq = {}
        for r in cands:
            by_seq.setdefault(r['seq_length'], []).append(r)
        chosen = []
        for seq_len, rs in by_seq.items():
            if seq_len:
                c = counters.get(seq_len, 0)
                hit = [r for r in rs if r['seq_position'] == (c % seq_len) + 1]
                counters[seq_len] = c + 1
                chosen += hit or rs[:1]
            else:
                chosen += rs
        for r in chosen:
            y, at = _render_voice(r, p, vel, on, off, sr, dyn_level)
            y = _arch_gain(y, sr, arch)
            if onset_fade > 0:                         # a recorded sample that starts at full level reads as a click in a dense part
                k = min(len(y), max(2, int(onset_fade * sr)))
                y = y.copy()
                y[:k] *= np.linspace(0.0, 1.0, k, dtype=np.float32)[:, None]
            if r['group']:                             # this group chokes every sounding off_group of the same number
                for v in list(active):
                    if v['reg']['off_group'] == r['group'] and v['end'] > on:
                        cut = int(max(0, (on - v['at']) * sr))
                        if cut < len(v['y']):
                            k = min(len(v['y']) - cut, max(2, int(0.006 * sr)))
                            v['y'] = v['y'][:cut + k].copy()
                            v['y'][cut:] *= np.linspace(1.0, 0.0, k, dtype=np.float32)[:, None]
                            v['end'] = on
                            place(v)
                        active.remove(v)
            active.append({'y': y, 'at': at, 'reg': r, 'end': off + tail})
        # release-trigger regions play from the note-off, with the note-on's velocity
        for r in _release_candidates(patch, p, vel):
            ring = _release_ring(r)
            y, at = _render_voice(r, p, vel, off, off + ring, sr, lambda t: 1.0)
            if r['rt_decay']:
                y *= np.float32(10.0 ** (-r['rt_decay'] * (off - on) / 20.0))
            active.append({'y': y, 'at': at, 'reg': r, 'end': off + ring + 1.0})
    flush(1e18)

    hp = float(blk.get('dc_hp_hz', 0.0) or 0.0)
    if hp > 0:
        out = _highpass(out, hp, sr).astype(np.float32)
    entry = sfz_libs.registry().get(blk['library'], {})
    trim = float(blk.get('trim_db', entry.get('trim_db', 0.0)))
    return (out * 10 ** (trim / 20.0)).astype(np.float32)


def _release_ring(reg):
    """Seconds a release region rings for, from its own envelope."""
    rel = reg['release']
    return (rel[1] * 0.5 if isinstance(rel, tuple) else max(0.25, float(rel))) + 0.05


def selftest(sfz_path, sr=44100):
    """(ok, detail): parse a patch and render one note. Used by the tests and by `sfz_render --probe`."""
    try:
        patch = parse_patch(sfz_path)
        playable = patch.playable()
        if not playable:
            return False, 'no playable region'
        r = playable[0]
        y, _ = _render_voice(r, r['pitch_keycenter'], 100, 0.0, 0.2, sr, lambda t: 1.0)
    except SfzPyUnavailable as ex:
        return False, str(ex)
    peak = float(np.abs(y).max()) if y.size else 0.0
    return (peak > 1e-6), f'peak {peak:.4f} over {len(y)} samples, {len(patch.regions)} regions'


if __name__ == '__main__':
    import sys
    print(info())
    print(selftest(sys.argv[1]) if len(sys.argv) > 1 else 'usage: sfz_py.py <patch.sfz>')

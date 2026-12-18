"""A recorded file as a part: `instrument: "audio:<preset>"`.

A user may bring a part the engine does not play (a dry vocal, a guitar take, a field recording). The file is a
sound, so it is declared in a preset, never in the score: `presets/instruments/<preset>.json` holds

    "audio": {"file": "stems/custom/<name>.wav",      # relative to the project (or absolute)
              "source": "who recorded it",  "licence": "under what terms it may be used"}

and the score's track only says when it plays: every note is one clip, `t`/`d` in beats as for any part, with
`kw.offset_s` (where in the file the clip starts, default 0) and `v` (a gain 0..1, or a MIDI velocity). A clip may
fade: `kw.fade_in` / `kw.fade_out` in beats (each at most half the clip) with `kw.fade_shape` (linear, exp, log, s;
see automation.py), and an ordered list of offline edits, `kw.layers` (gain envelope, reverse, normalise, varispeed,
polarity; clip_layers.py), applied before the fades. Pitch is ignored: a recording is not transposed. The file is read as it is (resampled to the render rate when it differs,
mono duplicated to both channels); nothing is added to it here, because its treatment is the mix's (`fx`, `inst_eq`,
placement), exactly as for a rendered stem.
"""
import os

import numpy as np

import automation
import clip_layers
import presets

LIMIT_S = 1200.0            # a clip longer than 20 minutes is refused rather than allocated


def problems(p):
    """Problems with an instrument preset's `audio` block (empty = good)."""
    a = (p or {}).get('audio')
    if a is None:
        return []
    if not isinstance(a, dict) or not str(a.get('file') or '').strip():
        return ['audio needs {"file": "<path>", "source": ..., "licence": ...}']
    out = []
    if not str(a.get('source') or '').strip() or not str(a.get('licence') or '').strip():
        out.append('audio: a recorded file states its "source" and "licence"')
    if not os.path.exists(resolve(p)):
        out.append(f'audio: {a["file"]} does not exist')
    return out


def resolve(p):
    """The file of an `audio` block: absolute, else relative to the project that holds the preset."""
    f = str(p['audio']['file'])
    if os.path.isabs(f):
        return f
    src = p.get('_source') or ''
    # <project>/presets/instruments/<name>.json -> <project>
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(src)))) if src else os.getcwd()
    return os.path.join(root, f)


_CACHE = {}


def load(path, sr):
    """(frames, 2) float32 at `sr`. Supports WAV/FLAC/OGG/AIFF via soundfile and MP3/M4A/AAC/etc. via ffmpeg/librosa."""
    key = (os.path.abspath(path), os.path.getmtime(path), sr)
    if key in _CACHE:
        return _CACHE[key]
    import soundfile as sf
    try:
        x, fs = sf.read(path, dtype='float32', always_2d=True)
    except Exception:
        import shutil
        import subprocess
        import tempfile
        ff = shutil.which('ffmpeg')
        if ff:
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tf:
                tmp_wav = tf.name
            try:
                subprocess.run([ff, '-y', '-i', path, '-ar', str(int(sr)), '-ac', '2', '-f', 'wav', tmp_wav],
                               check=True, capture_output=True)
                x, fs = sf.read(tmp_wav, dtype='float32', always_2d=True)
            finally:
                if os.path.exists(tmp_wav):
                    os.remove(tmp_wav)
        else:
            import librosa
            y, fs = librosa.load(path, sr=int(sr), mono=False)
            x = y.T.astype(np.float32) if y.ndim == 2 else np.repeat(y[:, None], 2, axis=1).astype(np.float32)
    if len(x) / fs > LIMIT_S:
        raise ValueError(f'{path}: {len(x) / fs:.0f} s is longer than {LIMIT_S:.0f} s')
    x = x[:, :2] if x.shape[1] >= 2 else np.repeat(x, 2, axis=1)
    if fs != sr:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(fs), int(sr))
        x = resample_poly(x, sr // g, int(fs) // g, axis=0).astype(np.float32)
    _CACHE.clear()
    _CACHE[key] = x
    return x


def render(tr, tm, sr):
    """The stem of an `audio:` track: each note places the file (from kw.offset_s) for the note's length."""
    raw = str(tr.get('instrument', ''))
    p = presets.find_instrument(raw)
    if not p or not isinstance(p.get('audio'), dict):
        raise ValueError(f'track "{tr.get("name", raw)}": {raw} needs a preset with an "audio" block '
                         f'(presets/instruments/{raw.split(":", 1)[1]}.json)')
    bad = problems(p)
    if bad:
        raise ValueError(f'track "{tr.get("name", raw)}": ' + '; '.join(bad))
    x = load(resolve(p), sr)
    out = np.zeros((int(tm.sec(tm.total_beats) * sr) + sr, 2), np.float32)
    for n in tr.get('notes', []):
        t0, t1 = float(tm.sec(n['t'])), float(tm.sec(n['t'] + n.get('d', 1.0)))
        kw = n.get('kw') or {}
        off = int(max(0.0, float(kw.get('offset_s', 0.0))) * sr)
        frames = max(0, int((t1 - t0) * sr))
        if kw.get('warp'):                       # warp markers: the file stretched to land on them, pitch kept (warp.py)
            import json as _json
            import warp
            w, t_clip = kw['warp'], float(n['t'])
            seg = clip_layers.render(x, off, frames, kw.get('layers') or [], key=(resolve(p), os.path.getmtime(resolve(p)), sr),
                                     read=(_json.dumps([w, t_clip, [round(float(tm.sec(t_clip + i * float(n.get('d', 1.0)) / 16.0)), 6)
                                                             for i in range(17)]], sort_keys=True),
                                           lambda: warp.render(x, off, frames, w, t_clip, tm, sr)))
        elif kw.get('layers'):
            seg = clip_layers.render(x, off, frames, kw['layers'], key=(resolve(p), os.path.getmtime(resolve(p)), sr))
        else:
            seg = x[off:off + frames]
        v = float(n.get('v', 1.0))
        g = v / 127.0 if v > 1.0 else v
        i0 = int(t0 * sr)
        if i0 >= len(out):
            continue
        seg = seg[:len(out) - i0]
        if kw.get('fade_in') or kw.get('fade_out'):
            b0, b1 = float(n['t']), float(n['t']) + float(n.get('d', 1.0))
            fi = float(tm.sec(b0 + float(kw.get('fade_in') or 0.0))) - t0
            fo = t1 - float(tm.sec(b1 - float(kw.get('fade_out') or 0.0)))
            env = automation.clip_envelope(max(0, int((t1 - t0) * sr)), sr, fi, fo, str(kw.get('fade_shape') or 'linear'))
            seg = seg * env[:len(seg), None] if len(env) >= len(seg) else seg
        out[i0:i0 + len(seg)] += seg * g
    return out

"""trailer_kit.py - 4-layer (sub, body, transient, tail) trailer SFX renderer and weight evaluator.

Assembles braams, risers, whooshes, and big hits from CC0 / CC-BY recorded layers fetched via
`scripts/trailer_fetch.py` (or explicit project files), time-aligned to `impact_s`.
"""
import os
import sys

import numpy as np
import soundfile as sf
from scipy import signal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.dirname(_HERE)
_ROOT = os.path.dirname(_SCRIPTS)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import schema_check  # noqa: E402

SCHEMA_PATH = os.path.join(_ROOT, 'references', 'schemas', 'trailer_kit.schema.json')
ROLES = ('sub', 'body', 'transient', 'tail')


def problems(trailer_cfg):
    """Validate a `trailer` block against trailer_kit.schema.json."""
    if not isinstance(trailer_cfg, dict):
        return ['trailer must be an object']
    return [f'{p}: {m}' if isinstance(item, tuple) else str(item)
            for item in schema_check.validate(trailer_cfg, SCHEMA_PATH)
            for p, m in ([item] if isinstance(item, tuple) else [('', item)])]


def _resolve_layer_file(layer, project_dirs=()):
    f = layer.get('file')
    if f and os.path.isfile(f):
        return f
    for pdir in project_dirs:
        if f:
            cand = os.path.join(pdir, f)
            if os.path.isfile(cand):
                return cand
            cand2 = os.path.join(pdir, 'sounds', 'sfx', 'trailer', os.path.basename(f))
            if os.path.isfile(cand2):
                return cand2
        sid = layer.get('source_id')
        if sid:
            for base in (os.path.join(pdir, 'sounds', 'sfx', 'trailer'), os.path.join(_ROOT, 'libs', 'sfx', 'trailer')):
                cand = os.path.join(base, f'{sid}.wav')
                if os.path.isfile(cand):
                    return cand
    sid = layer.get('source_id')
    if sid:
        cand = os.path.join(_ROOT, 'libs', 'sfx', 'trailer', f'{sid}.wav')
        if os.path.isfile(cand):
            return cand
    return None


def _load_mono(path, sr):
    y, file_sr = sf.read(path, dtype='float32', always_2d=True)
    m = y.mean(axis=1).astype(np.float64)
    if int(file_sr) != int(sr):
        m = signal.resample_poly(m, int(sr), int(file_sr))
    return m


def _shape_layer(x, sr, layer):
    if layer.get('reverse'):
        x = x[::-1].copy()
    st = float(layer.get('pitch_semitones', 0.0) or 0.0)
    if abs(st) > 1e-4 and len(x) > 8:
        rate = 2.0 ** (st / 12.0)
        n_new = max(8, int(round(len(x) / rate)))
        x = np.interp(np.linspace(0, len(x) - 1, n_new), np.arange(len(x)), x)
    hp = float(layer.get('hp_hz', 0.0) or 0.0)
    if hp > 10.0 and len(x) > 16:
        sos = signal.butter(2, min(hp, sr * 0.45), btype='high', fs=sr, output='sos')
        x = signal.sosfilt(sos, x)
    lp = float(layer.get('lp_hz', 0.0) or 0.0)
    if lp > 20.0 and len(x) > 16:
        sos = signal.butter(2, min(lp, sr * 0.45), btype='low', fs=sr, output='sos')
        x = signal.sosfilt(sos, x)
    att_n = int(round(float(layer.get('attack_ms', 2.0) or 0.0) * sr / 1000.0))
    if att_n > 1 and att_n < len(x):
        x[:att_n] *= np.linspace(0.0, 1.0, att_n)
    dec_s = float(layer.get('decay_s', 0.0) or 0.0)
    if dec_s > 0.0 and len(x) > 16:
        t = np.arange(len(x), dtype=np.float64) / sr
        x *= np.exp(-3.0 * t / max(dec_s, 0.05))
    gain = 10.0 ** (float(layer.get('gain_db', 0.0) or 0.0) / 20.0)
    return x * gain


def render_trailer(trailer_cfg, seconds=None, sr=44100, project_dirs=()):
    """Render a 4-layer trailer sound (`sub`, `body`, `transient`, `tail`) as a mono float64 array."""
    probs = problems(trailer_cfg)
    if probs:
        raise ValueError('; '.join(probs))
    dur = float(seconds if seconds is not None else trailer_cfg.get('seconds', 3.0))
    n = max(1, int(round(dur * sr)))
    impact_s = float(trailer_cfg.get('impact_s', 0.05))
    out = np.zeros(n, dtype=np.float64)
    layers = trailer_cfg.get('layers') or {}
    loaded = 0
    for role in ROLES:
        ly = layers.get(role)
        if not ly:
            continue
        path = _resolve_layer_file(ly, project_dirs=project_dirs)
        if not path:
            raise FileNotFoundError(
                f'trailer layer "{role}" source not found ({ly.get("source_id") or ly.get("file")}); '
                f'run: python scripts/trailer_fetch.py --category {trailer_cfg.get("category", "all")}'
            )
        y = _shape_layer(_load_mono(path, sr), sr, ly)
        offset_s = impact_s + float(ly.get('offset_ms', 0.0) or 0.0) / 1000.0
        i0 = int(round(offset_s * sr))
        if i0 < 0:
            y = y[-i0:]
            i0 = 0
        take = min(len(y), max(0, n - i0))
        if take > 0:
            out[i0:i0 + take] += y[:take]
            loaded += 1
    if loaded == 0:
        raise ValueError('trailer kit preset has no layers configured')
    return out


def measure_trailer_weight(audio, sr=44100):
    """Measure transient crest (dB) and low-end 20-120 Hz energy ratio for `sfx.trailer_weight`."""
    x = np.asarray(audio, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if len(x) < 64:
        return {'crest_db': 0.0, 'low_ratio': 0.0, 'peak': 0.0}
    rms = float(np.sqrt(np.mean(x * x)))
    peak = float(np.max(np.abs(x)))
    crest_db = float(20.0 * np.log10((peak + 1e-12) / (rms + 1e-12)))
    sos_lo = signal.butter(2, [20.0, min(120.0, sr * 0.45)], btype='band', fs=sr, output='sos')
    lo = signal.sosfilt(sos_lo, x)
    lo_e = float(np.mean(lo * lo))
    tot_e = float(np.mean(x * x)) + 1e-18
    return {'crest_db': crest_db, 'low_ratio': lo_e / tot_e, 'peak': peak}

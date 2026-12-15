"""techniques.py - the short playing techniques of a modelled note, read from data.

The numbers live in references/data/presets/techniques/techniques.json, each with its reason; nothing here names an
amount. A technique is one of five models:

    stroke  the note is cut to a short stroke (a fraction of the written length, or a stroke length in seconds), with
            its own attack and a release that decays with `release_t60_s` (staccato, spiccato)
    am      bow reversals: a level dip at `rate_hz`, the rate drawn once per note (tremolo)
    tilt    the bow-bridge distance: the partials above `corner_harmonic` of the note's own fundamental are lifted or cut
            by `gain_db`, and the fundamental moved by `fundamental_db` (flautando, sul_pont). Relative to f0, so a low
            and a high note change alike; never a fixed high-pass that removes the note.
    accent  `accent_db` over the first `accent_s`, back to the note's level (marcato)
    pluck   not a post-effect: the exciter is swapped before the note is rendered (`pluck_voices`), so a pizzicato is a
            plucked string and not a bowed tone that fades
"""
import json
import os

import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'references', 'data', 'presets',
                    'techniques', 'techniques.json')
LONG = ('legato', 'tenuto', 'sostenuto', 'detached')
MODELS = ('stroke', 'am', 'tilt', 'accent', 'pluck')
_CACHE = {}


def table():
    if 'doc' not in _CACHE:
        with open(DATA, encoding='utf-8') as fh:
            doc = json.load(fh)
        for name, t in doc['techniques'].items():
            if t.get('model') not in MODELS:
                raise ValueError(f'techniques.json: "{name}" has model {t.get("model")!r}; known: {", ".join(MODELS)}')
        _CACHE['doc'] = doc
    return _CACHE['doc']


def spec(articulation):
    """The technique's entry, or None for no technique (a long articulation, an unknown name, nothing)."""
    a = str(articulation or '').lower().strip()
    if not a or a in LONG:
        return None
    return table()['techniques'].get(a)


def _pick(rng, v):
    """A [lo, hi] pair is a range drawn once per note; a number is itself."""
    if isinstance(v, (list, tuple)):
        return float(rng.uniform(float(v[0]), float(v[1])))
    return float(v)


def _shape(y, g):
    return y * (g[:, None] if y.ndim == 2 else g)


def _stroke(y, t, sr, rng):
    n = len(y)
    if 'stroke_s' in t:
        keep = int(_pick(rng, t['stroke_s']) * sr)
    else:
        keep = int(n * _pick(rng, t['keep_frac']))
    keep = int(np.clip(keep, 1, n))
    g = np.ones(n)
    a = min(keep, max(1, int(float(t.get('attack_ms', 0.0)) * sr / 1000.0)))
    g[:a] = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, a))
    t60 = float(t.get('release_t60_s', 0.1))
    g[keep:] = 10.0 ** (-3.0 * (np.arange(n - keep) / sr) / t60)   # -60 dB at t60
    if t.get('accent_db'):
        k = min(n, max(1, int(float(t.get('accent_s', 0.03)) * sr)))
        g[:k] *= 10.0 ** (float(t['accent_db']) / 20.0 * np.linspace(1.0, 0.0, k))
    return _shape(y, g)


def _am(y, t, sr, rng):
    n = len(y)
    rate = _pick(rng, t['rate_hz'])
    depth = float(t['depth'])
    ph = rng.uniform(0.0, 2.0 * np.pi)
    g = 1.0 - depth * (0.5 - 0.5 * np.cos(2.0 * np.pi * rate * np.arange(n) / sr + ph))
    return _shape(y, g)


def _tilt(y, t, sr, f0):
    from scipy.signal import butter, sosfilt
    f0 = float(f0 or 220.0)
    corner = min(f0 * float(t['corner_harmonic']), sr * 0.45)
    hi = sosfilt(butter(2, corner, btype='high', fs=sr, output='sos'), y, axis=0)
    out = y + (10.0 ** (float(t['gain_db']) / 20.0) - 1.0) * hi
    fd = float(t.get('fundamental_db', 0.0))
    if fd:
        band = [max(20.0, f0 / 1.25), min(f0 * 1.25, sr * 0.45)]
        fund = sosfilt(butter(2, band, btype='band', fs=sr, output='sos'), y, axis=0)
        out = out + (10.0 ** (fd / 20.0) - 1.0) * fund
    return out


def _accent(y, t, sr):
    n = len(y)
    k = min(n, max(1, int(float(t['accent_s']) * sr)))
    g = np.ones(n)
    g[:k] = 10.0 ** (float(t['accent_db']) / 20.0 * np.linspace(1.0, 0.0, k))
    return _shape(y, g)


def apply(y, articulation, sr, rng, f0=None):
    """One note's audio (mono or (n, 2)) after its technique. A pluck is done at the exciter, so it returns y unchanged.

    "a+b" (two groups of an articulation map, articulation_map.py) applies each technique in turn."""
    if '+' in str(articulation or ''):
        for one in str(articulation).split('+'):
            y = apply(y, one, sr, rng, f0=f0)
        return np.asarray(y, dtype=float)
    t = spec(articulation)
    y = np.asarray(y, dtype=float)
    if t is None or len(y) < 16:
        return y
    m = t['model']
    if m == 'stroke':
        return _stroke(y, t, sr, rng)
    if m == 'am':
        return _am(y, t, sr, rng)
    if m == 'tilt':
        return _tilt(y, t, sr, f0)
    if m == 'accent':
        return _accent(y, t, sr)
    return y


def plucks(articulation):
    if '+' in str(articulation or ''):
        return next((t for t in (plucks(a) for a in str(articulation).split('+')) if t), None)
    t = spec(articulation)
    return t if t and t['model'] == 'pluck' else None


def pluck_voices(voices, t):
    """The preset's voices played with a finger: a sustained exciter becomes an impulse of contact time `tau`, the voice
    rings as a single event, its string mode banks take the pluck's decay, and a continuous noise voice (bow hair, breath)
    is dropped because there is no bow to make it. A voice that is already struck or plucked is left as it is."""
    out = []
    for v in voices:
        ex = v.get('excite') or {}
        cont = (v.get('events') or {}).get('kind') == 'continuous'
        if ex.get('kind') in ('noise', 'burst') and cont and t.get('drop_continuous_noise', True):
            continue
        if ex.get('kind') not in ('periodic', 'friction'):     # a blown reed has no string to pluck
            out.append(v)
            continue
        nv = dict(v, excite={'kind': 'impact', 'tau': float(t['tau'])}, events={'kind': 'single'})
        nv.pop('vibrato', None)
        chain = []
        for rs in (v.get('resonators') or ([v['resonator']] if v.get('resonator') else [])):
            rs = dict(rs)
            if rs.get('kind') == 'modal' and rs.get('f1', 'note') == 'note':
                rs['t60'] = float(t['t60_s'])
                rs['t60_at_hz'] = float(t['t60_at_hz'])
            chain.append(rs)
        if chain:
            nv['resonators'] = chain
            nv.pop('resonator', None)
        out.append(nv)
    return out

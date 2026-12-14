# SPDX-License-Identifier: AGPL-3.0-or-later
"""The voice in the mix: its placement defaults, and the music ducked under it (mix_engine/bus.mix_stems calls `duck`).

Every `voice:` track whose voice preset has `duck.enabled` is a voice the music makes room for. The music is every
other stem that plays, except a track with `"duck_under_voice": false` (a sound effect that must hit at full level)
and the other voices. One gain curve is worked out from the voices against the sum of the music (voice_engine/duck.py)
and applied to each music stem, so the balance inside the music does not move. A score with `"voice_duck": false`
turns it off; a track's `voice_duck` object changes the preset's numbers for that voice.
"""
import numpy as np

import presets

from . import duck as duckmod
from . import preset as voice_preset


def is_voice(tr):
    return str((tr or {}).get('instrument', '')).lower().startswith('voice:')


def spec_defaults(tr):
    """The placement defaults of a voice track: unity gain (its render already sits at the preset's target), centred,
    the preset's own send. A score's own mix settings still win (placement applies them after)."""
    try:
        vp = voice_preset.for_track(tr, presets.find_instrument(str(tr.get('instrument', ''))) or {})
    except Exception:
        return dict(gain_db=0.0, pan=0.0)
    m = vp.get('mix') or {}
    out = dict(gain_db=0.0, pan=float(m.get('pan', 0.0)), reverb=float(m.get('reverb', 0.0)))
    return out


def duck(score, processed, sr, state=None):
    """Duck the music stems in `processed` under the voices, in place. Returns a summary per voice (or None)."""
    if not isinstance(score, dict) or score.get('voice_duck') is False:
        return None
    tracks = {str(t.get('name') or f'track{i}'): t for i, t in enumerate(score.get('tracks') or []) if isinstance(t, dict)}
    voices, params = [], None
    for name, tr in tracks.items():
        if not is_voice(tr) or tr.get('mute') is True or name not in processed:
            continue
        try:
            vp = voice_preset.for_track(tr, presets.find_instrument(str(tr.get('instrument', ''))) or {})
        except Exception:
            continue
        d = dict(vp.get('duck') or {})
        d.update(tr.get('voice_duck') or {})
        if d.get('enabled'):
            voices.append(name)
            params = params or d                       # the first voice's numbers lead (one bed, one curve)
    if not voices:
        return None
    music = [n for n in processed if n not in voices and not is_voice(tracks.get(n))
             and (tracks.get(n) or {}).get('duck_under_voice', True) is not False]
    if not music:
        return None
    n = max(len(processed[k]) for k in voices + music)
    v = np.zeros((n, 2), np.float32)
    for k in voices:
        x = processed[k]
        v[:len(x)] += x[:, :2] if x.ndim == 2 else x[:, None]
    m = np.zeros((n, 2), np.float32)
    for k in music:
        x = processed[k]
        m[:len(x)] += x[:, :2] if x.ndim == 2 else x[:, None]
    p = {k: v_ for k, v_ in params.items() if k not in ('enabled', 'source')}
    curve, info = duckmod.gain_db(v, m, sr, p)
    if info['max_db'] >= -0.01:
        info.update(voices=voices, music=music)
        if state is not None:
            state['voice_duck'] = info
        return info
    for k in music:
        x = processed[k]
        c = curve[:len(x)]
        processed[k] = _apply_curve(x, c, sr, p)
    info.update(voices=voices, music=music, **preview_curve(curve, sr))
    if state is not None:
        state['voice_duck'] = info
    return info


PREVIEW_HZ = 50


def preview_curve(curve_db, sr, hz=PREVIEW_HZ):
    """The curve for the mixer's live preview (wasm_preview ABI 8): linear gains at `hz`, the broadband part only."""
    step = max(1, int(round(sr / float(hz))))
    g = 10.0 ** (np.asarray(curve_db[::step], dtype=np.float64) / 20.0)
    return dict(hz=float(sr) / step, gain=[round(float(v), 4) for v in g])


def write_preview(state, out_dir):
    """out/voice_duck.json beside the master, for the mixer's preview; removed when this render ducked nothing."""
    import json
    import os
    path = os.path.join(out_dir, 'voice_duck.json')
    info = (state or {}).get('voice_duck') or {}
    if not info.get('gain'):
        if os.path.exists(path):
            os.remove(path)
        return None
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(dict(hz=info['hz'], gain=info['gain'], music=info.get('music') or [], voices=info.get('voices') or [],
                       max_db=info.get('max_db')), fh)
    return path


def _apply_curve(x, curve_db, sr, p):
    from scipy import signal
    g = (10.0 ** (curve_db / 20.0)).astype(np.float32)
    extra = float(p.get('band_extra_db', duckmod.DEFAULTS['band_extra_db']) or 0.0)
    x2 = x if x.ndim == 2 else x[:, None]
    if extra > 0:
        lo, hi = (float(b) for b in p.get('band_hz', duckmod.DEFAULTS['band_hz']))
        sos = signal.butter(2, [lo, min(hi, sr * 0.45)], btype='band', fs=sr, output='sos')
        mid = signal.sosfiltfilt(sos, x2, axis=0).astype(np.float32)
        depth = np.clip(-curve_db / max(float(p.get('max_depth_db', 15.0)), 1e-6), 0.0, 1.0)
        g_mid = (10.0 ** (-extra * depth / 20.0)).astype(np.float32)
        y = x2 * g[:, None] + mid * (g * (g_mid - 1.0))[:, None]
    else:
        y = x2 * g[:, None]
    y = y.astype(np.float32)
    return y if x.ndim == 2 else y[:, 0]

# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stem of a `voice:<instrument preset>` track.

1. the clips, exactly as a recorded part plays them (audio_clip.render: offsets, gain, fades, clip layers)
2. the voice preset's chain (fx_engine.apply: built-in effects and the plugin:voice_* processors)
3. the stem brought to the preset's loudness target, over its speech or integrated, under its true-peak ceiling

The instrument preset's `audio` block is the same as a recorded part's, plus `release`: whether the person whose voice
it is agreed to this use ("own voice", "signed release", "synthetic voice: <service and its terms>", ...). It is not
checked here; the output licence step lists a voice with no release (output_license.py).
"""
import numpy as np

import audio_clip
import presets

from . import ops
from . import preset as voice_preset

LAST = {}            # track name -> what the render did (gain to target, the preset), for the report and the gate


def render(tr, tm, sr):
    raw = str(tr.get('instrument', ''))
    inst = presets.find_instrument(raw) or {}
    vp = voice_preset.for_track(tr, inst)
    dry = audio_clip.render(dict(tr, instrument='audio:' + raw.split(':', 1)[1]), tm, sr)
    y = process(dry, sr, vp, seed=int(tr.get('seed', 0) or 0), name=str(tr.get('name') or raw))
    return y


def process(x, sr, vp, seed=0, name=None):
    """`x` through a resolved voice preset: chain, then level. Returns (n, 2) float32."""
    import fx_engine
    y = fx_engine.apply(x, sr, vp.get('chain') or [], seed=seed)
    t = vp.get('target') or {}
    gain = 0.0
    if t.get('lufs') is not None and float(np.max(np.abs(y))) > 0:
        y, gain = ops.level(y, sr, float(t['lufs']), float(t.get('true_peak_db', -1.0)) - 0.2, str(t.get('gate', 'speech')))
    if name:
        LAST[name] = dict(gain_db=gain, preset=vp.get('name'))
    return np.ascontiguousarray(y, dtype=np.float32)

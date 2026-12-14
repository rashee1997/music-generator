# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voice de-reverb: late reverberation removed by spectral subtraction.

The processing is scripts/voice_engine/ops.py (de_reverb); this file only hands the parameters over, so the render, the
voice presets and this plugin run the same code (docs/PLUGINS.md, references/instruments-and-vocals/voice-tracks.md).
"""
import os
import sys


def _engine():
    host = sys.modules.get('plugin_host')
    d = host.HERE if host else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts')
    if d not in sys.path:
        sys.path.insert(0, d)


def process(x, sr, params):
    _engine()
    from voice_engine import ops
    return ops.de_reverb(x, sr, t60_s=float(params['t60_s']), floor_db=float(params['floor_db']))

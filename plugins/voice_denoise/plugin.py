# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voice noise reduction: spectral subtraction with the noise read from the quietest frames.

The processing is scripts/voice_engine/ops.py (denoise); this file only hands the parameters over, so the render, the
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
    return ops.denoise(x, sr, reduction_db=float(params['reduction_db']), sensitivity=float(params['sensitivity']), smooth=float(params['smooth']))

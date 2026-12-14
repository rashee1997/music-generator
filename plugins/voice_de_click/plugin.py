# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voice mouth de-click.

The processing is scripts/voice_engine/ops.py (de_click); this file only hands the parameters over, so the render, the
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
    return ops.de_click(x, sr, margin_db=float(params['margin_db']), smooth_hz=float(params['smooth_hz']))

# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voice EQ: high-pass, low-pass, boom cut, presence and air (RBJ Audio EQ Cookbook biquads).

The processing is scripts/voice_engine/ops.py (eq); this file only hands the parameters over, so the render, the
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
    return ops.eq(x, sr, hpf_hz=float(params['hpf_hz']), lpf_hz=float(params['lpf_hz']), mud_hz=float(params['mud_hz']), mud_db=float(params['mud_db']), presence_hz=float(params['presence_hz']), presence_db=float(params['presence_db']), air_db=float(params['air_db']))

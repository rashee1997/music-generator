# SPDX-License-Identifier: AGPL-3.0-or-later
"""Voice check (docs/PLUGINS.md): scripts/voice_engine/measure.py on one file, against a voice preset's limits.

The same measurements are the quality gate's voice.* rows; this plugin is a check of one take, not the gate.
"""
import os
import sys


def _engine():
    host = sys.modules.get('plugin_host')
    d = host.HERE if host else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts')
    if d not in sys.path:
        sys.path.insert(0, d)


def analyze(x, sr, params):
    _engine()
    from voice_engine import measure
    from voice_engine import preset as voice_preset
    p = voice_preset.get(params['preset'])
    words = int(params.get('words') or 0) or None
    rep = measure.report(x, sr, limits=p.get('checks') or {}, target=p.get('target'), words=words)
    return dict(rep['values'], preset=params['preset'], checks=rep['checks'], passed=rep['passed'], in_words=rep['words_out'])

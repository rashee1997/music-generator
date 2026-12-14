# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Loudness and true peak (docs/PLUGINS.md): the engine's own meters, so the numbers agree with the gate.

loudness.Blocks gives the integrated loudness, the loudness range and the short-term series; dsp.true_peak_db gives the
4x and 8x true peak (what mix_engine.meters reports); mix_engine/standards.py gives a delivery standard's targets. The
two mix_engine files are read on their own, so the report needs none of the mix engine's own packages. The master default is
references/data/master_targets.json with the gate's tolerances (quality_gate.audio_checks: 2.5 LU, and 0.3 dB over the
ceiling before a true peak fails).
"""
import importlib.util
import json
import os
import sys

import numpy as np

GATE_LU_TOL = 2.5
GATE_TP_GRACE = 0.3


def _engine():
    host = sys.modules.get('plugin_host')
    d = host.HERE if host else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts')
    if d not in sys.path:
        sys.path.insert(0, d)
    return d


def _load(rel, name):
    """A module of the engine read from its file alone (a mix_engine file without the package's imports)."""
    key = f'mgp_engine_{name}'
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, os.path.join(_engine(), rel))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[key] = mod
    return sys.modules[key]


def target(name):
    """{name, document, lufs, true_peak, lufs_tol, tp_tol, policy}"""
    scripts = _engine()
    if name == 'master_default':
        with open(os.path.join(scripts, '..', 'references', 'data', 'master_targets.json'), encoding='utf-8') as fh:
            d = json.load(fh)['default']
        return dict(name=name, document='master default (master_targets.json)', lufs=float(d['lufs']),
                    true_peak=float(d['true_peak']), lufs_tol=GATE_LU_TOL, tp_tol=GATE_TP_GRACE, policy=False)
    s = _load(os.path.join('mix_engine', 'standards.py'), 'standards').get(name)
    return dict(name=name, document=s['document'], lufs=s['lufs'], true_peak=s['true_peak'], lufs_tol=s['lufs_tol'],
                tp_tol=s['tp_tol'], policy=s['kind'] == 'policy')


def _peak_time(x, sr):
    from scipy.signal import resample_poly
    best, at = 0.0, 0.0
    for c in range(x.shape[1]):
        up = resample_poly(x[:, c], 4, 1)
        i = int(np.argmax(np.abs(up))) if len(up) else 0
        if len(up) and abs(up[i]) > best:
            best, at = float(abs(up[i])), i / (4.0 * sr)
    return round(at, 2)


def measure(x, sr):
    _engine()
    import dsp
    import loudness
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    blocks = loudness.Blocks(x, sr)
    st = blocks.short_term(0.5)
    k = int(np.argmax(st)) if len(st) else 0
    tp4, tp8 = dsp.true_peak_db(x, sr, 4), dsp.true_peak_db(x, sr, 8)
    tp = dict(true_peak=max(tp4, tp8), true_peak_4x=tp4, true_peak_8x=tp8)
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    lufs = float(blocks.integrated())
    return dict(integrated_lufs=round(lufs, 2), lra_lu=round(float(blocks.lra()), 2),
                short_term_max_lufs=round(float(st[k]), 2) if len(st) else None, short_term_max_at_s=round(0.5 * k + 1.5, 2),
                true_peak_dbtp=round(float(tp['true_peak']), 2), true_peak_4x=round(float(tp['true_peak_4x']), 2),
                true_peak_8x=round(float(tp['true_peak_8x']), 2), true_peak_at_s=_peak_time(x, sr),
                sample_peak_dbfs=round(20.0 * np.log10(max(peak, 1e-12)), 2),
                plr_lu=round(float(tp['true_peak']) - lufs, 2))


def checks(m, t):
    """The pass/fail lines for the QC panel's list (and this report)."""
    out = []
    d = m['integrated_lufs'] - t['lufs']
    if t['policy']:
        out.append(dict(id='loudness.lufs', label=f'Loudness against {t["document"]}', value=m['integrated_lufs'], unit='LUFS',
                        limit=f'{t["lufs"]:g} (the platform levels it at playback)', passed=True, advisory=True,
                        at_s=None, why=f'{d:+.1f} LU from the platform level; reported, not failed'))
    else:
        out.append(dict(id='loudness.lufs', label=f'Loudness against {t["document"]}', value=m['integrated_lufs'], unit='LUFS',
                        limit=f'{t["lufs"]:g} +- {t["lufs_tol"]:g}', passed=abs(d) <= t['lufs_tol'], advisory=False,
                        at_s=None, why=f'{d:+.1f} LU from the target'))
    grace = t['tp_tol'] if t['tp_tol'] is not None else 0.0
    over = m['true_peak_dbtp'] - t['true_peak']
    out.append(dict(id='loudness.true_peak', label='True peak', value=m['true_peak_dbtp'], unit='dBTP',
                    limit=f'{t["true_peak"]:g} (+{grace:g})', passed=over <= grace, advisory=bool(t['policy']),
                    at_s=m['true_peak_at_s'], why=f'{over:+.2f} dB against the ceiling, loudest at {m["true_peak_at_s"]} s'))
    return out


def analyze(x, sr, params):
    t = target(params['standard'])
    m = measure(x, sr)
    rows = checks(m, t)
    return dict(m, target=t, checks=rows, passed=all(r['passed'] or r['advisory'] for r in rows))

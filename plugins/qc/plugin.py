# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""QC (docs/PLUGINS.md): several analyzers in one run, their checks in one list.

Each analyzer runs through the plugin host, so an analyzer that is turned off in the plugin manager is skipped (and the
report says so) and each keeps its own defaults. Every check keeps its fields (id, label, value, unit, limit, passed,
advisory, at_s, why) and gains `source`, the analyzer that made it. A failed advisory check is a warning; only a failed
check that is not advisory fails the QC.
"""
import sys

STEPS = (('loudness_report', 'Loudness and true peak'), ('phase_mono', 'Phase and mono'),
         ('spectral_balance', 'Spectral balance'), ('loop_seam', 'Loop seam'))


def _host():
    host = sys.modules.get('plugin_host')
    if host is None:
        import os
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts')
        if d not in sys.path:
            sys.path.insert(0, d)
        import plugin_host as host
    return host


def plan(params):
    """The analyzers this run asks for, with the parameters each gets."""
    out = [('loudness_report', {'standard': params.get('standard', 'master_default')}), ('phase_mono', {})]
    if params.get('spectral', True):
        out.append(('spectral_balance', {}))
    if params.get('loop'):
        out.append(('loop_seam', {}))
    return out


def analyze(x, sr, params):
    host = _host()
    names = dict(STEPS)
    ran, skipped, rows, summary = [], [], [], {}
    for pid, values in plan(params):
        label = names.get(pid, pid)
        try:
            plug = host.get(pid)
        except Exception:                                                  # noqa: BLE001 - not installed
            skipped.append(dict(id=pid, label=label, why='not installed'))
            continue
        if not plug.enabled:
            skipped.append(dict(id=pid, label=label, why='turned off in the plugin manager'))
            continue
        try:
            rep = plug.analyze(x, sr, values)
        except Exception as exc:                                           # noqa: BLE001 - one analyzer, not the run
            skipped.append(dict(id=pid, label=label, why=f'it failed: {exc}'))
            continue
        ran.append(dict(id=pid, label=label, version=plug.m.get('version')))
        for c in rep.get('checks') or []:
            rows.append(dict(c, source=pid, source_label=label))
        summary[pid] = {k: v for k, v in rep.items() if k != 'checks' and not isinstance(v, list)}
    failed = [r for r in rows if not r.get('passed') and not r.get('advisory')]
    warned = [r for r in rows if not r.get('passed') and r.get('advisory')]
    rows.sort(key=lambda r: 2 if r.get('passed') else 1 if r.get('advisory') else 0)
    return dict(passed=not failed and bool(ran), failed=len(failed), advisory=len(warned),
                passed_checks=len(rows) - len(failed) - len(warned), ran=ran, skipped=skipped, checks=rows,
                summary=summary, seconds=round(len(x) / float(sr), 2))

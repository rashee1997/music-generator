#!/usr/bin/env python3
# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""clap_host.py - CLAP effects and instruments through the Rust engine (clack-host, scripts/rust_engine/src/clap_host.rs).

Everything is JSON, like the rest of the score:

* an effect in a chain: `{"type": "clap", "plugin": "dragonfly-reverb/DragonflyHallReverb", "params": {"Size": 30},
  "automate_params": {"Late Level": [[0, 10], [1, 40]]}, "state": "plugin_states/hall.clap.bin"}`
* an instrument track: `"instrument": "clap:surge-xt"` with a `"plugin"` block
  `{"clap_id": null, "params": {...}, "automate": {"#12": [[0, 0.2], [8.0, 0.9]]}, "state": "...", "tail_s": 3}`
  and, on any note, `"mod": {"Filter 1 Cutoff": [[0, 0], [0.5, 12]]}`: per-note modulation (seconds from the note's
  start, the plugin's own units), heard by plugins that support it (Surge XT, Six Sines) and ignored by the rest.

Values are the plugin's own plain values (the min/max `python scripts/clap_host.py params <plugin>` prints). A
parameter is named by its name, "module/name" or "#<id>" (CLAP's stable id, best for automation that must survive a
plugin update). `state` is a file in the project, loaded when it exists and written after the first render, so later
renders are repeatable.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import plugin_fetch  # noqa: E402

BLOCK = 256
STEP = 32                      # frames between automation events while a lane moves


def _rs():
    try:
        import musicgen_dsp_rs as rs
    except Exception as exc:
        raise RuntimeError('CLAP hosting needs the Rust engine: build scripts/rust_engine (see docs/PLUGINS.md)') from exc
    if not hasattr(rs, 'clap_render'):
        raise RuntimeError('this build of the Rust engine has no CLAP host: rebuild scripts/rust_engine')
    return rs


def available():
    try:
        _rs()
        return True
    except Exception:
        return False


def plugin_file(p):
    ref = p.get('plugin') or p.get('path')
    if not ref:
        raise ValueError('clap: give "plugin" (a catalog id) or "path" (a .clap on this machine)')
    return plugin_fetch.bundle_path(ref, 'clap')


def _points(spec_, span_s, fractions):
    """[[seconds, value], ...] from {"from", "to"} (the whole span) or [[x, value], ...] (x a fraction of the span
    when `fractions`, else seconds)."""
    if isinstance(spec_, dict) and 'from' in spec_ and 'to' in spec_:
        return [[0.0, float(spec_['from'])], [float(span_s), float(spec_['to'])]]
    if isinstance(spec_, list) and spec_ and all(isinstance(q, (list, tuple)) and len(q) == 2 for q in spec_):
        k = float(span_s) if fractions else 1.0
        return [[float(t) * k, float(v)] for t, v in spec_]
    raise ValueError('clap automation: give {"from", "to"} or [[position, value], ...]')


def _job(path, p, sr, frames, seconds, notes=None, mods=None):
    """The JSON job of clap_render. Effect lanes (`automate_params`) are in fractions of the stem, like `external`;
    instrument lanes (`automate`) in seconds."""
    span = frames / float(sr)
    lanes = p.get('automate' if seconds else 'automate_params') or {}
    return dict(path=path, plugin_id=p.get('clap_id'), sample_rate=float(sr), frames=int(frames), block=BLOCK,
                automation_step=STEP,
                params=[dict(param=str(k), value=float(v)) for k, v in (p.get('params') or {}).items()],
                automation=[dict(param=str(k), points=_points(v, span, not seconds)) for k, v in lanes.items()],
                notes=notes or [], note_mods=mods or [])


def _run(job, x, p):
    rs = _rs()
    state = plugin_fetch.load_state_bytes(p.get('state'))
    y, saved, report = rs.clap_render(json.dumps(job), x, state)
    if p.get('state'):
        plugin_fetch.save_state_bytes(p.get('state'), bytes(saved))
    y = np.asarray(y, dtype=np.float32)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    return np.nan_to_num(y[:, :2]), json.loads(report)


def fx(x, sr, p, rng=None):
    """A CLAP effect over a stem (n, 2): the fx_engine entry `clap`."""
    x = np.ascontiguousarray(np.asarray(x, dtype=np.float32))
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    y, _rep = _run(_job(plugin_file(p), p, sr, len(x), False), x, p)
    return y


def render_events(tr, ev, sr):
    """An instrument track `clap:<plugin>` from humanised events (t, dur in seconds; p MIDI; v 0..127; mod)."""
    blk = dict(tr.get('plugin') or {})
    blk.setdefault('plugin', str(tr['instrument']).split(':', 1)[1])
    end = max((float(e['t']) + float(e['dur']) for e in ev), default=0.0)
    frames = int((end + float(blk.get('tail_s', 2.0))) * sr) + 1
    notes, mods = [], []
    for i, e in enumerate(ev):
        notes.append(dict(id=i, key=int(round(float(e['p']))), channel=0, velocity=float(e['v']) / 127.0,
                          start_s=float(e['t']), dur_s=max(0.001, float(e['dur']))))
        for key, spec_ in (e.get('mod') or {}).items():
            pts = [[0.0, float(spec_)]] if isinstance(spec_, (int, float)) else _points(spec_, float(e['dur']), False)
            mods.append(dict(note_id=i, param=str(key), points=[[float(e['t']) + t, v] for t, v in pts]))
    y, _rep = _run(_job(plugin_file(blk), blk, sr, frames, True, notes, mods), None, blk)
    return y


def params(ref, clap_id=None):
    """Every plugin in the bundle and the parameters (id, name, module, min, max, default) of one."""
    return json.loads(_rs().clap_describe(plugin_fetch.bundle_path(ref, 'clap'), clap_id))


if __name__ == '__main__':
    if len(sys.argv) in (3, 4) and sys.argv[1] == 'params':
        print(json.dumps(params(sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None), indent=1))
    else:
        print('usage: python scripts/clap_host.py params <catalog id or .clap path> [plugin id]')
        sys.exit(2)

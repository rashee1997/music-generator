#!/usr/bin/env python3
# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""vst3_host.py - VST3 effects and instruments through DawDreamer (GPLv3, `pip install dawdreamer`).

Two ways in, both from the score JSON:

* an effect in a chain: `{"type": "vst3", "plugin": "dragonfly-reverb/DragonflyHallReverb", "params": {"Size": 0.6},
  "automate_params": {"Late Level": [[0, 0.2], [1, 0.7]]}, "state": "plugin_states/hall.bin"}`
* an instrument track: `"instrument": "vst3:surge-xt"` with a `"plugin"` block
  `{"params": {...}, "automate": {"Filter 1 Cutoff": [[0, 0.3], [12.0, 0.8]]}, "state": "...", "tail_s": 3}`

`plugin` is a catalog reference (scripts/plugin_fetch.py, downloaded on first use) or `path` a file on this machine.
Parameter values are DawDreamer's normalised 0..1 (what a DAW's automation lane sends); a parameter is named by its
name or "#<index>" (`python scripts/vst3_host.py params <plugin>` lists them). Automation is sample-accurate
(DawDreamer's set_automation). Effect lanes use fractions of the stem like `external`; instrument lanes use seconds.
`state` is a file in the project: loaded when it exists, written after the first render otherwise, so later renders
start from the same sound. Pedalboard's built-ins and the `external` effect are unchanged.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import plugin_fetch  # noqa: E402

BLOCK = 256


def available():
    try:
        import dawdreamer  # noqa: F401
        return True
    except Exception:
        return False


def _dd():
    try:
        import dawdreamer
    except Exception as exc:
        raise RuntimeError('VST3 hosting needs DawDreamer: pip install dawdreamer') from exc
    return dawdreamer


def plugin_file(p):
    """The VST3 bundle of an entry: `plugin` (catalog, fetched on demand) or `path`."""
    ref = p.get('plugin') or p.get('path')
    if not ref:
        raise ValueError('vst3: give "plugin" (a catalog id) or "path" (a .vst3 on this machine)')
    return plugin_fetch.bundle_path(ref, 'vst3')


def _index_map(proc):
    return {d['name']: int(d['index']) for d in proc.get_parameters_description()}


def _index(names, key, label):
    key = str(key)
    if key.startswith('#') and key[1:].isdigit():
        return int(key[1:])
    if key in names:
        return names[key]
    low = {k.lower(): v for k, v in names.items()}
    if key.lower() in low:
        return low[key.lower()]
    raise ValueError(f'{label}: no parameter {key!r} (python scripts/vst3_host.py params <plugin> lists them)')


def _unit(v, key):
    v = float(v)
    if not 0.0 <= v <= 1.0:
        raise ValueError(f'vst3 parameter {key!r}: {v} is outside 0..1 (DawDreamer values are normalised)')
    return v


def _lane(spec_, n, sr, seconds):
    """(n,) float32 values of one lane: {"from", "to"} or [[x, value], ...]; x is a fraction of the stem or seconds."""
    if isinstance(spec_, dict) and 'from' in spec_ and 'to' in spec_:
        pts = [(0.0, float(spec_['from'])), ((n - 1) / sr if seconds else 1.0, float(spec_['to']))]
    elif isinstance(spec_, list) and spec_ and all(isinstance(q, (list, tuple)) and len(q) == 2 for q in spec_):
        pts = sorted((float(t), float(v)) for t, v in spec_)
    else:
        raise ValueError('vst3 automation: give {"from", "to"} or [[position, value], ...]')
    for _t, v in pts:
        _unit(v, 'automation')
    x = np.arange(n, dtype=np.float64) / (float(sr) if seconds else float(max(1, n - 1)))
    return np.interp(x, [t for t, _v in pts], [v for _t, v in pts]).astype(np.float32)


def _setup(engine, p, name, n, sr, seconds, label):
    dd_path = plugin_file(p)
    proc = engine.make_plugin_processor(name, dd_path)
    state = p.get('state')
    if state and os.path.isfile(plugin_fetch.project_file(state)):
        proc.load_state(plugin_fetch.project_file(state))
    names = _index_map(proc)
    for key, v in (p.get('params') or {}).items():
        proc.set_parameter(_index(names, key, label), _unit(v, key))
    for key, spec_ in (p.get(('automate' if seconds else 'automate_params')) or {}).items():
        proc.set_automation(_index(names, key, label), _lane(spec_, n, sr, seconds))
    return proc


def _finish(engine, proc, p, n, sr):
    engine.render(n / float(sr))
    y = np.asarray(engine.get_audio(), dtype=np.float32).T
    state = p.get('state')
    if state and not os.path.exists(plugin_fetch.project_file(state)):
        path = plugin_fetch.project_file(state)
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        proc.save_state(path)
    if y.ndim == 1:
        y = y[:, None]
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    y = y[:, :2]
    if len(y) < n:
        y = np.concatenate([y, np.zeros((n - len(y), 2), np.float32)])
    return np.nan_to_num(y[:n])


def fx(x, sr, p, rng=None):
    """A VST3 effect over a stem (n, 2): the fx_engine entry `vst3`."""
    dd = _dd()
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    n = len(x)
    engine = dd.RenderEngine(int(sr), BLOCK)
    play = engine.make_playback_processor('stem', np.ascontiguousarray(x.T))
    proc = _setup(engine, p, 'vst3', n, sr, False, 'vst3 effect')
    engine.load_graph([(play, []), (proc, ['stem'])])
    return _finish(engine, proc, p, n, sr)


def render_events(tr, ev, sr):
    """An instrument track `vst3:<plugin>` from humanised events (t, dur in seconds; p MIDI; v 0..127)."""
    dd = _dd()
    blk = dict(tr.get('plugin') or {})
    blk.setdefault('plugin', str(tr['instrument']).split(':', 1)[1])
    end = max((float(e['t']) + float(e['dur']) for e in ev), default=0.0)
    n = int((end + float(blk.get('tail_s', 2.0))) * sr) + 1
    engine = dd.RenderEngine(int(sr), BLOCK)
    proc = _setup(engine, blk, 'synth', n, sr, True, f'track "{tr.get("name")}"')
    for e in ev:
        proc.add_midi_note(int(round(float(e['p']))), int(max(1, min(127, round(float(e['v']))))),
                           float(e['t']), max(0.001, float(e['dur'])))
    engine.load_graph([(proc, [])])
    return _finish(engine, proc, blk, n, sr)


def params(ref):
    """Index, name and current text of every parameter of a VST3 plugin."""
    dd = _dd()
    engine = dd.RenderEngine(48000, BLOCK)
    proc = engine.make_plugin_processor('probe', plugin_fetch.bundle_path(ref, 'vst3'))
    return [dict(index=int(d['index']), name=d['name'], text=d.get('text'), automatable=d.get('isAutomatable'))
            for d in proc.get_parameters_description()]


if __name__ == '__main__':
    import json
    if len(sys.argv) == 3 and sys.argv[1] == 'params':
        print(json.dumps(params(sys.argv[2]), indent=1))
    else:
        print('usage: python scripts/vst3_host.py params <catalog id or .vst3 path>')
        sys.exit(2)

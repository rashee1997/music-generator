# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""plugins.py - the installed MGP plugins for the page (scripts/plugin_host.py, docs/PLUGINS.md).

The page lists them, loads a processor's WebAssembly build into its live preview, opens a plugin's panel in a frame and
runs an analyzer on a render or on the stems. The plugin manager (pluginmgr.js) turns a plugin on or off and adds or
removes a folder on the search path; both write only the manager's state file (plugin_host.state_path()). There is no
route that uploads, downloads, copies or edits a plugin: a plugin is code that runs with the user's permissions, so its
files are put in place by hand, and a plugin found in an added folder starts turned off until the user turns it on.
"""
import glob
import json
import os
import re

import plugin_host

from projects import project_dir

MAX_ANALYZE_S = 1800                                  # an analyzer reads at most half an hour of a file


MAX_STEMS = 64                                        # the masking check reads at most this many stems


def listing():
    return dict(format=plugin_host.FORMAT, format_version=plugin_host.FORMAT_VERSION, wasm_abi=plugin_host.WASM_ABI,
                plugins=[p.summary() for p in plugin_host.discover().values()], folders=plugin_host.folders(),
                state_file=plugin_host.state_path())


def post(path, body):
    """The manager's actions: <id>/enable {on}, folders {add | remove}, rescan. Each answers with the new listing.
    updates (what changed since the last accept) and updates/accept {ids?} answer with the update report instead."""
    if len(path) == 2 and path[1] == 'enable':
        on = body.get('on')
        if not isinstance(on, bool):
            raise ValueError('on is true or false')
        plugin_host.set_enabled(path[0], on)
    elif path == ['folders']:
        add, remove = body.get('add'), body.get('remove')
        if bool(add) == bool(remove):
            raise ValueError('give add or remove, a folder path')
        if add:
            plugin_host.add_folder(add)
        else:
            plugin_host.remove_folder(remove)
    elif path == ['rescan']:
        plugin_host.rescan()
    elif path == ['catalog']:                         # the open-source VST3 / CLAP catalog (plugin_fetch.py)
        return catalog()
    elif len(path) == 3 and path[0] == 'catalog' and path[2] in ('fetch', 'remove'):
        import plugin_fetch
        if path[1] not in plugin_fetch.entries():
            raise KeyError(f'no catalog plugin {path[1]}')
        if path[2] == 'fetch':                        # the user pressed Download: official release, checksum-checked
            plugin_fetch.fetch(path[1], log=lambda *_a, **_k: None)
        else:
            plugin_fetch.remove(path[1])
        return catalog()
    elif path == ['updates']:                         # what changed since the last accept (plugin_updates.py)
        import plugin_updates
        return plugin_updates.check()
    elif path == ['updates', 'accept']:
        import plugin_updates
        ids = body.get('ids')
        if ids is not None and not (isinstance(ids, list) and all(isinstance(i, str) for i in ids)):
            raise ValueError('ids: a list of plugin ids or VST3 bundle names, or leave it out for all')
        return plugin_updates.accept(ids)
    else:
        raise KeyError(f'no plugin action /api/plugins/{"/".join(path)}')
    return listing()


def catalog():
    """Open-source VST3 / CLAP plugins the engine can download on demand, with licence and whether each is here."""
    import plugin_fetch
    return dict(plugins=plugin_fetch.listing(), cache=plugin_fetch.cache_dir(), os=plugin_fetch.this_os())


def file_path(pid, name):
    return plugin_host.file_path(pid, name)


def _deliverables(pdir):
    """The WAVs a render delivered, as paths under out/, newest first: out/*.wav and each render folder's
    out/renders/<stamp>_vNN/**/*.wav."""
    out = os.path.join(pdir, 'out')
    paths = glob.glob(os.path.join(out, '*.wav')) + glob.glob(os.path.join(out, 'renders', '*', '**', '*.wav'), recursive=True)
    paths = sorted(set(paths), key=os.path.getmtime, reverse=True)
    return [os.path.relpath(p, out).replace(os.sep, '/') for p in paths]


def _render_meta(pdir, folder, cache):
    """What render.json says of each file in a render folder: {name: {kind, stem}} and the range tag."""
    if folder not in cache:
        meta = {}
        try:
            with open(os.path.join(pdir, 'out', 'renders', folder, 'render.json'), encoding='utf-8') as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            pass
        cache[folder] = ({f.get('name'): f for f in meta.get('files') or [] if isinstance(f, dict)}, meta.get('range'))
    return cache[folder]


def files(project):
    """{project, files: [{file, render, version, kind, stem, range, mtime}], stems}: what an analyzer can read, newest first.
    `render` is the render folder (or null for out/ itself), `version` its _vNN number and `kind` what render.json says
    the file is (mix, track or role; null when it does not say), so a panel can pair the mix of two versions."""
    pdir = project_dir(project)
    rows, cache = [], {}
    for rel in _deliverables(pdir):
        parts = rel.split('/')
        render = parts[1] if len(parts) > 2 and parts[0] == 'renders' else None
        m = re.search(r'_v(\d+)$', render or '')
        kind = stem = rng = None
        if render:
            byname, rng = _render_meta(pdir, render, cache)
            f = byname.get('/'.join(parts[2:])) or {}
            kind, stem = f.get('kind'), f.get('stem')
        rows.append(dict(file=rel, render=render, version=int(m.group(1)) if m else None, kind=kind, stem=stem,
                         range=rng, mtime=round(os.path.getmtime(os.path.join(pdir, 'out', rel)), 3)))
    stems = sorted(glob.glob(os.path.join(pdir, 'stems', '*.wav')))
    return dict(project=project, files=rows, stems=[os.path.basename(p)[:-4] for p in stems])


def _stems(pdir):
    import soundfile as sf
    paths = sorted(glob.glob(os.path.join(pdir, 'stems', '*.wav')))[:MAX_STEMS]
    if not paths:
        raise ValueError('no stems in stems/: render the stems first')
    out, rate = {}, None
    for p in paths:
        info = sf.info(p)
        if rate is None:
            rate = int(info.samplerate)
        elif int(info.samplerate) != rate:
            raise ValueError(f'{os.path.basename(p)} is at {info.samplerate} Hz, the other stems at {rate} Hz')
        x, _ = sf.read(p, frames=min(int(info.frames), int(MAX_ANALYZE_S * rate)), always_2d=True, dtype='float32')
        out[os.path.basename(p)[:-4]] = x
    return out, rate


def analyze(project, pid, body):
    """{file?, params?} -> the analyzer's report on one of the project's renders under out/ (the newest by default),
    or, for an analyzer that reads the stems ("input": "stems"), on the project's stems/*.wav."""
    import soundfile as sf
    plug = plugin_host.get(pid)
    if plug.kind != 'analyzer':
        raise ValueError(f'plugin {pid} is a {plug.kind}; only an analyzer makes a report')
    plug.require_on()
    pdir = project_dir(project)
    params = body.get('params') or {}
    if not isinstance(params, dict):
        raise ValueError('params is an object')
    if plug.m.get('input') == 'stems':
        stems, sr = _stems(pdir)
        return dict(plugin=pid, file='stems', stems=sorted(stems), seconds=round(max(len(v) for v in stems.values()) / sr, 2),
                    report=plug.analyze(stems, sr, params))
    files = _deliverables(pdir)
    if not files:
        raise ValueError('no WAV in out/: render the project first')
    name = body.get('file') or files[0]
    if name not in files:
        raise ValueError(f'"{name}" is not a WAV in out/')
    info = sf.info(os.path.join(pdir, 'out', name))
    frames = min(int(info.frames), int(MAX_ANALYZE_S * info.samplerate))
    x, sr = sf.read(os.path.join(pdir, 'out', name), frames=frames, always_2d=True, dtype='float32')
    return dict(plugin=pid, file=name, files=files, seconds=round(len(x) / sr, 2), report=plug.analyze(x, sr, params))

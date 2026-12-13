# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""plugins.py - the installed MGP plugins for the page (scripts/plugin_host.py, docs/PLUGINS.md).

The page lists them, loads a processor's WebAssembly build into its live preview, opens a plugin's panel in a frame and
runs an analyzer on a deliverable. There is no route that installs, uploads or changes a plugin: a plugin is code that
runs with the user's permissions, so it is put in place by hand.
"""
import glob
import os

import plugin_host

from projects import project_dir

MAX_ANALYZE_S = 1800                                  # an analyzer reads at most half an hour of a file


def listing():
    return dict(format=plugin_host.FORMAT, format_version=plugin_host.FORMAT_VERSION, wasm_abi=plugin_host.WASM_ABI,
                plugins=[p.summary() for p in plugin_host.discover().values()])


def file_path(pid, name):
    return plugin_host.file_path(pid, name)


def _deliverables(pdir):
    """The WAVs a render delivered (out/*.wav), newest first."""
    paths = sorted(glob.glob(os.path.join(pdir, 'out', '*.wav')), key=os.path.getmtime, reverse=True)
    return [os.path.basename(p) for p in paths]


def analyze(project, pid, body):
    """{file?, params?} -> the analyzer's report on one of the project's deliverables in out/ (the newest by default)."""
    import soundfile as sf
    plug = plugin_host.get(pid)
    if plug.kind != 'analyzer':
        raise ValueError(f'plugin {pid} is a {plug.kind}; only an analyzer makes a report')
    pdir = project_dir(project)
    files = _deliverables(pdir)
    if not files:
        raise ValueError('no WAV in out/: render the project first')
    name = body.get('file') or files[0]
    if name not in files:
        raise ValueError(f'"{name}" is not a WAV in out/')
    info = sf.info(os.path.join(pdir, 'out', name))
    frames = min(int(info.frames), int(MAX_ANALYZE_S * info.samplerate))
    x, sr = sf.read(os.path.join(pdir, 'out', name), frames=frames, always_2d=True, dtype='float32')
    params = body.get('params') or {}
    if not isinstance(params, dict):
        raise ValueError('params is an object')
    return dict(plugin=pid, file=name, files=files, seconds=round(len(x) / sr, 2), report=plug.analyze(x, sr, params))

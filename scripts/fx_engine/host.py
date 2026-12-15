# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""host.py - the two doors to Pedalboard itself: any built-in plugin on an allow-list, and a real VST3 / Audio Unit on disk.

Pedalboard cannot run a plugin written in Python (its `Plugin` is an abstract C++ class), so an effect of this repository is a
function in this package, and the effects Pedalboard already has are used through here, in the same chain."""
import numpy as np

from . import core


def allowed():
    from . import spec
    return list(spec.library()['effects']['pedalboard']['params']['plugin']['choices'])


def build_pedalboard(plugin, params):
    """The Pedalboard built-in `plugin` constructed with `params`. A name off the allow-list or an argument the plugin rejects
    raises (ValueError / TypeError), so a bad chain is found when it is checked and not in the middle of a render."""
    import pedalboard as pb
    if plugin not in allowed():
        raise ValueError(f'{plugin!r} is not on the allow-list {allowed()}')
    return getattr(pb, plugin)(**(params or {}))


def _run(plugin, x, sr):
    y = np.ascontiguousarray(plugin(np.ascontiguousarray(x.T), sr).T, dtype=np.float32)
    if len(y) >= len(x):
        return y[:len(x)]
    return np.concatenate([y, np.zeros((len(x) - len(y), y.shape[1]), np.float32)])


def pedalboard(x, sr, p, rng):
    """A built-in Pedalboard plugin over the range."""
    return _run(build_pedalboard(p['plugin'], p['params']), core.stereo(x), sr)


_LOADED = {}                                  # (path, mtime, size) -> loaded plugin: a VST3 is slow to load, quick to reuse
EXTERNAL_BLOCK = 256                          # samples between parameter moves in `automate_params`


def _load(path):
    import os
    import pedalboard as pb
    path = str(path)
    st = os.stat(path) if os.path.exists(path) else None
    key = (os.path.realpath(path), st.st_mtime if st else 0, st.st_size if st else 0)
    plugin = _LOADED.get(key)
    if plugin is None:
        plugin = pb.load_plugin(path)
        _LOADED.clear() if len(_LOADED) > 32 else None
        _LOADED[key] = plugin
    elif hasattr(plugin, 'reset'):
        plugin.reset()                        # a reused instance must not ring on from the last stem
    return plugin


def _external_curves(auto, n):
    """{name: (n,) values} from `automate_params` ({name: {"from", "to"} | [[fraction, value], ...]}), in the
    plugin's own units, over the whole stem."""
    out = {}
    u = np.arange(n, dtype=np.float64) / float(max(1, n - 1))
    for key, spec_ in (auto or {}).items():
        if isinstance(spec_, dict) and 'from' in spec_ and 'to' in spec_:
            pts = [(0.0, float(spec_['from'])), (1.0, float(spec_['to']))]
        elif isinstance(spec_, list) and spec_ and all(isinstance(q, (list, tuple)) and len(q) == 2 for q in spec_):
            pts = sorted((float(t), float(v)) for t, v in spec_)
        else:
            raise ValueError(f'automate_params "{key}": give {{"from", "to"}} or [[fraction, value], ...]')
        out[key] = np.interp(u, [t for t, _v in pts], [v for _t, v in pts])
    return out


def external(x, sr, p, rng):
    """A VST3 or Audio Unit plugin loaded from `path`, its parameters set by name. Needs the plugin file on this machine.
    `automate_params` moves parameters while it plays: the stem goes through in blocks of EXTERNAL_BLOCK samples with
    `reset=False` (Pedalboard keeps the plugin's state between calls), each block with its parameters set first."""
    plugin = _load(p['path'])
    known = list(getattr(plugin, 'parameters', {}) or {})
    moving = p.get('automate_params') or {}
    for key in list(p['params'] or {}) + list(moving):
        if key not in known:
            raise ValueError(f'{p["path"]}: no parameter {key!r}. It has: {known}')
    for key, value in (p['params'] or {}).items():
        setattr(plugin, key, value)
    y = core.stereo(x)
    if not moving:
        return _run(plugin, y, sr)
    curves = _external_curves(moving, len(y))
    out = np.zeros_like(y)
    for i in range(0, len(y), EXTERNAL_BLOCK):
        for key, c in curves.items():
            setattr(plugin, key, float(c[i]))
        blk = np.ascontiguousarray(y[i:i + EXTERNAL_BLOCK].T)
        z = plugin.process(blk, sr, reset=False).T
        out[i:i + len(z)] = z[:len(out) - i]
    return out


def vst3(x, sr, p, rng):
    """A VST3 effect hosted by DawDreamer (scripts/vst3_host.py): a catalog plugin fetched on demand or a file."""
    import vst3_host
    return vst3_host.fx(core.stereo(x), sr, p, rng)


def clap(x, sr, p, rng):
    """A CLAP effect hosted by the Rust engine's clack-host (scripts/clap_host.py)."""
    import clap_host
    return clap_host.fx(core.stereo(x), sr, p, rng)

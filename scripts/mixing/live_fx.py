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

"""live_fx.py - print a part's effect chain for the live preview (docs/LIVE-PLUGINS.md).

The page plays most effects itself (mixer-ui/web/js/fx.js), but some only the engine can run: a real VST3 or Audio
Unit (`external`, through Pedalboard), Pedalboard's built-ins, the offline effects, and an MGP plugin with no
WebAssembly build. Those pass dry in the page. "Print for preview" runs the part's whole stem through its chain here,
on the CPU, once, and the page then plays that file with the chain switched off, so what you hear while mixing is what
the render does. The print is keyed by the stem, the chain and the plugin versions: change any of them and the page
says the print is out of date (it keeps playing the old one until you print again, or the plain stem if you clear it).

Nothing here changes the render: the render always runs the chain itself."""
import hashlib
import json
import os
import re
import threading

# effects fx.js marks 'offline' (passed dry in the page); test_live_fx.py keeps this list equal to fx.js
OFFLINE = frozenset({'gate', 'upward_comp', 'shimmer', 'freeze', 'grain_cloud', 'tape_stop', 'pitch_glide', 'pitch_correct',
                     'doppler', 'stutter', 'reverse_swell', 'freq_shift', 'pedalboard', 'external', 'custom'})
SAFE = re.compile(r'[^A-Za-z0-9_.-]+')


def _types(chain):
    for e in chain or []:
        if not isinstance(e, dict) or e.get('_bypass'):
            continue
        yield str(e.get('type') or '').lower()
        for k in ('chain', 'bands', 'mid', 'side', 'layers', 'low', 'high'):       # containers hold chains
            v = e.get(k)
            if isinstance(v, list):
                for sub in v:
                    if isinstance(sub, dict) and isinstance(sub.get('chain'), list):
                        yield from _types(sub['chain'])
                    elif isinstance(sub, dict):
                        yield from _types([sub])
            elif isinstance(v, dict) and isinstance(v.get('chain'), list):
                yield from _types(v['chain'])


def page_cannot_play(chain):
    """The effect types in `chain` the page passes dry: what a print would add to the preview."""
    out = []
    for kind in _types(chain):
        if kind in OFFLINE:
            out.append(kind)
        elif kind.startswith('plugin:'):
            try:
                import plugin_host
                plug = plugin_host.get(kind.split(':', 1)[1])
                if not (plug.m.get('wasm') and plug.wasm_path() and os.path.isfile(plug.wasm_path())):
                    out.append(kind)
            except Exception:
                out.append(kind)
    return sorted(set(out))


def _plugin_versions(chain):
    vers = {}
    for kind in _types(chain):
        if kind.startswith('plugin:'):
            try:
                import plugin_host
                plug = plugin_host.get(kind.split(':', 1)[1])
                files = [os.path.join(plug.dir, f) for f in (plug.m.get('python'), plug.m.get('wasm')) if f]
                vers[kind] = [plug.m.get('version'), [round(os.path.getmtime(f), 3) for f in files if os.path.isfile(f)]]
            except Exception:
                vers[kind] = None
        elif kind == 'external':
            pass
    for e in chain or []:
        if isinstance(e, dict) and str(e.get('type')) == 'external' and e.get('path'):
            p = str(e['path'])
            vers['external:' + p] = round(os.path.getmtime(p), 3) if os.path.exists(p) else None
    return vers


def key(stem_path, chain, seed=0):
    """A hash of everything the print depends on: the stem file, the chain, the plugin builds and the seed."""
    st = os.stat(stem_path)
    clean = [{k: v for k, v in e.items() if not str(k).startswith('_')} for e in chain or []
             if isinstance(e, dict) and not e.get('_bypass')]
    blob = json.dumps([os.path.basename(stem_path), st.st_size, round(st.st_mtime, 3), clean, _plugin_versions(chain),
                       int(seed)], sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:16]


def paths(project_dir, track):
    base = os.path.join(project_dir, 'stems', 'live', SAFE.sub('_', track))
    return base + '.wav', base + '.json'


def state(project_dir, track, chain, url):
    """What the page needs for one part: {needed, offline: [types], printed, current, url}. `needed` is True when the
    chain holds something the page cannot play; `current` when a print exists and matches the stem and chain now."""
    offline = page_cannot_play(chain)
    stem = os.path.join(project_dir, 'stems', track + '.wav')
    wav, meta = paths(project_dir, track)
    printed = os.path.isfile(wav) and os.path.isfile(meta)
    current = False
    if printed and os.path.isfile(stem):
        try:
            with open(meta) as f:
                current = json.load(f).get('key') == key(stem, chain)
        except (OSError, ValueError):
            current = False
    return dict(needed=bool(offline), offline=offline, printed=printed, current=current, url=url)


def print_part(project_dir, track, chain, seed=0, apply=None):
    """Run the part's whole stem through `chain` and keep it as stems/live/<track>.wav with its key beside it.
    Returns {file, key, seconds, effects}. `apply` is fx_engine.apply (passed in by tests)."""
    import time

    import numpy as np
    import soundfile as sf
    if apply is None:
        import fx_engine
        bad = fx_engine.problems(chain) if chain else []
        if bad:
            raise ValueError('the engine refuses this chain: ' + '; '.join(bad[:4]))
        apply = fx_engine.apply
    stem = os.path.join(project_dir, 'stems', track + '.wav')
    if not os.path.isfile(stem):
        raise KeyError(f'no stem for {track!r}: render the stems first')
    x, sr = sf.read(stem, dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    clean = [{k: v for k, v in e.items() if not str(k).startswith('_')} for e in chain or []
             if isinstance(e, dict) and not e.get('_bypass')]
    t = time.time()
    y = apply(x, sr, clean, seed=seed) if clean else x
    wav, meta = paths(project_dir, track)
    os.makedirs(os.path.dirname(wav), exist_ok=True)
    tmp = f'{wav}.{os.getpid()}.{threading.get_ident()}.tmp.wav'      # two prints of one part never share a temp file
    sf.write(tmp, np.asarray(y, dtype=np.float32), sr, subtype='FLOAT')
    os.replace(tmp, wav)
    k = key(stem, chain, seed)
    with open(meta + f'.{os.getpid()}.{threading.get_ident()}.tmp', 'w') as f:
        json.dump(dict(key=k, track=track, effects=len(clean), offline=page_cannot_play(chain)), f, indent=1)
    os.replace(meta + f'.{os.getpid()}.{threading.get_ident()}.tmp', meta)
    return dict(file=wav, key=k, seconds=round(time.time() - t, 3), effects=len(clean))


def print_file(project_dir, src, dst, chain, seed=0):
    """Run the audio file `src` (a part the page rendered itself) through `chain` with the engine, into `dst`. The part has no
    stem on disk, so nothing is kept: the caller owns both files. Returns {seconds, effects, sr}."""
    import time

    import numpy as np
    import soundfile as sf
    import fx_engine
    bad = fx_engine.problems(chain) if chain else []
    if bad:
        raise ValueError('the engine refuses this chain: ' + '; '.join(bad[:4]))
    x, sr = sf.read(src, dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    clean = [{k: v for k, v in e.items() if not str(k).startswith('_')} for e in chain or []
             if isinstance(e, dict) and not e.get('_bypass')]
    t = time.time()
    y = fx_engine.apply(x, sr, clean, seed=seed) if clean else x
    sf.write(dst, np.asarray(y, dtype=np.float32), sr, subtype='FLOAT')
    return dict(seconds=round(time.time() - t, 3), effects=len(clean), sr=sr)


def print_file_isolated(project_dir, src, dst, chain, seed=0):
    """print_file in a worker process (it registers this project's presets there, as print_part_isolated does)."""
    import presets
    presets.reset_projects()
    presets.add_project(project_dir)
    try:
        import plugin_host
        plugin_host.rescan()
    except Exception:
        pass
    return print_file(project_dir, src, dst, chain, seed=seed)


def print_part_isolated(project_dir, track, chain, seed=0):
    """print_part in a worker process of its own: it registers this project's presets there, so several parts print at
    once without touching the server's process-global preset roots (mixer-ui/api/livefx.py)."""
    import presets
    presets.reset_projects()
    presets.add_project(project_dir)
    try:                                       # a long-lived worker must see a plugin that changed on disk
        import plugin_host
        plugin_host.rescan()
    except Exception:
        pass
    return print_part(project_dir, track, chain, seed=seed)


def clear(project_dir, track):
    for p in paths(project_dir, track):
        if os.path.isfile(p):
            os.remove(p)
    return dict(cleared=track)

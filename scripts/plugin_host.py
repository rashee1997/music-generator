# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""plugin_host.py - the engine's own plugin format (MGP): a folder with a manifest, Python and/or WebAssembly code.

A plugin extends the engine without editing it. docs/PLUGINS.md is the specification; in short:

    plugins/<id>/plugin.json    {"format": "mgp", "format_version": 1, "id", "name", "version", "vendor", "licence",
                                 "kind": "processor" | "analyzer", "description", "params": [...],
                                 "python": "plugin.py"?, "wasm": "plugin.wasm"?, "panel": "panel.html"?}

  * processor: audio in, the same number of channels out. It is an effect like any other: a chain names it as
    {"type": "plugin:<id>", <its params>, "mix", "start_s", ...} and fx_engine runs it in the render; the mixer page
    plays its WebAssembly build live in the preview.
  * analyzer: audio in, a JSON report out (Python), run on a deliverable from the page or the command line.
  * analyzer with "input": "stems": the project's stems in, one report out (a masking check needs every part).
  * panel: any plugin may ship a page that the mixer opens in a frame; it drives the mixer through the control API.
    A plugin of kind "panel" is only that page, with no code of its own.

Plugins are found in plugins/ of this repository, in plugins/ of every open project (the latest wins), in the
folders of MUSICGEN_PLUGIN_PATH and in the folders added in the plugin manager. A plugin is code that runs with your
permissions: install only plugins you trust. Nothing here downloads, copies or installs one.

The plugin manager keeps two things in a small state file (MUSICGEN_PLUGIN_STATE, by default
~/.config/music-generator/plugins.json): which plugins are turned on or off, and the folders added by hand. A plugin
in an added folder starts turned off; turning it on is the user's decision. A plugin that is off is listed, but it is
not an effect, it does not run and its panel does not open.

    python scripts/plugin_host.py list
    python scripts/plugin_host.py check [id]
    python scripts/plugin_host.py build [id]      compile a plugin's Rust source (Cargo.toml) to its .wasm
    python scripts/plugin_host.py run <id> in.wav out.wav [--param name=value ...]
    python scripts/plugin_host.py on|off <id>      turn a plugin on or off (the plugin manager's switch)
    python scripts/plugin_host.py folders [--add DIR | --remove DIR]
"""
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FORMAT, FORMAT_VERSION, WASM_ABI = 'mgp', 1, 1
KINDS = ('processor', 'analyzer', 'panel')
INPUTS = ('mix', 'stems')                                               # what an analyzer reads
LAWS = ('brightness', 'saturation', 'attack')                          # treatment.py's corrective stages
PARAM_TYPES = ('float', 'int', 'bool', 'choice')
ID_RE = re.compile(r'^[a-z][a-z0-9_-]{1,47}$')
RESERVED = ('mix', 'start_s', 'end_s', 'edge_ms', 'seed', 'automate', 'steps', 'type')    # fx_engine's common keys
MAX_BLOCK = 1024
AUTO_BLOCK = 64                                                         # samples between parameter updates of a moving WASM plugin
SERVED = ('.wasm', '.html', '.js', '.css', '.json', '.svg', '.png')     # what the API may serve from a plugin folder

_cache = {}                       # manifest path -> (mtime, Plugin)


# ------------------------------------------------------------------------------------------ the manager's state
def state_path():
    return os.environ.get('MUSICGEN_PLUGIN_STATE') or os.path.join(os.path.expanduser('~'), '.config', 'music-generator',
                                                                   'plugins.json')


def load_state():
    """{"switches": {id: true|false}, "folders": [absolute paths]}; a missing or unreadable file is the empty state."""
    try:
        with open(state_path(), encoding='utf-8') as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    sw = st.get('switches') if isinstance(st, dict) else None
    folders = st.get('folders') if isinstance(st, dict) else None
    return dict(switches={k: bool(v) for k, v in (sw or {}).items() if isinstance(k, str)},
                folders=[f for f in (folders or []) if isinstance(f, str)])


def _save_state(st):
    path = state_path()
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(dict(switches=st['switches'], folders=st['folders']), fh, indent=1)
    os.replace(tmp, path)


def _norm(path):
    return os.path.normcase(os.path.realpath(os.path.expanduser(str(path))))


def search_path():
    """[(folder that holds plugin folders, source)], highest priority first. `source` is env, added, project or repo.
    An added folder may also be one plugin's own folder; plugin_folders() tells the two apart."""
    import presets
    dirs = [(p, 'env') for p in os.environ.get('MUSICGEN_PLUGIN_PATH', '').split(os.pathsep) if p]
    dirs += [(p, 'added') for p in load_state()['folders']]
    dirs += [(os.path.join(r, 'plugins'), 'project') for r in reversed(presets.PROJECT_ROOTS)]
    dirs.append((os.path.join(ROOT, 'plugins'), 'repo'))
    return [(d, src) for d, src in dirs if os.path.isdir(d)]


def plugin_folders():
    """[(plugin folder, source)] in search order: every child with a plugin.json, or the folder itself when it has one."""
    out = []
    for base, src in search_path():
        if os.path.isfile(os.path.join(base, 'plugin.json')):
            out.append((os.path.normpath(base), src))
            continue
        for name in sorted(os.listdir(base)):
            if os.path.isfile(os.path.join(base, name, 'plugin.json')):
                out.append((os.path.join(base, name), src))
    return out


def _manifest_problems(m, folder):
    out = []
    if not isinstance(m, dict):
        return ['plugin.json: expected an object']
    if m.get('format') != FORMAT or m.get('format_version') != FORMAT_VERSION:
        out.append(f'format: expected "{FORMAT}" version {FORMAT_VERSION}')
    pid = m.get('id')
    if not isinstance(pid, str) or not ID_RE.match(pid):
        out.append('id: lowercase letters, digits, "_" or "-", 2 to 48 characters, starting with a letter')
    elif os.path.basename(os.path.normpath(folder)) != pid:
        out.append(f'id: "{pid}" must match its folder name "{os.path.basename(os.path.normpath(folder))}"')
    for k in ('name', 'version', 'licence', 'description'):
        if not isinstance(m.get(k), str) or not m.get(k).strip():
            out.append(f'{k}: required text')
    if m.get('kind') not in KINDS:
        out.append(f'kind: one of {list(KINDS)}')
    code = [k for k in ('python', 'wasm') if m.get(k)]
    if m.get('kind') == 'panel':
        if code:
            out.append('a panel plugin is its page only: no "python" or "wasm"')
        if not m.get('panel'):
            out.append('a panel plugin needs "panel" (its page)')
        if m.get('params'):
            out.append('a panel plugin has no "params" (its page holds its own settings)')
    elif not code:
        out.append('a plugin needs "python", "wasm" or both')
    if m.get('kind') == 'analyzer' and not m.get('python'):
        out.append('an analyzer needs "python" (it returns a report)')
    if m.get('input') is not None and (m.get('kind') != 'analyzer' or m.get('input') not in INPUTS):
        out.append(f'input: only an analyzer has one, and it is one of {list(INPUTS)}')
    if m.get('corrective_law') is not None and (m.get('kind') != 'processor' or m.get('corrective_law') not in LAWS):
        out.append(f'corrective_law: only a processor declares one, and it is one of {list(LAWS)} (treatment.py)')
    cl = m.get('changelog')
    if cl is not None and (not isinstance(cl, list) or not all(isinstance(e, dict) and isinstance(e.get('version'), str)
                                                                and isinstance(e.get('text'), str) for e in cl)):
        out.append('changelog: a list of {"version": "x.y.z", "text": "what changed"}, newest first')
    lat = m.get('latency_samples')
    if lat is not None and (isinstance(lat, bool) or not isinstance(lat, int) or lat < 0):
        out.append('latency_samples: a whole number of samples, 0 or more')
    for k in ('python', 'wasm', 'panel'):
        f = m.get(k)
        if f is None:
            continue
        if not isinstance(f, str) or os.path.isabs(f) or '..' in f.replace('\\', '/').split('/'):
            out.append(f'{k}: a file name inside the plugin folder')
        elif k != 'wasm' and not os.path.isfile(os.path.join(folder, f)):
            out.append(f'{k}: {f} is missing')
    seen = set()
    for i, p in enumerate(m.get('params') or []):
        lab = f'params[{i}]'
        if not isinstance(p, dict):
            out.append(f'{lab}: expected an object'); continue
        pid_ = p.get('id')
        if not isinstance(pid_, str) or not re.match(r'^[a-z][a-z0-9_]*$', pid_):
            out.append(f'{lab}: id is lowercase letters, digits and "_"')
        elif pid_ in RESERVED or pid_ in seen:
            out.append(f'{lab}: id "{pid_}" is reserved or repeated')
        seen.add(pid_)
        t = p.get('type')
        if t not in PARAM_TYPES:
            out.append(f'{lab}: type one of {list(PARAM_TYPES)}'); continue
        d = p.get('default')
        if t in ('float', 'int'):
            lo, hi = p.get('min'), p.get('max')
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (lo, hi, d)):
                out.append(f'{lab}: min, max and default are numbers')
            elif not lo <= d <= hi:
                out.append(f'{lab}: default {d} is outside {lo}..{hi}')
            elif t == 'int' and not all(float(v).is_integer() for v in (lo, hi, d)):
                out.append(f'{lab}: an int has whole-number min, max and default')
        elif t == 'bool' and not isinstance(d, bool):
            out.append(f'{lab}: a bool default is true or false')
        if p.get('automatable') is not None and (not isinstance(p.get('automatable'), bool) or (p.get('automatable') and t not in ('float', 'int'))):
            out.append(f'{lab}: automatable is true or false, and only a float or int parameter can move')
        elif t == 'choice':
            ch = p.get('choices')
            if not isinstance(ch, list) or not ch or not all(isinstance(c, str) for c in ch) or d not in ch:
                out.append(f'{lab}: choices is a list of text and default is one of them')
    return out


class Plugin:
    """One installed plugin: its manifest, its folder, and the code that runs it."""

    def __init__(self, manifest, folder, source='repo'):
        self.m, self.dir, self.source = manifest, folder, source
        self.id = manifest.get('id')
        self.kind = manifest.get('kind')
        self.params = list(manifest.get('params') or [])
        self._py = None

    @property
    def enabled(self):
        """The manager's switch; with none, a plugin from an added folder starts off and every other one starts on."""
        sw = load_state()['switches'].get(self.id)
        return (self.source != 'added') if sw is None else sw

    def require_on(self):
        if not self.enabled:
            raise ValueError(f'plugin {self.id} is turned off in the plugin manager (python scripts/plugin_host.py on {self.id})')

    # -------------------------------------------------------------------------- description
    def problems(self):
        out = _manifest_problems(self.m, self.dir)
        if self.m.get('wasm') and not self.m.get('python') and not os.path.isfile(self.wasm_path() or ''):
            out.append(f'wasm: {self.m["wasm"]} is not built (python scripts/plugin_host.py build {self.id})')
        return out

    def wasm_path(self):
        f = self.m.get('wasm')
        return os.path.join(self.dir, f) if f else None

    def summary(self):
        w = self.wasm_path()
        return dict(id=self.id, name=self.m.get('name'), version=self.m.get('version'), vendor=self.m.get('vendor'),
                    licence=self.m.get('licence'), kind=self.kind, description=self.m.get('description'),
                    params=self.params, python=bool(self.m.get('python')), wasm=bool(w and os.path.isfile(w)), wasm_file=self.m.get('wasm'),
                    panel=self.m.get('panel'), problems=self.problems(), enabled=self.enabled, source=self.source,
                    folder=self.dir, input=self.m.get('input', 'mix') if self.kind == 'analyzer' else None,
                    corrective_law=self.m.get('corrective_law'), latency_samples=int(self.m.get('latency_samples') or 0),
                    automatable=self.automatable(), changelog=list(self.m.get('changelog') or []))

    def automatable(self):
        """The ids of the parameters a lane or an `automate` block may move (float or int marked "automatable")."""
        return [p['id'] for p in self.params if p.get('automatable') and p.get('type') in ('float', 'int')]

    def effect_entry(self):
        """The plugin as an entry of fx_engine's effect library (spec.library), so a chain checks and edits it like a
        built-in effect."""
        params = {}
        for p in self.params:
            meta = dict(default=p.get('default'), text=p.get('text') or p.get('name') or p['id'])
            if p['type'] in ('float', 'int'):
                meta.update(min=p['min'], max=p['max'])
                if p.get('unit'):
                    meta['unit'] = p['unit']
            elif p['type'] == 'bool':
                meta['choices'] = [False, True]
            else:
                meta['choices'] = list(p['choices'])
            params[p['id']] = meta
        moving = self.automatable()
        entry = dict(character=f"{self.m.get('name')} (plugin {self.id} {self.m.get('version')}): {self.m.get('description')}",
                    params=params, plugin=dict(id=self.id, wasm=bool(self.wasm_path() and os.path.isfile(self.wasm_path())),
                                               python=bool(self.m.get('python'))))
        if moving:
            entry['automatable'] = True
            entry['automatable_params'] = moving
        return entry

    def values(self, given=None):
        """Every parameter's value: `given` over the defaults, as numbers the code reads."""
        given = given or {}
        return {p['id']: given.get(p['id'], p.get('default')) for p in self.params}

    def numeric(self, values):
        """The parameters as the WASM ABI takes them, in manifest order: a bool is 0/1, a choice its index."""
        out = []
        for p in self.params:
            v = values.get(p['id'], p.get('default'))
            out.append(float(p['choices'].index(v)) if p['type'] == 'choice' else float(bool(v)) if p['type'] == 'bool' else float(v))
        return out

    # -------------------------------------------------------------------------- running
    def _module(self):
        if self._py is None:
            path = os.path.join(self.dir, self.m['python'])
            spec = importlib.util.spec_from_file_location(f'mgp_{self.id.replace("-", "_")}', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self._py = mod
        return self._py

    def process(self, x, sr, values=None):
        """(n, ch) float32 through the plugin; the same shape comes back. Python when the plugin has it, else its
        WebAssembly build through wasmtime (an optional dependency)."""
        if self.kind != 'processor':
            raise ValueError(f'plugin {self.id} is an {self.kind}, not a processor')
        self.require_on()
        x = np.ascontiguousarray(x, dtype=np.float32)
        vals = self.values(values)
        if self.m.get('python'):
            y = self._module().process(x.copy(), int(sr), dict(vals))
        else:
            # the WebAssembly build streams, so it is late by its latency: run it over the tail too and drop the
            # first `lat` samples, so the render gets the signal where it was (a Python twin returns it aligned)
            lat = int(self.m.get('latency_samples') or 0)
            xp = np.concatenate([x, np.zeros((lat, x.shape[1]), np.float32)]) if lat else x
            y = _wasm_process(self, xp, sr, self.numeric(vals))[lat:]
        y = np.asarray(y, dtype=np.float32)
        if y.shape != x.shape:
            raise ValueError(f'plugin {self.id} returned shape {y.shape} for input {x.shape}')
        if not np.isfinite(y).all():
            raise ValueError(f'plugin {self.id} produced non-finite samples')
        return y

    def process_automated(self, x, sr, values, curves):
        """`x` through the plugin with parameters that move: `curves` is {param id: per-sample values (n,)}. Sample
        accurate where the plugin can be: a Python twin with `process_automated(x, sr, params, curves)` takes the
        curves whole; a WebAssembly build gets mgp_set_param every AUTO_BLOCK samples. Returns None when the plugin
        can do neither, so the caller falls back to fx_engine's slices."""
        if self.kind != 'processor':
            raise ValueError(f'plugin {self.id} is an {self.kind}, not a processor')
        self.require_on()
        bad = [k for k in curves if k not in self.automatable()]
        if bad:
            raise ValueError(f'plugin {self.id}: {", ".join(bad)} cannot move (automatable: {self.automatable() or "none"})')
        x = np.ascontiguousarray(x, dtype=np.float32)
        vals = self.values(values)
        lo_hi = {p['id']: (float(p['min']), float(p['max'])) for p in self.params if p['id'] in curves}
        curves = {k: np.clip(np.asarray(v, dtype=np.float64), *lo_hi[k]) for k, v in curves.items()}
        if self.m.get('python') and hasattr(self._module(), 'process_automated'):
            y = self._module().process_automated(x.copy(), int(sr), dict(vals), curves)
        elif self.m.get('wasm') and self.wasm_path() and os.path.isfile(self.wasm_path()):
            lat = int(self.m.get('latency_samples') or 0)
            xp = np.concatenate([x, np.zeros((lat, x.shape[1]), np.float32)]) if lat else x
            idx = {p['id']: i for i, p in enumerate(self.params)}
            moving = {idx[k]: np.concatenate([v, np.full(lat, v[-1])]) if lat else v for k, v in curves.items()}
            y = _wasm_process(self, xp, sr, self.numeric(vals), moving)[lat:]
        else:
            return None
        y = np.asarray(y, dtype=np.float32)
        if y.shape != x.shape:
            raise ValueError(f'plugin {self.id} returned shape {y.shape} for input {x.shape}')
        if not np.isfinite(y).all():
            raise ValueError(f'plugin {self.id} produced non-finite samples')
        return y

    def analyze(self, x, sr, values=None):
        """A report on `x`: (n, ch) audio, or for an analyzer with "input": "stems" a {stem name: (n, ch)} dict."""
        if self.kind != 'analyzer':
            raise ValueError(f'plugin {self.id} is a {self.kind}, not an analyzer')
        self.require_on()
        if self.m.get('input') == 'stems':
            if not isinstance(x, dict) or not x:
                raise ValueError(f'plugin {self.id} reads the stems: give it {{name: audio}}')
            x = {str(k): np.ascontiguousarray(v, dtype=np.float32).reshape(len(v), -1) for k, v in x.items()}
        else:
            x = np.ascontiguousarray(x, dtype=np.float32)
        rep = self._module().analyze(x, int(sr), dict(self.values(values)))
        json.dumps(rep)                                                     # a report is plain JSON
        return rep


def _wasm_process(plugin, x, sr, params, moving=None):
    """Run the MGP WebAssembly ABI (docs/PLUGINS.md) on the whole signal, block by block, with no imports. `moving`
    ({param index: per-sample values}) is set again every AUTO_BLOCK samples, at the block's first sample."""
    try:
        import wasmtime
    except ImportError as exc:
        raise ValueError(f'plugin {plugin.id} has only a WebAssembly build; the render needs the wasmtime package for it '
                         '(pip install wasmtime), or the plugin can add a Python twin') from exc
    path = plugin.wasm_path()
    if not path or not os.path.isfile(path):
        raise ValueError(f'plugin {plugin.id}: {plugin.m.get("wasm")} is not built (python scripts/plugin_host.py build {plugin.id})')
    store = wasmtime.Store()
    inst = wasmtime.Instance(store, wasmtime.Module.from_file(store.engine, path), [])
    ex = inst.exports(store)
    if ex['mgp_abi_version'](store) != WASM_ABI:
        raise ValueError(f'plugin {plugin.id}: WASM ABI {ex["mgp_abi_version"](store)}, the host speaks {WASM_ABI}')
    n, ch = x.shape
    if ex['mgp_init'](store, float(sr), MAX_BLOCK, ch) != 0:
        raise ValueError(f'plugin {plugin.id}: mgp_init refused {ch} channel(s) at {sr} Hz')
    for i, v in enumerate(params):
        ex['mgp_set_param'](store, i, float(v))
    mem = ex['memory']
    y = np.empty_like(x)
    def buffer():                                                           # [ch][MAX_BLOCK] f32, planar; read
        ptr = ex['mgp_buffer'](store)                                       # again after every call (memory may grow)
        view = np.frombuffer(mem.get_buffer_ptr(store, mem.data_len(store)), dtype=np.uint8)
        return view[ptr:ptr + 4 * ch * MAX_BLOCK].view(np.float32).reshape(ch, MAX_BLOCK)

    step = AUTO_BLOCK if moving else MAX_BLOCK
    for a in range(0, n, step):
        b = min(n, a + step)
        for i, curve in (moving or {}).items():
            ex['mgp_set_param'](store, int(i), float(curve[a]))
        buffer()[:, :b - a] = x[a:b].T
        if ex['mgp_process'](store, b - a) != 0:
            raise ValueError(f'plugin {plugin.id}: mgp_process failed')
        y[a:b] = buffer()[:, :b - a].T
    return y


def discover():
    """{id: Plugin} of every plugin on the search path (the first folder that has an id wins)."""
    found = {}
    for folder, src in plugin_folders():
        name = os.path.basename(folder)
        mpath = os.path.join(folder, 'plugin.json')
        if name in found:
            continue
        mt = os.path.getmtime(mpath)
        hit = _cache.get(mpath)
        if not hit or hit[0] != mt or hit[1].source != src:
            try:
                with open(mpath, encoding='utf-8') as fh:
                    m = json.load(fh)
            except (OSError, ValueError) as exc:
                m = dict(id=name, _error=str(exc))
            hit = (mt, Plugin(m, folder, src))
            _cache[mpath] = hit
        found[name] = hit[1]
    return found


def get(pid):
    p = discover().get(pid)
    if p is None:
        raise ValueError(f'no plugin "{pid}" (python scripts/plugin_host.py list)')
    return p


def effect_entries():
    """{'plugin:<id>': library entry} for every processor plugin with no manifest problem (fx_engine.spec.library)."""
    return {f'plugin:{p.id}': p.effect_entry() for p in discover().values()
            if p.kind == 'processor' and p.enabled and not _manifest_problems(p.m, p.dir)}


def chain_laws(chain):
    """{law: [plugin ids]} for the plugins in an fx chain that declare a `corrective_law` (one law per part, treatment.py).
    An unknown or broken plugin declares nothing here; fx_engine's own check reports it."""
    out = {}
    found = discover()
    for e in chain or []:
        kind = e.get('type') if isinstance(e, dict) else None
        if not isinstance(kind, str) or not kind.startswith('plugin:'):
            continue
        plug = found.get(kind.split(':', 1)[1])
        law = plug.m.get('corrective_law') if plug else None
        if law in LAWS:
            out.setdefault(law, []).append(plug.id)
    return out


# ------------------------------------------------------------------------------------------ the manager's actions
def set_enabled(pid, on):
    """Turn a plugin on or off. Returns its summary."""
    plug = get(pid)
    st = load_state()
    st['switches'][plug.id] = bool(on)
    _save_state(st)
    return plug.summary()


def folders():
    """The folders added in the manager, each with whether it is there and the plugins it holds."""
    out = []
    found = discover()
    for f in load_state()['folders']:
        ids = [p.id for p in found.values() if p.source == 'added' and (_norm(p.dir) == _norm(f) or _norm(os.path.dirname(p.dir)) == _norm(f))]
        out.append(dict(path=f, exists=os.path.isdir(f), plugins=ids))
    return out


def add_folder(path):
    """Add a folder to the search path: one plugin's folder (it has a plugin.json) or a folder of plugin folders.
    Nothing is copied. Its plugins start turned off. Returns {path, plugins}."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError('a folder path')
    full = os.path.realpath(os.path.expanduser(path.strip()))
    if not os.path.isabs(os.path.expanduser(path.strip())):
        raise ValueError('an absolute folder path')
    if not os.path.isdir(full):
        raise ValueError(f'{full} is not a folder')
    single = os.path.isfile(os.path.join(full, 'plugin.json'))
    kids = [] if single else [n for n in sorted(os.listdir(full)) if os.path.isfile(os.path.join(full, n, 'plugin.json'))]
    if not single and not kids:
        raise ValueError(f'{full} holds no plugin: it needs a plugin.json, or folders that have one')
    st = load_state()
    if _norm(full) not in [_norm(f) for f in st['folders']]:
        st['folders'].append(full)
    ids = [_manifest_id(full)] if single else [_manifest_id(os.path.join(full, n)) for n in kids]
    for pid in ids:
        st['switches'].setdefault(pid, False)
    _save_state(st)
    return dict(path=full, plugins=ids)


def _manifest_id(folder):
    """The id a plugin folder's manifest gives (the folder's name when it cannot be read)."""
    try:
        with open(os.path.join(folder, 'plugin.json'), encoding='utf-8') as fh:
            pid = json.load(fh).get('id')
        if isinstance(pid, str) and pid:
            return pid
    except (OSError, ValueError, AttributeError):
        pass
    return os.path.basename(folder)


def remove_folder(path):
    """Take an added folder off the search path (nothing on disk changes). Returns the remaining folders."""
    st = load_state()
    keep = [f for f in st['folders'] if _norm(f) != _norm(path)]
    if len(keep) == len(st['folders']):
        raise ValueError(f'{path} is not an added folder')
    st['folders'] = keep
    _save_state(st)
    return folders()


def fx(y, sr, p, rng, kind):
    """fx_engine's call for a chain entry {"type": "plugin:<id>", ...}: the plugin over the whole stem."""
    plug = get(kind.split(':', 1)[1])
    return plug.process(y, sr, {k: v for k, v in p.items() if k not in RESERVED})


def automation_curves(auto, n, i0, i1):
    """{param: (n,) values} from an fx `automate` block ({param: {"from", "to", "curve"} | [[frac, v], ...]}): the
    keyframes are fractions of the effect's range [i0, i1); before it the first value holds, after it the last."""
    from fx_engine import spec as fxspec
    out = {}
    u = (np.arange(n, dtype=np.float64) - i0) / float(max(1, i1 - i0))
    u = np.clip(u, 0.0, 1.0)
    for key, spec_ in (auto or {}).items():
        pts = fxspec.automation_points(spec_)
        if not pts:
            raise ValueError(f'automate "{key}": not understood')
        ts = np.array([t for t, _v in pts], dtype=np.float64)
        vs = np.array([v for _t, v in pts], dtype=np.float64)
        curve = spec_.get('curve', 'linear') if isinstance(spec_, dict) else 'linear'
        if curve == 'exp' and len(vs) == 2 and vs.min() > 0:
            out[key] = vs[0] * (vs[1] / vs[0]) ** u
        else:
            out[key] = np.interp(u, ts, vs)
    return out


def fx_automated(y, sr, p, rng, kind):
    """A plugin entry with an `automate` block, sample accurate where the plugin can be (Plugin.process_automated);
    None when it cannot, so fx_engine slices it like a built-in effect."""
    from fx_engine import core
    plug = get(kind.split(':', 1)[1])
    n = len(y)
    i0, i1 = core.span(p, n, sr)
    curves = automation_curves(p.get('automate'), n, i0, i1)
    return plug.process_automated(y, sr, {k: v for k, v in p.items() if k not in RESERVED}, curves)


def rescan():
    """Forget what was read, so the next discover() reads every manifest and module again."""
    _cache.clear()
    return discover()


def file_path(pid, name):
    """A file the API may serve from a plugin folder (its wasm, its panel and what the panel loads), or ValueError.
    A switched-off plugin serves nothing: its WebAssembly and its panel are code too."""
    plug = get(pid)
    plug.require_on()
    if not isinstance(name, str) or '..' in name.replace('\\', '/').split('/') or os.path.isabs(name):
        raise ValueError('a file inside the plugin folder')
    if os.path.splitext(name)[1].lower() not in SERVED:
        raise ValueError(f'only {", ".join(SERVED)} files are served')
    path = os.path.realpath(os.path.join(plug.dir, name))
    if not path.startswith(os.path.realpath(plug.dir) + os.sep) or not os.path.isfile(path):
        raise ValueError(f'plugin {pid} has no file {name}')
    return path


def build(pid=None, log=print):
    """Compile the Rust source of every plugin with a Cargo.toml (or just `pid`) to wasm32 and copy it beside the
    manifest under the name its "wasm" key gives. Returns {id: message}."""
    out = {}
    plugs = [get(pid)] if pid else list(discover().values())
    for plug in plugs:
        cargo = os.path.join(plug.dir, 'Cargo.toml')
        if not plug.m.get('wasm') or not os.path.isfile(cargo):
            continue
        if not shutil.which('cargo'):
            out[plug.id] = 'cargo is not installed'; continue
        target = os.path.join(plug.dir, 'target')
        r = subprocess.run(['cargo', 'build', '--release', '--target', 'wasm32-unknown-unknown', '--manifest-path', cargo,
                            '--target-dir', target], capture_output=True, text=True)
        if r.returncode:
            out[plug.id] = 'build failed: ' + (r.stderr.strip().splitlines() or ['?'])[-1]; continue
        built = [f for f in os.listdir(os.path.join(target, 'wasm32-unknown-unknown', 'release')) if f.endswith('.wasm')]
        if len(built) != 1:
            out[plug.id] = f'expected one .wasm, found {built}'; continue
        shutil.copyfile(os.path.join(target, 'wasm32-unknown-unknown', 'release', built[0]), plug.wasm_path())
        out[plug.id] = f'built {plug.m["wasm"]} ({os.path.getsize(plug.wasm_path())} bytes)'
    for k, v in out.items():
        log(f'  {k}: {v}')
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    sub.add_parser('check').add_argument('id', nargs='?')
    sub.add_parser('build').add_argument('id', nargs='?')
    sub.add_parser('on').add_argument('id')
    sub.add_parser('off').add_argument('id')
    fo = sub.add_parser('folders')
    fo.add_argument('--add'); fo.add_argument('--remove')
    r = sub.add_parser('run')
    r.add_argument('id'); r.add_argument('input'); r.add_argument('output', nargs='?')
    r.add_argument('--param', action='append', default=[], help='name=value (JSON value, or text)')
    a = ap.parse_args(argv)
    if a.cmd == 'list':
        for p in discover().values():
            s = p.summary()
            print(f"{s['id']:<24} {s['kind'] or '?':<10} {s['version'] or '?':<8} {'on ' if s['enabled'] else 'off'} {s['source']:<8}"
                  f" python={s['python']} wasm={s['wasm']}{'  PROBLEMS' if s['problems'] else ''}  {s['name'] or ''}")
        return 0
    if a.cmd in ('on', 'off'):
        s = set_enabled(a.id, a.cmd == 'on')
        print(f"{s['id']} is {'on' if s['enabled'] else 'off'} ({state_path()})")
        return 0
    if a.cmd == 'folders':
        if a.add:
            r = add_folder(a.add)
            print(f"added {r['path']}: {', '.join(r['plugins'])} (turned off until you turn each on)")
        if a.remove:
            remove_folder(a.remove)
            print(f'removed {a.remove}')
        for f in folders():
            print(f"{f['path']}{'' if f['exists'] else '  (missing)'}: {', '.join(f['plugins']) or 'no plugins'}")
        return 0
    if a.cmd == 'check':
        bad = 0
        for p in ([get(a.id)] if a.id else discover().values()):
            for msg in p.problems():
                print(f'{p.id}: {msg}'); bad += 1
        print('no problems' if not bad else f'{bad} problem(s)')
        return 1 if bad else 0
    if a.cmd == 'build':
        res = build(a.id)
        return 1 if any(not v.startswith('built') for v in res.values()) else 0
    import soundfile as sf
    plug = get(a.id)
    vals = {}
    for kv in a.param:
        k, _, v = kv.partition('=')
        try:
            vals[k] = json.loads(v)
        except ValueError:
            vals[k] = v
    x, sr = sf.read(a.input, always_2d=True, dtype='float32')
    if plug.kind == 'analyzer':
        print(json.dumps(plug.analyze(x, sr, vals), indent=1))
        return 0
    if not a.output:
        ap.error('a processor needs an output file')
    sf.write(a.output, plug.process(x, sr, vals), sr, subtype='FLOAT')
    print(f'wrote {a.output}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    raise SystemExit(main())

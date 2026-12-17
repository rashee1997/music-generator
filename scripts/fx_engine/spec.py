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

"""spec.py - what a chain may say, checked before anything renders.

The library of effects (names, parameters, ranges, defaults) is data: `references/data/presets/fx/effects.json`, which a
project may override per value in `<project>/presets/fx/effects.json`. A chain is a list of effects (or the name of a
shipped or project chain preset). Every problem in a chain is reported together, with the effect it belongs to; an
unknown effect, an unknown key and an out-of-range number are errors, never silently corrected.
"""
import os

import preset_schema
import presets

COMMON_KEYS = ('mix', 'start_s', 'end_s', 'edge_ms', 'seed', 'automate', 'steps', 'modulators')
# A key input on any effect (routing graph, render_plan.py): `sidechain` names a part or a bus, `sidechain_db` is how far
# a non-dynamics effect's wet ducks under it. The names are checked by the routing (render_plan.key_problems).
SIDECHAIN_KEYS = ('sidechain', 'sidechain_db')


def _sidechain_problems(label, item):
    out = []
    k = item.get('sidechain')
    if k is not None and (not isinstance(k, str) or not k.strip()):
        out.append(f'{label}: sidechain is the name of a part or a bus')
    d = item.get('sidechain_db')
    if d is not None:
        if not _is_number(d) or not (-40.0 <= float(d) <= 0.0):
            out.append(f'{label}: sidechain_db is -40..0')
        elif k is None:
            out.append(f'{label}: sidechain_db needs a sidechain')
    return out


def library():
    """The effect library, merged with any project override and with every installed processor plugin as
    `plugin:<id>` (scripts/plugin_host.py, docs/PLUGINS.md)."""
    lib = presets.load('fx').get('effects')
    if not lib or 'effects' not in lib:
        raise ValueError('the effect library references/data/presets/fx/effects.json is missing or has no "effects"')
    import plugin_host
    extra = plugin_host.effect_entries()
    return dict(lib, effects={**lib['effects'], **extra}) if extra else lib


def effect_names():
    return sorted(library()['effects'])


def register_fields():
    """Declare the fx chain's fields (for the AI guides): `chain`, `character`, and each effect type with its params."""
    rows = [dict(path='chain', type='array', doc='effects in order, each {type, mix, its parameters}'),
            dict(path='character', type='string', doc='one sentence on the chain and why')]
    for t, e in sorted(library()['effects'].items()):
        for k, m in sorted((e.get('params') or {}).items()):
            m = m if isinstance(m, dict) else {}
            rows.append(dict(path=f'{t}.{k}', type=m.get('type') or 'number', range=[m.get('min'), m.get('max')] if m.get('min') is not None else None,
                             default=m.get('default'), unit=m.get('unit'), doc=m.get('text') or ''))
    preset_schema.register_fields('fx', rows)


def _is_number(v):
    return preset_schema.num(v)


def _check_value(label, meta, value):
    """None when `value` is fine for `meta`, else a sentence."""
    if value is None:
        return None if meta.get('default') is None else f'{label}: none is not allowed (default {meta.get("default")!r})'
    if 'choices' in meta:
        return None if value in meta['choices'] else f'{label}: {value!r} is not one of {meta["choices"]}'
    if meta.get('type') == 'object':
        return None if isinstance(value, dict) else f'{label}: expected an object'
    if meta.get('type') == 'list':
        if not isinstance(value, (list, tuple)) or not value:
            return f'{label}: expected a non-empty list of numbers'
        for item in value:
            if not _is_number(item):
                return f'{label}: {item!r} is not a number'
            if meta.get('min') is not None and float(item) < float(meta['min']) or meta.get('max') is not None and float(item) > float(meta['max']):
                return f'{label}: {item} is outside {meta.get("min")}..{meta.get("max")}'
        return None
    if meta.get('type') == 'string':
        return None if isinstance(value, str) and value else f'{label}: expected a non-empty string'
    if not _is_number(value):
        return f'{label}: expected a number, got {value!r}'
    lo, hi = meta.get('min'), meta.get('max')
    if lo is not None and float(value) < float(lo):
        return f'{label}: {value} is below the minimum {lo}{meta.get("unit", "") and " " + meta["unit"]}'
    if hi is not None and float(value) > float(hi):
        return f'{label}: {value} is above the maximum {hi}{meta.get("unit", "") and " " + meta["unit"]}'
    if isinstance(meta.get('default'), int) and not isinstance(meta.get('default'), bool) and float(value) != int(value):
        return f'{label}: {value} must be a whole number'
    return None


def _recipe(i, item, depth):
    """A recipe: {"chain": name, "start_s": a, "end_s": b, "mix": m?}. The chain preset's effects carry `from` and `to` (fractions of
    the span, 0 and 1 by default) or `at` (a start only, for a timed effect); they become real times inside [start_s, end_s].
    `mix` scales every effect's own mix. Returns (effects, problems)."""
    if depth:
        return [], [f'fx[{i}]: a recipe inside a named chain is not followed: write its effects out']
    unknown = sorted(set(item) - {'chain', 'start_s', 'end_s', 'mix'})
    if unknown:
        return [], [f'fx[{i}] recipe: unknown key(s) {unknown}; a recipe takes chain, start_s, end_s and mix']
    a, b = item.get('start_s'), item.get('end_s')
    if not (_is_number(a) and _is_number(b)) or float(b) <= float(a):
        return [], [f'fx[{i}] recipe "{item["chain"]}": needs numbers start_s < end_s (the span its fractions are placed in)']
    preset = presets.exact('fx', item['chain'])
    if not preset or not isinstance(preset.get('chain'), list):
        known = sorted(k for k, v in presets.load('fx').items() if isinstance(v, dict) and 'chain' in v)
        return [], [f'fx[{i}]: no chain preset "{item["chain"]}". Known: {known}']
    span, out, problems = float(b) - float(a), [], []
    for j, e in enumerate(preset['chain']):
        if not isinstance(e, dict):
            problems.append(f'recipe "{item["chain"]}"[{j}]: an effect is an object with a "type"')
            continue
        e = dict(e)
        frm, to, at = e.pop('from', None), e.pop('to', None), e.pop('at', None)
        if at is not None:
            e['start_s'] = round(float(a) + float(at) * span, 4)
        else:
            e['start_s'] = round(float(a) + float(0.0 if frm is None else frm) * span, 4)
            e['end_s'] = round(float(a) + float(1.0 if to is None else to) * span, 4)
        if item.get('mix') is not None:
            e['mix'] = round(float(e.get('mix', 1.0)) * float(item['mix']), 4)
        out.append(e)
    return out, problems


def _flatten(chain, depth=0):
    """Expand named chains: [effect dict | chain name]. Returns (items, problems). One level of naming only."""
    if isinstance(chain, str):
        chain = [chain]
    if not isinstance(chain, (list, tuple)):
        return [], ['an fx chain is a list of effects or the name of a chain preset']
    items, problems = [], []
    for i, item in enumerate(chain):
        if isinstance(item, str):
            if depth:
                problems.append(f'fx[{i}]: a named chain inside a named chain ("{item}") is not followed: write its effects out')
                continue
            preset = presets.exact('fx', item)
            if not preset or not isinstance(preset.get('chain'), list):
                known = sorted(k for k, v in presets.load('fx').items() if isinstance(v, dict) and 'chain' in v)
                problems.append(f'fx[{i}]: no chain preset "{item}". Known: {known}')
                continue
            sub, sub_problems = _flatten(preset['chain'], depth + 1)
            items += sub
            problems += [f'chain "{item}": {p}' for p in sub_problems]
        elif isinstance(item, dict) and 'chain' in item:
            exp, exp_problems = _recipe(i, item, depth)
            items += exp
            problems += exp_problems
        elif isinstance(item, dict):
            items.append(item)
        else:
            problems.append(f'fx[{i}]: an effect is an object with a "type", got {item!r}')
    return items, problems


def _automation_problems(label, entry, metas, auto):
    """Problems of an `automate` block: numeric parameters only, every value inside the parameter's range. Any effect
    takes one: an effect marked automatable in the library moves smoothly, the rest run in cross-faded slices.
    `params.<name>` moves a value of a pedalboard or external (VST3, AU) plugin; its range is the plugin's own."""
    if auto is None:
        return []
    if not isinstance(auto, dict):
        return [f'{label}: "automate" is an object {{param: keyframes}}']
    out = []
    for key, spec_ in auto.items():
        if isinstance(key, str) and key.startswith('params.') and isinstance(metas.get('params'), dict):
            if automation_points(spec_) is None:
                out.append(f'{label} automate "{key}": write {{"from": a, "to": b, "curve": "linear|exp"}} or keyframes [[0, a], [1, b]]')
            continue
        meta = metas.get(key)
        if meta is None or key in COMMON_KEYS or 'min' not in meta:
            out.append(f'{label} automate "{key}": not a numeric parameter of this effect')
            continue
        if entry.get('automatable_params') is not None and key not in entry['automatable_params']:
            out.append(f'{label} automate "{key}": this plugin moves only {", ".join(entry["automatable_params"])}')
            continue
        pts = automation_points(spec_)
        if pts is None:
            out.append(f'{label} automate "{key}": write {{"from": a, "to": b, "curve": "linear|exp"}} or keyframes [[0, a], [1, b]]')
            continue
        for _t, v in pts:
            msg = _check_value(f'{label} automate "{key}"', meta, v)
            if msg:
                out.append(msg)
    return out


def automation_points(spec_):
    """[(fraction, value), ...] sorted, or None when the block is not understood."""
    try:
        if isinstance(spec_, dict):
            if set(spec_) - {'from', 'to', 'curve'} or 'from' not in spec_ or 'to' not in spec_ or spec_.get('curve', 'linear') not in ('linear', 'exp'):
                return None
            return [(0.0, float(spec_['from'])), (1.0, float(spec_['to']))]
        pts = sorted((float(t), float(v)) for t, v in spec_)
        if len(pts) < 2 or pts[0][0] < 0.0 or pts[-1][0] > 1.0:
            return None
        return pts
    except (TypeError, ValueError):
        return None


def _why_unknown(kind):
    """Why a chain entry is no effect: a plugin that is installed but switched off, or has problems, says so."""
    if isinstance(kind, str) and kind.startswith('plugin:'):
        try:
            import plugin_host
            plug = plugin_host.discover().get(kind[len('plugin:'):])
        except Exception:                                                  # noqa: BLE001 - the plain message will do
            plug = None
        if plug is not None and not plug.enabled:
            return f'effect {kind!r} is a plugin that is turned off in the plugin manager; turn it on, or take it out of the chain'
        if plug is not None and plug.kind != 'processor':
            return f'effect {kind!r} is a plugin of kind {plug.kind}, not a processor'
        if plug is not None and plug.problems():
            return f'effect {kind!r} is a plugin with problems: {"; ".join(plug.problems())}'
    return f'unknown effect {kind!r}. Known: {effect_names()}'


def normalise(chain):
    """([ {'type', 'params': {every parameter with its value}} ], [problems]). A chain with problems still returns what could
    be read, so a caller can show every error at once; `resolve` is the strict form."""
    lib = library()
    items, problems = _flatten(chain)
    out = []
    for i, item in enumerate(items):
        kind = item.get('type')
        label = f'fx[{i}] {kind!r}'
        if isinstance(kind, str) and kind.lower() in ('multiband', 'mid_side', 'layer', 'spectral_split'):
            continue
        entry = lib['effects'].get(kind) if isinstance(kind, str) else None
        if entry is None:
            problems.append(f'fx[{i}]: {_why_unknown(kind)}')
            continue
        metas = dict(lib.get('common') or {})
        metas.update(entry.get('params') or {})
        unknown = sorted(set(item) - set(metas) - {'type', 'modulators'} - set(SIDECHAIN_KEYS))
        if unknown:
            problems.append(f'{label}: unknown key(s) {unknown}. Known: {sorted(metas)}')
        problems += _sidechain_problems(label, item)
        values = {}
        for key, meta in metas.items():
            v = item.get(key, meta.get('default'))
            msg = _check_value(f'{label} {key}', meta, v)
            if msg:
                problems.append(msg)
            values[key] = v
        problems += _automation_problems(label, entry, metas, values.get('automate'))
        s, e = values.get('start_s'), values.get('end_s')
        if _is_number(s) and _is_number(e) and float(e) <= float(s):
            problems.append(f'{label}: end_s ({e}) must be after start_s ({s})')
        if kind == 'pedalboard' and not values.get('plugin'):
            problems.append(f'{label}: "plugin" is required')
        if kind in ('vst3', 'clap'):
            problems += _plugin_ref_problems(label, kind, values)
        if kind == 'external':
            path = values.get('path')
            if not path:
                problems.append(f'{label}: "path" is required')
            elif not os.path.isfile(str(path)):
                problems.append(f'{label}: the plugin file {path!r} does not exist')
        out.append(dict(type=kind, params=values))
    return out, problems


def _plugin_ref_problems(label, kind, values):
    """A `vst3` / `clap` entry names a catalog plugin (`plugin`) or a file (`path`), one of them."""
    ref, path = values.get('plugin'), values.get('path')
    if bool(ref) == bool(path):
        return [f'{label}: give "plugin" (a catalog id, python scripts/plugin_fetch.py list) or "path", one of them']
    if path:
        return [] if os.path.exists(os.path.expanduser(str(path))) else [f'{label}: the plugin {path!r} does not exist']
    import plugin_fetch
    pid, _bundle = plugin_fetch.split_ref(ref)
    if pid not in plugin_fetch.entries():
        return [f'{label}: {ref!r} is not in the plugin catalog (python scripts/plugin_fetch.py list)']
    if kind not in (plugin_fetch.entries()[pid].get('bundles') or {}):
        return [f'{label}: {ref!r} has no {kind.upper()} build']
    return []


def problems(chain):
    """Every problem of a chain (empty = good), including a Pedalboard plugin that rejects its arguments."""
    norm, found = normalise(chain)
    if not found:
        from . import host
        for i, e in enumerate(norm):
            if e['type'] == 'pedalboard':
                try:
                    host.build_pedalboard(e['params']['plugin'], e['params']['params'])
                except Exception as exc:
                    found.append(f'fx[{i}] pedalboard {e["params"]["plugin"]}: {type(exc).__name__}: {exc}')
    return found


def resolve(chain):
    """The normalised chain, or ValueError listing every problem."""
    found = problems(chain)
    if found:
        raise ValueError('fx chain: ' + ' | '.join(found))
    return normalise(chain)[0]


def library_problems(registered=()):
    """What is wrong with the effect library itself (empty = good): a default outside its own range or choices, a range with
    min above max, an effect with no character, a common key an effect redefines with a different meaning of "type", and (when
    `registered` is given) an effect with no function or a function with no entry."""
    lib = library()
    out = []
    for key in COMMON_KEYS:
        if key == 'modulators':                  # read off the step itself (fx_engine.render), never a library parameter
            continue
        if key not in (lib.get('common') or {}):
            out.append(f'common: missing "{key}"')
    groups = [('common', lib.get('common') or {})] + [(f'{n}', e.get('params') or {}) for n, e in lib['effects'].items()]
    for label, metas in groups:
        for key, meta in metas.items():
            where = f'{label}.{key}'
            lo, hi = meta.get('min'), meta.get('max')
            if lo is not None and hi is not None and float(lo) > float(hi):
                out.append(f'{where}: min {lo} is above max {hi}')
            if meta.get('default') is not None:
                msg = _check_value(where, meta, meta['default'])
                if msg:
                    out.append(f'{msg} (the default)')
            if 'text' not in meta:
                out.append(f'{where}: no "text" saying what it does')
    for name, entry in lib['effects'].items():
        if not entry.get('character'):
            out.append(f'{name}: no "character"')
    if registered:
        builtin = {n for n in lib['effects'] if not n.startswith('plugin:')}
        out += [f'{n}: in the library but no function in fx_engine.EFFECTS' for n in sorted(builtin - set(registered))]
        out += [f'{n}: a function in fx_engine.EFFECTS but no entry in the library' for n in sorted(set(registered) - builtin)]
    return out

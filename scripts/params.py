"""params.py - one parameter registry: every setting the mix can move, reached by one path.

The score's `automation` block (automation.py), the `modifiers` and `macros` (modifiers.py) and the page's commands
(mixer-ui/web/js/wiring/command-schema.json) all name a setting the same way. Inside the `automation` block a lane
sits under its owner, and the owner is one of:

    "<part>"          a part of the score, by name
    "bus:<name>"      an aux, group or VCA bus of the score's `buses` (render_plan.py)
    "master"          the master (the mix preset's mastering.fx chain and the master level)

and each owner takes these parameters:

    gain_db                     dB added to the level (0 = as mixed)                         part, bus, master
    pan                         balance -1..1 (a part with no spatial block)                  part
    send                        factor on the part's shared-room send, 0..2                   part
    send.<bus>                  dB added to the part's send to an aux bus (0 = as written)    part
    mute                        0 plays, 1 silences (a step lane)                             part, bus
    fx.<i>.<p>                  numeric value <p> of effect <i> of the owner's fx chain       part, bus, master
    fx.<i>.params.<name>        a value of a pedalboard / external (VST3, AU) effect          part, bus, master
    inst.macro.<name>           a macro (0..1) of the part's synth: instrument, per note      part
    inst.<path>                 any numeric key of the part's synth: preset, per note         part

The full path joins owner and parameter, so one string names a setting anywhere (the command layer and the agent
use it): `part.<name>.<param>`, `bus.<name>.<param>`, `master.<param>`. `fx.<i>.<p>` stays the short form inside a
part's block, as before.

Every effect of the library can be automated now. Effects marked `automatable` in the library run their moves
smoothly as before; the rest run in cross-faded slices (more slices for denser lanes), which `smooth: false` in a
catalog row says. Effects that are themselves a gesture over their range (a tape stop, a riser sweep, a stutter, a
freeze, a doppler pass, a pitch glide) restart that gesture in each slice; the catalog row says so, and the
render-budget rows (render_budget.py) mention it. Nothing here is a taste rule: a lane inside a parameter's own
range is always allowed.

Run it to see every setting a score can move:

    python scripts/params.py list projects/<p>/score.json [--mix projects/<p>/mix.json]
"""
import json
import math
import re
import sys

OWNER_BUS = 'bus:'
MASTER = 'master'
PART_BASE = {                  # name: (low, high, neutral, unit)
    'gain_db': (-60.0, 12.0, 0.0, 'dB'),
    'pan': (-1.0, 1.0, 0.0, ''),
    'send': (0.0, 2.0, 1.0, 'x'),
    'mute': (0.0, 1.0, 0.0, 'on'),
}
BUS_BASE = {'gain_db': PART_BASE['gain_db'], 'mute': PART_BASE['mute']}
MASTER_BASE = {'gain_db': PART_BASE['gain_db']}
SEND_RANGE = (-60.0, 12.0, 0.0, 'dB')
MACRO_RANGE = (0.0, 1.0, None, '')
# effects that are a gesture over their range: automating them restarts the gesture in each slice
EVENT_EFFECTS = ('tape_stop', 'pitch_glide', 'doppler', 'stutter', 'freeze', 'filter_sweep')
FX_RE = re.compile(r'^fx\.(\d+)\.([A-Za-z_][A-Za-z0-9_]*)$')
FX_NESTED_RE = re.compile(r'^fx\.(\d+)\.params\.([^.\s]+)$')
SEND_RE = re.compile(r'^send\.(.+)$')
INST_RE = re.compile(r'^inst\.([A-Za-z0-9_.]+)$')
TIMING_KEYS = ('mix', 'start_s', 'end_s', 'edge_ms', 'seed', 'automate', 'steps', 'modulators')


# ------------------------------------------------------------------------------------------------ owners and paths
def owner(key):
    """('part', name) | ('bus', name) | ('master', None) for a key of the automation block."""
    key = str(key)
    if key == MASTER:
        return 'master', None
    if key.startswith(OWNER_BUS):
        return 'bus', key[len(OWNER_BUS):]
    return 'part', key


def owner_key(kind, name=None):
    return MASTER if kind == 'master' else (OWNER_BUS + str(name) if kind == 'bus' else str(name))


def join(key, param):
    """The full path of a lane: part.<name>.<param>, bus.<name>.<param> or master.<param>."""
    kind, name = owner(key)
    return f'master.{param}' if kind == 'master' else f'{kind}.{name}.{param}'


_PARAM_START = re.compile(r'\.(gain_db|pan|send|mute|fx|inst)(\.|$)')


def split(path, names=None):
    """(automation-block key, param) of a full path. `names` (part or bus names) settle a name with dots in it;
    without them the name ends before the first parameter word. Raises ValueError."""
    path = str(path)
    if path.startswith('master.'):
        return MASTER, path[len('master.'):]
    for kind in ('part', 'bus'):
        pre = kind + '.'
        if not path.startswith(pre):
            continue
        rest = path[len(pre):]
        if names:
            hits = [n for n in names if rest.startswith(str(n) + '.')]
            if hits:
                n = max(hits, key=len)
                return owner_key(kind, n), rest[len(n) + 1:]
        m = _PARAM_START.search(rest)
        if not m:
            break
        return owner_key(kind, rest[:m.start()]), rest[m.start() + 1:]
    raise ValueError(f'"{path}": a path is part.<name>.<param>, bus.<name>.<param> or master.<param>')


# ------------------------------------------------------------------------------------------------ ranges
def _fx_entry(kind):
    try:
        from fx_engine import spec as fxspec
        return fxspec.library()['effects'].get(kind), True
    except Exception:                       # no library to read: the render checks the chain itself
        return None, False


def fx_info(chain, index, name, nested=False):
    """(info dict | None, problem | None) of value `name` of effect `index` of a chain. `nested` names a key inside
    the effect's `params` object (pedalboard and external plugins)."""
    chain = list(chain or [])
    if not nested and name == 'mix':
        return None, '"mix" is not a lane: an effect\'s dry/wet is part of its sound, set it in the chain'
    if not nested and name in TIMING_KEYS:
        return None, f'"{name}" is a timing key of the effect, not a lane'
    if not 0 <= index < len(chain):
        return None, f'the fx chain has {len(chain)} effect(s); there is no fx[{index}]'
    item = chain[index]
    if not isinstance(item, dict) or 'type' not in item:
        return None, f'fx[{index}] is a named chain or recipe; automate one effect written as {{"type": ...}}'
    kind = str(item['type'])
    entry, have_lib = _fx_entry(kind)
    if entry is None:
        if not have_lib:
            return dict(low=None, high=None, neutral=None, unit='', smooth=False, effect=kind), None
        return None, f'fx[{index}] "{kind}" is not in the effect library'
    smooth = bool(entry.get('automatable'))
    note = 'restarts its gesture in each slice' if kind in EVENT_EFFECTS else None
    if nested:
        if kind not in ('pedalboard', 'external'):
            return None, f'fx[{index}] "{kind}" has no plugin values; write fx.{index}.<name>'
        cur = (item.get('params') or {}).get(name)
        if cur is not None and not isinstance(cur, (int, float)):
            return None, f'"{name}" of fx[{index}] is not a number'
        return dict(low=None, high=None, neutral=cur, unit='', smooth=False, effect=kind, plugin=True, note=note), None
    meta = (entry.get('params') or {}).get(name)
    if not isinstance(meta, dict) or 'min' not in meta:
        return None, f'"{name}" is not a numeric value of {kind}'
    if entry.get('automatable_params') is not None and name not in entry['automatable_params']:
        return None, f'"{name}" of {kind} cannot move (it moves {", ".join(entry["automatable_params"]) or "nothing"})'
    cur = item.get(name, meta.get('default'))
    return dict(low=float(meta['min']), high=float(meta['max']), neutral=cur if isinstance(cur, (int, float)) else None,
                unit=str(meta.get('unit') or ''), smooth=smooth, effect=kind, note=note), None


def info(key, param, chain=None, buses=None):
    """What lane `param` of owner `key` is: {low, high, neutral, unit, smooth, ...}. `chain` is the owner's fx chain
    (None: an fx lane is checked for its form only); `buses` the score's bus names (None: send.<bus> is checked for
    its form only). Raises ValueError with what is wrong."""
    kind, _name = owner(key)
    param = str(param)
    base = PART_BASE if kind == 'part' else BUS_BASE if kind == 'bus' else MASTER_BASE
    if param in base:
        lo, hi, neutral, unit = base[param]
        return dict(low=lo, high=hi, neutral=neutral, unit=unit, smooth=True, step=param == 'mute')
    m = FX_RE.match(param) or FX_NESTED_RE.match(param)
    if m:
        if chain is None:
            return dict(low=None, high=None, neutral=None, unit='', smooth=False)
        got, msg = fx_info(chain, int(m.group(1)), m.group(2), nested=bool(FX_NESTED_RE.match(param)))
        if msg:
            raise ValueError(msg)
        return got
    if kind == 'part':
        m = SEND_RE.match(param)
        if m:
            if buses is not None and m.group(1) not in buses:
                raise ValueError(f'"{m.group(1)}" is not an aux bus of the score')
            lo, hi, neutral, unit = SEND_RANGE
            return dict(low=lo, high=hi, neutral=neutral, unit=unit, smooth=True)
        m = INST_RE.match(param)
        if m:
            if m.group(1).startswith('macro.'):
                lo, hi, neutral, unit = MACRO_RANGE
                return dict(low=lo, high=hi, neutral=neutral, unit=unit, smooth=False, per_note=True)
            return dict(low=None, high=None, neutral=None, unit='', smooth=False, per_note=True)
    allowed = ', '.join(list(base) + (['send.<bus>', 'fx.<i>.<value>', 'fx.<i>.params.<name>', 'inst.<key>']
                                      if kind == 'part' else ['fx.<i>.<value>', 'fx.<i>.params.<name>']))
    raise ValueError(f'"{param}" is not a setting of {"the master" if kind == "master" else kind + " " + str(_name)} ({allowed})')


def known(key, param):
    """True when `param` has the form of a setting of owner `key` (no chain or bus check)."""
    try:
        info(key, param)
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------------------------------------ the catalog
def _chain_rows(key, chain, rows):
    for i, item in enumerate(chain or []):
        if not isinstance(item, dict) or 'type' not in item:
            continue
        kind = str(item['type'])
        entry, _have = _fx_entry(kind)
        names = []
        if kind in ('pedalboard', 'external'):
            names = [(f'fx.{i}.params.{n}', n, True) for n, v in (item.get('params') or {}).items()
                     if isinstance(v, (int, float)) and not isinstance(v, bool)]
        elif entry:
            names = [(f'fx.{i}.{n}', n, False) for n, meta in (entry.get('params') or {}).items()
                     if isinstance(meta, dict) and 'min' in meta and n not in TIMING_KEYS]
        for param, n, nested in names:
            got, msg = fx_info(chain, i, n, nested=nested)
            if got:
                rows.append(dict(path=join(key, param), owner=key, param=param, label=f'{kind.replace("_", " ")} {n}', **got))


def catalog(score, chain_of=None):
    """Every setting the score can move, one row each: {path, owner, param, label, low, high, neutral, unit, smooth}.
    `chain_of(owner_key)` returns that owner's fx chain (the mix preset's); without it the score's own `fx` keys are
    read (a part's `fx`, a bus's `fx`, `mix.master_fx`)."""
    rows = []
    tracks = [t for t in score.get('tracks') or [] if isinstance(t, dict)]
    buses = [b for b in score.get('buses') or [] if isinstance(b, dict)]
    aux = [str(b.get('name')) for b in buses if b.get('kind') == 'aux']

    def chain(key, fallback):
        if chain_of is not None:
            try:
                return chain_of(key) or []
            except Exception:
                return []
        return fallback or []
    for t in tracks:
        key = str(t.get('name') or t.get('instrument'))
        for p, (lo, hi, n, u) in PART_BASE.items():
            rows.append(dict(path=join(key, p), owner=key, param=p, label=p, low=lo, high=hi, neutral=n, unit=u, smooth=True))
        for b in aux:
            lo, hi, n, u = SEND_RANGE
            rows.append(dict(path=join(key, f'send.{b}'), owner=key, param=f'send.{b}', label=f'send to {b}',
                             low=lo, high=hi, neutral=n, unit=u, smooth=True))
        _chain_rows(key, chain(key, t.get('fx')), rows)
        if str(t.get('instrument', '')).startswith('synth:'):
            rows.append(dict(path=join(key, 'inst.macro.<name>'), owner=key, param='inst.macro.<name>',
                             label='instrument macro (per note)', low=0.0, high=1.0, neutral=None, unit='',
                             smooth=False, per_note=True))
    for b in buses:
        key = owner_key('bus', b.get('name'))
        for p, (lo, hi, n, u) in BUS_BASE.items():
            rows.append(dict(path=join(key, p), owner=key, param=p, label=p, low=lo, high=hi, neutral=n, unit=u, smooth=True))
        _chain_rows(key, chain(key, b.get('fx')), rows)
    lo, hi, n, u = MASTER_BASE['gain_db']
    rows.append(dict(path='master.gain_db', owner=MASTER, param='gain_db', label='master level', low=lo, high=hi,
                     neutral=n, unit=u, smooth=True))
    _chain_rows(MASTER, chain(MASTER, ((score.get('mix') or {}).get('master_fx'))), rows)
    return rows


# ------------------------------------------------------------------------------------------------ helpers the mix uses
def lane_value(points, beat):
    """A beat lane [[beat, value, shape], ...] at `beat` (sorted points)."""
    import automation
    import numpy as np
    return float(automation.curve(points, np.asarray([float(beat)]))[0])


def inst_lanes(score, name):
    """{param: [(beat, value, shape)]} of the part's inst.* lanes, or {}."""
    block = ((score.get('automation') or {}).get(str(name))) or {}
    if not any(str(k).startswith('inst.') for k in block):
        return {}
    import automation
    return {k: v for k, v in automation.lanes({'automation': {str(name): block}, 'plan': score.get('plan'),
                                              'ts': score.get('ts'), 'meter_plan': score.get('meter_plan'),
                                              'tracks': score.get('tracks')}).get(str(name), {}).items()
            if k.startswith('inst.')}


def with_inst_lanes(tr, score, name):
    """The track with its inst.* lanes attached as `_inst_lanes` (beats), or the track itself when it has none."""
    try:
        lanes = inst_lanes(score, name)
    except (TypeError, ValueError):
        return tr
    if not lanes:
        return tr
    return dict(tr, _inst_lanes={k: [list(p) for p in v] for k, v in lanes.items()})


def preset_with(p, overrides):
    """A synth preset with per-note overrides {"macro.<name>": 0..1, "<dotted.key>": number} applied (a copy)."""
    import copy
    if not overrides:
        return p
    p = copy.deepcopy(p)
    for path, v in overrides.items():
        parts = str(path).split('.')
        if parts[0] == 'macro' and len(parts) == 2:
            for mc in p.get('macros') or []:
                if isinstance(mc, dict) and mc.get('name') == parts[1]:
                    mc['value'] = float(min(1.0, max(0.0, v)))
            continue
        cur = p
        try:
            for k in parts[:-1]:
                cur = cur[int(k)] if isinstance(cur, list) else cur.setdefault(k, {})
            if isinstance(cur, list):
                cur[int(parts[-1])] = float(v)
            else:
                cur[parts[-1]] = float(v)
        except (KeyError, ValueError, TypeError, IndexError):
            continue
    if any(str(k).startswith('macro.') for k in overrides):
        from instrument_engine import shaping
        p = shaping.resolve_macros(p)
    return p


def finite(v):
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2 or argv[0] != 'list':
        print(__doc__)
        return 2
    with open(argv[1], encoding='utf-8') as fh:
        score = json.load(fh)
    chain_of = None
    if '--mix' in argv:
        with open(argv[argv.index('--mix') + 1], encoding='utf-8') as fh:
            mix = json.load(fh)
        per = mix.get('tracks') or {}
        buses = {owner_key('bus', b.get('name')): b.get('fx') for b in score.get('buses') or [] if isinstance(b, dict)}

        def chain_of(key):
            if key == MASTER:
                return (mix.get('mastering') or {}).get('fx') or []
            if key in buses:
                return buses[key] or []
            return (per.get(key) or {}).get('fx') or []
    for r in catalog(score, chain_of):
        rng = '' if r['low'] is None else f'{r["low"]:g}..{r["high"]:g} {r["unit"]}'.rstrip()
        extra = '' if r.get('smooth') else '  (sliced)'
        print(f'{r["path"]:<48} {rng}{extra}{"  - " + r["note"] if r.get("note") else ""}')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, __import__('os').path.dirname(__file__))
    sys.exit(main())

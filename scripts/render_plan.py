"""Buses, submix groups and VCAs: the one render plan the mix follows.

A score may carry two top-level blocks next to `modifiers` and `macros` (modifiers.py):

    "buses": [
      {"name": "Plate", "kind": "aux", "room": "plate", "fx": [...], "gain_db": -3},
      {"name": "Drums", "kind": "submix", "fx": [...], "gain_db": 0, "out": "master"},
      {"name": "Strings", "kind": "vca", "gain_db": -2}
    ],
    "routing": {
      "kick":  {"out": "Drums"},
      "snare": {"out": "Drums", "sends": [{"bus": "Plate", "level_db": -12}]},
      "viola": {"vca": "Strings", "sends": [{"bus": "Plate", "level_db": -18, "pre": true}]},
      "rain":  {"duck": {"by": "kick", "db": -8}},
      "wind":  {"duck": false}
    }

`duck` is the part's sidechain: ducked by another part's level by up to `db` (-40..0), or false for no ducking (the
mix's automatic bed duck under the drums included). It takes the place of `duck_by` and `duck_db` in the mix preset.

Kinds:

    aux     an effect return: parts send to it (each at its own level, after the part's fader, or before it with
            `pre`), it runs its `room` (a space or room preset, the same reverb as the shared room) and then its `fx`
            chain, and its output goes to `out`.
    submix  a group: parts whose `out` names it are summed into it instead of the master, through its `fx` chain
            and its level to its own `out` (the master or another submix).
    vca     no audio of its own: its level and mute scale every part (and nested VCA) assigned to it, sends after
            the fader included, as moving each member's fader by the same amount would.

`out` is "master" (the default) or a submix. `gain_db` is -60..12 and `mute` silences a bus (for a VCA, its
members). Names are unique, and "master" and "room" are kept for the master and for the shared room, which stays as
it is: every part's room `send` still feeds the one shared room. There is no limit on the number of buses: each
bus with effects is one more pass over the length of the piece, which the render-budget rows (render_budget.py)
count and warn about, and never refuse.

A bus moves like a part: the score's `automation` block takes "bus:<name>" with gain_db, mute and fx.<i>.<p> lanes,
and a part's `send.<bus>` lane rides its send to an aux bus in dB (params.py). `run` plays them through `lanes`.

The plan is compiled once per mix (`compile_plan`) and run on the finished part signals (`run`): sums, levels and
sends here, effects through the callable the mix hands in, so this module needs numpy only. The page folds the same
levels into each part's preview (mixer-ui/web/js/routing.js); the bus effects and the aux returns are heard in a
render.
"""
import math

import numpy as np

KINDS = ('aux', 'submix', 'vca')
RESERVED = ('master', 'room')
MAX_BUSES = 8                     # the console's first page; more buses are allowed and cost a render pass each (render_budget.py)
# the built-in rooms an aux bus can run (mix_engine/core.py ROOMS); a space preset's name works too
AUX_ROOMS = ('dry', 'studio', 'room_warm', 'chamber', 'plate', 'hall', 'forest_canopy', 'large_hall', 'cathedral', 'cave')
GAIN_RANGE = (-60.0, 12.0)


def _db(v):
    return 10.0 ** (float(v) / 20.0)


def _num(v, name, lo, hi, default):
    x = float(default if v is None else v)
    if not (math.isfinite(x) and lo <= x <= hi):
        raise ValueError(f'{name} is {lo:g}..{hi:g}')
    return x


def clean_bus(b):
    """One bus with its defaults filled in. Raises ValueError with what is wrong."""
    if not isinstance(b, dict):
        raise ValueError('a bus is an object {name, kind, gain_db, out, fx}')
    name = str(b.get('name') or '').strip()
    if not name:
        raise ValueError('a bus needs a name')
    if name.lower() in RESERVED:
        raise ValueError(f'"{name}" is kept for the {name.lower()}')
    kind = b.get('kind') or 'submix'
    if kind not in KINDS:
        raise ValueError(f'kind "{kind}" is not one of {", ".join(KINDS)}')
    out = dict(name=name, kind=kind, gain_db=_num(b.get('gain_db'), 'gain_db', *GAIN_RANGE, 0.0), mute=bool(b.get('mute', False)))
    if kind == 'vca':
        if b.get('vca') is not None:
            out['vca'] = str(b['vca'])
        return out
    out['out'] = str(b.get('out') or 'master')
    fx = b.get('fx') or []
    if not isinstance(fx, list):
        raise ValueError('fx is a list of effects')
    out['fx'] = fx
    if kind == 'aux' and b.get('room'):
        if not isinstance(b['room'], str):
            raise ValueError('room is the name of a room or a space preset')
        out['room'] = b['room']
    return out


def _names(score):
    return [str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or [] if isinstance(t, dict)]


def problems(score, track_names=None):
    """Everything wrong with the score's `buses` and `routing` blocks, as sentences (empty = good)."""
    out = []
    names = set(track_names if track_names is not None else _names(score))
    raw = score.get('buses')
    buses = {}
    if raw is not None:
        if not isinstance(raw, list):
            return ['buses: a list of {name, kind, ...}']
        for i, b in enumerate(raw):
            try:
                c = clean_bus(b)
            except (TypeError, ValueError) as exc:
                out.append(f'buses[{i}]: {exc}')
                continue
            if c['name'] in buses:
                out.append(f'buses[{i}]: the name "{c["name"]}" is used twice')
                continue
            if c['name'] in names:
                out.append(f'buses[{i}]: "{c["name"]}" is already the name of a part')
                continue
            buses[c['name']] = c
    for name, b in buses.items():
        if b['kind'] == 'vca':
            if 'vca' in b and (b['vca'] not in buses or buses[b['vca']]['kind'] != 'vca'):
                out.append(f'bus "{name}": vca "{b["vca"]}" is not a VCA')
        elif b['out'] != 'master' and (b['out'] not in buses or buses[b['out']]['kind'] != 'submix'):
            out.append(f'bus "{name}": out "{b["out"]}" is not the master or a submix')
    out += [f'bus "{n}": its output comes back to itself' for n in _cycles(buses)]
    routing = score.get('routing')
    if routing is not None:
        if not isinstance(routing, dict):
            out.append('routing: an object {part: {out, vca, sends}}')
            routing = {}
        for tname, r in routing.items():
            where = f'routing.{tname}'
            if names and str(tname) not in names:
                out.append(f'{where}: not a part of the score')
                continue
            if not isinstance(r, dict):
                out.append(f'{where}: an object {{out, vca, sends}}')
                continue
            o = r.get('out')
            if o not in (None, 'master') and (o not in buses or buses[o]['kind'] != 'submix'):
                out.append(f'{where}: out "{o}" is not the master or a submix')
            v = r.get('vca')
            if v is not None and (v not in buses or buses[v]['kind'] != 'vca'):
                out.append(f'{where}: vca "{v}" is not a VCA')
            duck = r.get('duck')
            if duck is not None and duck is not False:
                if not isinstance(duck, dict) or not duck.get('by'):
                    out.append(f'{where}.duck: {{by, db}} or false')
                elif duck['by'] == tname or (names and str(duck['by']) not in names):
                    out.append(f'{where}.duck: "{duck["by"]}" is not another part')
                else:
                    try:
                        _num(duck.get('db'), 'duck db', -40.0, 0.0, -6.0)
                    except (TypeError, ValueError) as exc:
                        out.append(f'{where}.duck: {exc}')
            sends = r.get('sends') or []
            if not isinstance(sends, list):
                out.append(f'{where}: sends is a list of {{bus, level_db, pre}}')
                continue
            seen = set()
            for j, s in enumerate(sends):
                if not isinstance(s, dict) or s.get('bus') not in buses or buses[s.get('bus')]['kind'] != 'aux':
                    out.append(f'{where}.sends[{j}]: bus {s.get("bus") if isinstance(s, dict) else s!r} is not an aux bus')
                    continue
                if s['bus'] in seen:
                    out.append(f'{where}.sends[{j}]: a second send to "{s["bus"]}"')
                seen.add(s['bus'])
                try:
                    _num(s.get('level_db'), 'level_db', *GAIN_RANGE, 0.0)
                except (TypeError, ValueError) as exc:
                    out.append(f'{where}.sends[{j}]: {exc}')
    return out


def _cycles(buses):
    """Names of buses whose `out` (or, for a VCA, `vca`) chain comes back to them."""
    bad = []
    for start in buses:
        seen, cur = set(), start
        while True:
            b = buses.get(cur)
            nxt = None
            if b is not None:
                nxt = b.get('vca') if b['kind'] == 'vca' else (b['out'] if b['out'] != 'master' else None)
            if nxt is None or nxt not in buses:
                break
            if nxt == start:
                bad.append(start)
                break
            if nxt in seen:
                break
            seen.add(nxt)
            cur = nxt
    return bad


class Plan:
    """The compiled routing: which parts go where, at what extra level, and the buses in the order they run."""

    def __init__(self, buses, tracks, ducks=None):
        self.ducks = ducks or {}        # {part: None (no ducking) | (by, db)}
        self.buses = buses              # {name: cleaned bus}
        self.tracks = tracks            # {part: {'out': name|'master', 'gain': linear (VCAs), 'sends': [(bus, lin, pre)]}}
        self.order = _order(buses)      # aux and submix buses, every source before the bus it feeds

    @property
    def active(self):
        """False when the plan is the plain mix: every part straight to the master and no bus."""
        return bool(self.buses)

    def apply_ducks(self, specs):
        """Write each part's sidechain choice onto its mix spec (`duck_by`/`duck_db`), where the mix reads it."""
        for part, d in self.ducks.items():
            sp = specs.get(part)
            if sp is None:
                continue
            if d is None:
                sp.pop('duck_by', None)
            else:
                sp['duck_by'], sp['duck_db'] = d

    def vca_gain(self, part):
        return self.tracks.get(part, {}).get('gain', 1.0)

    def submix_gain(self, part):
        """The level of every submix (and its mute) between the part and the master."""
        g, cur, hops = 1.0, self.tracks.get(part, {}).get('out', 'master'), 0
        while cur != 'master' and cur in self.buses and hops <= len(self.buses):
            b = self.buses[cur]
            g *= 0.0 if b['mute'] else _db(b['gain_db'])
            cur = b.get('out', 'master')
            hops += 1
        return g

    def fold_gain(self, part):
        """The part's VCA level times every submix level (and mute) on its way to the master: what the part's
        level is worth at the master when the bus effects are left out (an immersive bus places each part itself)."""
        return self.vca_gain(part) * self.submix_gain(part)

    def bus_out_gain(self, name):
        """For a bus: the level of the submixes after it on the way to the master."""
        b = self.buses[name]
        g, cur, hops = 1.0, b.get('out', 'master'), 0
        while cur != 'master' and cur in self.buses and hops <= len(self.buses):
            nb = self.buses[cur]
            g *= 0.0 if nb['mute'] else _db(nb['gain_db'])
            cur = nb.get('out', 'master')
            hops += 1
        return g

    def describe(self):
        """One line per bus for the log."""
        lines = []
        for name, b in self.buses.items():
            members = [p for p, t in self.tracks.items() if t['out'] == name] if b['kind'] == 'submix' else \
                [p for p, t in self.tracks.items() if any(s[0] == name for s in t['sends'])] if b['kind'] == 'aux' else \
                [p for p, t in self.tracks.items() if name in t.get('vcas', ())]
            extra = '' if b['kind'] == 'vca' else f' -> {b["out"]}' + (f', {len(b["fx"])} effect(s)' if b['fx'] else '') + \
                (f', room {b["room"]}' if b.get('room') else '')
            lines.append(f'{b["kind"]} "{name}" {b["gain_db"]:+.1f} dB{" (muted)" if b["mute"] else ""}{extra}: '
                         f'{", ".join(members) if members else "nothing routed"}')
        return lines


def _order(buses):
    feeds = {n: [] for n, b in buses.items() if b['kind'] != 'vca'}
    for n, b in buses.items():
        if b['kind'] != 'vca' and b['out'] in feeds:
            feeds[b['out']].append(n)
    order, done = [], set()

    def visit(n, depth=0):
        if n in done or depth > len(buses):
            return
        for src in feeds.get(n, []):
            visit(src, depth + 1)
        done.add(n)
        order.append(n)
    # aux first in the name order they were written, then the submixes: an aux feeding a submix runs before it
    for n in feeds:
        visit(n)
    return order


def compile_plan(score, part_names):
    """The plan for these parts. Raises ValueError with every problem, so a bad routing never mixes silently."""
    bad = problems(score, set(part_names) | set(_names(score)))
    if bad:
        raise ValueError('routing: ' + '; '.join(bad))
    buses = {}
    for b in score.get('buses') or []:
        c = clean_bus(b)
        buses[c['name']] = c
    routing = score.get('routing') or {}
    tracks, ducks = {}, {}
    for p, r in routing.items():
        if 'duck' in r and r['duck'] is not None:
            d = r['duck']
            ducks[p] = None if d is False else (str(d['by']), _num(d.get('db'), 'duck db', -40.0, 0.0, -6.0))
    for p in part_names:
        r = routing.get(p) or {}
        g, vcas, cur, hops = 1.0, [], r.get('vca'), 0
        while cur and cur in buses and hops <= len(buses):   # nested VCAs multiply
            v = buses[cur]
            g *= 0.0 if v['mute'] else _db(v['gain_db'])
            vcas.append(cur)
            cur = v.get('vca')
            hops += 1
        sends = [(s['bus'], _db(_num(s.get('level_db'), 'level_db', *GAIN_RANGE, 0.0)), bool(s.get('pre')))
                 for s in r.get('sends') or []]
        tracks[p] = dict(out=r.get('out') or 'master', gain=g, vcas=vcas, sends=sends)
    return Plan(buses, tracks, ducks)


def _curve(points_s, n, sr, kind):
    import automation
    if kind == 'mute':
        return (1.0 - np.clip(automation.sample_curve(points_s, n, sr), 0.0, 1.0)).astype(np.float32)
    return automation.gain_curve(points_s, n, sr)


def lane_gain(lanes, n, sr):
    """The gain per sample of an owner's gain_db and mute lanes together, or None when it has neither."""
    g = None
    for kind in ('gain_db', 'mute'):
        if (lanes or {}).get(kind):
            c = _curve(lanes[kind], n, sr, kind)
            g = c if g is None else g * c
    return g


def run(plan, parts, n, pre_of=None, process_bus=None, master=None, lanes=None, sr=48000):
    """Mix finished part signals ({name: (n, 2)}) through the plan. Returns (master, bus_outputs).

    A part goes to its `out` (its VCA gain already in the signal: apply `plan.vca_gain` to the parts first, so the
    shared room send sees it too), and each send takes the part (or, for `pre`, `pre_of(name)`, the part before its
    fader) times the send level into its aux bus. Each bus then runs, in plan order: `process_bus(bus, x)` (its room
    and effects), its level and mute, into its own out. `bus_outputs` holds each bus's output, for group stems and
    meters. `master` is added to in place when it is given.

    `lanes` moves settings over time (seconds lanes, as automation.to_seconds gives them): {"bus": {name: {gain_db,
    mute: points}}, "send": {part: {bus: points}}} at sample rate `sr`. A send lane is dB on top of the send level."""
    master = np.zeros((n, 2), np.float32) if master is None else master
    ins = {b: np.zeros((n, 2), np.float32) for b in plan.order}
    lanes = lanes or {}
    bus_lanes, send_lanes = lanes.get('bus') or {}, lanes.get('send') or {}

    def into(target, y):
        k = min(len(y), n)
        (ins[target] if target in ins else master)[:k] += y[:k]

    for name, y in parts.items():
        t = plan.tracks.get(name) or dict(out='master', sends=[])
        into(t['out'], y)
        for bus, lvl, pre in t['sends']:
            if bus not in ins:
                continue
            src = pre_of(name) if (pre and pre_of is not None) else y
            sl = (send_lanes.get(name) or {}).get(bus)
            if sl:
                k = min(len(src), n)
                into(bus, src[:k] * (np.float32(lvl) * _curve(sl, k, sr, 'gain_db'))[:, None])
            else:
                into(bus, src * np.float32(lvl))
    outs = {}
    for name in plan.order:
        b = plan.buses[name]
        x = ins[name]
        if b['mute']:
            x = np.zeros_like(x)
        elif x.any():
            if process_bus is not None:
                x = process_bus(b, x)
            x = x * np.float32(_db(b['gain_db']))
            g = lane_gain(bus_lanes.get(name), len(x), sr)
            if g is not None:
                x = x * g[:, None]
        outs[name] = x
        into(b['out'], x)
    return master, outs

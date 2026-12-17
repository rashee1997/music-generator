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

"""fx_engine - cinematic and creative effects for a stem, in a Pedalboard-style chain.

    chain = [{"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 200, "f_end_hz": 9000, "start_s": 24, "end_s": 32},
             {"type": "tape_stop", "start_s": 32.0, "dur_s": 0.8},
             {"type": "pedalboard", "plugin": "Chorus", "params": {"rate_hz": 0.4}}]
    y = fx_engine.apply(stem, sr, chain, seed=7)          # (n, 2) in, (n, 2) out

    board = fx_engine.Board(chain)                         # the Pedalboard call shape: (channels, samples) in and out
    y = board(audio, sr)

Pedalboard cannot host a plugin written in Python (its `Plugin` is an abstract C++ class), so each effect here is a function,
and the same chain can name any built-in Pedalboard plugin (`pedalboard`) or a real VST3 / Audio Unit file (`external`).
The library is data (`references/data/presets/fx/effects.json`); a chain lives in an instrument preset as `fx`, either written
out or as the name of a chain preset. `spec.problems(chain)` lists everything wrong with a chain before a render.

An effect has a range (`start_s` .. `end_s`, with raised-cosine edges of `edge_ms`) and a `mix`. A "ranged" effect computes its
result over the stem and is blended in only inside its range; a "timed" one (tape_stop) owns its own timing. Effects are
deterministic: the same chain, stem and seed give the same samples.
"""
import functools

import numpy as np

from . import _fast, core, genericfx, host, mixfx, modfx, pitchfx, spacefx, spec, timefx
from . import spec as spec_mod

# type -> (function, mode, window). mode "ranged": blended in inside the window from `window(p, n, sr)` (default: start_s..end_s);
# "timed": the function's output is the result (it handles its own times). The window of an effect with its own length
# (a freeze holds for hold_s; a sweep may hold after end_s) is given by that effect.
EFFECTS = {
    'tape_stop': (timefx.tape_stop, 'timed', None),
    'pitch_glide': (timefx.pitch_glide, 'ranged', None),
    'pitch_correct': (pitchfx.pitch_correct, 'ranged', None),
    'doppler': (timefx.doppler, 'ranged', None),
    'tape_wobble': (timefx.tape_wobble, 'ranged', None),
    'stutter': (timefx.stutter, 'ranged', None),
    'freeze': (timefx.freeze, 'ranged', timefx.freeze_window),
    'grain_cloud': (timefx.grain_cloud, 'ranged', None),
    'filter_sweep': (modfx.filter_sweep, 'ranged', modfx.sweep_window),
    'ring_mod': (modfx.ring_mod, 'ranged', None),
    'tremolo': (modfx.tremolo, 'ranged', None),
    'gate_pulse': (modfx.gate_pulse, 'ranged', None),
    'transient': (modfx.transient, 'ranged', None),
    'air': (modfx.air, 'ranged', None),
    'reverse_swell': (spacefx.reverse_swell, 'ranged', None),
    'shimmer': (spacefx.shimmer, 'ranged', None),
    'saturator': (mixfx.saturator, 'ranged', None),
    'de_esser': (mixfx.de_esser, 'ranged', None),
    'gate': (mixfx.gate, 'ranged', None),
    'parallel_comp': (mixfx.parallel_comp, 'ranged', None),
    'upward_comp': (mixfx.upward_comp, 'ranged', None),
    'band_width': (mixfx.band_width, 'ranged', None),
    'tilt_eq': (mixfx.tilt_eq, 'ranged', None),
    'freq_shift': (mixfx.freq_shift, 'ranged', None),
    'resonator_bank': (mixfx.resonator_bank, 'ranged', None),
    'ping_delay': (mixfx.ping_delay, 'ranged', None),
    'pedalboard': (host.pedalboard, 'ranged', None),
    'external': (host.external, 'ranged', None),
    'vst3': (host.vst3, 'ranged', None),
    'clap': (host.clap, 'ranged', None),
    'reverb': (genericfx.reverb, 'ranged', None),
    'delay': (genericfx.delay, 'ranged', None),
    'chorus': (genericfx.chorus, 'ranged', None),
    'flanger': (genericfx.flanger, 'ranged', None),
    'phaser': (genericfx.phaser, 'ranged', None),
    'autopan': (genericfx.autopan, 'ranged', None),
    'distortion': (genericfx.distortion, 'ranged', None),
    'bitcrush': (genericfx.bitcrush, 'ranged', None),
    'stereo_width': (genericfx.stereo_width, 'ranged', None),
    'exciter': (genericfx.exciter, 'ranged', None),
    'compressor': (genericfx.compressor, 'ranged', None),
    'custom': (genericfx.custom, 'ranged', None),
}

problems = spec.problems


def library_problems():
    """What is wrong with the effect library and its registry (empty = good)."""
    return spec.library_problems(EFFECTS)


resolve = spec.resolve
effect_names = spec.effect_names


def _seed(base, index, own):
    return (int(base) * 1000003 + index * 7919 + (int(own) if own is not None else 0)) % (2 ** 32)


def _value_at(points, frac, curve):
    """The automated value at `frac` of the range: piecewise linear through the keyframes; `exp` interpolates a from/to pair in the log domain."""
    if frac <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if frac <= t1:
            u = (frac - t0) / max(t1 - t0, 1e-9)
            if curve == 'exp' and v0 > 0 and v1 > 0:
                return v0 * (v1 / v0) ** u
            return v0 + (v1 - v0) * u
    return points[-1][1]


def _automated(fn, y, sr, p, rng):
    """An effect whose parameters move over its range: the range is cut into `steps` slices, each slice runs the effect with that
    slice's parameter values (taken at its centre), and the slices are cross-faded where they meet. Generic: it knows no effect."""
    n = len(y)
    i0, i1 = core.span(p, n, sr)
    if i1 <= i0:
        return y
    steps = max(2, int(p.get('steps') or 8))
    auto = p['automate']
    out = y.copy()
    edges = np.linspace(i0, i1, steps + 1).astype(int)
    xf = max(2, int(0.5 * (edges[1] - edges[0])))
    weight = np.zeros(n, dtype=np.float32)
    acc = np.zeros_like(y)
    for k in range(steps):
        a, b = int(edges[k]), int(edges[k + 1])
        if b <= a:
            continue
        frac = ((a + b) / 2.0 - i0) / float(i1 - i0)
        q = dict(p, start_s=a / sr, end_s=b / sr, automate=None, edge_ms=0.0)
        for key, spec_ in auto.items():
            pts = spec_mod.automation_points(spec_)
            curve = spec_.get('curve', 'linear') if isinstance(spec_, dict) else 'linear'
            if key.startswith('params.'):               # a plugin's own value (pedalboard / external)
                q['params'] = dict(q.get('params') or {}, **{key[len('params.'):]: _value_at(pts, frac, curve)})
            else:
                q[key] = _value_at(pts, frac, curve)
        lo, hi = max(i0, a - xf), min(i1, b + xf)
        seg = fn(y, sr, dict(q, start_s=lo / sr, end_s=hi / sr), rng)
        w = core.range_mask(n, lo, hi, xf)
        acc += w[:, None] * seg
        weight += w
    inside = weight > 1e-6
    out[inside] = acc[inside] / weight[inside, None]
    return out


def _plugin_effect(kind):
    """A `plugin:<id>` chain entry: the plugin over the stem, shaped by start_s/end_s/edge_ms like any ranged effect."""
    import plugin_host

    def fn(y, sr, p, rng):
        return plugin_host.fx(y, sr, p, rng, kind)

    def moving(y, sr, p, rng):                 # sample accurate when the plugin can be; else None: slice it
        return plugin_host.fx_automated(y, sr, p, rng, kind)
    fn.automated = moving
    return fn, 'ranged', None


KEYED_DYNAMICS = ('compressor', 'gate', 'parallel_comp', 'upward_comp')   # render_plan.KEYED_DYNAMICS


def _key_signal(keys, name, n):
    """The named key as (n, 2) float32, cut or padded with silence to the effect's length; ValueError if unknown."""
    if keys is None:
        raise ValueError(f'sidechain "{name}": this chain has no key inputs here (a key needs the routing graph)')
    k = keys(name) if callable(keys) else keys.get(name)
    if k is None:
        raise ValueError(f'sidechain "{name}" is not a part or a bus of this mix')
    k = core.stereo(np.asarray(k, dtype=np.float32))
    if len(k) >= n:
        return k[:n]
    return np.pad(k, ((0, n - len(k)), (0, 0)))


def key_duck_gain(key, sr, depth_db):
    """The wet gain of an effect keyed by `key` (render_plan: any effect that is not a compressor or a gate): a peak
    follower on the key (5 ms up, 150 ms down) maps -40..-10 dBFS onto 0..1 of `depth_db`. The preview runs the same law
    (spatial_core::graph::KeyedDyn::duck)."""
    mono = _fast.peak_rows(key).astype(np.float64)
    env = mixfx._ctrl_env(mono, sr, 5.0, 150.0)
    lvl = 20.0 * np.log10(np.maximum(env, 1e-9))
    depth = np.clip((lvl + 40.0) / 30.0, 0.0, 1.0)
    return (10.0 ** (float(depth_db) * depth / 20.0)).astype(np.float32)


def apply(x, sr, chain, seed=0, keys=None):
    """`x` through the chain. Returns (n, 2) float32. An empty or missing chain returns the input as float32 (n, 2). A
    non-finite result raises ValueError naming the effect that made it.

    `keys` (a callable or a dict, name -> signal) feeds the steps that name a `sidechain`: a compressor, gate,
    parallel or upward compressor hears the key instead of its input; any other effect has its wet ducked under the key
    by `sidechain_db` (key_duck_gain)."""
    y = core.stereo(x)
    if not chain or len(y) == 0:
        return y
    if isinstance(chain, str) or any(isinstance(s, str) or (isinstance(s, dict) and 'chain' in s) for s in chain):
        chain, found = spec._flatten(chain)          # a chain name (or a recipe) is its effects, written out
        if found:
            raise ValueError('fx chain: ' + ' | '.join(found))
    from . import containers, modulators
    for i, raw_step in enumerate(chain):
        if isinstance(raw_step, dict) and str(raw_step.get('type') or '').lower() in ('multiband', 'mid_side', 'layer', 'spectral_split'):
            out = containers.apply_container(raw_step, y, sr, functools.partial(apply, keys=keys) if keys is not None else apply, seed=seed + i * 97)
            y = np.ascontiguousarray(out, dtype=np.float32)
            continue
        sc = raw_step.get('sidechain') if isinstance(raw_step, dict) else None
        if sc:
            raw_step = {k: v for k, v in raw_step.items() if k not in spec.SIDECHAIN_KEYS}
        resolved = spec.resolve([raw_step])[0]
        kind, p = resolved['type'], resolved['params']
        key = wet_gain = None
        if sc:
            key = _key_signal(keys, str(sc), len(y))
            if kind in KEYED_DYNAMICS:
                p = dict(p, _key=key)
            else:
                wet_gain = key_duck_gain(key, sr, float(chain[i].get('sidechain_db', -12.0)))
        if isinstance(raw_step, dict) and raw_step.get('modulators'):
            p = modulators.apply_modulators(dict(p, modulators=raw_step['modulators']), y, sr, seed=seed + i * 53)
        fn, mode, window = EFFECTS[kind] if kind in EFFECTS else _plugin_effect(kind)
        rng = np.random.default_rng(_seed(seed, i, p.get('seed')))
        out = None
        if p.get('automate') and getattr(fn, 'automated', None):
            out = fn.automated(y, sr, p, rng)
        if out is not None:
            pass
        elif p.get('automate'):
            out = _automated(fn, y, sr, p, rng)
        else:
            out = fn(y, sr, p, rng)
        n = len(y)
        i0, i1 = (window(p, n, sr) if window else core.span(p, n, sr)) if mode == 'ranged' else (0, n)
        # outside its range a ranged effect leaves the stem as it was (mask 0), so the blends run on the range alone:
        # the same arithmetic on the samples it changes, and a long stem with a short effect costs the effect's seconds
        dry, o = y[i0:i1], out[i0:i1]
        if mode == 'ranged':
            mask = core.range_mask(i1 - i0, 0, i1 - i0, int(round(float(p['edge_ms']) * sr / 1000.0)))
            o = dry + mask[:, None] * (o - dry)
        if wet_gain is not None:
            o = dry + wet_gain[i0:i1, None] * (o - dry)
        o = dry + np.float32(p['mix']) * (o - dry)
        if not np.isfinite(o).all():
            raise ValueError(f'fx[{i}] {kind}: produced non-finite samples (check its parameters)')
        if i0 == 0 and i1 == n:
            y = np.ascontiguousarray(o, dtype=np.float32)
        else:
            nxt = y.copy()
            nxt[i0:i1] = o
            y = nxt
    return y


class Board:
    """A Pedalboard-shaped callable over a chain: `board(audio, sr)` takes and returns (channels, samples), so it can stand where
    a `pedalboard.Pedalboard` runs a stem. The chain is checked when the board is built."""

    def __init__(self, chain, seed=0):
        self.chain = spec.resolve(chain)
        self.seed = int(seed)

    def __call__(self, audio, sr, *args, **kwargs):
        a = np.asarray(audio, dtype=np.float32)
        mono = a.ndim == 1
        if mono:
            a = a[None, :]
        out = apply(a.T, sr, [dict(e['params'], type=e['type']) for e in self.chain], seed=self.seed).T
        if a.shape[0] == 1:
            out = out[:1]
        out = np.ascontiguousarray(out)
        return out[0] if mono else out


def recipes(intent=None):
    """The shipped and project recipes: {name: {"character", "intent"}}, optionally only those tagged with `intent`
    (build, release, impact, sustain, space, climax, ...). A recipe is placed with {"chain": name, "start_s": a, "end_s": b}."""
    import presets
    out = {}
    for name, p in presets.load('fx').items():
        if isinstance(p, dict) and p.get('relative') and isinstance(p.get('chain'), list):
            if intent is None or intent in (p.get('intent') or []):
                out[name] = {'character': p.get('character', ''), 'intent': list(p.get('intent') or [])}
    return out


def describe():
    """One line per effect: name, what it does and its parameters with ranges."""
    lib = spec.library()
    lines = []
    for name in sorted(lib['effects']):
        e = lib['effects'][name]
        params = ', '.join(
            f'{k}={m.get("default")!r}' + (f' [{m["min"]}..{m["max"]}{m.get("unit", "") and " " + m["unit"]}]' if 'min' in m else '')
            for k, m in (e.get('params') or {}).items())
        lines.append(f'{name:14s} {e["character"]}\n{"":14s} {params}')
    return '\n'.join(lines)

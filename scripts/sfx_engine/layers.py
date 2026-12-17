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

"""layers.py - a one-hit effect built from layers on a timeline: the way a sound designer stacks a sub, a body, a
transient and a tail from different sources, each placed, shaped and treated on its own.

    {"seconds": 3.0, "character": "...", "layers": [
        {"name": "sub",   "source": {"generator": "boom"},                      "at_s": 0.0, "gain_db": -3,
         "lp": 120, "fade_out_s": 1.2},
        {"name": "crack", "source": {"preset": "glass_shatter"},                "at_s": 0.02, "pitch_semitones": -3,
         "vary": {"pitch_semitones": 1.0, "gain_db": 2.0}},
        {"name": "tail",  "alternatives": [{"recorded": {...}}, {"scene": {...}}], "at_s": 0.1, "reverse": false,
         "gain_curve": [[0, 0], [1.5, -18]], "fx": [{"type": "tilt_eq", "tilt_db": -3}]}]}

A layer's sound comes from `source` (one way of making a hit, exactly as a whole preset writes it: recorded, trailer,
scene, model, spec, generator + params, or "preset": the name of another sfx preset) or from `alternatives` (several
sources; each hit picks one, so the takes differ in what plays, not only in seed). Then, in this order: varispeed
(`pitch_semitones`, the pitch and the length move together, as a sampler plays it), `reverse`, the filters (`hp`, `lp`),
the layer's own effect chain (`fx`, the fx engine; summed to mono, as every one-hit effect is), the fades, the level
(`gain_db`, then `gain_curve` [[seconds from the layer's start, dB], ...], linear between points), and its place
(`at_s`, cut at the hit's end). `vary` gives each hit a different draw: at_s, gain_db and pitch_semitones move by up to
± their value, the same for the same seed. `mute` leaves a layer out without deleting it.

Each source is rendered at the engine's own peak (oneshot's 0.9), so a layer's `gain_db` is its level against the
others; the summed hit is brought back to that peak by oneshot, unless the caller asks for the raw level.
"""
import numpy as np

LAYER_KEYS = {'name', 'source', 'alternatives', 'at_s', 'seconds', 'gain_db', 'gain_curve', 'fade_in_s', 'fade_out_s',
              'pitch_semitones', 'reverse', 'hp', 'lp', 'fx', 'vary', 'mute', 'note'}
SOURCE_KEYS = ('preset', 'recorded', 'trailer', 'scene', 'model', 'spec', 'generator')
VARY_KEYS = {'at_s': (0.0, 2.0), 'gain_db': (0.0, 24.0), 'pitch_semitones': (0.0, 12.0)}
RANGES = {'at_s': (0.0, 120.0), 'seconds': (0.005, 120.0), 'gain_db': (-60.0, 24.0), 'fade_in_s': (0.0, 60.0),
          'fade_out_s': (0.0, 60.0), 'pitch_semitones': (-36.0, 36.0), 'hp': (0.0, 20000.0), 'lp': (0.0, 24000.0)}
MAX_LAYERS = 16
MAX_DEPTH = 3          # a layer may name a preset that is itself layered, this deep at most (a loop is refused)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)


def source_problems(src, where, depth=0):
    """Problems of one source: exactly one way, checked by the same check a whole preset gets."""
    import presets
    import sfx
    if not isinstance(src, dict):
        return [f'{where}: an object with one way of making the sound ({", ".join(SOURCE_KEYS)})']
    ways = [k for k in SOURCE_KEYS if k in src]
    if len(ways) != 1:
        return [f'{where}: exactly one of {", ".join(SOURCE_KEYS)} (found: {", ".join(ways) or "none"})']
    extra = [k for k in src if k not in SOURCE_KEYS and k != 'params']
    if extra:
        return [f'{where}: unknown key(s) {extra} (a source is one way, plus "params" for a generator)']
    if 'params' in src and ways[0] != 'generator':
        return [f'{where}: "params" belongs to a generator']
    if ways[0] == 'preset':
        name = src['preset']
        if not isinstance(name, str) or not name:
            return [f'{where}.preset: the name of an sfx preset']
        cfg = presets.find_sfx(name)
        if cfg is None:
            return [f'{where}.preset: no sfx preset "{name}"']
        if cfg.get('layers') is not None and depth + 1 >= MAX_DEPTH:
            return [f'{where}.preset: "{name}" is layered too deep (layers inside layers, {MAX_DEPTH} levels at most)']
        return []
    sub = {k: src[k] for k in src}
    return [f'{where}: {p}' for p in sfx.preset_problems(sub)]


def problems(cfg, depth=0):
    """Problems of a preset's `layers` (empty = good)."""
    out = []
    layers = cfg.get('layers')
    if not isinstance(layers, list) or not layers:
        return ['layers: a list of one or more layers']
    if len(layers) > MAX_LAYERS:
        out.append(f'layers: {len(layers)} layers; at most {MAX_LAYERS}')
    for k in SOURCE_KEYS[1:]:
        if cfg.get(k) is not None:
            out.append(f'layers is a way of its own: put "{k}" inside a layer\'s source')
    names = set()
    for i, ly in enumerate(layers):
        where = f'layers[{i}]' + (f' "{ly.get("name")}"' if isinstance(ly, dict) and ly.get('name') else '')
        if not isinstance(ly, dict):
            out.append(f'{where}: an object')
            continue
        out += [f'{where}: unknown key "{k}" (known: {", ".join(sorted(LAYER_KEYS))})' for k in ly if k not in LAYER_KEYS]
        nm = ly.get('name')
        if nm is not None:
            if not isinstance(nm, str) or not nm:
                out.append(f'{where}.name: a word')
            elif nm in names:
                out.append(f'{where}.name: "{nm}" is used twice')
            names.add(nm)
        has_src, has_alt = 'source' in ly, 'alternatives' in ly
        if has_src == has_alt:
            out.append(f'{where}: give "source" or "alternatives" (one of them)')
        if has_src:
            out += source_problems(ly['source'], f'{where}.source', depth)
        if has_alt:
            alt = ly['alternatives']
            if not isinstance(alt, list) or not alt:
                out.append(f'{where}.alternatives: a list of one or more sources')
            else:
                for j, s in enumerate(alt):
                    out += source_problems(s, f'{where}.alternatives[{j}]', depth)
        for k, (lo, hi) in RANGES.items():
            if k in ly and not (_num(ly[k]) and lo <= ly[k] <= hi):
                out.append(f'{where}.{k}: a number from {lo:g} to {hi:g}')
        if _num(ly.get('hp')) and _num(ly.get('lp')) and ly['hp'] > 0 and ly['lp'] > 0 and ly['hp'] >= ly['lp']:
            out.append(f'{where}: hp ({ly["hp"]:g} Hz) must be under lp ({ly["lp"]:g} Hz)')
        for k in ('reverse', 'mute'):
            if k in ly and not isinstance(ly[k], bool):
                out.append(f'{where}.{k}: true or false')
        gc = ly.get('gain_curve')
        if gc is not None:
            ok = (isinstance(gc, list) and len(gc) >= 2 and all(isinstance(p, (list, tuple)) and len(p) == 2 and all(_num(x) for x in p) for p in gc)
                  and all(gc[j][0] < gc[j + 1][0] for j in range(len(gc) - 1)) and gc[0][0] >= 0)
            if not ok:
                out.append(f'{where}.gain_curve: [[seconds from the layer start, dB], ...], rising seconds from 0, at least two points')
        vary = ly.get('vary')
        if vary is not None:
            if not isinstance(vary, dict):
                out.append(f'{where}.vary: an object of ± ranges ({", ".join(VARY_KEYS)})')
            else:
                for k, v in vary.items():
                    if k not in VARY_KEYS:
                        out.append(f'{where}.vary: unknown key "{k}" (known: {", ".join(VARY_KEYS)})')
                    elif not (_num(v) and VARY_KEYS[k][0] <= v <= VARY_KEYS[k][1]):
                        out.append(f'{where}.vary.{k}: a ± range from {VARY_KEYS[k][0]:g} to {VARY_KEYS[k][1]:g}')
        if ly.get('fx') is not None:
            import fx_engine
            out += [f'{where}.fx: {p}' for p in fx_engine.problems(ly['fx'])]
    return out


def _stretch(x, n):
    """x read at a constant rate so it lasts n samples (linear interpolation: the varispeed of a sampler)."""
    if len(x) == n or n <= 0:
        return x[:max(n, 0)]
    if len(x) < 2:
        return np.zeros(n)
    pos = np.linspace(0.0, len(x) - 1.0, n)
    return np.interp(pos, np.arange(len(x)), x)


def _filter(x, sr, hp, lp):
    from scipy import signal
    if hp and hp > 0 and hp < 0.45 * sr:
        x = signal.sosfilt(signal.butter(2, hp, 'high', fs=sr, output='sos'), x)
    if lp and lp > 0 and lp < 0.45 * sr:
        x = signal.sosfilt(signal.butter(2, lp, 'low', fs=sr, output='sos'), x)
    return x


def render(cfg, seconds, sr, seed, render_source, depth=0):
    """The summed layers as a mono float array of `seconds`. `render_source(source, seconds, sr, seed, depth)` makes
    one source's sound at the engine's peak (oneshot supplies it)."""
    n = max(1, int(round(float(seconds) * sr)))
    out = np.zeros(n)
    for i, ly in enumerate(cfg.get('layers') or []):
        if ly.get('mute'):
            continue
        rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, i])
        vary = ly.get('vary') or {}
        dv = {k: float(rng.uniform(-v, v)) if v else 0.0 for k, v in ((k, float(vary.get(k, 0.0))) for k in VARY_KEYS)}
        src = ly.get('source')
        if src is None:
            alt = ly['alternatives']
            src = alt[int(rng.integers(len(alt)))]
        at = max(0.0, float(ly.get('at_s', 0.0)) + dv['at_s'])
        i0 = int(round(at * sr))
        if i0 >= n:
            continue
        length = float(ly['seconds']) if ly.get('seconds') is not None else (n - i0) / sr
        m = max(1, min(int(round(length * sr)), n - i0))
        ratio = 2.0 ** ((float(ly.get('pitch_semitones', 0.0)) + dv['pitch_semitones']) / 12.0)
        need = max(1.0 / sr, m / sr * ratio)
        x = np.asarray(render_source(src, need, sr, int(seed) * 1009 + i, depth + 1), dtype=float)
        if ratio != 1.0:
            x = _stretch(x, m)
        x = np.pad(x, (0, max(0, m - len(x))))[:m]
        if ly.get('reverse'):
            x = x[::-1].copy()
        x = _filter(x, sr, float(ly.get('hp') or 0.0), float(ly.get('lp') or 0.0))
        if ly.get('fx'):
            import fx_engine
            y = fx_engine.apply(np.stack([x, x], axis=1).astype(np.float32), sr, ly['fx'], seed=int(seed) + i)
            x = np.asarray(y, dtype=float).mean(axis=1)
        fi, fo = int(float(ly.get('fade_in_s', 0.0)) * sr), int(float(ly.get('fade_out_s', 0.0)) * sr)
        if fi > 0:
            k = min(fi, m)
            x[:k] *= np.linspace(0.0, 1.0, k)
        if fo > 0:
            k = min(fo, m)
            x[m - k:] *= np.linspace(1.0, 0.0, k)
        g = 10.0 ** ((float(ly.get('gain_db', 0.0)) + dv['gain_db']) / 20.0)
        gc = ly.get('gain_curve')
        if gc:
            t = np.arange(m) / sr
            x = x * 10.0 ** (np.interp(t, [p[0] for p in gc], [p[1] for p in gc]) / 20.0)
        out[i0:i0 + m] += g * x
    return out

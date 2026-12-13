"""impact - the scene side of a hit: the bed steps back just before it lands (see scripts/mix_engine/__init__.py).

An impact feels bigger when what surrounds it is a little quieter just before it. The mix preset's `impact`
section names how much (`dip_db`), how early (`lead_ms`, the 150 to 400 ms before the hit) and which tracks carry
the hit (`hit_roles`); every other track, and so its reverb send, takes the dip. The hits come from the score's
own plan (`plan.hits` of a type in `hit_types`, `t` in seconds), never from a track name.

The dip falls over `fall_ms`, holds until the hit and comes back over `rise_ms` starting at the hit, so the hit
lands into a bed that is already returning: the contrast is in the instant before, not a hole after. All numbers
are starting values; realism.hit_contrast measures what the render ends up with.
"""
from __future__ import annotations

import numpy as np
import mix_schema
from plan import hit_times


def _ramp(n):
    """A raised-cosine 0 -> 1 ramp of n samples."""
    return 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, n, dtype=np.float64))


def dip_curve(n, sr, times, cfg):
    """One gain per sample for the tracks around the hits: 1 everywhere except the `lead_ms` before each hit."""
    g = np.zeros(n, np.float64)                             # dip depth in dB, combined by max where hits overlap
    depth = float(cfg.get('dip_db', 0.0))
    if depth <= 0.0 or not times:
        return np.ones(n, np.float32)
    lead = int(round(float(cfg.get('lead_ms', 250.0)) * sr / 1000.0))
    fall = max(1, min(lead, int(round(float(cfg.get('fall_ms', 40.0)) * sr / 1000.0))))
    rise = max(1, int(round(float(cfg.get('rise_ms', 30.0)) * sr / 1000.0)))
    shape = np.concatenate([_ramp(fall), np.ones(lead - fall), 1.0 - _ramp(rise)])
    for t in times:
        a = int(round(t * sr)) - lead
        b = a + len(shape)
        lo, hi = max(0, a), min(n, b)
        if hi > lo:
            g[lo:hi] = np.maximum(g[lo:hi], depth * shape[lo - a:hi - a])
    return (10.0 ** (-g / 20.0)).astype(np.float32)


def apply_dip(score, processed, specs, mx, sr):
    """Dip every placed track that does not carry the hit, in place. Returns the hit times used ([] when off)."""
    cfg = mix_schema.section(mx, 'impact')
    if not cfg.get('enabled'):
        return []
    times = hit_times(score, cfg.get('hit_types') or ('impact',))
    if not times:
        return []
    roles = set(cfg.get('hit_roles') or ())
    n = max((len(y) for y in processed.values()), default=0)
    curve = dip_curve(n, sr, times, cfg)
    for name, y in processed.items():
        if (specs.get(name) or {}).get('role') in roles:
            continue
        processed[name] = (y * curve[:len(y), None]).astype(np.float32)
    return times

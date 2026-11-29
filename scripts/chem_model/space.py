# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""chem_model.space - symbolic approach (looming) from the score's own trajectories, with no render.

A finished master cannot separate a source that comes closer from a crescendo (both raise the level in both ears), and ILD is an
azimuth cue that stays near 0 for a source approaching dead ahead; so the elicitor is read from the placement the piece declares:
every track's preset `spatial.trajectory` (spatial_engine/trajectory.py, the same path the HOA render plays) gives r(t), and

    looming(t) = clip( sum over moving, non-anchor sources of  max(0, -dr/dt) / max(r, r0)  /  ref_per_s )

(chem/model.json `elicitors.looming`). An anchor does not travel (`trajectory.is_anchor`), a receding source scores 0, a source
that stays put scores 0. A piece with no moving source returns None, which features.py reports as not measured, never as 0.
The direction (approach matters more than recession) is supported at abstract level by Neuhoff 2001 and Canzoneri et al. 2012;
no distance or weight was read, so r0 is a modelling choice and not a peripersonal boundary.
"""
import numpy as np


def looming(score, times, cfg, sr=44100):
    """looming(t) on `times`, or None when the score has no moving source (or its placement cannot be read)."""
    el = cfg['elicitors']['looming']
    try:
        import mixer
        from spatial_engine import trajectory
        mcfg = mixer.immersive_cfg(score) or {}
    except Exception:
        return None
    if len(times) < 2:
        return None
    dur = float(times[-1] - times[0]) + float(times[1] - times[0])
    n = int(dur * sr)
    total = np.zeros(len(times))
    moving = 0
    for tr in score.get('tracks', []):
        try:
            spec = mixer.default_spec(tr)
            traj = (spec.get('spatial') or {}).get('trajectory')
            if not traj:
                continue
            az, elv, dist = mixer.place_of(spec, mcfg)
            if trajectory.is_anchor(traj, spec.get('role')):
                continue
            p = trajectory.path(traj, az, elv, dist, n, sr, score)
        except Exception:
            continue
        if p is None:
            continue
        t_ctl = np.arange(len(p)) * trajectory.HOP / float(sr)
        r = np.interp(times, t_ctl, p[:, 2])
        dr = np.gradient(r, times)
        total += np.maximum(0.0, -dr) / np.maximum(r, float(el['r0_m']))
        moving += 1
    if not moving:
        return None
    k = max(1, int(round(float(el['smooth_s']) / float(times[1] - times[0]))))
    if k > 1:
        total = np.convolve(total, np.ones(k) / k, mode='same')
    return np.clip(total / float(el['ref_per_s']), 0.0, 1.0)

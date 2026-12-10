"""motion.py - what changes over time in a piece's space: the room's scenes and each source's path.

Both are read from the presets the engine reads, and worked out with the engine's own functions, so the page draws
what the render does:
  * scenes   the space preset's `scenes` (spatial_engine/hoa.HoaBus._states): each scene deep-merges its
             `space_overrides` over the room before it (hoa._merge), starts at its anchor (trajectory.seconds) and
             rises over `transition_s` / `transition_bars` with a sin^2 window. A late block's "auto" rt60 and
             pre-delay come from the box (spatial_hrtf.room.late_cfg: Eyring over the materials, the mixing time).
  * paths    a track's `spatial.trajectory` (keyframes, sway or line) sampled by trajectory.path on a 0.1 s grid,
             and held to its place by trajectory.anchor when it is a bass/drum or `spatial_role: "anchor"`, with the
             mix preset's `immersive.anchor_max_span_deg`, exactly as hoa.py does.
Both are heard only on the ambisonic bus (`immersive.engine: "hoa_bus"`); `route` says which one this mix uses.
"""
import math

STEP_S = 0.1          # the page's path grid: trajectory.path with sr = HOP / STEP_S puts one point every STEP_S


def _r(x, n=3):
    return None if x is None else round(float(x), n)


def _room_state(refl, room):
    """A reflections block -> the numbers the page shows and the preview builds its room from."""
    from spatial_hrtf import room as hroom
    refl = refl or {}
    geom = refl.get('geometry') or None
    out = dict(geometry=None, rt60=_r(room.get('rt60')), rt60_bands=None, pre_delay_ms=_r(room.get('pre_delay_ms'), 1),
               hf_decay=_r(room.get('hf_decay')), level_db=None, materials=None, auto=False)
    if geom:
        lis = geom.get('listener') or {}
        w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
        out['geometry'] = dict(width_m=w, depth_m=d, height_m=h,
                               listener=dict(x=float(lis.get('x', w / 2.0)), y=float(lis.get('y', 0.3 * d)),
                                             z=float(lis.get('z', 1.5))))
        out['materials'] = dict(geom.get('materials') or {})
    raw = refl.get('late') or {}
    try:
        late = hroom.late_cfg(refl) or {}
    except Exception:
        late = raw
    if late:
        out['auto'] = 'auto' in (raw.get('rt60_s'), raw.get('pre_delay_ms'))
        if isinstance(late.get('rt60_s'), (int, float)):
            out['rt60'] = _r(late['rt60_s'])
        if late.get('rt60_bands_s'):
            out['rt60_bands'] = [[float(b), _r(v)] for b, v in zip(late.get('bands_hz') or [], late['rt60_bands_s'])]
        if isinstance(late.get('pre_delay_ms'), (int, float)):
            out['pre_delay_ms'] = _r(late['pre_delay_ms'], 1)
        if late.get('hf_decay') is not None:
            out['hf_decay'] = _r(late['hf_decay'])
        if late.get('level_db') is not None:
            out['level_db'] = _r(late['level_db'], 1)
    return out


def scenes(space, score, tm, warnings):
    """[{index, label, start_s, fade_s, ...room state}]: the space's own room first (index None), then one per scene in
    time order. `index` is the scene's place in the preset's `scenes` list, which is what an edit names."""
    import mix_context
    import spatial
    from spatial_engine import hoa, trajectory
    space = space or {}
    room = space.get('room') or {}
    base = space.get('reflections') if mix_context.space_owned(space) else None
    base = base or spatial.ACOUSTIC_SPACES.get('outdoor_open') or {}
    out = [dict(index=None, label=space.get('name') or 'room', start_s=0.0, fade_s=0.0, **_room_state(base, room))]
    raw = space.get('scenes') or []
    if not raw:
        return out
    bar_s = float(tm.sec(trajectory._beats_per_bar(score)))
    timed = []
    for i, sc in enumerate(raw):
        try:
            timed.append((trajectory.seconds(sc.get('anchor') or {}, score, tm), i, sc))
        except Exception as exc:
            warnings.append(f'space scene {i + 1}: {exc}')
    cfg = base
    for t, i, sc in sorted(timed, key=lambda x: x[0]):
        cfg = hoa._merge(cfg, sc.get('space_overrides'))
        try:
            fade = hoa.scene_fade_samples(sc, bar_s, 1000) / 1000.0
        except Exception as exc:
            warnings.append(f'space scene {i + 1}: {exc}')
            fade = 0.0
        a = sc.get('anchor') or {}
        label = a.get('section') or (f'bar {a["bar"]}' if 'bar' in a else f'{float(a.get("t_s", t)):.1f} s')
        out.append(dict(index=i, label=str(label), start_s=_r(t), fade_s=_r(fade), anchor=a,
                        **_room_state(cfg, room)))
    return out


def track_path(spec, imm, score, duration_s, warnings):
    """{role, keys, path} for a track with a trajectory, else None. path: [[t, az, el, dist], ...] every STEP_S;
    keys: [{index, t, azimuth, elevation, distance, anchor}] with each key's held value on every axis."""
    import mixer
    from spatial_engine import trajectory
    sp = spec.get('spatial') or {}
    traj = sp.get('trajectory')
    if not traj:
        return None
    try:
        az, el, dist = mixer.place_of(spec, imm)
    except Exception:
        az, el, dist = float(sp.get('azimuth', 0.0)), float(sp.get('elevation', 0.0)), float(sp.get('distance', 1.5))
    sr = trajectory.HOP / STEP_S
    n = int(math.ceil(max(1.0, duration_s) * sr))
    try:
        p = trajectory.path(traj, az, el, dist, n, sr, score)
    except Exception as exc:
        warnings.append(f'{spec.get("name")}: trajectory: {exc}')
        return None
    if p is None:
        return None
    anchored = trajectory.is_anchor(traj, spec.get('role'))
    if anchored:
        p = trajectory.anchor(p, az, el, dist, float((imm or {}).get('anchor_max_span_deg', 6.0)))
    keys = []
    raw = traj.get('keyframes') or []
    if raw and str(traj.get('mode') or 'keyframes') == 'keyframes':
        tm = trajectory._tempo(score)
        held = dict(azimuth=az, elevation=el, distance=dist)
        rows = []
        for i, k in enumerate(raw):
            try:
                rows.append((trajectory.seconds(k, score, tm), i, k))
            except Exception as exc:
                warnings.append(f'{spec.get("name")}: keyframe {i + 1}: {exc}')
        for t, i, k in sorted(rows, key=lambda r: r[0]):
            for ax in held:
                held[ax] = float(k.get(ax, held[ax]))
            anchor = {a: k[a] for a in ('section', 'bar', 't_s') if a in k}
            keys.append(dict(index=i, t=_r(t), anchor=anchor, own=[ax for ax in held if ax in k], **dict(held)))
    pts = [[_r(j * STEP_S, 2), _r(a, 2), _r(e, 2), _r(d, 3)] for j, (a, e, d) in enumerate(p)
           if j * STEP_S <= duration_s + STEP_S]
    return dict(mode=str(traj.get('mode') or ('keyframes' if raw else 'line')), anchored=anchored,
                spatial_role=traj.get('spatial_role', 'mover'), doppler=traj.get('doppler_strength'),
                base=dict(azimuth=az, elevation=el, distance=dist), keys=keys, path=pts,
                max_deg_per_s=_r(trajectory.speed_deg_per_s(p, sr), 1))


def route(mix_resolved):
    """Which bus places the tracks: scenes and paths are rendered only by the ambisonic bus."""
    imm = (mix_resolved or {}).get('immersive') or {}
    on = bool(imm.get('enabled')) and str(imm.get('engine', '')) == 'hoa_bus'
    return dict(hoa=on, decode=imm.get('stereo_decode') or imm.get('decode'), order=imm.get('order'),
                note=None if on else 'scenes and paths are heard only on the ambisonic bus '
                                     '(immersive.enabled + engine "hoa_bus"); this mix places every track once')

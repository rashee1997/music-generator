"""rooms_physical.py - the Room designer's view of the physical room engine (scripts/room_engine).

The page builds a room of any convex shape, gives every face its own material (a library name, a legacy table name,
or a material built from its layers), couples rooms, bends physics, and asks this module what that room does. Every
number comes from the engine the render uses:

    shape, faces       room_engine.geometry.Room: planes, areas, labels, outlines (for the 3-D view)
    materials          room_engine.materials: alpha per octave (Paris random incidence over the impedance model),
                       scattering, alpha at 0 / 45 / 75 degrees, transmission
    decay              room_engine.tracer.trace: ray-traced energy per band (T30, EDC, late directions), with the
                       coupled / dispersion / shape layers of room_engine.late.rt60, against Eyring on the same faces
    early              room_engine.ism.taps: angle-dependent image sources of the convex room
    outdoor            room_engine.outdoor: ground impedance, refraction and turbulence, as a response and a sound

Ranges here are the engine's own validity limits (what the models were checked over), not taste.
"""
import io

import numpy as np

# ---------------------------------------------------------------------------------------------------------------- schema

SHAPES = {
    'box': dict(label='Shoebox', keys=dict(width_m=10.0, depth_m=12.0, height_m=5.0),
                note='the classic rectangular room'),
    'dome': dict(label='Dome', keys=dict(radius_m=10.0, wall_h_m=6.0, segments=16),
                 note='a round drum under a hemisphere: a basilica crossing, a planetarium'),
    'cylinder': dict(label='Cylinder', keys=dict(radius_m=6.0, height_m=8.0, segments=16),
                     note='a round tower, a silo, a water tank'),
    'vault': dict(label='Barrel vault', keys=dict(width_m=8.0, depth_m=30.0, wall_h_m=4.0, segments=16),
                  note='a long room under a half-cylinder roof: a crypt, a cellar'),
    'tunnel': dict(label='Tunnel', keys=dict(width_m=6.0, depth_m=60.0, wall_h_m=2.5, segments=16),
                   note='a vault that is mostly length: an underpass, a mine'),
    'wedge': dict(label='Gable / attic', keys=dict(width_m=6.0, depth_m=8.0, wall_h_m=2.0, ridge_h_m=4.0),
                  note='a box under a pitched roof: a tent, a barn, an attic'),
    'hexagonal': dict(label='Hexagon', keys=dict(radius_m=6.0, height_m=8.0), note='a chapter house, a baptistery'),
    'octagonal': dict(label='Octagon', keys=dict(radius_m=8.0, height_m=12.0), note='an octagonal hall or cavern'),
    'ellipsoid': dict(label='Ellipsoid', keys=dict(width_m=20.0, depth_m=30.0, height_m=12.0, segments=16),
                      note='an egg: a whispering gallery focuses sound at its foci'),
    'polyhedron': dict(label='Free hull', keys=dict(), note='any convex hull of points you place (vertices)'),
}

DIM = dict(width_m=(0.5, 500.0, 'm', 'Width'), depth_m=(0.5, 500.0, 'm', 'Depth'), height_m=(0.5, 200.0, 'm', 'Height'),
           radius_m=(0.3, 200.0, 'm', 'Radius'), wall_h_m=(0.3, 100.0, 'm', 'Wall height'),
           ridge_h_m=(0.5, 100.0, 'm', 'Ridge height'), segments=(6, 32, '', 'Segments'))

# what a built material is made of, per kind: (min, max, unit, label, log scale)
KIND_KNOBS = {
    'porous': dict(flow_resistivity=(1e3, 1e6, 'Pa s/m2', 'Flow resistivity', True),
                   thickness_m=(0.001, 1.0, 'm', 'Thickness', True), air_gap_m=(0.0, 0.5, 'm', 'Air gap', False),
                   relief_m=(0.0, 0.5, 'm', 'Relief', False)),
    'panel': dict(mass_kg_m2=(0.5, 60.0, 'kg/m2', 'Mass', True), air_gap_m=(0.01, 0.5, 'm', 'Cavity', True),
                  loss_rayl=(20.0, 2000.0, 'Pa s/m', 'Loss', True), relief_m=(0.0, 0.5, 'm', 'Relief', False)),
    'perforated': dict(hole_d_m=(0.0002, 0.02, 'm', 'Hole diameter', True), plate_t_m=(0.0003, 0.03, 'm', 'Plate', True),
                       open_ratio=(0.002, 0.4, '', 'Open area', True), air_gap_m=(0.01, 0.5, 'm', 'Cavity', True),
                       relief_m=(0.0, 0.5, 'm', 'Relief', False)),
    'rigid': dict(alpha_floor=(0.005, 0.2, '', 'Residual absorption', True), relief_m=(0.0, 0.5, 'm', 'Relief', False)),
}

PHYSICS = dict(
    temp_c=(-30.0, 50.0, 'C', 'Air temperature', False, 20.0),
    rh=(5.0, 100.0, '%', 'Humidity', False, 50.0),
    c_m_s=(50.0, 3000.0, 'm/s', 'Speed of sound', True, 343.2),
    reflection_gain=(0.5, 1.05, 'x', 'Wall gain', False, 1.0),
    inner_scale=(0.25, 8.0, 'x', 'Inner scale', True, 1.0),
    dispersion=(-0.5, 0.5, 'k', 'Dispersion', False, 0.0),
    drift_hz_per_s=(-60.0, 60.0, 'Hz/s', 'Pitch drift', False, 0.0),
    bloom_s=(0.05, 4.0, 's', 'Bloom', True, 0.6),
    gate_s=(0.05, 4.0, 's', 'Gate', True, 0.5),
    freeze_s=(0.1, 10.0, 's', 'Freeze', True, 2.0),
    max_tail_s=(1.0, 30.0, 's', 'Longest tail', True, 12.0),
)
SHAPES_DECAY = ('natural', 'bloom', 'reverse', 'gate', 'freeze')

OUTDOOR = dict(
    distance_m=(1.0, 2000.0, 'm', 'Distance', True, 40.0),
    source_h_m=(0.05, 50.0, 'm', 'Source height', True, 1.5),
    receiver_h_m=(0.05, 50.0, 'm', 'Listener height', True, 1.6),
    wind_m_s=(0.0, 20.0, 'm/s', 'Wind (10 m)', False, 0.0),
    wind_angle_deg=(0.0, 180.0, 'deg', 'Wind from', False, 0.0),
    temp_gradient_k_per_m=(-0.1, 0.1, 'K/m', 'Temp gradient', False, 0.0),
    turbulence=(0.0, 1.0, '', 'Turbulence', False, 0.2),
    temp_c=(-30.0, 50.0, 'C', 'Air temperature', False, 15.0),
    rh=(5.0, 100.0, '%', 'Humidity', False, 60.0),
)

TRACE = dict(rays=(2000, 200000, '', 'Rays', True, 20000), max_order=(0, 6, '', 'Image order', False, 2),
             max_taps=(1, 48, '', 'Early taps', False, 12), min_level_db=(-80.0, -6.0, 'dB', 'Tap floor', False, -34.0))


def _engine():
    from spatial_hrtf import room as R
    R._engine()
    import room_engine
    from room_engine import geometry, ism, late, materials, outdoor, tracer
    return room_engine, geometry, materials, tracer, ism, late, outdoor


def schema():
    """Everything the page needs to build a physical room, in one table: shapes, knob ranges, the material library."""
    _, geo, mat, *_ = _engine()
    lib = mat.library()
    mats = []
    for name, m in sorted((lib.get('materials') or {}).items()):
        d = mat.describe(name)
        mats.append(dict(name=name, kind=m.get('kind'), why=m.get('why', ''), alpha=d['alpha'], scattering=d['scattering'],
                         params={k: v for k, v in m.items() if k not in ('why', 'sources', 'kind')}))
    return dict(shapes=SHAPES, dims={k: list(v) for k, v in DIM.items()}, bands_hz=list(mat.OCTAVES_HZ),
                kinds={k: {p: list(v) for p, v in ks.items()} for k, ks in KIND_KNOBS.items()},
                physics={k: list(v) for k, v in PHYSICS.items()}, decay_shapes=list(SHAPES_DECAY),
                outdoor={k: list(v) for k, v in OUTDOOR.items()}, trace={k: list(v) for k, v in TRACE.items()},
                physical_materials=mats, units=lib.get('units') or {},
                labels=['floor', 'ceiling', 'left', 'right', 'front', 'back'])


# ------------------------------------------------------------------------------------------------------------ materials

def material(spec):
    """{spec} -> the curves of one material: alpha (random incidence) and at 0/45/75 degrees, scattering, loss through."""
    _, _, mat, *_ = _engine()
    if not isinstance(spec, (str, dict)) or not spec:
        raise ValueError('spec: a material name or {kind, ...}')
    m = mat.resolve(spec)
    if m.get('kind') not in mat.KINDS:
        raise ValueError(f'kind "{m.get("kind")}" is not one of {", ".join(mat.KINDS)}')
    for k, v in m.items():
        if isinstance(v, (int, float)) and not np.isfinite(v):
            raise ValueError(f'{k}: a finite number')
    f = np.geomspace(50.0, 16000.0, 61)
    d = mat.describe(spec)
    out = dict(resolved={k: v for k, v in m.items() if k not in ('why', 'sources')}, octaves=d,
               f_hz=[round(float(x), 1) for x in f], alpha=[round(float(x), 4) for x in mat.alpha_random(spec, f)],
               scattering=[round(float(x), 4) for x in mat.scattering(spec, f)])
    if m.get('kind') in ('porous', 'panel', 'perforated', 'rigid'):
        ang = mat.alpha_angle(spec, f, np.radians([0.0, 45.0, 75.0]))
        out['by_angle'] = {str(a): [round(float(x), 4) for x in ang[:, i]] for i, a in enumerate((0, 45, 75))}
    try:
        out['transmission_db'] = [round(float(x), 1) for x in mat.transmission_db(spec, f)]
    except Exception:
        pass
    return out


# ------------------------------------------------------------------------------------------------------------- analysis

def problems(geom):
    """What stops a physical geometry from rendering, in words the page can show next to the field."""
    _, geo, mat, *_ = _engine()
    out = []
    shape = str(geom.get('shape', 'box')).lower()
    if shape not in SHAPES:
        return [f'geometry.shape: one of {", ".join(SHAPES)}']
    for k in SHAPES[shape]['keys']:
        v = geom.get(k)
        lo, hi = DIM[k][:2]
        if v is not None and (not isinstance(v, (int, float)) or not lo <= float(v) <= hi):
            out.append(f'geometry.{k}: {lo:g} to {hi:g} {DIM[k][2]}'.rstrip())
    if out:
        return out
    try:
        room = geo.Room(geom)
    except Exception as exc:
        return [f'geometry: {exc}']
    lis = geom.get('listener') or {}
    if lis and not room.inside([float(lis.get('x', 0)), float(lis.get('y', 0)), float(lis.get('z', 0))], 0.05):
        out.append('geometry.listener: inside the room (at least 5 cm from every face)')
    for i, spec in enumerate(room.face_materials()):
        m = mat.resolve(spec)
        if m.get('kind') == 'table':
            try:
                mat.alpha_bands(spec, [1000.0])
            except Exception:
                out.append(f'face {i} ({room.labels[i]}): no material "{m.get("name")}"')
    for i, link in enumerate(geom.get('coupled') or []):
        if not isinstance(link, dict) or not isinstance(link.get('geometry'), dict):
            out.append(f'geometry.coupled[{i}]: {{geometry: {{...}}, aperture_m2}}')
        elif not 0.01 <= float(link.get('aperture_m2', 0) or 0) <= 10000:
            out.append(f'geometry.coupled[{i}].aperture_m2: 0.01 to 10000 m2')
        else:
            try:
                geo.Room(link['geometry'])
            except Exception as exc:
                out.append(f'geometry.coupled[{i}]: {exc}')
    ph = geom.get('physics') or {}
    for k, v in ph.items():
        if k in PHYSICS and isinstance(v, (int, float)):
            lo, hi = PHYSICS[k][:2]
            if not lo <= float(v) <= hi:
                out.append(f'physics.{k}: {lo:g} to {hi:g}')
    if ph.get('decay_shape') and ph['decay_shape'] not in SHAPES_DECAY:
        out.append(f'physics.decay_shape: one of {", ".join(SHAPES_DECAY)}')
    return out


def _r(v, n=3):
    return None if v is None or not np.isfinite(v) else round(float(v), n)


def analyze(geom, az=0.0, el=0.0, dist=3.0, rays=None):
    """The physical room, measured: faces (with outlines), decay traced vs Eyring, EDC, late directions, early taps."""
    _, geo, mat, tracer, ism, late, _ = _engine()
    from spatial_hrtf import room as R
    room = geo.Room(geom)
    bands = list(tracer.BANDS)
    refl, scat = tracer.face_tables(room, geom, bands)
    alpha = 1.0 - refl
    faces = []
    specs = room.face_materials()
    for i, poly in enumerate(room.face_polygons()):
        spec = specs[i]
        faces.append(dict(i=i, label=room.labels[i], material=spec if isinstance(spec, str) else dict(spec),
                          area_m2=round(float(room.areas[i]), 2), alpha=[round(float(x), 3) for x in alpha[i]],
                          scattering=round(float(np.mean(scat[i])), 3),
                          normal=[round(float(x), 4) for x in room.planes[i, :3]],
                          poly=[[round(float(c), 3) for c in p] for p in poly]))
    lg = late.late_geometry(geom)
    tr = tracer.trace(lg, rays=rays)
    _, rt = late.rt60(geom)
    air = tracer.air_np_per_m((geom.get('physics') or {}).get('temp_c'), (geom.get('physics') or {}).get('rh'), bands)
    c = tracer.speed_of_sound(geom)
    A = (alpha * room.areas[:, None]).sum(0)
    abar = np.clip(A / room.surface, 1e-4, 0.999)
    ey = 24.0 * np.log(10.0) / c * room.volume / (-room.surface * np.log(1.0 - abar) + 4.0 * air * room.volume)
    mid = [i for i, b in enumerate(bands) if 400.0 <= b <= 1250.0]
    t_mid = float(np.mean([rt[i] for i in mid]))
    step = max(1, int(round(0.01 / tr.bin_s)))
    edc = []
    for b in range(len(bands)):
        e = tr.edc_db[b, ::step]
        n = int(np.argmax(e < -70.0)) or len(e)
        edc.append([_r(x, 1) for x in e[:n]])
    taps = []
    try:
        for t in ism.taps(geom, az, el, dist):
            taps.append(dict(delay_ms=round(float(t['delay_ms']), 2), azimuth=round(t['azimuth'], 1),
                             elevation=round(t['elevation'], 1), distance_m=round(t['distance_m'], 2),
                             level_db=round(float(20 * np.log10(max(t['level'], 1e-9))), 1),
                             scatter=round(float(np.mean(t['scatter'])), 2), image=[int(x) for x in t['image']]))
    except Exception as exc:
        taps = dict(error=str(exc))
    lis = room.listener()
    src = ism.source_point(room, lis, az, el, dist)
    coupled = []
    for link in geom.get('coupled') or []:
        try:
            r2 = geo.Room(link['geometry'])
            coupled.append(dict(volume_m3=round(r2.volume, 1), surface_m2=round(r2.surface, 1),
                                aperture_m2=float(link.get('aperture_m2', 0)), delay_ms=float(link.get('delay_ms', 0) or 0),
                                shape=str(link['geometry'].get('shape', 'box')),
                                faces=[[[round(float(c), 3) for c in p] for p in poly] for poly in r2.face_polygons()]))
        except Exception as exc:
            coupled.append(dict(error=str(exc)))
    crit = 0.057 * np.sqrt(room.volume / max(t_mid, 1e-3))
    return dict(
        engine='physical', shape=str(geom.get('shape', 'box')), volume_m3=round(room.volume, 1),
        surface_m2=round(room.surface, 1), bands_hz=bands, faces=faces,
        bounds=[[round(float(x), 3) for x in room.lo], [round(float(x), 3) for x in room.hi]],
        listener=[round(float(x), 3) for x in lis], source=[round(float(x), 3) for x in src],
        traced=[_r(x) for x in rt], traced_closed=[_r(x) for x in tr.t30], eyring=[_r(x) for x in ey],
        traced_mid=round(t_mid, 3), eyring_mid=round(float(np.mean(ey[mid])), 3),
        edc=dict(step_s=round(tr.bin_s * step, 4), bands=edc),
        late_directions=[dict(azimuth=round(a, 1), elevation=round(e, 1), share=round(w, 3))
                         for a, e, w in tr.late_directions(8)],
        taps=taps, coupled=coupled, mean_free_path_m=round(float(room.mean_free_path()), 2),
        mixing_ms=round(20.0 * room.volume / room.surface + 12.0, 1), critical_m=round(float(crit), 2),
        schroeder_hz=round(float(R.schroeder_hz(geom, t_mid)), 1), rays=int(rays or 20000),
        inner_scale=float((geom.get('physics') or {}).get('inner_scale', 1.0) or 1.0))


# -------------------------------------------------------------------------------------------------------------- outdoor

def outdoor_response(cfg):
    """{cfg} -> the excess attenuation over frequency (dB re free field), the ground dip, the shadow."""
    *_, out = _engine()
    f = np.geomspace(31.5, 16000.0, 90)
    h, dt, shadow = out.response(dict(cfg), f)
    db = 20.0 * np.log10(np.maximum(np.abs(h), 1e-6))
    i = int(np.argmin(db))
    import airabs
    r = max(0.5, float(cfg.get('distance_m', 40.0)))
    air = []
    for fc in f:
        try:
            air.append(-float(airabs.alpha_db_per_m(fc, cfg.get('temp_c'), cfg.get('rh'))) * r)
        except Exception:
            air = None
            break
    return dict(f_hz=[round(float(x), 1) for x in f], excess_db=[round(float(x), 2) for x in db],
                shadow_db=[round(float(x), 2) for x in np.broadcast_to(shadow, f.shape)],
                air_db=[round(x, 2) for x in air] if air else None, ground_delay_ms=round(dt * 1000.0, 3),
                dip_hz=round(float(f[i]), 1), dip_db=round(float(db[i]), 1),
                spreading_db=round(-20.0 * np.log10(r / float(cfg.get('ref_m', 1.0))), 1),
                gradient=round(float(out.gradient(cfg)), 4))


def outdoor_wav(cfg, y, sr):
    """The dry sound `y` [n, 2] heard across the outdoor path, normalised to the free-field reference at 1 m."""
    import soundfile as sf
    *_, out = _engine()
    pad = int(2.0 * sr + 2.0 * max(float(r.get('distance_m', 0)) for r in (cfg.get('reflectors') or [{}])) / 343.0 * sr)
    x = np.concatenate([y, np.zeros((min(pad, 8 * sr), y.shape[1]), np.float32)])
    w = out.apply(x, sr, dict(cfg))
    ref = float(np.max(np.abs(x))) or 1.0
    pk = float(np.max(np.abs(w))) or 1.0
    # keep the level difference audible but bounded: a 1 km path is quiet, not silent
    w = w * min(0.9 / pk, max(1.0, 0.25 * ref / pk))
    buf = io.BytesIO()
    sf.write(buf, w.astype(np.float32), sr, format='WAV', subtype='PCM_16')
    return buf.getvalue()

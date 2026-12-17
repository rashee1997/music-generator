"""room.py - a room as data: shoebox geometry, surface materials, image-source reflections and the late field's shape.

Nothing is decided here. A space preset says how big the room is, where the listener stands, which materials the six
surfaces are made of, how many reflections to keep and how the late tail is spread; this module turns that into taps
(delay, direction, one absorption filter each) that `binaural.reflections` renders through the measured head filters.

    geom = presets.find_space('concert_hall')['geometry']
    taps = room.taps(geom, azimuth_deg=-30, elevation_deg=10, distance_m=4.0)

Image-source method (Allen & Berkley 1979): every wall reflects the source into an image; the listener hears the image
through the wall's absorption, arriving from that image's direction. We keep the `max_taps` strongest images and stop
below `min_level_db` re the direct sound, because a dense uncountable tail is what the late field is for.

A geometry that asks for it (`engine: "physical"`, a non-box `shape`, a `physics` block or `coupled` rooms) is handed
to the physical room engine (scripts/room_engine, references/spatial/room-engine.md): any convex shape, built
materials with angle-dependent absorption, a ray-traced late field with diffuse rain, coupled volumes and surreal
physics. Everything below describes the legacy shoebox, which every other geometry still gets unchanged.

What is not modelled: diffusion from surface roughness, diffraction around the listener's own body, and coupling
through open doors. Every image is a perfect specular mirror, so a room with hard parallel walls keeps its flutter
echo: there is no scattering coefficient in the material library and none in the taps. The late field's own spread
(`late.count`, `late.spread_deg`) is a statistical replacement for that diffusion, not a model of it — where the
scattered part of a reflection should go is the open item in references/spatial/room-physics-audit.md (R6).
"""
import collections
import os
import sys
import threading

import numpy as np
from scipy import signal

BANDS_HZ = (125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0)
# the top-level keys a space preset's room engine reads (a guide lists them; an unread key is not promised to work)
SPACE_KEYS = ('name', 'character', 'rt60', 'rt60_s', 'rt60_bands_s', 'bands_hz', 'hf_decay', 'seed', 'geometry', 'modal',
              'rise_s', 'pre_delay_ms', 'reverberance', 'reflections', 'late', 'distance', 'binaural', 'materials',
              'absorbers', 'engine', 'shape', 'faces', 'physics', 'coupled', 'scenes')
SR = 44100
FIR_TAPS = 129                           # the surface filter's own length: 64 samples of linear-phase delay
_FIR_CACHE = collections.OrderedDict()   # (coefficients, bands, rate, taps) -> the response, read-only
_FIR_CACHE_BYTES = 8 * 1024 * 1024       # 1 kB a response: every surface combination a room can make
_TABLE_CACHE = {}                        # materials-file signature -> the loaded library
_LOCK = threading.Lock()                 # a hoa render places sources on worker threads


def _c():
    """Speed of sound of the active medium (the room is a place in the scene, not the listening room)."""
    scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from phys_core import medium
    return medium.speed_of_sound()


def material_table(name=None):
    """The material library: presets/materials/<name>.json (skill, then project). Raises on an unknown set.

    The library is read from disk once per signature of its files, not once per `taps()` call: a room with a dozen
    sources read and parsed the same JSONs a dozen times per scene. Treat the returned table as read-only.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    scripts = os.path.dirname(here)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import presets
    sig = presets.signature('materials')
    with _LOCK:
        table = _TABLE_CACHE.get(sig)
    if table is None:
        table = presets.load('materials')
        with _LOCK:
            _TABLE_CACHE.clear()                 # one library at a time: a preset edit must not leave the old one
            _TABLE_CACHE[sig] = table
    key = str(name or 'room_materials').lower().strip().replace(' ', '_')
    if key not in table:
        raise KeyError(f'no materials preset "{key}". Known: {sorted(table)}. '
                       f'Add one in presets/materials/{key}.json')
    return table[key]


def _physical(surface):
    """room_engine.materials when `surface` is a built material (a name in its library, or a spec dict), else None."""
    scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from room_engine import materials as phys
    if isinstance(surface, dict):
        return phys
    return phys if str(surface or '').strip().lower().replace(' ', '_') in phys.names() else None


def physical(geom):
    """True when a geometry asks for the physical room engine (scripts/room_engine): `engine: "physical"`, any shape
    other than the shoebox, a `physics` block or `coupled` rooms. Every other geometry renders exactly as before."""
    if not isinstance(geom, dict):
        return False
    return (str(geom.get('engine', '')).lower() == 'physical' or str(geom.get('shape', 'box')).lower() != 'box'
            or bool(geom.get('physics')) or bool(geom.get('coupled')))


def _engine():
    scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import room_engine
    from room_engine import geometry, ism, late, tracer
    return room_engine


def coefficients(materials_doc, surface):
    """The octave absorption coefficients of a named surface, in the table's band order."""
    surfaces = {k.lower(): v for k, v in (materials_doc.get('surfaces') or {}).items()}
    name = str(surface or '').lower() if not isinstance(surface, dict) else ''
    if name not in surfaces:
        phys = _physical(surface)
        if phys is not None:                       # a built surface (room_engine.materials): computed at these bands
            return phys.alpha_bands(surface, materials_doc.get('bands_hz') or BANDS_HZ)
        raise KeyError(f'material "{surface}" is not in the materials preset; known: {sorted(surfaces)}')
    coeff = [float(x) for x in surfaces[name]]
    if len(coeff) != len(materials_doc.get('bands_hz') or BANDS_HZ):
        raise ValueError(f'material "{surface}" needs one coefficient per band')
    return np.array(coeff, float)


def scattering_coefficient(table, surface):
    """The static scattering coefficient of a named surface (ISO 17497-1), 0.0 when the library does not state one.

    A surface that scatters sends part of a reflection away from the specular direction: `s` is the share of the
    incident energy that leaves as diffuse sound, `1 - s` stays in the mirror image. The library's key is
    `scattering`, per surface, one number or one per band in the table's own band order; a library without the key
    scatters nothing, which is why every preset written before it still renders the same.
    """
    table = table or {}
    surfaces = {k.lower(): v for k, v in (table.get('scattering') or {}).items()}
    name = str(surface or '').lower() if not isinstance(surface, dict) else ''
    got = surfaces.get(name)
    if got is None and name not in {k.lower() for k in (table.get('surfaces') or {})}:
        phys = _physical(surface)
        if phys is not None:
            return phys.scattering(surface, np.asarray(table.get('bands_hz') or BANDS_HZ, float))
    if got is None:
        return np.zeros(len(table.get('bands_hz') or BANDS_HZ))
    if isinstance(got, (int, float)):
        return np.full(len(table.get('bands_hz') or BANDS_HZ), float(got))
    vals = np.asarray([float(x) for x in got], float)
    if len(vals) != len(table.get('bands_hz') or BANDS_HZ):
        raise ValueError(f'materials: scattering for "{name}" needs one value per band or a single number')
    return vals


def volume_surface(geom):
    """(volume m3, total surface m2) of the shoebox: the two numbers every statistical law here needs."""
    if physical(geom):
        r = _engine().geometry.Room(geom)
        return r.volume, r.surface
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    plan = w * d
    return w * d * h, 2.0 * plan + 2.0 * h * (w + d)


def absorbers(geom, table=None):
    """(area m2, absorption per band) of the geometry's `absorbers`: extra absorbing area that is not a wall.

    A seated audience, a full stage, a carpeted block: an area with its own coefficient, added to the room's
    absorption and to its effective surface. Without it a hall of 14 000 m3 in plaster and wood decays for ten
    seconds, which is not what a 1400-seat hall does (the audience is most of the absorption). The block is
    `"absorbers": [{"surface": "audience", "area_m2": 900}]` and each surface is a name in the materials library.
    """
    table = table or material_table((geom or {}).get('material_set'))
    bands = [float(b) for b in (table.get('bands_hz') or BANDS_HZ)]
    area = np.zeros(len(bands))
    for a in (geom or {}).get('absorbers') or []:
        if not isinstance(a, dict):
            raise ValueError('geometry.absorbers must be a list of {surface, area_m2}')
        area += coefficients(table, a.get('surface')) * max(0.0, float(a.get('area_m2', 0.0)))
    total = sum(max(0.0, float(a.get('area_m2', 0.0))) for a in ((geom or {}).get('absorbers') or [])
                if isinstance(a, dict))
    return total, area


def absorption_fir(coeffs, bands=BANDS_HZ, sr=SR, taps=FIR_TAPS):
    """A linear-phase FIR whose magnitude is the *amplitude* reflection coefficient sqrt(1 - absorption) at each
    octave centre, interpolated in log frequency. Applied once per bounce, so two bounces give (1-a) power, which is
    what Sabine's absorption area means.

    Linear phase means the response is centred: convolving with it *causally* delays everything by
    `group_delay(taps)` samples (64, i.e. 1.45 ms at 44.1 kHz). Use `apply_absorption` for a signal that must stay
    where its path length puts it. The taps are kept per surface combination and read-only.
    """
    key = (tuple(round(float(c), 9) for c in coeffs), tuple(float(b) for b in bands), int(sr), int(taps))
    with _LOCK:
        got = _FIR_CACHE.get(key)
        if got is not None:
            _FIR_CACHE.move_to_end(key)
            return got
    refl = np.sqrt(np.clip(1.0 - np.asarray(coeffs, float), 0.0, 1.0))
    nyq = sr / 2.0
    freqs = np.concatenate([[0.0], np.asarray(bands, float) / nyq, [1.0]])
    gains = np.concatenate([[refl[0]], refl, [refl[-1]]])
    freqs = np.clip(freqs, 0.0, 1.0)
    got = signal.firwin2(taps, freqs, gains, window='hann')
    got.flags.writeable = False
    with _LOCK:
        _FIR_CACHE[key] = got
        while sum(v.nbytes for v in _FIR_CACHE.values()) > _FIR_CACHE_BYTES and len(_FIR_CACHE) > 1:
            _FIR_CACHE.popitem(last=False)
    return got


def group_delay(taps=FIR_TAPS):
    """Samples a causal convolution with `absorption_fir` adds: 64 with the 129-tap default, 1.45 ms at 44.1 kHz."""
    return (int(taps) - 1) // 2


def apply_absorption(sig, coeffs, bands=BANDS_HZ, sr=SR, taps=FIR_TAPS):
    """`sig` through its surface's `absorption_fir`, read out centred so the filter adds no delay of its own.

    A reflection's delay is its path length and nothing else. Applied causally, every early reflection of a shoebox
    arrived `group_delay(taps)` samples late: 1.45 ms of extra path on every bounce, which is the window where a
    reflection is most audible as comb filtering against the direct sound (Brunner, Maempel & Weinzierl, AES 2007,
    put the audibility minimum of added reflections at 1-2 ms).
    """
    x = np.asarray(sig, np.float64)
    if len(x) == 0:
        return x
    ir = absorption_fir(coeffs, bands=bands, sr=sr, taps=taps)
    hh = ir if x.ndim == 1 else ir[:, None]
    # Overlap-add, not one big transform: the kernel is 129 taps against a five second signal, and oaconvolve was
    # measured at 5.0 ms against fftconvolve's 9.2 ms for exactly that pair (two cores). A tap's absorption runs once
    # per reflection per source, which is most of what a moving reflection's loop does.
    out = signal.oaconvolve(x, hh, mode='full', axes=0)
    g = group_delay(taps)
    return out[g:g + len(x)]


def _images(n, size, source):
    """Image coordinate along one axis and how many bounces it took, for image index n (Allen & Berkley)."""
    return n * size + (source if n % 2 == 0 else size - source), abs(n)


def taps(geom, azimuth_deg=0.0, elevation_deg=0.0, distance_m=2.0, sr=SR):
    """[(delay_ms, azimuth, elevation, distance_m, coefficients)] for a shoebox room.

    `geom`: width_m, depth_m, height_m (the box is 0..W, 0..D, 0..H), listener {x,y,z} inside it, materials
    {floor, ceiling, walls}, material_set (a presets/materials name), max_order, max_taps, min_level_db.
    The source sits at the track's own azimuth/elevation/distance from the listener, so a score keeps talking about
    where a part is, while the room decides when its reflections arrive.

    Every image is split by its surfaces' static scattering coefficient (ISO 17497-1): the tap keeps `1 - s` of the
    energy and the other `s` leaves as diffuse sound, which the late field receives (see `late_level_db` and
    `scattered_energy`). A library with no `scattering` scatters nothing, so an older preset renders unchanged.
    """
    if not geom:
        return []
    if physical(geom):           # any convex shape, per-face materials, absorption at each bounce's own angle
        return _engine().ism.taps(geom, azimuth_deg, elevation_deg, distance_m, sr=sr)
    w = float(geom.get('width_m', 10.0))
    d = float(geom.get('depth_m', 12.0))
    h = float(geom.get('height_m', 5.0))
    lis = geom.get('listener') or {}
    lx, ly, lz = float(lis.get('x', w / 2.0)), float(lis.get('y', 0.3 * d)), float(lis.get('z', 1.5))
    az, el = np.radians(float(azimuth_deg)), np.radians(float(elevation_deg))
    dist = max(0.2, float(distance_m))
    sx = lx + dist * np.cos(el) * np.sin(az)
    sy = ly + dist * np.cos(el) * np.cos(az)
    sz = np.clip(lz + dist * np.sin(el), 0.05, h - 0.05)
    sx = float(np.clip(sx, 0.05, w - 0.05))
    sy = float(np.clip(sy, 0.05, d - 0.05))

    table = material_table(geom.get('material_set'))
    bands = table.get('bands_hz') or list(BANDS_HZ)
    mats = geom.get('materials') or {}
    a_floor = coefficients(table, mats.get('floor', 'wood'))
    a_ceil = coefficients(table, mats.get('ceiling', 'plaster'))
    a_wall = coefficients(table, mats.get('walls', 'plaster'))
    s_floor = scattering_coefficient(table, mats.get('floor', 'wood'))
    s_ceil = scattering_coefficient(table, mats.get('ceiling', 'plaster'))
    s_wall = scattering_coefficient(table, mats.get('walls', 'plaster'))

    order = max(0, int(geom.get('max_order', 2)))
    direct = np.sqrt((sx - lx) ** 2 + (sy - ly) ** 2 + (sz - lz) ** 2)
    c_m = _c()                    # once per room, not once per image: a tapped import ran in every grid cell
    out = []
    for i in range(-order, order + 1):
        ix, nx = _images(i, w, sx)
        for j in range(-order, order + 1):
            iy, ny = _images(j, d, sy)
            for k in range(-order, order + 1):
                if i == 0 and j == 0 and k == 0:
                    continue
                iz, nz = _images(k, h, sz)
                path = np.sqrt((ix - lx) ** 2 + (iy - ly) ** 2 + (iz - lz) ** 2)
                if path <= direct + 1e-6:
                    continue
                coeff = np.ones(len(bands))
                # two side walls, front+rear wall, then floor OR ceiling (k's sign says which)
                coeff *= np.power(np.sqrt(np.clip(1 - a_wall, 0, 1)), nx)
                coeff *= np.power(np.sqrt(np.clip(1 - a_wall, 0, 1)), ny)
                coeff *= np.power(np.sqrt(np.clip(1 - (a_ceil if k > 0 else a_floor), 0, 1)), nz)
                # scattering: the share that stops being a mirror image, per band, after all bounces
                scat = 1.0 - ((1.0 - np.clip(s_wall, 0, 1)) ** nx * (1.0 - np.clip(s_wall, 0, 1)) ** ny
                              * (1.0 - np.clip(s_ceil if k > 0 else s_floor, 0, 1)) ** nz)
                keep = np.sqrt(np.clip(1.0 - scat, 0.0, 1.0))
                amp = coeff * keep                     # what comes back specular, in amplitude, per band
                level = float(np.sqrt(np.mean(amp ** 2))) * direct / path
                # `coeffs` is the path's absorption-equivalent (1 - |amp|^2): `absorption_fir` and `apply_absorption`
                # apply sqrt(1 - coeffs), i.e. exactly `amp`. They used to receive `amp` itself, which turned every
                # reflection inside out: a plaster wall (amp 0.98) came back at sqrt(0.02) = -17 dB and a carpet
                # (amp 0.6) at -2 dB, brighter where it should be darker. `spread` is the 1/r part alone.
                out.append(dict(delay_ms=(path - direct) / c_m * 1000.0, distance_m=float(path), direct_m=float(direct),
                                azimuth=float(np.degrees(np.arctan2(ix - lx, iy - ly))),
                                elevation=float(np.degrees(np.arcsin(np.clip((iz - lz) / path, -1, 1)))),
                                coeffs=np.clip(1.0 - amp ** 2, 0.0, 1.0), level=level, spread=float(direct / path),
                                amplitude=amp, scatter=scat, image=(i, j, k)))
    if not out:
        return []
    floor_db = float(geom.get('min_level_db', -30.0))
    out.sort(key=lambda t: t['level'], reverse=True)
    kept = [t for t in out if 20 * np.log10(max(t['level'], 1e-9)) >= floor_db]
    return kept[:max(1, int(geom.get('max_taps', 8)))]


def late_ir(cfg, sr=SR):
    """The late field's impulse response: a decorrelated noise tail per octave band, plus (opt-in, cfg['modal'])
    a modal resynthesis (R7) below the Schroeder frequency for a shoebox geometry. Seeded, so a render is repeatable.
    """
    _cfg = cfg if isinstance(cfg, dict) else {}
    if physical(_cfg.get('geometry')):       # the room's own traced decay, coupled / surreal layers included
        return _engine().late.late_ir(_cfg, sr)
    per_band = _cfg.get('rt60_bands_s')
    rt60 = max(0.05, float(max(per_band) if per_band else _cfg.get('rt60_s', 1.6)))
    hf = float(np.clip(_cfg.get('hf_decay', 0.55), 0.05, 1.5))
    bands = _cfg.get('bands_hz') or list(BANDS_HZ)
    n = int(min(12.0, rt60 * 1.6) * sr)
    rng = np.random.default_rng(int(_cfg.get('seed', 7)))
    noise = rng.standard_normal(n)
    t = np.arange(n) / sr

    def band(sig, lo, hi):
        sos = signal.butter(2, [max(20.0, lo), min(sr * 0.45, hi)], 'band', fs=sr, output='sos')
        return signal.sosfilt(sos, sig)

    edges = [0.0] + list(bands) + [sr / 2.0]
    ir = np.zeros(n)
    for b in range(len(bands)):
        lo, hi = max(20.0, edges[b]), min(sr * 0.45, edges[b + 1])
        if hi - lo < 20.0:
            continue
        decay = float(per_band[b]) if per_band else rt60 * (hf ** min(3, b / 2.0))
        env = np.exp(-6.9078 * t / max(0.05, decay))
        ir += band(noise, lo, hi) * env

    geom = _cfg.get('geometry')
    modal = bool(_cfg.get('modal', False))
    if modal and geom:
        gbands, gt60 = eyring_rt60(geom)
        gbands = [float(b) for b in gbands]
        gt60 = np.asarray(gt60, float)
        t_mid = float(np.mean([v for b, v in zip(gbands, gt60) if 400.0 <= b <= 1250.0] or gt60))
        f_s = schroeder_hz(geom, t_mid)
        try:
            sos_hp = signal.butter(2, float(f_s), 'high', fs=sr, output='sos')
            ir = signal.sosfilt(sos_hp, ir)
        except Exception:
            pass
        mir = modal_ir(geom, sr=sr, cfg=_cfg)
        if len(mir) > 0:
            if len(mir) < n:
                mir = np.pad(mir, (0, n - len(mir)))
            elif len(mir) > n:
                mir = mir[:n]
            try:
                sos_lp = signal.butter(2, float(f_s), 'low', fs=sr, output='sos')
                mir = signal.sosfilt(sos_lp, mir)
            except Exception:
                pass
            ir = ir + np.asarray(mir, float)

    rise = max(0.0, float(_cfg.get('rise_s', 0.0)))
    if rise > 0:
        ir *= np.clip(t / rise, 0.0, 1.0) ** 0.5
    ir /= np.sqrt(np.mean(ir ** 2)) + 1e-12
    gap = int(max(0.0, float(_cfg.get('pre_delay_ms') or 0.0)) / 1000.0 * sr)
    if gap:
        ir = np.concatenate([np.zeros(gap), ir])
    return ir.astype(np.float32)


def _box(geom):
    """(width, depth, height, absorption of floor / ceiling / walls per band, bands) of a geometry block."""
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    table = material_table(geom.get('material_set'))
    mats = geom.get('materials') or {}
    return (w, d, h, coefficients(table, mats.get('floor', 'wood')), coefficients(table, mats.get('ceiling', 'plaster')),
            coefficients(table, mats.get('walls', 'plaster')), [float(b) for b in table.get('bands_hz') or BANDS_HZ])


def eyring_rt60(geom, temp_c=None, rh=None):
    """(bands_hz, RT60 per band) of the box: Eyring's formula with the air term,

        T = 24 ln(10) / c * V / (-S ln(1 - a_mean) + 4 m V)

    a_mean is the area-weighted absorption of the six surfaces and m the power attenuation of air per metre
    (ISO 9613-1, from airabs). Eyring and not Sabine, because Sabine over-reads a dead room and never reaches zero
    for an open one. `geometry.absorbers` (an audience, a stage) add their area to both the absorption and the
    surface, which is what a hall needs: without it a plaster box of 14 000 m3 reads ten seconds.
    """
    if physical(geom):           # the tracer's T30 at this library's bands (Eyring is wrong for a non-diffuse room)
        table = material_table(geom.get('material_set'))
        return _engine().late.rt60(geom, [float(b) for b in table.get('bands_hz') or BANDS_HZ])
    w, d, h, a_floor, a_ceil, a_wall, bands = _box(geom)
    scripts = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import airabs
    vol, s_plan, s_wall = w * d * h, w * d, 2.0 * h * (w + d)
    surf = 2.0 * s_plan + s_wall
    extra_a, extra_area = absorbers(geom)
    absorb = s_plan * (a_floor + a_ceil) + s_wall * a_wall + extra_a
    surface = surf + extra_area
    a_mean = np.clip(absorb / surface, 1e-4, 0.999)
    m = airabs.alpha_db_per_m(bands, temp_c, rh) / (10.0 / np.log(10.0))      # dB/m -> nepers of power per metre
    return bands, 24.0 * np.log(10.0) / _c() * vol / (-surface * np.log(1.0 - a_mean) + 4.0 * m * vol)


def schroeder_hz(geom, rt60_s):
    """The frequency above which a room's field is diffuse: 2000 sqrt(T/V). Below it the room is a set of modes."""
    vol, _ = volume_surface(geom)
    return 2000.0 * float(np.sqrt(max(0.01, float(rt60_s)) / max(1.0, vol)))


def modal_frequencies(geom, f_limit=None, c=None, max_modes=400):
    """Eigenfrequencies of a shoebox with rigid walls (Allen & Berkley style, modal region):

        f = c/2 * sqrt((nx/W)^2 + (ny/D)^2 + (nz/H)^2)

    Returns a list of (nx, ny, nz, f_hz) for modes below `f_limit` (default: the room's Schroeder frequency).
    nx, ny, nz are non-negative integers, not all zero. R7: these are the frequencies the noise tail is wrong about
    below Schroeder in a small room.
    """
    if not geom:
        return []
    c = c if c is not None else _c()
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    bands, t60 = eyring_rt60(geom)
    t60 = np.asarray(t60, float)
    t_mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60))
    if f_limit is None:
        f_limit = schroeder_hz(geom, t_mid)
    f_limit = float(f_limit)
    def max_n(dim):
        return max(1, int(np.ceil(f_limit * 2.0 * dim / max(c, 1e-6))) + 1)
    nx_max, ny_max, nz_max = max_n(w), max_n(d), max_n(h)
    modes = []
    for nx in range(0, nx_max + 1):
        for ny in range(0, ny_max + 1):
            for nz in range(0, nz_max + 1):
                if nx == 0 and ny == 0 and nz == 0:
                    continue
                f = (c / 2.0) * float(np.sqrt((nx / w) ** 2 + (ny / d) ** 2 + (nz / h) ** 2))
                if f <= 0.0 or f >= f_limit:
                    continue
                modes.append((nx, ny, nz, f))
    modes.sort(key=lambda m: m[3])
    return modes[:max_modes]


def modal_ir(geom, sr=SR, cfg=None):
    """R7: a mode-sum impulse response for the band below the Schroeder frequency.

    Replaces the noise tail below Schroeder, where a small room's field is a set of modes, not a diffuse field.
    Each mode is damped by the room's Eyring decay (interpolated to the mode's frequency) and shaped by the
    rigid-wall (Neumann) mode pressure at the listener position, so a listener on a node does not excite that mode.

    Returns a float32 IR of the same length as `late_ir`'s tail (min(12, rt60*1.6) s). Returns an empty array when
    the room has no geometry or no modes. Opt-in: `late_ir` only uses it when cfg['modal'] is truthy.
    """
    cfg = cfg or {}
    if not geom:
        return np.zeros(0, dtype=np.float32)
    c = _c()
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    lis = geom.get('listener') or {}
    lx = float(lis.get('x', w / 2.0))
    ly = float(lis.get('y', 0.3 * d))
    lz = float(lis.get('z', 1.5))
    bands, t60 = eyring_rt60(geom)
    bands = [float(b) for b in bands]
    t60 = np.asarray(t60, float)
    t_mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60))
    f_s = schroeder_hz(geom, t_mid)
    modes = modal_frequencies(geom, f_limit=f_s, c=c)
    if not modes:
        return np.zeros(0, dtype=np.float32)

    def mode_rt60(f):
        if f <= bands[0]:
            return float(t60[0])
        if f >= bands[-1]:
            return float(t60[-1])
        return float(np.interp(f, bands, t60))

    rt60 = max(0.05, t_mid)
    n = int(min(12.0, rt60 * 1.6) * sr)
    t = np.arange(n) / float(sr)
    ir = np.zeros(n, dtype=np.float64)
    for (nx, ny, nz, f) in modes:
        shape = (np.cos(nx * np.pi * lx / w) *
                 np.cos(ny * np.pi * ly / d) *
                 np.cos(nz * np.pi * lz / h))
        amp_shape = abs(float(shape))
        if amp_shape < 1e-3:
            continue
        T_mode = max(0.05, mode_rt60(f))
        env = np.exp(-6.9078 * t / T_mode)
        amp = amp_shape / max(f, 1.0)
        ir += amp * np.sin(2.0 * np.pi * f * t) * env
    if not np.any(ir):
        return np.zeros(n, dtype=np.float32)
    mix_ms = mixing_time_ms(geom)
    rise = max(0.0, mix_ms / 1000.0)
    if rise > 0:
        ir *= np.clip(t / rise, 0.0, 1.0) ** 0.5
    ir /= np.sqrt(np.mean(ir ** 2)) + 1e-12
    return ir.astype(np.float32)


def critical_distance(geom, rt60_s):
    """The distance at which direct and reverberant sound are equal: 0.057 sqrt(V/T) for a diffuse field.

    The number the late field's level must follow. Above it a part is heard through the room, below it the direct
    sound wins; setting the tail by hand instead breaks that law as soon as the box or the decay changes.
    """
    vol, _ = volume_surface(geom)
    return 0.057 * float(np.sqrt(max(1.0, vol) / max(0.05, float(rt60_s))))


def scattered_energy(geom, azimuth_deg=0.0, elevation_deg=0.0, distance_m=2.0):
    """Total energy of the reflections that stopped being specular, relative to the image taps that stayed.

    `taps` keeps `1 - s` of each image and reports `scatter`; the share it gives up is sound that came off a rough
    or furnished surface and left in other directions. It is not lost — the late field has to carry it, or a room
    with absorbent, scattering walls goes quiet in the early field and gains nothing (Acta Acustica 2025, the
    specular/scattered split coupled to a diffuse model).
    """
    kept = taps(geom, azimuth_deg, elevation_deg, distance_m)
    spec = sum(float(t['level']) ** 2 for t in kept)
    lost = 0.0
    for t in kept:
        s = float(np.mean(np.asarray(t.get('scatter', 0.0), dtype=float)))
        if s <= 0.0:
            continue
        # the tap kept (1 - s) of its energy, so the specular level it carries is sqrt(1 - s) of the image's own
        lost += float(t['level']) ** 2 * s / max(1e-9, 1.0 - s)
    return lost, spec


def late_level_db(cfg, geom):
    """The late field's level (`late.level_db`) relative to the dry source, or a number as written.

    A reverberant field is the same level everywhere in the room, so the one number that ties it to the direct sound
    is the critical distance: with the direct sound falling as 1/d and the tail fixed, a tail `r_c` times weaker than
    the source at 1 m puts the direct-to-reverberant ratio at 0 dB exactly at `r_c = 0.057 sqrt(V/T)` and 6 dB per
    doubling of distance below it — which is the law a hand-set fader cannot express. So "auto" is
    `-20 log10(r_c)`, and `offset_db` (default 0) moves the whole field for a piece that wants it wetter or drier.
    """
    got = cfg.get('level_db', -18.0)
    off = float(cfg.get('offset_db', 0.0) or 0.0)
    if isinstance(got, str):
        if got.strip().lower() not in ('auto', 'critical', 'physics'):
            raise ValueError(f'late.level_db "{got}" is not a level: write dB, or "auto" for the room\'s critical distance')
        if not geom:
            raise ValueError('late.level_db "auto" needs reflections.geometry: without a room there is no critical distance')
        bands, t60 = eyring_rt60(geom)
        t_mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60))
        rc = critical_distance(geom, t_mid)
        return -20.0 * float(np.log10(max(0.05, rc))) + off
    return float(got) + off


def return_band(space, ret):
    """(high-pass Hz, low-pass Hz, low-shelf dB) for the shared reverb return of `space`.

    The fixed 150 Hz filter (mix_defaults `space.return`) cuts a hall's bass reverb and sits above the modal region
    of a small room, where the room's colour actually lives: the Schroeder frequency of an 8x6x3 m room at 0.55 s is
    124 Hz. With a geometry, the high-pass is the room's own lower edge — 0.6 of its Schroeder frequency, never
    above the preset's own number — and `room.reverb_low_db` (default 0) sets how much of the low band comes back.
    A space with no geometry keeps exactly the numbers it had.
    """
    ret = ret or {}
    hp = float(ret.get('highpass_hz', 150.0))
    lp = float(ret.get('lowpass_hz', 7500.0))
    low_db = float(ret.get('low_gain_db', 0.0) or 0.0)
    geom = ((space or {}).get('reflections') or {}).get('geometry')
    if not geom:
        return hp, lp, low_db
    bands, t60 = eyring_rt60(geom)
    t_mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60))
    f_hp = 0.6 * schroeder_hz(geom, t_mid)
    hp = float(np.clip(min(hp, f_hp), 20.0, hp))
    low_db = float(((space or {}).get('room') or {}).get('reverb_low_db', low_db) or 0.0)
    return hp, lp, low_db


def mixing_time_ms(geom):
    """When a shoebox's reflections have become a diffuse field: 20 V/S + 12 ms (the model-based predictor of
    Lindau, Kosanke & Weinzierl, JAES 2012). The late tail starts here when `late.pre_delay_ms` is "auto"."""
    if physical(geom):
        vol, surf = volume_surface(geom)
        return 20.0 * vol / surf + 12.0
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    return 20.0 * (w * d * h) / (2.0 * (w * d + h * (w + d))) + 12.0


def late_cfg(refl):
    """The preset's `late` block with every "auto" worked out from the room's own geometry, so the tail and the
    reflections describe one room. A block with no "auto" comes back as it is."""
    cfg = (refl or {}).get('late') if isinstance(refl, dict) else None
    geom = (refl or {}).get('geometry') if isinstance(refl, dict) else None
    if cfg and geom:
        cfg = dict(cfg, geometry=geom)                 # the late field reads the room for its auto level
    if cfg and physical(geom) and not cfg.get('directions_deg') and cfg.get('directions', 'traced') == 'traced':
        # where the late energy actually arrives from in this room (the tracer's directional histogram)
        rt = _engine().tracer.trace(_engine().late.late_geometry(geom))
        cfg = dict(cfg, directions_deg=[[a, e] for a, e, _ in rt.late_directions(int(cfg.get('count', 6)))])
    if not cfg or 'auto' not in (cfg.get('rt60_s'), cfg.get('pre_delay_ms')):
        return cfg
    if not geom:
        raise ValueError('late.rt60_s / late.pre_delay_ms "auto" need reflections.geometry: without a room there is '
                         'nothing to work them out from')
    cfg = dict(cfg)
    if cfg.get('rt60_s') == 'auto':
        bands, t60 = eyring_rt60(geom)
        cfg.update(bands_hz=bands, rt60_bands_s=[float(v) for v in t60],
                   rt60_s=float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60)))
    if cfg.get('pre_delay_ms') == 'auto':
        cfg['pre_delay_ms'] = mixing_time_ms(geom)
    return cfg


def image_tracks(geom, azimuth_deg, elevation_deg, distance_m, sr=SR):
    """The images `taps` keeps, followed along a source path.

    azimuth / elevation / distance are arrays (one value per control point; length 1 for a still source). The images
    are chosen once, at the path's mean position, so a tap never appears or vanishes mid-move. Returns
    (direct_m, [dict(path_m, azimuth, elevation, coeffs)]), every array the length of the input.
    """
    if physical(geom):
        return _engine().ism.image_tracks(geom, azimuth_deg, elevation_deg, distance_m, sr=sr)
    az = np.radians(np.atleast_1d(np.asarray(azimuth_deg, float)))
    el = np.radians(np.atleast_1d(np.asarray(elevation_deg, float)))
    dist = np.maximum(0.2, np.atleast_1d(np.asarray(distance_m, float)))
    kept = taps(geom, float(np.degrees(np.mean(az))), float(np.degrees(np.mean(el))), float(np.mean(dist)), sr=sr)
    w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
    lis = geom.get('listener') or {}
    lx, ly, lz = float(lis.get('x', w / 2.0)), float(lis.get('y', 0.3 * d)), float(lis.get('z', 1.5))
    sx = np.clip(lx + dist * np.cos(el) * np.sin(az), 0.05, w - 0.05)        # the same clamp as taps(): a source
    sy = np.clip(ly + dist * np.cos(el) * np.cos(az), 0.05, d - 0.05)        # never mirrors from outside a wall
    sz = np.clip(lz + dist * np.sin(el), 0.05, h - 0.05)
    direct = np.sqrt((sx - lx) ** 2 + (sy - ly) ** 2 + (sz - lz) ** 2)
    out = []
    for t in kept:
        i, j, k = t['image']
        ix, iy, iz = _images(i, w, sx)[0], _images(j, d, sy)[0], _images(k, h, sz)[0]
        path = np.sqrt((ix - lx) ** 2 + (iy - ly) ** 2 + (iz - lz) ** 2)
        out.append(dict(path_m=path, azimuth=np.degrees(np.arctan2(ix - lx, iy - ly)),
                        elevation=np.degrees(np.arcsin(np.clip((iz - lz) / path, -1, 1))), coeffs=t['coeffs']))
    return direct, out


def directions(cfg):
    """Where the late field arrives from: an explicit list, or `count` directions spread over `spread_deg` around the
    source's side, plus the rear and above. The listener's own direction is never used: a tail from the source's exact
    location is the classic in-head failure."""
    fixed = cfg.get('directions_deg')
    if fixed:
        return [(float(a), float(e)) for a, e in fixed]
    count = max(2, int(cfg.get('count', 6)))
    spread = float(cfg.get('spread_deg', 60.0))
    base = float(cfg.get('bias_azimuth_deg', 0.0))
    out = []
    for i in range(count):
        frac = (i / max(1, count - 1)) - 0.5
        az = base + frac * 2.0 * spread
        el = 20.0 if i % 3 == 1 else (-15.0 if i % 3 == 2 else 0.0)
        out.append((float(np.clip(az, -179.0, 179.0)), el))
    return out

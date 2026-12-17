"""rooms.py - the Room designer: a space preset edited in the page, its physics worked out by the engine's own room code.

Nothing here decides a sound. A room is a preset (data, `presets/spaces/<name>.json`); every number the page shows
comes from the functions the render uses:

    decay        spatial_hrtf.room.eyring_rt60 (Eyring + ISO 9613-1 air), per octave band, over box, materials, absorbers
    diffuse      schroeder_hz, critical_distance, mixing_time_ms (Lindau et al. 2012), late_cfg (the "auto" late block)
    early        taps: the image sources the binaural route places (delay, direction, level, scattering)
    modes        modal_frequencies below the Schroeder frequency (axial / tangential / oblique)
    the IR       mix_engine.dsp_utils.make_ir: the stereo bus's impulse response of this very preset, then measured
                 back (Schroeder backward integration, T20 per band) so the declared decay is checked against the IR
    agreement    project_gate.space_acoustics_warnings, exactly as the project gate reports it

A save writes the project's own preset (a shipped name is refused: copy it under a new name), backs up any file it
replaces to .ui_backups/, and may name it as the score's `space`.
"""
import io
import json
import os
import re
import shutil
import tempfile
import time

from common import ROOT, _load_json, _show, _write_json, load_json_strict, preset_root, write_all
from designer import _with_project
from projects import pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{1,39}$')
MAX_AUDITION_S = 10.0
MAX_UPLOAD_B64 = 7_500_000      # under the server's 8 MB body limit; the browser sends the audition window only
TAIL_S = 8.0
SURFACES = ('floor', 'ceiling', 'walls')
_IR_CATALOG_CACHE = None


def _ir_catalog():
    global _IR_CATALOG_CACHE
    if _IR_CATALOG_CACHE is None:
        ir_cat = _load_json(os.path.join(ROOT, 'references', 'data', 'ir_catalog.json'), {}) or {}
        _IR_CATALOG_CACHE = [
            dict(file=e.get('file'), category=e.get('category'), t30=e.get('t30_broadband_s'),
                 duration_s=e.get('duration_s'), channels=e.get('channels'))
            for e in (ir_cat.get('entries') or []) if isinstance(e, dict) and e.get('file')
        ]
    return _IR_CATALOG_CACHE


def _clean(p):
    p = {k: v for k, v in (p or {}).items() if not str(k).startswith('_')}
    p['kind'] = 'spaces'
    return p


def _origin(p, pdir):
    """'shipped', 'library' (the user's preset library) or 'project'."""
    import presets
    return presets.origin((p or {}).get('_source'), pdir)


def catalog(pid):
    """Spaces to start from (shipped and the project's), the material library, and the score's space."""
    pdir = project_dir(pid)

    def run():
        import presets
        from spatial_hrtf import room as R
        spaces = []
        for name, p in sorted(presets.load('spaces').items()):
            if not isinstance(p, dict):
                continue
            g = (p.get('reflections') or {}).get('geometry')
            spaces.append(dict(name=name, character=p.get('character') or p.get('description') or '', origin=_origin(p, pdir),
                               geometry=bool(g), physical=R.physical(g), shape=str((g or {}).get('shape', 'box')) if g else None, rt60=(p.get('room') or {}).get('rt60'), ir=bool((p.get('room') or {}).get('ir')),
                               scenes=len(p.get('scenes') or [])))
        sets = {}
        for name, t in sorted(presets.load('materials').items()):
            if isinstance(t, dict) and t.get('surfaces'):
                sets[name] = dict(bands_hz=t.get('bands_hz') or list(R.BANDS_HZ), surfaces=t.get('surfaces'),
                                  scattering=t.get('scattering') or {}, character=t.get('character', ''), origin=_origin(t, pdir))
        path, _ = pick_score(pdir)
        score = _load_json(path, {}) if path else {}
        mine = [s for s in spaces if s['origin'] == 'project']
        score_space = score.get('space') or (mine[0]['name'] if len(mine) == 1 else None)
        import rooms_physical
        return dict(spaces=spaces, materials=sets, ir_catalog=_ir_catalog(), score_space=score_space,
                    score=_show(path, pdir) if path else None, physical=rooms_physical.schema())
    return _with_project(pdir, run)


def stage_preview(pid, body):
    """Render up to 6 s of the project's stems through spaudiopy StereoStageBus + shared reverb_bus."""
    pdir = project_dir(pid)
    start_s = max(0.0, float((body or {}).get('start_s') or 0.0))
    dur_s = min(6.0, max(1.0, float((body or {}).get('dur_s') or 4.0)))

    def run():
        import mix_context
        import mix_schema
        import numpy as np
        import presets
        import soundfile as sf
        from mix_engine import dsp_utils, placement
        from mix_engine.stereo_stage import StereoStageBus

        path, _ = pick_score(pdir, (body or {}).get('score'))
        score = _load_json(path, {}) if path else {}
        ctx = mix_context.for_score(score)
        mx = mix_schema.with_defaults(ctx.mix or {})
        if isinstance((body or {}).get('stereo_stage'), dict):
            mx['stereo_stage'] = dict(mx.get('stereo_stage') or {}, **body['stereo_stage'])
        mx['stereo_stage']['enabled'] = True

        sr = 44100
        i0, i1 = int(start_s * sr), int((start_s + dur_s) * sr)
        stems_dir = os.path.join(pdir, 'stems')
        bus = StereoStageBus(mx, ctx.space or {}, sr)
        send_acc = np.zeros((i1 - i0, 2), dtype=np.float32)
        count = 0
        for tr in score.get('tracks') or []:
            if not isinstance(tr, dict):
                continue
            tname = str(tr.get('name') or tr.get('instrument'))
            wf = os.path.join(stems_dir, f'{tname}.wav')
            if not os.path.isfile(wf):
                continue
            x, fs = sf.read(wf, dtype='float32', always_2d=True)
            seg = x[i0:i1]
            if len(seg) < (i1 - i0):
                seg = np.pad(seg, ((0, (i1 - i0) - len(seg)), (0, 0)))
            if seg.shape[1] == 1:
                seg = np.repeat(seg, 2, axis=1)
            sp = placement.default_spec(tr)
            bus.add(tname, seg[:, :2], sp)
            lv = dsp_utils.reverb_send_level(sp, mx, ctx.space)
            if lv > 0:
                send_acc += seg[:, :2] * np.float32(lv)
            count += 1
        if not count:
            raise ValueError('no rendered stems in stems/ yet (run Render first)')
        if np.abs(send_acc).max() > 1e-6:
            rv = dsp_utils.reverb_bus(send_acc, ctx.space or 'hall', sr=sr)
            bus.add_reverb(rv[:i1 - i0])
        out = bus.result()[:i1 - i0]
        pk = float(np.abs(out).max())
        if pk > 0.95:
            out = out * np.float32(0.95 / pk)
        buf = io.BytesIO()
        sf.write(buf, out, sr, format='WAV', subtype='PCM_16')
        return buf.getvalue()

    return _with_project(pdir, run)


def start(pid, body):
    """{from: <space name>} or {blank: true} -> {preset, note}."""
    pdir = project_dir(pid)
    if body.get('blank'):
        src = 'concert_hall_3d'
    else:
        src = body.get('from')
    if not src:
        raise ValueError('start from a space (from) or a blank room (blank)')

    def run():
        import presets
        p = presets.exact('spaces', src)
        if not isinstance(p, dict):
            raise KeyError(f'no space preset "{src}"')
        out = json.loads(json.dumps({k: v for k, v in p.items() if not k.startswith('_')}))
        return out, _origin(p, pdir)
    p, origin = _with_project(pdir, run)
    if body.get('blank'):
        p.update(name='', character='', note='')
        g = p['reflections']['geometry']
        g.update(width_m=8.0, depth_m=10.0, height_m=3.5, listener=dict(x=4.0, y=3.5, z=1.2), absorbers=[],
                 materials=dict(floor='wood', ceiling='plaster', walls='plaster'))
        p['room'].update(rt60=0.8, pre_delay_ms=8)
        p.pop('scenes', None)
        shape = str(body.get('shape') or 'box')
        if shape != 'box' or body.get('physical'):
            import rooms_physical
            if shape not in rooms_physical.SHAPES:
                raise ValueError(f'shape: one of {", ".join(rooms_physical.SHAPES)}')
            for k in ('width_m', 'depth_m', 'height_m'):
                g.pop(k, None)
            g.update(engine='physical', shape=shape, **rooms_physical.SHAPES[shape]['keys'])
            if shape == 'polyhedron':
                g['vertices'] = [[0, 0, 0], [10, 0, 0], [5, 9, 0], [0, 0, 6], [10, 0, 6], [5, 9, 6], [5, 3, 10]]
            g.pop('listener', None)
            return dict(preset=p, note=f'a blank {rooms_physical.SHAPES[shape]["label"].lower()} on the physical engine; '
                                       'the listener starts at the centre')
        return dict(preset=p, note='a blank shoebox: 8 x 10 x 3.5 m, wood floor, plaster walls; set rt60 from its physics')
    p['name'] = src
    return dict(preset=p, note=f'a copy of {src} ({origin}); save it under a new name' if origin == 'shipped'
                else f'{src}, this project\'s own room')


def _mid(bands, vals):
    import numpy as np
    sel = [v for b, v in zip(bands, vals) if 400.0 <= b <= 1250.0]
    return float(np.mean(sel or list(vals)))


def _rules(p):
    out = []
    ch = str(p.get('character') or '').strip()
    if not ch or len(ch) < 20 or 'TODO' in ch:
        out.append('character: one sentence on the place (the project gate requires it)')
    name = str(p.get('name') or '')
    if not NAME.match(name):
        out.append('name: lowercase letters, digits and _ (2 to 40), starting with a letter')
    for k in ('room', 'distance'):
        if not isinstance(p.get(k), dict):
            out.append(f'{k}: a space preset needs its "{k}" block (presets.py KINDS)')
    rt = (p.get('room') or {}).get('rt60')
    if not isinstance(rt, (int, float)) or not 0.05 <= float(rt) <= 30:
        out.append('room.rt60: the declared decay in seconds (0.05 to 30)')
    return out


def _geom_problems(geom, table):
    out = []
    for k in ('width_m', 'depth_m', 'height_m'):
        v = geom.get(k)
        if not isinstance(v, (int, float)) or not 0.5 <= float(v) <= 500:
            out.append(f'geometry.{k}: 0.5 to 500 m')
    if out:
        return out
    lis = geom.get('listener') or {}
    for ax, lim in (('x', 'width_m'), ('y', 'depth_m'), ('z', 'height_m')):
        v = lis.get(ax)
        if v is not None and not 0 < float(v) < float(geom[lim]):
            out.append(f'geometry.listener.{ax}: inside the box (0 to {geom[lim]} m)')
    known = {k.lower() for k in (table.get('surfaces') or {})}
    for s in SURFACES:
        m = (geom.get('materials') or {}).get(s)
        if m is not None and str(m).lower() not in known:
            out.append(f'geometry.materials.{s}: "{m}" is not in the material library ({", ".join(sorted(known))})')
    for i, a in enumerate(geom.get('absorbers') or []):
        if not isinstance(a, dict) or str(a.get('surface', '')).lower() not in known:
            out.append(f'geometry.absorbers[{i}]: a surface of the library')
        elif float(a.get('area_m2') or 0) < 0:
            out.append(f'geometry.absorbers[{i}].area_m2: an area (m2, 0 or more)')
    return out


def _measure_ir(ir, sr):
    """The IR measured back: the broadband energy decay curve (dB, every 5 ms) and T20 per octave band."""
    import numpy as np
    from scipy import signal
    x = np.asarray(ir, dtype=np.float64)
    mono = x.mean(axis=1) if x.ndim == 2 else x

    def edc(y):
        e = np.cumsum((y ** 2)[::-1])[::-1]
        return 10.0 * np.log10(np.maximum(e / max(e[0], 1e-30), 1e-12))

    def t20(curve):
        i5 = np.argmax(curve <= -5.0)
        i25 = np.argmax(curve <= -25.0)
        if not i5 or not i25 or i25 <= i5:
            return None
        tt = np.arange(i5, i25) / sr
        slope = np.polyfit(tt, curve[i5:i25], 1)[0]
        return None if slope >= 0 else float(-60.0 / slope)

    broad = edc(mono)
    step = int(0.005 * sr)
    pts = [[round(i / sr, 3), round(float(broad[i]), 2)] for i in range(0, len(broad), step) if broad[i] > -80]
    bands = []
    for fc in (125, 250, 500, 1000, 2000, 4000, 8000):
        lo, hi = fc / np.sqrt(2), min(fc * np.sqrt(2), sr / 2 - 200)
        sos = signal.butter(4, [lo, hi], 'band', fs=sr, output='sos')
        bands.append([fc, t20(edc(signal.sosfilt(sos, mono)))])
    early = np.abs(mono[:int(0.2 * sr)])
    hop = max(1, int(0.001 * sr))
    env = [round(float(20 * np.log10(max(early[i:i + hop].max(), 1e-9))), 1) for i in range(0, len(early) - hop, hop)]
    peak_i = int(np.argmax(np.abs(mono)))
    return dict(edc=pts, t20_bands=bands, t20=t20(broad), length_s=round(len(mono) / sr, 2),
                early_db=env, early_step_ms=1.0, onset_ms=round(peak_i / sr * 1000.0, 1))


def analyze(pid, body):
    """{preset, source?: {azimuth, elevation, distance}} -> every number of the room, from the engine.

    `problems` block a save; `warnings` are the project gate's (the declared decay disagreeing with the box)."""
    import numpy as np
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    p = {k: v for k, v in p.items() if k != 'for_an_ai'}     # the AI guide rides in an example; the engine never reads it
    src = body.get('source') or {}
    az, el, dist = float(src.get('azimuth', 0.0)), float(src.get('elevation', 0.0)), float(src.get('distance', 3.0))
    name = str(p.get('name') or 'room')
    tmp = tempfile.mkdtemp(prefix='mixer_room_')
    try:
        uname = 'ui_room_' + re.sub(r'[^a-z0-9_]', '', name.lower())[:24]
        _write_json(os.path.join(tmp, 'presets', 'spaces', uname + '.json'), dict(p, name=uname))

        def run():
            import project_gate
            from pathlib import Path
            from mix_engine import dsp_utils
            from spatial_hrtf import room as R
            out = dict(problems=_rules(p), warnings=[], geometry=None)
            refl = p.get('reflections') or {}
            geom = refl.get('geometry')
            room = p.get('room') or {}
            declared = room.get('rt60')
            if geom and R.physical(geom):
                import rooms_physical
                gp = rooms_physical.problems(geom)
                out['problems'] += gp
                if not gp:
                    try:
                        g = rooms_physical.analyze(geom, az, el, dist, rays=body.get('rays'))
                        g.update(declared=declared, agreement=None if not declared else round(g['traced_mid'] / float(declared), 2))
                        out['geometry'] = g
                    except Exception as exc:
                        out['problems'].append(f'room engine: {exc}')
            elif geom:
                try:
                    table = R.material_table(geom.get('material_set'))
                except KeyError as exc:
                    out['problems'].append(str(exc.args[0]))
                    table = None
                gp = _geom_problems(geom, table) if table else []
                out['problems'] += gp
                if table and not gp:
                    bands, t60 = R.eyring_rt60(geom)
                    vol, surf = R.volume_surface(geom)
                    extra, _ = R.absorbers(geom, table)
                    t_mid = _mid(bands, t60)
                    f_s = R.schroeder_hz(geom, t_mid)
                    mats = geom.get('materials') or {}
                    w, d, h = (float(geom[k]) for k in ('width_m', 'depth_m', 'height_m'))
                    areas = dict(floor=w * d, ceiling=w * d, walls=2 * h * (w + d))
                    absorb = []
                    for s in SURFACES:
                        m = mats.get(s, {'floor': 'wood'}.get(s, 'plaster'))
                        a = R.coefficients(table, m)
                        absorb.append(dict(surface=s, material=m, area_m2=round(areas[s], 1),
                                           sabins=[round(float(v) * areas[s], 1) for v in a],
                                           scattering=round(float(np.mean(R.scattering_coefficient(table, m))), 2)))
                    for i, a in enumerate(geom.get('absorbers') or []):
                        c = R.coefficients(table, a.get('surface'))
                        ar = max(0.0, float(a.get('area_m2', 0.0)))
                        absorb.append(dict(surface=f'absorber {i + 1}', material=a.get('surface'), area_m2=round(ar, 1),
                                           sabins=[round(float(v) * ar, 1) for v in c], scattering=None))
                    modes = []
                    for nx, ny, nz, f in R.modal_frequencies(geom, f_limit=max(60.0, min(f_s, 400.0)), max_modes=120):
                        k = sum(1 for n in (nx, ny, nz) if n)
                        modes.append(dict(n=[nx, ny, nz], f=round(float(f), 1),
                                          type={1: 'axial', 2: 'tangential', 3: 'oblique'}[k]))
                    taps = []
                    try:
                        for t in R.taps(geom, az, el, dist):
                            taps.append(dict(delay_ms=round(float(t['delay_ms']), 2), azimuth=round(t['azimuth'], 1),
                                             elevation=round(t['elevation'], 1), distance_m=round(t['distance_m'], 2),
                                             level_db=round(float(20 * np.log10(max(t['level'], 1e-9))), 1),
                                             scatter=round(float(np.mean(t['scatter'])), 2), image=list(t['image'])))
                    except Exception as exc:
                        out['warnings'].append(f'image sources: {exc}')
                    late = None
                    try:
                        lc = R.late_cfg(refl)
                        if lc:
                            late = dict(rt60_s=lc.get('rt60_s'), pre_delay_ms=lc.get('pre_delay_ms'),
                                        level_db=round(R.late_level_db(lc, geom), 1) if lc.get('level_db') is not None else None,
                                        auto=[k for k in ('rt60_s', 'pre_delay_ms', 'level_db') if (refl.get('late') or {}).get(k) == 'auto'])
                    except Exception as exc:
                        out['problems'].append(f'late: {exc}')
                    lost, spec = R.scattered_energy(geom, az, el, dist)
                    out['geometry'] = dict(
                        volume_m3=round(vol, 1), surface_m2=round(surf + extra, 1), bands_hz=bands,
                        eyring=[round(float(v), 3) for v in t60], eyring_mid=round(t_mid, 3), declared=declared,
                        agreement=None if not declared else round(t_mid / float(declared), 2),
                        schroeder_hz=round(f_s, 1), critical_m=round(R.critical_distance(geom, t_mid), 2),
                        mixing_ms=round(R.mixing_time_ms(geom), 1), absorption=absorb, modes=modes, taps=taps, late=late,
                        scattered_share=round(lost / max(lost + spec, 1e-12), 3),
                        return_hp_hz=round(R.return_band(p, {})[0], 1))
            try:
                out['warnings'] += project_gate.space_acoustics_warnings({'space': uname}, Path(tmp))
            except Exception as exc:
                out['warnings'].append(f'gate check: {exc}')
            out['warnings'] = [w.replace(uname, name) for w in out['warnings']]
            if not out['problems']:
                try:
                    sr = 44100
                    ir = dsp_utils.make_ir(dict(p), sr)
                    out['ir'] = _measure_ir(ir, sr)
                except Exception as exc:
                    out['problems'].append(f'impulse response: {exc}')
            return out
        return _with_project(pdir, run, extra_root=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _signal(pdir, body, sr):
    """The dry sound a room is heard with: the IR alone, a hand clap, or a segment of a stem of this project."""
    import numpy as np
    import soundfile as sf
    kind = body.get('signal') or 'clap'
    if kind == 'ir':
        y = np.zeros((int(0.01 * sr), 2), np.float32)
        y[0] = 1.0
        return y
    if kind == 'clap':
        # a test signal, not a sound of the piece: a 12 ms noise burst with a fast decay, the classic room probe
        rng = np.random.default_rng(7)
        n = int(0.012 * sr)
        b = rng.standard_normal(n) * np.exp(-np.arange(n) / (0.0025 * sr))
        y = np.zeros((int(0.05 * sr), 2), np.float32)
        y[:n, 0] = y[:n, 1] = 0.8 * b / max(1e-9, np.abs(b).max())
        return y
    if kind == 'stem':
        track = str(body.get('track') or '')
        path = os.path.join(pdir, 'stems', track + '.wav')
        if not re.match(r'^[\w\-. ]+$', track) or not os.path.isfile(path):
            raise ValueError(f'no stem "{track}" (render the project first)')
        info = sf.info(path)
        s0 = max(0.0, float(body.get('start_s') or 0.0))
        dur = min(MAX_AUDITION_S, max(0.5, float(body.get('length_s') or 6.0)))
        start_f = int(s0 * info.samplerate)
        if start_f >= info.frames:
            start_f = 0
        y, fs = sf.read(path, start=start_f, stop=int(start_f + dur * info.samplerate), dtype='float32', always_2d=True)
        if not len(y):
            y = np.zeros((int(0.5 * sr), 2), dtype=np.float32)
            fs = sr
        if fs != sr:
            from scipy.signal import resample_poly
            y = resample_poly(y, sr, fs, axis=0).astype(np.float32)
        if y.shape[1] == 1:
            y = np.repeat(y, 2, axis=1)
        return y[:, :2]
    if kind == 'upload':
        # the person's own recording (a voice, a guitar, a loop), sent as base64: any format soundfile reads
        import base64
        raw = body.get('audio_b64') or ''
        if not raw:
            raise ValueError('upload: no audio sent')
        if len(raw) > MAX_UPLOAD_B64:
            raise ValueError(f'upload: the file is larger than {MAX_UPLOAD_B64 * 3 // 4 // 1_000_000} MB; trim it first')
        try:
            y, fs = sf.read(io.BytesIO(base64.b64decode(raw)), dtype='float32', always_2d=True)
        except Exception as exc:
            raise ValueError(f'upload: not an audio file soundfile can read ({exc})')
        return _fit(y, fs, sr, body)
    if kind == 'instrument':
        # an instrument of the engine (a modelled or hybrid preset), played dry by the same render as its designer
        y, fs = _instrument_phrase(pdir, body)
        return _fit(y, fs, sr, dict(body, start_s=0.0))
    raise ValueError('signal: ir, clap, stem, upload or instrument')


def _fit(y, fs, sr, body):
    """A dry signal cut to the audition window, resampled to sr, as a stereo pair."""
    import numpy as np
    s0 = max(0.0, float(body.get('start_s') or 0.0))
    dur = min(MAX_AUDITION_S, max(0.5, float(body.get('length_s') or MAX_AUDITION_S)))
    a = int(s0 * fs)
    if a >= len(y):
        a = 0
    y = y[a:a + int(dur * fs)]
    if not len(y):
        y, fs = np.zeros((int(0.5 * sr), 2), dtype=np.float32), sr
    if fs != sr:
        from scipy.signal import resample_poly
        y = resample_poly(y, sr, fs, axis=0).astype(np.float32)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    return np.ascontiguousarray(y[:, :2], dtype=np.float32)


# the phrase an instrument plays for a room: a rising broken chord and a held note, so attacks and a release are heard
PHRASE_STEPS = ((0, 0.5, 0, 0.8), (0.5, 0.5, 4, 0.65), (1.0, 0.5, 7, 0.7), (1.5, 0.5, 12, 0.85), (2.5, 2.5, 7, 0.75))


def _instrument_phrase(pdir, body):
    """(audio, sr) of a short dry phrase by the named model or hybrid preset (designer.audition, room none)."""
    import soundfile as sf
    import designer
    name = str(body.get('instrument') or '')
    if not re.match(r'^[\w\-. ]+$', name):
        raise ValueError('instrument: a model or hybrid preset name')
    pid = body['_pid']
    last = None
    for kind in ('model', 'hybrid'):
        try:
            preset = designer.start(pid, {'kind': kind, 'from': name})['preset']
        except (KeyError, ValueError) as exc:
            last = exc
            continue
        lo, hi = (preset.get('range') or [48, 84])[:2]
        root = int(max(lo, min(hi - 12, (lo + hi) // 2 - 6)))
        notes = [[t, d, min(hi, root + st), v] for t, d, st, v in PHRASE_STEPS]
        wav = designer.audition(pid, {'kind': kind, 'preset': preset, 'notes': notes, 'bpm': 96, 'room': None})
        y, fs = sf.read(io.BytesIO(wav), dtype='float32', always_2d=True)
        return y, fs
    raise ValueError(f'no model or hybrid preset "{name}" ({last})')


def audition(pid, body):
    """{preset, signal: ir|clap|stem|upload|instrument, track?, audio_b64?, instrument?, start_s?, length_s?, send?, ir_only?}
    -> WAV: the dry sound plus send x (sound * IR); with ir_only, the IR alone (float)."""
    import numpy as np
    import soundfile as sf
    from scipy.signal import fftconvolve
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    bad = _rules(dict(p, name=p.get('name') or 'room_x', character=p.get('character') or 'x' * 30))
    if bad:
        raise ValueError('; '.join(bad))
    sr = 44100

    def run():
        from mix_engine import dsp_utils
        return np.asarray(dsp_utils.make_ir(dict(p), sr), dtype=np.float32)
    ir = _with_project(pdir, run)
    n = min(len(ir), int(TAIL_S * sr))
    ir = ir[:n].copy()
    fade = min(n, int(0.4 * sr))
    ir[n - fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    if body.get('ir_only'):
        # the engine's impulse response itself, unscaled (32-bit float), for a live convolver in the browser
        buf = io.BytesIO()
        sf.write(buf, ir.astype(np.float32), sr, format='WAV', subtype='FLOAT')
        return buf.getvalue()
    y = _signal(pdir, dict(body, _pid=pid), sr)
    send = float(body.get('send') if body.get('send') is not None else 0.5)
    if not 0.0 <= send <= 2.0:
        raise ValueError('send is 0..2')
    from spatial_hrtf import _rust_ops
    wet = _rust_ops.stereo_convolve(y, ir)
    if wet is None:
        wet = np.stack([fftconvolve(y[:, c], ir[:, min(c, ir.shape[1] - 1)]) for c in range(2)], axis=1)
    out = np.zeros_like(wet)
    if (body.get('signal') or 'clap') != 'ir' and not body.get('wet_only'):
        out[:len(y)] = y
    out = out + send * wet
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out *= 0.98 / peak
    buf = io.BytesIO()
    sf.write(buf, out.astype(np.float32), sr, format='WAV', subtype='PCM_16')
    return buf.getvalue()


def save(pid, body):
    """{preset, overwrite?, use?: bool} -> presets/spaces/<name>.json (and the score's `space` when `use`)."""
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    res = analyze(pid, dict(preset=p))
    if res['problems']:
        return dict(ok=False, problems=res['problems'])
    name = p['name']

    import presets
    if presets.is_shipped('spaces', name):
        return dict(ok=False, problems=[f'"{name}" is a shipped space: save your room under a new name'])
    root, where = preset_root(pdir, body)
    path = os.path.join(root, 'spaces', name + '.json')
    if os.path.exists(path) and not body.get('overwrite'):
        return dict(ok=False, exists=True, problems=[f'presets/spaces/{name}.json exists in {where}'])
    score_path = None
    if body.get('use') and body.get('to') != 'library':     # a library save writes the room alone, never a score
        score_path, _ = pick_score(pdir, body.get('score'))
        if not score_path:
            return dict(ok=False, problems=['the project has no score'])
    out = {path: p}
    note = ''
    if score_path:
        score = load_json_strict(score_path, {}) or {}
        note = f'score space: {score.get("space")} -> {name}'
        score['space'] = name
        out[score_path] = score
    bdir = write_all(pdir, out)                     # the space and the score land together or not at all
    written = [_show(f, pdir) for f in out]
    return dict(ok=True, written=written, name=name, note=note, warnings=res['warnings'], backup=bdir)


def material(pid, body):
    """{spec} -> one material's curves (the custom-material editor draws them while a knob turns)."""
    import rooms_physical
    return _with_project(project_dir(pid), lambda: rooms_physical.material(body.get('spec')))


def outdoor(pid, body):
    """{cfg, audition?: signal|null, ...} -> the outdoor path's response (JSON), or the sound across it (WAV)."""
    import rooms_physical
    pdir = project_dir(pid)
    cfg = body.get('cfg') or {}
    if not isinstance(cfg, dict):
        raise ValueError('cfg: the outdoor block')
    for k, v in cfg.items():
        if k in rooms_physical.OUTDOOR and isinstance(v, (int, float)):
            lo, hi = rooms_physical.OUTDOOR[k][:2]
            if not lo <= float(v) <= hi:
                raise ValueError(f'outdoor.{k}: {lo:g} to {hi:g}')
    if not body.get('audition'):
        return _with_project(pdir, lambda: rooms_physical.outdoor_response(cfg))
    sr = 44100
    y = _signal(pdir, dict(body, signal=body.get('audition'), _pid=pid), sr)
    return _with_project(pdir, lambda: rooms_physical.outdoor_wav(cfg, y, sr))


_IMPULSE_CACHE = {}


def impulse(pid, body):
    """{preset | space, sr?, max_s?} -> WAV: the stereo bus impulse response of a room (mix_engine.dsp_utils.make_ir),
    what the page's live preview convolves the room send with. `space` names a preset the project resolves."""
    import hashlib
    import numpy as np
    import soundfile as sf
    pdir = project_dir(pid)
    sr = int(body.get('sr') or 48000)
    if sr not in (44100, 48000):
        raise ValueError('sr: 44100 or 48000')

    def run():
        import presets
        from mix_engine import dsp_utils
        if body.get('space'):
            raw = presets.exact('spaces', str(body['space']))
            if not isinstance(raw, dict):
                raise KeyError(f'no space preset "{body["space"]}"')
            p = _clean(raw)
        else:
            p = _clean(body.get('preset'))
        key = hashlib.sha1(json.dumps([p, sr], sort_keys=True, default=str).encode()).hexdigest()
        if key not in _IMPULSE_CACHE:
            if len(_IMPULSE_CACHE) >= 8:
                _IMPULSE_CACHE.pop(next(iter(_IMPULSE_CACHE)))
            _IMPULSE_CACHE[key] = np.asarray(dsp_utils.make_ir(dict(p), sr), dtype=np.float32)
        return _IMPULSE_CACHE[key]
    ir = _with_project(pdir, run)
    n = min(len(ir), int(float(body.get('max_s') or 12.0) * sr))
    ir = ir[:n].copy()
    fade = min(n, int(0.3 * sr))
    ir[n - fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    buf = io.BytesIO()
    sf.write(buf, ir, sr, format='WAV', subtype='FLOAT')
    return buf.getvalue()

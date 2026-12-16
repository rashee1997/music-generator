"""A test setup for the instrument designer (format "testbed/1"): how a design is listened to, as JSON an AI can write.

It is not part of any instrument. It holds the designer's test rack (EQ, up to three effects, a room), where the sound
sits (azimuth, elevation, distance, width), and optionally an arrangement: several parts played together, each an
ordinary score track (name, instrument, notes, dynamics) with its own rack and placement, so an instrument can be
heard in context. A part whose instrument is "@design" plays the preset being edited. Setups are saved per project in
presets/testbeds/<name>.json. The rack itself runs in the browser (testrack.js); the parts are rendered here by the
engine, exactly as a score renders them.
"""
import io
import json
import os
import re

from common import ROOT, _load_json
from projects import project_dir

FORMAT = 'testbed/1'
FOLDER = os.path.join('presets', 'testbeds')
ROOMS = ('small_room', 'studio', 'chamber', 'plate', 'hall', 'cathedral')      # testrack.js ROOMS
EQ = {'low_db': (-12.0, 12.0, 0.0), 'mid_db': (-12.0, 12.0, 0.0), 'mid_hz': (200.0, 6000.0, 1000.0), 'high_db': (-12.0, 12.0, 0.0)}
PLACE = {'azimuth': (-180.0, 180.0, 0.0), 'elevation': (-90.0, 90.0, 0.0), 'distance': (0.3, 50.0, 1.0), 'width': (0.0, 1.0, 1.0)}
MAX_FX, MAX_PARTS, MAX_NOTES, MAX_SECONDS = 3, 8, 256, 32.0
TOP_KEYS = {'format', 'name', 'about', 'bpm', 'rack', 'place', 'parts'}
PART_KEYS = {'name', 'instrument', 'notes', 'dynamics', 'rack', 'place', 'gain_db', 'mute'}
HELP = {
    'rack.eq': 'low_db (120 Hz shelf), mid_db at mid_hz (a bell), high_db (8 kHz shelf): dB -12..12, mid_hz 200..6000',
    'rack.fx': f'up to {MAX_FX} effects in order: {{type, mix 0..1}}; type is an effect of the fx library (not reverb: use the room)',
    'rack.room': f'{{preset: {"|".join(ROOMS)}, amount 0..1}}, or null for none',
    'place': 'azimuth -180..180 degrees (0 ahead, 90 right, -90 left), elevation -90..90, distance 0.3..50 m, width 0..1 (0 mono)',
    'parts': f'up to {MAX_PARTS} score tracks played together: {{name, instrument ("@design" = the preset being edited, '
             'synth:<model>, hybrid:<name>, a GM name), notes [[beat, beats, midi, vel 0..1], ...], dynamics [[beat, 0..1], ...], '
             'gain_db -40..12, mute, rack, place}',
}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _fx_types():
    lib = _load_json(os.path.join(ROOT, 'references', 'data', 'presets', 'fx', 'effects.json'), {}) or {}
    return {k for k in (lib.get('effects') or {}) if k != 'reverb'}


def _bounded(where, obj, spec, out):
    if not isinstance(obj, dict):
        out.append(f'{where} must be an object')
        return
    for k, x in obj.items():
        if k not in spec:
            out.append(f'{where}.{k} is not a setting (allowed: {", ".join(spec)})')
        elif not _num(x) or not spec[k][0] <= x <= spec[k][1]:
            out.append(f'{where}.{k}={x!r}: needs a number from {spec[k][0]:g} to {spec[k][1]:g}')


def _rack_problems(where, r, out, fx_types):
    if not isinstance(r, dict):
        out.append(f'{where} must be an object (on, eq, fx, room)')
        return
    for k in r:
        if k not in ('on', 'eq', 'fx', 'room'):
            out.append(f'{where}.{k} is not a rack setting (on, eq, fx, room)')
    if 'on' in r and not isinstance(r['on'], bool):
        out.append(f'{where}.on must be true or false')
    if 'eq' in r:
        _bounded(f'{where}.eq', r['eq'], EQ, out)
    fx = r.get('fx')
    if fx is not None:
        if not isinstance(fx, list) or len(fx) > MAX_FX:
            out.append(f'{where}.fx must be a list of at most {MAX_FX} effects')
        else:
            for i, e in enumerate(fx):
                w = f'{where}.fx[{i}]'
                if not isinstance(e, dict) or set(e) - {'type', 'mix'}:
                    out.append(f'{w} must be {{type, mix}}')
                    continue
                if e.get('type') not in fx_types:
                    out.append(f'{w}.type={e.get("type")!r} is not an effect of the fx library ({", ".join(sorted(fx_types)[:12])}…)')
                if 'mix' in e and not (_num(e['mix']) and 0 <= e['mix'] <= 1):
                    out.append(f'{w}.mix needs a number from 0 to 1')
    room = r.get('room')
    if room is not None:
        if not isinstance(room, dict) or set(room) - {'preset', 'amount'}:
            out.append(f'{where}.room must be {{preset, amount}} or null')
        else:
            if room.get('preset') not in ROOMS:
                out.append(f'{where}.room.preset must be one of {", ".join(ROOMS)}')
            if 'amount' in room and not (_num(room['amount']) and 0 <= room['amount'] <= 1):
                out.append(f'{where}.room.amount needs a number from 0 to 1')


def note_list(where, notes, out):
    """[[beat, beats, midi, vel 0..1], ...] or [{t, d, p, v}, ...] -> the same as [t, d, p, v] lists (the audition form)."""
    res = []
    if not isinstance(notes, list) or not notes or len(notes) > MAX_NOTES:
        out.append(f'{where} must be a list of 1 to {MAX_NOTES} notes')
        return res
    for j, n in enumerate(notes):
        if isinstance(n, dict):
            n = [n.get('t'), n.get('d'), n.get('p'), n.get('v')]
        if not (isinstance(n, list) and len(n) >= 4 and all(_num(x) for x in n[:4])):
            out.append(f'{where}[{j}] must be [beat, beats, midi, velocity]')
            continue
        t, d, p, v = (float(x) for x in n[:4])
        v = v / 127.0 if v > 1 else v
        if not (t >= 0 and d > 0 and 0 <= p <= 127 and 0 < v <= 1):
            out.append(f'{where}[{j}]={n!r}: beat >= 0, beats > 0, midi 0..127, velocity 0..1 (or 1..127)')
            continue
        res.append([t, d, p, v])
    return res


def problems(tb):
    """Every reason a test setup is refused (empty = good)."""
    out = []
    if not isinstance(tb, dict):
        return ['a test setup must be a JSON object']
    for k in tb:
        if k not in TOP_KEYS:
            out.append(f'"{k}" is not a test-setup key (allowed: {", ".join(sorted(TOP_KEYS))})')
    if tb.get('format', FORMAT) != FORMAT:
        out.append(f'format must be "{FORMAT}"')
    if 'name' in tb and not (isinstance(tb['name'], str) and re.fullmatch(r'[a-z0-9_]{1,48}', tb['name'])):
        out.append('name must be lowercase letters, digits and _')
    if 'about' in tb and not isinstance(tb['about'], str):
        out.append('about must be text (what this setup is for)')
    if 'bpm' in tb and not (_num(tb['bpm']) and 30 <= tb['bpm'] <= 300):
        out.append('bpm needs a number from 30 to 300')
    fx_types = _fx_types()
    if 'rack' in tb:
        _rack_problems('rack', tb['rack'], out, fx_types)
    if 'place' in tb:
        _bounded('place', tb['place'], PLACE, out)
    parts = tb.get('parts')
    if parts is not None:
        if not isinstance(parts, list) or len(parts) > MAX_PARTS:
            out.append(f'parts must be a list of at most {MAX_PARTS} parts')
            parts = []
        bpm = float(tb.get('bpm') or 96) if _num(tb.get('bpm')) else 96.0
        for i, p in enumerate(parts):
            w = f'parts[{i}]'
            if not isinstance(p, dict):
                out.append(f'{w} must be an object')
                continue
            for k in p:
                if k not in PART_KEYS:
                    out.append(f'{w}.{k} is not a part key (allowed: {", ".join(sorted(PART_KEYS))})')
            if not isinstance(p.get('instrument'), str) or not p['instrument']:
                out.append(f'{w}.instrument must name an instrument ("@design", synth:<model>, hybrid:<name>, a GM name)')
            ns = note_list(f'{w}.notes', p.get('notes'), out)
            if ns and max(t + d for t, d, _p, _v in ns) * 60.0 / bpm > MAX_SECONDS:
                out.append(f'{w} lasts longer than {MAX_SECONDS:.0f} s at {bpm:g} bpm')
            dyn = p.get('dynamics')
            if dyn is not None and not (isinstance(dyn, list) and all(isinstance(x, list) and len(x) == 2 and all(_num(y) for y in x)
                                                                        and x[0] >= 0 and 0 <= x[1] <= 1.5 for x in dyn)):
                out.append(f'{w}.dynamics must be [[beat, level 0..1.5], ...]')
            if 'gain_db' in p and not (_num(p['gain_db']) and -40 <= p['gain_db'] <= 12):
                out.append(f'{w}.gain_db needs a number from -40 to 12')
            if 'mute' in p and not isinstance(p['mute'], bool):
                out.append(f'{w}.mute must be true or false')
            if 'rack' in p:
                _rack_problems(f'{w}.rack', p['rack'], out, fx_types)
            if 'place' in p:
                _bounded(f'{w}.place', p['place'], PLACE, out)
    return out


EXAMPLE = {
    'format': FORMAT, 'name': 'design_with_cello_and_pad', 'about': 'The design as a lead in a hall, with a cello under it', 'bpm': 90,
    'rack': {'on': True, 'eq': {'low_db': 0, 'mid_db': -1.5, 'mid_hz': 2500, 'high_db': 1}, 'fx': [], 'room': {'preset': 'hall', 'amount': 0.3}},
    'place': {'azimuth': 0, 'elevation': 0, 'distance': 2, 'width': 0.8},
    'parts': [
        {'name': 'lead', 'instrument': '@design', 'notes': [[0, 2, 67, 0.7], [2, 1, 69, 0.75], [3, 3, 71, 0.8]],
         'dynamics': [[0, 0.3], [3, 1.0], [6, 0.5]], 'place': {'azimuth': -20, 'elevation': 0, 'distance': 2, 'width': 0.5}},
        {'name': 'bass', 'instrument': 'cello', 'notes': [[0, 3, 43, 0.6], [3, 3, 47, 0.6]], 'gain_db': -4,
         'rack': {'eq': {'low_db': 2, 'mid_db': 0, 'mid_hz': 1000, 'high_db': -3}},
         'place': {'azimuth': 30, 'elevation': 0, 'distance': 4, 'width': 0.6}},
    ],
}


def schema_info():
    return dict(format=FORMAT, rooms=list(ROOMS), eq={k: list(v) for k, v in EQ.items()}, place={k: list(v) for k, v in PLACE.items()},
                limits=dict(fx=MAX_FX, parts=MAX_PARTS, notes=MAX_NOTES, seconds=MAX_SECONDS), help=HELP, fx=sorted(_fx_types()))


# ---------------------------------------------------------------- the API
def check(pid, body):
    tb = body.get('testbed')
    return dict(problems=problems(tb))


def example(pid, body):
    return dict(testbed=json.loads(json.dumps(EXAMPLE)), schema=schema_info())


def _dir(pid):
    return os.path.join(project_dir(pid), FOLDER)


def list_(pid):
    d = _dir(pid)
    names = sorted(f[:-5] for f in os.listdir(d) if f.endswith('.json')) if os.path.isdir(d) else []
    return dict(testbeds=names, schema=schema_info())


def load(pid, body):
    name = str(body.get('name') or '')
    if not re.fullmatch(r'[a-z0-9_]{1,48}', name):
        raise ValueError('name must be lowercase letters, digits and _')
    path = os.path.join(_dir(pid), name + '.json')
    if not os.path.exists(path):
        raise KeyError(f'no test setup "{name}" in this project')
    with open(path, encoding='utf-8') as fh:
        return dict(testbed=json.load(fh))


def save(pid, body):
    tb = body.get('testbed')
    bad = problems(tb)
    if not bad and not tb.get('name'):
        bad = ['name the test setup before saving it']
    if bad:
        return dict(ok=False, problems=bad)
    tb = dict(tb, format=FORMAT)
    os.makedirs(_dir(pid), exist_ok=True)
    path = os.path.join(_dir(pid), tb['name'] + '.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(tb, fh, indent=2)
    return dict(ok=True, name=tb['name'], path=os.path.relpath(path, project_dir(pid)))


def part(pid, body):
    """{part, bpm} -> a WAV of one arrangement part, rendered by the engine as a score track (dry: the rack and the
    placement are the browser's). "@design" parts are rendered by the designer's own audition instead."""
    p, bpm = body.get('part'), float(body.get('bpm') or 96)
    bad = problems({'bpm': bpm, 'parts': [p]})
    if bad:
        raise ValueError('; '.join(bad))
    if p['instrument'] == '@design':
        raise ValueError('an "@design" part is rendered by the designer audition')
    import numpy as np
    import soundfile as sf
    import designer
    notes = [dict(t=t, d=d, p=int(round(m)), v=v) for t, d, m, v in note_list('notes', p['notes'], [])]
    pdir = project_dir(pid)

    def run():
        import render_natural as rn
        import soundbank
        from humanize_engine.timemap import tempo_map_for
        tm = tempo_map_for({'bpm': bpm, 'ts': [4, 4]})
        tr = dict(name=p.get('name') or 'part', instrument=p['instrument'], role='melody', notes=notes)
        if p.get('dynamics'):
            tr['dynamics'] = sorted(p['dynamics'])
        return rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5), rn.SR
    y, sr = designer._with_project(pdir, run)
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 2 and y.shape[0] in (1, 2) and y.shape[1] > 2:
        y = y.T
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.98:
        y = y * (0.98 / peak)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format='WAV', subtype='PCM_16')
    return buf.getvalue()

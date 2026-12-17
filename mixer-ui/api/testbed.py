"""A test setup for the instrument designer (format "testbed/1"): how a design is listened to, as JSON an AI can write.

It is not part of any instrument. It holds the designer's test rack (EQ, up to three effects, a room), where the sound
sits (azimuth, elevation, distance, width), and optionally an arrangement: several parts played together, each an
ordinary score track (name, instrument, notes, dynamics) with its own rack and placement, so an instrument can be
heard in context. A part whose instrument is "@design" plays the preset being edited; "inst:<name>" plays one of the
setup's own `instruments` (whole instrument/2 or hybrid presets written inline, checked by the engine like a saved
one); "sfz:<library>/<instrument>" a registered SFZ library; a General MIDI name the SoundFont. Setups are saved per project in
presets/testbeds/<name>.json. The rack itself runs in the browser (testrack.js); the parts are rendered here by the
engine, exactly as a score renders them.
"""
import io
import json
import os
import re
import shutil
import tempfile

from common import ROOT, TEST_SECONDS, _load_json
from projects import project_dir
import roles

FORMAT = 'testbed/1'
FOLDER = os.path.join('presets', 'testbeds')
ROOMS = ('small_room', 'studio', 'chamber', 'plate', 'hall', 'cathedral')      # testrack.js ROOMS
EQ = {'low_db': (-12.0, 12.0, 0.0), 'mid_db': (-12.0, 12.0, 0.0), 'mid_hz': (200.0, 6000.0, 1000.0), 'high_db': (-12.0, 12.0, 0.0)}
PLACE = {'azimuth': (-180.0, 180.0, 0.0), 'elevation': (-90.0, 90.0, 0.0), 'distance': (0.3, 50.0, 1.0), 'width': (0.0, 1.0, 1.0)}
MAX_FX, MAX_PARTS, MAX_NOTES, MAX_INSTRUMENTS = 3, 8, 1024, 20
MAX_SECONDS = TEST_SECONDS[2]        # the shared test length range (common.TEST_SECONDS: 30-180 s)
TOP_KEYS = {'format', 'name', 'about', 'research', 'bpm', 'instruments', 'rack', 'place', 'parts', 'room', 'groups', 'loudness_lufs', 'for_an_ai'}
RESEARCH_KEYS = {'goal', 'references', 'sources', 'choices'}
LUFS_RANGE = (-36.0, -6.0)
DEFAULT_LUFS = -18.0                       # what an arrangement plays and exports at when its JSON sets no loudness_lufs (designer.js)
# glue per part group: a light bus compressor and a send to the setup's one shared room, so the parts sound like one
# arrangement. Starting values (not measured). threshold dBFS, ratio, attack/release ms, makeup dB, send 0..1
GLUE = {
    'none':         dict(threshold=0, ratio=1, attack=10, release=100, makeup=0, send=0, about='no glue'),
    'light':        dict(threshold=-18, ratio=2, attack=30, release=250, makeup=1, send=0.15, about='gentle bus compression, a little room'),
    'strings_pad':  dict(threshold=-20, ratio=1.8, attack=40, release=400, makeup=1, send=0.3, about='slow glue and more room for sustained parts'),
    'percussion':   dict(threshold=-16, ratio=3, attack=8, release=120, makeup=1.5, send=0.08, about='tighter, faster glue and little room for hits'),
    'lead':         dict(threshold=-16, ratio=2.5, attack=15, release=180, makeup=1, send=0.12, about='holds a melody steady in front'),
    'ambient_wash': dict(threshold=-24, ratio=1.5, attack=60, release=600, makeup=1, send=0.45, about='soft glue, deep in the room'),
}
GROUP_KEYS = {'glue', 'send', 'gain_db'}
AI_KEY = 'for_an_ai'     # the guide carried inside an example, so one copy of the JSON is a whole prompt; ignored on Apply, dropped on save
PART_KEYS = {'name', 'group', 'instrument', 'sfz', 'notes', 'dynamics', 'rack', 'place', 'gain_db', 'mute', 'role', 'humanize'}
# the effects the browser test rack plays live (fx.js SUPPORT live/approx, reverb aside: the rack's room is the reverb);
# every effect of the library can go in an instrument's saved fx chain, which the engine renders (fx_engine)
RACK_FX = ('delay', 'tremolo', 'autopan', 'ring_mod', 'compressor', 'stereo_width', 'chorus', 'flanger', 'phaser',
           'ping_delay', 'distortion', 'saturator', 'bitcrush', 'gate_pulse', 'tilt_eq', 'filter_sweep', 'exciter', 'air',
           'parallel_comp', 'band_width', 'tape_wobble', 'resonator_bank', 'transient', 'de_esser')
NAME = re.compile(r'[a-z0-9_]{1,48}')
HELP = {
    'rack.eq': 'low_db (120 Hz shelf), mid_db at mid_hz (a bell), high_db (8 kHz shelf): dB -12..12, mid_hz 200..6000',
    'instruments': f'up to {MAX_INSTRUMENTS} invented instruments by name: a whole instrument/2 or hybrid preset each, checked by the engine; parts play them as "inst:<name>"',
    'rack.fx': f'up to {MAX_FX} effects in order: {{type, mix 0..1, any of its parameters}}; type is an effect the test rack plays (not reverb: use the room)',
    'rack.room': f'{{preset: {"|".join(ROOMS)}, amount 0..1}}, or null for none',
    'place': 'azimuth -180..180 degrees (0 ahead, 90 right, -90 left), elevation -90..90, distance 0.3..50 m (mostly more room; level 0 dB to 2 m, -3 at 5 m, -8 at 12 m), width 0..1 (0 mono)',
    'parts': f'up to {MAX_PARTS} score tracks played together: {{name, instrument ("@design" = the preset being edited, '
             'inst:<name>, sfz:<library>/<instrument>, synth:<model>, hybrid:<name>, a GM name), notes [[beat, beats, midi, vel 0..1], ...], dynamics [[beat, 0..1.5], ...], '
             'gain_db -40..12, mute, group, rack, place, role (melody | chord | pad | bass | arp | counter | texture, '
             'default melody: a chord part rolls its chords, a pad keeps its slow pitch life), '
             'humanize (tight | natural | loose | rubato | punchy | bouncy, default natural)}',
    'group': 'a part\'s group name (lowercase a-z 0-9 _, e.g. strings, percussion): parts in one group play, solo and mute together',
}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _fx_lib():
    return (_load_json(os.path.join(ROOT, 'references', 'data', 'presets', 'fx', 'effects.json'), {}) or {}).get('effects') or {}


def _fx_types():
    lib = _fx_lib()
    return {k: (lib[k].get('params') or {}) for k in RACK_FX if k in lib}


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
                if not isinstance(e, dict):
                    out.append(f'{w} must be {{type, mix, ...its parameters}}')
                    continue
                if e.get('type') not in fx_types:
                    out.append(f'{w}.type={e.get("type")!r} is not an effect the test rack plays ({", ".join(sorted(fx_types))})')
                    continue
                if 'mix' in e and not (_num(e['mix']) and 0 <= e['mix'] <= 1):
                    out.append(f'{w}.mix needs a number from 0 to 1')
                prm = fx_types[e['type']]
                for k, x in e.items():
                    if k in ('type', 'mix'):
                        continue
                    if k not in prm:
                        out.append(f'{w}.{k} is not a parameter of {e["type"]} ({", ".join(prm) or "none"})')
                    elif 'choices' in prm[k]:
                        if x not in prm[k]['choices']:
                            out.append(f'{w}.{k}={x!r}: one of {", ".join(map(str, prm[k]["choices"]))}')
                    elif not _num(x) or not (prm[k].get('min') if prm[k].get('min') is not None else -1e9) <= x <= (prm[k].get('max') if prm[k].get('max') is not None else 1e9):
                        out.append(f'{w}.{k}={x!r}: needs a number from {prm[k].get("min")} to {prm[k].get("max")}')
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


TYPES = ('hybrid', 'model')   # an arrangement instrument says which it is: "type": "hybrid" (layers) or "model" (instrument/2)


def bare(p):
    """An inline instrument as the engine reads it: without the arrangement's "type" key."""
    return {k: v for k, v in p.items() if k != 'type'} if isinstance(p, dict) else p


def typed(tb):
    """The setup with "type" first on each of its instruments (the one key that says hybrid or model)."""
    insts = tb.get('instruments')
    if isinstance(insts, dict):
        tb = dict(tb, instruments={n: ({'type': inst_kind(p), **bare(p)} if inst_kind(p) else p) for n, p in insts.items()})
    return tb


def inst_kind(p):
    """'model' (instrument/2: engine or voices) or 'hybrid' (layers) for an inline instrument, None otherwise."""
    if not isinstance(p, dict):
        return None
    if str(p.get('engine') or '').startswith('instrument/') or 'voices' in p:
        return 'model'
    return 'hybrid' if 'layers' in p else None


def _staged(pid, instruments, fn):
    """Run fn with the setup's own instruments written where the engine finds them (a temporary root that wins over
    the project), so "inst:<name>" plays as synth:<name> / hybrid:<name> and a hybrid layer can name an inline model."""
    import designer
    tmp = tempfile.mkdtemp(prefix='mixer_testbed_')
    try:
        for n, p in (instruments or {}).items():
            k = inst_kind(p)
            if not k:
                continue
            d = os.path.join(tmp, 'presets', designer.KINDS[k])
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, n + '.json'), 'w', encoding='utf-8') as fh:
                json.dump(dict(bare(p), name=n), fh)
        return designer._with_project(project_dir(pid), fn, extra_root=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def resolved(part, instruments):
    """(instrument, sfz block or None) a score track plays for a part's instrument reference."""
    ref = part['instrument']
    if ref.startswith('inst:'):
        n = ref[5:]
        return ('synth:' if inst_kind((instruments or {}).get(n)) == 'model' else 'hybrid:') + n, None
    if ref.startswith('sfz:'):
        lib, _, inst = ref[4:].partition('/')
        return inst or 'piano', dict(library=lib, **({'instrument': inst} if inst else {}))
    return ref, part.get('sfz')


def _engine_problems(pid, tb, out):
    """The engine's own checks on the setup's instruments and the SFZ libraries its parts name (needs the project)."""
    insts = tb.get('instruments') if isinstance(tb.get('instruments'), dict) else {}
    libs_needed = set()
    for i, p in enumerate(tb.get('parts') or []):
        if isinstance(p, dict) and isinstance(p.get('instrument'), str):
            _inst, blk = resolved(p, insts)
            if blk and blk.get('library'):
                libs_needed.add((f'parts[{i}]', blk['library'], blk.get('instrument')))
    for n, p in insts.items():
        for j, ly in enumerate(p.get('layers') or [] if isinstance(p, dict) else []):
            if isinstance(ly, dict) and ly.get('source') == 'sfz':
                libs_needed.add((f'instruments.{n}.layers[{j}]', ly.get('library'), ly.get('instrument')))

    def run():
        import designer
        import presets
        res = []
        for n, p in insts.items():
            k = inst_kind(p)
            try:
                res += [f'instruments.{n}: {b}' for b in designer._engine_problems(k, designer._clean(k, dict(bare(p), name=n)))]
            except Exception as exc:                     # a malformed preset is a problem, not a crash
                res.append(f'instruments.{n}: {exc}')
        libs = presets.load('sfzlib')
        for where, lib, inst in sorted(libs_needed, key=str):
            e = libs.get(lib)
            if not e:
                res.append(f'{where}: SFZ library "{lib}" is not registered in this project or your library '
                           f'(add it with + Add SFZ library; registered: {", ".join(sorted(libs)) or "none"})')
            elif inst and inst not in (e.get('instruments') or {}):
                res.append(f'{where}: "{lib}" has no instrument "{inst}" ({", ".join(sorted(e.get("instruments") or {})[:12])})')
        return res
    out += _staged(pid, insts, run)


def problems(tb, pid=None):
    """Every reason a test setup is refused (empty = good). With a project, the setup's inline instruments are
    also checked by the engine exactly as the designer checks a preset, and the SFZ libraries its parts name."""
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
    ai = tb.get(AI_KEY)
    if ai is not None and not (isinstance(ai, str) or (isinstance(ai, list) and all(isinstance(x, str) for x in ai))):
        out.append(f'{AI_KEY} must be text or a list of text lines (the instructions for an AI; ignored on Apply)')
    if 'about' in tb and not isinstance(tb['about'], str):
        out.append('about must be text (what this setup is for)')
    if 'bpm' in tb and not (_num(tb['bpm']) and 30 <= tb['bpm'] <= 300):
        out.append('bpm needs a number from 30 to 300')
    fx_types = _fx_types()
    insts = tb.get('instruments')
    if insts is not None:
        if not isinstance(insts, dict) or len(insts) > MAX_INSTRUMENTS:
            out.append(f'instruments must be an object of at most {MAX_INSTRUMENTS} named presets')
            insts = {}
        for n, p in insts.items():
            if not NAME.fullmatch(str(n)):
                out.append(f'instruments.{n}: a name is lowercase letters, digits and _')
            if not inst_kind(p):
                out.append(f'instruments.{n} must be a whole instrument/2 preset (engine "instrument/2", voices) or a hybrid (layers)')
            elif 'type' in p and p['type'] not in TYPES:
                out.append(f'instruments.{n}.type must be "hybrid" or "model"')
            elif 'type' in p and p['type'] != inst_kind(p):
                out.append(f'instruments.{n}.type says "{p["type"]}" but it has {"voices (a model)" if inst_kind(p) == "model" else "layers (a hybrid)"}')
    else:
        insts = {}
    if 'rack' in tb:
        _rack_problems('rack', tb['rack'], out, fx_types)
    if 'place' in tb:
        _bounded('place', tb['place'], PLACE, out)
    if tb.get('room') is not None and tb.get('room') not in ROOMS:
        out.append(f'room is the shared room the groups send to: one of {", ".join(ROOMS)}, or null')
    if 'groups' in tb:
        g = tb['groups']
        if not isinstance(g, dict):
            out.append('groups must be an object {"<group>": {"glue": "<preset>", "send": 0..1}}')
        else:
            for k, v in g.items():
                if not (isinstance(k, str) and NAME.fullmatch(k)):
                    out.append(f'groups: "{k}" is not a group name (lowercase a-z 0-9 _)')
                if not isinstance(v, dict):
                    out.append(f'groups.{k} must be an object {{"glue", "send"}}')
                    continue
                out += [f'groups.{k}: unknown key "{x}" (known: glue, send)' for x in v if x not in GROUP_KEYS]
                if v.get('glue') is not None and v.get('glue') not in GLUE:
                    out.append(f'groups.{k}.glue must be one of {", ".join(GLUE)}')
                if 'send' in v and not (_num(v['send']) and 0 <= v['send'] <= 1):
                    out.append(f'groups.{k}.send needs a number from 0 to 1')
                if 'gain_db' in v and not (_num(v['gain_db']) and -40 <= v['gain_db'] <= 12):
                    out.append(f'groups.{k}.gain_db needs a number from -40 to 12')
    if 'loudness_lufs' in tb and tb['loudness_lufs'] is not None and not (_num(tb['loudness_lufs']) and LUFS_RANGE[0] <= tb['loudness_lufs'] <= LUFS_RANGE[1]):
        out.append(f'loudness_lufs needs a number from {_fmt(LUFS_RANGE[0])} to {_fmt(LUFS_RANGE[1])} (or leave it out)')
    if 'research' in tb:
        r = tb['research']
        if not isinstance(r, dict):
            out.append('research must be an object {"goal", "references", "sources", "choices"}')
        else:
            out += [f'research: unknown key "{x}" (known: {", ".join(sorted(RESEARCH_KEYS))})' for x in r if x not in RESEARCH_KEYS]
            if 'goal' in r and not (isinstance(r['goal'], str) and r['goal'].strip()):
                out.append('research.goal is one sentence: what the listener should feel or hear')
            for k in ('references', 'sources', 'choices'):
                if k in r and not (isinstance(r[k], list) and all(isinstance(x, str) and x.strip() for x in r[k])):
                    out.append(f'research.{k} must be a list of strings')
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
            ref = p.get('instrument')
            if not isinstance(ref, str) or not ref:
                out.append(f'{w}.instrument must name an instrument ("@design", inst:<name>, sfz:<library>/<instrument>, '
                           'synth:<model>, hybrid:<name>, or a General MIDI name)')
            elif ref.startswith('inst:') and ref[5:] not in insts:
                out.append(f'{w}.instrument "{ref}": no instrument "{ref[5:]}" in this setup\'s instruments ({", ".join(insts) or "none"})')
            elif ref.startswith('sfz:') and not re.fullmatch(r'sfz:[^/\s]+(/[^/]+)?', ref):
                out.append(f'{w}.instrument "{ref}" must be sfz:<library>/<instrument>')
            if 'group' in p and not (isinstance(p['group'], str) and NAME.fullmatch(p['group'])):
                out.append(f'{w}.group must be a name: lowercase letters, digits and _ (e.g. strings)')
            if 'sfz' in p and not (isinstance(p['sfz'], dict) and isinstance(p['sfz'].get('library'), str)):
                out.append(f'{w}.sfz must be {{library, instrument | patch}}')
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
            if 'role' in p:
                try:
                    roles.canonical(p['role'], strict=True)
                except roles.UnknownRole as e:
                    out.append(f'{w}.role: {e}')
            if 'humanize' in p:
                try:
                    from humanize_engine import config as hz_config
                    hz_config.resolve(p['humanize'])
                except (ValueError, TypeError) as e:
                    out.append(f'{w}.humanize: {e}')
            if 'rack' in p:
                _rack_problems(f'{w}.rack', p['rack'], out, fx_types)
            if 'place' in p:
                _bounded(f'{w}.place', p['place'], PLACE, out)
    if pid is not None and not out:
        _engine_problems(pid, tb, out)
    return out


EXAMPLE = {
    'format': FORMAT, 'name': 'design_with_cello', 'about': 'The design as a lead in a hall, with a cello under it', 'bpm': 90,
    'rack': {'on': True, 'eq': {'low_db': 0, 'mid_db': -1.5, 'mid_hz': 2500, 'high_db': 1}, 'fx': [], 'room': {'preset': 'hall', 'amount': 0.3}},
    'parts': [
        {'name': 'lead', 'instrument': '@design', 'notes': [[0, 2, 67, 0.7], [2, 1, 69, 0.75], [3, 3, 71, 0.8]],
         'dynamics': [[0, 0.3], [3, 1.0], [6, 0.5]], 'place': {'azimuth': -20, 'elevation': 0, 'distance': 2, 'width': 0.5}},
        {'name': 'bass', 'instrument': 'cello', 'notes': [[0, 3, 43, 0.6], [3, 3, 47, 0.6]], 'gain_db': -4,
         'place': {'azimuth': 30, 'elevation': 0, 'distance': 4, 'width': 0.6}},
    ],
}


def _fmt(x):
    return 'none' if x is None else (f'{x:g}' if isinstance(x, (int, float)) else str(x))


WORKED = {
    'research': {
        'goal': 'A calm dusk: a breathy flute over a string pad that swells and settles, heard from a seat in a small hall.',
        'references': ['Slow film-score pads under a solo wind: the pad swells under long notes, the solo sits in front'],
        'sources': ['General MIDI program list (GM 1 spec): strings = program 49, flute = program 74',
                    'EBU R 128 / ITU-R BS.1770: loudness in LUFS; -16 LUFS is a common streaming preview level',
                    'Pad layer balance, glue and send: starting values chosen by ear, not measured'],
        'choices': ['Pad swells to 1.0 at beat 6 so the bowed layer (expr 70..127) enters only at the peak',
                    'Flute 30 degrees left and closer (3 m) than the pad (5 m) so it reads as the soloist']},
    'format': FORMAT, 'name': 'flute_over_pad', 'about': 'A flute line over an invented two-layer pad', 'bpm': 90,
    'room': 'hall', 'loudness_lufs': -16,
    'groups': {'strings': {'glue': 'strings_pad', 'gain_db': -2}, 'winds': {'glue': 'lead', 'send': 0.2}},
    'instruments': {'soft_pad': {
        'type': 'hybrid', 'invention': True, 'character': 'An invented pad: a GM string bed with a bowed cello model that comes in on swells.',
        'sources': ['Layer balance and zones: starting values, not measured.'], 'sustain': True, 'range': [36, 84],
        'layers': [
            {'name': 'bed', 'source': 'sf2', 'instrument': 'strings', 'gain_db': -3, 'why': 'a General MIDI string section as the bed'},
            {'name': 'bow', 'source': 'model', 'instrument': 'cello_family', 'gain_db': -6, 'expr_range': [70, 127], 'expr_fade': 24,
             'why': 'the bowed model adds grain only when the part swells'}]}},
    'parts': [
        {'name': 'pad', 'group': 'strings', 'instrument': 'inst:soft_pad', 'notes': [[0, 4, 60, 0.5], [0, 4, 64, 0.5], [4, 4, 65, 0.5]],
         'dynamics': [[0, 0.3], [6, 1.0], [8, 0.5]], 'rack': {'on': True, 'room': {'preset': 'hall', 'amount': 0.4}},
         'place': {'azimuth': 0, 'elevation': 0, 'distance': 5, 'width': 1}},
        {'name': 'flute', 'group': 'winds', 'instrument': 'flute', 'notes': [[0, 1, 72, 0.7], [1, 1, 74, 0.7], [2, 2, 76, 0.8]],
         'gain_db': -2, 'rack': {'on': True, 'fx': [{'type': 'delay', 'mix': 0.2}]}, 'place': {'azimuth': -30, 'elevation': 0, 'distance': 3, 'width': 0.3}},
    ],
}


def _inst_ctx():
    try:
        import hybrid
        rng = ', '.join(f'{k} {_fmt(a)}..{_fmt(b)}' for k, (a, b) in hybrid.RANGES.items())
        modes, max_layers = ' | '.join(hybrid.ENV_MODES), hybrid.MAX_LAYERS
    except Exception:
        rng, modes, max_layers = 'gain_db -40..12, transpose -36..36, pan -1..1', 'full | attack | sustain', 4
    try:
        from instrument_engine import schema as ie
        excite, reson = ' | '.join(ie.EXCITERS_V2), ' | '.join(ie.RESONATORS_V2)
    except Exception:
        excite, reson = 'impact | friction | burst | noise | periodic | blow', 'modal | waveguide | formant | bandpass | body | reed_bore | contact | none'
    return rng, modes, max_layers, excite, reson


def _hybrid_lines(setup=False):
    import guides
    rng, modes, max_layers, _e, _r = _inst_ctx()
    models = guides._names('instruments', lambda p: str(p.get('engine') or '').startswith('instrument/'))
    sfz = guides.sfz_lines()
    return [
        'INSTRUMENT: HYBRID ("type": "hybrid"; one part played through 2..%d layers, summed)' % max_layers,
        '- top: type "hybrid", name, character (one sentence, required), invention true|false, sustain true|false, range [low, high] MIDI,'
        ' family (a word: strings, keys, winds...), sources [strings] (required), phase_align true|false, fx [FX ...] (its own insert'
        ' chain), layers (required)',
        '- layer: name (unique), source "model" | "sf2" | "sfz", instrument, why (what this layer adds, 12+ chars, required)',
        '    source "model": instrument = the name of a modelled instrument the app has (MODEL NAMES below)'
        + (', or the name of a "type": "model" instrument in this setup\'s own "instruments"' if setup else ''),
        '    source "sf2": instrument = one of the GENERAL MIDI NAMES below (played by the app\'s SoundFont)',
        '    source "sfz": "library" + "instrument" from SFZ LIBRARIES below; a library plays only when it is installed on the'
        ' person\'s computer, so use one only when they say they have it',
        f'- layer numbers: {rng}',
        '- layer zones: pitch_range [low, high] 0..127; vel_range [low, high] 0..127; vel_xfade [from, to] 0..127;'
        ' expr_range [low, high] 0..127 with expr_fade 0..127',
        f'- layer role: env_mode {modes} ("attack" is heard for attack_ms after the onset, "sustain" fades in over sustain_delay_ms);'
        ' mute true|false; polarity_align true|false',
        '- at least 2 layers, and not all of the same source; hpf_hz below lpf_hz',
        '- MODEL NAMES (source "model"): ' + (', '.join(models) or 'none here: use sf2 layers, or write a model instrument'),
        '- GENERAL MIDI NAMES (source "sf2"): ' + (', '.join(guides.gm_names()) or 'none here'),
        '- SFZ LIBRARIES (source "sfz", library: its instruments):' + ('' if sfz else ' none here'),
        *sfz,
    ]


def _saved_hybrids():
    import guides
    return guides._names('hybrids')


def _model_lines():
    import guides
    return [
        'INSTRUMENT: MODEL ("type": "model"; "engine": "instrument/2", a physical model built from voices)',
        *guides._instrument_fields(),
        '- voice zones: keys, vels, exprs [low, high] 0..127 with key_fade, vel_fade, expr_fade 0..127 (the voice plays only inside'
        ' them, fading over the fade width)',
    ]


def _fx_lines(rack_marks=True):
    import guides
    return ['EFFECT PARAMETERS (name min..max unit (default)%s; every effect also takes mix 0..1):' % ('; * = also a rack type' if rack_marks else ''),
            *guides.fx_lines(mark=_fx_types() if rack_marks else ())]


def single_guide(kind):
    """The instructions inside a single-instrument JSON (hybrid or model): research first, then the exact fields. Written
    for any AI, with no repo: every name it may use is listed here."""
    word = 'hybrid' if kind == 'hybrid' else 'model'
    L = [
        f'ONE {word.upper()} INSTRUMENT: HOW TO WRITE IT',
        'Write ONE JSON object for one instrument. Use only the keys listed here. Numbers are plain numbers, never strings.',
        '',
        'HOW TO WORK (in this order)',
        '1. GOAL: start from the sound the person wants (an instrument, a mood, a reference). Put it in "character" as one sentence'
        ' a listener would recognise. Ask one question if it is unclear.',
        '2. RESEARCH FIRST: before writing any number, use what is known about how the real sound is made: its range, attack and'
        ' decay, what makes it bright or dark, how it changes when played harder. Write each fact you rely on in "sources" with'
        ' where it comes from (a book, paper, measurement or maker spec). Values chosen by ear are written as "starting values,'
        ' not measured". Never invent a citation.',
        '3. CHOOSE, CREATIVELY: ' + ('pick 2..4 layers that each add something the others lack (a body, a bite, an air, a swell)'
                                     ' and give each a "why"' if kind == 'hybrid' else
                                     'pick an exciter and resonators that make the sound the research describes, one voice per'
                                     ' sound part (strike, body, buzz, breath)') + '; invent freely when the goal needs a new sound'
        ' ("invention": true), but only with the keys and names listed here.',
        '4. EFFECTS: put in "fx" only what belongs to the instrument itself (its tone, drive, chorus, width); the room and'
        ' mix effects belong to the arrangement, not here.',
        '5. WRITE THE JSON. The person pastes it into the app and presses Apply; the app lists every problem. When they send the'
        ' problems back, fix them and send the whole JSON again.',
        '',
        '"type": "%s" says which kind it is. "for_an_ai" (these lines) is ignored when applied: leave it out of your answer.' % word,
        '',
    ]
    L += _hybrid_lines() if kind == 'hybrid' else _model_lines()
    L += ['- fx: at most %d effects in order: {"type": <an effect below>, "mix": 0..1, <its parameters>}' % MAX_FX, '']
    L += _fx_lines(rack_marks=False)
    return '\n'.join(L)


def guide():
    """The instructions for an AI or agent writing a test setup: carried inside the example JSON (for_an_ai) and given to
    the co-pilot. Short and exact: every field with its type and range, the rules, one worked example, the effect list."""
    import guides
    rack = _fx_types()
    eq = ', '.join(f'{k} {_fmt(a)}..{_fmt(b)}' for k, (a, b, _c) in EQ.items())
    place = ', '.join(f'{k} {_fmt(a)}..{_fmt(b)}' for k, (a, b, _c) in PLACE.items())
    L = [
        *guides.STANDALONE,
        '',
        'TESTBED/1: HOW TO WRITE IT',
        'Write ONE JSON object. Use only the keys listed here. Numbers are plain numbers, never strings.',
        '',
        'HOW TO WORK (in this order)',
        '1. GOAL: start from what the user wants: a mood, a style, a scene, a reference track or a sound they describe.'
        ' Write it in research.goal as one sentence a listener would recognise. Ask one question if the goal is unclear.',
        '2. RESEARCH FIRST: before writing any number, look up the instruments, playing techniques, rooms and loudness'
        ' that serve the goal. Put each fact you rely on in research.sources with where it comes from (a book, paper,'
        ' measurement or maker spec). Values you choose by ear are written as "starting values, not'
        ' measured". Never invent a citation.',
        '3. CHOOSE, CREATIVELY: pick the instruments (invent new ones when the goal needs a sound that does not exist),'
        ' the parts and their roles (melody, pad, bass, pulse, colour), the groups and their glue, the room, the placement'
        ' and the loudness, each because it moves the sound toward the goal. Write the main reasons in research.choices.',
        '4. WRITE THE JSON with the fields below, then keep only what the check accepts. The designer lists every problem.',
        '5. LISTEN AND ADJUST: Play arrangement, then change volumes, glue, send or zones until it matches the goal.',
        '',
        'TOP LEVEL',
        '- format: "testbed/1" (required)',
        '- name: string, lowercase a-z 0-9 _, 1..48 chars (needed to save)',
        '- research: {"goal": string, "references": [strings], "sources": [strings], "choices": [strings]}: write it first',
        '- about: string, one sentence',
        '- bpm: number 30..300 (default 96); time is 4/4',
        f'- instruments: object {{"<name>": INSTRUMENT}}, at most {MAX_INSTRUMENTS}; a part plays one as "inst:<name>".'
        ' Each INSTRUMENT starts with "type": "hybrid" or "type": "model" (both can play in one arrangement)',
        '- rack: RACK for the whole mix (optional)',
        '- place: PLACE (optional)',
        f'- parts: array of PART, 1..{MAX_PARTS} (required)',
        '- room: the shared room every group sends to: ' + ' | '.join(ROOMS) + ' (default hall when a group sends)',
        '- groups: object {"<group>": {"glue": GLUE, "send": 0..1, "gain_db": -40..12}}: the bus each part group plays through',
        '- loudness_lufs: number %s..%s: the whole arrangement is normalised to this integrated loudness (peaks held under'
        ' -1 dBFS); leave it out for the default, %s LUFS' % (_fmt(LUFS_RANGE[0]), _fmt(LUFS_RANGE[1]), _fmt(DEFAULT_LUFS)),
        f'- {AI_KEY}: these lines; ignored when applied, dropped on save',
        '',
        'PART',
        '- name: string, lowercase a-z 0-9 _',
        '- group: string, lowercase a-z 0-9 _ (strings, keys, percussion...): parts in one group solo and mute together',
        '- instrument: string, one of',
        '    "inst:<name>"           an instrument of this setup (must exist in instruments)',
        '    "<gm name>"             a General MIDI instrument: one of the GENERAL MIDI NAMES listed under HYBRID',
        '    "sfz:<library>/<inst>"  an SFZ library instrument from SFZ LIBRARIES under HYBRID (only one the person has installed)',
        '    "synth:<name>"          a modelled instrument the app has: one of MODEL NAMES under HYBRID',
        '    "hybrid:<name>"         a hybrid the app has: ' + (', '.join(_saved_hybrids()) or 'none here'),
        '    "@design"               the instrument the person has open in the designer (only when they say so)',
        f'- notes: array of [start_beat >= 0, length_beats > 0, midi_note 0..127 integer, velocity 0..1], at most {MAX_NOTES}',
        '- dynamics: array of [beat >= 0, level 0..1.5]. Expression = min(level, 1) x 127; it fades layers and voices in and out',
        '- gain_db: number -40..12 (default 0)',
        '- mute: true | false',
        '- role: melody (default) | chord | pad | bass | arp | counter | texture: what the part is in the arrangement.'
        ' A chord, pad, arp, counter or texture part rolls its chords (strum) and a pad gets no per-note vibrato (so it does'
        ' not beat) but keeps its slow pitch drift; choose the role the music actually has, not melody for everything',
        '- humanize: tight | natural | loose | rubato | punchy | bouncy (default natural): how much timing, velocity and'
        ' strum variation the player brings; rubato is the loosest roll, tight the most precise',
        '- rack: RACK, place: PLACE (optional, per part)',
        f'The whole arrangement lasts at most {MAX_SECONDS:g} seconds.',
        '',
        'RACK = {"on": true, "eq": EQ, "fx": [FX, ...], "room": ROOM or null} (every key optional)',
        f'- EQ: {eq} (dB; mid_hz in Hz)',
        f'- FX: at most {MAX_FX}, in order: {{"type": <one of the rack types below>, "mix": 0..1, <that effect\'s parameters>}}',
        '- ROOM: {"preset": ' + ' | '.join(ROOMS) + ', "amount": 0..1}. There is no "reverb" FX: the room is the reverb.',
        f'PLACE = {{{place}}} (degrees; azimuth -90 = left, 90 = right; distance in metres; width 0 = mono)',
        '- distance mostly sets how far away it sounds through the room; it costs little level (0 dB up to 2 m, about -3 dB at'
        ' 5 m, -6 at 9 m, -8 at 12 m, -10 at 16 m). Use gain_db for balance, not distance.',
        'GLUE (a light bus compressor plus a send to the shared room; starting values, not measured): '
        + '; '.join(f'{k} = {v["about"]} (send {_fmt(v["send"])})' for k, v in GLUE.items())
        + '. "send" overrides the preset\'s send. Parts with no group, or a group not listed, play with no glue.',
        '',
        *_hybrid_lines(setup=True),
        '',
        *_model_lines(),
        '',
        'RULES',
        '1. Every "inst:<name>" must name a key of instruments.',
        '2. Velocity is 0..1 (not 0..127). Zones and expression are 0..127.',
        '3. An invented instrument has "invention": true and "sources" that say what the numbers rest on;'
        ' write "starting values, not measured" when they are guesses. Never cite a source you have not read.',
        '4. Put a sound in an instrument\'s own fx only when it is part of the instrument; the RACK is for listening tests only.',
        '5. Unknown keys are refused. The designer checks the JSON and lists every problem.',
        '',
        'VOLUMES: each part\'s dry render is first matched to -23 LUFS (a modelled, SF2 or SFZ instrument starts level with'
        ' the rest), then part gain_db, then group gain_db, then the group glue, then loudness_lufs on the whole mix.'
        ' So gain_db is the balance: 0 = level with the others.',
        '',
        'WORKED EXAMPLE (valid; research first, one invented hybrid and a GM flute):',
        json.dumps(WORKED, separators=(',', ':')),
        '',
        'IN THE DESIGNER: paste into the JSON box and press Apply. The top line plays, stops, shows time and loudness and'
        ' exports (WAV, stems, MIDI, JSON); the timeline below shows each instrument with its parts and its layers or voices'
        ' (M mute, S solo, play alone, dB); click an instrument to edit every option of it below, or a part to edit its'
        ' instrument, group, volume, rack and placement. Save setup (in the ... menu) stores it in presets/testbeds.',
        'CO-PILOT (the app\'s built-in assistant only; any other AI ignores this line): studio.testbed.guide, .get, .set {testbed}, .list, .edit {name}, .play {part | group | instrument},'
        ' .solo {part | group, on, clear}, .mute {part | group, on}, .group {part, group}, .glue {group, glue, send}, .room {room},'
        ' .instrument.set {name, preset},'
        ' .instrument.remove {name}, .export {what: mix|dry|stems|midi|json}. A part is named by its name or its index from 0.',
        '',
        'RACK FX TYPES: ' + ', '.join(sorted(rack)) + '.',
        *_fx_lines(),
    ]
    return '\n'.join(L)


def _libs(pid):
    def run():
        import presets
        return {k: sorted((v.get('instruments') or {})) for k, v in presets.load('sfzlib').items() if isinstance(v, dict)}
    try:
        return designer_mod()._with_project(project_dir(pid), run)
    except Exception:
        return {}


def designer_mod():
    import designer
    return designer


def multi_example(pid, with_libs=True):
    """A multi-instrument setup built from this project's own presets: an invented instrument/2 model with expression
    layers, an invented hybrid (sf2 + sfz layer when an SFZ library is registered, else sf2 + the inline model), a GM part
    and, with a library, an SFZ part; every part with notes, dynamics, rack and place, one with EQ and two effects."""
    d = designer_mod()
    model = json.loads(json.dumps(d.example(pid, {'kind': 'model'})['preset']))
    model.update(name='glass_bell', invention=True,
                 character='An invented glass bell: a struck bar model whose upper partials take over as the part swells.',
                 sources=list(model.get('sources') or []) + ['Expression zones and fade: starting values, not measured.'])
    model.pop('fx', None)
    libs = {k: v for k, v in (_libs(pid) if with_libs else {}).items() if v}
    lib = sorted(libs)[0] if libs else None
    second = ({'name': 'body', 'source': 'sfz', 'library': lib, 'instrument': libs[lib][0], 'gain_db': -4.0, 'expr_range': [70, 127],
               'expr_fade': 24, 'why': 'sampled body from the registered SFZ library, brought in as the swell rises'} if lib else
              {'name': 'shimmer', 'source': 'model', 'instrument': 'glass_bell', 'gain_db': -8.0, 'expr_range': [70, 127],
               'expr_fade': 24, 'why': 'the inline glass bell adds a bright top as the swell rises'})
    hybrid = {'name': 'ember_strings', 'invention': True, 'sustain': True, 'range': [36, 96], 'family': 'bowed',
              'character': 'An invented string pad: a sampled string section with a second layer that blooms on swells.',
              'sources': ['Layer balance and ranges: starting values, not measured.'],
              'layers': [{'name': 'bed', 'source': 'sf2', 'instrument': 'strings', 'gain_db': -3.0, 'vel_xfade': [0, 40],
                          'why': 'General MIDI string section as the sustained bed'}, second]}
    parts = [
        {'name': 'bells', 'group': 'keys', 'instrument': 'inst:glass_bell',
         'notes': [[0, 1, 72, 0.7], [1, 1, 76, 0.7], [2, 2, 79, 0.8], [4, 1, 77, 0.7], [5, 3, 72, 0.75]],
         'dynamics': [[0, 0.3], [4, 1.2], [8, 0.6]],
         'rack': {'on': True, 'eq': {'low_db': -3, 'mid_db': 2, 'mid_hz': 2500, 'high_db': 1.5},
                  'fx': [{'type': 'chorus', 'mix': 0.5, 'rate_hz': 0.6, 'depth_ms': 3},
                         {'type': 'delay', 'mix': 0.3}], 'room': {'preset': 'hall', 'amount': 0.35}},
         'place': {'azimuth': -30, 'elevation': 10, 'distance': 3, 'width': 0.4}},
        {'name': 'pad', 'group': 'strings', 'instrument': 'inst:ember_strings', 'notes': [[0, 4, 60, 0.55], [0, 4, 64, 0.5], [4, 4, 65, 0.55], [4, 4, 69, 0.5]],
         'dynamics': [[0, 0.2], [6, 1.0], [8, 0.4]], 'gain_db': -3,
         'rack': {'on': True, 'eq': {'low_db': 1, 'mid_db': 0, 'mid_hz': 1000, 'high_db': -2}, 'room': {'preset': 'chamber', 'amount': 0.4}},
         'place': {'azimuth': 0, 'elevation': 0, 'distance': 5, 'width': 1}},
        {'name': 'bass', 'group': 'strings', 'instrument': 'cello', 'notes': [[0, 4, 36, 0.6], [4, 4, 41, 0.6]], 'dynamics': [[0, 0.7], [8, 0.7]],
         'gain_db': -4, 'rack': {'on': True, 'eq': {'low_db': 2, 'mid_db': 0, 'mid_hz': 1000, 'high_db': -3}},
         'place': {'azimuth': 25, 'elevation': 0, 'distance': 4, 'width': 0.6}},
    ]
    if lib and len(parts) < MAX_PARTS:
        parts.append({'name': 'sampled', 'group': 'samples', 'instrument': f'sfz:{lib}/{libs[lib][0]}', 'notes': [[2, 2, 67, 0.6], [6, 2, 64, 0.6]],
                      'dynamics': [[0, 0.8], [8, 0.8]], 'gain_db': -6,
                      'place': {'azimuth': 50, 'elevation': 0, 'distance': 6, 'width': 0.5}})
    research = {'goal': 'A glassy, slowly blooming cue: struck glass bells over a warm string pad and a low cello, heard from the middle of a hall.',
                'references': ['Ambient film cues where a bell motif rings over a sustained string bed'],
                'sources': ['Glass bell model: copied from a shipped model preset, with invented expression zones (starting values, not measured)',
                            'General MIDI program list (GM 1 spec): strings = program 49, cello = program 43',
                            'EBU R 128 / ITU-R BS.1770: loudness in LUFS; -16 LUFS is a common streaming preview level',
                            'Glue, sends and group volumes: starting values chosen by ear, not measured'],
                'choices': ['Bells left and high, pad centred and wide, cello right: three clear places',
                            'Strings group gets strings_pad glue and -2 dB so the bells stay in front']}
    return {'research': research, 'format': FORMAT, 'name': 'glass_and_ember', 'bpm': 84, 'loudness_lufs': -16,
            'about': 'Two invented instruments (a glass bell model and a string hybrid) with a GM cello, each placed and racked',
            'instruments': {'glass_bell': model, 'ember_strings': hybrid},
            'rack': {'on': True, 'room': {'preset': 'hall', 'amount': 0.2}}, 'room': 'hall',
            'groups': {'keys': {'glue': 'light'}, 'strings': {'glue': 'strings_pad', 'gain_db': -2}, 'samples': {'glue': 'light'}}, 'parts': parts}


def schema_info():
    return dict(format=FORMAT, rooms=list(ROOMS), glue=GLUE, eq={k: list(v) for k, v in EQ.items()}, place={k: list(v) for k, v in PLACE.items()},
                limits=dict(fx=MAX_FX, parts=MAX_PARTS, notes=MAX_NOTES, seconds=MAX_SECONDS, instruments=MAX_INSTRUMENTS),
                help=HELP, fx=sorted(_fx_types()), guide=guide(), gm=_gm())


def _gm():
    """General MIDI name -> program (0-127), for the MIDI export of GM parts."""
    try:
        import soundbank
        return {k: int(v) for k, v in soundbank.GM.items() if isinstance(v, int) and 0 <= v < 128}
    except Exception:
        return {}


# ---------------------------------------------------------------- the API
def check(pid, body):
    tb = body.get('testbed')
    return dict(problems=problems(tb, pid))


def example(pid, body):
    """Always a setup with several instruments: built from the project's own presets (with its SFZ library, then
    without it), else the shipped template. It used to fall back to the one-instrument EXAMPLE, which made the
    "Example with several instruments" button show a single design and a cello."""
    tb = None
    for libs in (True, False):
        try:
            cand = multi_example(pid, libs)
            if not problems(cand, pid):
                tb = cand
                break
        except Exception:
            pass
    if tb is None:
        try:
            with open(os.path.join(SHIPPED, 'multi_instrument_template.json'), encoding='utf-8') as fh:
                tb = {k: v for k, v in json.load(fh).items() if k != AI_KEY}
        except Exception:                                # no template on disk: the plain example
            tb = json.loads(json.dumps(EXAMPLE))
    info = schema_info()
    tb = {AI_KEY: info['guide'].splitlines(), **typed(tb)}   # the instructions ride in the example: one copy is a whole prompt
    return dict(testbed=tb, schema=info)


def _dir(pid):
    return os.path.join(project_dir(pid), FOLDER)


# templates shipped with the repo (references/data/presets/testbeds): starting points, never written; a project's own
# setup of the same name comes first
SHIPPED = os.path.join(ROOT, 'references', 'data', 'presets', 'testbeds')
TEMPLATES = {'multi_instrument_template': 'Multi-instrument arrangement'}
SINGLE_DIR = os.path.join(os.path.dirname(SHIPPED), 'templates')     # one instrument each: single_hybrid.json, single_model.json
SINGLES = {'single:hybrid': ('single_hybrid', 'hybrid', 'Single hybrid instrument'), 'single:model': ('single_model', 'model', 'Single modelled instrument')}


def single(kind):
    """The shipped single-instrument template of a kind, with the current instructions for an AI inside, or None."""
    for _key, (fn, k, label) in SINGLES.items():
        if k == kind and os.path.exists(os.path.join(SINGLE_DIR, fn + '.json')):
            with open(os.path.join(SINGLE_DIR, fn + '.json'), encoding='utf-8') as fh:
                p = {k2: v for k2, v in json.load(fh).items() if k2 != AI_KEY}
            import guides
            return dict(instrument={AI_KEY: guides.guide(kind, p, p.get('name')), **p}, label=label + ' (template)', name=p.get('name'))
    return None


def _names(d):
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith('.json')) if os.path.isdir(d) else []


def list_(pid):
    names = _names(_dir(pid))
    templates = [dict(name=n, label=TEMPLATES.get(n, n.replace('_', ' '))) for n in _names(SHIPPED) if n not in names]
    templates += [dict(name=key, label=label + ' (template)') for key, (fn, _k, label) in SINGLES.items() if os.path.exists(os.path.join(SINGLE_DIR, fn + '.json'))]
    return dict(testbeds=names, templates=templates, schema=schema_info())


def load(pid, body):
    name = str(body.get('name') or '')
    if name in SINGLES:
        r = single(SINGLES[name][1])
        if r:
            return r
    if not re.fullmatch(r'[a-z0-9_]{1,48}', name):
        raise ValueError('name must be lowercase letters, digits and _')
    path = os.path.join(_dir(pid), name + '.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return dict(testbed=json.load(fh))
    path = os.path.join(SHIPPED, name + '.json')
    if not os.path.exists(path):
        raise KeyError(f'no test setup "{name}" in this project')
    with open(path, encoding='utf-8') as fh:
        tb = {k: v for k, v in json.load(fh).items() if k != AI_KEY}
    return dict(testbed={AI_KEY: guide().splitlines(), **typed(tb)}, template=True)   # the current instructions ride in a template


def save(pid, body):
    tb = body.get('testbed')
    bad = problems(tb, pid)
    if not bad and not tb.get('name'):
        bad = ['name the test setup before saving it']
    if bad:
        return dict(ok=False, problems=bad)
    tb = {k: v for k, v in dict(tb, format=FORMAT).items() if k != AI_KEY}
    os.makedirs(_dir(pid), exist_ok=True)
    path = os.path.join(_dir(pid), tb['name'] + '.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(tb, fh, indent=2)
    return dict(ok=True, name=tb['name'], path=os.path.relpath(path, project_dir(pid)))


def part(pid, body):
    """{part, bpm, instruments?} -> a WAV of one arrangement part, rendered by the engine as a score track (dry: the
    rack and the placement are the browser's). "inst:" parts play the setup's own instruments; "@design" parts are
    rendered by the designer's own audition instead."""
    p, bpm, insts = body.get('part'), float(body.get('bpm') or 96), body.get('instruments') or {}
    bad = problems({'bpm': bpm, 'instruments': insts, 'parts': [p]}, pid)
    if bad:
        raise ValueError('; '.join(bad))
    if p['instrument'] == '@design':
        raise ValueError('an "@design" part is rendered by the designer audition')
    import numpy as np
    import soundfile as sf
    notes = [dict(t=t, d=d, p=int(round(m)), v=v) for t, d, m, v in note_list('notes', p['notes'], [])]

    def run():
        import render_natural as rn
        import soundbank
        from humanize_engine.timemap import tempo_map_for
        tm = tempo_map_for({'bpm': bpm, 'ts': [4, 4]})
        inst, blk = resolved(p, insts)
        role = roles.canonical(p.get('role') or 'melody')
        hz = p.get('humanize') or 'natural'
        tr = dict(name=p.get('name') or 'part', instrument=inst, role=role, notes=notes)
        if blk:
            tr['sfz'] = blk
        if p.get('dynamics'):
            tr['dynamics'] = sorted(p['dynamics'])
        y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, hz, 1, [4, 4], 0.5)
        own = (insts.get(p['instrument'][5:]) or {}).get('fx') if p['instrument'].startswith('inst:') else None
        if own:                                          # the instrument's own insert chain, as the mixer and the designer's Hear run it
            import fx_engine
            y = fx_engine.apply(np.asarray(y, dtype=np.float32), rn.SR, own, seed=7)
        return y, rn.SR
    y, sr = _staged(pid, insts, run)
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 2 and y.shape[0] in (1, 2) and y.shape[1] > 2:
        y = y.T
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.98:
        y = y * (0.98 / peak)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format='WAV', subtype='PCM_16')
    return buf.getvalue()

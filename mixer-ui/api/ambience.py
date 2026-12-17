"""ambience.py - the Ambience designer: an environment preset (a `layers` ambience or a `biome/1` world) edited in the
page, checked and rendered by the engine's own environment code.

    check    environment.preset_problems (layers and blending keys, call presets, or the biome's own schema) and the
             older-name hints; the project's rules on top (a name, a one-sentence character)
    render   environment.render_environment_parts: one part per layer / scene / biome source, the same audio stage 4
             writes to stems/components/, so the page can solo, mute and place each part before anything is saved
    save     <project>/presets/environments/<name>.json (a shipped name is refused), backed up to .ui_backups/; the
             preset can replace the environment of a part (`env:<name>`) or start a new environment part
    upload   a recording (a room tone, a forest at dawn, a field recording from a library) kept at
             <project>/sounds/ambience/<environment>/, with its source and licence; a recorded_bed / recorded_events /
             granular_texture layer or a biome `recorded` source plays it (texture.py)
    sound    one of those files, to hear it in the page

The catalog hands the page the primitives with their parameters and defaults, the layer keys, the call presets and
the biome generator kinds with their documented numbers, so the editor never keeps a second list.
"""
import collections
import inspect
import io
import json
import os
import re
import threading
import uuid

from common import TEST_SECONDS, _load_json, _show, load_json_strict, preset_root, write_all
from designer import _with_project
from projects import pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{1,39}$')
MAX_S = TEST_SECONDS[2]
SOUNDS = os.path.join('sounds', 'ambience')      # <project>/sounds/ambience/<environment>/: recordings brought in
MAX_UPLOAD = 512 * 2 ** 20                       # ten minutes of 24-bit 96 kHz stereo is about 350 MB
RENDERS = collections.OrderedDict()           # render id -> {pid, sr, parts: [(name, bytes)]}
_RLOCK = threading.Lock()
KEEP = 16


def _origin(p, pdir):
    """'shipped', 'library' (the user's preset library) or 'project'."""
    import presets
    return presets.origin((p or {}).get('_source'), pdir)


def _form(p):
    if p.get('schema'):
        return 'biome'
    if p.get('scene') or p.get('scene_layers'):
        return 'scene'
    return 'layers'


def _jsonable(v):
    if isinstance(v, tuple):
        return [_jsonable(x) for x in v]
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    if isinstance(v, (list, dict)):
        return json.loads(json.dumps(v, default=str))
    return str(v)


def catalog(pid):
    pdir = project_dir(pid)

    def run():
        import environment as E
        import presets
        import sfxdesign
        import texture
        from biome import schema as BS
        from phys_core import geometry as G
        from phys_core import materials as M
        from phys_core import mechanisms as MECH
        from phys_core import render as PR
        envs = []
        for name, p in sorted(presets.load('environments').items()):
            if isinstance(p, dict):
                envs.append(dict(name=name, character=p.get('character') or p.get('description') or '', origin=_origin(p, pdir),
                                 form=_form(p), parts=len(p.get('layers') or p.get('generators') or p.get('scene_layers') or [1])))
        prims = {}
        for n, fn in sorted(E.PRIMITIVES.items()):
            sig = inspect.signature(fn).parameters
            doc = inspect.getdoc(fn) or ''
            prims[n] = dict(params={k: _jsonable(sig[k].default) for k in E._params(fn)}, doc=doc.split('\n\n')[0].replace('\n', ' '),
                            event=n in E.EVENT_PRIMITIVES)
        calls = sorted(presets.load('calls')) if 'calls' in presets.KINDS else []
        path, _ = pick_score(pdir)
        score = _load_json(path, {}) if path else {}
        tracks = [dict(name=t.get('name'), instrument=t.get('instrument'), role=t.get('role'))
                  for t in score.get('tracks') or [] if str(t.get('instrument', '')).startswith('env:')]
        return dict(
            environments=envs, primitives=prims, aliases=dict(E.ALIASES), layer_keys=sorted(E.LAYER_KEYS),
            kinds=list(E.KINDS), blending_keys=sorted(E.BLENDING_KEYS), calls=calls,
            biome=dict(generator_kinds=sorted(BS.KEYS), keys={k: list(v) for k, v in BS.KEYS.items()},
                       sub={k: list(v) for k, v in BS.SUB.items()}, salience=list(BS.SALIENCE),
                       numbers={k: dict(default=v[0], low=v[1], high=v[2], unit=v[3], doc=v[4]) for k, v in BS.NUMBERS.items()},
                       top_keys=list(BS.TOP_KEYS)),
            tracks=tracks, duration_s=score.get('duration_s'),
            scene=dict(mechanisms=MECH.catalog(), interactions=list(PR.INTERACTIONS), shapes=list(G.SHAPES),
                       materials=sorted(set(M.PRESETS) | set((presets.load('materials') or {}).keys()))),
            recorded=list(E.RECORDED), stereo=list(E.STEREO), space_keys=sorted(texture.SPACE_KEYS),
            sounds=sfxdesign.listing(pdir, SOUNDS), sounds_dir=SOUNDS.replace(os.sep, '/'),
            max_upload_mb=MAX_UPLOAD // 2 ** 20, max_file_s=texture.MAX_FILE_S,
            sfx=sorted(n for n, p in presets.load('sfx').items() if isinstance(p, dict) and sfxdesign.way_of(p)),
            window_keys=['start_s', 'end_s', 'fade_s'], window_fade_s=E.WINDOW_DEFAULT_FADE_S, hit_keys=sorted(E.SFX_HIT_KEYS))
    return _with_project(pdir, run)


def upload(pid, data, q):
    """q: environment, filename, source, licence -> {ok, file, seconds, rate, channels, peak_db}. The file is decoded and
    kept as a float WAV at its own rate and channels; the preset is not changed (the designer adds it to a layer)."""
    import sfxdesign
    import texture
    return sfxdesign.store(project_dir(pid), SOUNDS, q.get('environment'), 'environment', data, q, MAX_UPLOAD,
                           texture.MAX_FILE_S, 'long for one recording: cut it into takes')


def sound(pid, rel):
    """The bytes of a recording under <project>/sounds/ (never a path outside it)."""
    pdir = os.path.abspath(project_dir(pid))
    root = os.path.join(pdir, 'sounds')
    path = os.path.abspath(os.path.join(pdir, str(rel or '')))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise KeyError(f'no recording "{rel}" in this project\'s sounds/')
    with open(path, 'rb') as f:
        return f.read()


def start(pid, body):
    """{from: <environment>} | {blank: "layers" | "biome" | "scene"} -> {preset, note}."""
    pdir = project_dir(pid)
    blank = body.get('blank')
    if blank == 'layers':
        return dict(note='a blank ambience: an air bed and one spot; add layers from the primitives', preset=dict(
            name='', character='', layers=[
                dict(name='air', primitive='noise_bed', kind='bed', gain_db=-26.0, low_hz=120, high_hz=3200, decorrelate=0.8),
                dict(name='spot', primitive='fm_chirp_cluster', kind='spot', gain_db=-24.0, event_rate=0.4,
                     spatial=dict(azimuth=30, elevation=10, distance=8))],
            blending=dict(overall_gain_db=-22.0, high_pass_hz=90), sources=[]))
    if blank == 'scene':
        return dict(note='a blank physical-scene ambience: each scene is a mechanism (rain, bubbles, wind in wires, fire, '
                         'engine, thunder...) whose parameters can move over time; add scenes and tune them',
                    preset=dict(name='', character='', description='', scene_layers=[
                        dict(name='wind', gain_db=0.0, scene=dict(calibration=dict(normalize='rms', level_db=-28.0), timeline=[
                            dict(interaction='aeolian', diameter_m=0.005, length_m=10.0, count=3,
                                 speed_m_s={'ou': {'mean': 9.0, 'sigma': 3.0, 'tau_s': 4.0}, 'min': 1.0})]))]))
    src = 'western_ghats_monsoon' if blank == 'biome' else body.get('from')
    if not src:
        raise ValueError('start from an environment (from) or a blank one (blank: layers | biome | scene)')

    def run():
        import presets
        p = presets.exact('environments', src)
        if not isinstance(p, dict):
            raise KeyError(f'no environment preset "{src}"')
        return json.loads(json.dumps({k: v for k, v in p.items() if not k.startswith('_')})), _origin(p, pdir)
    p, origin = _with_project(pdir, run)
    if blank == 'biome':
        p['name'] = ''
        p['character'] = ''
        return dict(preset=p, note='a biome/1 world started from western_ghats_monsoon: replace every ESTIMATE from your research')
    p['name'] = src
    return dict(preset=p, note=f'a copy of {src} ({origin}); save it under a new name' if origin == 'shipped'
                else f'{src}, this project\'s own environment')


def _clean(p):
    return {k: v for k, v in (p or {}).items() if not str(k).startswith('_')}


def _rules(p):
    out = []
    if not NAME.match(str(p.get('name') or '')):
        out.append('name: lowercase letters, digits and _ (2 to 40), starting with a letter')
    ch = str(p.get('character') or '').strip()
    if not ch or len(ch) < 20 or 'TODO' in ch:
        out.append('character: one sentence on the place and why these parts (the project gate requires it)')
    if _form(p) == 'layers' and not p.get('layers'):
        out.append('layers: an ambience has at least one layer')
    return out


def check(pid, body):
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    p = {k: v for k, v in p.items() if k != 'for_an_ai'}     # the AI guide rides in an example; the engine never reads it

    def run():
        import environment as E
        try:
            probs = E.preset_problems(p)
        except Exception as exc:
            probs = [f'{type(exc).__name__}: {exc}']
        hints = [] if p.get('schema') else E.legacy_alias_warnings(p)
        return probs, hints, bool(E.preset_is_bed(p))
    probs, hints, bed = _with_project(pdir, run)
    return dict(problems=probs, rules=_rules(p), hints=hints, is_bed=bed, form=_form(p))


def render(pid, body):
    """{preset, duration_s?, seed?, start_s?, layer?} -> {id, sr, parts: [{name, kind, spatial, peak_db, rms_db}]}.
    Each part's WAV is then fetched with part(id, index). When `layer` (int index or name) is given, only that layer
    is validated and rendered so incomplete sibling layers do not block single-layer audition."""
    import numpy as np
    import soundfile as sf
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    layer = body.get('layer')
    if layer is not None:
        key = 'generators' if p.get('schema') else ('scene_layers' if p.get('scene_layers') else 'layers')
        lst = list(p.get(key) or [])
        if isinstance(layer, int):
            if not 0 <= layer < len(lst):
                raise ValueError(f'no layer at index {layer}')
            p[key] = [lst[layer]]
        else:
            hit = [x for x in lst if isinstance(x, dict) and x.get('name') == str(layer)]
            if not hit:
                raise ValueError(f'no layer named {layer!r}')
            p[key] = [hit[0]]
    dur = float(body.get('duration_s') or 12.0)
    if not 1.0 <= dur <= MAX_S:
        raise ValueError(f'a preview is 1 to {MAX_S:.0f} s')
    seed = int(body.get('seed') or 42)
    path, _ = pick_score(pdir, body.get('score'))
    score = _load_json(path, {}) if path else {}

    def run():
        import environment as E
        bad = E.preset_problems(p)
        if bad:
            raise ValueError('the engine refuses this environment: ' + '; '.join(bad[:4]))
        ctx = dict(score=score, t0_s=float(body.get('start_s') or 0.0))
        try:
            return E.render_environment_parts(dict(p, name=p.get('name') or 'ambience'), duration_s=dur, seed=seed, context=ctx), E.SR
        except TypeError:
            return E.render_environment_parts(dict(p, name=p.get('name') or 'ambience'), duration_s=dur, seed=seed), E.SR
    parts, sr = _with_project(pdir, run)
    out, blobs = [], []
    total = None
    for name, d in parts.items():
        y = np.asarray(d['audio'], np.float32)
        if y.ndim == 1:
            y = np.stack([y, y], axis=1)
        if total is None:
            total = y.copy()
        else:
            if len(y) > len(total):
                total = np.pad(total, ((0, len(y) - len(total)), (0, 0)))
            total[:len(y)] += y
        pk = float(np.max(np.abs(y))) if y.size else 0.0
        rms = float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) if y.size else 0.0
        buf = io.BytesIO()
        sf.write(buf, np.clip(y, -1, 1), sr, format='WAV', subtype='PCM_16')
        blobs.append((name, buf.getvalue()))
        out.append(dict(name=name, kind=d.get('kind'), spatial=_jsonable(d.get('spatial') or {}),
                        peak_db=round(20 * np.log10(max(pk, 1e-9)), 1), rms_db=round(20 * np.log10(max(rms, 1e-9)), 1)))
    rid = uuid.uuid4().hex[:12]
    with _RLOCK:
        RENDERS[rid] = dict(pid=pid, sr=sr, parts=blobs)
        while len(RENDERS) > KEEP:
            RENDERS.popitem(last=False)
    bed = {}
    if total is not None and total.size:
        bed = dict(peak_db=round(20 * np.log10(max(float(np.max(np.abs(total))), 1e-9)), 1),
                   rms_db=round(20 * np.log10(max(float(np.sqrt(np.mean(total.astype(np.float64) ** 2))), 1e-9)), 1))
    return dict(id=rid, sr=sr, duration_s=dur, parts=out, bed=bed)


def part(pid, rid, idx):
    with _RLOCK:
        r = RENDERS.get(rid)
    if not r or r['pid'] != pid:
        raise KeyError('that preview is gone: render it again')
    i = int(idx)
    if not 0 <= i < len(r['parts']):
        raise KeyError('no such part')
    return r['parts'][i][1]


def save(pid, body):
    """{preset, overwrite?, assign?: part name, add_track?: {name, start_beats?, length_beats?}} -> the preset (+ score)."""
    pdir = project_dir(pid)
    p = _clean(body.get('preset'))
    res = check(pid, dict(preset=p))
    if res['problems'] or res['rules']:
        return dict(ok=False, problems=res['problems'] + res['rules'])
    name = p['name']

    import presets
    if presets.is_shipped('environments', name):
        return dict(ok=False, problems=[f'"{name}" is a shipped environment: save yours under a new name'])
    root, where = preset_root(pdir, body)
    path = os.path.join(root, 'environments', name + '.json')
    if os.path.exists(path) and not body.get('overwrite'):
        return dict(ok=False, exists=True, problems=[f'presets/environments/{name}.json exists in {where}'])
    lib = body.get('to') == 'library'                # a library save writes the preset alone, never a score
    assign, add = (None, None) if lib else (body.get('assign'), body.get('add_track'))
    score_path = None
    if assign or add:
        score_path, _ = pick_score(pdir, body.get('score'))
        if not score_path:
            return dict(ok=False, problems=['the project has no score'])
    score = (load_json_strict(score_path, {}) or {}) if score_path else None
    note = ''
    if score is not None:
        tracks = score.setdefault('tracks', [])
        inst = 'env:' + name
        if assign:
            t = next((t for t in tracks if t.get('name') == assign), None)
            if not t or not str(t.get('instrument', '')).startswith('env:'):
                return dict(ok=False, problems=[f'"{assign}" is not an environment part of the score'])
            note = f'{assign}: {t.get("instrument")} -> {inst}'
            t['instrument'] = inst
        if add:
            tn = str(add.get('name') or '')
            if not NAME.match(tn) or any(t.get('name') == tn for t in tracks):
                return dict(ok=False, problems=[f'the new part needs a new name (lowercase, digits, _): "{tn}"'])
            t0 = float(add.get('start_beats') or 0.0)
            dl = float(add.get('length_beats') or 16.0)
            tracks.append(dict(name=tn, instrument=inst, role='environment', notes=[dict(t=t0, d=dl, p=60, v=1.0)],
                               fade_in_s=2.0, fade_out_s=2.0))
            note = f'new environment part {tn} on {inst} (beats {t0:g} to {t0 + dl:g}); move it in the timeline'
    out = {path: p}
    if score is not None:
        out[score_path] = score
    bdir = write_all(pdir, out)                     # the preset and the score land together or not at all
    written = [_show(f, pdir) for f in out]
    return dict(ok=True, written=written, instrument='env:' + name, note=note, hints=res['hints'], backup=bdir)

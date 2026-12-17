"""presetlib.py - every preset kind of the engine in one editor: list, open, check, save, and hear it while it changes.

    catalog(pid)                        every kind (presets.KINDS), its presets, where each comes from (shipped / project)
    open(pid, kind, name)               the merged preset, its origin, whether this page may write it, its check
    check(pid, kind, name, preset)      presets.preset_problems on the preset as it would be merged into the project
    save(pid, body)                     presets/<kind>/<name>.json in the project, or with "to": "library" in the
                                        user's preset library (presets.user_dir()); the old file backed up
    preview(pid, body)                  WAV bytes: the preset heard through the engine (see PREVIEW)

A shipped preset is never written: saving it writes the project's own file of that name, which presets.load lays
over the shipped one (a project writes only what it changes, but a whole copy merges the same). Two kinds are
read-only here: `gate` (a row is relaxed only through gate_profiles.py relax, with evidence and a reason - AGENTS.md
section 1) and `chem` (the inferred-chemistry model and the project's emotion arc, edited in the Project view).
A shipped fx chain is a starting point only (AGENTS.md section 1): it is saved under a new name.
"""
import json
import os
import re
import shutil
import tempfile

from common import ENGINE_LOCK, TEST_SECONDS, _load_json, _show, preset_root, write_all
from projects import pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{0,47}$')
READ_ONLY = {'gate': 'A gate row is a fact: relax it with `python scripts/gate_profiles.py relax` (evidence, a reason, '
                     'a root-cause verdict of mismatch), never by editing the profile here.',
             'chem': 'The inferred-chemistry model is shipped data; the project\'s emotion arc is edited in Project → Emotion arc.'}
GROUPS = [('Sound', ['instruments', 'hybrids', 'vocals', 'voice', 'sfx', 'calls', 'humanize', 'performance', 'mics']),
          ('Space', ['spaces', 'materials', 'environments']),
          ('Mix & delivery', ['mix', 'fx', 'outputs', 'layouts']),
          ('Composition', ['cultures', 'soul', 'styles', 'intent']),
          ('Engine', ['sfzlib', 'film', 'video', 'ear', 'gate', 'chem'])]
# kind -> how a preview sounds: a phrase on the instrument, one hit, the call, a groove, a phrase in the room
PREVIEW = {'instruments': 'phrase', 'hybrids': 'phrase', 'vocals': 'phrase', 'sfx': 'hit', 'calls': 'call',
           'humanize': 'groove', 'spaces': 'room', 'fx': 'chain'}
DESIGNER = {'spaces': 'room', 'environments': 'ambience', 'hybrids': 'instrument', 'vocals': 'vocal'}
MAX_S = TEST_SECONDS[2]


def _with(pdir, fn, extra=None):
    import presets
    with ENGINE_LOCK:
        presets.reset_projects()
        presets.add_project(pdir)
        if extra:
            presets.add_project(extra)
        try:
            return fn()
        finally:
            presets.reset_projects()


def _origin(p, pdir):
    """'shipped', 'library' (the user's preset library) or 'project'."""
    import presets
    return presets.origin((p or {}).get('_source'), pdir)


def _summary(p):
    for k in ('summary', 'character', 'description', 'label', 'note'):
        if isinstance(p.get(k), str) and p[k].strip():
            return p[k].strip().split('. ')[0][:140]
    return ''


def _kind_dir(kind):
    import presets
    return presets.KIND_DIRS.get(kind, kind)


def catalog(pid):
    import presets
    pdir = project_dir(pid)

    def run():
        kinds = {}
        for kind in presets.KINDS:
            items = []
            for name, p in sorted(presets.load(kind).items()):
                if not isinstance(p, dict) or name.startswith('_'):
                    continue
                items.append(dict(name=name, origin=_origin(p, pdir), summary=_summary(p),
                                  engine=p.get('engine'), sampled=kind == 'instruments' and not p.get('engine')))
            kinds[kind] = dict(kind=kind, items=items, required=presets.KINDS[kind]['required'],
                               read_only=READ_ONLY.get(kind), preview=PREVIEW.get(kind), designer=DESIGNER.get(kind))
        return kinds
    kinds = _with(pdir, run)
    groups = [dict(label=g, kinds=[k for k in ks if k in kinds]) for g, ks in GROUPS]
    seen = {k for g in groups for k in g['kinds']}
    rest = [k for k in kinds if k not in seen]
    if rest:
        groups.append(dict(label='Other', kinds=rest))
    return dict(groups=groups, kinds=kinds, gm=_gm(), banks=_banks())


def _gm():
    import soundbank as sb
    return sorted(sb.GM)


def _banks():
    import soundbank as sb
    return sorted(sb.catalog())


def _clean(p):
    return {k: v for k, v in (p or {}).items() if not str(k).startswith('_') or k in ('_what',)}


def open_preset(pid, kind, name):
    import presets
    pdir = project_dir(pid)
    if kind not in presets.KINDS:
        raise KeyError(f'no preset kind {kind!r}')

    def run():
        p = presets.load(kind).get(name)
        if p is None:
            raise KeyError(f'no {kind} preset {name!r}')
        designer = DESIGNER.get(kind)
        if kind == 'instruments' and isinstance(p, dict) and p.get('engine') == 'instrument/2':
            designer = 'instrument'
        return dict(kind=kind, name=name, origin=_origin(p, pdir), source=_show(p.get('_source'), pdir),
                    preset=_clean(p), problems=presets.preset_problems(kind, name, p), read_only=READ_ONLY.get(kind),
                    preview=PREVIEW.get(kind), designer=designer, docs=_docs(kind))
    return _with(pdir, run)


def _docs(kind):
    """path -> {doc, unit, low, high, options} the form shows for a kind, from the engine's own tables: the mix schema's
    ranges, enums and provenance notes for a mix preset, the vocal engine's clamp ranges and schema for a voice. A kind
    the engine documents nowhere gets {} (its numbers are knobs with a guide range)."""
    out = {}
    try:
        if kind == 'mix':
            import mix_schema as ms
            for (sec, key), (_t, lo, hi) in ms.RANGES.items():
                out[f'{sec}.{key}' if sec else key] = dict(low=lo, high=hi)
            for (sec, key), opts in ms.ENUMS.items():
                out.setdefault(f'{sec}.{key}' if sec else key, {})['options'] = list(opts)
            raw = _load_json(ms.MIX_DEFAULTS_PATH, {}) or {}
            for k, v in (raw.get('_provenance') or {}).items():
                if isinstance(v, str):
                    out.setdefault(k, {})['doc'] = v
        elif kind == 'vocals':
            from vocal_engine import data
            for path, (lo, hi) in (data.defaults().get('ranges') or {}).items():
                out[path] = dict(low=lo, high=hi)
            for sec, sc in (data._read('vocal.schema.json').get('properties') or {}).items():
                for k, v in ((sc or {}).get('properties') or {}).items():
                    d = out.setdefault(f'{sec}.{k}', {})
                    if v.get('description'):
                        d['doc'] = v['description']
                    if 'enum' in v:
                        d['options'] = list(v['enum'])
                    if 'low' not in d and v.get('minimum') is not None and v.get('maximum') is not None:
                        d['low'], d['high'] = v['minimum'], v['maximum']
    except Exception:                    # documentation is a courtesy: a table that fails to load leaves the form plain
        return {}
    return {k: v for k, v in out.items() if v}


def _staged(kind, name, preset):
    """A temporary presets root holding the edited preset, so the engine merges it over the project's exactly as a
    saved file would be."""
    tmp = tempfile.mkdtemp(prefix='mixer_preset_')
    d = os.path.join(tmp, 'presets', _kind_dir(kind))
    os.makedirs(d)
    with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as fh:
        json.dump(dict(_clean(preset), name=name), fh)
    return tmp


def check(pid, body):
    import presets
    pdir = project_dir(pid)
    kind, name, preset = body.get('kind'), str(body.get('name') or ''), body.get('preset')
    if kind not in presets.KINDS or not isinstance(preset, dict):
        raise ValueError('a kind of presets.KINDS and a preset object')
    tmp = _staged(kind, name or 'unsaved', preset)
    try:
        def run():
            p = presets.load(kind).get(name or 'unsaved') or {}
            return presets.preset_problems(kind, name or 'unsaved', p) + _extension_problems(kind)
        try:
            probs = [x.replace(tmp, '(unsaved)') for x in _with(pdir, run, tmp)]
        except Exception as exc:                        # a preset the loader cannot merge is its own problem
            probs = [f'{type(exc).__name__}: {exc}']
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dict(problems=probs)


def _extension_problems(kind):
    """A project's presets/<kind>/_fields.json documents fields; one naming a key the engine does not read is a
    typo or a wish, so it is reported (the engine's declaration is the truth, the extension only documents it)."""
    import preset_schema
    base = {r.get('path') for r in preset_schema.fields(kind)} - {r.get('path') for r in preset_schema.declared(kind)}
    return [f'presets/{kind}/_fields.json: "{path}" is not a field the engine reads for {kind}; the extension documents '
            f'the engine, it cannot make a key render' for path in sorted(base) if path]


def save(pid, body):
    """{kind, name, preset, from?} -> the project's presets/<kind>/<name>.json. `from` names the preset it was opened
    as: a shipped fx chain must get a new name."""
    import presets
    pdir = project_dir(pid)
    kind, name, preset = body.get('kind'), str(body.get('name') or '').strip(), body.get('preset')
    if kind not in presets.KINDS:
        raise KeyError(f'no preset kind {kind!r}')
    if kind in READ_ONLY:
        raise ValueError(READ_ONLY[kind])
    if not NAME.match(name):
        raise ValueError('a preset name of lower-case letters, digits and _ (starting with a letter)')
    if not isinstance(preset, dict):
        raise ValueError('a preset is a JSON object')
    src = body.get('from')
    if kind == 'fx' and src == name:
        cur = _with(pdir, lambda: presets.load('fx').get(name))
        if cur is not None and _origin(cur, pdir) == 'shipped':
            raise ValueError('a shipped fx chain is a starting point: save it under a name of this project (AGENTS.md section 1)')
    if body.get('to') == 'library' and presets.is_shipped(kind, name):
        raise ValueError(f'"{name}" is a shipped {kind} preset: the library never overrides a shipped name; save it under a new name')
    probs = check(pid, dict(kind=kind, name=name, preset=preset))['problems']
    if probs and not body.get('force'):
        return dict(ok=False, can_force=True, problems=probs)
    root, where = preset_root(pdir, body)
    path = os.path.join(root, _kind_dir(kind), name + '.json')
    if body.get('to') == 'library':
        if os.path.exists(path) and not body.get('overwrite'):
            return dict(ok=False, exists=True, problems=[f'presets/{_kind_dir(kind)}/{name}.json exists in {where}: replace it?'])
    elif not body.get('overwrite'):
        if os.path.exists(path) and src != name:
            return dict(ok=False, exists=True,
                        problems=[f'presets/{_kind_dir(kind)}/{name}.json exists in this project: replace it?'])
        if not os.path.exists(path) and src != name:   # opened as this shipped preset: its project copy is the point
            cur = _with(pdir, lambda: presets.load(kind).get(name))
            if cur is not None and _origin(cur, pdir) == 'shipped':
                return dict(ok=False, exists=True, shadows=True,
                            problems=[f'"{name}" is a shipped {kind} preset: saving it here makes a project override, and '
                                      'every part of this project that plays it changes'])
    with ENGINE_LOCK:
        saved = write_all(pdir, {path: dict(_clean(preset), name=name)})
    return dict(ok=True, kind=kind, name=name, file=_show(path, pdir).replace('\\', '/'), backup=saved, problems=probs,
                origin='library' if body.get('to') == 'library' else 'project')


# ------------------------------------------------------------------------------------------------ preview
PHRASES = {   # [t_beats, d_beats, pitch, velocity 0..1]
    'melody': [[0, .5, 60, .62], [.5, .5, 64, .7], [1, .5, 67, .74], [1.5, .5, 72, .8], [2, 1, 71, .7], [3, 1, 67, .6], [4, 2, 60, .66]],
    'chord': [[0, 2, 48, .6], [0, 2, 55, .6], [0, 2, 64, .62], [2, 2, 53, .6], [2, 2, 57, .6], [2, 2, 65, .62], [4, 2, 55, .64], [4, 2, 59, .6], [4, 2, 67, .66]],
    'low': [[0, 1, 36, .75], [1, .5, 36, .6], [1.5, .5, 43, .65], [2, 1, 41, .72], [3, 1, 43, .7], [4, 2, 36, .78]],
    'long': [[0, 4, 60, .7]],
    'drum': [[b * .5, .25, (36 if b % 4 == 0 else 38 if b % 4 == 2 else 42), (.85 if b % 4 == 0 else .7 if b % 4 == 2 else .5)] for b in range(16)],
}


def preview(pid, body):
    """{kind, name, preset, phrase?, notes?, bpm?, room?, send?} -> (wav bytes, meta)."""
    import presets
    pdir = project_dir(pid)
    kind, preset = body.get('kind'), body.get('preset')
    how = PREVIEW.get(kind)
    if not how:
        raise ValueError(f'a {kind} preset has no sound of its own to preview')
    if not isinstance(preset, dict):
        raise ValueError('a preset is a JSON object')
    import designer
    phrase = 'drum' if how == 'groove' else str(body.get('phrase') or 'melody')     # a pocket is heard on the kit
    notes = body.get('notes') or PHRASES.get(phrase) or PHRASES['melody']
    bpm = float(body.get('bpm') or 96)
    if how == 'phrase':                                       # the instrument's own audition (designer.py)
        dk = {'hybrids': 'hybrid', 'vocals': 'vocal'}.get(kind) or ('model' if preset.get('engine') else 'instrument')
        wav, meta = designer.audition(pid, dict(kind=dk, preset=dict(preset, name=body.get('name') or 'preview'), notes=notes,
                                                 bpm=bpm, room=body.get('room'), send=body.get('send'),
                                                 role=body.get('role') or ('drum' if phrase == 'drum' else None)), want_meta=True)
        return wav, meta
    name = 'ui_preview_' + re.sub(r'[^a-z0-9_]', '', str(body.get('name') or 'x').lower())[:24]
    tmp = _staged(kind, name, preset)
    try:
        def run():
            import numpy as np
            import render_natural as rn
            import soundbank
            from humanize_engine.timemap import tempo_map_for
            sr = rn.SR
            tm = tempo_map_for({'bpm': bpm, 'ts': [4, 4]})
            meta = {}
            if how == 'hit':
                sec = float(preset.get('seconds') or preset.get('duration_s') or 2.0)
                beats = min(MAX_S, max(.2, sec)) * bpm / 60.0
                tr = dict(name='preview', instrument='sfx:' + name, role='fx', notes=[dict(t=0, d=beats, p=60, v=.8)])
                y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
            elif how == 'call':
                from env_engine import calls
                y = calls.synth_animal_call(min(MAX_S, float(body.get('seconds') or 6.0)), sr, np.random.default_rng(7),
                                            call=name, bouts_per_min=30.0, first_s=0.2)
            elif how == 'groove':                             # a kit pattern played with this pocket, beside it without
                ns = [dict(t=float(n[0]), d=float(n[1]), p=int(n[2]), v=float(n[3])) for n in notes]
                tr = dict(name='audition', instrument='drums', role='drum', notes=ns, humanize={'pocket': name})
                with rn._STATS_LOCK:
                    for k in [k for k in rn.REPORT if k.startswith('audition')]:
                        del rn.REPORT[k]
                y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
                meta = designer._expressive(y, sr, bpm, {k: dict(v) for k, v in rn.REPORT.items() if k.startswith('audition')})
            elif how == 'chain':                              # an fx chain heard on a piano phrase (the source is body.source)
                import fx_engine
                ns = [dict(t=float(n[0]), d=float(n[1]), p=int(n[2]), v=float(n[3]))
                      for n in (PHRASES.get(str(body.get('source') or 'melody')) or PHRASES['melody'])]
                tr = dict(name='preview', instrument='piano', role='melody', notes=ns)
                y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
                chain = preset.get('chain') if isinstance(preset.get('chain'), list) else preset
                y = fx_engine.apply(np.asarray(y, dtype=np.float32), sr, chain, seed=7)
            else:                                             # room: a phrase on the piano heard in this space
                ns = [dict(t=float(n[0]), d=float(n[1]), p=int(n[2]), v=float(n[3])) for n in notes]
                tr = dict(name='preview', instrument='piano', role='melody', notes=ns)
                y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
                y = designer._in_room(y, sr, name, pdir, float(body.get('send') if body.get('send') is not None else 0.45))
            return y, sr, meta
        y, sr, meta = _with(pdir, run, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return _wav(y, sr), meta


def _wav(y, sr):
    import io
    import numpy as np
    import soundfile as sf
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 2 and y.shape[0] in (1, 2) and y.shape[1] > 2:
        y = y.T
    n = int(MAX_S * sr) + sr
    y = y[:n]
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.98:
        y = y * (0.98 / peak)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format='WAV', subtype='PCM_16')
    return buf.getvalue()

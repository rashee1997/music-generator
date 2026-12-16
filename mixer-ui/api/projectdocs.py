"""projectdocs.py - the project-wide settings the timeline does not show: what the render delivers and how it is placed
(the score's `output_targets`, the mix preset's `immersive` block), the performance declaration
(presets/performance/*.json) and the direction documents (the direction sheet, the composer brief, the notes plan, the
emotion arc) and the project manifest (project.mgproj.json: title, kind, tags and the output licence).

Nothing here decides a value. Every number is the engine's: the immersive defaults, ranges and enums come from
mix_schema (references/data/mix_defaults.json), the targets from render_targets, and each document is checked after it
is written by the same function the pipeline calls (mix_schema.validate, project_gate.immersive_problems,
bank_performance.validate, composer_brief.problems, notes_plan.problems, plan_gate.problems, emotion_trace.load_arc,
project_gate.direction_problems). A document is written even when its check reports problems - it is a draft until the
pipeline runs - and the page shows them; every write backs the old file up first (.ui_backups/<stamp>/).
"""
import copy
import glob
import json
import os

from common import ENGINE_LOCK, ROOT, _load_json, _show, _write_json, backup
from projects import pick_score, project_dir

TEMPLATES = os.path.join(ROOT, 'templates')

# kind -> where it lives in the project, whether several files are allowed, the template a missing file starts from
DOCS = {
    'plan': dict(label='Plan', path='direction/plan.json', template=os.path.join(TEMPLATES, 'plan.json'),
                 hint='what the piece will do, in everyday words, approved by the person before any note (references/workflow/intake.md)'),
    'direction_sheet': dict(label='Direction sheet', path='direction/direction_sheet.json',
                            template=os.path.join(TEMPLATES, 'direction_sheet.json'),
                            hint='the direction, the staging, the hits and the gate reason (CHECKLIST.md step 4)'),
    'composer_brief': dict(label='Composer brief', path='direction/composer_brief.json',
                           hint='the idea, the hook, the form and the bold choices (references/workflow/compose-first.md)'),
    'notes': dict(label='Notes plan', path='direction/notes.json',
                  hint='sections with their tension and device, every part as pitches (notes_plan.py)'),
    'emotion_arc': dict(label='Emotion arc', path='presets/gate/chem/emotion_arc.json',
                        template=os.path.join(TEMPLATES, 'emotion_arc.json'),
                        hint='a refined meaningful brief distilled from the raw request (never verbatim chat wording), the research, the emotion words of each section (step 4.10)'),
    'performance': dict(label='Performance', path='presets/performance/*.json', many=True,
                        hint='round robin, key-off, legato and microphone sets the engines deliver'),
    'variation': dict(label='When the tune comes back', path='direction/variation.json',
                      template=os.path.join(TEMPLATES, 'variation.json'), schema='variation',
                      hint='how much the returns of the tune and the parts change, the parts that repeat on purpose '
                           '(scripts/variation.py, references/scoring/theme-variation.md)'),
    'manifest': dict(label='Project manifest', path='project.mgproj.json', schema='project.mgproj',
                     hint='what marks the folder as a project: title, kind and the tags and output licence of the '
                          'deliverables (references/schemas/project.mgproj.schema.json)'),
}

# the manifest fields only the engine writes: the editor keeps them as they are on disk
MANIFEST_KEPT = ('$schema', 'format', 'format_version', 'id', 'created_at', 'updated_at', 'engine', 'film', 'adopted')


# ------------------------------------------------------------------------------------------------ spatial & delivery
def _mix_path(pdir):
    import session
    score_path, _ = pick_score(pdir, None)
    score = (_load_json(score_path, {}) or {}) if score_path else {}
    return score_path, score, session._mix_preset_path(pdir, score)


def _own(block, defaults, had):
    """What the project's preset writes: the whole block as the page shows it, or nothing when the project had no block
    and the page left every default as it is. Whole, because spatial_engine/render.py lays the preset's block over the
    defaults one level deep (half an hrtf block would lose its other half) and project_gate.immersive_problems asks the
    project's own block for height_by_role and max_elevation."""
    return {} if not had and block == defaults else copy.deepcopy(block)


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _immersive_docs():
    """path -> {doc, low, high, options} for the tree form, from mix_schema and the defaults' provenance notes."""
    import mix_schema as ms
    raw = _load_json(ms.MIX_DEFAULTS_PATH, {}) or {}
    prov = raw.get('_provenance') or {}
    out = {}
    for (sec, key), (_t, lo, hi) in ms.RANGES.items():
        if sec == 'immersive':
            out[key] = dict(low=lo, high=hi)
    for (sec, key), opts in ms.ENUMS.items():
        if sec == 'immersive':
            out.setdefault(key, {})['options'] = list(opts)
    for k, v in prov.items():
        if k.startswith('immersive.'):
            out.setdefault(k[len('immersive.'):], {})['doc'] = v
    return out, prov.get('immersive', '')


def spatial(pid):
    import mix_schema as ms
    import render_targets as rt
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        _sp, score, mix_path = _mix_path(pdir)
        own = ((_load_json(mix_path, {}) or {}).get('immersive') or {}) if mix_path else {}
        res = rt.resolve(score)
        targets = []
        for n in rt.names():
            g = rt.get(n) or {}
            targets.append(dict(name=n, buildable=rt.buildable(n), channels=rt.channels(n),
                                summary=str(g.get('summary') or g.get('character') or '').split('. ')[0],
                                reason=g.get('unavailable_reason')))
        docs, about = _immersive_docs()
        try:
            import headsets
            heads = sorted(headsets.sets())
        except Exception:
            heads = []
    return dict(requested=res['requested'], selected=res['selected'], problems=res['problems'],
                default_targets=rt.default(), targets=targets,
                immersive=_merge(ms.DEFAULTS['immersive'], own), defaults=ms.DEFAULTS['immersive'], own=own,
                docs=docs, about=about, headsets=heads, mix_preset=_show(mix_path, pdir))


PREVIEW_ORDER = 5           # the WASM monitor's order (wasm_preview/src/binaural.rs ORDER, ABI 12): the render's own


def headphone_filters(pid, body):
    """{sr?, order?} -> (float32 bytes, meta): the piece's own MagLS decoder for the page's headphone monitor.

    The filters are `spatial_hrtf.binaural.magls(order)` built with the project's merged `immersive.hrtf` block (head
    set, symmetrise, f_trans_hz, diffuse_eq, covariance_constraint), so the preview hears the decoder the render uses,
    at the preview's order. The engine builds them at 44.1 kHz; another rate is resampled (polyphase). The body is
    `[2][(order+1)^2][taps]` little-endian float32; meta gives the shape and the head set."""
    import numpy as np
    import mix_context
    import mix_schema as ms
    from designer import _with_project
    pdir = project_dir(pid)
    sr = int(body.get('sr') or 48000)
    if sr not in (44100, 48000):
        raise ValueError('sr: 44100 or 48000')
    order = int(body.get('order') or PREVIEW_ORDER)
    if not 1 <= order <= PREVIEW_ORDER:
        raise ValueError(f'order: 1 to {PREVIEW_ORDER}')

    def run():
        from mix_engine import placement
        from spatial_hrtf import binaural
        _sp, _score, mix_path = _mix_path(pdir)
        own = ((_load_json(mix_path, {}) or {}).get('immersive') or {}) if mix_path else {}
        imm = _merge(ms.DEFAULTS['immersive'], own)
        prev_ctx = mix_context.make_current(mix_context.MixContext({'immersive': imm}))
        prev_set = dict(binaural._dataset)
        try:
            placement._use_head_set(imm)
            head = binaural._dataset['name']
            try:
                dec = np.asarray(binaural.magls(order), dtype=np.float64)
            except (OSError, FileNotFoundError) as exc:
                raise ValueError(f'the head data for "{head}" is not on disk ({exc}); run python -m spatial_hrtf.data '
                                 'from scripts/') from exc
        finally:
            binaural._dataset.update(prev_set)
            mix_context.make_current(prev_ctx)
        return dec, head

    dec, head = _with_project(pdir, run)
    if sr != binaural_sr():
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr, binaural_sr())
        dec = resample_poly(dec, sr // g, binaural_sr() // g, axis=-1)
    dec = np.ascontiguousarray(dec, dtype='<f4')
    meta = dict(order=order, channels=int(dec.shape[1]), taps=int(dec.shape[2]), sr=sr, head_set=head)
    return dec.tobytes(), meta


def layout_decoder(body):
    """{speakers: [{name, azimuth, elevation}], order?} -> (float32 bytes, meta): the render's AllRAD (max-rE) decoder
    for a speaker layout, `[speakers][(order+1)^2]`, in the order the speakers were given (LFE speakers left out by
    the page). It decodes the engine's own field (`hoa.allrad_matrix`, the decoder `spatial_engine` renders a layout
    with and channel QA decodes AmbiX with), so the page's WASM engine runs a 36-speaker layout as one matrix."""
    import numpy as np
    from spatial_engine import hoa, pan
    order = int(body.get('order') or PREVIEW_ORDER)
    if not 1 <= order <= PREVIEW_ORDER:
        raise ValueError(f'order: 1 to {PREVIEW_ORDER}')
    raw = body.get('speakers') or []
    if not isinstance(raw, list) or not 1 <= len(raw) <= 128:
        raise ValueError('speakers: 1 to 128 non-LFE speakers')
    spk = []
    for sp in raw:
        az, el = float(sp['azimuth']), float(sp.get('elevation') or 0.0)
        spk.append(dict(name=str(sp['name']), azimuth=az, elevation=el, vector=pan.vector(az, el)))
    dec = np.asarray(hoa.allrad_matrix(spk, order), dtype=np.float64)     # pure, cached per layout
    if dec.shape != (len(spk), (order + 1) ** 2):
        raise ValueError(f'decoder shape {dec.shape}')
    dec = np.ascontiguousarray(dec, dtype='<f4')
    return dec.tobytes(), dict(order=order, speakers=len(spk), channels=int(dec.shape[1]))


def binaural_sr():
    from spatial_hrtf import binaural
    return int(binaural.SR)


def _fields(pdir):
    """The ambisonic files a render delivered (out/*.wav with (order + 1)^2 channels, order 1 or more), newest first."""
    import soundfile as sf
    found = []
    for path in glob.glob(os.path.join(pdir, 'out', '*.wav')):
        try:
            info = sf.info(path)
        except RuntimeError:
            continue
        n = int(info.channels)
        if n >= 4 and int(round(n ** 0.5)) ** 2 == n:
            found.append((os.path.getmtime(path), os.path.basename(path), n, float(info.duration)))
    return [dict(file=f, channels=n, seconds=round(d, 2)) for _t, f, n, d in sorted(found, reverse=True)]


def spatial_map(pid, body):
    """{file?, expect?: [[az, el, label], ...]} -> where a delivered AmbiX field puts its sound (scripts/spatial_map.py).

    `file` is one of the project's ambisonic deliverables in out/ (the newest when left out). The analysis is cached in
    analysis/spatial/ by the file's size and time, so asking again is instant; `expect` (the page sends each part's
    placed direction) is compared with the heard peaks on every call."""
    import spatial_map as sm
    pdir = project_dir(pid)
    files = _fields(pdir)
    if not files:
        raise ValueError('no ambisonic file in out/: render with the "ambix" deliverable first (Project, Delivery & space)')
    name = body.get('file') or files[0]['file']
    if name not in {f['file'] for f in files}:
        raise ValueError(f'"{name}" is not an ambisonic file in out/')
    path = os.path.join(pdir, 'out', name)
    st = os.stat(path)
    tag = f'{st.st_size}:{int(st.st_mtime)}:{sm.MAX_ORDER}:{sm.GRID_STEP_DEG:g}'
    cache = os.path.join(pdir, 'analysis', 'spatial', os.path.splitext(name)[0] + '.map.json')
    doc = _load_json(cache, None) if os.path.isfile(cache) else None
    if not doc or doc.get('tag') != tag:
        import soundfile as sf
        data, sr = sf.read(path, always_2d=True, dtype='float32')
        doc = sm.to_json(sm.analyse(sm.from_ambix(data), sr))
        doc['tag'] = tag
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        _write_json(cache, doc)
    expects = []
    for row in body.get('expect') or []:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            raise ValueError('expect: a list of [azimuth, elevation, label]')
        expects.append((float(row[0]), float(row[1]), str(row[2]) if len(row) > 2 else f'{row[0]},{row[1]}'))
    out = {k: v for k, v in doc.items() if k != 'tag'}
    out.update(file=name, files=files, placed_vs_heard=sm.compare(doc, expects) if expects else [])
    return out


def spatial_save(pid, body):
    """body: {targets: [names] | null (the default list), immersive: the whole block as the page shows it}."""
    import mix_schema as ms
    import presets
    import project_gate
    import render_targets as rt
    from pathlib import Path
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        score_path, score, mix_path = _mix_path(pdir)
        if not score_path:
            raise ValueError('the project has no score')
        new_score = copy.deepcopy(score)
        if 'targets' in body:
            t = body.get('targets')
            if t is None:
                new_score.pop(rt.SCORE_KEY, None)
                new_score.pop(rt.LEGACY_SCORE_KEY, None)
            else:
                new_score[rt.SCORE_KEY] = [str(x) for x in t]
                new_score.pop(rt.LEGACY_SCORE_KEY, None)
        problems = list(rt.resolve(new_score)['problems'])
        mix = None
        if 'immersive' in body:
            if not mix_path:
                raise ValueError('the project has no mix preset of its own (presets/mix/*.json named by the score)')
            mix = _load_json(mix_path, {}) or {}
            imm = body.get('immersive')
            if not isinstance(imm, dict):
                raise ValueError('immersive must be an object')
            own = _own(imm, ms.DEFAULTS['immersive'], set(mix.get('immersive') or {}))
            if own:
                mix['immersive'] = own
            else:
                mix.pop('immersive', None)
            problems += [f'mix: {p}' for p in ms.validate(mix)]
        if problems:                                           # the render would refuse it: nothing is written
            return dict(ok=False, problems=problems)
        paths = [score_path] + ([mix_path] if mix is not None else [])
        saved = backup(pdir, paths)
        if new_score != score:
            _write_json(score_path, new_score)
        if mix is not None:
            _write_json(mix_path, mix)
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            problems += project_gate.immersive_problems(new_score, Path(pdir))
        except Exception as exc:
            problems.append(f'immersive check could not run ({type(exc).__name__}: {exc})')
    return dict(ok=True, problems=problems, backup=saved,
                written=[_show(p, pdir) for p in paths])


# ------------------------------------------------------------------------------------------------ documents
def _files(pdir, kind):
    spec = DOCS[kind]
    if spec.get('many'):
        return sorted(os.path.relpath(p, pdir) for p in glob.glob(os.path.join(pdir, spec['path'])))
    return [spec['path']] if os.path.exists(os.path.join(pdir, spec['path'])) else []


def docs(pid):
    pdir = project_dir(pid)
    return dict(kinds=[dict(kind=k, label=v['label'], hint=v['hint'], files=_files(pdir, k), many=bool(v.get('many')),
                            path=v['path'], can_create=bool(v.get('template')) or k in ('performance', 'notes', 'composer_brief'),
                            schema=v.get('schema'))
                       for k, v in DOCS.items()])


def _resolve(pdir, kind, rel):
    if kind not in DOCS:
        raise KeyError(f'no document kind {kind!r}')
    allowed = _files(pdir, kind)
    if not rel:
        rel = allowed[0] if allowed else DOCS[kind]['path']
    if rel not in allowed and rel != DOCS[kind]['path']:
        raise KeyError(f'{rel} is not a {DOCS[kind]["label"]} file of this project')
    if '*' in rel:
        raise KeyError(f'name the {DOCS[kind]["label"]} file')
    return rel, os.path.join(pdir, rel)


def check(pdir, kind, data):
    """[{level, text}] for a document, by the engine's own check of its kind."""
    out = []
    add = lambda level, text: out.append(dict(level=level, text=str(text)))     # noqa: E731
    try:
        if kind == 'performance':
            import bank_performance
            for p in bank_performance.validate(data):
                add('FAIL', p)
        elif kind == 'plan':
            import plan_gate
            for level, p in plan_gate.problems(data):
                add(level, f'plan.{p}' if not p.startswith('plan') else p)
            st = plan_gate.status(data)
            if st in ('draft', 'changed'):
                add('INFO', 'waiting for the person\'s approval' if st == 'draft' else 'changed after it was approved: ask again')
        elif kind == 'composer_brief':
            import composer_brief
            for p in composer_brief.problems(data):
                add('FAIL', f'composer_brief.{p}')
        elif kind == 'notes':
            import notes_plan
            base = notes_plan.base_score(data, pdir)
            for level, msg in notes_plan.problems(data, base=base):
                add(level, msg)
        elif kind == 'emotion_arc':
            import emotion_trace
            emotion_trace.load_arc(pdir)
        elif kind == 'variation':
            import variation
            for level, p in variation.doc_problems(data):
                add(level, f'variation.{p}')
        elif kind == 'manifest':
            import output_license
            import schema_check
            for where, msg in schema_check.validate(data, schema_check.load('project.mgproj')):
                add('FAIL', f'{where}: {msg}' if where else msg)
            lic = (data.get('output') or {}).get('license') if isinstance(data, dict) else None
            if not lic:
                add('INFO', 'no output licence chosen yet: the plan step asks the person before the next render')
            else:
                score_path, _ = pick_score(pdir, None)
                score = (_load_json(score_path, {}) or {}) if score_path else {}
                for level, text in output_license.conflicts(lic, output_license.sources(pdir, score)):
                    add(level, text)
        elif kind == 'direction_sheet':
            import project_gate
            from pathlib import Path
            for p in project_gate.direction_problems(Path(pdir)):
                add('FAIL', p)
    except Exception as exc:                                   # a check that raises is the problem it names
        add('FAIL', f'{type(exc).__name__}: {exc}' if not str(exc).startswith(kind) else exc)
    return out


def doc_get(pid, kind, rel=None):
    pdir = project_dir(pid)
    rel, path = _resolve(pdir, kind, rel)
    if not os.path.exists(path):
        out = dict(kind=kind, file=rel, exists=False, data=None, problems=[])
        if kind == 'plan':          # no plan is a hold too: the pipeline's plan gate refuses the render the same way
            import plan_gate
            out.update(status='missing', hold=plan_gate.hold(None), sheet=plan_gate.SHEET.replace(os.sep, '/'))
        return out
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    try:
        data = json.loads(text)
    except ValueError as exc:
        return dict(kind=kind, file=rel, exists=True, data=None, text=text, problems=[dict(level='FAIL', text=f'not valid JSON: {exc}')])
    with ENGINE_LOCK:
        probs = check(pdir, kind, data)
    out = dict(kind=kind, file=rel, exists=True, data=data, problems=probs)
    if kind == 'plan':
        import plan_gate
        out.update(status=plan_gate.status(data), readable=plan_gate.readable(data), hold=plan_gate.hold(data),
                   sheet=plan_gate.SHEET.replace(os.sep, '/'))
    return out


def plan_act(pid, body):
    """The person's own act on the plan, from a button they pressed: {approve: words} | {skip: words, request?} |
    {sketch: {verdict, words, score?}}. The co-pilot proposes a plan; only these write the person's record."""
    import plan_gate
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        backup(pdir, [plan_gate.path_of(pdir)])
        if 'approve' in body:
            doc = plan_gate.approve(pdir, body.get('approve'))
        elif 'skip' in body:
            doc = plan_gate.skip(pdir, body.get('skip'), body.get('request') or '')
        elif 'sketch' in body:
            sk = body.get('sketch') or {}
            doc = plan_gate.record_sketch(pdir, sk.get('verdict'), sk.get('words'), sk.get('score'))
        else:
            raise ValueError('approve, skip or sketch')
    return dict(ok=True, status=plan_gate.status(doc), data=doc)


def _starter(pdir, kind, name):
    spec = DOCS[kind]
    if spec.get('template') and os.path.exists(spec['template']):
        return _load_json(spec['template'], {}) or {}
    if kind == 'performance':
        import bank_performance
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        d = bank_performance.doc()
        d['name'] = name
        return d
    if kind == 'composer_brief':
        return dict(idea='', hook=dict(track='', at_bar=1, shape=''), form='', orchestration='', bold_choices=[],
                    generic_version='', copy_ok=[])
    if kind == 'notes':
        return dict(sections=[], parts=[])
    raise ValueError(f'no starting point for a {spec["label"]}')


def _manifest_save(pdir, rel, path, data):
    """The manifest editor's save: the engine's own fields stay as they are on disk, and so does the output licence (it
    changes only by the person's own choice: the plan approval or the licence chooser). Nothing is written when the
    result does not match the schema, because a broken manifest would stop the project opening."""
    import project_manifest
    old = project_manifest.read(pdir) or {}
    doc = {k: v for k, v in data.items() if k not in MANIFEST_KEPT}
    doc.update({k: old[k] for k in MANIFEST_KEPT if k in old})
    out = dict(doc.get('output') or {})
    out['license'] = (old.get('output') or {}).get('license')
    out['chosen'] = (old.get('output') or {}).get('chosen')
    doc['output'] = out
    probs = [p for p in check(pdir, 'manifest', dict(doc, updated_at=old.get('updated_at', ''))) if p['level'] == 'FAIL']
    if probs:
        return dict(ok=False, problems=[p['text'] for p in probs])
    saved = backup(pdir, [path])
    doc = project_manifest.write(pdir, doc)
    return dict(ok=True, kind='manifest', file=rel, data=doc, problems=check(pdir, 'manifest', doc), backup=saved)


def license_choices():
    """The output licence choices in plain words, the recommendation and why (references/data/licenses/output_licenses.json)."""
    import output_license
    cat = output_license.catalog()
    return dict(choices=[{k: v for k, v in output_license.get(i).items() if not k.startswith('_')}
                         for i in output_license.ids()],
                recommended=cat.get('recommended'), recommended_why=cat.get('recommended_why', ''))


def license_set(pid, body):
    """{license, words?}: the person's own choice from the licence chooser (a button they pressed)."""
    import output_license
    import project_manifest
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        backup(pdir, [project_manifest.path_of(pdir)])
        doc = project_manifest.set_license(pdir, body.get('license'), body.get('words') or '', via='mixer')
        score_path, _ = pick_score(pdir, None)
        score = (_load_json(score_path, {}) or {}) if score_path else {}
        srcs = output_license.sources(pdir, score)
        rows = [dict(level=l, text=t) for l, t in output_license.conflicts(doc['output']['license'], srcs)]
    return dict(ok=True, data=doc, problems=rows, credits=output_license.credits(srcs))


def doc_save(pid, body):
    """body: {kind, file?, data, create?: name}. Writes the document (backing the old one up) and returns its check."""
    pdir = project_dir(pid)
    kind = body.get('kind')
    if kind not in DOCS:
        raise KeyError(f'no document kind {kind!r}')
    with ENGINE_LOCK:
        if 'create' in body:
            name = str(body.get('create') or '').strip().lower().replace(' ', '_')
            if DOCS[kind].get('many'):
                import re
                if not re.match(r'^[a-z][a-z0-9_]{0,39}$', name):
                    raise ValueError('a file name of letters, digits and _')
                rel = DOCS[kind]['path'].replace('*', name)
            else:
                rel = DOCS[kind]['path']
            path = os.path.join(pdir, rel)
            if os.path.exists(path):
                raise ValueError(f'{rel} exists already')
            data = _starter(pdir, kind, name)
        else:
            rel, path = _resolve(pdir, kind, body.get('file'))
            data = body.get('data')
            if not isinstance(data, dict):
                raise ValueError('a document is a JSON object')
            if kind == 'manifest':
                return _manifest_save(pdir, rel, path, data)
            if kind == 'plan' and body.get('proposal'):
                # a proposal (the co-pilot's) never carries an approval or a skip: those are the person's
                data = dict(data, approved=None, skip_plan=None)
        saved = backup(pdir, [path])
        _write_json(path, data)
        if kind == 'plan':          # the person's page beside it (direction/plan_sheet.md) always shows this plan
            import plan_gate
            plan_gate.write_sheet(pdir, data)
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        probs = check(pdir, kind, data)
    return dict(ok=True, kind=kind, file=rel, data=data, problems=probs, backup=saved)

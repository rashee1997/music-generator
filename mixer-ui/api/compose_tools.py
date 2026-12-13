"""compose_tools.py - Composition, arrangement, and tension-plan endpoints for mixer-ui.

Thin adapter over the engine's own composition modules:
  * palette.suggest / meter.suggest -> Palette & Meter Suggesters with rationale & rejected alternatives
  * candidates.best / idioms.realise / counterpoint.make_counterline / harmony_fit.fit -> Motif, Phrase & Idiom Generator
  * notes_plan.problems / notes_plan.build -> Notes Plan & Tension Compiler
"""
import copy
import io
import os

from common import ENGINE_LOCK, _load_json, _show, _write_json, backup
from projects import pick_score, project_dir


def _ds_path(pdir):
    return os.path.join(pdir, 'direction', 'direction_sheet.json')


def _np_path(pdir):
    return os.path.join(pdir, 'direction', 'notes.json')


def suggest(pid, brief=''):
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        import meter
        import palette
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            ds = _load_json(_ds_path(pdir), {}) or {}
            if not brief:
                brief = ds.get('brief') or ds.get('concept') or ds.get('mood') or ''
            avoid = ds.get('avoid_sounds') or ()
            pal = palette.suggest(brief or 'instrumental cue', project=pdir, per_group=4, avoid=avoid)
            met = meter.suggest(brief or 'instrumental cue', project=pdir, n=4)
            return dict(
                brief=brief,
                palette=pal,
                meter=met,
                current_instrumentation=ds.get('instrumentation') or {},
                current_meter=ds.get('meter') or {},
            )
        finally:
            presets.reset_projects()


def save_suggestions(pid, body):
    pdir = project_dir(pid)
    ds_path = _ds_path(pdir)
    score_path, _ = pick_score(pdir, body.get('score'))
    to_backup = [ds_path] + ([score_path] if body.get('apply_to_score') and score_path else [])
    bdir = backup(pdir, to_backup)

    ds = _load_json(ds_path, {}) or {}
    if 'instrumentation' in body and isinstance(body['instrumentation'], dict):
        ds['instrumentation'] = body['instrumentation']
    if 'meter' in body and isinstance(body['meter'], dict):
        ds['meter'] = body['meter']
    _write_json(ds_path, ds)

    written = [_show(ds_path, pdir)]
    if body.get('apply_to_score') and score_path:
        score = _load_json(score_path, {}) or {}
        m_blk = body.get('meter') or {}
        ts_str = m_blk.get('bar') or m_blk.get('ts')
        if isinstance(ts_str, str) and '/' in ts_str:
            parts = ts_str.split('/', 1)
            try:
                score['ts'] = [int(parts[0]), int(parts[1])]
                _write_json(score_path, score)
                written.append(_show(score_path, pdir))
            except ValueError:
                pass
    return dict(ok=True, written=written, backup=bdir)


def idioms_catalog():
    with ENGINE_LOCK:
        import idioms
        import notes_plan
        lib = idioms.library() or {}
        out = []
        for name, spec in sorted(lib.items()):
            if not isinstance(spec, dict):
                continue
            out.append(dict(
                name=name,
                role=spec.get('role') or 'chord',
                summary=spec.get('summary') or spec.get('character') or '',
                register=spec.get('register'),
                art=spec.get('art'),
            ))
        np_data = {}
        try:
            np_data = notes_plan.data() or {}
        except Exception:
            pass
        return dict(idioms=out, tension_devices=sorted((np_data.get('tension_devices') or {}).keys()))


def generate(pid, body):
    pdir = project_dir(pid)
    kind = str(body.get('kind') or 'motif')
    with ENGINE_LOCK:
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            score_path, _ = pick_score(pdir, body.get('score'))
            score = (_load_json(score_path, {}) or {}) if score_path else {}
            import theory
            key = str(body.get('key') or score.get('key') or 'C')
            mode = str(body.get('mode') or score.get('mode') or 'minor')
            if ' ' in key and not body.get('mode'):
                parts_k = key.split(None, 1)
                key, mode = parts_k[0], parts_k[1].lower().replace(' ', '_')
            key_obj = theory.Key(key, mode)
            ts = score.get('ts') or [4, 4]
            bb = float(body.get('bb') or (ts[0] * 4.0 / ts[1] if isinstance(ts, list) and len(ts) == 2 else 4.0))
            seed = int(body.get('seed') or 0)

            if kind == 'motif':
                import candidates
                import phrase
                raw_motif = body.get('motif') or {'degrees': [1, 3, 5, 4, 2], 'rhythm': [0.5, 0.5, 1.0, 0.5, 1.5]}
                motif_ns = phrase.motif_notes(raw_motif, key_obj) if isinstance(raw_motif, dict) else list(raw_motif)
                n = max(4, min(32, int(body.get('n') or 12)))
                top = max(1, min(8, int(body.get('top') or 4)))
                res = candidates.best(motif_ns, key_obj, n=n, top=top, seed=seed, bb=bb)
                out = []
                for i, c in enumerate(res):
                    ops = c.get('ops') or []
                    op_str = ', '.join(f'{op[0]}({",".join(str(x) for x in op[1:])})' for op in ops) if ops else 'original'
                    raw_sc = c.get('score', 0.0)
                    sc_val = raw_sc.get('total', raw_sc.get('score', 0.0)) if isinstance(raw_sc, dict) else raw_sc
                    out.append(dict(
                        id=f'cand_{i}',
                        label=f'Candidate {i + 1}: {op_str}',
                        score=round(float(sc_val or 0.0), 3),
                        ops=ops,
                        notes=c.get('notes') or [],
                    ))
                return dict(ok=True, kind=kind, candidates=out)

            if kind == 'idiom':
                import idioms
                name = str(body.get('idiom') or '')
                if not name:
                    raise ValueError('idiom name is required')
                chords = body.get('chords') or ['i', 'VI', 'iv', 'V']
                if isinstance(chords, str):
                    chords = [x.strip() for x in chords.replace(',', ' ').split() if x.strip()]
                bars = max(1, min(32, int(body.get('bars') or 4)))
                at = float(body.get('at') or 0.0)
                dyn_a = float(body.get('dyn_start') or 0.55)
                dyn_b = float(body.get('dyn_end') or 0.75)
                art = body.get('art') or None
                out = []
                for i in range(3):
                    ns = idioms.realise(name, chords, key_obj, bars, bb=bb, seed=seed + i, dyn=(dyn_a, dyn_b), at=at, art=art)
                    out.append(dict(
                        id=f'idiom_{i}',
                        label=f'{name} (seed {seed + i})',
                        notes=ns,
                    ))
                return dict(ok=True, kind=kind, candidates=out)

            if kind == 'counterpoint':
                import counterpoint
                tname = str(body.get('track') or '')
                tr = next((t for t in (score.get('tracks') or []) if str(t.get('name') or t.get('instrument')) == tname), None)
                if not tr or not tr.get('notes'):
                    raise ValueError(f'track {tname!r} has no notes to write counterpoint against')
                melody = [dict(n) for n in tr['notes']]
                species = int(body.get('species') or 1)
                lo = int(body.get('lo') or 48)
                hi = int(body.get('hi') or 72)
                chords = body.get('chords') or None
                if isinstance(chords, str) and chords.strip():
                    chords = [x.strip() for x in chords.replace(',', ' ').split() if x.strip()]
                else:
                    chords = None
                line = counterpoint.make_counterline(melody, key_obj, chords_by_bar=chords, lo=lo, hi=hi, species=species, bb=bb)
                chk = counterpoint.check(melody, line, species=species, key=key_obj)
                return dict(ok=True, kind=kind, candidates=[dict(
                    id='cp_0',
                    label=f'Species {species} counterline vs {tname}',
                    notes=line,
                    check=chk,
                )])

            if kind == 'harmony_fit':
                import harmony_fit
                tname = str(body.get('track') or '')
                tr = next((t for t in (score.get('tracks') or []) if str(t.get('name') or t.get('instrument')) == tname), None)
                if not tr:
                    raise ValueError(f'track {tname!r} not found in score')
                windows = body.get('windows') or []
                if not windows:
                    dur_beats = max((float(n.get('t', 0)) + float(n.get('d', 0)) for n in tr.get('notes') or []), default=16.0)
                    windows = [[0.0, dur_beats]]
                new_score, moved = harmony_fit.fit(copy.deepcopy(score), tname, [tuple(w) for w in windows])
                new_tr = next((t for t in new_score.get('tracks') or [] if str(t.get('name') or t.get('instrument')) == tname), None)
                return dict(ok=True, kind=kind, candidates=[dict(
                    id='hf_0',
                    label=f'Harmony fit on {tname} ({moved} notes adjusted)',
                    moved=moved,
                    notes=(new_tr or {}).get('notes') or [],
                )])

            raise ValueError(f'unknown generator kind {kind!r}')
        finally:
            presets.reset_projects()


def audition(pid, body):
    pdir = project_dir(pid)
    notes = body.get('notes') or []
    if not notes:
        raise ValueError('no notes to audition')
    inst = str(body.get('instrument') or 'piano')
    role = str(body.get('role') or 'melody')
    with ENGINE_LOCK:
        import numpy as np
        import presets
        import render_natural as rn
        import soundbank
        import soundfile as sf
        from humanize_engine.timemap import tempo_map_for
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            score_path, _ = pick_score(pdir, body.get('score'))
            score = (_load_json(score_path, {}) or {}) if score_path else {}
            bpm = float(score.get('bpm') or 110.0)
            ts = tuple(score.get('ts') or (4, 4))
            t0 = min(float(n.get('t', 0.0)) for n in notes)
            shifted = [dict(n, t=round(float(n.get('t', 0.0)) - t0, 4)) for n in notes]
            tm = tempo_map_for({'bpm': bpm, 'ts': list(ts), 'tracks': []})
            tr = dict(name='audition', instrument=inst, role=role, notes=shifted)
            if isinstance(body.get('sfz'), dict):
                tr['sfz'] = body['sfz']
            audio = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, ts, float(score.get('swing') or 0.5))
            y = np.asarray(audio, dtype=np.float32)
            if y.ndim == 2 and y.shape[0] in (1, 2) and y.shape[1] > 2:
                y = y.T
            pk = float(np.max(np.abs(y))) if y.size else 0.0
            if pk > 0.98:
                y = y * (0.98 / pk)
            buf = io.BytesIO()
            sf.write(buf, y, rn.SR, format='WAV', subtype='PCM_16')
            return buf.getvalue()
        finally:
            presets.reset_projects()


def insert_notes(pid, body):
    pdir = project_dir(pid)
    score_path, _ = pick_score(pdir, body.get('score'))
    if not score_path:
        raise ValueError('project has no score')
    notes = body.get('notes') or []
    if not notes:
        raise ValueError('no notes to insert')
    tname = str(body.get('track') or '').strip()
    mode = str(body.get('mode') or 'replace')  # replace | append | new_track
    offset = float(body.get('offset_beats') or 0.0)
    clean_notes = []
    for n in notes:
        d = dict(
            t=round(max(0.0, float(n.get('t', 0.0)) + offset), 4),
            d=round(max(0.05, float(n.get('d', 0.5))), 4),
            p=int(max(0, min(127, int(n.get('p', 60))))),
            v=int(max(1, min(127, int(n.get('v', 80))))),
        )
        if n.get('art'):
            d['art'] = str(n['art'])
        clean_notes.append(d)

    bdir = backup(pdir, [score_path])
    score = _load_json(score_path, {}) or {}
    tracks = score.setdefault('tracks', [])
    if mode == 'new_track' or not tname:
        base = tname or 'generated_part'
        existing = {str(t.get('name') or t.get('instrument')) for t in tracks}
        name = base
        i = 2
        while name in existing:
            name = f'{base}_{i}'
            i += 1
        tracks.append(dict(
            name=name,
            instrument=str(body.get('instrument') or 'acoustic_grand_piano'),
            role=str(body.get('role') or 'melody'),
            notes=sorted(clean_notes, key=lambda x: (x['t'], x['p'])),
        ))
        target = name
    else:
        tr = next((t for t in tracks if str(t.get('name') or t.get('instrument')) == tname), None)
        if tr is None:
            raise ValueError(f'track {tname!r} not found')
        if mode == 'append':
            tr['notes'] = sorted(list(tr.get('notes') or []) + clean_notes, key=lambda x: (x['t'], x['p']))
        else:
            tr['notes'] = sorted(clean_notes, key=lambda x: (x['t'], x['p']))
        target = tname

    _write_json(score_path, score)
    return dict(ok=True, track=target, count=len(clean_notes), file=_show(score_path, pdir), backup=bdir)


def notes_plan_get(pid):
    pdir = project_dir(pid)
    np_path = _np_path(pdir)
    score_path, _ = pick_score(pdir, None)
    score = (_load_json(score_path, {}) or {}) if score_path else {}
    with ENGINE_LOCK:
        import notes_plan
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            plan = _load_json(np_path, None)
            exists = plan is not None
            if plan is None:
                plan = {
                    'title': score.get('title') or os.path.basename(pdir),
                    'bpm': score.get('bpm') or 110,
                    'ts': score.get('ts') or [4, 4],
                    'key': score.get('key') or 'C',
                    'mode': score.get('mode') or 'minor',
                    'sections': [{'name': 'A', 'bars': 4, 'tension': 0.25, 'devices': [], 'chords': ['Cm', 'Ab', 'Fm', 'G']}],
                    'parts': [
                        {'name': str(t.get('name') or t.get('instrument')),
                         'instrument': t.get('instrument') or 'acoustic_grand_piano',
                         'role': t.get('role') or 'melody',
                         'phrases': {}}
                        for t in (score.get('tracks') or []) if isinstance(t, dict)
                    ],
                }
            probs = [dict(level=lvl, text=msg) for lvl, msg in notes_plan.problems(plan, base=score or None)]
            np_data = notes_plan.data() or {}
            return dict(
                exists=exists,
                file=_show(np_path, pdir),
                plan=plan,
                problems=probs,
                devices=sorted((np_data.get('tension_devices') or {}).keys()),
                score_file=_show(score_path, pdir),
            )
        finally:
            presets.reset_projects()


def notes_plan_action(pid, body):
    pdir = project_dir(pid)
    action = str(body.get('action') or 'check')
    plan = body.get('plan')
    if not isinstance(plan, dict):
        raise ValueError('plan must be a JSON object')
    np_path = _np_path(pdir)
    score_path, _ = pick_score(pdir, body.get('score'))
    score = (_load_json(score_path, {}) or {}) if score_path else {}

    with ENGINE_LOCK:
        import notes_plan
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            probs = [dict(level=lvl, text=msg) for lvl, msg in notes_plan.problems(plan, base=score or None)]
            fails = [p for p in probs if p['level'] == 'FAIL']
            if action == 'check':
                return dict(ok=not fails, problems=probs)

            bdir = backup(pdir, [np_path] + ([score_path] if action == 'build' and score_path else []))
            _write_json(np_path, plan)
            written = [_show(np_path, pdir)]

            if action == 'build':
                if fails:
                    return dict(ok=False, problems=probs, written=written, backup=bdir,
                                error='; '.join(p['text'] for p in fails))
                built = notes_plan.build(plan, base=score or None)
                out_score = score_path or os.path.join(pdir, 'scores', f'{os.path.basename(pdir)}.json')
                _write_json(out_score, built)
                written.append(_show(out_score, pdir))
                return dict(ok=True, problems=probs, written=written, backup=bdir,
                            tracks=len(built.get('tracks') or []), score_file=os.path.basename(out_score))

            return dict(ok=not fails, problems=probs, written=written, backup=bdir)
        finally:
            presets.reset_projects()


def pattern(pid, body):
    """Make one pattern clip's notes (scripts/patterns.py) for the page.

    body: {track, pattern, old?, current?, chords?, key?, mode?, ts?}. The key, time signature and chord lane are the
    page's (it may hold unsaved edits), else the score's. With `old` and `current` (the part's notes of that pattern as
    the page holds them now), the hand edits made against `old` are kept as the pattern's overrides. Answers
    {notes: [{t, d, p, v 0..127, kw}], pattern} and changes no file: the page applies the notes as an undoable edit and
    saves the pattern with the score."""
    pdir = project_dir(pid)
    import patterns as P
    score_path, _ = pick_score(pdir, body.get('score'))
    score = (_load_json(score_path, {}) or {}) if score_path else {}
    head = dict(key=body.get('key') or score.get('key'), mode=body.get('mode') or score.get('mode'),
                ts=body.get('ts') or score.get('ts'), chords=body['chords'] if 'chords' in body else score.get('chords'))
    bad = P.problems(head, [])
    if bad:
        raise ValueError('; '.join(bad))
    pat = body.get('pattern')
    if not isinstance(pat, dict):
        raise ValueError('pattern: an object {id, mode, place, ...}')
    cur = [dict(t=float(n['t']), d=float(n['d']), p=int(n['p']), v=float(n.get('v', 80)) / 127.0, kw=n.get('kw'))
           for n in body.get('current') or [] if isinstance(n, dict)]
    old = body.get('old') if isinstance(body.get('old'), dict) else None
    notes, kept = P.regenerate(old, pat, cur, head)
    return dict(pattern=kept, notes=[dict(t=n['t'], d=n['d'], p=n['p'], v=max(1, min(127, int(round(float(n['v']) * 127)))),
                                          kw=dict(n.get('kw') or {}, pattern=kept['id'])) for n in notes])


def chords(pid, body):
    """The chord lane read in a key, for the page to draw: each chord's notes (pitch classes) and whether it stays in
    the key, the key's own chords to pick from, and with `guess` the lane read from the score's harmony parts.

    body: {key?, mode?, chords?, guess?}; the key and lane are the page's (unsaved edits included), else the score's."""
    pdir = project_dir(pid)
    import patterns as P
    score_path, _ = pick_score(pdir, body.get('score'))
    score = (_load_json(score_path, {}) or {}) if score_path else {}
    head = dict(score, key=body.get('key') or score.get('key'), mode=body.get('mode') or score.get('mode'))
    key = P._key_of(head)
    lane = body['chords'] if 'chords' in body else (score.get('chords') or [])
    resolved = []
    for c in lane if isinstance(lane, list) else []:
        try:
            ch = P.chord_info(c['chord'], key)
            resolved.append(dict(t=float(c['t']), chord=str(c['chord']), root_pc=ch['root_pc'], pcs=sorted(ch['pcs']),
                                 in_key=ch['pcs'] <= key.pcs()))
        except (TypeError, KeyError, ValueError) as exc:
            resolved.append(dict(t=float(c.get('t', 0)) if isinstance(c, dict) else 0.0, chord=str(c.get('chord') if isinstance(c, dict) else c),
                                 error=str(exc)))
    out = dict(resolved=resolved, triads=P.diatonic(key), sevenths=P.diatonic(key, True), key=key.tonic_name, mode=key.mode,
               scale=sorted(key.pcs()))
    if body.get('guess'):
        out['guess'] = P.guess(head)
    return out


def freeze(pid, body):
    """Keep a part's current stem as its frozen sound (scripts/freeze.py).

    body: {track}. Copies stems/<track>.wav to stems/frozen/<track>.wav and answers {file, start_s, seconds}; the score
    is not written here: the page puts the entry in `frozen` as an undoable edit and saves it with the score, so undo
    and unfreeze are ordinary edits. A part with no rendered stem cannot be frozen yet."""
    import re
    import shutil
    pdir = project_dir(pid)
    name = str(body.get('track') or '')
    if not re.match(r'^[A-Za-z0-9_][A-Za-z0-9_.\-]{0,79}$', name):
        raise ValueError('track: the name of a part')
    src = os.path.join(pdir, 'stems', f'{name}.wav')
    if not os.path.isfile(src):
        raise ValueError(f'{name} has no rendered stem yet: render the mix once, then freeze it')
    meta = (_load_json(os.path.join(pdir, 'stems', 'stems.json'), {}) or {}).get(name) or {}
    dst_dir = os.path.join(pdir, 'stems', 'frozen')
    os.makedirs(dst_dir, exist_ok=True)
    with ENGINE_LOCK:
        tmp = os.path.join(dst_dir, f'.{name}.wav.tmp')
        shutil.copyfile(src, tmp)
        os.replace(tmp, os.path.join(dst_dir, f'{name}.wav'))
    return dict(file=f'stems/frozen/{name}.wav', start_s=round(float(meta.get('start_s', 0.0)), 4),
                seconds=meta.get('length_s'))

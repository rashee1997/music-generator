"""gatepanel.py - Quality Gate, RCA, SFZ library status, and Hollywood Seating helpers for mixer-ui."""
import os

from common import ENGINE_LOCK, ROOT, _load_json, _show, _write_json, backup
from projects import pick_score, project_dir


def gate_report(pid):
    pdir = project_dir(pid)
    ci_path = os.path.join(pdir, 'reports', 'ci_report.json')
    ci = _load_json(ci_path, None)
    rows = []
    summary = {}
    rca_items = []
    if isinstance(ci, dict):
        summary = dict(ci.get('summary') or {})
        for r in ci.get('rows') or []:
            if not isinstance(r, dict):
                continue
            st = str(r.get('status') or '').upper()
            if st in ('FAIL', 'WARN'):
                rows.append(dict(
                    id=r.get('id') or r.get('row') or '',
                    tier=r.get('tier'),
                    status=st,
                    value=r.get('value'),
                    limit=r.get('limit'),
                    detail=r.get('detail') or r.get('message') or '',
                ))
    with ENGINE_LOCK:
        try:
            import rca
            if ci and hasattr(rca, 'diagnose_report'):
                rca_items = rca.diagnose_report(ci) or []
        except Exception:
            pass
        sfz_installed = []
        try:
            import sfz_libs
            reg = sfz_libs.registry()
            root = sfz_libs.libs_root(pdir)
            for name, e in sorted(reg.items()):
                if e.get('type') == 'library' and e.get('entry'):
                    p = sfz_libs.entry_dir(root, name, e)
                    if p and os.path.isdir(p):
                        sfz_installed.append(name)
        except Exception:
            pass
    return dict(
        has_report=ci is not None,
        summary=summary,
        issues=rows[:100],
        rca=rca_items[:30],
        sfz_installed=sfz_installed,
    )


def hollywood_seating(pid):
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        import mix_schema
        seats = (mix_schema.DEFAULTS.get('hollywood_seating') or {}).get('seats') or {}
        score_path, _ = pick_score(pdir, None)
        score = (_load_json(score_path, {}) or {}) if score_path else {}
        assigned = {}
        for tr in score.get('tracks') or []:
            if not isinstance(tr, dict):
                continue
            tname = str(tr.get('name') or tr.get('instrument'))
            inst = str(tr.get('instrument') or tname).lower()
            for key, seat in seats.items():
                if key in inst or key in tname.lower():
                    assigned[tname] = dict(seat)
                    break
        return dict(seats=assigned, count=len(assigned))


def soundbanks(pid):
    pdir = project_dir(pid)
    with ENGINE_LOCK:
        import presets
        import sfz_libs
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            reg = sfz_libs.registry()
            root = sfz_libs.libs_root(pdir)
            libs = []
            for name, e in sorted(reg.items()):
                if e.get('type') != 'library':
                    continue
                ent = sfz_libs.entry_dir(root, name, e) if e.get('entry') else None
                insts = sorted((e.get('instruments') or {}).keys())
                libs.append(dict(
                    name=name,
                    installed=bool(ent and os.path.isdir(ent)),
                    licence=e.get('licence') or '',
                    instruments=insts,
                    summary=(e.get('summary') or e.get('character') or '')[:120],
                ))
            hybrids = []
            for hname, hdoc in sorted((presets.load('hybrids') or {}).items()):
                if isinstance(hdoc, dict):
                    hybrids.append(dict(
                        name=hname,
                        character=(hdoc.get('character') or '')[:120],
                        layers=[f"{ly.get('source')}:{ly.get('instrument') or ly.get('library')}" for ly in (hdoc.get('layers') or []) if isinstance(ly, dict)],
                    ))
            score_path, _ = pick_score(pdir, None)
            score = (_load_json(score_path, {}) or {}) if score_path else {}
            tracks = [dict(name=str(t.get('name') or t.get('instrument')), instrument=str(t.get('instrument') or ''), role=t.get('role') or '')
                      for t in (score.get('tracks') or []) if isinstance(t, dict)]
            return dict(sfzlibs=libs, hybrids=hybrids, tracks=tracks)
        finally:
            presets.reset_projects()


def assign_instrument(pid, body):
    pdir = project_dir(pid)
    tname = str(body.get('track') or '').strip()
    inst = str(body.get('instrument') or '').strip()
    if not tname or not inst:
        raise ValueError('track and instrument are required')
    score_path, _ = pick_score(pdir, body.get('score'))
    if not score_path:
        raise ValueError('project has no score')
    score = _load_json(score_path, {}) or {}
    tr = next((t for t in (score.get('tracks') or []) if isinstance(t, dict) and str(t.get('name') or t.get('instrument')) == tname), None)
    if tr is None:
        raise KeyError(f'track {tname!r} not found')
    bdir = backup(pdir, [score_path])
    tr['instrument'] = inst
    if isinstance(body.get('sfz'), dict):
        tr['sfz'] = body['sfz']
    else:
        tr.pop('sfz', None)
    _write_json(score_path, score)
    return dict(ok=True, track=tname, instrument=inst, file=_show(score_path, pdir), backup=bdir)

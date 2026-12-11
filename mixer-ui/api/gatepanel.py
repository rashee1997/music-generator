"""gatepanel.py - Quality Gate, RCA, SFZ library status, and Hollywood Seating helpers for mixer-ui."""
import os

from common import ENGINE_LOCK, ROOT, _load_json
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

"""layouts.py - the loudspeaker layouts a piece can be played on, as the engine's discrete renderer reads them.

Every layout is a `layouts` preset (references/data/presets/layouts/, plus <project>/presets/layouts/): speaker
positions, the low-frequency block, the stereo fold-down coefficients, the reverb return's front/surround/height
levels, the decorrelation and the layout's own gate thresholds. The roles that feed the low-frequency channel belong to
the deliverable (`outputs` preset `lfe.roles`), so each layout is paired with the output that names it, exactly as
spatial_engine.render.LayoutBus merges them (config.lfe_cfg(layout, target)).
"""
import os

from common import ENGINE_LOCK, _show
from projects import project_dir


def _short(lay):
    """'5.1.4' style label from the speakers: floor . LFE . height."""
    sps = lay.get('speakers') or []
    lfe = sum(1 for s in sps if s.get('lfe'))
    height = sum(1 for s in sps if not s.get('lfe') and float(s.get('elevation', 0) or 0) > 0)
    below = sum(1 for s in sps if not s.get('lfe') and float(s.get('elevation', 0) or 0) < 0)
    floor = len(sps) - lfe - height - below
    if floor == 0 and lfe == 0:
        return f'{len(sps)}-point sphere'
    if lfe == 0 and height == 0 and below == 0:
        return {1: 'Mono', 2: 'Stereo'}.get(floor, f'{floor} ch')
    return f'{floor}.{lfe}' + (f'.{height}' if height else '') + (f'.{below}b' if below else '')


def list_layouts(pid=None):
    with ENGINE_LOCK:
        import presets
        from spatial_engine import config
        pdir = project_dir(pid) if pid else None
        presets.reset_projects()
        if pdir:
            presets.add_project(pdir)
        try:
            lays = config.layouts()
            outputs = presets.load('outputs')
            target_of = {}
            for oname, out in sorted(outputs.items()):
                if isinstance(out, dict) and out.get('layout') and (out.get('lfe') or {}).get('roles'):
                    target_of.setdefault(out['layout'], oname)
            res = []
            for name, lay in sorted(lays.items()):
                if not isinstance(lay, dict):
                    continue
                tgt = target_of.get(name)
                try:
                    lfe = config.lfe_cfg(name, tgt)
                except Exception:
                    lfe = dict(lay.get('lfe') or {})
                try:
                    problems = config.problems(name)
                except Exception as exc:
                    problems = [str(exc)]
                src = lay.get('_source')
                res.append(dict(
                    name=name, label=_short(lay), character=lay.get('character'), channels=lay.get('channels'),
                    speakers=[dict(name=s.get('name'), azimuth=float(s.get('azimuth', 0)), elevation=float(s.get('elevation', 0)),
                                   lfe=bool(s.get('lfe')), loudness_weight_db=s.get('loudness_weight_db'))
                              for s in lay.get('speakers') or []],
                    lfe=lfe, target=tgt, downmix=lay.get('downmix') or {}, reverb=lay.get('reverb') or {},
                    decorrelation=lay.get('decorrelation') or {}, gate=lay.get('gate') or {},
                    fold_chain=lay.get('fold_chain'), decode_only=bool(lay.get('decode_only')),
                    sources=lay.get('sources') or [], problems=problems,
                    path=_show(src, pdir) if src and pdir else (os.path.relpath(src) if src else None),
                    owned=bool(src and pdir and os.path.abspath(src).startswith(os.path.abspath(pdir) + os.sep))))
            order = {'Mono': 0, 'Stereo': 1}
            res.sort(key=lambda x: (order.get(x['label'], 2), x['channels'] or 0, x['name']))
            from spatial_hrtf import room
            # c: the engine's speed of sound (phys_core.medium), for the delay of each speaker as installed
            return dict(layouts=res, c=float(room._c()))
        finally:
            presets.reset_projects()

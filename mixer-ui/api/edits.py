"""edits.py - write the page's edits into the project's presets, after the engine's own validators pass.

Where an edit is written (sound and space stay in presets/, AGENTS.md section 1):
  gain_db, send (`reverb`), widen, spatial{azimuth, elevation, distance}
        -> the track's instrument/vocal/environment preset. A project-owned preset is edited in place; a shipped one gets
           a project override file with only those keys (presets.load deep-merges project files over shipped ones).
  eq_mix -> the mix preset's `inst_eq[<instrument>]`;  fx_mix -> the mix preset's `fx[<instrument>]`;
  master_fx -> the mix preset's `mastering.fx`.
Every chain is checked with fx_engine.problems and the whole mix preset with mix_schema.validate before a byte is
written; the files a save replaces are copied to <project>/.ui_backups/<time>/ first.
"""
import copy
import os
import shutil
import time

from common import ENGINE_LOCK, _load_json, _show, _write_json
from projects import pick_score, project_dir
from session import _find_preset, _mix_preset_path


def _fx_problems(chain):
    try:
        import fx_engine
        return list(fx_engine.problems(chain))
    except Exception as exc:
        return [f'fx engine unavailable to check the chain ({exc})']


def _clean_band(b):
    keep = {'type', 'f', 'gain', 'q', 'order'}
    out = {k: v for k, v in b.items() if k in keep and v is not None}
    if out.get('type') not in ('peak', 'bell', 'notch', 'hp', 'lp', 'lowshelf', 'highshelf'):
        raise ValueError(f'EQ band type {out.get("type")!r} is not one the engine reads')
    return out


def _clean_spatial(sp):
    out = {}
    for k, lo, hi in (('azimuth', -180.0, 180.0), ('elevation', -90.0, 90.0), ('distance', 0.5, 50.0)):
        if k in sp and sp[k] is not None:
            v = float(sp[k])
            if not lo <= v <= hi:
                raise ValueError(f'spatial.{k}: {v} is outside {lo:g}..{hi:g}')
            out[k] = round(v, 2)
    return out


def save(pid, payload):
    """Plan, validate and (unless dry_run) write the page's edits. Returns {ok, dry_run, changes, problems, written}."""
    pdir = project_dir(pid)
    dry = bool(payload.get('dry_run'))
    problems, changes = [], []
    files = {}                 # path -> new json

    def doc(path, default):
        if path not in files:
            files[path] = copy.deepcopy(_load_json(path, None)) if os.path.exists(path) else copy.deepcopy(default)
        return files[path]

    with ENGINE_LOCK:
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        score_path, _lst = pick_score(pdir, payload.get('score'))
        score = _load_json(score_path, {}) if score_path else {}
        score = score or {}
        by_name = {str(t.get('name') or t.get('instrument')): t for t in score.get('tracks') or [] if isinstance(t, dict)}
        mix_path = _mix_preset_path(pdir, score)
        for tname, ed in (payload.get('tracks') or {}).items():
            tr = by_name.get(tname)
            if tr is None:
                problems.append(f'{tname}: not a track of the score')
                continue
            inst = str(tr.get('instrument') or tname)
            inst_key = inst.lower().replace(' ', '_')
            preset_keys = {}
            try:
                if 'gain_db' in ed:
                    v = float(ed['gain_db'])
                    if not -60.0 <= v <= 24.0:
                        raise ValueError(f'gain_db {v} is outside -60..24')
                    preset_keys['gain_db'] = round(v, 2)
                if 'send' in ed:
                    v = float(ed['send'])
                    if not 0.0 <= v <= 1.0:
                        raise ValueError(f'send {v} is outside 0..1')
                    preset_keys['reverb'] = round(v, 3)
                if 'widen' in ed:
                    v = float(ed['widen'])
                    if not 0.0 <= v <= 1.0:
                        raise ValueError(f'widen {v} is outside 0..1')
                    preset_keys['widen'] = round(v, 3)
                if 'spatial' in ed:
                    preset_keys['spatial'] = _clean_spatial(ed['spatial'] or {})
            except (TypeError, ValueError) as exc:
                problems.append(f'{tname}: {exc}')
                continue
            if preset_keys:
                kind, preset = _find_preset(inst)
                if not preset or kind not in ('instruments', 'vocals', 'environments'):
                    problems.append(f'{tname}: no instrument/vocal/environment preset for {inst!r}; level and placement '
                                    'need one (presets.py scaffold)')
                else:
                    src = preset.get('_source')
                    owned = bool(src) and os.path.abspath(src).startswith(os.path.abspath(pdir) + os.sep)
                    pname = preset.get('name') or os.path.splitext(os.path.basename(src or inst_key))[0]
                    path = src if owned else os.path.join(pdir, 'presets', kind, f'{pname}.json')
                    d = doc(path, {'name': pname, 'note': 'project override written by the browser mixer over the shipped '
                                                          'preset of the same name (presets.load deep-merges it)'})
                    for k, v in preset_keys.items():
                        if k == 'spatial':
                            sp = dict(d.get('spatial') or {})
                            sp.update(v)
                            v = sp
                        if d.get(k) != v:
                            changes.append(dict(file=_show(path, pdir), key=k, track=tname, old=d.get(k), new=v))
                            d[k] = v
            if 'eq_mix' in ed or 'fx_mix' in ed:
                if not mix_path:
                    problems.append(f'{tname}: the project has no mix preset of its own to hold EQ/fx (score.mix_preset)')
                    continue
                m = doc(mix_path, {})
                if 'eq_mix' in ed:
                    try:
                        bands = [_clean_band(b) for b in (ed['eq_mix'] or [])]
                    except (TypeError, ValueError, AttributeError) as exc:
                        problems.append(f'{tname}.eq: {exc}')
                        bands = None
                    if bands is not None:
                        table = dict(m.get('inst_eq') or {})
                        old = table.get(inst_key)
                        if bands:
                            table[inst_key] = bands
                        else:
                            table.pop(inst_key, None)
                        if old != table.get(inst_key):
                            changes.append(dict(file=_show(mix_path, pdir), key=f'inst_eq.{inst_key}', track=tname,
                                                old=old, new=table.get(inst_key)))
                            m['inst_eq'] = table
                if 'fx_mix' in ed:
                    chain = ed['fx_mix'] or []
                    pr = _fx_problems(chain) if chain else []
                    if pr:
                        problems += [f'{tname}.fx: {p}' for p in pr]
                    else:
                        table = dict(m.get('fx') or {})
                        old = table.get(inst_key)
                        if chain:
                            table[inst_key] = chain
                        else:
                            table.pop(inst_key, None)
                        if old != table.get(inst_key):
                            changes.append(dict(file=_show(mix_path, pdir), key=f'fx.{inst_key}', track=tname,
                                                old=old, new=table.get(inst_key)))
                            m['fx'] = table
        if 'master_fx' in payload:
            chain = payload['master_fx'] or []
            pr = _fx_problems(chain) if chain else []
            if pr:
                problems += [f'mastering.fx: {p}' for p in pr]
            elif not mix_path:
                problems.append('mastering.fx: the project has no mix preset of its own')
            else:
                m = doc(mix_path, {})
                ms = dict(m.get('mastering') or {})
                if ms.get('fx') != chain:
                    changes.append(dict(file=_show(mix_path, pdir), key='mastering.fx', track=None,
                                        old=ms.get('fx'), new=chain))
                    ms['fx'] = chain
                    m['mastering'] = ms
        if mix_path and mix_path in files:
            try:
                import mix_schema
                before = set(mix_schema.validate(_load_json(mix_path, {}) or {}))
                problems += [f'mix preset: {p}' for p in mix_schema.validate(files[mix_path]) if p not in before]
            except Exception as exc:
                problems.append(f'mix preset could not be validated ({exc})')
        presets.reset_projects()
    written = []
    if not dry and not problems and changes:
        stamp = time.strftime('%Y%m%d-%H%M%S')
        bdir = os.path.join(pdir, '.ui_backups', stamp)
        for path, data in files.items():
            if not any(c['file'] == _show(path, pdir) for c in changes):
                continue
            if os.path.exists(path):
                dst = os.path.join(bdir, os.path.relpath(path, pdir))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(path, dst)
            _write_json(path, data)
            written.append(_show(path, pdir))
    return dict(ok=not problems, dry_run=dry, changes=changes, problems=problems, written=written)


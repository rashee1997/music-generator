"""edits.py - write the page's edits into the project's presets, after the engine's own validators pass.

Where an edit is written (sound and space stay in presets/, AGENTS.md section 1):
  gain_db, send (`reverb`), widen, spatial{azimuth, elevation, distance}
        -> the track's instrument/vocal/environment preset. A project-owned preset is edited in place; a shipped one gets
           a project override file with only those keys (presets.load deep-merges project files over shipped ones).
  eq_mix -> the mix preset's `inst_eq[<instrument>]`;  fx_mix -> the mix preset's `fx[<instrument>]`;
  master_fx -> the mix preset's `mastering.fx`.
  keys{<i>: {azimuth, elevation, distance}} -> the track preset's `spatial.trajectory.keyframes[i]` (a hybrid preset
        too: it holds `spatial`, never a level); checked by spatial_engine.trajectory.path before it is written.
  scenes{<i>|"base": {transition_s, level_db, hf_decay, width_m, depth_m, height_m}} -> the space preset's
        `scenes[i]` (`transition_s`, `space_overrides.late`, `space_overrides.geometry`) or, for "base", its
        `reflections.late` / `reflections.geometry`; checked by spatial_hrtf.room.late_cfg on every resulting room.
Every chain is checked with fx_engine.problems and the whole mix preset with mix_schema.validate before a byte is
written; the files a save replaces are copied to <project>/.ui_backups/<time>/ first, and they are written all or none
(common.write_all). The whole save runs under the project's write lock (common.project_lock).

Stale pages: the session carries `version` (common.project_version); a save that sends it as `base_version` is refused
with `conflict` when a score or preset changed since (another tab, a designer, a MIDI import), unless it sends `force`.
"""
import copy
import os

from common import ENGINE_LOCK, _load_json, _show, load_json_strict, project_lock, project_version, write_all
from projects import pick_score, project_dir
from session import _find_preset, _humanize_options, _mix_preset_path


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
    if 'object' in sp:
        out['object'] = _clean_object(sp['object'])
    return out


def _clean_object(block):
    """The page's `spatial.object` block (spatial_engine/objects.py), checked by the engine's own rules. An empty block
    (or null) clears it: None here, and the save drops the key."""
    from spatial_engine import objects
    if not block:
        return None
    bad = objects.problems(block)
    if bad:
        raise ValueError('; '.join(bad))
    return {k: int(v) if objects.KEYS[k][2] else round(float(v), 3) for k, v in block.items()}


def _diff(file, key, track, old, new):
    """One change row per setting that differs: spatial.azimuth, spatial.trajectory.keyframes[2], ..."""
    if isinstance(old, dict) and isinstance(new, dict):
        rows = []
        for k in list(old) + [k for k in new if k not in old]:
            if old.get(k) != new.get(k):
                rows += _diff(file, f'{key}.{k}', track, old.get(k), new.get(k))
        return rows
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return [r for i, (a, b) in enumerate(zip(old, new)) if a != b for r in _diff(file, f'{key}[{i}]', track, a, b)] \
            or []
    return [dict(file=file, key=key, track=track, old=old, new=new)]


def _keyed_trajectory(traj, keys):
    """A copy of `traj` with the page's keyframe edits applied (the caller runs trajectory.path on it)."""
    out = copy.deepcopy(traj or {})
    frames = out.get('keyframes')
    if not frames:
        raise ValueError('this part has no trajectory keyframes to edit')
    for idx, vals in (keys or {}).items():
        i = int(idx)
        if not 0 <= i < len(frames):
            raise ValueError(f'keyframe {i + 1} does not exist (the path has {len(frames)})')
        frames[i] = dict(frames[i], **_clean_spatial(vals or {}))
    return out


SCENE_RANGES = {'transition_s': (0.01, 30.0), 'level_db': (-60.0, 0.0), 'hf_decay': (0.05, 1.5),
                'width_m': (0.5, 2000.0), 'depth_m': (0.5, 2000.0), 'height_m': (0.5, 500.0)}


def _apply_scene(space, key, vals):
    """Write one scene's (or the base room's) edits into a space preset dict, in place. Returns [(key, old, new)]."""
    vals = vals or {}
    for k, v in vals.items():
        if k not in SCENE_RANGES:
            raise ValueError(f'{k} is not a scene setting the page edits ({", ".join(SCENE_RANGES)})')
        lo, hi = SCENE_RANGES[k]
        if not lo <= float(v) <= hi:
            raise ValueError(f'{k} {v} is outside {lo:g}..{hi:g}')
    done = []
    if key == 'base':
        root, where = space.setdefault('reflections', {}), 'reflections'
        if 'transition_s' in vals:
            raise ValueError('the room before the first scene has no transition')
    else:
        scenes = space.get('scenes') or []
        i = int(key)
        if not 0 <= i < len(scenes):
            raise ValueError(f'scene {i + 1} does not exist (the space has {len(scenes)})')
        sc = scenes[i]
        if 'transition_s' in vals:
            old = sc.get('transition_s')
            sc.pop('transition_bars', None)
            sc['transition_s'] = round(float(vals['transition_s']), 3)
            done.append((f'scenes[{i}].transition_s', old, sc['transition_s']))
        root, where = sc.setdefault('space_overrides', {}), f'scenes[{i}].space_overrides'
    for k, block in (('level_db', 'late'), ('hf_decay', 'late'), ('width_m', 'geometry'), ('depth_m', 'geometry'),
                     ('height_m', 'geometry')):
        if k in vals:
            b = root.setdefault(block, {})
            old, new = b.get(k), round(float(vals[k]), 3)
            if old != new:
                b[k] = new
                done.append((f'{where}.{block}.{k}', old, new))
    return done


# what the Master panel's engine settings may write (web/js/wiring/engine.js GROUPS); `distance_law` lands in `spatial`.
MIX_SECTIONS = {'gain_staging', 'stereo_stage', 'space', 'sidechain', 'mastering', 'immersive', 'distance_law',
                'recorded_wet', 'diagnostics'}
MIX_SUBDICTS = {'return', 'send_by_role', 'ref_by_role'}      # the only keys whose value is a table of settings
MIX_FORBIDDEN = {'fx', 'tones', 'profiles'}                    # chains and tables edited elsewhere, with their own checks


def _scalar(v):
    return v is None or isinstance(v, (bool, int, float, str))


def _clean_mix_settings(ms):
    """The page's engine settings, refused unless they are what the Master panel edits: a known section, a plain value,
    or one of MIX_SUBDICTS holding plain values. mix_schema.validate then checks ranges and enums."""
    if not isinstance(ms, dict):
        raise ValueError('mix_settings must be an object')
    for sec, vals in ms.items():
        if sec not in MIX_SECTIONS:
            raise ValueError(f'mix_settings.{sec}: not a section the page edits ({", ".join(sorted(MIX_SECTIONS))})')
        if not isinstance(vals, dict):
            raise ValueError(f'mix_settings.{sec} must be an object')
        for k, v in vals.items():
            if k in MIX_FORBIDDEN:
                raise ValueError(f'mix_settings.{sec}.{k}: edited with its own panel and checks, not here')
            if isinstance(v, dict):
                if k not in MIX_SUBDICTS:
                    raise ValueError(f'mix_settings.{sec}.{k}: a table is only accepted for {", ".join(sorted(MIX_SUBDICTS))}')
                bad = [sk for sk, sv in v.items() if not _scalar(sv)]
                if bad:
                    raise ValueError(f'mix_settings.{sec}.{k}: {", ".join(bad)} must be plain values')
            elif not _scalar(v):
                raise ValueError(f'mix_settings.{sec}.{k} must be a plain value')
    return ms


ENSEMBLE_RANGES = {'players': (2, 24), 'spread_cents': (0.0, 40.0), 'spread_ms': (0.0, 50.0), 'vel_spread': (0.0, 30.0)}


def _clean_humanize(hk, val, options):
    """One humanize_cfg value, checked: names from the engine's lists, swing 0.5..0.75, an ensemble of known numbers."""
    if val in (None, '', False) and hk != 'coupling':
        return None
    if hk == 'humanize':
        if not isinstance(val, str) or (options.get('presets') and val not in options['presets']):
            raise ValueError(f'humanize {val!r} is not one of {", ".join(options.get("presets") or [])}')
        return val
    if hk == 'pocket':
        if not isinstance(val, str) or (options.get('pockets') and val not in options['pockets']):
            raise ValueError(f'pocket {val!r} is not one of {", ".join(options.get("pockets") or [])}')
        return val
    if hk == 'swing':
        v = float(val)
        if not 0.5 <= v <= 0.75:
            raise ValueError(f'swing {v} is outside 0.5..0.75')
        return round(v, 3)
    if hk == 'coupling':
        if not isinstance(val, bool):
            raise ValueError('coupling is true or false')
        return val
    if hk == 'ensemble':
        if not isinstance(val, dict):
            raise ValueError('ensemble is an object {players, spread_cents, spread_ms, vel_spread}')
        out = {}
        for k, v in val.items():
            if k not in ENSEMBLE_RANGES:
                raise ValueError(f'ensemble.{k} is not an ensemble setting ({", ".join(ENSEMBLE_RANGES)})')
            lo, hi = ENSEMBLE_RANGES[k]
            x = float(v)
            if not lo <= x <= hi:
                raise ValueError(f'ensemble.{k} {x:g} is outside {lo:g}..{hi:g}')
            out[k] = int(round(x)) if k == 'players' else round(x, 3)
        if 'players' not in out:
            raise ValueError('ensemble.players is required (2 or more)')
        return out
    raise ValueError(f'{hk} is not a humanize setting')


def save(pid, payload):
    """The page's edits, planned and written under the project's write lock (see the module doc)."""
    with project_lock(project_dir(pid)):
        return _save(pid, payload)


def _save(pid, payload):
    """Plan, validate and (unless dry_run) write the page's edits. Returns {ok, dry_run, changes, problems, written}."""
    if not isinstance(payload, dict):
        raise ValueError('a save is a JSON object')
    pdir = project_dir(pid)
    dry = bool(payload.get('dry_run'))
    problems, changes, warnings = [], [], []
    files = {}                 # path -> new json
    owners = {}                # (file, key) -> (track, value): two parts that share one preset must agree

    version = project_version(pdir)
    base = payload.get('base_version')
    if base and base != version and not payload.get('force'):
        return dict(ok=False, conflict=True, dry_run=dry, changes=[], warnings=[], written=[], version=version,
                    problems=['the project changed on disk since this page loaded it (another tab, a designer, an import '
                              'or a render): reload to see it, or save anyway over it'])

    def doc(path, default):
        if path not in files:
            data = load_json_strict(path, None)
            files[path] = copy.deepcopy(data) if data is not None else copy.deepcopy(default)
            if not isinstance(files[path], dict):
                raise ValueError(f'{_show(path, pdir)} does not hold a JSON object')
        return files[path]

    def claim(file, key, tname, value):
        """Two parts on one instrument share its preset and its mix-preset entries: refuse different values."""
        prev = owners.get((file, key))
        if prev and prev[0] != tname and prev[1] != value:
            problems.append(f'{tname} and {prev[0]} play the same preset ({file}): they cannot have different {key}; '
                            'give one of them its own preset to set them apart')
        owners.setdefault((file, key), (tname, value))

    with ENGINE_LOCK:
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        score_path, _lst = pick_score(pdir, payload.get('score'))
        score = (load_json_strict(score_path, {}) if score_path else {}) or {}
        score_tracks = [t for t in score.get('tracks') or [] if isinstance(t, dict)]
        by_name = {str(t.get('name') or t.get('instrument')): t for t in score_tracks}
        if len(by_name) != len(score_tracks):
            seen, dup = set(), set()
            for t in score_tracks:
                n = str(t.get('name') or t.get('instrument'))
                (dup if n in seen else seen).add(n)
            problems.append(f'the score has more than one part named {", ".join(sorted(dup))}: rename them before saving '
                            'from the page (an edit could land on the wrong one)')
        sharing = {}
        for t in score_tracks:
            sharing.setdefault(str(t.get('instrument') or t.get('name')), []).append(str(t.get('name') or t.get('instrument')))
        mix_path = _mix_preset_path(pdir, score)
        for tname, ed in (payload.get('tracks') or {}).items():
            tr = by_name.get(tname)
            if tr is None:
                problems.append(f'{tname}: not a track of the score')
                continue
            if not isinstance(ed, dict):
                problems.append(f'{tname}: an edit is an object')
                continue
            inst_for_share = str(tr.get('instrument') or tname)
            others = [n for n in sharing.get(inst_for_share, []) if n != tname]
            shared_keys = [k for k in ('gain_db', 'send', 'widen', 'spatial', 'keys', 'trajectory', 'eq_mix', 'fx_mix') if k in ed]
            if others and shared_keys:
                warnings.append(f'{tname} shares {inst_for_share} with {", ".join(others)}: its '
                                f'{", ".join(shared_keys)} change{"s" if len(shared_keys) == 1 else ""} '
                                f'{"it" if len(others) == 1 else "them"} too')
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
                if ed.get('keys'):
                    _k, _p = _find_preset(inst)
                    traj = _keyed_trajectory(((_p or {}).get('spatial') or {}).get('trajectory'), ed['keys'])
                    from spatial_engine import trajectory
                    trajectory.path(traj, 0.0, 0.0, 1.5, 6400, 640, score)       # raises on a bad path
                    preset_keys.setdefault('spatial', {})['trajectory'] = traj
                if 'trajectory' in ed and isinstance(ed['trajectory'], dict) and not ed.get('keys'):
                    traj = dict(ed['trajectory'])
                    from spatial_engine import trajectory
                    trajectory.path(traj, 0.0, 0.0, 1.5, 6400, 640, score)
                    preset_keys.setdefault('spatial', {})['trajectory'] = traj
            except (TypeError, ValueError, KeyError) as exc:
                problems.append(f'{tname}: {exc}')
                continue
            if preset_keys:
                kind, preset = _find_preset(inst)
                level = [k for k in ('gain_db', 'reverb', 'widen') if k in preset_keys]
                if kind == 'hybrids' and level and preset and ed.get('level_to_layers'):
                    # the save dialog's fix: a hybrid has no level of its own, so the change moves every layer by the
                    # same dB (their balance stays); reverb and width have no layer key, so they are left out (a warning)
                    preset_keys.pop('gain_db', None)
                    try:
                        dv = float(ed['level_to_layers'])                    # the dB the page moved the part by
                    except (TypeError, ValueError):
                        dv = 0.0
                    gone = [k for k in ('reverb', 'widen') if preset_keys.pop(k, None) is not None]
                    if gone:
                        warnings.append(f'{tname}: {", ".join(gone)} left out (a hybrid layer has no such key)')
                    if dv:
                        import hybrid
                        lo, hi = hybrid.RANGES['gain_db']                   # each layer, clamped to its range
                        preset_keys['layers'] = [dict(l, gain_db=round(min(hi, max(lo, float(l.get('gain_db', 0.0)) + dv)), 2))
                                                 for l in preset.get('layers') or []]
                    level = []
                if not preset or kind not in ('instruments', 'vocals', 'environments', 'hybrids'):
                    problems.append(f'{tname}: no instrument/vocal/environment/hybrid preset for {inst!r}; level and '
                                    'placement need one (presets.py scaffold)')
                elif kind == 'hybrids' and level:
                    problems.append(f'{tname}: a hybrid preset holds placement, never a level ({", ".join(level)}): '
                                    'hybrid.TOP_KEYS; set those on the score track or a layer')
                else:
                    src = preset.get('_source')
                    owned = bool(src) and os.path.abspath(src).startswith(os.path.abspath(pdir) + os.sep)
                    pname = preset.get('name') or os.path.splitext(os.path.basename(src or inst_key))[0]
                    path = src if owned else os.path.join(pdir, 'presets', kind, f'{pname}.json')
                    d = doc(path, {'name': pname, ('notes' if kind == 'hybrids' else 'note'):
                                   'project override written by the browser mixer over the shipped preset of the same '
                                   'name (presets.load deep-merges it)'})
                    for k, v in preset_keys.items():
                        if k == 'spatial':
                            sp = dict(d.get('spatial') or {})
                            sp.update(v)
                            v = {sk: sv for sk, sv in sp.items() if sv is not None}   # a cleared object block goes
                        claim(_show(path, pdir), k, tname, v)
                        if d.get(k) != v:
                            changes += _diff(_show(path, pdir), k, tname, d.get(k), v)
                            d[k] = v
                    if kind == 'hybrids':
                        import hybrid
                        merged = presets._deep_merge(dict(preset), d) if not owned else d
                        new_pr = [p for p in hybrid.problems(merged) if p not in hybrid.problems(preset)]
                        problems += [f'{tname}: hybrid preset: {p}' for p in new_pr]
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
                        claim(_show(mix_path, pdir), f'inst_eq.{inst_key}', tname, bands)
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
                        claim(_show(mix_path, pdir), f'fx.{inst_key}', tname, chain)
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
        if payload.get('scenes'):
            sname = score.get('space')
            sp = presets.find_space(sname) if sname else None
            if not sp:
                problems.append(f'scenes: the score names no space preset ({sname!r})')
            else:
                src = sp.get('_source')
                owned = bool(src) and os.path.abspath(src).startswith(os.path.abspath(pdir) + os.sep)
                path = src if owned else os.path.join(pdir, 'presets', 'spaces', f'{sname}.json')
                d = doc(path, {'name': sname})
                if not owned:                              # a list is not deep-merged: the override holds all scenes
                    d.setdefault('scenes', copy.deepcopy(sp.get('scenes') or []))
                try:
                    for key, vals in payload['scenes'].items():
                        for k, old_v, new_v in _apply_scene(d, key, vals):
                            changes.append(dict(file=_show(path, pdir), key=k, track=None, old=old_v, new=new_v))
                    from spatial_engine import hoa
                    from spatial_hrtf import room as hroom
                    full = presets._deep_merge(dict(sp), d) if not owned else d
                    cfg = full.get('reflections') or {}
                    hroom.late_cfg(cfg)
                    for i, sc in enumerate(full.get('scenes') or []):
                        cfg = hoa._merge(cfg, sc.get('space_overrides'))
                        hroom.late_cfg(cfg)
                        hoa.scene_fade_samples(sc, 1.0, 44100)
                except (TypeError, ValueError, KeyError) as exc:
                    problems.append(f'scenes: {exc}')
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
        if 'mix_settings' in payload:
            try:
                _clean_mix_settings(payload['mix_settings'])
                ms_ok = True
            except (TypeError, ValueError) as exc:
                problems.append(f'mix_settings: {exc}')
                ms_ok = False
            if ms_ok and not mix_path:
                problems.append('mix_settings: the project has no mix preset of its own')
            elif ms_ok:
                m = doc(mix_path, {})
                for sec, vals in payload['mix_settings'].items():
                    if not isinstance(vals, dict):
                        continue
                    target_sec = 'spatial' if sec == 'distance_law' else sec
                    cur_sec = dict(m.get(target_sec) or {})
                    for k, v in vals.items():
                        if isinstance(v, dict) and isinstance(cur_sec.get(k), dict):
                            merged = dict(cur_sec[k], **v)
                            if cur_sec.get(k) != merged:
                                changes.append(dict(file=_show(mix_path, pdir), key=f'{target_sec}.{k}', track=None,
                                                    old=cur_sec.get(k), new=merged))
                                cur_sec[k] = merged
                        elif cur_sec.get(k) != v:
                            changes.append(dict(file=_show(mix_path, pdir), key=f'{target_sec}.{k}', track=None,
                                                old=cur_sec.get(k), new=v))
                            cur_sec[k] = v
                    m[target_sec] = cur_sec
        # the score itself: a part's notes (in beats, as a score holds them), the tempo, the key (with or without moving
        # the pitched notes), and a recorded part taken out again. A change here is composition: it is heard after a render.
        has_hum_edits = any(('humanize_cfg' in (ed or {}) or 'library_profile' in (ed or {}) or 'input_dryness' in (ed or {})
                             or any(k in (ed or {}) for k in _EDITING_KEYS))
                            for ed in (payload.get('tracks') or {}).values())
        if score_path and (payload.get('notes') or payload.get('score_meta') or payload.get('remove_tracks') or has_hum_edits):
            sd = doc(score_path, {})
            sshow = _show(score_path, pdir)
            tby = {str(t.get('name') or t.get('instrument')): t for t in sd.get('tracks') or [] if isinstance(t, dict)}
            for tname, notes in (payload.get('notes') or {}).items():
                tr = tby.get(tname)
                if tr is None:
                    problems.append(f'{tname}: not a track of the score')
                    continue
                old = list(tr.get('notes') or [])
                gain_scale = bool(old) and all(float(n.get('v', 80)) <= 1.0 for n in old if isinstance(n, dict))
                if not old:
                    gain_scale = str(tr.get('instrument', '')).startswith(('audio:', 'voice:', 'sfx:'))
                new = []
                try:
                    for n in notes:
                        t_b, d_b, p, v = float(n[0]), float(n[1]), int(n[2]), float(n[3])
                        idx = n[4] if len(n) > 4 else None
                        if not (t_b >= 0 and 0 < d_b <= 4096 and 0 <= p <= 127 and 1 <= v <= 127):
                            raise ValueError(f'note {n[:4]} out of range (t >= 0, 0 < d, pitch 0..127, velocity 1..127)')
                        base = dict(old[idx]) if isinstance(idx, int) and 0 <= idx < len(old) and isinstance(old[idx], dict) else {}
                        base.update(t=round(t_b, 4), d=round(d_b, 4), p=p, v=round(v / 127.0, 4) if gain_scale else int(round(v)))
                        if len(n) > 5 and n[5] is not None:
                            off = float(n[5])
                            if off < 0:
                                raise ValueError('a clip offset is >= 0 s')
                            kw = dict(base.get('kw') or {})
                            if off > 0:
                                kw['offset_s'] = round(off, 4)
                            else:
                                kw.pop('offset_s', None)
                            if kw:
                                base['kw'] = kw
                            else:
                                base.pop('kw', None)
                        if len(n) > 6:
                            if n[6]:
                                base['art'] = str(n[6])
                            else:
                                base.pop('art', None)
                        if len(n) > 7 and (n[7] is None or isinstance(n[7], dict)):
                            # the page holds every one of these keys the score has (session.py sends them), so one it
                            # leaves out was removed there (a fade taken off, a clip's last layer deleted)
                            kw = dict(base.get('kw') or {})
                            sent_kw = n[7] or {}
                            for ek in ('cc11', 'bend_cents', 'gl', 'fade_in', 'fade_out', 'fade_shape', 'pattern', 'layers', 'warp'):
                                if ek not in sent_kw:
                                    kw.pop(ek, None)
                                    continue
                                if ek in n[7]:
                                    if n[7][ek] is None or (ek in ('fade_in', 'fade_out') and not float(n[7][ek])) or n[7][ek] == []:
                                        kw.pop(ek, None)
                                    elif ek == 'pattern':
                                        pid_ = str(n[7][ek])
                                        if not pid_ or len(pid_) > 40:
                                            raise ValueError(f'pattern id {pid_!r}: 1..40 characters')
                                        kw[ek] = pid_
                                    elif ek == 'layers':
                                        import clip_layers
                                        bad = clip_layers.problems(n[7][ek], f'clip at beat {t_b:g}: layers')
                                        if bad:
                                            raise ValueError('; '.join(bad))
                                        kw[ek] = clip_layers.clean(n[7][ek])
                                    elif ek == 'warp':
                                        import warp as warplib
                                        bad = warplib.problems(n[7][ek], d_b, f'clip at beat {t_b:g}: warp')
                                        if bad:
                                            raise ValueError('; '.join(bad))
                                        kw[ek] = warplib.clean(n[7][ek])
                                    elif ek == 'fade_shape':
                                        if n[7][ek] not in ('linear', 'exp', 'log', 's'):
                                            raise ValueError(f'fade_shape {n[7][ek]!r} is not linear, exp, log or s')
                                        kw[ek] = str(n[7][ek])
                                    elif ek in ('fade_in', 'fade_out'):
                                        fv = round(float(n[7][ek]), 4)
                                        if not 0 <= fv <= d_b / 2 + 1e-6:
                                            raise ValueError(f'{ek} {fv} beats: a fade is 0..half the clip ({d_b / 2:g} beats)')
                                        kw[ek] = fv
                                    else:
                                        kw[ek] = round(float(n[7][ek]), 3)
                            if kw.get('fade_shape') and not (kw.get('fade_in') or kw.get('fade_out')):
                                kw.pop('fade_shape', None)
                            if kw:
                                base['kw'] = kw
                            else:
                                base.pop('kw', None)
                        new.append(base)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'{tname}.notes: {exc}')
                    continue
                new.sort(key=lambda n: (n['t'], n['p']))
                if new != old:
                    kept = sum(1 for n in notes if len(n) > 4 and isinstance(n[4], int))
                    changes.append(dict(file=sshow, key=f'tracks[{tname}].notes', track=tname, old=f'{len(old)} notes',
                                        new=f'{len(new)} notes ({len(new) - kept} new, {max(0, len(old) - kept)} removed)'))
                    tr['notes'] = new
            meta = payload.get('score_meta') or {}
            if 'section_op' in meta:
                # a whole section deleted, copied or moved in every part (scripts/score_ops.py): on its own, so a note
                # edit's index cannot land on a note the move shifted
                try:
                    import score_ops
                    others = [k for k in meta if k != 'section_op']
                    if others or payload.get('notes') or payload.get('remove_tracks'):
                        raise ValueError('save or undo the other score edits first, then move the section')
                    new_sd = score_ops.apply(sd, meta['section_op'] or {})
                    bad = score_ops.problems(new_sd)
                    try:
                        import automation as auto
                        bad += auto.problems(new_sd)
                    except ImportError:
                        pass
                    if bad:
                        raise ValueError('; '.join(bad))
                    op = meta['section_op']
                    changes.append(dict(file=sshow, key='sections', track=None,
                                        old=', '.join(f"{x['name']} {x['start_bar']}-{x['end_bar']}" for x in score_ops.sections(sd)),
                                        new=f"{op.get('op')} {op.get('section')}: " + ', '.join(
                                            f"{x['name']} {x['start_bar']}-{x['end_bar']}" for x in score_ops.sections(new_sd))))
                    for line in score_ops.report(sd, new_sd)[2:]:
                        warnings.append(line)
                    sd.clear()
                    sd.update(new_sd)
                    tby.clear()
                    tby.update({str(t.get('name') or t.get('instrument')): t for t in sd.get('tracks') or [] if isinstance(t, dict)})
                except (TypeError, ValueError, KeyError) as exc:
                    problems.append(f'section move: {exc}')
            if 'markers' in meta:
                try:
                    import score_ops
                    rows = []
                    for m in (meta['markers'] or []):
                        name = str(m.get('name') or '').strip() or f'mark {len(rows) + 1}'
                        rows.append(dict(beat=round(float(m['beat']), 4), name=name[:80]))
                    rows.sort(key=lambda m: m['beat'])
                    bad = score_ops.problems(dict(sd, markers=rows))
                    if bad:
                        raise ValueError('; '.join(bad))
                    if rows != (sd.get('markers') or []):
                        changes.append(dict(file=sshow, key='markers', track=None, old=f"{len(sd.get('markers') or [])} marker(s)",
                                            new=f'{len(rows)} marker(s)'))
                        if rows:
                            sd['markers'] = rows
                        else:
                            sd.pop('markers', None)
                except (TypeError, ValueError, KeyError) as exc:
                    problems.append(f'markers: {exc}')
            if 'loop' in meta:
                try:
                    lp = meta['loop']
                    new_lp = None if not lp else dict(a=round(float(lp['a']), 4), b=round(float(lp['b']), 4))
                    if new_lp and not (0 <= new_lp['a'] < new_lp['b']):
                        raise ValueError(f'"a" ({new_lp["a"]:g}) must be 0 or later and before "b" ({new_lp["b"]:g})')
                    if new_lp != sd.get('loop'):
                        changes.append(dict(file=sshow, key='loop', track=None, old=sd.get('loop'), new=new_lp))
                        if new_lp:
                            sd['loop'] = new_lp
                        else:
                            sd.pop('loop', None)
                except (TypeError, ValueError, KeyError) as exc:
                    problems.append(f'loop: {exc}')
            if 'bpm' in meta:
                try:
                    b = float(meta['bpm'])
                    if not 20 <= b <= 400:
                        raise ValueError(f'bpm {b} is outside 20..400')
                    if b != sd.get('bpm'):
                        changes.append(dict(file=sshow, key='bpm', track=None, old=sd.get('bpm'), new=b))
                        sd['bpm'] = int(b) if b == int(b) else round(b, 3)
                except (TypeError, ValueError) as exc:
                    problems.append(f'bpm: {exc}')
            if 'tempo_points' in meta:
                try:
                    pts = sorted([[round(float(p[0]), 4), round(float(p[1]), 3)] for p in (meta['tempo_points'] or [])], key=lambda x: x[0])
                    for b, bpm in pts:
                        if b < 0 or not 20 <= bpm <= 400:
                            raise ValueError(f'tempo_point {[b, bpm]} out of range')
                    if pts != sd.get('tempo_points'):
                        changes.append(dict(file=sshow, key='tempo_points', track=None, old=sd.get('tempo_points'), new=pts))
                        if pts:
                            sd['tempo_points'] = pts
                        else:
                            sd.pop('tempo_points', None)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'tempo_points: {exc}')
            if 'meter_plan' in meta:
                try:
                    import meter as meterlib
                    rows = []
                    for row in (meta['meter_plan'] or []):
                        at = float(row.get('at_beat', row.get('beat', 0)))
                        num, den = int(row.get('num')), int(row.get('den'))
                        rows.append(dict(at_beat=round(at, 4), num=num, den=den))
                    rows.sort(key=lambda r: r['at_beat'])
                    plan = meterlib.validate_plan(rows) if rows else []
                    clean = [dict(at_beat=r['at_beat'], num=r['num'], den=r['den']) for r in plan]
                    ts = sd.get('ts') or [4, 4]
                    if len(clean) == 1 and (clean[0]['num'], clean[0]['den']) == (int(ts[0]), int(ts[1])):
                        clean = []                     # a one-bar plan equal to `ts` is not a plan
                    if clean != (sd.get('meter_plan') or []):
                        changes.append(dict(file=sshow, key='meter_plan', track=None, old=sd.get('meter_plan'), new=clean))
                        if clean:
                            sd['meter_plan'] = clean
                        else:
                            sd.pop('meter_plan', None)
                except (TypeError, ValueError, KeyError, IndexError) as exc:
                    problems.append(f'meter_plan: {exc}')
            if 'dynamics' in meta:
                try:
                    pts = sorted([[round(float(p[0]), 4), round(float(p[1]), 3)] for p in (meta['dynamics'] or [])], key=lambda x: x[0])
                    for b, lvl in pts:
                        if b < 0 or not 0.0 <= lvl <= 1.0:
                            raise ValueError(f'dynamics point {[b, lvl]} out of range (0..1)')
                    if pts != sd.get('dynamics'):
                        changes.append(dict(file=sshow, key='dynamics', track=None, old=sd.get('dynamics'), new=pts))
                        if pts:
                            sd['dynamics'] = pts
                        else:
                            sd.pop('dynamics', None)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'dynamics: {exc}')
            if 'automation' in meta:
                # lane by lane: {track: {param: [points] | null}}; a lane the page did not touch keeps its own form (a
                # point the score placed by bar or section stays so), and the whole block is checked as the mix will read it
                try:
                    import automation as auto
                    edits_a = meta['automation'] or {}
                    if not isinstance(edits_a, dict):
                        raise ValueError('an object {track: {param: [points] | null}}')
                    block = copy.deepcopy(sd.get('automation') or {})
                    for tname, lanes_e in edits_a.items():
                        if not isinstance(lanes_e, dict):
                            raise ValueError(f'{tname}: an object {{param: [points] | null}}')
                        for param, pts in lanes_e.items():
                            if pts is None or pts == []:
                                (block.get(tname) or {}).pop(param, None)
                            else:
                                clean = []
                                for q in pts:
                                    b, v = round(float(q[0]), 4), round(float(q[1]), 4)
                                    sh = str(q[2]) if len(q) > 2 and q[2] else 'linear'
                                    clean.append([b, v] if sh == 'linear' else [b, v, sh])
                                block.setdefault(tname, {})[param] = sorted(clean, key=lambda x: x[0])
                        if tname in block and not block[tname]:
                            block.pop(tname)
                    bad = auto.problems(dict(sd, automation=block))
                    if bad:
                        raise ValueError('; '.join(bad))
                    if block != (sd.get('automation') or {}):
                        changes.append(dict(file=sshow, key='automation', track=None,
                                            old=f'{sum(len(v) for v in (sd.get("automation") or {}).values())} lane(s)',
                                            new=f'{sum(len(v) for v in block.values())} lane(s)'))
                        if block:
                            sd['automation'] = block
                        else:
                            sd.pop('automation', None)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'automation: {exc}')
            if 'modifiers' in meta or 'macros' in meta:
                # modifiers part by part ({track: [modifiers] | null}), macros as one list (null: none); the whole score is
                # checked as the mix will read it (scripts/modifiers.py)
                try:
                    import modifiers as mods
                    block = copy.deepcopy(sd.get('modifiers') or {})
                    for tname, ml in (meta.get('modifiers') or {}).items():
                        if ml is None or ml == []:
                            block.pop(tname, None)
                        elif isinstance(ml, list):
                            block[tname] = ml
                        else:
                            raise ValueError(f'{tname}: a list of modifiers')
                    macros = meta['macros'] if 'macros' in meta else sd.get('macros')
                    bad = mods.problems(dict(sd, modifiers=block, macros=macros))
                    if bad:
                        raise ValueError('; '.join(bad))
                    if block != (sd.get('modifiers') or {}):
                        changes.append(dict(file=sshow, key='modifiers', track=None,
                                            old=f'{sum(len(v) for v in (sd.get("modifiers") or {}).values())} modifier(s)',
                                            new=f'{sum(len(v) for v in block.values())} modifier(s)'))
                        if block:
                            sd['modifiers'] = block
                        else:
                            sd.pop('modifiers', None)
                    if 'macros' in meta and (macros or []) != (sd.get('macros') or []):
                        changes.append(dict(file=sshow, key='macros', track=None, old=f'{len(sd.get("macros") or [])} macro(s)',
                                            new=f'{len(macros or [])} macro(s)'))
                        if macros:
                            sd['macros'] = macros
                        else:
                            sd.pop('macros', None)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'modifiers: {exc}')
            if 'buses' in meta or 'routing' in meta:
                # buses as one list (null: none), routing part by part ({track: {out, vca, sends, duck} | null}); the whole
                # score is checked as the mix will compile it (scripts/render_plan.py), and each bus's effects as a part's are
                try:
                    import render_plan
                    buses = meta['buses'] if 'buses' in meta else sd.get('buses')
                    block = copy.deepcopy(sd.get('routing') or {})
                    for tname, r in (meta.get('routing') or {}).items():
                        if r is None or r == {}:
                            block.pop(tname, None)
                        elif isinstance(r, dict):
                            block[tname] = {k: v for k, v in r.items() if v is not None and v != []}
                            if not block[tname]:
                                block.pop(tname)
                        else:
                            raise ValueError(f'{tname}: an object {{out, vca, sends, duck}}')
                    bad = render_plan.problems(dict(sd, buses=buses, routing=block))
                    for b in buses or []:
                        if isinstance(b, dict) and b.get('fx'):
                            bad += [f'bus "{b.get("name")}" fx: {p}' for p in _fx_problems(b['fx'])]
                    if bad:
                        raise ValueError('; '.join(bad))
                    if 'buses' in meta and (buses or []) != (sd.get('buses') or []):
                        changes.append(dict(file=sshow, key='buses', track=None, old=f'{len(sd.get("buses") or [])} bus(es)',
                                            new=f'{len(buses or [])} bus(es)'))
                        if buses:
                            sd['buses'] = buses
                        else:
                            sd.pop('buses', None)
                    if block != (sd.get('routing') or {}):
                        changes.append(dict(file=sshow, key='routing', track=None,
                                            old=f'{len(sd.get("routing") or {})} routed part(s)', new=f'{len(block)} routed part(s)'))
                        if block:
                            sd['routing'] = block
                        else:
                            sd.pop('routing', None)
                except (TypeError, ValueError, IndexError) as exc:
                    problems.append(f'routing: {exc}')
            if 'chords' in meta or 'patterns' in meta:
                # the chord lane as one list and the pattern clips as one object {part: [pattern]} (null: none); checked as
                # the score will hold them (scripts/patterns.py). The notes a pattern made come as ordinary note edits.
                try:
                    import patterns as pat_mod
                    chords = meta['chords'] if 'chords' in meta else sd.get('chords')
                    pats = meta['patterns'] if 'patterns' in meta else sd.get('patterns')
                    if isinstance(pats, dict):
                        pats = {k: v for k, v in pats.items() if v}
                    bad = pat_mod.problems(dict(sd, chords=chords, patterns=pats))
                    if bad:
                        raise ValueError('; '.join(bad))
                    for key, new, old, unit in (('chords', chords, sd.get('chords'), 'chord(s)'),
                                                ('patterns', pats, sd.get('patterns'), 'pattern(s)')):
                        if key not in meta or (new or None) == (old or None):
                            continue
                        size = (lambda v: len(v or []) if key == 'chords' else sum(len(x) for x in (v or {}).values()))
                        changes.append(dict(file=sshow, key=key, track=None, old=f'{size(old)} {unit}', new=f'{size(new)} {unit}'))
                        if new:
                            sd[key] = new
                        else:
                            sd.pop(key, None)
                except (TypeError, ValueError, IndexError, KeyError) as exc:
                    problems.append(f'patterns: {exc}')
            if 'frozen' in meta:
                # the frozen parts as one object {part: {file, start_s}} (null: none), each file checked on disk (freeze.py)
                try:
                    import freeze as freeze_mod
                    fz = {k: v for k, v in (meta['frozen'] or {}).items() if v}
                    bad = freeze_mod.problems(dict(sd, frozen=fz), pdir)
                    if bad:
                        raise ValueError('; '.join(bad))
                    fz = {k: dict(file=str(v['file']).replace('\\', '/'), start_s=round(float(v.get('start_s', 0.0)), 4))
                          for k, v in fz.items()}
                    if fz != (sd.get('frozen') or {}):
                        changes.append(dict(file=sshow, key='frozen', track=None, old=sorted(sd.get('frozen') or {}), new=sorted(fz)))
                        if fz:
                            sd['frozen'] = fz
                        else:
                            sd.pop('frozen', None)
                except (TypeError, ValueError, AttributeError) as exc:
                    problems.append(f'frozen: {exc}')
            for tname, ed in (payload.get('tracks') or {}).items():
                if not isinstance(ed, dict):
                    continue
                tr = tby.get(tname)
                if tr is None:
                    continue
                if 'library_profile' in ed:
                    lp = ed['library_profile']
                    if lp not in (None, '', 'auto', 'sf2_dry', 'recorded_wet'):
                        problems.append(f'{tname}.library_profile: invalid {lp!r}')
                    else:
                        old_lp = tr.get('library_profile')
                        if lp in (None, '', 'auto'):
                            if 'library_profile' in tr:
                                tr.pop('library_profile', None)
                                changes.append(dict(file=sshow, key=f'tracks[{tname}].library_profile', track=tname, old=old_lp, new=None))
                        elif old_lp != lp:
                            tr['library_profile'] = lp
                            changes.append(dict(file=sshow, key=f'tracks[{tname}].library_profile', track=tname, old=old_lp, new=lp))
                if 'input_dryness' in ed:
                    dv = ed['input_dryness']
                    if dv is None:
                        if 'input_dryness' in tr:
                            old_d = tr.pop('input_dryness')
                            changes.append(dict(file=sshow, key=f'tracks[{tname}].input_dryness', track=tname, old=old_d, new=None))
                    else:
                        dv = round(float(dv), 3)
                        if not 0.0 <= dv <= 1.0:
                            problems.append(f'{tname}.input_dryness: {dv} outside 0..1')
                        elif tr.get('input_dryness') != dv:
                            old_d = tr.get('input_dryness')
                            tr['input_dryness'] = dv
                            changes.append(dict(file=sshow, key=f'tracks[{tname}].input_dryness', track=tname, old=old_d, new=dv))
                if any(k in ed for k in _EDITING_KEYS):
                    _apply_editing(tr, ed, tname, sd, sshow, changes, problems)
                if 'humanize_cfg' not in ed:
                    continue
                hc = ed['humanize_cfg'] or {}
                if not isinstance(hc, dict):
                    problems.append(f'{tname}.humanize_cfg must be an object')
                    continue
                unknown = [k for k in hc if k not in ('humanize', 'swing', 'pocket', 'ensemble', 'coupling')]
                if unknown:
                    problems.append(f'{tname}.humanize_cfg: {", ".join(unknown)} not a humanize setting')
                hopts = _humanize_options()
                for hk in ('humanize', 'swing', 'pocket', 'ensemble', 'coupling'):
                    if hk in hc:
                        try:
                            val = _clean_humanize(hk, hc[hk], hopts)
                        except (TypeError, ValueError) as exc:
                            problems.append(f'{tname}.{exc}')
                            continue
                        old_v = tr.get(hk)
                        if val is None and hk != 'coupling':
                            if hk in tr:
                                tr.pop(hk, None)
                                changes.append(dict(file=sshow, key=f'tracks[{tname}].{hk}', track=tname, old=old_v, new=None))
                        elif old_v != val:
                            tr[hk] = val
                            changes.append(dict(file=sshow, key=f'tracks[{tname}].{hk}', track=tname, old=old_v, new=val))
            if 'key' in meta or 'mode' in meta or meta.get('transpose'):
                try:
                    import theory
                    k = meta.get('key', sd.get('key'))
                    m = meta.get('mode', sd.get('mode'))
                    if k not in theory.NOTE_PC:
                        raise ValueError(f'key {k!r} is not one of {", ".join(theory.NAMES)}')
                    if m not in theory.MODES:
                        raise ValueError(f'mode {m!r} is not a scale of theory.MODES')
                    for kk, vv in (('key', k), ('mode', m)):
                        if sd.get(kk) != vv:
                            changes.append(dict(file=sshow, key=kk, track=None, old=sd.get(kk), new=vv))
                            sd[kk] = vv
                    tr_n = int(meta.get('transpose') or 0)
                    if not -24 <= tr_n <= 24:
                        raise ValueError('transpose is -24..24 semitones')
                    if tr_n:
                        import roles
                        moved = 0
                        for t in sd.get('tracks') or []:
                            raw = str(t.get('instrument', ''))
                            if raw.startswith(('audio:', 'voice:', 'sfx:', 'env:')) or roles.canonical(t.get('role'), default='') in ('drum', 'percussion', 'environment', 'fx'):
                                continue
                            for n in t.get('notes') or []:
                                if isinstance(n, dict) and isinstance(n.get('p'), (int, float)):
                                    n['p'] = int(min(127, max(0, n['p'] + tr_n)))
                                    moved += 1
                        changes.append(dict(file=sshow, key='notes (pitched parts)', track=None, old='as written',
                                            new=f'{tr_n:+d} semitones ({moved} notes; drums, recordings and effects stay)'))
                except (TypeError, ValueError) as exc:
                    problems.append(f'key: {exc}')
            for tname in payload.get('remove_tracks') or []:
                tr = tby.get(tname)
                if tr is None:
                    problems.append(f'{tname}: not a track of the score')
                elif not str(tr.get('instrument', '')).startswith(('audio:', 'voice:')):
                    problems.append(f'{tname}: only a recorded part added here can be removed from the page; '
                                    'a composed part is the composer\'s to remove')
                else:
                    sd['tracks'] = [t for t in sd['tracks'] if t is not tr]
                    changes.append(dict(file=sshow, key=f'tracks[{tname}]', track=tname, old=tr.get('instrument'),
                                        new='removed (its file and preset stay)'))
        if mix_path and mix_path in files:
            try:
                import mix_schema
                before = set(mix_schema.validate(_load_json(mix_path, {}) or {}))      # the file was parsed by doc()
                problems += [f'mix preset: {p}' for p in mix_schema.validate(files[mix_path]) if p not in before]
            except Exception as exc:
                problems.append(f'mix preset could not be validated ({exc})')
        presets.reset_projects()
    written, bshown = [], None
    if not dry and not problems and changes:
        changed_files = {c['file'] for c in changes}
        out = {path: data for path, data in files.items() if _show(path, pdir) in changed_files}
        bshown = write_all(pdir, out)
        written = [_show(path, pdir) for path in out]
    return dict(ok=not problems, dry_run=dry, changes=changes, problems=problems, warnings=warnings, written=written,
                backup=bshown, version=project_version(pdir))


# Articulation maps, take lanes and their comp: track-level keys of the score (articulation_map.py, comping.py).
_EDITING_KEYS = ('articulation_map', 'takes', 'comp_regions')


def _apply_editing(tr, ed, tname, sd, sshow, changes, problems):
    """Write a part's articulation map, takes and comp from the page or the control API. A comp edit also writes the
    part's notes as the comp plays them, so a reader of `notes` sees what is heard. None removes the key."""
    import articulation_map
    import comping
    trial = copy.deepcopy(tr)
    for k in _EDITING_KEYS:
        if k in ed:
            if ed[k] in (None, '', []):
                trial.pop(k, None)
            else:
                trial[k] = copy.deepcopy(ed[k])
    bad = []
    if trial.get('articulation_map'):
        bad += articulation_map.problems(trial['articulation_map'], f'{tname}.articulation_map')
        if not bad:
            bad += articulation_map.note_problems(trial)
    bad += comping.problems(trial, tname)
    if bad:
        problems.extend(bad)
        return
    for k in _EDITING_KEYS:
        if trial.get(k) != tr.get(k):
            old = tr.get(k)
            short = (lambda v: f'{len(v)} items' if isinstance(v, list) else v)
            changes.append(dict(file=sshow, key=f'tracks[{tname}].{k}', track=tname, old=short(old), new=short(trial.get(k))))
            if k in trial:
                tr[k] = trial[k]
            else:
                tr.pop(k, None)
    if ('comp_regions' in ed or 'takes' in ed) and comping.plays_comp(tr):
        tm = None
        try:
            import gate_clock
            import humanize as hz
            tm = hz.tempo_map_for(sd, seed=gate_clock.render_seed(sd))
        except Exception:
            tm = None
        try:
            notes = comping.compile_track(tr, tm)
        except Exception as exc:
            problems.append(f'{tname}.comp_regions: {exc}')
            return
        if notes != tr.get('notes'):
            changes.append(dict(file=sshow, key=f'tracks[{tname}].notes', track=tname,
                                old=f'{len(tr.get("notes") or [])} notes', new=f'{len(notes)} notes (the comp)'))
            tr['notes'] = notes

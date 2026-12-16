"""session.py - one project as the page edits it: the score in seconds, every track's resolved mix values with the
file each comes from, the space, the mix preset's sections the browser mirrors, and the fx library.
"""
import copy
import os

from common import DISTANCE_LAW_DEFAULTS, ENGINE_LOCK, ROOT, _load_json, _show, project_lock, project_version
from projects import pick_score, project_dir


def _seconds(tm, beat):
    try:
        return float(tm.sec(float(beat)))  # numpy scalars never reach json
    except Exception:
        return None


def _tempo_map(score):
    try:
        from humanize_engine.timemap import tempo_map_for
        return tempo_map_for(score)
    except Exception:
        return None


class _ConstTempo:
    """The plain bpm when the humanize engine is unavailable: a stated approximation, reported in warnings."""
    def __init__(self, bpm):
        self.k = 60.0 / float(bpm or 120.0)

    def sec(self, b):
        return float(b) * self.k


def _modifiers(score, warnings):
    """The score's track modifiers ({track: [modifier]}) as written (scripts/modifiers.py), with what is wrong with
    them and the macros as warnings: the page shows the block it would save, and the render refuses a bad one."""
    try:
        import modifiers as mods
        for msg in mods.problems(score):
            warnings.append(msg)
    except ImportError:
        pass
    block = score.get('modifiers')
    return dict(block) if isinstance(block, dict) else {}


def _routing(score, warnings):
    """The score's buses, routing and the rooms an aux bus can run (scripts/render_plan.py), with what is wrong as
    warnings: the page shows the blocks it would save, and the render refuses a bad one."""
    try:
        import render_plan
        for msg in render_plan.problems(score):
            warnings.append(f'routing: {msg}')
        rooms = list(render_plan.AUX_ROOMS)
        limit = render_plan.MAX_BUSES
    except ImportError:
        rooms, limit = [], 8
    buses = score.get('buses')
    routing = score.get('routing')
    return dict(buses=list(buses) if isinstance(buses, list) else [],
                routing=dict(routing) if isinstance(routing, dict) else {}, aux_rooms=rooms, max_buses=limit)


def _frozen(score, pdir, warnings):
    """The frozen parts {part: {file, start_s}} (scripts/freeze.py); a missing file goes to warnings."""
    try:
        import freeze
        for msg in freeze.problems(score, pdir):
            warnings.append(msg)
    except Exception as exc:
        warnings.append(f'frozen: {exc}')
    block = score.get('frozen')
    return dict(block) if isinstance(block, dict) else {}


def _patterns(score, warnings):
    """The chord lane and pattern clips (scripts/patterns.py), with the key's chords to pick from and the modes and
    styles a pattern takes; what is wrong goes to warnings."""
    try:
        import patterns as P
        import theory
        for msg in P.problems(score):
            warnings.append(f'patterns: {msg}')
        try:
            key = P._key_of(score)
            keyc = dict(triads=P.diatonic(key), sevenths=P.diatonic(key, True), pcs=sorted(key.pcs()),
                        tonic_pc=key.tpc, mode=key.mode)
        except (KeyError, ValueError):
            keyc = {}
        meta = dict(modes=list(P.MODES), styles={m: list(s) for m, s in P.STYLES.items()}, rates=list(P.RATES),
                    max_patterns=P.MAX_PATTERNS, key_chords=keyc)
        del theory
    except ImportError:
        meta = {}
    chords = score.get('chords')
    pats = score.get('patterns')
    return dict(chords=list(chords) if isinstance(chords, list) else [],
                patterns=dict(pats) if isinstance(pats, dict) else {}, pattern_meta=meta)


def _automation(score, pdir, tm, warnings):
    """The score's automation as the page edits it, and the page's older files.

    automation:         {track: {param: [[beat, value, shape], ...]}}: every point of the score's block in beats (a point
                        the score placed by bar or section is shown at its beat; only a lane the page edits is rewritten).
    automation_legacy:  lanes of the old automation.json (seconds, written by earlier pages and never played) that the
                        score does not have yet, converted to beats: the page offers them as unsaved edits.
    clip_fades:         the old clip_fades.json ({track: {clip index: {fade_in_s, fade_out_s}}}), for the same offer;
                        a clip's fades now live on its note (kw.fade_in / kw.fade_out in beats)."""
    import automation as auto
    lanes = {}
    try:
        lanes = {t: {p: [[round(b, 4), v, sh] for b, v, sh in pts] for p, pts in params.items()}
                 for t, params in auto.lanes(score).items()}
    except (TypeError, ValueError) as exc:
        warnings.append(f'automation: {exc}')
    for msg in auto.problems(score):
        warnings.append(msg)
    legacy = {}
    old = _load_json(os.path.join(pdir, 'automation.json'), {}) or {}
    if old:
        def beat_of(sec, lo=0.0, hi=None):
            hi = hi if hi is not None else max(4.0, float(sec) * 8.0)
            for _ in range(60):                       # the tempo map runs beats -> seconds: invert it by bisection
                mid = 0.5 * (lo + hi)
                if float(tm.sec(mid)) < float(sec):
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        try:
            for t, params in auto.from_sidecar(old, beat_of).items():
                for p, pts in params.items():
                    if p not in (lanes.get(t) or {}):
                        legacy.setdefault(t, {})[p] = pts
        except Exception as exc:
            warnings.append(f'automation.json could not be read ({exc})')
    return lanes, legacy, _load_json(os.path.join(pdir, 'clip_fades.json'), {}) or {}


def _score_markers(score):
    """The score's own markers [{beat, name}] (score_ops), which the page edits and saves."""
    try:
        import score_ops
        return score_ops.markers(score)
    except Exception:
        return []


def _loop(score):
    """The score's loop region {a, b} in beats, or None."""
    try:
        import score_ops
        lp = score_ops.loop(score)
        return dict(a=lp[0], b=lp[1]) if lp else None
    except Exception:
        return None


def _section_bars(score):
    """[{name, start_bar, end_bar}] the page's section menu offers to delete, copy or move (score_ops)."""
    try:
        import score_ops
        return [dict(name=s['name'], start_bar=s['start_bar'], end_bar=s['end_bar']) for s in score_ops.sections(score)]
    except Exception:
        return []


def _sections(score, pdir, tm, plan):
    secs = []
    for s in ((score.get('plan') or {}).get('sections') or []):
        if not isinstance(s, dict):
            continue
        a, b = s.get('start_s'), s.get('end_s')
        if a is None and s.get('start_bar') is not None:
            try:
                import daw_session
                ab = daw_session._bar_beat(plan, int(s['start_bar']))
                bb = daw_session._bar_beat(plan, int(s.get('end_bar', s['start_bar'])) + 1)
                a, b = float(tm.sec(ab)), float(tm.sec(bb)) if bb is not None else None
            except Exception:
                pass
        if a is None:
            continue
        secs.append(dict(name=str(s.get('name', '')), start_s=float(a), end_s=float(b) if b is not None else None,
                         energy=s.get('energy'), role=s.get('role')))
    hits = []
    for f in sorted(os.listdir(os.path.join(pdir, 'direction'))) if os.path.isdir(os.path.join(pdir, 'direction')) else []:
        d = _load_json(os.path.join(pdir, 'direction', f), {})
        if not isinstance(d, dict):
            continue
        if not secs and isinstance(d.get('sections'), list):
            for s in d['sections']:
                if isinstance(s, dict) and s.get('start_s') is not None and not str(s.get('name', '')).startswith('TODO'):
                    secs.append(dict(name=str(s.get('name', '')), start_s=float(s['start_s']),
                                     end_s=s.get('end_s'), energy=s.get('energy'), role=s.get('role')))
        for h in d.get('hits') or []:
            if isinstance(h, dict) and h.get('t') is not None and not str(h.get('sound', '')).startswith('TODO'):
                hits.append(dict(t=float(h['t']), kind=h.get('kind'), sync=h.get('sync'), label=h.get('sound', '')))
    for i, beat in enumerate(score.get('hits_at') or []):
        t = _seconds(tm, beat)
        if t is not None:
            hits.append(dict(t=t, kind='musical', sync='hard', label=f'hit {i + 1}'))
    return secs, sorted({round(h['t'], 3): h for h in hits}.values(), key=lambda h: h['t'])


def _zones(pre):
    """A hybrid's layers or a modelled instrument's voices, as the timeline groups them under the part: name, what plays it,
    and the key / velocity / expression zones it answers (None = the whole range)."""
    out = []
    for i, ly in enumerate(pre.get('layers') or []):
        if isinstance(ly, dict):
            out.append(dict(name=str(ly.get('name') or f'layer {i + 1}'), what=str(ly.get('instrument') or ly.get('patch') or ly.get('source') or ''),
                            source=ly.get('source'), keys=ly.get('pitch_range'), vels=ly.get('vel_range'), exprs=ly.get('expr_range'), mute=bool(ly.get('mute'))))
    if not out:
        for i, v in enumerate(pre.get('voices') or []):
            if isinstance(v, dict):
                ex = v.get('excite')
                out.append(dict(name=str(v.get('name') or f'voice {i + 1}'), what=str(ex.get('kind') or ex.get('type') or '') if isinstance(ex, dict) else '',
                                source='voice', keys=v.get('keys'), vels=v.get('vels'), exprs=v.get('exprs'), mute=False))
    return out or None


def _find_preset(inst):
    """(kind, preset dict) for a track's instrument, with the project already added to presets."""
    import presets
    s = str(inst or '')
    low = s.lower()
    if low.startswith('sfx:'):
        return 'sfx', presets.find_sfx(s[4:])
    if low.startswith('env:'):
        return 'environments', presets.find_environment(s[4:])
    for kind, fn in (('instruments', presets.find_instrument), ('vocals', presets.find_vocal),
                     ('environments', presets.find_environment)):
        try:
            hit = fn(s)
        except Exception:
            hit = None
        if hit:
            return ('hybrids' if low.startswith('hybrid:') else kind), hit
    return None, None


def _mix_preset_path(pdir, score):
    """The project-owned mix preset file the score names (by file stem or by its "name"), or None."""
    want = str(score.get('mix_preset') or '')
    d = os.path.join(pdir, 'presets', 'mix')
    if not os.path.isdir(d):
        return None
    files = [f for f in sorted(os.listdir(d)) if f.endswith('.json')]
    for f in files:
        data = _load_json(os.path.join(d, f), {}) or {}
        if want and (os.path.splitext(f)[0] == want or data.get('name') == want):
            return os.path.join(d, f)
    return os.path.join(d, files[0]) if len(files) == 1 else None


def _fx_library():
    lib = _load_json(os.path.join(ROOT, 'references', 'data', 'presets', 'fx', 'effects.json'), {}) or {}
    chains = {}
    d = os.path.join(ROOT, 'references', 'data', 'presets', 'fx')
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith('.json') and f != 'effects.json':
            c = _load_json(os.path.join(d, f), {}) or {}
            chains[os.path.splitext(f)[0]] = dict(character=c.get('character', ''), relative=bool(c.get('relative')),
                                                   intent=c.get('intent') or [], chain=c.get('chain') or [])
    import plugin_host
    effects = dict(lib.get('effects') or {}, **plugin_host.effect_entries())     # installed processor plugins as plugin:<id>
    return dict(effects=effects, common=lib.get('common') or {}, chains=chains)


def _resolved_chain(chain, warnings, label):
    if not chain:
        return []
    try:
        import fx_engine
        return [dict(e['params'], type=e['type']) for e in fx_engine.resolve(chain)]
    except Exception as exc:
        warnings.append(f'{label}: chain did not resolve ({exc})')
        return [c for c in (chain if isinstance(chain, list) else []) if isinstance(c, dict)]


def _grid(sess, tm, end_beat):
    """The bar/beat grid and the marks a DAW session carries, in seconds: the same meter plan, tempo points and markers
    daw_session.build() hands to daw_export (so the page's ruler and the .dawproject agree).

    bars:   [{n, t, num, den}] one per bar (1-based), from the meter plan;
    beats:  [t] every denominator beat that is not a downbeat (score beats are quarter notes: step = 4 / den);
    meters: [{t, num, den}] where the bar changes;  tempos: [{t, bpm}] the score's tempo points;
    markers:[{t, name, user?}] daw_session.markers_for (sections at their start_bar, hits_at, the score's own markers:
            user=True, which the page edits from `score_markers`).
    Times come from the engine's TempoMap, so rubato and tempo points move the grid exactly as the render does."""
    sec = lambda b: round(float(tm.sec(float(b))), 4)
    plan = sess.get('meter_plan') or [dict(at_beat=0.0, num=4, den=4, beats_per_bar=4.0)]
    bars, beats, meters = [], [], []
    n = 1
    for i, seg in enumerate(plan):
        a = float(seg['at_beat'])
        z = float(plan[i + 1]['at_beat']) if i + 1 < len(plan) else end_beat + float(seg['beats_per_bar'])
        num, den, bpb = int(seg['num']), int(seg['den']), float(seg['beats_per_bar'])
        meters.append(dict(t=sec(a), num=num, den=den))
        step = 4.0 / den
        b = a
        while b < z - 1e-9 and b <= end_beat + bpb:
            bars.append(dict(n=n, t=sec(b), num=num, den=den))
            k = 1
            while k * step < bpb - 1e-9:
                beats.append(sec(b + k * step))
                k += 1
            b += bpb
            n += 1
    tempos = []
    for pt in sess.get('tempo_points') or []:
        try:
            tempos.append(dict(t=sec(pt[0]), bpm=float(pt[1])))
        except Exception:
            continue
    if (not tempos or tempos[0]['t'] > 1e-6) and sess.get('bpm'):
        tempos.insert(0, dict(t=0.0, bpm=float(sess['bpm'])))       # the ruler always opens with the score's tempo
    markers = []
    for m in sess.get('markers') or []:
        try:
            markers.append(dict(t=sec(m['beat']), name=str(m.get('name', '')), **({'user': True} if m.get('user') else {})))
        except Exception:
            continue
    return dict(bars=bars, beats=beats, meters=meters, tempos=tempos, markers=markers)


def _beatmap(tm, end_beat, step=0.25):
    """[[beat, seconds]] every `step` beats past the end: the page converts between the two by interpolating this
    (an edited note is written back in beats, which is what a score holds)."""
    out, b = [], 0.0
    while b <= end_beat + 64:
        out.append([b, round(float(tm.sec(b)), 5)])
        b += step
    return out


def _theory():
    """Key names and the engine's scales (theory.MODES, world scales included), for the key editor and the piano
    roll's in-scale rows."""
    try:
        import theory
        return dict(names=list(theory.NAMES), pcs=dict(theory.NOTE_PC), modes={k: list(v) for k, v in theory.MODES.items()})
    except Exception:
        return dict(names=[], pcs={}, modes={})


def _humanize_options():
    """The humanize presets and pockets the engine knows (the page's menus, and what a save accepts)."""
    try:
        import humanize_engine.config as hcfg
        import humanize_engine.pocket as hpocket
        return dict(
            presets=sorted(hcfg.PRESETS.keys()),
            pockets=sorted(hpocket.presets()) if callable(getattr(hpocket, 'presets', None)) else [],
        )
    except Exception:
        return dict(presets=['tight', 'natural', 'loose', 'rubato', 'punchy', 'bouncy'], pockets=[])


def session(pid, score=None):
    """Everything the page needs for one project, in seconds, with each value's source."""
    pdir = project_dir(pid)
    with project_lock(pdir):                       # the files and their version are read as one: no save in between
        return _session(pid, pdir, score)



def _preview_master(score, mix_resolved, space_cfg, warnings):
    """What the render's master and room return will do, for the preview to do the same (audio.js buildMaster, roomGraph):
    the loudness target and ceiling as mastering._master_cfg resolves them (profile, register, the score's own master),
    width and mono_below, the room return level (mix.reverb_return) and the return band (spatial_hrtf.room.return_band)."""
    out = {'lufs': None, 'true_peak': -1.5, 'width': None, 'mono_below': None,
           'reverb_return': float(((score.get('mix') or {}).get('reverb_return', 1.0)) or 0.0), 'return_band': None}
    try:
        from mix_engine import mastering
        import mix_schema
        m = dict(score.get('master') or {})
        m['_registers'] = list(((score.get('intent') or {}).get('registers')) or [])
        cfg = mastering._master_cfg(m, mix_resolved)
        out['lufs'] = float(cfg.get('lufs', mix_schema.master_targets()['default']['lufs']))
        out['true_peak'] = float(cfg.get('true_peak', -1.5))
        out['width'] = cfg.get('width')
        out['mono_below'] = cfg.get('mono_below')
    except Exception as exc:
        warnings.append(f'preview master target unavailable ({exc})')
    try:
        from spatial_hrtf import room as room_mod
        ret = ((mix_resolved.get('space') or {}).get('return')) or {}
        hp, lp, low_db = room_mod.return_band(space_cfg if isinstance(space_cfg, dict) else {}, ret)
        out['return_band'] = {'highpass_hz': hp, 'lowpass_hz': lp, 'low_db': low_db}
    except Exception as exc:
        warnings.append(f'preview room return band unavailable ({exc})')
    return out

def _session(pid, pdir, score):
    name = os.path.basename(pdir)
    with ENGINE_LOCK:
        import daw_session
        score_file, score_list = pick_score(pdir, score)
        sess = daw_session.build(pdir, score=score_file)
        score = sess.get('score') or {}
        warnings = list(sess.get('warnings') or [])
        tm = _tempo_map(score)
        if tm is None:
            tm = _ConstTempo(score.get('bpm'))
            warnings.append('humanize engine unavailable: beats are converted at the plain bpm (no rubato, no tempo points)')
        sections, hits = _sections(score, pdir, tm, sess.get('meter_plan') or [])
        mix_path = _mix_preset_path(pdir, score)
        mix_raw = _load_json(mix_path, {}) if mix_path else {}
        mix_resolved, defaults = {}, {}
        try:
            import mix_schema
            defaults = mix_schema.DEFAULTS
            mix_resolved = mix_schema.with_defaults(mix_raw or {})
        except Exception as exc:
            warnings.append(f'mix schema unavailable ({exc})')
        space_cfg = {}
        try:
            import mix_context
            cur = mix_context.current()
            space_cfg = (cur.space if cur is not None else {}) or {}
        except Exception:
            pass
        distance_law = dict(DISTANCE_LAW_DEFAULTS)
        distance_law.update({k: v for k, v in (mix_raw.get('spatial') or {}).items() if k in DISTANCE_LAW_DEFAULTS})
        try:
            from mix_engine.dsp_utils import _DISTANCE_KEYS
            dc = space_cfg.get('distance') or {}
            for k_sp, k_mix in _DISTANCE_KEYS:
                if k_sp in dc and k_mix in distance_law:
                    distance_law[k_mix] = dc[k_sp]
        except Exception:
            pass
        stems_meta = _load_json(os.path.join(pdir, 'stems', 'stems.json'), {}) or {}
        # env_parts.write_components puts the manifest beside the folder (stems/components.json);
        # the in-folder path is the legacy fallback
        _comp_canonical = os.path.join(pdir, 'stems', 'components.json')
        _comp_legacy = os.path.join(pdir, 'stems', 'components', 'components.json')
        comp_meta = _load_json(_comp_canonical if os.path.exists(_comp_canonical) else _comp_legacy, {}) or {}
        comp_by_track = {}
        for cname, cm in comp_meta.items():
            if not isinstance(cm, dict) or not cm.get('track'):
                continue
            comp_by_track.setdefault(str(cm['track']), []).append(dict(
                stem=cname, part=cm.get('part') or cname, kind=cm.get('kind') or 'component',
                start_s=float(cm.get('start_s', 0.0)), length_s=float(cm.get('length_s') or 0.0),
                spatial=cm.get('spatial'), placed=cm.get('placed'),
                url=f'/api/project/{pid}/component/{cname}.wav',
            ))
        fx_table = (mix_raw or {}).get('fx') or {}
        inst_eq = (mix_raw or {}).get('inst_eq') or {}
        tracks, specs_for_motion = [], []
        # the project's own presets (a recorded part's file, a custom instrument) are found only with the project
        # registered; daw_session does it on its way, but not when the mix engine cannot load, so it is done here too
        try:
            import presets as _presets
            if os.path.abspath(os.path.join(pdir, 'presets')) not in _presets.PROJECT_ROOTS:
                _presets.reset_projects()
                _presets.add_project(pdir)
        except Exception as exc:
            warnings.append(f'project presets unavailable ({exc})')
        for tr in sess.get('tracks') or []:
            tname = str(tr.get('name'))
            inst = str(tr.get('instrument') or tname)
            inst_key = inst.lower().replace(' ', '_')
            kind, preset = None, None
            try:
                kind, preset = _find_preset(inst)
            except Exception:
                pass
            src = (preset or {}).get('_source')
            owned = bool(src) and os.path.abspath(src).startswith(os.path.abspath(pdir) + os.sep)
            role_chain = {}
            try:
                from mix_engine import chains
                role_chain, _src = chains.spectral_chain(tr.get('role') or 'chord',
                                                         {k: (preset or {}).get(k) for k in ('spectral_profile', 'preserve_spectrum')
                                                          if (preset or {}).get(k) is not None}, mix_resolved)
            except Exception:
                role_chain = ((defaults.get('role_chains') or {}).get(tr.get('role')) or {})
            # [start_s, dur_s, pitch, velocity 0..127, art, t (beats), d (beats), index in the score, clip offset_s, kw]
            # a score writes v as a gain 0..1 or as a MIDI velocity (sfx/audio read it the same way): shown as 0..127
            notes = []
            for i, n in enumerate(tr.get('notes') or []):
                try:
                    s0 = tm.sec(float(n['t']))
                    s1 = tm.sec(float(n['t']) + float(n.get('d', 0.0)))
                    s0, s1 = float(s0), float(s1)
                    v = float(n.get('v', 80))
                    kw = dict(n.get('kw') or {}) if isinstance(n.get('kw'), dict) else {}
                    expr = {k: kw[k] for k in ('cc11', 'bend_cents', 'gl', 'fade_in', 'fade_out', 'fade_shape', 'pattern', 'layers', 'warp') if k in kw}
                    row = [round(s0, 4), round(max(0.01, s1 - s0), 4), int(n.get('p', 60)),
                           int(round(v * 127)) if v <= 1.0 else int(round(v)), n.get('art'),
                           round(float(n['t']), 4), round(float(n.get('d', 0.0)), 4), i,
                           float(kw.get('offset_s', 0.0))]
                    if expr:
                        row.append(expr)
                    notes.append(row)
                except Exception:
                    continue
            audio = None
            if inst.lower().startswith(('audio:', 'voice:')) and isinstance((preset or {}).get('audio'), dict):
                try:
                    import audio_clip
                    f = audio_clip.resolve(preset)
                    rel = os.path.relpath(f, os.path.join(pdir, 'stems', 'custom'))
                    audio = dict(file=_show(f, pdir), exists=os.path.exists(f), source=preset['audio'].get('source'),
                                 licence=preset['audio'].get('licence'),
                                 url=None if rel.startswith('..') or os.sep in rel else f'/api/project/{pid}/custom/{rel}')
                except Exception as exc:
                    warnings.append(f'{tname}: recorded file unavailable ({exc})')
            stem_file = os.path.join(pdir, 'stems', f'{tname}.wav')
            stem = None
            if os.path.exists(stem_file):
                m = stems_meta.get(tname) or {}
                stem = dict(url=f'/api/project/{pid}/stem/{tname}.wav', start_s=float(m.get('start_s', 0.0)),
                            length_s=m.get('length_s'))
            named_fx = None
            for key in [inst_key, inst]:
                if key in fx_table:
                    named_fx = fx_table[key]
                    break
            shared_fx = []
            for key in ('*', '@' + str(tr.get('role'))):
                if key in fx_table:
                    shared_fx.append(dict(key=key, chain=_resolved_chain(fx_table[key], warnings, f'mix.fx.{key}')))
            pre = preset or {}
            specs_for_motion.append(dict(tr, name=tname))
            raw_tr = next((x for x in (score.get('tracks') or []) if isinstance(x, dict) and str(x.get('name') or x.get('instrument')) == tname), {})
            sfz_blk = pre.get('sfz') if isinstance(pre.get('sfz'), dict) else (raw_tr.get('sfz') if isinstance(raw_tr.get('sfz'), dict) else {})
            arts = sorted(set(
                list((sfz_blk.get('articulations') or {}).keys())
                + list((sfz_blk.get('keyswitches') or {}).keys())
                + ['normal', 'legato', 'staccato', 'spiccato', 'pizz', 'tremolo', 'tenuto', 'marcato']
            ))
            if raw_tr.get('articulation_map'):
                # a part with an articulation map writes the map's names on its notes (articulation_map.py)
                try:
                    import articulation_map
                    arts = articulation_map.names(raw_tr['articulation_map'])
                except Exception as exc:
                    warnings.append(f'{tname}.articulation_map: {exc}')
            hum_cfg = {k: raw_tr[k] for k in ('humanize', 'swing', 'pocket', 'ensemble', 'coupling') if k in raw_tr}
            traj_raw = ((pre.get('spatial') or {}).get('trajectory') or raw_tr.get('trajectory'))
            track_comps = sorted(comp_by_track.get(tname, []), key=lambda c: (c['start_s'], c['part']))
            comp_id = None
            for a in (tr.get('audio') or []):
                if isinstance(a, dict) and a.get('kind') == 'component' and a.get('cname'):
                    comp_id = a['cname']
                    break
            # daw_session builds one track per manifest component ("<track> - <part>", with the component's own
            # audio ref carrying its stem as cname). The manifest is keyed by the parent track, so look that
            # track up in the manifest's own terms: a component lane gets exactly its own component, while the
            # parent stem track keeps the full list (existing behaviour for projects with no component tracks).
            # No match (part-string differs or absent from the manifest) invents nothing: the lane keeps its
            # telemetry identity via comp_id and stays without a component block or a synthesized note.
            if comp_id and not track_comps and comp_id in comp_meta and isinstance(comp_meta.get(comp_id), dict):
                cm = comp_meta[comp_id]
                track_comps = [dict(
                    stem=comp_id, part=cm.get('part') or comp_id, kind=cm.get('kind') or 'component',
                    start_s=float(cm.get('start_s', 0.0)), length_s=float(cm.get('length_s') or 0.0),
                    spatial=cm.get('spatial'), placed=cm.get('placed'),
                    url=f'/api/project/{pid}/component/{comp_id}.wav')]
            if not notes and (inst.lower().startswith('env:') or tr.get('role') in ('environment', 'ambience')):
                if track_comps:
                    for ci, cm in enumerate(track_comps):
                        s0 = float(cm.get('start_s', 0.0))
                        dur = max(0.25, float(cm.get('length_s') or 1.0))
                        notes.append([round(s0, 4), round(dur, 4), 60 + (ci % 7) * 2, 96, cm['part'], round(s0 * 2.0, 4), round(dur * 2.0, 4), ci, 0.0])
                elif stem:
                    s0 = float(stem.get('start_s', 0.0))
                    dur = max(0.5, float(stem.get('length_s') or 4.0))
                    notes.append([round(s0, 4), round(dur, 4), 60, 96, 'ambience', 0.0, round(dur * 2.0, 4), 0, 0.0])
            tracks.append(dict(
                name=tname, instrument=inst, inst_key=inst_key, role=tr.get('role'), role_source=tr.get('role_source'),
                preset=dict(kind=kind, path=_show(src, pdir), owned=owned,
                            writable=bool(preset) and kind in ('instruments', 'vocals', 'environments'),
                            family=pre.get('family'), character=pre.get('character') or pre.get('description'), zones=_zones(pre)),
                gain_db=tr.get('gain_db', 0.0), send=tr.get('send', 0.0), widen=tr.get('width', 0.0),
                spatial=dict(tr.get('spatial') or {}), library_profile=tr.get('library_profile'),
                library_profile_override=raw_tr.get('library_profile'),
                input_dryness=float(tr.get('input_dryness', 0.0) or 0.0),
                trajectory=copy.deepcopy(traj_raw) if isinstance(traj_raw, dict) else None,
                humanize_cfg=hum_cfg,
                articulations=arts,
                articulation_map=copy.deepcopy(raw_tr.get('articulation_map')),
                takes=copy.deepcopy(raw_tr.get('takes')), comp_regions=copy.deepcopy(raw_tr.get('comp_regions')),
                eq_preset=[dict(b) for b in (pre.get('eq') or []) if isinstance(b, dict)],
                eq_mix=[dict(b) for b in (inst_eq.get(inst_key) or inst_eq.get(inst) or [])],
                role_chain=dict(eq=role_chain.get('eq') or [], comp=role_chain.get('comp')),
                comp=pre.get('comp'),
                fx_preset=_resolved_chain(pre.get('fx'), warnings, f'{tname}.preset.fx'),
                fx_shared=shared_fx,
                fx_mix=_resolved_chain(named_fx, warnings, f'mix.fx.{inst_key}'),
                fx_mix_raw=named_fx,
                duck_by=pre.get('duck_by'), duck_db=pre.get('duck_db'),
                notes=notes, stem=stem, audio=audio, components=track_comps, component=comp_id,
                # played by an SFZ library (render_natural._is_sfz_track): the page can render it itself (sfz-worker.js)
                sfz=not inst.startswith(('clone:', 'audio:', 'voice:', 'sfx:', 'env:', 'synth:', 'hybrid:')) and bool(
                    inst.startswith('sfz:') or pre.get('sfz') or raw_tr.get('sfz'))))
            if stem:                                   # can the page play this chain, or is a print needed/current
                t_ = tracks[-1]
                import livefx
                t_['fx_print'] = livefx.state(pid, pdir, tname, list(t_['fx_preset']) + [
                    fx for s_ in (shared_fx or []) for fx in (s_.get('chain') or [])] + list(t_['fx_mix']))
        dyn = []
        dyn_beats = []
        for pt in score.get('dynamics') or []:
            try:
                dyn.append([round(float(tm.sec(float(pt[0]))), 3), float(pt[1])])
                dyn_beats.append([round(float(pt[0]), 4), float(pt[1])])
            except Exception:
                continue
        tempo_points = []
        for pt in score.get('tempo_points') or []:
            try:
                tempo_points.append([round(float(pt[0]), 4), float(pt[1])])
            except Exception:
                continue
        end_s = max([n[0] + n[1] for t in tracks for n in t['notes']] or [0.0])
        if any(t['stem'] for t in tracks):
            end_s = max([end_s] + [t['stem']['start_s'] + float(t['stem']['length_s'] or 0) for t in tracks if t['stem']])
        if not isinstance(space_cfg, dict) or not space_cfg:
            sp_dir = os.path.join(pdir, 'presets', 'spaces')
            sp_files = sorted(f for f in os.listdir(sp_dir) if f.endswith('.json')) if os.path.isdir(sp_dir) else []
            if sp_files:
                loaded = _load_json(os.path.join(sp_dir, sp_files[0]), {}) or {}
                if isinstance(loaded, dict) and loaded:
                    space_cfg = loaded
                    space_cfg.setdefault('_source', os.path.join(sp_dir, sp_files[0]))
                    space_cfg.setdefault('name', os.path.splitext(sp_files[0])[0])
        room = (space_cfg.get('room') or {}) if isinstance(space_cfg, dict) else {}
        import motion
        imm_resolved = mix_resolved.get('immersive') or {}
        space_name = (sess.get('space') or {}).get('name')
        try:
            scene_list = motion.scenes(space_cfg if isinstance(space_cfg, dict) else {}, score, tm, warnings)
            space_name = ((space_cfg.get('name') if isinstance(space_cfg, dict) else None) or score.get('space')
                          or (sess.get('space') or {}).get('name'))
            if scene_list and space_name:
                scene_list[0]['label'] = space_name
        except Exception as exc:
            warnings.append(f'space scenes unavailable ({exc})')
            scene_list = []
        if not scene_list and (space_name or room):
            scene_list = [dict(index=None, label=space_name or 'room', start_s=0.0, fade_s=0.0,
                               rt60=room.get('rt60') or 1.2, pre_delay_ms=room.get('pre_delay_ms'),
                               hf_decay=room.get('hf_decay'))]
        for t, spec in zip(tracks, specs_for_motion):
            try:
                t['motion'] = motion.track_path(spec, imm_resolved, score, end_s, warnings)
            except Exception as exc:
                warnings.append(f'{t["name"]}: path unavailable ({exc})')
                t['motion'] = None
        hum_opts = _humanize_options()
        mix_schema_meta = {}
        try:
            import mix_schema as ms
            mix_schema_meta = dict(
                ranges={f'{s}.{k}': [lo, hi] for (s, k), (_t, lo, hi) in ms.RANGES.items()},
                enums={f'{s}.{k}': list(opts) for (s, k), opts in ms.ENUMS.items()},
            )
        except Exception:
            pass
        automation, automation_legacy, clip_fades = _automation(score, pdir, tm, warnings)
        out = dict(
            id=pid, name=name, path=pdir, version=project_version(pdir), title=sess.get('title'), bpm=score.get('bpm'), ts=sess.get('ts'),
            meter_plan=[dict(at_beat=float(r['at_beat']), num=int(r['num']), den=int(r['den']))
                        for r in (sess.get('meter_plan') or [])], key=score.get('key'),
            mode=score.get('mode'), duration_s=round(end_s, 3), sample_rate=sess.get('sample_rate'),
            score_path=_show(sess.get('score_path'), pdir),
            score_file=os.path.basename(score_file) if score_file else None, scores=score_list,
            focus=score.get('focus'), piece_type=score.get('piece_type'), intent=score.get('intent'),
            output_targets=score.get('output_targets'),
            sections=sections, hits=hits, dynamics=dyn, dynamics_beats=dyn_beats, tempo_points=tempo_points,
            automation=automation, automation_legacy=automation_legacy, clip_fades=clip_fades, humanize_options=hum_opts,
            modifiers=_modifiers(score, warnings), macros=list(score.get('macros') or []),
            **_routing(score, warnings),
            **_patterns(score, warnings),
            frozen=_frozen(score, pdir, warnings),
            score_markers=_score_markers(score), loop=_loop(score), section_bars=_section_bars(score),
            grid=_grid(sess, tm, float(sess.get('beats_end') or 0.0)),
            beatmap=_beatmap(tm, float(sess.get('beats_end') or 0.0)), theory=_theory(),
            master=dict(score.get('master') or {}),
            preview_master=_preview_master(score, mix_resolved, space_cfg, warnings),
            # the space the mix resolver uses for THIS score (daw_session reads the first file in presets/spaces/)
            space=dict(name=space_name, rt60=room.get('rt60'),
                       pre_delay_ms=room.get('pre_delay_ms'), hf_decay=room.get('hf_decay'),
                       early_level=room.get('early_level'), binaural=space_cfg.get('binaural') if isinstance(space_cfg, dict) else None,
                       scenes=scene_list, route=motion.route(mix_resolved),
                       path=_show((space_cfg or {}).get('_source'), pdir) if isinstance(space_cfg, dict) and space_cfg.get('_source') else None),
            mix=dict(path=_show(mix_path, pdir),
                     name=(mix_raw or {}).get('name') or score.get('mix_preset'),
                     character=(mix_raw or {}).get('character'),
                     space=(mix_resolved.get('space') or {}),
                     gain_staging=(mix_resolved.get('gain_staging') or {}),
                     diagnostics=(mix_resolved.get('diagnostics') or {}),
                     mastering={k: v for k, v in (mix_resolved.get('mastering') or {}).items()
                                if k in ('profile', 'highpass_hz', 'highpass_order', 'tones', 'glue', 'fx', 'profiles')},
                     stereo_stage=dict(mix_resolved.get('stereo_stage') or {}),
                     stereo_cues=dict(mix_resolved.get('stereo_cues') or {}),
                     immersive={k: (mix_resolved.get('immersive') or {}).get(k)
                                for k in ('enabled', 'height_by_role', 'max_elevation', 'engine')},
                     sidechain={k: (mix_resolved.get('sidechain') or {}).get(k) for k in ('mode', 'band_hz', 'default_duck_db')},
                     distance_law=distance_law,
                     recorded_wet={k: (mix_resolved.get('recorded_wet') or {}).get(k)
                                   for k in ('input_dryness', 'max_boost_db')},
                     master_fx=_resolved_chain(((mix_raw or {}).get('mastering') or {}).get('fx'), warnings, 'mix.mastering.fx'),
                     schema=mix_schema_meta),
            tracks=tracks,
            # the music's dip under a recorded voice from the last render (voice_engine/mixing.py), played live by the
            # preview engine (wasm_preview ABI 8) on the stems it names
            voice_duck=_load_json(os.path.join(pdir, 'out', 'voice_duck.json'), None),
            telemetry_available=os.path.exists(os.path.join(pdir, 'stems', 'telemetry.json')),
            warnings=warnings)
        return out


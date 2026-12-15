"""placement - part of the mixing engine (see scripts/mix_engine/__init__.py)."""
from __future__ import annotations

import automation
import mix_schema
import numpy as np
import os
import presets
import roles as rolelib
import zlib
from .core import STATE, _level_by_role, _mix, _seating, _space, _space_owned, _space_owned_hook, _widen_by_role, resolve_space
from .dsp_utils import (_air_absorb, _direct_gain, _pan_inplace, _proximity, _spatial_cfg, _use_proximity,
                        _width_inplace, pair_half_width, place_of, wet_dryness, widen)
from .chains import from_table
from spatial_hrtf import _rust_ops



def _as_chain(chain):
    """A chain as a list (a chain preset name is one entry)."""
    if not chain:
        return []
    return [chain] if isinstance(chain, str) else list(chain)


def _mix_fx_for(inst, role):
    """The mix preset's `fx` table for a stem, in this order: `*`, `@<role>`, the instrument's own name (or a base name of it). Every match
    runs, in that order, so a piece can say "all parts", "all drums" and "this snare" in one table."""
    table = _mix().get('fx') or {}
    out = []
    for key in ('*', '@' + str(role)):
        if key in table:
            out += _as_chain(table[key])
    named = from_table({k: v for k, v in table.items() if k != '*' and not str(k).startswith('@')}, inst)
    if named:
        out += _as_chain(named)
    return out

def _imm():
    """The active mix preset's immersive block when it is switched on, else None."""
    c = _mix().get('immersive') or {}
    return c if c.get('enabled') else None


def headphone_render(imm):
    """True only inside the headphone deliverable (spatial_engine.render.binaural_mix sets `_headphones`).

    Every other two-channel render of an immersive piece is the loudspeaker decode: master.wav must never carry
    head filters, because on speakers they colour the sound and the listener's own head adds its cues again."""
    return bool(imm and imm.get('_headphones'))


def head_filtered(spec, imm=None):
    """Whether a placed part goes through the per-part head filters on this render.

    Immersive on: only on the headphone render, and there the piece decides per part. The author's choice
    (`binaural` true/"analytic"/false on the track or in its `spatial`, with a `binaural_why`; checked by
    preflight.spatial_3d) is followed. A moving part is filtered. A part with no choice (an older project) keeps a
    default: a `kind: bed` part and the roles in `immersive.binaural_off_roles` stay out, everything else goes in.
    Immersive off: the author's own `binaural` flag, as before."""
    sp = spec.get('spatial') or {}
    traj = sp.get('trajectory')
    want = sp.get('binaural')
    if isinstance(want, str) and want.upper() == 'CHOOSE':   # not chosen yet: the preflight stops a new piece here
        want = None
    if imm:
        if not headphone_render(imm) or want is False:
            return False
        if want or traj:
            return True
        if sp.get('kind') == 'bed':
            return False
        off = imm.get('binaural_off_roles')
        if off is None:
            off = (mix_schema.DEFAULTS.get('immersive') or {}).get('binaural_off_roles') or ()
        return str(spec.get('role') or '').lower() not in {str(r).lower() for r in off}
    if sp.get('kind') == 'bed' and not traj:
        return False
    if sp.get('kind') == 'spot' and 'binaural' not in sp and _space().get('binaural', {}).get('spot'):
        return True
    return bool(want) or bool(traj)


def owns_room(name):
    """True when this mix gave the part its own head-filtered early reflections and late field (the per-part
    headphone route). The shared reverb send is then left out for it, so one source never gets two rooms."""
    return bool((STATE.get('own_room') or {}).get(name))


def _trajectory_pan(traj, az, n, spread=0.0):
    """(n, 2) constant-power gains for a part that moves on the loudspeaker master: the start/end azimuth form of a
    trajectory, linear over the part, through the same law as a static pan (sin of the azimuth folds the rear onto
    the front). None when the trajectory has no azimuth move."""
    a0 = float(traj.get('start_azimuth', az))
    a1 = float(traj.get('end_azimuth', az))
    if a0 == a1:
        return None
    a = np.linspace(a0, a1, n)
    th = (np.clip(np.sin(np.radians(a)), -1.0, 1.0) * (1.0 - spread) + 1.0) * np.pi / 4.0
    return (np.stack([np.cos(th), np.sin(th)], axis=1) * np.sqrt(2.0)).astype(np.float32)


_ROUTE_CACHE = {}
_DECODE_NOTE = []


def _binaural_route(want, imm):
    """'hrtf' or 'analytic' for the whole piece - never per track.

    The route used to be decided inside every track: with the head data missing, a piece silently rendered the
    parts that looked for it with `spatial.py` and the rest with the measured set, so one master could hold two
    different ears. The decision is made once here: measured head data means the measured route, and without it
    the piece takes `immersive.hrtf.fallback` - `analytic` (warn once, every part on spatial.py) or `refuse`
    (stop and name the fetch command). A track may still ask for `"binaural": "analytic"` explicitly; that is a
    choice the author wrote, not a fallback.
    """
    from spatial_hrtf import binaural as _hrtf, head_sets
    if str(want).lower() == 'analytic':
        return 'analytic'
    hf = (imm or {}).get('hrtf') or {}
    fallback = str(hf.get('fallback') or 'analytic')
    _use_head_set(imm)                    # the set this piece renders with decides whether its data is on disk
    key = (bool(_hrtf.available()), fallback, str(hf.get('dataset') or ''), _hrtf._dataset['path'])
    route = _ROUTE_CACHE.get(key)
    if route is None:
        route = 'hrtf' if key[0] else ('refuse' if fallback == 'refuse' else 'analytic')
        if route == 'analytic':
            print('  [spatial] the measured head data is missing: this piece renders every part with spatial.py. '
                  f'Run `{head_sets.FETCH_PRIMARY}` for the primary SADIE II H11 set (or `python -m spatial_hrtf.data` '
                  'from scripts/ for the FABIAN fallback), or set immersive.hrtf.fallback to "refuse" so the render '
                  'stops instead.')
        _ROUTE_CACHE[key] = route
    return route


_HEAD_NOTES = set()


def _use_head_set(imm):
    """The head set is a preset value: the set the piece names, else the primary SADIE II H11 set, else FABIAN.

    A named set that cannot be loaded falls back to the primary set (then FABIAN) with a printed line; a piece that
    names no set and finds no primary set on the machine says so once and renders with FABIAN.
    """
    from spatial_hrtf import binaural as _hrtf, head_sets
    want_set = str(((imm or {}).get('hrtf') or {}).get('dataset') or '')
    try:
        path, name, note = head_sets.explain(want_set)
    except Exception as e:
        print(f'  [spatial] head set "{want_set}" could not be used ({e}); using the default set')
        path, name, note = head_sets.explain('')
    if note and note not in _HEAD_NOTES:
        _HEAD_NOTES.add(note)
        print(f'  [spatial] {note}')
    _hrtf.set_dataset(path, name)


def _head_set(name):
    """Resolve a mix preset's `immersive.hrtf.dataset` to a file path (None = the bundled FABIAN set).

    Empty or "default" is the primary set, SADIE II subject H11 (`sadie_h11`), when it is on the machine, and FABIAN
    when it is not; "fabian" / "bundled" pins FABIAN. A bare name looks in every project's presets/hrtf/ for
    <name>.sofa or <name>.mat, then in the skill's shared store <skill>/libs/hrtf/ (scripts/hrtf_libs.py downloads
    measured-human sets there on demand; the folder is gitignored, so no dataset binary is committed); a path is used
    as given. The rules live in spatial_hrtf.head_sets so the gate, headsets.py and this agree."""
    from spatial_hrtf import head_sets
    return head_sets.resolve(name)[0]


def default_spec(tr):
    role = rolelib.canonical(tr.get('role', 'chord')) if tr.get('role') else 'chord'
    inst = str(tr.get('instrument', '')).lower().replace(' ', '_')
    # A role with no level is a leak, not a default: -8 dB is somewhere between a pad and a bass. Unlisted
    # roles are one of the four families now, so the number comes from the family's own entry.
    fam = rolelib.FAMILY_OF.get(role, 'harmony')
    level = _level_by_role().get(role)
    if level is None:
        level = _level_by_role().get({'figure': 'melody', 'harmony': 'chord',
                                      'rhythm': 'bass', 'colour': 'pad'}[fam], -8)
    sends = mix_schema.section(_mix(), 'space')['send_by_role']
    d = dict(role=role, gain_db=level,
             pan=from_table(_seating(), inst, 0.0) if role not in ('bass', 'drum', 'drone', 'percussion', 'ostinato') else 0.0,
             reverb=float(sends.get(role, sends['default'])), widen=_widen_by_role().get(role, 0.0))
    d['inst'] = inst

    passthrough = ('gain_db', 'pan', 'spatial', 'reverb', 'width', 'eq', 'comp', 'hp', 'lp', 'chain',
                   'saturation', 'mono_below', 'duck_by', 'duck_db', 'widen', 'fade_in_s', 'fade_out_s',
                   'intro_outro_boost_db', 'target_lufs', 'crossfade_start_s', 'crossfade_end_s',
                   'outro_start_s', 'outro_end_s', 'spectral_profile', 'preserve_spectrum', 'ref_lufs',
                   'dynamics', 'sidechain', 'pan_law', 'release_ms', 'attack_ms', 'smooth_s',
                   'duck_full_band', 'duck_band_hz', 'fx', 'library_profile', 'input_dryness', 'mics', 'mics_reason')
    inst_cfg = None
    try:
        if inst.startswith('sfx:'):
            inst_cfg = presets.find_sfx(inst[4:])
        elif inst.startswith('env:'):
            inst_cfg = presets.find_environment(inst[4:])
        else:
            inst_cfg = presets.find_instrument(inst) or presets.find_vocal(inst)
        if inst_cfg and isinstance(inst_cfg, dict):
            # A physical scene already propagated its sound to the listener; applying this stage's
            # distance law again would attenuate it twice.
            prop = (inst_cfg.get('scene') or {}).get('propagation') or {}
            if prop.get('distance_m') is not None:
                d['scene_distance_m'] = float(prop['distance_m'])

            def _layer_d(l):
                for blk in (l.get('propagation'), (l.get('scene') or {}).get('propagation')):
                    if isinstance(blk, dict) and blk.get('distance_m') is not None:
                        return True
                return False
            n_scene = sum(1 for l in inst_cfg.get('scene_layers', []) or [] if _layer_d(l))
            if n_scene or (inst_cfg.get('propagation') or {}).get('distance_m') is not None:
                d['scene_distance_m'] = True
            for k in passthrough:
                if k in inst_cfg and inst_cfg[k] is not None:
                    d[k] = inst_cfg[k]
    except Exception as e:
        print(f'  [WARN] preset lookup for {inst!r} failed, using role defaults: {e}')

    # which spot microphone the scoring stage gives this part (scripts/mix_engine/mic_rig.py); the track's own `mics`
    # (false with a `mics_reason` = no stage) wins over its instrument preset's
    low = str(inst).lower()
    if isinstance(inst_cfg, dict) and inst_cfg.get('invention') is True:
        d['mic_kind'] = 'invented'
    elif low.startswith('hybrid:'):
        d['mic_kind'] = 'hybrid'
    elif low.startswith('synth') or (isinstance(inst_cfg, dict) and inst_cfg.get('family') in ('electronic', 'synth')):
        d['mic_kind'] = 'electronic'
    for k in ('mics', 'mics_reason'):
        if k in tr:
            d[k] = tr[k]

    # what this part plays, decided per track: a dry single-layer bank, or a recording that already carries its room.
    # `sf2_dry` is every part that existed before this module, and reads none of the recorded_wet numbers, so the
    # SF2/GM chain is unchanged down to the sample.
    import part_profile
    prof = part_profile.for_track(tr, inst_cfg)
    d['library_profile'] = prof['mode']
    d['input_dryness'] = float(prof['input_dryness'])

    mix_fx = _mix_fx_for(inst, role)
    if mix_fx:                                           # the piece's own mix adds to the instrument preset's chain, after it
        d['fx'] = _as_chain(d.get('fx')) + mix_fx
    sat = from_table(_mix().get('saturation') or {}, inst)
    if sat is not None:
        d['saturation'] = sat
    # The role's own send, unless the instrument preset set one. The per-role sends that used to be written here
    # (bass 0, drum 0.08, pad 0.30 ...) never applied: every role already carried the default by this line, so a
    # bass was sent to the room like a flute. They are data now (`space.send_by_role`): the schema default lists only
    # `default`, so an older piece mixes as it always has, and a preset that lists a role gets that role's send.
    if 'reverb' not in (inst_cfg if isinstance(inst_cfg, dict) else {}) and role in sends:
        d['reverb'] = float(sends[role])
    if inst.startswith('voice:'):                        # a recorded voice: already at its preset's level (voice_engine)
        from voice_engine import mixing as voice_mixing
        d.update({k: v for k, v in voice_mixing.spec_defaults(tr).items()
                  if not (isinstance(inst_cfg, dict) and inst_cfg.get(k) is not None)})
        if not tr.get('role'):
            d['role'] = 'vocal'
    d.update({k: tr[k] for k in ('role',) + passthrough if k in tr and tr[k] is not None})
    if d.get('spatial') and (isinstance(tr.get('binaural'), bool) or tr.get('binaural') == 'analytic'):
        # the track's own 3D choice (preflight.spatial_3d) wins over its preset's, without replacing the placement
        d['spatial'] = dict(d.get('spatial') or {}, binaural=tr['binaural'])
    if d.get('fx'):
        # the chain, written out with every parameter: a named chain preset or a library default that changes then changes the
        # spec, and with it the processed-stem cache key. An invalid chain raises here, naming each problem.
        import fx_engine
        d['fx'] = [dict(e['params'], type=e['type']) for e in fx_engine.resolve(d['fx'])]
    return d


def guess_role(name):
    n = name.lower()
    for words, role in ((('drum', 'kick', 'snare', 'perc', 'hat', 'kit'), 'drum'), (('bass', 'sub', '808'), 'bass'),
                        (('pad', 'string', 'choir', 'organ', 'atmos', 'drone'), 'pad'),
                        (('lead', 'vocal', 'vox', 'melody', 'solo', 'flute', 'violin', 'sax'), 'melody'),
                        (('fx', 'sfx', 'riser', 'impact', 'noise'), 'fx'), (('arp', 'pluck', 'bell', 'spark'), 'arp')):
        if any(w in n for w in words):
            return role
    return 'chord'


def _place(name, x, spec, mx, sr):
    """Width, widen, pan, distance laws, the binaural route and the DRR send decision."""
    sp = spec.get('spatial')
    mono_render = bool(STATE.get('unplaced'))   # a one-channel deliverable: no pan, no width, no head, only distance
    if not sp:
        if mono_render:
            return x
        w = spec.get('width', 1.0)
        if w != 1.0:
            x = _width_inplace(x, w)
        if spec.get('widen', 0) > 0:
            x = widen(x, spec['widen'], seed=zlib.crc32(name.encode()) % 997, sr=sr)
        lane = (spec.get('_lanes') or {}).get('pan')
        if lane:                         # the score moves the part across the stereo field: the same law, per sample
            gl, gr = automation.pan_gains(lane, len(x), sr)
            x[:, 0] *= gl
            x[:, 1] *= gr
            return x
        return _pan_inplace(x, spec.get('pan', 0.0), spec.get('pan_law', 'legacy'))

    imm = _imm()
    if imm and not headphone_render(imm) and str(imm.get('stereo_decode')) == 'binaural' and not _DECODE_NOTE:
        _DECODE_NOTE.append(1)
        print('  [spatial] immersive.stereo_decode "binaural" no longer makes master.wav a headphone render: the '
              'stereo master is the loudspeaker pan and the headphone file is master_binaural.wav (outputs preset "binaural")')
    az, el, dist = place_of(spec, imm)

    sp_cfg = _spatial_cfg(mx, _space())
    wet = wet_dryness(spec)
    wet_cfg = (mx.get('recorded_wet') or {}) if wet > 0.0 else {}
    ref_d = float(sp.get('ref_distance', sp_cfg.get('air_absorption_ref_distance', 1.5)))
    damp = float(sp.get('air_damping', sp_cfg.get('air_absorption_damping', 0.40)))
    min_cut = float(sp.get('min_cutoff_hz', sp_cfg.get('min_air_cutoff_hz', 3200.0)))
    if wet > 0.0:      # a recorded part's air band is real: the distance law must never cut it (VSCO audit F7)
        min_cut = max(min_cut, float(wet_cfg.get('min_air_cutoff_hz', 7000.0)))
    falloff = float(sp.get('falloff_scale', sp_cfg.get('direct_falloff_scale', 0.18)))

    if mono_render:
        return _distance(x, spec, sp, dist, ref_d, damp, min_cut, falloff, sr)
    traj = sp.get('trajectory')
    route = sp.get('binaural')
    binaural = head_filtered(spec, imm)     # the route itself is resolved once per piece, just below
    refl = resolve_space(sp['space']).get('reflections') if sp.get('space') else None
    space_arg = refl or sp.get('space') or (_space().get('reflections') if _space_owned_hook(_space()) else None) or 'outdoor_open'
    hrtf_ok = False
    # the ambisonic bus places this track itself (spatial_engine/hoa.py): hand it over unplaced, at its own level
    on_bus = bool((STATE.get('hoa') and imm and sp.get('binaural') is not False)
                  or (STATE.get('stereo_stage') and sp.get('binaural') is not True))
    if on_bus:                 # no width or widen either: in a 3-D field a stem's width is its pair angle
        x /= np.float32(max(dist, 1.0))
        return np.asarray(x, dtype=np.float32)
    if traj and traj.get('mode') == 'line_cartesian':
        # One master for the pitch bend. The place renderer already pans and levels this part from the same
        # Cartesian line in the stem; the mixer adds pitch only, from that same line, so pan and pitch agree
        # and nothing is bent twice. The bend is applied per channel with the same delay, so the stem's own
        # pan and width ride through intact. A project doppler fx chain must not also be on this track.
        _a = np.array(traj.get('from_xyz') or [0.0, dist, 0.0], dtype=float)
        _b = np.array(traj.get('to_xyz') or _a, dtype=float)
        _m = len(x)
        _f = np.clip(np.arange(_m) / max(1.0, _m - 1.0), 0.0, 1.0)
        _line = _a[None, :] + _f[:, None] * (_b - _a)[None, :]
        _r = np.maximum(np.linalg.norm(_line, axis=1), 0.2)
        _delay = (_r - np.min(_r)) / 343.0 * sr
        _pos = np.clip(np.arange(_m, dtype=float) - _delay, 0.0, _m - 1.0)
        _grid = np.arange(_m, dtype=float)
        x = np.stack([np.interp(_pos, _grid, x[:, ch]) for ch in range(x.shape[1])], axis=1).astype(np.float32)
    elif traj and (traj.get('keyframes') or (traj.get('mode') and traj.get('mode') != 'line_cartesian')):
        raise ValueError(f'track "{name}": trajectory keyframes and modes need the ambisonic bus; set '
                         f'"immersive": {{"enabled": true, "engine": "hoa_bus"}} in the mix preset')
    elif binaural:
        from spatial_hrtf import binaural as _hrtf
        route = _binaural_route(route if route not in (None, True) else 'hrtf', imm)
        if route == 'refuse':
            raise ValueError('binaural: the measured head data is missing and immersive.hrtf.fallback is "refuse". '
                             'Run `python scripts/hrtf_libs.py get h11` (the primary SADIE II H11 set, about 10 MB) or '
                             '`python -m spatial_hrtf.data` from scripts/ (the FABIAN fallback, about 150 MB once), or '
                             'set the fallback to "analytic" to render every part with spatial.py instead.')
        hrtf_ok = route == 'hrtf'
    if hrtf_ok:
        _use_head_set(imm)
        # the near field belongs to the space, not to the mix: below one metre the ears hear different distances
        track_space = resolve_space(sp['space']) if sp.get('space') else _space()
        near = (track_space.get('distance') or {}).get('near_field')
        kw = dict(sr=sr, trajectory=traj, temp_c=float(sp.get('temp_c', 20.0)), rh=float(sp.get('rh', 50.0)),
                  near_field=near)
        mono = x.mean(axis=1)
        # a recorded stereo stem keeps its two sides on the head-filter route too: two sources at +-half width,
        # not a mono fold that imposes a synthetic ITD on a pair that already has one (VSCO audit F4)
        hw = pair_half_width(x, sp, imm) if (imm or wet > 0.0) and not traj else 0.0
        direct = (_hrtf.spatialize_pair(x, az, el, dist, hw, **kw) if hw > 0
                  else _hrtf.spatialize(mono, az, el, dist, **kw))
        if imm and not traj:
            import spatial
            refl_cfg = space_arg if isinstance(space_arg, dict) else (resolve_space(space_arg).get('reflections')
                                                                      or spatial.ACOUSTIC_SPACES.get(space_arg))
            path_physics = bool((refl_cfg or {}).get('path_physics', True))
            if refl_cfg:            # this part's room is its own: the shared return leaves it out (bus.py)
                STATE.setdefault('own_room', {})[name] = True
            x = direct + (_hrtf.reflections(mono, az, dist, refl_cfg, sr=sr, path_physics=path_physics,
                                            temp_c=float(sp.get('temp_c', 20.0)), rh=float(sp.get('rh', 50.0)),
                                            elevation_deg=el)
                          if refl_cfg else 0.0)
            # the late field: several decorrelated tails from spread directions, or none when the preset says so
            tail = _hrtf.late(mono, az, dist, refl_cfg, sr=sr) if refl_cfg else None
            if tail is not None:
                x = x + tail
        else:
            x = direct
    elif binaural:
        import spatial
        pair_hw = pair_half_width(x, sp, imm) if (wet > 0.0 and not traj and x.shape[1] == 2) else 0.0
        if traj:
            x = spatial.render_trajectory(x.mean(axis=1), traj, acoustic_space=space_arg)
        else:
            p_db, p_hz = _use_proximity(sp_cfg, sp)
            # `half_width_deg` keeps a recorded stereo stem as two sources instead of folding it to mono and
            # imposing a synthetic ITD on a pair that already has one (VSCO audit F4); dry parts pass 0 and fold.
            x = spatial.spatialize_stem(x, azimuth_deg=az, elevation_deg=el, distance_m=dist,
                                        acoustic_space=space_arg, externalize=True,
                                        proximity_db=p_db, proximity_hz=p_hz,
                                        er_distance_exponent=sp_cfg.get('er_distance_exponent'), sr=sr,
                                        half_width_deg=pair_hw)
    own_distance = spec.get('scene_distance_m') is not None
    room = _stereo_room_cfg(mx, spec, sp, binaural, own_distance)
    dry_mono = x.mean(axis=1) if room else None        # the source as the room hears it: before the distance laws
    # A. distance air absorption
    if not binaural and not own_distance and dist > ref_d and sp.get('air_absorption', True):
        x = _air_absorb(x, sp, dist, ref_d, damp, min_cut, sr)
    # B. 1/r direct level (in place from here on: this stem's buffer is already private to this mix)
    if not binaural and not own_distance and dist > 1.0:
        x *= np.float32(_direct_gain(dist, falloff))
    if not binaural and not own_distance:
        p_db, p_hz = _use_proximity(sp_cfg, sp)
        x = _proximity(x, dist, ref_d, p_db, p_hz, sr)
    # C. apparent source width (and, with the mix's stereo cues on, the object's size and the height band)
    spread = float(np.clip(float(sp.get('spread', 0.0)), 0.0, 1.0))
    widen_amt = float(sp.get('widen', spec.get('widen', 0.0)))
    cues = mix_schema.section(mx, 'stereo_cues') if not binaural else {}
    if cues.get('enabled'):
        from . import stereo_cues
        if cues.get('object_size', True):
            more, diffuse = stereo_cues.object_size(sp.get('object'))
            spread, widen_amt = max(spread, more), max(widen_amt, diffuse)
        x = stereo_cues.height_cue(x, el, sr, cues)
    elif (cues and imm and not headphone_render(imm)
          and imm.get('speaker_height_cue', True)):     # two speakers have no height channel: the one cue they can carry
        from . import stereo_cues
        x = stereo_cues.height_cue(x, el, sr, cues)
    w = float(sp.get('width', spec.get('width', 1.0))) * (1.0 + spread)
    if w != 1.0:
        x = _width_inplace(x, w)
    if widen_amt > 0:
        x = widen(x, widen_amt, seed=zlib.crc32(name.encode()) % 997, sr=sr)
    # D. pan (no comb delays)
    pan_val = float(sp.get('pan', np.clip(np.sin(np.radians(az)), -1.0, 1.0))) * (1.0 - spread)
    if not binaural:
        moving = (_trajectory_pan(traj, az, len(x), spread)
                  if (imm and traj and traj.get('mode') != 'line_cartesian' and 'pan' not in sp) else None)
        if moving is not None:       # a moving part on the loudspeaker master keeps its move
            x = x * moving
        else:
            x = _pan_inplace(x, pan_val, sp.get('pan_law', spec.get('pan_law', 'legacy')))
        if room:
            x = _stereo_room(x, dry_mono, pan_val, az, el, dist, ref_d, room, space_arg, sr, wet=wet, wet_cfg=wet_cfg)
    return x


def _stereo_room_cfg(mx, spec, sp, binaural, own_distance):
    """The mix preset's `stereo_room` block when this stem takes part in the shared room, else None.

    The two-channel speaker route used to be amplitude panning only, so each part sat in its own dry place and the room was
    one reverb return they all fed alike. A part now also gets a little time difference between the channels and the same
    few early reflections of the score's space. It does not take part when: the block is off, the part says
    `spatial.stereo_room: false`, it is a sub / LFE / environment part (a role in `skip_roles`), it has its own binaural route,
    or a physical scene already propagated it."""
    cfg = mx.get('stereo_room') or {}
    if not cfg.get('enabled') or binaural or own_distance or sp.get('stereo_room') is False:
        return None
    wet = wet_dryness(spec)
    if wet > float((mx.get('recorded_wet') or {}).get('skip_stereo_room_above', 0.5)):
        return None
    role = str(spec.get('role') or '').lower()
    if role in {str(r).lower() for r in (cfg.get('skip_roles') or [])}:
        return None
    return cfg


def fractional_delay(x, samples):
    """`x` delayed by `samples` (>= 0, may be fractional) with a 4-point Lagrange interpolator; same length."""
    n = len(x)
    d = float(samples)
    k = int(np.floor(d))
    f = d - k
    if d <= 0.0:
        return x
    # Lagrange weights for taps at offsets k-1, k, k+1, k+2 (the fractional part sits between k and k+1)
    w = np.array([-f * (f - 1.0) * (f - 2.0) / 6.0, (f + 1.0) * (f - 1.0) * (f - 2.0) / 2.0,
                  -(f + 1.0) * f * (f - 2.0) / 2.0, (f + 1.0) * f * (f - 1.0) / 6.0])
    out = np.zeros_like(x)
    for tap, wt in zip(range(k - 1, k + 3), w):
        if 0 <= tap < n:                    # a tap before the start reads silence
            out[tap:] += wt * x[:n - tap]
    return out


def micro_itd(x, pan, itd_max_ms, crossover_hz, sr):
    """A speaker-safe interaural time difference: the far channel is delayed by `itd_max_ms * |pan|` (<= 0.24 ms), and only below
    `crossover_hz`. Time difference is the localisation cue below about 1.5 kHz (duplex theory); above it a delay would only
    comb the mono sum, so the far channel keeps its high band undelayed:  far = x + (delay(lp(x)) - lp(x)),  lp = one pole.
    `pan` > 0 puts the source on the right, so the left channel is the far one."""
    tau = float(itd_max_ms) * 1e-3 * min(abs(float(pan)), 1.0) * sr
    if tau <= 0.0 or len(x) == 0:
        return x
    j = 0 if pan > 0 else 1
    ch = np.ascontiguousarray(x[:, j], dtype=np.float64)
    a = float(np.exp(-2.0 * np.pi * float(crossover_hz) / sr))
    got = _rust_ops.micro_itd_f64(ch, a, tau)
    if got is not None:
        x[:, j] = got.astype(x.dtype)
        return x
    from scipy.signal import lfilter
    lp = lfilter([1.0 - a], [1.0, -a], ch)
    x[:, j] = (ch + fractional_delay(lp, tau) - lp).astype(x.dtype)
    return x


def _stereo_room(x, dry_mono, pan, az, el, dist, ref_d, cfg, space_arg, sr, wet=0.0, wet_cfg=None):
    """The micro-ITD and the early-reflection pair of the score's space, added to a panned stereo stem (in place).

    The reflections are `spatial.synthesize_early_reflections` of the dry source, `level_db` under it and scaled by
    (dist / ref_d) ** distance_exp (a farther source has a higher room-to-direct ratio). They are a few quiet delayed copies
    of the same signal on both channels, so they sum to mono as a ripple of a fraction of a dB, never a cancellation."""
    import spatial
    x = micro_itd(x, pan, cfg['itd_max_ms'], cfg['itd_crossover_hz'], sr)
    if wet > 0.0:
        # the reflection field belongs where the part is seated, not at the track's staging azimuth: the direct
        # sound is panned from the seating table, so its reflections arrive from the same side (VSCO audit F6)
        az = float(np.degrees(np.arcsin(float(np.clip(pan, -1.0, 1.0)))))
    lp = 0.0
    refl_cfg = space_arg if isinstance(space_arg, dict) else (resolve_space(space_arg).get('reflections')
                                                              or spatial.ACOUSTIC_SPACES.get(space_arg))
    if not refl_cfg or len(dry_mono) == 0:
        return x
    full = {**spatial.ACOUSTIC_SPACES['outdoor_open'], **refl_cfg}
    rl, rr = spatial.synthesize_early_reflections(np.asarray(dry_mono, dtype=np.float32), az, dist, full,
                                                  elevation_deg=el, sr=sr)
    g = 10.0 ** (float(cfg['level_db']) / 20.0) * float(np.clip(dist / max(ref_d, 1e-6), 0.5, 2.0)) ** float(cfg['distance_exp'])
    refl = np.stack([rl, rr], 1).astype(np.float32)
    hpf = float(cfg.get('reflection_hpf_hz', 0.0))
    if wet > 0.0:
        # a recorded part's own room already fills 150-450 Hz: the tap high-pass moves above the measured comb
        # nulls (136/226/317/407 Hz at 3 m) instead of leaving them in (VSCO audit F5)
        hpf = max(hpf, float((wet_cfg or {}).get('reflection_hpf_hz', 0.0)))
        lp = float((wet_cfg or {}).get('reflection_lp_hz', 0.0) or 0.0)
    import dsp
    if hpf > 0.0:                      # a delayed copy of the low end would comb on a small speaker and load the sub rows
        refl = dsp.slope_filter(refl, sr=sr, f=hpf, kind='hp', order=2)
    if lp > 0.0 and lp < sr * 0.45:    # and the top of the taps stays open: the air is the recording's, not the room's
        refl = dsp.slope_filter(refl, sr=sr, f=lp, kind='lp', order=2)
    n = min(len(x), len(refl))
    x[:n] += np.float32(g) * refl[:n]
    return x


def _distance(x, spec, sp, dist, ref_d, damp, min_cut, falloff, sr):
    """What distance does to a source that is not placed by a head filter: air absorption and the 1/r level. The
    same two laws _place applies to a panned stem, for a deliverable that has no directions to place it in."""
    if spec.get('scene_distance_m') is not None:        # a physical scene already propagated itself
        return x
    if dist > ref_d and sp.get('air_absorption', True):
        x = _air_absorb(x, sp, dist, ref_d, damp, min_cut, sr)
    if dist > 1.0:
        x = x * np.float32(_direct_gain(dist, falloff))
    p_db, p_hz = _use_proximity(_spatial_cfg(_mix(), _space()), sp)
    return _proximity(np.asarray(x, dtype=np.float32), dist, ref_d, p_db, p_hz, sr)

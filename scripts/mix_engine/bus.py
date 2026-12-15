"""bus - part of the mixing engine (see scripts/mix_engine/__init__.py)."""
from __future__ import annotations

from scipy import signal
import argparse
import automation
import compute
import json
import mix_schema
import numpy as np
import os
import resources
import soundfile as sf
import sys
from .core import SR, STATE, _context_for, _mix, _space, _space_owned, _space_owned_hook, release_stems
from .dsp_utils import _validate_export, _workers_that_fit, apply_mid_side, duck_gain, fades, finalize_pcm, fit, lufs, reverb_bus, reverb_send_level, trim_tail, true_peak_db, wrap_loop
from .chains import _cache_get, _cache_put, _chain_key, process_chain
from .placement import _place, default_spec, guess_role, owns_room
from . import impact
from .theatrical import _hoa_bus, sympathetic_bed, theatrical_send_gain, theatrical_tone
from .mastering import _master_cfg, master_chain
from .carve import apply_lead_carve, carve_for_lead


def process_stem(name, x, spec, sr=SR, ctx=None):
    """One stem through the chain and then placed for this mix's bus."""
    x = process_chain(name, x, spec, sr, ctx)
    if x.size == 0:
        return x
    x = _place(name, x, spec, _mix(), sr)
    if not np.isfinite(x).all():
        raise ValueError(f'stem "{name}" produced non-finite samples (check its eq/comp/spatial values)')
    return np.asarray(x, dtype=np.float32)


def _biome_sources(name, placed, stem, spec, sr):
    """The separate emitters of a biome environment track for a bus that places sources, or None for any other track."""
    from biome import spatial as biome_spatial
    if not biome_spatial.is_registered(name):
        return None
    return biome_spatial.bus_sources(name, placed, stem, spec, sr)


def _attach_automation(score, specs, stems=None, sr=SR):
    """The score's `automation` lanes through the renderer's tempo map, as `_lanes` on each part's spec: the chain
    reads gain and fx lanes (and they enter the processed-stem cache key with the spec), placement reads pan, the
    send loop reads send. A lane on a part with no stem is reported once and skipped. The score's `modifiers` and
    `macros` (modifiers.py) are added to the lanes here, so everything after reads one curve per setting."""
    STATE['owner_lanes'] = {}
    if not (score.get('automation') or score.get('modifiers') or score.get('macros')):
        return
    bad = automation.problems(score)
    if bad:
        raise ValueError('automation: ' + '; '.join(bad))
    import modifiers
    bad = modifiers.problems(score)
    if bad:
        raise ValueError('modifiers: ' + '; '.join(bad))
    import humanize as hz
    tm = hz.tempo_map_for(score, seed=score.get('seed', 7))     # the clock render_natural played the notes on
    lanes_s = automation.to_seconds(score, tm)
    if score.get('modifiers') or score.get('macros'):
        statics = {nm: {'pan': float(sp.get('pan') or 0.0), '_chain': sp.get('fx') or []} for nm, sp in specs.items()}
        dur = max([len(v) for v in (stems or {}).values()] + [0]) / float(sr)
        lanes_s, notes = modifiers.apply(score, tm, lanes_s, statics, dur, stems=stems, sr=sr)
        for line in notes:
            print(f'  [mix] {line}')
    import params as reg
    owners = {}
    for nm, lanes in lanes_s.items():
        if reg.owner(nm)[0] != 'part':                  # a bus's or the master's lanes: the bus stage and master read them
            owners[nm] = lanes
            continue
        if nm not in specs:
            print(f'  [mix] automation: "{nm}" has lanes but no stem in this mix; skipped')
            continue
        specs[nm]['_lanes'] = lanes
        if lanes.get('pan') and specs[nm].get('spatial'):
            print(f'  [mix] automation: "{nm}" is placed by its spatial block; its pan lane is not played '
                  f'(move a placed part with spatial.trajectory)')
    STATE['automation'] = {nm: sorted(l) for nm, l in lanes_s.items()}
    STATE['owner_lanes'] = owners


def _dialogue_safe_enabled(score, mx):
    """True when film/video delivery or score.delivery asks for dialogue-safe (1-4 kHz controlled) un-ducked stems."""
    deliv = (score or {}).get('delivery') or {}
    if isinstance(deliv, dict) and 'dialogue_safe_stems' in deliv:
        return bool(deliv['dialogue_safe_stems'])
    ds = (mx or {}).get('dialogue_safe') or {}
    if isinstance(ds, dict) and 'enabled' in ds:
        return bool(ds['enabled'])
    return bool(isinstance((score or {}).get('video'), dict) and (score or {})['video'].get('enabled'))


def _apply_speech_band_control(y, sr, dip_db=-3.5, center_hz=2100.0, q=0.85):
    """Gentle 1-4 kHz bell attenuation so music stays clear of dialogue consonants without ducking."""
    if dip_db == 0.0 or y is None or len(y) == 0:
        return y
    import math
    w0 = 2.0 * math.pi * min(float(center_hz), sr * 0.45) / float(sr)
    a = 10.0 ** (float(dip_db) / 40.0)
    al = math.sin(w0) / (2.0 * max(0.1, float(q)))
    cw = math.cos(w0)
    b0, b1, b2 = 1.0 + al * a, -2.0 * cw, 1.0 - al * a
    a0, a1, a2 = 1.0 + al / a, -2.0 * cw, 1.0 - al / a
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)
    arr = np.asarray(y, dtype=np.float64)
    return signal.sosfilt(sos, arr, axis=0).astype(np.float32)


def mix_stems(score, stems, sr=SR, ctx=None, bus=None):
    """Return the pre-master mix (float32).

    `bus` is an object with add(name, signal, spec), add_reverb(signal) and result(); when it is given, every
    finished track signal and the shared reverb return are handed to it instead of being summed to stereo, and its
    result is returned. That is the seam the discrete multichannel renderer uses: every mixing decision stays here,
    and only the summing target changes.
    """
    if not stems:
        raise ValueError('mix_stems needs at least one stem')
    ctx = _context_for(score, ctx)
    mx = _mix()
    # what the piece plays, per track: a dry bank or a recording that carries its room. Logged once per mix, so a
    # hybrid piece says which parts took the recorded path instead of leaving it to be inferred from the sends.
    if not STATE.get('profile_logged'):
        try:
            import part_profile
            _mode, _profs = part_profile.project_modes(score)
            print('  [mix] ' + part_profile.summary(_profs))
            STATE['profile_logged'] = True
        except Exception as _ex:
            print(f'  [mix] part profile not resolved ({_ex}); every part mixes as a dry bank')
    space_name = ctx.space_name or score.get('space') or score.get('room', 'hall')
    n = max(len(v) for v in stems.values())
    specs = {}
    for i, tr in enumerate(score.get('tracks', [])):
        specs[tr.get('name', f'track{i}')] = default_spec(tr)
    for name in stems:                                  # stems with no spec: guess the role
        if name not in specs:
            specs[name] = default_spec(dict(role=guess_role(name)))
    for k, v in (score.get('mix', {}).get('tracks', {}) or {}).items():
        if k in specs:
            specs[k].update(v)

    # Shared acoustic space: when environmental layers are present, acoustic instruments send a little
    # more into the shared room so music and nature are not two unrelated recordings. Preset-gated.
    blend = mix_schema.section(mx, 'space').get('auto_env_blend') or {}
    has_env = any(specs[name].get('role') == 'environment' for name in stems)
    if has_env and blend.get('enabled', True):
        floors = {role: (float(v[0]), str(v[1])) for role, v in (blend.get('floors') or {}).items()}
        for name, sp in specs.items():
            rule = floors.get(sp.get('role'))
            if not rule:
                continue
            floor, key = rule
            if float(sp.get('reverb', 0.0)) < floor:
                sp['reverb'] = float(blend.get(key, floor))

    # Sidechain routing. "legacy" auto-ducks a bed under the first drum track (the behaviour this engine
    # shipped with); "explicit" only ducks what a track asks for; "off" ducks nothing.
    sc_mode = str(((mx.get('sidechain') or {}).get('mode')) or 'legacy').lower()
    drum_track = next((name for name, sp in specs.items() if sp.get('role') == 'drum'), None)
    if sc_mode == 'legacy' and drum_track:
        for name, sp in specs.items():
            if sp.get('role') == 'environment' and not sp.get('duck_by'):
                sp['duck_by'] = drum_track
                sp['duck_db'] = float(sp.get('duck_db', mix_schema.section(mx, 'sidechain')['legacy_env_duck_db']))
    if sc_mode == 'off':
        for sp in specs.values():
            sp.pop('duck_by', None)
    # buses, submix groups, VCAs and the page's sidechain choices: one plan, checked before any audio is touched
    plan = None
    if score.get('buses') or score.get('routing'):
        import render_plan
        plan = render_plan.compile_plan(score, list(specs))
        plan.apply_ducks(specs)                         # an explicit choice on the page wins over the automatic bed duck
        for line in plan.describe():
            print(f'  [mix] bus {line}')

    carve_for_lead(specs, mx)                           # the mix rule: beds make room for the lead
    _attach_automation(score, specs, stems, sr)         # the score's lanes (and modifiers), in seconds, on each part's spec
    dry = np.zeros((n, 2), np.float32)
    send = np.zeros((n, 2), np.float32)
    processed = {}
    own_bus, bus = _hoa_bus(score, bus, sr)
    is_stereo_stage = False
    rig = None
    if own_bus is None and bus is None:
        from .mic_rig import rig_from_score
        rig = rig_from_score(score, mx)                # the score chose a microphone rig: the scoring stage
    if rig is not None:
        from .mic_rig import MicRigBus
        own_bus = bus = MicRigBus(mx, _space(), sr, rig)
        is_stereo_stage = True
        print(f'  [mix] scoring stage: mic rig {rig.get("name")}')
    elif own_bus is None and bus is None and mix_schema.section(mx, 'stereo_stage').get('enabled'):
        from .stereo_stage import StereoStageBus
        own_bus = bus = StereoStageBus(mx, _space(), sr)
        is_stereo_stage = True
    STATE['hoa'] = own_bus is not None and not is_stereo_stage
    STATE['stereo_stage'] = is_stereo_stage
    STATE['own_room'] = {}                         # parts _place gave their own head-filtered room (placement.owns_room)
    STATE['unplaced'] = bool(getattr(bus, 'unplaced', False)) and own_bus is None   # an immersive bus has its own hand-over
    rcfg = mix_schema.section(mx, 'render')
    import compute
    comp = rcfg.get('compute') or {}
    want = (str(comp.get('device') or 'auto').lower(), comp.get('workers'))
    if STATE.get('compute_request') != want:               # resolve once per setting, not once per mix
        compute.configure(*want)
        STATE['compute_request'] = want
    STATE['compute'] = compute.info()
    workers = rcfg.get('mix_workers', 1)
    workers = (os.cpu_count() or 1) if workers == 'auto' else max(1, int(workers))
    workers = _workers_that_fit(workers, n, sr, rcfg)
    cache = STATE.get('cache_dir')
    keys = {}
    if cache:
        try:
            keys = {nm: _chain_key(nm, v, specs[nm], mx, sr, n) for nm, v in stems.items()}
        except Exception as exc:                  # a cache that cannot be keyed is no cache, never a failed render
            print(f'  [mix] processed-stem cache off for this run ({exc})')
            keys = {}

    # a part's effect that takes a key (`sidechain`, routing graph) hears the named part's stem as written; such a part
    # skips the processed-stem cache, whose key does not cover another part's audio
    import render_plan as _rp
    for nm, sp in specs.items():
        names = [k for k in _rp.fx_keys(sp.get('fx')) if k in stems and k != nm]
        if names:
            sp['_sc_keys'] = {k: stems[k] for k in names}
            keys.pop(nm, None)

    def _work(item):
        """One stem: its chain (reused when nothing it reads changed), then its place on this mix's bus.

        The chain is cached and placement is not, so a second format reuses the first one's EQ and dynamics and
        only re-places the stems, and a repeat render after one note fix re-runs only the stems that changed.
        """
        nm, v = item
        _context_for(score, ctx)                  # the context is per thread: this one reads the piece's own
        got = _cache_get(cache, keys.get(nm), nm, n) if keys else None
        hit = got is not None
        x = got if hit else process_chain(nm, v, specs[nm], sr, ctx)
        if not hit and x.size:
            _cache_put(cache, keys.get(nm), nm, x, n)   # before placement: the cache holds the dry chain output,
        y = fit(_place(nm, x, specs[nm], mx, sr), n) if x.size else fit(x, n)   # and _place may work in place
        return nm, y, hit

    try:
        nstems = len(stems)
        if workers > 1 and nstems > 1:
            # One stem per thread. The plugins and the filters release the interpreter lock, the context is
            # per-thread (the worker installs the piece's own), and every stem writes only its own entries in
            # STATE, so the result is the same samples as the serial loop, in the same order.
            from concurrent.futures import ThreadPoolExecutor, as_completed
            done = [None] * nstems
            items = list(stems.items())
            with ThreadPoolExecutor(max_workers=min(workers, nstems)) as pool:
                futs = {pool.submit(_work, it): i for i, it in enumerate(items)}
                finished = 0
                for fut in as_completed(futs):
                    i = futs[fut]
                    nm, y, hit = fut.result()
                    done[i] = (nm, y, hit)
                    finished += 1
                    tag = 'cache' if hit else 'rendered'
                    print(f'  [mix] stem {finished}/{nstems}: {nm} ({tag})', flush=True)
        else:
            done = []
            for i, item in enumerate(stems.items(), 1):
                nm, y, hit = _work(item)
                done.append((nm, y, hit))
                tag = 'cache' if hit else 'rendered'
                print(f'  [mix] stem {i}/{nstems}: {nm} ({tag})', flush=True)
    finally:
        STATE['hoa'] = False
        STATE['unplaced'] = False
    for nm, y, _hit in done:
        processed[nm] = y
    import resources
    resources.release_memory()                  # the stem chains ran on several threads: their freed 64-bit temporaries are still held by the heap
    STATE['cache'] = dict(dir=cache, hits=sum(1 for _n, _y, h in done if h), stems=len(done))
    apply_lead_carve(processed, specs, mx, sr, intent=score.get('mix_intent'))  # the dynamic half of the lead rule, keyed by the lead itself
    ds_active = _dialogue_safe_enabled(score, mx)
    if ds_active:
        ds_cfg = (mx.get('dialogue_safe') or {}) if isinstance(mx.get('dialogue_safe'), dict) else {}
        dip_db = float(ds_cfg.get('dip_db', -3.5))
        center_hz = float(ds_cfg.get('center_hz', 2100.0))
        q_val = float(ds_cfg.get('q', 0.85))
        for _nm, _sp in specs.items():
            if _nm in processed and _sp.get('role') != 'voice':
                processed[_nm] = _apply_speech_band_control(processed[_nm], sr, dip_db=dip_db, center_hz=center_hz, q=q_val)
    # Snapshot un-ducked stem contributions before any voice/dialogue ducking so delivered film stems stay un-ducked
    # and sum cleanly back to the un-ducked music mix.
    unducked_stems = {k: v.copy() for k, v in processed.items()} if ds_active else None
    STATE['processed'] = processed              # what the mix actually plays: the gate measures this
    STATE['specs'] = specs

    # the musical body (first to last note that is not an environment layer)
    bpm = float(score.get('bpm', 90.0))
    beat_dur = 60.0 / bpm
    first_note_s, last_note_s = None, None
    for tr in score.get('tracks', []):
        if tr.get('role') == 'environment' or str(tr.get('instrument', '')).startswith('env:'):
            continue
        for note in tr.get('notes', []):
            t0 = float(note['t']) * beat_dur
            t1 = (float(note['t']) + float(note.get('d', 0.0))) * beat_dur
            if first_note_s is None or t0 < first_note_s:
                first_note_s = t0
            if last_note_s is None or t1 > last_note_s:
                last_note_s = t1

    sc = mix_schema.section(mx, 'sidechain')
    band = tuple(float(v) for v in sc['band_hz'])
    residual = float(sc['residual'])
    timing = sc['timing']
    for name, sp in specs.items():
        src = sp.get('duck_by')
        if not src or src not in processed:
            continue
        is_env = (sp.get('role') == 'environment')
        base = timing['environment'] if is_env else timing['default']
        rel_ms = float(sp.get('release_ms', (sc.get('release_ms') or {}).get(sp.get('role'), base['release_ms'])))
        att_ms = float(sp.get('attack_ms', (sc.get('attack_ms') or {}).get(sp.get('role'), base['attack_ms'])))
        smooth_s = float(sp.get('smooth_s', base['smooth_s']))
        d_gain = duck_gain(processed[src], n, sp.get('duck_db', float(sc['default_duck_db'])), float(sc['threshold']),
                           attack_ms=att_ms, release_ms=rel_ms,
                           lookahead_ms=float(sc['lookahead_ms']), smooth_s=smooth_s, sr=sr)
        if is_env and sc.get('env_plateau', True) and first_note_s is not None and last_note_s is not None \
                and last_note_s > first_note_s:
            # Lock a bed to a steady plateau across the musical body: it should not swell during a
            # two-second instrumental pause mid-piece.
            i_body_start = int(first_note_s * sr)
            i_body_end = min(n, int(last_note_s * sr))
            if i_body_end > i_body_start:
                min_floor = 10.0 ** (float(sp.get('duck_db', float(sc['default_duck_db']))) / 20.0)
                plateau_gain = float(np.percentile(d_gain[i_body_start:i_body_end], float(sc['plateau_percentile'])))
                plateau_gain = max(min_floor, min(plateau_gain, 1.0))
                fade_s = min(float(sc['plateau_fade_max_s']), (last_note_s - first_note_s) * float(sc['plateau_fade_frac']))
                n_fade = int(fade_s * sr)
                if n_fade > 0 and 2 * n_fade < (i_body_end - i_body_start):
                    t = np.linspace(0.0, np.pi, n_fade, dtype=np.float32)
                    cf_in = 0.5 * (1.0 + np.cos(t))
                    cf_out = 0.5 * (1.0 - np.cos(t))
                    d_gain[i_body_start:i_body_start + n_fade] = (
                        d_gain[i_body_start:i_body_start + n_fade] * cf_in + plateau_gain * cf_out)
                    d_gain[i_body_start + n_fade:i_body_end - n_fade] = plateau_gain
                    d_gain[i_body_end - n_fade:i_body_end] = (
                        plateau_gain * cf_in + d_gain[i_body_end - n_fade:i_body_end] * cf_out)
                elif n_fade > 0 and (i_body_start + n_fade) < i_body_end:
                    t = np.linspace(0.0, np.pi, n_fade, dtype=np.float32)
                    cf_in = 0.5 * (1.0 + np.cos(t))
                    cf_out = 0.5 * (1.0 - np.cos(t))
                    d_gain[i_body_start:i_body_start + n_fade] = (
                        d_gain[i_body_start:i_body_start + n_fade] * cf_in + plateau_gain * cf_out)
                    d_gain[i_body_start + n_fade:i_body_end] = plateau_gain
        if sp.get('role') in sc['band_roles'] and not sp.get('duck_full_band'):
            # only the band the lead lives in takes the whole duck; the rest follows at `residual` of it.
            # mid*d + (x - mid)*d**residual == x*res + mid*(d - res), written in place: the placed stem becomes
            # the result, so a ducked track costs two full-length curves instead of four temporaries plus an output.
            x_ = processed[name]
            sos_b = signal.butter(2, [band[0], band[1]], btype='band', fs=sr, output='sos')
            mid = signal.sosfiltfilt(sos_b, x_, axis=0).astype(np.float32)
            res = np.power(d_gain, residual)
            x_ *= res[:, None]
            mid *= (d_gain - res)[:, None]
            x_ += mid
            processed[name] = x_
        else:
            processed[name] *= d_gain[:, None]

    from voice_engine import mixing as voice_mixing       # music under a recorded voice (voice presets' `duck`)
    STATE.pop('voice_duck', None)
    voice_mixing.duck(score, processed, sr, STATE)
    impact.apply_dip(score, processed, specs, mx, sr)      # before the sends: a dipped track takes its reverb with it
    bed = sympathetic_bed(score, processed, specs, mx, sr)
    if bed is not None:
        bed = fit(bed, n)
        if bus is not None:
            bed_spec = default_spec(dict(role='pad'))
            if (mx.get('sympathetic_resonance') or {}).get('spatial'):
                bed_spec['spatial'] = dict(mx['sympathetic_resonance']['spatial'])
            bus.add('sympathetic_resonance', bed, bed_spec)
        else:
            dry += bed
    th = mix_schema.section(mx, 'theatrical')
    detail_gain = None
    if th.get('enabled') and bus is None:
        dry_ref = np.zeros((n, 2), np.float32)
        for y in processed.values():
            dry_ref[:min(len(y), n)] += y[:min(len(y), n)]
        detail_gain = theatrical_send_gain(dry_ref, sr, th)
    routed = plan is not None and plan.active
    pre_fader = {}
    if routed:
        # a VCA moves its members' faders: the part, its shared room send and its sends after the fader all follow it.
        # A send before the fader takes the part as it was before its level (and the VCA): the static level is
        # divided back out; the level lane is not, so a pre send still follows a written fade.
        for name in list(processed):
            if any(pre for _b, _l, pre in plan.tracks.get(name, {}).get('sends', ())):
                lin = 10.0 ** (float(specs[name].get('gain_db', 0.0)) / 20.0)
                pre_fader[name] = processed[name] * np.float32(1.0 / max(lin, 1e-4))
            g = plan.vca_gain(name)
            if g != 1.0:
                processed[name] = processed[name] * np.float32(g)
            for v in plan.tracks.get(name, {}).get('vcas', ()):   # a VCA's level and mute lanes move every member
                vg = render_plan.lane_gain((STATE.get('owner_lanes') or {}).get('bus:' + v), len(processed[name]), sr)
                if vg is not None:
                    processed[name] = processed[name] * vg[:, None]
    law = _space().get('distance', {}).get('pre_delay_law') if _space_owned_hook(_space()) else None
    STATE['sends'] = {}
    for name, y in processed.items():
        if bus is not None:
            placed = _biome_sources(name, y, stems.get(name), specs[name], sr)
            if placed:                                      # an environment track written as a biome: its emitters, not its stereo fold
                for ename, ey, espec in placed:
                    bus.add(ename, ey, espec)
            elif routed:                                # an immersive bus places each part itself: the groups' levels fold in
                g = plan.submix_gain(name)
                bus.add(name, y * np.float32(g) if g != 1.0 else y, specs[name])
            else:
                bus.add(name, y, specs[name])
        elif not routed:                                # routed parts reach the master through the plan below
            dry += y
        # a part with its own head-filtered reflections and late field (the headphone route) is not sent to the
        # shared room as well: two rooms on one source read as a smeared, doubled space
        send_level = 0.0 if owns_room(name) else reverb_send_level(specs[name], mx, _space())
        STATE['sends'][name] = send_level
        ys = y * send_level
        lane = (specs[name].get('_lanes') or {}).get('send')
        if lane:                                        # the score opens or dries this part's room over time
            ys = ys * automation.sample_curve(lane, len(ys), sr)[:, None]
        pre = _space().get('predelay_ms_by_role') or {}
        if pre:
            ms = float(pre.get(specs[name].get('role'), pre.get('default', 0.0)) or 0.0)
            if ms > 0:
                k = int(ms * sr / 1000.0)
                if k > 0:
                    ys = np.pad(ys, ((k, 0), (0, 0)))[:len(ys)]   # pre-delay on the send, never the dry path
        if detail_gain is not None:
            ys = ys * detail_gain[:len(ys), None]
        sp_ = specs[name].get('spatial')
        if law and sp_:
            k = int(float(np.clip(law['base_ms'] - law['per_m'] * float(sp_.get('distance', 1.5)), 0.0,
                                  law['max_ms'])) * sr / 1000.0)
            if k > 0:
                ys = np.pad(ys, ((k, 0), (0, 0)))[:len(ys)]
        send += ys
    if routed:
        owner_lanes = STATE.get('owner_lanes') or {}

        def _process_bus(b, x, key_of=None):
            if b['kind'] == 'aux' and b.get('room'):
                x = reverb_bus(x, b['room'], sr)[:len(x)]
            if b.get('fx') and (bus is None or b['kind'] == 'aux'):
                import fx_engine, zlib
                fxc = b['fx']
                bl = owner_lanes.get('bus:' + b['name']) or {}
                if any(k.startswith('fx.') for k in bl):       # the score moves a bus effect over the piece
                    fxc, bad = automation.fx_chain_with_lanes(fxc, bl, len(x) / float(sr))
                    if bad:
                        raise ValueError(f'bus "{b["name"]}" automation: ' + '; '.join(bad))
                x = fx_engine.apply(x, sr, fxc, seed=zlib.crc32(('bus:' + b['name']).encode('utf-8')), keys=key_of)
            return x
        run_lanes = dict(bus={k[len('bus:'):]: v for k, v in owner_lanes.items() if k.startswith('bus:')},
                         send={nm: {k[len('send.'):]: v for k, v in (specs[nm].get('_lanes') or {}).items()
                                    if k.startswith('send.')} for nm in specs})
        # stereo: every part through its submix and sends into the master. Immersive: the parts are already placed,
        # so only the aux returns are added, as the shared room's return is, at the level of the groups after them;
        # a submix's effects need its parts in one stereo signal, which an immersive bus never has, so they are skipped
        _master, outs = render_plan.run(plan, processed, n, pre_of=pre_fader.get, process_bus=_process_bus,
                                        master=dry if bus is None else None, lanes=run_lanes, sr=sr)
        if bus is None:
            dry = _master
        else:
            for bname, y in outs.items():
                if plan.buses[bname]['kind'] == 'aux' and y.any():
                    bus.add_reverb(y * np.float32(plan.bus_out_gain(bname)))
            skipped = [b for b, v in plan.buses.items() if v['kind'] == 'submix' and v.get('fx')]
            if skipped:
                print(f'  [mix] the effects on {", ".join(skipped)} are left out of the immersive mix (a group effect needs a stereo group)')
        STATE['buses'] = {b: round(float(np.sqrt(np.mean(np.square(y)))), 6) if y.size else 0.0 for b, y in outs.items()}
        del outs
        pre_fader.clear()
    room = _space() if _space().get('room') else score.get('room', 'hall')
    if space_name != 'none' and send.any():
        ret = reverb_bus(send, room, sr) * float(score.get('mix', {}).get('reverb_return', 1.0))
        if bus is not None:
            bus.add_reverb(ret)
        else:
            total = len(ret)
            if total > len(dry):                 # grow the bus in place: a second full-length buffer is a copy
                dry = np.pad(dry, ((0, total - len(dry)), (0, 0)))
            dry[:total] += ret
            mix = dry
    else:
        mix = dry
    if th.get('enabled') and bus is None:
        out = theatrical_tone(mix, sr, th)
        mix = out
    else:
        out = bus.result() if bus is not None else mix
    if unducked_stems is not None and bus is None:
        u_dry = np.zeros((n, 2), np.float32)
        u_send = np.zeros((n, 2), np.float32)
        delivered = {}
        for _nm, _uy in unducked_stems.items():
            _len = min(len(_uy), n)
            _buf = np.zeros((n, 2), np.float32)
            _buf[:_len] = _uy[:_len]
            delivered[_nm] = _buf
            u_dry += _buf
            _sl = reverb_send_level(specs[_nm], mx, _space())
            u_send += _buf * _sl
        if space_name != 'none' and u_send.any():
            u_ret = reverb_bus(u_send, room, sr) * float(score.get('mix', {}).get('reverb_return', 1.0))
            _rlen = min(len(u_ret), n)
            _rbuf = np.zeros((n, 2), np.float32)
            _rbuf[:_rlen] = u_ret[:_rlen]
            delivered['reverb_return'] = _rbuf
            u_mix = u_dry + _rbuf
        else:
            u_mix = u_dry
        STATE['delivered_stems'] = delivered
        STATE['unducked_mix'] = u_mix
    else:
        STATE.pop('delivered_stems', None)
        STATE.pop('unducked_mix', None)
    # a mix bus can collect a slow drift from summed low beds and reverbs; DC-block it once, below hearing
    if getattr(out, 'ndim', 1) == 2 and len(out):
        sos = signal.butter(2, 30.0, btype='high', fs=sr, output='sos')   # sub-38 Hz only wanders the block mean; nothing musical lives there
        out = signal.sosfilt(sos, out, axis=0).astype(np.float32)
    return out


def mix_and_master(score, stems, out_path, master=True, sr=None, report=True, ctx=None, diagnose=False):
    if not stems:
        raise ValueError('mix_and_master needs at least one stem')
    if sr is None:
        try:
            import render_natural as _rn
            sr = _rn.resolve_sample_rate(score)
        except Exception:
            sr = SR
    sr = int(sr)
    ctx = _context_for(score, ctx)
    release_stems()                 # a previous piece's stems must not accumulate in one process
    print(f'  [mix] phase 1/4: mix_stems ({len(stems)} stems)...', flush=True)
    mix = mix_stems(score, stems, sr, ctx)
    print(f'  [mix] phase 1/4 done: {len(mix)/sr:.1f}s of mix', flush=True)
    print(f'  [mix] phase 2/4: trim_tail / loop handling...', flush=True)
    loop = score.get('loop_seconds')
    duration = score.get('duration_s') or (score.get('master') or {}).get('duration_s')
    if loop:
        mix = wrap_loop(mix, loop, sr)
    elif duration:
        # A fixed-length cue (a 60 s theme, an ad, a loop that must end on its last bar): the room tail is cut at the
        # written length and the end fade below does the release. Without this, trim_tail follows a long reverb past
        # the written duration (measured: a 60 s cue with a 2.6 s room rendered 70.5 s).
        n = int(round(float(duration) * sr))
        if len(mix) < n:
            mix = np.pad(mix, ((0, n - len(mix)), (0, 0)))
        else:
            mix = mix[:n]
    else:
        mix = trim_tail(mix, sr)
    m = dict(score.get('master', {}))
    m['_registers'] = list(((score.get('intent') or {}).get('registers')) or [])      # _master_cfg levels an unprofiled master to its register
    m['_rests'] = score.get('declared_rests')                      # master_chain dips the room under the sheet's declared rests
    m['_sections'] = (score.get('plan') or {}).get('sections')       # master_chain reads it for section_levels and drops it
    if master:
        print(f'  [mix] phase 3/4: master_chain (tone, glue, limiter, loudness)...', flush=True)
    ml = (STATE.get('owner_lanes') or {}).get('master') or {}
    if ml.get('gain_db'):                       # the master level lane: a fader before the mastering chain
        mix = mix * automation.gain_curve(ml['gain_db'], len(mix), sr)[:, None]
    out = master_chain(mix, m, sr, ctx) if master else mix
    if not loop:
        out = fades(out, sr, fout=float(_master_cfg(m, _mix()).get('fade_out', 0.6)))
    if not np.isfinite(out).all():
        raise ValueError('the master produced non-finite samples')
    # Optional mid/side processing
    mm_cfg = _mix().get('mastering') or {}
    mid_gain = float(mm_cfg.get('mid_gain', 1.0))
    side_gain = float(mm_cfg.get('side_gain', 1.0))
    if mid_gain != 1.0 or side_gain != 1.0:
        out = apply_mid_side(out, mid_gain=mid_gain, side_gain=side_gain)
    over = int(np.sum(np.abs(out) >= 1.0))         # the no-master path clipped without ever saying so
    if over:
        sys.stderr.write(f'[export] {over} samples above full scale before the write (master skipped); '
                         f'the file is hard-clipped there\n')
    ceiling_db = None
    if master:             # the ceiling the master chain aimed at, less the write guard, so the written file stays under it
        ceiling_db = (float(_master_cfg(m, _mix()).get('true_peak', -1.5))
                      - float(mix_schema.section(_mix(), 'mastering')['true_peak_write_guard_db']))
    print(f'  [mix] phase 4/4: finalize_pcm + write ({out_path})...', flush=True)
    out, dtype_subtype = finalize_pcm(out, sr, mm_cfg, ceiling_db=ceiling_db)
    deliv_cfg = (score.get('delivery') or {}) if isinstance(score.get('delivery'), dict) else {}
    use_bwf = bool(deliv_cfg.get('bwf_timecode') or (isinstance(score.get('video'), dict) and score['video'].get('enabled'))
                   or (sr == 48000 and dtype_subtype == 'PCM_24'))
    if use_bwf:
        import bwf
        time_ref = int(deliv_cfg.get('time_reference', 0) or 0)
        if not time_ref and deliv_cfg.get('timecode'):
            time_ref = bwf.timecode_to_samples(deliv_cfg['timecode'], float(deliv_cfg.get('fps', 25.0)), sr)
        bwf.write_bwf(out_path, out, sr=sr, bit_depth=24 if dtype_subtype == 'PCM_24' else 16,
                      time_reference=time_ref, description=str(score.get('title') or ''))
    else:
        sf.write(out_path, out, sr, subtype=dtype_subtype)
    mm = _mix().get('mastering') or {}
    if master and mm.get('validate_export', True):
        master_tp = (STATE.get('master') or {}).get('true_peak')
        rep = _validate_export(out_path, sr, len(out) / sr,
                               ceiling=float(_master_cfg(m, _mix()).get('true_peak', -1.5)),
                               true_peak=master_tp)
        STATE['export'] = rep
        if rep['problems']:
            for p in rep['problems']:
                sys.stderr.write(f'[export] {p}\n')
    elif not master:
        STATE['export'] = {'path': out_path, 'clipped_samples': over,
                           'peak_db': float(20 * np.log10(np.abs(out).max() + 1e-12)),
                           'problems': [f'{over} samples above full scale'] if over else []}
    if diagnose:
        import mix_diagnostics
        STATE['diagnostics'] = mix_diagnostics.analyse(score, STATE.get('processed') or stems,
                                                      mix=_mix(), master=STATE.get('master'), sr=sr)
    if report:
        meas = STATE.get('master') if out is not None else None
        tp_txt = (f'{float(meas["true_peak"]):.2f}' if meas and meas.get('true_peak') is not None
                  else f'{true_peak_db(out, sr):.2f}')
        line = f'wrote {out_path}  {len(out)/sr:.1f}s  LUFS {lufs(out, sr):.1f}  true-peak {tp_txt} dBTP'
        if meas:
            line += (f'  crest {meas["crest"]:.1f} dB  LRA {meas["lra"]:.1f} LU  '
                     f'mono {meas["mono_fold"]:+.1f} dB')
        print(line)
    return out


def main():
    ap = argparse.ArgumentParser(description='Mix a folder of stem WAVs (any source) and master it.')
    ap.add_argument('stems_dir')
    ap.add_argument('--mix', default=None, help='JSON: {"tracks":[{"name","role","gain_db","pan","reverb",...}],'
                                                '"room":"hall","master":{...}}')
    ap.add_argument('--out', default='mixed.wav')
    ap.add_argument('--diagnose', action='store_true', help='print the mixing diagnostics table')
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args()
    import cli_util
    cli_util.require_dir(a.stems_dir, 'stems folder')
    cli_util.require_file(a.mix, 'mix spec')
    files = sorted(f for f in os.listdir(a.stems_dir) if f.lower().endswith('.wav'))
    stems = {os.path.splitext(f)[0]: sf.read(os.path.join(a.stems_dir, f), always_2d=True)[0].astype(np.float32)
             for f in files}
    cfg = json.load(open(a.mix, encoding='utf-8')) if a.mix else {}
    tracks = cfg.get('tracks') or [{'name': k, 'role': 'chord'} for k in stems]
    cfg['tracks'] = tracks
    mix_and_master(cfg, stems, a.out, report=not a.quiet, diagnose=a.diagnose)
    if a.diagnose:
        import mix_diagnostics
        for lvl, name, detail in STATE.get('diagnostics') or []:
            print(f'{lvl:6s} {name:22s} {detail}')

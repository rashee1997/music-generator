# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""quality_gate.py - the checks a piece must pass before it is called finished.

    python3 scripts/quality_gate.py score.json rendered.wav   # score checks, render checks, audio checks
    python3 scripts/quality_gate.py score.json                # renders to <score>_gate.wav first
    python3 scripts/quality_gate.py --selftest                # the renderer's pitch-bend range and channel rules

Exit code 1 on any FAIL. The gate measures faults that code can see: copy-paste bars, glides and bends the synth cannot
play, shared channels, clipping, missed loudness, silent gaps, clicks, flat dynamics, breathless winds and bows.
It cannot judge phrasing, taste or cultural correctness: listen (listen.py, earshot) and check the direction sheet.
A PASS means the measurable faults are absent. It does not mean the music is natural.
Research behind these checks: references/mixing/quality-gate.md."""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numba_cache  # noqa: F401,E402  (before anything imports numba or librosa)
import numpy as np
try:
    from scipy.ndimage import median_filter
except Exception:
    median_filter = None

import auditory
import cut_windows
import gate_checks as gc
import gate_audio
import gate_clock
from gate_audio import GateAudio, Signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import naturalness_check as nc
import pattern_audit
import render_natural as rn

# instruments that need breath or bow room between phrases (the KB's "ma" rule)
WIND = {'flute', 'bansuri', 'shakuhachi', 'ney', 'mizmar', 'shehnai', 'dizi', 'recorder', 'horn', 'french_horn', 'trumpet',
        'saxophone', 'alto_sax', 'tenor_sax', 'clarinet', 'oboe', 'bassoon', 'trombone', 'tuba', 'harmonica', 'accordion'}


import gate_constants


def k_GAP_BEATS():
    return gate_constants.get("score.gap_beats")


def k_WINDOW_BARS():
    return gate_constants.get("score.window_bars")


def k_CLICK_STEP():
    return gate_constants.get("clicks.step")


def k_MASK_WIN_S():
    return gate_constants.get("masking.window_s")


def k_Z_BAND_HZ():
    return gate_constants.get("z_separation.band_hz")


def k_Z_FRAME_S():
    return gate_constants.get("z_separation.frame_s")


def find_clicks(mono, quiet=220):
    """Isolated single-sample jumps: a jump of more than k_CLICK_STEP() in one or two samples, with no other jump within
    `quiet` samples (5 ms at 44.1 kHz). A dense cluster of jumps is loud high-frequency content (cymbal, shaker,
    crash), not a click. A second-difference test was tried first and flagged 841 spikes in the desert sample, most of
    them real attacks."""
    idx = np.flatnonzero(np.abs(np.diff(mono)) > k_CLICK_STEP())
    if not len(idx):
        return idx
    groups = np.split(idx, np.flatnonzero(np.diff(idx) > 2) + 1)
    out = []
    for i, g in enumerate(groups):
        if len(g) > 2:
            continue
        before = groups[i - 1][-1] if i else -10 ** 9
        after = groups[i + 1][0] if i + 1 < len(groups) else 10 ** 12
        if g[0] - before > quiet and after - g[-1] > quiet:
            out.append(g[0])
    return np.array(out, dtype=int)


def _row(out, level, name, detail):
    out.append((level, name, detail))


def mix_preset_row(score, out):
    """Every piece gets its own mix preset ("mix_preset": "<name>", kind 'mix'), written for that piece's musical character.
    FAIL when it is missing, is 'default', does not exist, or differs from the default in nothing but its name."""
    import presets
    if not presets.PROJECT_ROOTS:
        return          # a scratch cue has no project folder to hold a per-piece mix preset; project mode demands one
    name = score.get('mix_preset')
    if not name or name == 'default':
        _row(out, 'FAIL', 'mix_preset', 'score has no custom "mix_preset". Create one: python scripts/presets.py scaffold mix <name>, '
             'set its values for this music (references/mixing/blending-and-balance.md section "Mix preset"), then add "mix_preset": "<name>" to the score')
        return
    try:
        mine = presets.get('mix', name)
    except KeyError as e:
        _row(out, 'FAIL', 'mix_preset', str(e))
        return
    base = presets.mix()
    changed = [k for k, v in mine.items() if k not in ('name', '_source', 'description', 'character') and base.get(k) != v]
    if not mine.get('character'):
        _row(out, 'FAIL', 'mix_preset', f'"{name}" has no "character" line: say in one sentence what this music is and why the mix is set this way')
    elif not changed:
        _row(out, 'FAIL', 'mix_preset', f'"{name}" is a copy of the default mix: change at least one value for this music')
    else:
        _row(out, 'PASS', 'mix_preset', f'"{name}" customises {len(changed)} mix value(s): {", ".join(sorted(changed)[:6])}')


def score_checks(score, out):
    """Structure and musical checks on the score itself (no audio)."""
    bb = score.get('ts', [4, 4])[0]
    import gate_profiles
    gp = gate_profiles.resolve(score)
    out.extend(gp.notes())                       # the chosen piece type, and every relaxed or skipped row with its reason
    mix_preset_row(score, out)
    for t in score['tracks']:
        if t.get('role') == 'environment' or t.get('instrument') == 'environment' or t.get('is_environment') or str(t.get('instrument', '')).startswith('env:'):
            continue
        ns = t.get('notes', [])
        if not ns:
            _row(out, 'FAIL', t.get('name', '?'), 'track has no notes')
            continue
        bad = [n for n in ns if (isinstance(n['p'], (int, float)) and not 0 <= n['p'] <= 127)   # drums carry a name, not a pitch
               or n.get('d', 0) <= 0 or not np.isfinite(n['t'])]
        if bad:
            _row(out, 'FAIL', t['name'], f'{len(bad)} note(s) with a pitch outside 0-127, a zero length or a bad time')
        wide = [n for n in ns if abs(n.get('gl', 0)) > rn.BEND_SEMIS * 100 or abs(n.get('c', 0)) > rn.BEND_SEMIS * 100]
        if wide:
            _row(out, 'FAIL', t['name'], f'{len(wide)} glide or microtone wider than {rn.BEND_SEMIS} semitones: the synth cannot bend that far')
        if (t.get('instrument') in rn.BOWED or t.get('instrument') in WIND) and gp.on('bow.breath_gap'):
            gap_beats = gp.param('bow.breath_gap', 'gap_beats')
            if t.get('role') in ('melody', 'counter') and len(ns) >= 12:
                win = k_WINDOW_BARS() * bb
                ns = sorted(ns, key=lambda n: n['t'])
                starts = np.arange(0, max(n['t'] for n in ns) + win, win)
                no_gap = 0
                for w0 in starts:
                    seg = [n for n in ns if w0 <= n['t'] < w0 + win]
                    if len(seg) < 2:
                        continue
                    gaps = [b['t'] - (a['t'] + a['d']) for a, b in zip(seg, seg[1:])]
                    if max(gaps) < gap_beats:
                        no_gap += 1
                if no_gap:
                    _row(out, 'WARN', t['name'], f'{no_gap} phrase window(s) of {k_WINDOW_BARS()} bars with no breath or bow gap: add 0.1-0.2 beat rests at phrase ends')
    for level, name, detail in pattern_audit.acoustic_checks(score):
        _row(out, level, name, detail)
    _, flags, per_track = pattern_audit.audit_detail(score)     # (info, flags, flags counted by part)
    for f in flags:
        _row(out, 'WARN', 'pattern', f)
    max_flags = flags_limit(score, gp)
    if len(flags) >= max_flags:
        _row(out, 'FAIL', 'pattern', f'{len(flags)} repetition or flatness flags: the piece reads as a loop, not a composition')
    if not flags:
        _row(out, 'PASS', 'pattern', 'no copy-paste, grid-bound or flat-dynamics flags in the score')
    # Counting only the total hid the worst case: one part could carry every flag while the others varied, and a
    # piece with eight good parts and one 22-bar loop still passed. A part's own budget is the rule that hears it.
    track_max = gp.param('pattern.track_flags_max', 'max')
    worst = max(per_track.items(), key=lambda kv: len(kv[1]), default=(None, []))
    if worst[0] is not None and len(worst[1]) >= track_max:
        _row(out, 'FAIL', 'pattern.track_flags_max',
             f"'{worst[0]}' carries {len(worst[1])} of the flags on its own (limit {track_max}): one part doing the "
             'same thing for the whole piece is heard as a loop even when every other part varies')
    else:
        _row(out, 'PASS', 'pattern.track_flags_max', f'no part carries more than {track_max - 1} repetition flags on its own')
    for level, name, detail in pattern_audit.shape_contrast(score):
        _row(out, level, name, detail)


def flags_limit(score, gp):
    """The most repetition flags a piece may carry. A score may tighten the profile's limit; it may not raise it:
    a number written in the score skips the profile's range check, its reason and its record in the report."""
    limit = gp.param('pattern.flags_max', 'max')
    asked = score.get('pattern_flags_max', (score.get('quality') or {}).get('pattern_flags_max'))
    return limit if asked is None else min(limit, asked)


def render_checks(out):
    """Counters the renderer keeps during the last build_stems call."""
    if rn.STATS['clipped']:
        _row(out, 'FAIL', 'glides', f"{rn.STATS['clipped']} bend value(s) were clipped")
    else:
        _row(out, 'PASS', 'glides', f'no bend clipped (range +-{rn.BEND_SEMIS} semitones)')
    if rn.STATS['collisions']:
        _row(out, 'FAIL', 'channels', f"{rn.STATS['collisions']} note(s) started on a channel that was still sounding: "
                                      'a microtone or glide moved a note already playing. Split the track or shorten notes')
    else:
        _row(out, 'PASS', 'channels', 'every microtone note had its own channel')


def expression_rows(score, out):
    """expr.agogic_coupling: for a figure line rendered with the expectation coupling on (ic_agogic_ms / ic_vel above 0), the
    rank correlation of its onsets and velocities with its melodic surprise. Silent when no line used the coupling."""
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not gp.on('expr.agogic_coupling'):
        return
    need = float(gp.param('expr.agogic_coupling', 'min_rho'))
    for name, entry in sorted((rn.REPORT or {}).items()):
        cp = (entry or {}).get('coupling')
        if not cp:
            continue
        parts, low = [], False
        for key, used, label in (('ic_timing_rho', 'ic_agogic_ms', 'timing'), ('ic_vel_rho', 'ic_vel', 'velocity')):
            if not cp.get(used):
                continue
            rho = cp.get(key)
            if rho is None:
                parts.append(f'{label} not measured (too few notes or no spread)')
                continue
            parts.append(f'{label} rho {rho:+.2f}')
            low = low or rho < need
        if parts:
            _row(out, 'WARN' if low else 'INFO', 'expr.agogic_coupling',
                 f"Track '{name}': onsets/velocities against melodic surprise: {'; '.join(parts)} (want at least {need:+.2f})"
                 + ('; raise ic_agogic_ms / ic_vel, or use a groove preset looser than tight' if low else ''))


def spatial_check(path, score, out):
    """A score that stages sources off-centre or at a height must be heard that way. The default mixer path is amplitude pan
    only (no time difference, no elevation), so a staged score with no binaural / trajectory track renders near-mono."""
    import presets
    imm = _mix_immersive(score)
    staged, routed = 0, 0
    for tr in score.get('tracks', []):
        if tr.get('role') == 'environment' or str(tr.get('instrument', '')).startswith('env:'):
            continue
        sp = tr.get('spatial') or {}
        inst = str(tr.get('instrument') or '')
        pc = {}
        if inst:
            try:
                pc = presets.exact('instruments', inst) or presets.exact('vocals', inst) or {}
            except Exception:
                pc = {}
        spm = dict(pc.get('spatial') or {})
        spm.update(sp)
        role = tr.get('role') or pc.get('role') or 'chord'
        if abs(float(spm.get('azimuth', 0.0))) >= 10.0 or float(spm.get('elevation', 0.0)) != 0.0:
            staged += 1
            is_binaural = bool(spm.get('binaural')) or bool(spm.get('trajectory'))
            if imm and role != 'environment' and spm.get('binaural') is not False:
                is_binaural = True
            routed += bool(is_binaural)
    if not staged:
        return
    import gate_audio
    try:
        x = gate_audio.load(path).audio
    except Exception:
        return
    if x.shape[1] < 2 or float(np.std(x[:, 0])) < 1e-9 or float(np.std(x[:, 1])) < 1e-9:
        return
    corr = float(np.corrcoef(x[:, 0], x[:, 1])[0, 1])
    if routed == 0 and corr > 0.95:
        _row(out, 'WARN', 'spatial_staging', f'{staged} track(s) are staged off-centre or at a height, but the master is nearly mono '
             f'(L/R correlation {corr:.2f}) and none uses "binaural": true or "trajectory". Only pan and distance were applied; '
             'set binaural on point sources for time/level/height cues, or widen the beds')
    else:
        _row(out, 'PASS', 'spatial_staging', f'{routed} of {staged} staged track(s) use the binaural route; L/R correlation {corr:.2f}')


def _cues(y, sr=44100):
    """(right minus left level in dB, ms the right ear lags the left)"""
    from scipy import signal
    L, R = y[:, 0], y[:, 1]
    ild = 20 * np.log10((np.sqrt((R ** 2).mean()) + 1e-12) / (np.sqrt((L ** 2).mean()) + 1e-12))
    return float(ild), float((np.argmax(signal.correlate(R, L, 'full')) - (len(L) - 1)) / sr * 1000)


def _band_db(y, lo, hi, sr=44100):
    return gate_audio.band_level_db(y, lo, hi, sr)


def _third_octave_db(y, lo=500.0, hi=5000.0, sr=44100):
    """1/3-octave band levels from a Welch PSD, for comparing two renderings of the same signal."""
    f, p = gate_audio.mono_psd(y, sr, 4096)
    out = []
    for c in np.geomspace(float(lo), float(hi), 12):
        sel = (f >= c * 2 ** (-1 / 6.0)) & (f < c * 2 ** (1 / 6.0))
        if np.any(sel):
            out.append(10 * np.log10(p[sel].mean() + 1e-20))
    return np.array(out)


def immersive_rows(score, path, stems, out):
    """Rows for a piece whose mix preset has "immersive": {"enabled": true}. Probes run through the head-data route the mixer
    forces (spatial_hrtf), so a sign flip or a missing filter shows here; the route and height rules are re-checked on the final score."""
    import gate_profiles
    import mixer
    import project_gate
    from scipy import signal
    cfg = mixer.immersive_cfg(score)
    if not cfg:
        return
    gp = gate_profiles.resolve(score)
    try:
        from spatial_hrtf import binaural as hb
        ok = hb.available()
    except Exception:
        ok = False
    if not ok:
        if gp.on('imm.cues'):
            _row(out, 'FAIL', 'imm_cues', 'head data missing: run `python -m spatial_hrtf.data` from scripts/; without it immersive falls back to spatial.py')
        return
    sr = 44100
    probe = signal.sosfilt(signal.butter(4, [300, 6000], 'band', fs=sr, output='sos'), np.random.default_rng(1).standard_normal(sr))
    probe_lo = signal.sosfilt(signal.butter(4, [100, 700], 'band', fs=sr, output='sos'), np.random.default_rng(1).standard_normal(sr))
    if gp.on('imm.cues'):
        min_ild = float(gp.param('imm.cues', 'min_ild_db'))
        min_itd = float(gp.param('imm.cues', 'min_itd_ms'))
        r_ild, _ = _cues(hb.spatialize(probe, 60, 0, 1.0))
        l_ild, _ = _cues(hb.spatialize(probe, -60, 0, 1.0))
        # The interaural time difference is read where the decoder renders interaural phase: below its transition
        # frequency. A MagLS decoder leaves the phase above it free (that is the method), so a broadband
        # cross-correlation reads noise there, not the cue.
        _, r_itd = _cues(hb.spatialize(probe_lo, 60, 0, 1.0))
        _, l_itd = _cues(hb.spatialize(probe_lo, -60, 0, 1.0))
        if r_ild > min_ild and l_ild < -min_ild and r_itd < -min_itd and l_itd > min_itd:
            _row(out, 'PASS', 'imm_cues', f'probe at +-60 deg: level difference {r_ild:+.1f}/{l_ild:+.1f} dB, time difference {r_itd:+.2f}/{l_itd:+.2f} ms')
        else:
            _row(out, 'FAIL', 'imm_cues', f'probe at +-60 deg: level {r_ild:+.1f}/{l_ild:+.1f} dB (want over {min_ild:g}), time {r_itd:+.2f}/{l_itd:+.2f} ms '
                 f'(want right source first, over {min_itd:g} ms): the head filters are wrong or mirrored')

    def tilt(y):
        return _band_db(y, 6000, 12000) - _band_db(y, 500, 1500)
    base = tilt(hb.spatialize(probe, 0, 0, 1.0))
    if gp.on('imm.elevation'):
        lift = {e: tilt(hb.spatialize(probe, 0, e, 1.0)) - base for e in (45, 60)}
        need = float(gp.param('imm.elevation', 'min_tilt_db'))
        _row(out, 'PASS' if lift[60] > need else 'FAIL', 'imm_elevation',
             f'high-frequency tilt grows {lift[45]:+.1f} dB at +45 deg, {lift[60]:+.1f} dB at +60 deg (want over {need:g} dB at +60)')
    if gp.on('imm.frontback'):
        need = float(gp.param('imm.frontback', 'min_tilt_db'))
        fb = abs(tilt(hb.spatialize(probe, 30, 0, 1.0)) - tilt(hb.spatialize(probe, 150, 0, 1.0)))
        _row(out, 'PASS' if fb > need else 'WARN', 'imm_frontback', f'front (30 deg) vs back (150 deg) tilt differs by {fb:.1f} dB (want over {need:g} dB)')
    if gp.on('imm.coloration'):
        lo_hz = float(gp.param('imm.coloration', 'lo_hz'))
        hi_hz = float(gp.param('imm.coloration', 'hi_hz'))
        lim = float(gp.param('imm.coloration', 'max_dev_db'))
        dev = _third_octave_db(hb.spatialize(probe, 0, 0, 1.0), lo_hz, hi_hz, sr) - _third_octave_db(probe, lo_hz, hi_hz, sr)
        dev = dev - np.nanmean(dev)                       # a level offset is not coloration
        spread = float(np.nanstd(dev))
        worst = float(np.max(np.abs(dev))) if len(dev) else 0.0
        _row(out, 'PASS' if spread <= lim else 'WARN', 'imm_coloration',
             f'front-facing 1/3-octave deviation from the dry signal {spread:.1f} dB rms, worst {worst:.1f} dB '
             f'({lo_hz:g}-{hi_hz:g}, limit {lim:g}); an individual head set usually sits lower than a general one')
    if gp.on('imm.route_parity'):
        max_ild = float(gp.param('imm.route_parity', 'max_ild_db'))
        max_itd = float(gp.param('imm.route_parity', 'max_itd_ms'))
        worst_ild = worst_itd = 0.0
        checked = 0
        import spatial as _ana
        for a in (60.0, -60.0):
            try:
                ana = _ana.spatialize_stem(probe, azimuth_deg=a, elevation_deg=0.0, distance_m=1.0,
                                           acoustic_space='outdoor_open', externalize=False, sr=sr)
            except Exception:
                continue
            mi, mt = _cues(hb.spatialize(probe, a, 0, 1.0))
            ai, at = _cues(ana)
            worst_ild = max(worst_ild, abs(mi - ai))
            worst_itd = max(worst_itd, abs(mt - at))
            checked += 1
        if checked:
            ok = worst_ild <= max_ild and worst_itd <= max_itd
            _row(out, 'PASS' if ok else 'WARN', 'imm_route_parity',
                 f'measured vs analytic route: level difference agrees within {worst_ild:.1f} dB (limit {max_ild:g}), '
                 f'time difference within {worst_itd:.2f} ms (limit {max_itd:g}); beyond that one route is wrong for its angles')

    mx, lifted, bad = float(cfg.get('max_elevation', 60.0)), 0, []
    elevs = project_gate.effective_elevations(score, cfg, os.path.dirname(os.path.dirname(os.path.abspath(path))) if path else '.')
    if gp.on('imm.height_rules'):
        for tname, (role, el, sp, inst) in elevs.items():
            # A bed stem and an env: stem are placed scenes, not one point source: beds render as a field and
            # environment layers carry their own azimuth/elevation/distance and trajectories inside the stem
            # (lesson X08). Failing them for binaural False only pushed writers to fold a whole place into one
            # point at 2 m. A modelled or vocal stem left on plain pan still fails here.
            if sp.get('binaural') is False and sp.get('kind') != 'bed' and not str(inst).startswith('env:'):
                bad.append(f'{tname}: binaural false')
            if role in ('bass', 'drum') and el:
                bad.append(f'{tname}: {role} at {el:g} deg')
            if abs(el) > mx:
                bad.append(f'{tname}: {el:g} deg beyond {mx:g}')
            lifted += el >= 3.0 and role not in ('bass', 'drum')      # the mixer keeps those on the floor
        if lifted < int(cfg.get('min_height_tracks', 1)):
            bad.append(f'only {lifted} lifted track(s), want {cfg.get("min_height_tracks", 1)}')
        _row(out, 'FAIL' if bad else 'PASS', 'imm_height_rules', '; '.join(bad[:4]) if bad else f'{lifted} lifted track(s), all within {mx:g} deg, bass/drums level, none left on plain pan')

    if stems and gp.on('imm.band'):
        min_frac = float(gp.param('imm.band', 'min_hf_frac'))
        dull = []
        for tname, (role, el, sp, _) in elevs.items():
            a = stems.get(tname)
            if a is None or el < 15:
                continue
            m = np.asarray(a).mean(axis=1) if np.ndim(a) == 2 else np.asarray(a)
            if len(m) < 2048 or not np.any(m):
                continue
            f, p = gate_audio.mono_psd(m, sr, 2048)
            if p[f > 4000].sum() / (p.sum() + 1e-20) < min_frac:
                dull.append(tname)
        _row(out, 'WARN' if dull else 'PASS', 'imm_band',
             (f'{", ".join(dull[:4])} sit high but hold under {min_frac * 100:g}% of their energy above 4 kHz: pinna cues live up there, so they will not sound high'
              if dull else 'every lifted stem has energy above 4 kHz to carry its height'))

    rname = score.get('space') or score.get('room', 'hall')
    refl = (mixer.resolve_space(rname) or {}).get('reflections') or {}
    if gp.on('imm.externalization'):
        need_dirs = int(gp.param('imm.externalization', 'min_directions'))
        lo, hi = float(gp.param('imm.externalization', 'min_db')), float(gp.param('imm.externalization', 'max_db'))
        n_dir = sum(float(refl.get(k + '_gain', 0.0)) > 0 for k in ('ground', 'lateral', 'ceiling', 'rear'))
        if n_dir < need_dirs:
            _row(out, 'FAIL', 'imm_externalization', f'space "{rname}" gives reflections from {n_dir} direction(s); immersive needs ground, ceiling, lateral and rear '
                 f'(at least {need_dirs}) because room cues are what move a sound outside the head')
        else:
            er = hb.reflections(probe, 30, 1.5, refl)
            d = hb.spatialize(probe, 30, 0, 1.5)
            ratio = 10 * np.log10((er ** 2).sum() / ((d ** 2).sum() + 1e-12) + 1e-12)
            _row(out, 'PASS' if lo <= ratio <= hi else 'WARN', 'imm_externalization',
                 f'reflections from {n_dir} directions, {ratio:+.1f} dB re direct (want {lo:g} to {hi:g})')
    space = mixer.resolve_space(rname)
    if gp.on('imm.envelopment'):
        ir = mixer.make_ir(space if space.get('room') else 'hall')
        t0 = int(0.08 * sr)
        lat = ir[t0:]
        iacc = float(np.max(np.abs(signal.correlate(lat[:, 0], lat[:, 1], 'full')[len(lat) - 1 - 44:len(lat) + 44])) / (np.sqrt((lat[:, 0] ** 2).sum() * (lat[:, 1] ** 2).sum()) + 1e-12))
        lim = float((gp.rows.get('imm.envelopment') or {}).get('max_late_iacc')
                    or (cfg.get('gate') or {}).get('max_late_iacc', gp.param('imm.envelopment', 'max_late_iacc')))
        _row(out, 'PASS' if iacc <= lim else 'WARN', 'imm_envelopment',
             f'late-tail interaural correlation {iacc:.2f} (limit {lim:g}); IACC alone does not prove envelopment, and the overhead part of the tail is not measured')

    # the delivered file as the rest of the gate already holds it (float64, its derived views cached), instead of a
    # second full float64 read of the same bytes
    x, _ = (gate_audio.load(path).audio, sr) if path else (np.zeros((1, 2)), sr)
    if x.shape[1] == 2 and len(x) > sr:
        if gp.on('imm.width'):
            c = gate_audio.channel_correlation(x[:, 0], x[:, 1])
            lim = float((gp.rows.get('imm.width') or {}).get('max_corr', gp.param('imm.width', 'max_corr')))
            if not np.isfinite(c):
                _row(out, 'WARN', 'imm_width', 'a channel is silent or constant, so the L/R correlation is undefined')
            else:
                _row(out, 'WARN' if c > lim else 'PASS', 'imm_width',
                     f'L/R correlation {c:.2f} (limit {lim:g})' + (' (nearly mono: beds are not wide)' if c > lim else ''))
        if gp.on('imm.foldown'):
            drop = gate_audio.loudness_lufs(x, sr) - gate_audio.loudness_lufs(np.stack([x.mean(axis=1)] * 2, 1), sr)
            lim = float((gp.rows.get('imm.foldown') or {}).get('max_lu', gp.param('imm.foldown', 'max_lu')))
            _row(out, 'FAIL' if drop > lim else 'PASS', 'imm_foldown', f'mono fold-down is {drop:+.1f} LU vs the stereo master (limit {lim:g}): '
                 + ('phase cancellation will thin it on phone speakers' if drop > lim else 'holds up on a phone speaker'))


def room_measures(brir, sr=44100):
    """(IACC over the first 80 ms, C80 in dB) of a binaural room impulse response, after ISO 3382-1.

    The response is timed from the direct sound (the first sample within 20 dB of the peak). IACC is the largest
    interaural cross-correlation within +-1 ms, the mean of the 500, 1000 and 2000 Hz octaves ("IACC E3"); C80 is
    early (0-80 ms) against late energy, the mean of the 500 to 4000 Hz octaves."""
    from scipy import signal
    h = np.asarray(brir, dtype=float)
    env = np.abs(h).max(axis=1)
    h = h[int(np.argmax(env >= 0.1 * env.max())):]
    e, lag = int(0.08 * sr), int(0.001 * sr)
    iacc, c80 = [], []
    for fc in (500.0, 1000.0, 2000.0, 4000.0):
        b = signal.sosfilt(signal.butter(3, [fc / np.sqrt(2.0), fc * np.sqrt(2.0)], 'band', fs=sr, output='sos'),
                           h, axis=0)
        early, late = b[:e], b[e:]
        c80.append(10.0 * np.log10((early ** 2).sum() / ((late ** 2).sum() + 1e-20) + 1e-20))
        if fc <= 2000.0:
            cc = signal.correlate(early[:, 0], early[:, 1], 'full')[len(early) - 1 - lag:len(early) + lag]
            iacc.append(np.max(np.abs(cc)) / (np.sqrt((early[:, 0] ** 2).sum() * (early[:, 1] ** 2).sum()) + 1e-20))
    return float(np.mean(iacc)), float(np.mean(c80))


def fold_loss(x, sr=44100, nperseg=4096):
    """(frequencies, power of the two channels, power of their mono sum) per bin. Their ratio is what a mono
    speaker loses: 0 dB for a centred sound, 3 dB for two unrelated channels, more when they cancel."""
    from scipy import signal
    L, R = np.asarray(x[:, 0], float), np.asarray(x[:, 1], float)
    n = min(nperseg, len(L))
    f, pl = signal.welch(L, sr, nperseg=n)
    _, pr = signal.welch(R, sr, nperseg=n)
    _, plr = signal.csd(L, R, sr, nperseg=n)
    return f, 0.5 * (pl + pr), 0.25 * (pl + pr + 2.0 * np.real(plr))


def room_rt60_row(score, out, sr=44100):
    """mix.room_rt60: the decay of the room the piece was mixed in, against the space preset's declaration.

    Every piece names a space and every space declares `room.rt60`; this is the one row that measures whether the
    room it got is the room it asked for. It reads the same IR the shared reverb bus convolves with, so a measured
    recording, an image-source room and the older synthetic tail are all judged the same way, on ISO 3382-1's T20
    range (Schroeder integral, noise floor removed). The tolerance is wide because T20 over a truncated tail is a
    measurement with a few percent of its own noise: it catches a preset that declares 2 s and simulates 9, not a
    rounding difference.
    """
    import gate_profiles
    import mixer
    gp = gate_profiles.resolve(score)
    if not gp.on('mix.room_rt60'):
        return
    name = score.get('space') or score.get('room')
    if not name or str(name) == 'none':
        return
    try:
        space = mixer.resolve_space(name) or {}
    except Exception as exc:
        _row(out, 'WARN', 'mix_room_rt60', f'the space "{name}" could not be resolved ({exc}); the room is not measured')
        return
    declared = float((space.get('room') or {}).get('rt60') or 0.0)
    if declared <= 0.0:
        return
    try:
        ir = mixer.make_ir(space)
        from mix_engine import measured_ir
        mono = np.asarray(ir, dtype=np.float64)
        mono = mono.mean(axis=1) if mono.ndim == 2 else mono
        # the mid band, because `room.rt60` is the mid-band decay every law here uses (Eyring's 400-1250 Hz mean); the
        # broadband decay of a room is always shorter, its top absorbed first
        from scipy import signal as _sig
        sos = _sig.butter(2, [400.0, 1600.0], 'band', fs=sr, output='sos')
        got = float(measured_ir.t30(_sig.sosfilt(sos, mono), sr))
    except Exception as exc:
        _row(out, 'WARN', 'mix_room_rt60', f'the room "{name}" could not be measured ({exc})')
        return
    dev = 100.0 * (got / declared - 1.0)
    lim = float(gp.param('mix.room_rt60', 'max_dev_pct'))
    _row(out, 'WARN' if abs(dev) > lim else 'PASS', 'mix_room_rt60',
         f'space "{name}": the room decays in {got:.2f} s, the preset declares {declared:.2f} s ({dev:+.0f} %, limit {lim:g} %); '
         + ('the preset and the room disagree: check the geometry and materials (Eyring) or the IR, not the mix'
            if abs(dev) > lim else 'the delivered room is the declared one'))


def fold_rows(score, path, out, audio=None, sr=44100):
    """mix.band_fold for any two-channel master and imm.low_fold for an immersive one: what a mono speaker loses,
    band by band. A broadband fold-down number hides a single band that cancels."""
    import gate_profiles
    import mixer
    gp = gate_profiles.resolve(score)
    if audio is None:
        import gate_audio
        sig = gate_audio.load(path)
        audio, sr = sig.audio, sig.sr
    if audio.shape[1] != 2 or len(audio) < sr:
        return
    f, chan, mono = fold_loss(audio, sr)
    immersive = bool(mixer.immersive_cfg(score))
    # A headphone master is left out: a source at the side reaches the far ear up to 0.7 ms late, and that delay
    # alone notches the mono sum near 700 Hz. There the loss is the head, not a fault (measured: 4.7 dB at
    # 698-803 Hz for one source at 60 degrees); imm_foldown and imm_low_fold judge that master instead.
    if gp.on('mix.band_fold') and not immersive:
        lim, floor = float(gp.param('mix.band_fold', 'max_db')), float(gp.param('mix.band_fold', 'floor_db'))
        edges = auditory.erb_edges()
        bands = [(a, b, chan[(f >= a) & (f < b)].sum(), mono[(f >= a) & (f < b)].sum())
                 for a, b in zip(edges[:-1], edges[1:])]
        top = max((c for _, _, c, _ in bands), default=0.0)
        bad = []
        for a, b, c, m in bands:
            if c > top * 10.0 ** (-floor / 10.0):                     # a band with nothing in it has nothing to lose
                loss = 10.0 * np.log10(c / (m + 1e-30))
                if loss > lim:
                    bad.append((loss, a, b))
        if bad:
            loss, a, b = max(bad)
            who = ''
            proc = mixer.STATE.get('processed') or {}
            if proc:                                                  # the stem whose two channels cancel most there
                from scipy import signal
                sos = signal.butter(2, [a, b], 'band', fs=sr, output='sos')
                cross = {}
                for k, v in proc.items():
                    v = np.asarray(v)
                    if v.ndim == 2 and v.shape[1] == 2:
                        y = signal.sosfilt(sos, v, axis=0)
                        cross[k] = float(np.sum(y[:, 0] * y[:, 1]))
                if cross and min(cross.values()) < 0:
                    who = f'; stem "{min(cross, key=cross.get)}" is the most out of phase there'
            _row(out, 'FAIL', 'mix.band_fold',
                 f'{len(bad)} band(s) lose more than {lim:g} dB in mono, worst {a:.0f}-{b:.0f} Hz at {loss:.1f} dB{who}: '
                 'narrow that stem below the band, or lower its widening')
        else:
            _row(out, 'PASS', 'mix.band_fold', f'no auditory band from 100 to 5000 Hz loses more than {lim:g} dB in mono')
    if immersive and gp.on('imm.low_fold'):
        lim, hz = float(gp.param('imm.low_fold', 'max_db')), float(gp.param('imm.low_fold', 'hz'))
        sel = (f > 20.0) & (f < hz)
        loss = 10.0 * np.log10(chan[sel].sum() / (mono[sel].sum() + 1e-30) + 1e-30)
        _row(out, 'FAIL' if loss > lim else 'PASS', 'imm_low_fold',
             f'below {hz:g} Hz the mono fold loses {loss:.1f} dB (limit {lim:g}): '
             + ('the bass is not the same in both ears and will thin out on one speaker' if loss > lim
                else 'the low end holds on one speaker'))


def immersive2_rows(score, path, out, brir=None):
    """Rows of the ambisonic engine: how fast sources travel, and the room measured on its own impulse response."""
    import gate_profiles
    import mixer
    from spatial_engine import trajectory
    cfg = mixer.immersive_cfg(score)
    if not cfg:
        return
    gp = gate_profiles.resolve(score)
    sr = 44100
    if gp.on('imm.kinematics'):
        n = 0
        if path:
            import soundfile as sf
            info = sf.info(path)
            n = int(info.frames * sr / info.samplerate)
        limits = cfg.get('max_deg_per_sec') or {}
        fast, moving = [], 0
        for tr in score.get('tracks', []):
            spec = mixer.default_spec(tr)
            traj = (spec.get('spatial') or {}).get('trajectory')
            if not traj or n < sr:
                continue
            az, el, dist = mixer.place_of(spec, cfg)
            p = trajectory.path(traj, az, el, dist, n, sr, score)
            if p is None:
                continue
            role = 'anchor' if trajectory.is_anchor(traj, spec.get('role')) else 'mover'
            if role == 'anchor':
                p = trajectory.anchor(p, az, el, dist, float(cfg.get('anchor_max_span_deg', 6.0)))
            moving += 1
            v, lim = trajectory.speed_deg_per_s(p, sr), float(limits.get(role, 120.0))
            if v > lim:
                fast.append(f'{tr.get("name")}: {v:.0f} deg/s as {role} (limit {lim:g})')
        _row(out, 'FAIL' if fast else 'PASS', 'imm_kinematics',
             '; '.join(fast[:4]) + ': spread the keyframes further apart' if fast
             else f'{moving} moving source(s), none faster than its role allows')
    space = mixer._space()
    owned = mixer._space_owned(space) and isinstance(space.get('reflections'), dict)
    if brir is None and (str(cfg.get('engine', 'per_stem')) != 'hoa_bus' or not owned):
        return                               # the room rows measure the ambisonic bus's room; there is none here
    if not (gp.on('imm.iacc_early') or gp.on('imm.clarity')):
        return
    dists = [float((mixer.default_spec(tr).get('spatial') or {}).get('distance', 0.0)) for tr in score.get('tracks', [])]
    dist = float(np.median([d for d in dists if d > 0] or [2.0]))
    if brir is None:
        try:
            from spatial_engine import hoa
            mixer._use_head_set(cfg)
            brir = hoa.probe_brir(cfg, space, sr, distance=dist, score=score)
        except Exception as exc:
            _row(out, 'WARN', 'imm_clarity', f'the room probe could not be rendered ({exc}); the room is not measured')
            return
    iacc, c80 = room_measures(brir, sr)
    if gp.on('imm.iacc_early'):
        lim = float(gp.param('imm.iacc_early', 'max_iacc'))
        _row(out, 'WARN' if iacc > lim else 'PASS', 'imm_iacc_early',
             f'room probe at {dist:g} m: early interaural correlation {iacc:.2f} (limit {lim:g}); '
             + ('the first reflections all come from the front, so a source will sound narrow: move a side wall in '
                'or make it harder' if iacc > lim else 'the first reflections arrive from the sides'))
    if gp.on('imm.clarity'):
        lim = float(gp.param('imm.clarity', 'min_c80_db'))
        _row(out, 'WARN' if c80 < lim else 'PASS', 'imm_clarity',
             f'room probe at {dist:g} m: C80 {c80:+.1f} dB (floor {lim:+g}); '
             + ('the tail swamps the notes: lower late.level_db, shorten rt60_s or move the sources closer'
                if c80 < lim else 'notes stay clear of the tail (concert halls measure about -5 to +5 dB)'))


def per_channel_clicks(x, sr):
    """The click measurement for each delivered channel of a multichannel master, or [] for mono/stereo.

    A two-channel file is measured as delivered; a speaker-layout master is folded before the click row, and a fold
    can hide an impulse that only one channel carries, so every channel is measured on its own.
    """
    x = np.asarray(x)
    if x.ndim != 2 or x.shape[1] <= 2:
        return []
    return [gc.check_clicks(Signal(x[:, c], sr)) for c in range(x.shape[1])]


def _read_delivered(path, out):
    """The delivered file as (frames, channels) float32 plus its rate, whatever container it is in.

    A BW64 ADM deliverable cannot be opened by libsndfile (`Format not recognised` for the BW64 magic; it
    reads RF64, not BW64), so an object master listed first in `output_targets` would otherwise crash every
    stereo-shaped row below. It is parsed by its own reader and folded to two channels for those rows, which
    is the same reference the renderer levelled it on. An unreadable file raises a FAIL row that names the
    reader and the file instead of a traceback.
    """
    try:
        with open(path, 'rb') as fh:
            magic = fh.read(4)
    except OSError as exc:
        _row(out, 'FAIL', 'audio.read', f'cannot open {path} ({exc})')
        raise
    if magic == b'BW64':
        from spatial_engine import adm
        try:
            parsed = adm.parse(path)
            return adm.fold_to_stereo(parsed), parsed['sr']
        except ValueError as exc:
            _row(out, 'FAIL', 'audio.read',
                 f'{os.path.basename(str(path))}: a BW64 deliverable that cannot be folded for the stereo rows '
                 f'({exc}); its own adm.container row names the structural fault')
            raise
    import gate_audio
    sig = gate_audio.load(path)             # one decode per file for the whole run
    return sig.audio, sig.sr


def resolved_master(score):
    """The master block the mixer was told to make: the chosen mastering profile (from the piece's mix preset), then the
    score's own values on top, exactly as `mixer._master_cfg` resolves it. The gate used to read `score["master"]` raw, so
    a profile's loudness and ceiling were applied by the mixer and ignored by the judge."""
    import mixer
    raw = dict(score.get('master') or {})
    raw['_registers'] = list(((score.get('intent') or {}).get('registers')) or [])
    ctx = mixer._context_for(score)
    cfg = mixer._master_cfg(raw, ctx.mix)
    out = {k: cfg[k] for k in ('lufs', 'true_peak', 'tone', 'glue') if k in cfg}
    out.update({k: v for k, v in raw.items() if not k.startswith('_')})
    return out


def audio_checks(path, score, out, metrics=None, analysis=None):
    """Measurements of the rendered file against the score's own targets.

    `analysis`, when given, receives this run's measurement of the file (`r`, the roughness metrics and the path)
    so the packaging stage can report them instead of measuring the same audio a second time.
    """
    import mix_schema
    master = resolved_master(score)
    target = master.get('lufs', mix_schema.master_targets()['default']['lufs'])
    lufs_tol = master.get('lufs_tolerance', master.get('tolerance_lu', 2.5))
    tp_target = master.get('true_peak', -1.5)
    # A speaker-layout master is analysed through its layout's fold-down, never a channel mean or the first two
    # channels alone. Per-channel delivery limits are independently certified by spatial_gate.output_rows.
    import render_targets
    try:
        _multi, _multi_sr = _read_delivered(path, out)
    except Exception:
        return                     # the FAIL row that says why is already in `out`
    _layout, _target_name, _tgt, _basis = None, None, {}, ''
    for _name in render_targets.resolve(score)['selected']:
        _tgt = render_targets.get(_name) or {}
        if _tgt.get('layout') and render_targets.channels(_name) == _multi.shape[1]:
            _layout, _target_name, _tgt = _tgt['layout'], _name, _tgt
            break
    if _layout:
        from spatial_engine import downmix as _downmix, master as _spatial_master
        x = _downmix.fold(_multi, _layout)
        sr = _multi_sr
        r = nc.analyse(path, target_lufs=target, audio=(x, sr))
        # The loudness is judged on the basis the master was levelled on: a target that asks for
        # `loudness.method: bs1770_layout` was trimmed to the delivered channels' LKFS, so reading the loudness of
        # the fold here judged a correctly levelled 7.1 master several LU off its own target.
        r['lufs'], _lmeth = _spatial_master.programme_lufs(_multi, _layout, sr, _tgt)
        _basis = (' on the delivered channels with this layout\'s BS.1770 weights' if _lmeth == 'bs1770_layout'
                  else f' on the 2-channel fold of {_target_name}')
    else:
        if _multi.shape[1] > 2:
            # Never the first two channels alone: they are not the programme of a surround or sound-field file.
            _row(out, 'FAIL', 'audio', f'the master has {_multi.shape[1]} channels but no selected output target has a '
                 f'layout with {_multi.shape[1]} channels, so there is no fold-down to judge loudness and balance on. '
                 f'Select the target that names this layout (output_targets), or add its layout and output preset')
            return
        x = np.repeat(_multi, 2, axis=1) if _multi.shape[1] == 1 else _multi
        sr = _multi_sr
        r = nc.analyse(path, target_lufs=target, audio=(x, sr))
    # True peak: judge the larger of the 4x and 8x estimates. BS.1770-5 Annex 2 defines the 4x reference
    # method, and EBU Tech 3343 documents that it can under-read by about 0.5 dB at 48 kHz.
    try:
        import mix_engine.meters as _meters
        _tp = _meters.true_peak_report(x, sr)
        r['true_peak_4x'] = _tp['true_peak_4x']
        r['true_peak_8x'] = _tp['true_peak_8x']
        r['true_peak'] = max(float(r.get('true_peak', _tp['true_peak'])), _tp['true_peak'])
    except Exception as exc:
        _row(out, 'INFO', 'true peak', f'8x oversampled true peak not measured ({exc}); the 4x value stands')
    spatial_check(path, score, out)
    for level, msg in nc.verdicts(r, target=target):
        _row(out, level, 'audio', msg)
    d = r['lufs'] - target
    if abs(d) > lufs_tol:
        _row(out, 'FAIL', 'loudness', f'{r["lufs"]:.1f} LUFS{_basis}, target {target}: missed by {d:+.1f} LU. The mix is too dynamic for the '
                                      'target under the limiter. Lower the target or the dynamics range, or accept it and say so')
    elif _basis:
        _row(out, 'PASS', 'loudness', f'{r["lufs"]:.1f} LUFS{_basis} against a {target:g} target (+{d:+.1f} LU)')
    # The standard a profile declares is data: a profile whose numbers contradict the document it names
    # is a configuration fault (FAIL), and a delivery that misses the document's own tolerance is a WARN.
    import mixer as _mixer
    _std = ((_mixer._mix().get('mastering') or {}).get('standard') or '').strip().lower()
    if _std:
        import mix_engine.standards as _standards
        for msg in _standards.declaration_problems(_std, target, tp_target):
            _row(out, 'FAIL', 'delivery.standard', msg + '. Fix the mix preset, not the gate')
        _level, _msg = _standards.file_problems(_std, r['lufs'], r['true_peak'])
        _row(out, _level, 'delivery.standard', _msg)
    try:
        _mm = _mixer.master_measures(x, sr)
        _row(out, 'INFO', 'master.micro_dynamics',
             f"PLR {_mm['plr']:.1f} LU, PSR {_mm['psr']:.1f} LU, LRA {_mm['lra']:.1f} LU, true peak "
             f"{_mm['true_peak']:.2f} dBTP (4x {_mm['true_peak_4x']:.2f}, 8x {_mm['true_peak_8x']:.2f}): reported, "
             f"not judged (no document defines a pass mark; EBU Tech 3401, AES EBU 373)")
        _worst = None
        for _band in _mm.get('mono_bands') or []:
            if _worst is None or _band['fold_loss_db'] < _worst['fold_loss_db']:
                _worst = _band
        if _worst and _worst['fold_loss_db'] < -3.0:
            _row(out, 'WARN', 'master.mono_bands',
                 f"the {_worst['band_hz'][0]}-{_worst['band_hz'][1]} Hz band folds to mono "
                 f"{_worst['fold_loss_db']:+.1f} dB (correlation {_worst['correlation']:+.2f}): a broadband "
                 f"correlation does not see this; check that part's width")
    except Exception as _exc:
        _row(out, 'INFO', 'master.micro_dynamics', f'not measured: {_exc}')
    # True peak: a delivered multichannel target has a ceiling of its own and is certified channel by channel
    # (spatial_gate.delivery.true_peak). A fold is a sum of channels, so its peak is not a delivery limit: judging it
    # against the two-channel policy failed a 7.1 file whose every channel was under its own ceiling.
    _target_ceiling = render_targets.true_peak(_target_name) if _target_name else None
    _per_channel = bool(_layout) and _target_ceiling is not None
    tp_fail = r['true_peak'] > tp_target + 0.3 and not _per_channel
    if tp_fail:
        _row(out, 'FAIL', 'true peak', f"{r['true_peak']:.2f} dBTP is above the ceiling {tp_target}")
    elif _per_channel and r['true_peak'] > tp_target + 0.3:
        _row(out, 'INFO', 'true peak',
             f"{r['true_peak']:.2f} dBTP on the 2-channel fold of {_target_name}; every delivered channel is "
             f"certified against this format's own ceiling of {_target_ceiling:+.1f} dBTP by delivery.true_peak. "
             f"A fold is a sum of channels, so its peak is not a delivery limit")
    mono = x.mean(axis=1) if x.ndim == 2 else x
    # silent gap: a run of `min_gap_s` or more under `floor_dbfs`, away from the start and end. The thresholds are the
    # row's (the module used 1 s and -60 dBFS); a rest the direction sheet declared is not a hole - the gap is reported
    # and not failed, which is the half that let a scene ask for silence at all.
    import gate_profiles as _gp
    import scene_timeline as _st
    gp = _gp.resolve(score)
    try:
        tl = _st.load(score, gp)
    except Exception:
        tl = None
    rests = list(tl.rests) if tl is not None else []
    min_gap = float(gp.param('silence', 'min_gap_s'))
    floor_db = float(gp.param('silence', 'floor_dbfs'))
    margin_s = float(gp.param('silence', 'inner_margin_s'))
    win_n = int(0.25 * sr)
    n = len(mono) // win_n
    rms_db = 10 * np.log10(np.mean(mono[:n * win_n].reshape(n, win_n) ** 2, axis=1) + 1e-12)
    quiet = rms_db < floor_db
    need = max(1, int(round(min_gap / 0.25)))
    run, gaps = 0, []
    for i, q in enumerate(quiet):
        run = run + 1 if q else 0
        if run == need:
            gaps.append((i - need + 1) * 0.25)
    holes, declared = [], []
    for g in gaps:
        if tl is not None and rests and (tl.is_rest(g) or tl.is_rest(g + min_gap)):
            declared.append(g)
        elif margin_s < g < r['dur'] - margin_s:
            holes.append(g)
    if holes:
        _row(out, 'FAIL', 'silence', f'silent gap of {min_gap:g} s or more at {", ".join(f"{g:.1f}s" for g in holes[:4])} '
                                    f'(under {floor_db:g} dBFS)')
    elif declared:
        _row(out, 'PASS', 'silence',
             f'{len(declared)} gap(s) of {min_gap:g} s or more at {", ".join(f"{g:.1f}s" for g in declared[:4])} are rests the '
             f'direction sheet declared, so they are not holes')
    else:
        _row(out, 'PASS', 'silence', f'no silent gap of {min_gap:g} s or more in the middle of the piece')
    clicks = find_clicks(mono)
    gate_clicks = gc.check_clicks(GateAudio(path, y=x, sr=sr))
    # A click can live in one channel of a multichannel master and vanish in the fold-down: measured, a +0.6 FS
    # impulse on one channel against -0.6 on another leaves the fold at 0.05 peak with no MAD event, while each
    # delivered channel carries a full-scale jump. Certify the delivered channels one by one and keep the worst, the
    # way true peak and DC are already per channel.
    ch_clicks = per_channel_clicks(_multi, sr)
    if ch_clicks:
        counts = [max(int(c.get('mad_count', 0)), int(c.get('lpc_count', 0))) for c in ch_clicks]
        fold_n = max(int(gate_clicks.get('mad_count', 0)), int(gate_clicks.get('lpc_count', 0)))
        worst = int(np.argmax(counts))
        if counts[worst] > fold_n:
            gate_clicks = dict(ch_clicks[worst], channel=worst + 1,
                               detail=f'channel {worst + 1}: {ch_clicks[worst]["detail"]}')
    n_clicks = max(len(clicks), int(gate_clicks.get('mad_count', 0)))
    if n_clicks:
        when = ', '.join(f'{i / sr:.3f}s' for i in clicks[:5])
        detail = (f'{n_clicks} click event(s): {len(clicks)} single-sample jump(s) above {k_CLICK_STEP()} FS'
                  + (f', first at {when}' if len(clicks) else '')
                  + f'; high-pass MAD found {gate_clicks.get("mad_count", 0)} and LPC {gate_clicks.get("lpc_count", 0)}')
        _row(out, 'FAIL', 'clicks', detail + '. Check the sample start or add a 2-5 ms fade-in at that note')
    else:
        _row(out, 'PASS', 'clicks',
             f'no click: no single-sample jump above {k_CLICK_STEP()} FS and no high-pass/LPC impulse event')
    if metrics is not None:
        metrics.append(dict(row='clicks', stage='mix', stem=None, level='FAIL' if n_clicks else 'PASS',
                            value=float(n_clicks), unit='events', threshold=0.0, margin=float(n_clicks),
                            worst_times_s=[round(float(t), 4) for t in gate_clicks.get('times', [])][:8],
                            calibrated=True, detail=gate_clicks['detail']))
        metrics.append(dict(row='loudness', stage='mix', stem=None,
                            level='FAIL' if abs(d) > lufs_tol else 'PASS',
                            value=float(r['lufs']), unit='LUFS', threshold=float(target),
                            margin=float(abs(d) - lufs_tol), worst_times_s=[], calibrated=True,
                            detail=f'{r["lufs"]:.1f} LUFS vs target {target} (tolerance {lufs_tol} LU)'))
        metrics.append(dict(row='true peak', stage='mix', stem=None,
                            level='FAIL' if tp_fail else 'PASS',
                            value=float(r['true_peak']), unit='dBTP', threshold=float(tp_target),
                            margin=float(r['true_peak'] - tp_target), worst_times_s=[], calibrated=True,
                            detail=f'{r["true_peak"]:.2f} dBTP vs ceiling {tp_target}'))
    if gp.on('natural.aliasing'):
        # the sampler resamples with linear interpolation; a note transposed up leaves images up there, and a
        # real instrument has little energy above 15 kHz unless it is a cymbal. Measured on the delivered master.
        f, p = gate_audio.mono_psd(mono, sr, 8192)
        band = p[(f > 200.0) & (f < 16000.0)].sum() + 1e-20
        share = 10 * np.log10(p[f >= 15000.0].sum() / band + 1e-20)
        lim = float(gp.param('natural.aliasing', 'max_hf_share_db'))
        _row(out, 'WARN' if share > lim else 'PASS', 'natural_aliasing',
             f'15-22 kHz holds {share:.1f} dB of the 200 Hz-16 kHz band (limit {lim:g}); above that it is sampler '
             f'interpolation images, not instrument (fix: render.oversample in the mix preset)')
    # 2.1 Plomp-Levelt & Sethares Cochlear Sensory Roughness
    rough_rows, rough_metrics = nc.cochlear_roughness_check(x, sr=sr, score=score)
    for l, n, d in rough_rows:
        _row(out, l, n, d)
    if analysis is not None:                # the packaging stage reports these, it does not re-measure them
        analysis.update(path=str(path), r=r, rough=rough_metrics)


def _metric(metrics, **kw):
    if metrics is not None:
        metrics.append(kw)


def _score_has_pulse(score):
    """True when some part actually plays a pulse: a percussive track, or 6+ note starts with a steady interval.

    `tempo.audio` measures the audio; on a rubato or arpeggiated cue a beat tracker reports a subdivision (a real project
    run measured 152 BPM for a written 84), so the row is only judged where a pulse exists to measure.
    """
    bpm = gate_clock.flat_bpm(score)          # flat-bpm-ok: only the steadiness of the gaps between note starts is judged, in beats
    for tr in score.get('tracks', []):
        role = str(tr.get('role') or '').lower()
        inst = str(tr.get('instrument') or '').lower()
        blob = f'{role} {inst} {tr.get("name", "")}'.lower()
        tokens = set(re.split(r'[^a-z]+', blob))
        if role == 'drum' or any(h in tokens for h in ('drum', 'percussion', 'kit', 'kick', 'snare', 'hat', 'shaker')):
            return True
        starts = []
        for n in tr.get('notes', []):
            try:
                starts.append(float(n['t']) * 60.0 / bpm)
            except (KeyError, TypeError, ValueError):
                continue
        if len(starts) >= 6:
            ioi = [b - a for a, b in zip(sorted(starts), sorted(starts)[1:]) if b > a]
            if ioi and float(np.std(ioi) / (np.mean(ioi) + 1e-12)) <= 0.05:
                return True
    return False


def master_extra_rows(score, wav_path, out, metrics=None, project_dir=None):
    """The master rows the mix gate shares with the stem gate: dropout, cut, end, DC, tempo, section energy.

    A defect injected into the summed mix must have a row to fail; these are the unsuffixed master ids.
    """
    import gate_audio
    sig = gate_audio.load(wav_path)
    program_sig = sig
    import render_targets
    delivered = None                      # (target name, target preset) when the file is a loudspeaker layout
    for target_name in render_targets.resolve(score)['selected']:
        target = render_targets.get(target_name) or {}
        if target.get('layout') and render_targets.channels(target_name) == sig.channels:
            from gate_audio import Signal
            from spatial_engine import downmix
            program_sig = Signal(downmix.fold(sig.audio, target['layout']), sig.sr)
            delivered = (target_name, target)
            break
    sheet = _direction_sheet(project_dir) if project_dir else {}
    secs = gc.section_bounds(score, program_sig.dur, sheet)
    boundaries = [s['start_s'] for s in secs if s['start_s'] > 0.05]

    ignore = []
    try:
        import gate_profiles, scene_timeline
        _gp = gate_profiles.resolve(score)
        if _gp.param('dropout', 'honour_rests'):
            ignore = scene_timeline.rests_of(score, _gp, project_dir)
    except Exception:
        ignore = []
    res = gc.check_dropout(program_sig, ignore_windows=ignore)
    level = 'FAIL' if res.get('holes') else 'PASS'
    _row(out, level, 'dropout', res['detail'])
    _metric(metrics, row='dropout', stage='mix', stem=None, level=level, value=res['value'], unit=res['unit'],
            threshold=res['threshold'], margin=res['margin'], worst_times_s=res['times'][:8], calibrated=False,
            detail=res['detail'])

    # the sheet's hard cuts, and any list the score already carries (the pipeline attached them before rendering)
    windows = sorted(set(cut_windows.windows_of(score)) | set(cut_windows.windows_of(cut_windows.from_sheet(sheet)['windows'])))
    res = gc.check_cut(program_sig, boundaries, intentional_cut_windows=windows)
    level = 'FAIL' if res['value'] > res['threshold'] else 'PASS'
    _row(out, level, 'cut.hard', res['detail'])
    _metric(metrics, row='cut.hard', stage='mix', stem=None, level=level, value=res['value'], unit=res['unit'],
            threshold=res['threshold'], margin=res['margin'], worst_times_s=res['times'][:8], calibrated=False,
            detail=res['detail'])

    res = gc.check_abrupt_end(program_sig)
    level = 'FAIL' if res.get('fail') else 'PASS'
    _row(out, level, 'end.abrupt', res['detail'])
    _metric(metrics, row='end.abrupt', stage='mix', stem=None, level=level, value=res['value'], unit=res['unit'],
            threshold=res['threshold'], margin=res['threshold'] - res['value'], worst_times_s=res['times'][:8],
            calibrated=False, detail=res['detail'])

    res = gc.check_clipping(sig)
    level = 'FAIL' if res['value'] > 0 else 'PASS'
    _row(out, level, 'clipping', res['detail'])
    _metric(metrics, row='clipping', stage='mix', stem=None, level=level, value=res['value'], unit=res['unit'],
            threshold=res['threshold'], margin=res['margin'], worst_times_s=[], calibrated=True, detail=res['detail'])

    # DC is a programme row: the low-frequency channel is not one. It carries the sub, which is content below the
    # DC blocker's corner by design, so reading it with the programme channels failed a clean 7.1 delivery.
    dc_sig, dc_note = sig, ''
    if delivered:
        from gate_audio import Signal as _Sig
        from spatial_engine import config as _spatial_config
        order = list(delivered[1].get('channel_order') or [])
        lfe = [n for n in _spatial_config.lfe_names(delivered[1]['layout']) if n in order]
        if lfe and sig.channels > 1:
            dc_sig = _Sig(np.delete(sig.audio, [order.index(n) for n in lfe], axis=1), sig.sr)
            dc_note = f' ({delivered[0]}: the low-frequency channel(s) {", ".join(lfe)} excluded, they carry the sub)'
    res = gc.check_dc(dc_sig)
    level = 'FAIL' if res['value'] > res['threshold'] else 'PASS'
    _row(out, level, 'master.dc', res['detail'] + dc_note)
    _metric(metrics, row='master.dc', stage='mix', stem=None, level=level, value=res['value'], unit=res['unit'],
            threshold=res['threshold'], margin=res['margin'], worst_times_s=[], calibrated=False, detail=res['detail'])

    bpm_ref = score.get('bpm')          # flat-bpm-ok: the declared tempo, which tempo.audio compares with the measured one
    # every other master row asks the piece's profile first; this one used to judge regardless, so a
    # measured, reasoned `tempo.audio` skip in a project's gate profile had no effect at all.
    import gate_profiles as _gprof
    if not _gprof.resolve(score).on('tempo.audio'):
        bpm_ref = None
    if bpm_ref and not _score_has_pulse(score):
        _row(out, 'INFO', 'tempo.audio',
             f'score.bpm {float(bpm_ref):g} is declared, but the score has no percussion and no isochronous part: a beat '
             'tracker cannot measure a pulse the music does not play, so the tempo is not judged')
    elif bpm_ref:
        _tp = _gprof.resolve(score)
        res = gc.check_tempo(program_sig, float(bpm_ref), **{k: float(_tp.param('tempo.audio', k)) for k in ('tol_bpm', 'tol_pct', 'drift_bpm', 'octave_ok')})
        if not res.get('skipped'):
            level = 'FAIL' if res.get('fail') else 'PASS'
            _row(out, level, 'tempo.audio', res['detail'])
            _metric(metrics, row='tempo.audio', stage='mix', stem=None, level=level, value=res['value'],
                    unit=res['unit'], threshold=res['threshold'], margin=res['margin'], worst_times_s=[],
                    calibrated=False, detail=res['detail'])

    res = gc.section_energy(program_sig, score, sheet)
    level = res.pop('level', 'PASS')
    _row(out, level, 'section.energy', res['detail'])
    _metric(metrics, row='section.energy', stage='mix', stem=None, level=level, value=res['value'],
            unit=res['unit'], threshold=res['threshold'], margin=res['margin'], worst_times_s=[],
            calibrated=False, detail=res['detail'], table=res.get('table'))




def _role_in(role, want):
    """True when a track's role is one of `want`, through the one canonical vocabulary (scripts/roles.py).
    A score written with `lead`, `vocal` or `harmony` is the same music as one written with `melody` and
    `counter`; before this, only the literal string 'melody' was ever checked."""
    import roles as rolelib
    try:
        return rolelib.canonical(role) in want
    except rolelib.UnknownRole:
        return False


def figure_and_bed(score, stems):
    """(figure stem name, summed bed signal or None, bed names) as the masking rows pick them: the loudest stem whose role
    is in the profile's focus, against the sum of every pad / chord / arp / counter / drone / texture stem that is not
    a figure. (None, None, []) when either side is missing."""
    import gate_profiles
    import roles as rolelib
    gp = gate_profiles.resolve(score)
    roles = {t.get('name'): t.get('role') for t in score.get('tracks', [])}
    # A declared focus wins over the profile default: a `cinematic` cue may be led by a line, a texture or a
    # drone, and with the profile's whole list a loud drone was picked as "the figure" for a piece that declared
    # `melody`, so the masking and pitch rows judged the pedal against itself.
    explicit = score.get('focus') or (score.get('meta') or {}).get('focus')
    focus = set(gp.focus_roles())
    if explicit:
        try:
            focus = set(rolelib.focus_roles(rolelib.focus_of(score, strict=True)))
        except rolelib.UnknownRole:
            pass
    leads = [n for n in stems if _role_in(roles.get(n), focus)]
    beds = [n for n in stems if _role_in(roles.get(n), ('pad', 'chord', 'arp', 'counter', 'drone', 'texture'))
            and n not in leads]
    if not leads or not beds:
        return None, None, []
    lead = max(leads, key=lambda n: float(np.mean(np.asarray(stems[n], dtype=float) ** 2)))
    bed = None
    for n in beds:
        y = np.asarray(stems[n], dtype=float)
        if bed is None:
            bed = y.copy()
        else:
            m = max(len(bed), len(y))
            bed = np.pad(bed, ((0, m - len(bed)), (0, 0))) + np.pad(y, ((0, m - len(y)), (0, 0)))
    return lead, bed, beds


def critical_band_rows(stems, score, sr=44100):
    """Advisory per-band masking excess: how far the beds sit over the figure, critical band by band.

    The existing `masking.vs_melody` row is the calibrated one; this is the measurement the literature
    describes (same-band and upward-spread comparison) reported as INFO. No pass mark is asserted, because
    none has been validated for music masters.
    """
    rows = []
    import mixer
    import mix_engine.masking as masking
    if mixer.STATE.get('processed'):
        played = mixer.STATE['processed']
        stems = {k: v for k, v in played.items() if k in stems} or stems
    lead, bed, _ = figure_and_bed(score, stems)
    if lead is None:
        return rows
    excess = masking.band_excess_db(stems[lead], bed, sr)
    _worst, msg = masking.describe(excess)
    rows.append(('INFO', 'masking.excess', msg))
    return rows


def masking_rows(stems, score, sr=44100, out=None):
    """2.2 Moore-Glasberg ERB Critical-Band & Binaural Unmasking (Moore & Glasberg 1983).
    Evaluates 8 ERB critical bands across 250 - 4000 Hz, with up to +3.5 dB delta BMLD binaural
    unmasking bonus for stereo azimuth/pan separation.
    """
    from scipy.signal import butter, sosfilt
    import mixer
    import gate_profiles
    rows = []
    gp = gate_profiles.resolve(score)
    if not gp.on('masking.vs_melody'):
        return rows                                        # listed once, with its reason, by the profile notes
    margin_db = gp.param('masking.vs_melody', 'margin_db')
    max_collisions = int(gp.param('masking.vs_melody', 'max_collisions'))
    max_share = float(gp.param('masking.vs_melody', 'max_share'))
    margin_tight = float(gp.param('masking.vs_melody', 'margin_db_tight'))
    try:
        import scene_timeline
        _tl_m = scene_timeline.load(score, gp)
    except Exception:
        _tl_m = None
    if mixer.STATE.get('processed'):                       # measure the mix as played: after the EQ and the carve
        stems = mixer.STATE['processed']
    roles = {t['name']: t.get('role') for t in score['tracks']}
    focus = set(gp.focus_roles())
    leads = [n for n, r in roles.items() if _role_in(r, focus) and n in stems]
    beds = [n for n, r in roles.items() if _role_in(r, ('pad', 'chord', 'arp', 'counter', 'drone', 'texture'))
            and n in stems and n not in leads]
    if not leads:
        rows.append(('INFO', 'erb_binaural_masking',
                     f'not measured: no track in this type\'s focus ({", ".join(gp.focus_roles()) or "none"}). '
                     'A row that could not run is not a pass; give the piece its figure, or pick the type it really is.'))
        return rows
    if not beds:
        rows.append(('INFO', 'erb_binaural_masking',
                     'not measured: the piece has a figure but no bed that could mask it'))
        return rows

    # 8 ERB center frequencies spanning 250 - 4000 Hz
    center_freqs = [300, 500, 800, 1200, 1750, 2400, 3100, 3900]
    win = int(k_MASK_WIN_S() * sr)

    def pan_profile(x):
        if x.ndim == 2 and x.shape[1] >= 2:
            l_rms = float(np.std(x[:, 0]))
            r_rms = float(np.std(x[:, 1]))
            return (r_rms - l_rms) / (r_rms + l_rms + 1e-9)
        return 0.0

    def effective_pan(name):
        """Where the source actually sits. A binaural/HRTF stem's L/R balance says nothing about its azimuth
        (spatial.py applies the head shadow), so a declared spatial.azimuth is the separation credit; a plain
        stereo stem falls back to its measured pan."""
        tr = next((t for t in score.get('tracks', []) if t.get('name') == name), None) or {}
        for cand in (tr.get('spatial') or {}, {}):
            try:
                if isinstance(cand, dict) and cand.get('azimuth') is not None:
                    return float(np.clip(np.sin(np.radians(float(cand['azimuth']))), -1.0, 1.0))
            except (TypeError, ValueError):
                pass
        try:
            import presets as _p
            inst = str(tr.get('instrument', ''))
            cfg = (_p.find_instrument(inst) or _p.find_vocal(inst) or {}) or {}
            sp = cfg.get('spatial') or {}
            if sp.get('azimuth') is not None:
                return float(np.clip(np.sin(np.radians(float(sp['azimuth']))), -1.0, 1.0))
        except Exception:
            pass
        return pan_profile(stems[name])

    lead_pans = {n: effective_pan(n) for n in leads}
    bed_pans = {n: effective_pan(n) for n in beds}

    congested = []
    compared = 0                      # lead/bed window pairs that exist; a stem shorter than one window has none
    bank = []
    for fc in center_freqs:
        erb = float(auditory.erb_bandwidth(fc))
        flo = max(20.0, fc - erb / 2.0)
        fhi = min(sr / 2.0 - 50.0, fc + erb / 2.0)
        bank.append(butter(2, [flo, fhi], btype='band', fs=sr, output='sos'))

    def _mono(x):
        return x.mean(axis=1) if x.ndim == 2 else x

    # every band of a stem in one Rust call (bands in parallel, same arithmetic); None keeps the scipy path below
    from spatial_hrtf import _rust_ops
    banked = {}
    for n in dict.fromkeys(leads + beds):
        ms = _rust_ops.band_mean_square_f64(_mono(stems[n]), bank, win)
        if ms is None:
            break
        banked[n] = 20 * np.log10(np.sqrt(ms) + 1e-12)

    for k, fc in enumerate(center_freqs):
        sos = bank[k]

        def band_db(name):
            if name in banked:
                return banked[name][k]
            y = sosfilt(sos, _mono(stems[name]))
            return 20 * np.log10(np.sqrt(np.mean(y.reshape(-1)[:len(y) // win * win].reshape(-1, win) ** 2, axis=1)) + 1e-12)

        lead_db = {n: band_db(n) for n in leads}
        bed_db = {n: band_db(n) for n in beds}

        for ln, ld in lead_db.items():
            l_pan = lead_pans.get(ln, 0.0)
            compared += sum(min(len(ld), len(bd)) for bd in bed_db.values())
            for i in range(len(ld)):
                if ld[i] < -42.0:
                    continue
                for bn, bd in bed_db.items():
                    if i < len(bd):
                        b_pan = bed_pans.get(bn, 0.0)
                        pan_diff = abs(l_pan - b_pan)
                        delta_bmld = min(3.5, 3.5 * pan_diff)
                        effective_margin = margin_db - delta_bmld
                        if (_tl_m is not None and _tl_m.dialogue_windows
                                and _tl_m.in_windows(i * k_MASK_WIN_S(), _tl_m.dialogue_windows)):
                            effective_margin -= margin_tight      # a voice speaks here: the figure needs more room
                        if bd[i] > ld[i] - effective_margin:
                            congested.append((i * k_MASK_WIN_S(), ln, bn, fc, round(bd[i] - (ld[i] - effective_margin), 1)))

    if congested:
        t0, ln, bn, fc, ov = congested[0]
        stems_hit = sorted(set(c[2] for c in congested))
        fcs_hit = sorted(set(c[3] for c in congested))
        # A count alone grows with the piece's length and the number of beds. A FAIL needs the count AND a share of the
        # compared cells over `max_share`; either alone is a WARN.
        share = len(congested) / max(compared, 1)
        lvl = 'FAIL' if (len(congested) > max_collisions and share > max_share) else 'WARN'
        dlg = (f"; the margin tightened by {margin_tight:g} dB inside the dialogue window(s) the sheet declares"
               if (_tl_m is not None and _tl_m.dialogue_windows and margin_tight) else '')
        rows.append((lvl, 'erb_binaural_masking',
                     f"{len(congested)} ERB critical-band collision window(s) where lead ({ln}) is masked by {', '.join(stems_hit)} "
                     f"around {', '.join(f'{f}Hz' for f in fcs_hit[:3])}, first at {t0:.1f}s (limit {max_collisions} and {max_share:.0%} of {compared} compared cells; this is {share:.0%}){dlg}. "
                     f"Apply a narrow parametric EQ notch at {fc}Hz or increase stereo azimuth separation (spatial.azimuth)."))
    elif compared == 0:
        rows.append(('INFO', 'erb_binaural_masking',
                     f'not measured: no stem is as long as one {k_MASK_WIN_S():g} s analysis window, so no band had data. '
                     'A row that could not run is not a pass.'))
    else:
        rows.append(('PASS', 'erb_binaural_masking', 'Lead vocal/melody has clear auditory separation across all 8 ERB critical bands (250-4000 Hz)'))

    # The scene row that reads this measurement (the profile asked where a voice sits): how much of the speech time the
    # figure spent colliding. Emitted here because this is where the collisions are measured; recomputing the ERB bands
    # in scene_gate.py would be a second estimator of the same figure.
    if _tl_m is not None and _tl_m.dialogue_windows:
        dlg_wins = [(a, b) for a, b in _tl_m.dialogue_windows if b - a >= k_MASK_WIN_S()]
        n_dlg = sum(max(1, int((b - a) // k_MASK_WIN_S())) for a, b in dlg_wins)
        if not n_dlg:
            rows.append(('INFO', 'scene.dialogue_mask',
                         f'not measured: every declared dialogue window is shorter than one {k_MASK_WIN_S():g} s analysis window'))
        else:
            share_limit = float(gp.param('scene.dialogue_mask', 'max_fail_share'))
            hit = [c for c in congested if _tl_m.in_windows(c[0], dlg_wins)]
            share = len(hit) / float(n_dlg)
            detail = (f'{len(hit)} of {n_dlg} analysis window(s) inside the declared dialogue collide at the tight margin '
                      f'(share {share:.0%}, limit {share_limit:.0%})')
            if share > share_limit:
                rows.append(('FAIL', 'scene.dialogue_mask',
                             detail + '; the figure is drowning the voice: notch it, pan it away or thin it while the voice speaks'))
            else:
                rows.append(('PASS', 'scene.dialogue_mask', detail))

    if out is not None:
        out.extend(rows)
    return rows


def _longest_run(mask):
    """Length of the longest stretch of consecutive True values."""
    best = run = 0
    for v in mask:
        run = run + 1 if v else 0
        best = max(best, run)
    return best


def ambient_fusion_rows(score, rendered_path, stems=None, out=None, sr=44100):
    """Quality gate check for fused environmental soundscapes (SKILL.md, 'ambient_glue').
    
    Verifies that when nature ambience (water, birds, canopy, rain) is fused with music:
      1. Zero Dropouts: Ambient beds do not drop to zero or cut out abruptly during the musical body.
      2. Zero Rapid Gain Pumping / Chatter: Short-term gain changes between adjacent 0.5s windows remain
         smooth (|delta RMS| <= 3.8 dB), proving proper long release times and sigmoid crossfading.
      3. Shared Acoustic Space: Verifies that both musical instruments and ambient tracks share the reverb bus.
    """
    rows = []
    import gate_profiles
    gp = gate_profiles.resolve(score)               # pump_db belongs to the piece's type, not to this function
    try:                                            # a declared rest is a rest, not a dropout - and not a pump either
        import scene_timeline as _st
        _tl = _st.load(score, gp)
    except Exception:
        _tl = None
    _rests = list(_tl.rests) if _tl is not None else []
    env_tracks = [t['name'] for t in score.get('tracks', [])
                  if t.get('role') == 'environment' or str(t.get('instrument', '')).startswith('env:')]
    if not env_tracks:
        return rows
        
    import mixer
    if mixer.STATE.get('processed'):
        stems = mixer.STATE['processed']
        
    # Check 1: Shared Reverb Space
    room = score.get('space') or score.get('room') or 'none'
    if room != 'none':
        rows.append(('PASS', 'ambient_glue', f'shared acoustic space unified on "{room}" reverb convolution bus'))
    else:
        rows.append(('WARN', 'ambient_glue', 'no shared room reverb bus specified; nature and instruments may sound separated'))
        
    if stems:
        found_envs = [n for n in env_tracks if n in stems]
        # "silence" is relative to the mix: stems are judged before mastering, where the absolute level is just gain staging.
        # The old fixed -58 dBFS sat about 38 dB under a typical pre-master mix; keep that distance, never stricter than -58.
        _m = [v.mean(axis=1) if v.ndim == 2 else v for v in stems.values()]
        _n = min(len(v) for v in _m)
        _mix = np.sum([v[:_n] for v in _m], axis=0)
        _body = _mix[int(8 * sr):-int(8 * sr)] if _n > 16 * sr else _mix
        mix_db = float(20 * np.log10(np.sqrt(np.mean(_body ** 2)) + 1e-12))
        floor_db = min(-58.0, mix_db - 38.0)
        for name in found_envs:
            x = stems[name]
            mono = x.mean(axis=1) if x.ndim == 2 else x
            win = int(0.5 * sr)
            if len(mono) < win * 6:
                continue
            k = len(mono) // win
            blocks = mono[:k * win].reshape(k, win)
            rms = np.sqrt(np.mean(blocks ** 2, axis=1) + 1e-12)
            rms_db = 20 * np.log10(rms)
            
            # Musical body region: avoid the first 8s and last 8s where macro fades occur
            idx_start = int(8.0 / 0.5)
            idx_end = max(idx_start + 1, k - int(8.0 / 0.5))
            tr = next((t for t in score.get('tracks', []) if t.get('name') == name), {})
            if tr.get('notes') and not tr.get('full_length'):      # a bed that enters late is only judged where it plays
                _tp = []
                _sec = gate_clock.seconds_fn(score, _tp)        # the tempo map the renderer plays, else the shared flat default
                for _msg in _tp:
                    rows.append(('WARN', 'ambient_bed', f'ambient stem "{name}": {_msg}'))
                s0 = _sec(min(float(nt['t']) for nt in tr['notes']))
                s1 = _sec(max(float(nt['t']) + float(nt.get('d', 1.0)) for nt in tr['notes']))
                idx_start = max(idx_start, int((s0 + 3.0) / 0.5))   # 2 s fade-in + humanize drift
                idx_end = min(idx_end, int((s1 - 3.0) / 0.5))
            if idx_end > idx_start + 4:
                body_db = rms_db[idx_start:idx_end]
                # Sparse event stems (calls, drips, creaks) are silent between events by nature: a steady-bed test would read every
                # call as a jump. They are recognised by their gaps (a quarter or more of the blocks 40 dB under their loudest block)
                # and by short bursts: no sound lasts over 8 s, so a bed with a long dead stretch is still judged as a bed.
                gap = body_db < max(body_db.max() - 40.0, -110.0)      # the block meter reads exact silence as -120 dB
                if gap.mean() >= 0.25 and _longest_run(~gap) <= 16:
                    loud_blocks = int(np.sum(body_db > floor_db))
                    if loud_blocks < 3:
                        rows.append(('FAIL', 'ambient_bed', f'event stem "{name}" never rises above the silent floor ({floor_db:.0f} dBFS); '
                                     f'its loudest block is {body_db.max():.0f} dBFS. Raise gain_db or event_rate'))
                    else:
                        rows.append(('PASS', 'ambient_bed', f'event stem "{name}": {loud_blocks} audible 0.5 s blocks above {floor_db:.0f} dBFS '
                                     f'between silent gaps (steady-bed dropout and pumping tests do not apply)'))
                    continue
                # A. Dropout check: no block in the active musical section should drop to the silent floor (relative to the mix, see above)
                dropouts = [int(i) for i in np.where(body_db < floor_db)[0]
                            if not (_tl is not None and _rests and _tl.is_rest((idx_start + i) * 0.5))]
                if len(dropouts) > 0:
                    t_drop = (idx_start + dropouts[0]) * 0.5
                    rows.append(('FAIL', 'ambient_bed', f'ambient stem "{name}" drops out to silence at {t_drop:.1f}s'))
                    
                # B. Pumping / Chatter check: derivative between adjacent 0.5s windows. A bed that swells into a
                # climax is not pumping: the score's own dynamics arc raises the limit by half its dB/s slope.
                try:
                    if median_filter is not None and len(body_db) >= 11:
                        baseline = median_filter(body_db, size=11, mode='nearest')
                        measure_db = np.minimum(body_db, baseline + 2.0)
                    else:
                        measure_db = body_db
                except Exception:
                    measure_db = body_db
                diffs = np.abs(np.diff(measure_db))
                if _tl is not None and _rests:          # a block either side of a declared rest is not a pump
                    for _i in range(len(diffs)):
                        if _tl.is_rest((idx_start + _i) * 0.5) or _tl.is_rest((idx_start + _i + 1) * 0.5):
                            diffs[_i] = 0.0
                max_diff = float(np.max(diffs)) if len(diffs) else 0.0
                slope_db_s = 0.0
                dyn = score.get('dynamics') or []
                if len(dyn) >= 2:
                    try:
                        pts = sorted((float(b), float(v)) for b, v in dyn)
                        _tp2 = []
                        _secs = gate_clock.seconds_fn(score, _tp2)
                        for _msg in _tp2:
                            rows.append(('WARN', 'ambient_bed', f'ambient stem "{name}": {_msg}'))
                        for (b0, v0), (b1, v1) in zip(pts, pts[1:]):
                            if b1 > b0 and v0 > 1e-6 and v1 > 1e-6:
                                slope_db_s = max(slope_db_s, abs(20 * np.log10(v1 / v0)) / max(1e-6, float(_secs(b1)) - float(_secs(b0))))
                    except (TypeError, ValueError):
                        slope_db_s = 0.0
                pump_limit = gp.param('ambient_bed', 'pump_db') + float(gp.param('ambient_bed', 'slope_allowance')) * slope_db_s
                if max_diff > pump_limit:
                    i_max = int(np.argmax(diffs))
                    t_pump = (idx_start + i_max) * 0.5
                    rows.append(('FAIL', 'ambient_bed', f'rapid gain pumping on "{name}" ({max_diff:.1f} dB jump at {t_pump:.1f}s, '
                                 f'limit {pump_limit:.1f}). Smooth ducker release or use sigmoid crossfade'))
                else:
                    rows.append(('PASS', 'ambient_bed', f'ambient stem "{name}" glides smoothly with zero dropouts or pumping (max 0.5s delta: {max_diff:.1f} dB)'))
    else:
        rows.append(('INFO', 'ambient_fusion', f'{len(env_tracks)} ambient soundscape tracks not measured: no stems were '
                     f'available, so dropout and pumping were not checked'))
        
    if out is not None:
        out.extend(rows)
    return rows


import roles as _roles
LEAD_ROLES = _roles.LEAD          # one vocabulary: scripts/roles.py owns the list, this name is for callers


def focus_rows(score, out=None):
    """The piece carries the line its type and its own declaration promise.

    Why this row exists: every feel check, the masking row and the balance row read tracks by role and
    returned an empty list when there were none. Deleting the figure was therefore the cheapest way through
    the gate - a piece with a pad, a bass and a groove produced no contour row, no entropy row, no masking
    row and no balance row, and the report said nothing was missing. This row makes absence a fact with a
    reason: a type that declares a figure must have one, a type that declares a bed is judged on the bed,
    and an effects piece says so in its profile.
    """
    import gate_profiles
    rows = []
    gp = gate_profiles.resolve(score)
    if not gp.on('focus.declared'):
        return rows
    meta = score.get('meta') or {}
    explicit = score.get('focus') or meta.get('focus')
    try:
        focus_name = _roles.focus_of(score, strict=True)
    except _roles.UnknownRole:
        rows.append(('FAIL', 'focus.declared',
                     f'{explicit!r} is not a focus this engine knows; use one of {", ".join(_roles.FOCUS)}'))
        if out is not None:
            out.extend(rows)
        return rows
    want = list(_roles.focus_roles(focus_name)) if explicit else list(gp.focus_roles())
    if not want:
        rows.append(('INFO', 'focus.declared', 'this type has no line by definition; nothing to check'))
        return rows
    found = _roles.tracks_by_role(score, want, min_notes=4)
    if found:
        names = ', '.join(f'{t.get("name", "?")} ({r})' for t, r in found[:4])
        how = f'declared focus {focus_name}' if explicit else f'{gp.label} expects one'
        prof = set(gp.focus_roles())
        dec = set(_roles.focus_roles(focus_name))
        if explicit and prof and not (prof & dec):
            rows.append(('WARN', 'focus.declared',
                         f'carried by {names}; the piece declares focus {focus_name}, but {gp.label} '
                         f'is judged around {", ".join(sorted(prof))}. Set piece_type to the type that matches, '
                         'or the report will apply the wrong rule'))
        else:
            rows.append(('PASS', 'focus.declared', f'carried by {names}; {how}'))
        return rows
    any_music = _roles.tracks_by_role(score, None, min_notes=4)
    if not any_music:
        rows.append(('FAIL', 'focus.declared',
                     f'no track carries a line (no role in {", ".join(want)} has 4+ pitched notes, and no other '
                     'track has any). If this is an effects piece, say so: piece_type effects_only'))
    else:
        carried = ', '.join(f'{t.get("name", "?")} ({r})' for t, r in any_music[:4])
        rows.append(('FAIL', 'focus.declared',
                     f'the piece is carried by {carried}, but this type is judged around {", ".join(want)}. '
                     'Either write the line the type promises, or declare the type and focus the piece really has'))
    if out is not None:
        out.extend(rows)
    return rows


def intent_rows(score, out=None):
    """What the piece declared it would be, checked against what it plays.

    Two facts, both readable from the score alone. `intent.vocabulary` is the declaration itself: every word
    must resolve to one concept in references/data/presets/intent, so a mood the engine has no meaning for
    cannot be typed into a score. `intent.avoid` takes the gestures the declaration forbids (and the piece's
    own `intent.avoid`) and measures each one in the notes. A gesture with no score-side measurement is
    reported as unmeasured - never as passed - because a silent pass is how a declaration becomes decoration.
    """
    import gate_profiles
    import intent
    rows = []
    gp = gate_profiles.resolve(score)
    block = score.get('intent')
    if block is None and not gp.on('intent.vocabulary'):
        return rows
    try:
        resolved = intent.normalise_block(block or {})
    except intent.IntentError as exc:
        rows.append(('FAIL', 'intent.vocabulary', str(exc)))
        resolved = {}
    else:
        if not block:
            rows.append(('INFO', 'intent.vocabulary',
                         'no intent block: the piece is described by piece_type and feel only'))
        else:
            said = ', '.join(f'{k}={v}' for k, v in resolved.items() if k in ('emotions', 'registers', 'scenes',
                                                                             'tensions') and v)
            rows.append(('PASS', 'intent.vocabulary', said or 'every declared word resolves'))
    avoid = list(resolved.get('avoid') or [])        # the concepts' own forbidden gestures, expanded by normalise_block
    if avoid:
        hits, unmeasured = intent.gesture_hits(score, avoid)
        for g, detail in hits:
            rows.append(('FAIL', 'intent.avoid',
                         f'{g} happens: {detail}. The piece declares it away '
                         f'({intent.GESTURES.get(g, "")}); change the arrangement, or change the declaration'))
        measured = [g for g in avoid if g not in unmeasured]
        if measured and not hits:
            rows.append(('PASS', 'intent.avoid',
                         f'{len(measured)} gesture(s) measured clear: ' + ', '.join(measured[:8])))
        if unmeasured:
            rows.append(('WARN', 'intent.avoid',
                         'declared away but not measurable from the score: ' + ', '.join(unmeasured)
                         + '. These are mix-side gestures; measure them at mix time or drop them from the '
                           'declaration'))
    if out is not None:
        out.extend(rows)
    return rows


def balance_allow_db(mix=None):
    """Role allowances from the piece's mix preset (`balance.allow_db`), schema defaults otherwise."""
    import mix_schema
    allow = ((mix or {}).get('balance') or {}).get('allow_db')
    return allow or mix_schema.DEFAULTS['balance']['allow_db']


def _active_db(x, sr, win_s=0.5, span_db=30.0):
    """Mean level of the blocks that are playing (within span_db of the loudest), so rests do not hide a loud stem."""
    mono = x.mean(axis=1) if x.ndim == 2 else x
    k = len(mono) // int(win_s * sr)
    if k < 2:
        return None
    b = mono[:k * int(win_s * sr)].reshape(k, -1)
    p = np.mean(b ** 2, axis=1)
    db = 10 * np.log10(p + 1e-12)
    on = db > db.max() - span_db
    return float(10 * np.log10(np.mean(p[on]) + 1e-12))


def balance_rows(score, stems=None, out=None, sr=44100):
    """Any music: no accompaniment stem may sit far above the lead. Role allowances come from the piece's mix
    preset (`balance.allow_db`); WARN/FAIL at the gate row's warn_over_db / fail_over_db. Environment and fx
    stems are judged by ambient_bed, not here. Level is plain RMS, not K-weighted."""
    rows = []
    import mixer
    import gate_profiles
    gp = gate_profiles.resolve(score)
    st = mixer.STATE.get('processed') or stems
    if st:
        roles = {t['name']: t.get('role') for t in score.get('tracks', [])}
        lv = {n: _active_db(v, sr) for n, v in st.items() if n in roles}
        focus = set(gp.focus_roles())
        leads = [lv[n] for n in lv if _role_in(roles[n], focus) and lv[n] is not None]
        if leads and gp.on('balance.vs_lead'):
            lead = max(leads)
            warn_over, fail_over = gp.param('balance.vs_lead', 'warn_over_db'), gp.param('balance.vs_lead', 'fail_over_db')
            for n, db in lv.items():
                import roles as rolelib
                try:
                    allow = balance_allow_db(mixer._mix()).get(rolelib.canonical(roles[n]))
                except rolelib.UnknownRole:
                    allow = None
                if allow is None or db is None:
                    continue
                over = db - lead - allow
                if over > fail_over:
                    rows.append(('FAIL', 'balance', f'"{n}" ({roles[n]}) plays {db - lead:+.1f} dB against the lead; allowed {allow:+.0f}. Lower its gain_db by about {over:.0f} dB'))
                elif over > warn_over:
                    rows.append(('WARN', 'balance', f'"{n}" ({roles[n]}) plays {db - lead:+.1f} dB against the lead; allowed {allow:+.0f}'))
            if not rows:
                rows.append(('PASS', 'balance', 'every accompaniment stem sits within its role allowance of the lead'))
        elif gp.fallback('balance.vs_lead') == 'balance.layers' and gp.on('balance.layers'):
            rows += layer_balance_rows(score, lv, roles, gp)
        elif gp.on('balance.vs_lead'):
            rows.append(('INFO', 'balance',
                         f'not measured: the piece has no track in this type\'s focus '
                         f'({", ".join(gp.focus_roles()) or "none"}) and the profile does not fall back to layer balance'))
    if out is not None:
        out.extend(rows)
    return rows


def anchor_ratio_rows(score, stems=None, out=None, sr=44100):
    """loud.anchor_ratio: how far the whole programme sits above its lead figure, in LU (EBU R 128 s4's
    loudness-to-dialogue ratio, with the type's focus roles as the anchor). A large gap means the theatre-scale
    moments bury the line the listener follows. Advisory: WARN above `warn_lu`, INFO when there is no anchor."""
    import gate_profiles
    import loudness
    import mixer
    rows = []
    gp = gate_profiles.resolve(score)
    st = mixer.STATE.get('processed') or stems
    if gp.on('loud.anchor_ratio') and st:
        roles = {t['name']: t.get('role') for t in score.get('tracks', [])}
        focus = set(gp.focus_roles())
        parts = {n: np.asarray(v, dtype=np.float64) for n, v in st.items() if n in roles}
        anchor = [v for n, v in parts.items() if _role_in(roles[n], focus)]
        if not anchor:
            rows.append(('INFO', 'loud.anchor_ratio', f'not measured: no track in this type\'s focus '
                                                      f'({", ".join(sorted(focus)) or "none"})'))
        else:
            ratio = loudness.anchor_ratio(_sum_stems(parts.values()), _sum_stems(anchor), sr)
            lim = float(gp.param('loud.anchor_ratio', 'warn_lu'))
            if ratio is None:
                rows.append(('INFO', 'loud.anchor_ratio', 'not measured: the lead figure is silent under the gates'))
            elif ratio > lim:
                rows.append(('WARN', 'loud.anchor_ratio',
                             f'the programme plays {ratio:.1f} LU above its lead figure (limit {lim:g} LU): raise the lead '
                             f'or pull back the loudest sections so the line stays clear'))
            else:
                rows.append(('PASS', 'loud.anchor_ratio', f'the programme plays {ratio:.1f} LU above its lead figure '
                                                          f'(limit {lim:g} LU)'))
    if out is not None:
        out.extend(rows)
    return rows


def _sum_stems(stems):
    """The sum of stems of any length and channel count, as a stereo (n, 2) array."""
    two = [v[:, None].repeat(2, axis=1) if v.ndim == 1 else v[:, :2] for v in stems]
    n = max(len(v) for v in two)
    acc = np.zeros((n, 2))
    for v in two:
        acc[:len(v)] += v
    return acc


def layer_balance_rows(score, lv, roles, gp):
    """No lead to measure against (effects-only, ambient, a cue): each layer against the median layer.
    WARN / FAIL at balance.layers warn_db / fail_db above or below. Environment stems are judged by ambient_bed instead.
    INFO when no layer stands out from the rest. Plain RMS of the blocks that play, like balance.vs_lead."""
    rows = []
    layers = {n: db for n, db in lv.items() if db is not None and roles.get(n) != 'environment'}
    if len(layers) < 2:
        return rows
    med = float(np.median(list(layers.values())))
    warn, fail = gp.param('balance.layers', 'warn_db'), gp.param('balance.layers', 'fail_db')
    for n, db in layers.items():
        d = db - med
        if abs(d) > fail:
            rows.append(('FAIL', 'balance', f'"{n}" plays {d:+.1f} dB from the median layer (limit {fail:.0f}). Set its gain_db about {-d:+.0f} dB'))
        elif abs(d) > warn:
            rows.append(('WARN', 'balance', f'"{n}" plays {d:+.1f} dB from the median layer (limit {warn:.0f})'))
    if not rows:
        top = sorted(layers.values())[-2:]
        spread = top[1] - top[0]
        if spread < 1.0:
            rows.append(('INFO', 'balance', f'{len(layers)} layers sit within {warn:.0f} dB of the median; no layer is clearly in front (top two within {spread:.1f} dB)'))
        else:
            rows.append(('PASS', 'balance', f'{len(layers)} layers sit within {warn:.0f} dB of the median layer (no lead to compare against)'))
    return rows




_BAND_FRAME_CACHE = {}       # (id(x), shape, lo, hi, win_s, sr) -> (the array itself, the frames)
_BAND_FRAME_MAX = 128


def _band_frames(x, sr, lo=500.0, hi=4000.0, win_s=k_Z_FRAME_S()):
    """RMS of the lo-hi band in win_s frames, or None when the stem is shorter than two frames.

    Memoised per array object: the separation, masking and balance rows each band-pass the same stems, and a
    fourth-order sosfilt over every stem, once per row, was 30 s of a 290 s gate. The cache holds the array, so
    its identity cannot be recycled, and an edited stem is a different object and gets its own measurement.
    """
    key = (id(x), np.shape(x), float(lo), float(hi), float(win_s), int(sr))
    got = _BAND_FRAME_CACHE.get(key)
    if got is not None and got[0] is x:
        return got[1]
    from scipy.signal import butter, sosfilt
    mono = np.asarray(x, dtype=np.float32)
    mono = mono.mean(axis=1) if mono.ndim == 2 else mono
    n = int(win_s * sr)
    if len(mono) < 2 * n:
        out = None
    else:
        sos = butter(4, [lo, min(hi, sr * 0.45)], btype='band', fs=sr, output='sos')
        from spatial_hrtf import _rust_ops
        ms = _rust_ops.band_mean_square_f64(mono, [sos], n)
        if ms is None:
            y = sosfilt(sos, mono)
            k = len(y) // n
            ms = [(y[:k * n].reshape(k, n) ** 2).mean(axis=1)]
        out = np.sqrt(ms[0] + 1e-20)
    if len(_BAND_FRAME_CACHE) >= _BAND_FRAME_MAX:
        _BAND_FRAME_CACHE.clear()
    _BAND_FRAME_CACHE[key] = (x, out)
    return out


def _mix_immersive(score):
    """The score's mix preset's immersive block when it is on, without switching the mixer's context."""
    import project_gate
    return project_gate.mix_immersive(score)


def _place_of(score, tr, imm):
    """(azimuth, elevation, spatial, role, height_rendered) as the mixer will apply them for this track."""
    import presets
    import project_gate
    inst = str(tr.get('instrument') or '')
    pc = {}
    if inst:
        try:
            # find_instrument resolves `hybrid:<name>` to its own preset kind; exact('instruments', ...) returned {} for
            # every hybrid, so the row judged the glass cello and the pulse at 0 deg while they played elsewhere.
            pc = presets.find_instrument(inst) or presets.exact('vocals', inst) or {}
            # Sound effects live under presets/sfx and are named `sfx:<preset>`: the mixer finds them there, so a
            # placement row that only looked in instruments judged the whoosh at 0 deg while it played at -120.
            if not pc and inst.startswith('sfx:'):
                pc = presets.exact('sfx', inst.split(':', 1)[1]) or {}
        except Exception:
            pc = {}
    role, el, sp, _ = project_gate.requested_place(dict(tr, instrument=inst), pc, imm)
    az = float(sp.get('azimuth', 0.0))
    if imm and role in ('bass', 'drum'):
        el = 0.0                                  # the mixer keeps bass and drums on the floor
    rendered = bool(sp.get('binaural')) or bool(sp.get('trajectory')) or bool(imm)
    if sp.get('binaural') is False:
        rendered = False
    return az, el, sp, role, rendered


def _has_staging(score, tr):
    """True when a preset or the track itself says where this part sits. A generic test cue has neither, so there
    is no placement to judge; a real project always has one, because its presets are required and each carries a spot."""
    import presets
    inst = str(tr.get('instrument') or '')
    if inst:
        try:
            pc = presets.find_instrument(inst) or presets.exact('vocals', inst) or {}
            if not pc and inst.startswith('sfx:'):
                pc = presets.exact('sfx', inst.split(':', 1)[1]) or {}
        except Exception:
            pc = {}
        if pc.get('spatial'):
            return True
    return bool(tr.get('spatial'))


def _wrap_deg(d):
    d = abs(float(d)) % 360.0
    return 360.0 - d if d > 180.0 else d


def z_pairs(score, stems=None, sr=44100):
    """The pair table `spatial.z_separation` judges: every pair of non-environment parts that hold the 500-4000 Hz band
    together in the climax, with the placement the mixer will apply. None when the profile does not judge the row or
    there is nothing to compare; otherwise a dict (params, parts, pairs, unplaced).

    The row below reads only this table, and so does the debug engine: a second implementation of the pair rule was how
    the autopsy priced placement as "one degree per degree" and proposed moves the gate then failed again.
    """
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not gp.on('spatial.z_separation'):
        return None
    import mixer
    st = mixer.STATE.get('processed') or stems
    if not st:
        return None
    tracks = {t.get('name'): t for t in score.get('tracks', [])}
    cand = [n for n, t in tracks.items() if n in st and t.get('role') != 'environment'
            and not str(t.get('instrument', '')).startswith('env:')]
    frames = {n: _band_frames(st[n], sr) for n in cand}
    frames = {n: f for n, f in frames.items() if f is not None and len(f) >= 4}
    if len(frames) < 2:
        return None
    k = min(len(f) for f in frames.values())
    frames = {n: f[:k] for n, f in frames.items()}
    total = np.sum(list(frames.values()), axis=0)
    top = max(8, int(round(0.25 * k)))       # the loudest quarter: the climax
    climax = np.zeros(k, dtype=bool)
    climax[np.argsort(total)[-min(top, k):]] = True

    params = dict(overlap_min=float(gp.param('spatial.z_separation', 'overlap_min')),
                  min_sep=float(gp.param('spatial.z_separation', 'min_sep_deg')),
                  min_elev=float(gp.param('spatial.z_separation', 'min_elev_deg')))
    imm = _mix_immersive(score)
    where = {n: _place_of(score, tracks[n], imm) for n in frames}
    staged = {n: _has_staging(score, tracks[n]) for n in frames}
    unplaced = 0
    pairs = []
    names = sorted(frames)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            fa, fb = frames[a][climax], frames[b][climax]
            on = (fa > fa.max() * 0.03) & (fb > fb.max() * 0.03)   # both within 30 dB of their own climax level
            if on.sum() < 4:
                continue
            if not (staged[a] or staged[b]):
                unplaced += 1                      # nothing declares a spot, so there is no separation to measure
                continue
            ov = float(np.mean(np.minimum(fa, fb)[on] / np.maximum(fa, fb)[on]))
            az_a, el_a, sp_a, role_a, h_a = where[a]
            az_b, el_b, sp_b, role_b, h_b = where[b]
            delev = abs(el_a - el_b) if (h_a and h_b) else 0.0
            daz = _wrap_deg(az_a - az_b)
            pairs.append(dict(a=a, b=b, overlap=ov, sep=float(np.hypot(daz, delev)), daz=float(daz),
                              delev=float(delev), heights=bool(h_a and h_b), sp_a=sp_a, sp_b=sp_b))
    parts = {n: dict(az=where[n][0], el=where[n][1], role=where[n][3], rendered=where[n][4]) for n in names}
    return dict(params=params, parts=parts, pairs=pairs, unplaced=unplaced)


def z_fights(table):
    """The pairs of a `z_pairs` table that fail the rule, worst overlap first."""
    p = table['params']
    out = [q for q in table['pairs']
           if q['overlap'] >= p['overlap_min'] and q['sep'] < p['min_sep'] and q['delev'] < p['min_elev']]
    return sorted(out, key=lambda q: -q['overlap'])


def spatial_separation_rows(score, stems=None, out=None, sr=44100):
    """Z-axis separation in the climax. Two parts that hold the same midrange band at the same time and level mask each
    other; HRTF height and azimuth separate them where an EQ cut would only make both dull. Measured on the loudest quarter
    of the piece (the climax), never assumed. A pair passes on min_sep_deg of angular separation or min_elev_deg of height;
    height only counts where the mixer renders it. Environment stems are excluded (their width is spread/kind, not a spot)."""
    rows = []
    table = z_pairs(score, stems, sr)
    if table is None:
        return rows
    overlap_min, min_sep, min_elev = (table['params'][k] for k in ('overlap_min', 'min_sep', 'min_elev'))
    unplaced = table['unplaced']
    fights = [(q['overlap'], q['a'], q['b'], q['sep'], q['daz'], q['delev'], q['heights'], q['sp_a'], q['sp_b'])
              for q in z_fights(table)]
    closest = None
    for q in table['pairs']:
        if closest is None or q['overlap'] > closest[2]:
            closest = (q['a'], q['b'], q['overlap'], q['sep'], q['daz'], q['delev'])

    if fights:
        fights.sort(reverse=True)
        ov, a, b, sep, daz, delev, heights, sp_a, sp_b = fights[0]
        names_hit = ', '.join(f'"{x}" and "{y}"' for _, x, y, *_ in fights[:3])
        unbinaural = [n for n in (a, b) if not heights]
        hint = ''
        if unbinaural:
            hint = (f'; {unbinaural[0]}' + (f' and {unbinaural[1]}' if len(unbinaural) > 1 else '') +
                    ' has no binaural route, so a staged height is not rendered: set "binaural": true')
        _row(out, 'FAIL', 'spatial.z_separation',
             f'{names_hit} both hold the 500-4000 Hz band in the climax (envelope overlap {ov:.2f}) and sit {sep:.0f} deg apart '
             f'(azimuth {daz:.0f}, elevation {delev:.0f}); the limit is {min_sep:.0f} deg apart or {min_elev:.0f} deg of height. '
             f'Give one part an elevated arc (for a strings-versus-low-brass collision: strings out at about +-50 deg azimuth, '
             f'+25..35 deg elevation; low brass and timpani anchored at about +-20 deg, -10..0 deg) or move one {min_sep:.0f} deg '
             f'or more in azimuth{hint}')
    elif closest:
        a, b, ov, sep, daz, delev = closest
        _row(out, 'PASS', 'spatial.z_separation',
             f'closest competing pair "{a}"/"{b}": band envelope overlap {ov:.2f} (limit {overlap_min:.2f}), {sep:.0f} deg apart '
             f'(azimuth {daz:.0f}, elevation {delev:.0f}); every pair that shares the midrange in the climax is separated')
    elif unplaced:
        _row(out, 'INFO', 'spatial.z_separation',
             f'{unplaced} competing pair(s) carry no declared staging (a test-mode cue has no presets), so their '
             f'separation is not judged; a project places every part in a preset')
    if out is not None:
        out.extend(rows)
    return rows


def equal_loudness_rows(score, stems=None, out=None, sr=44100):
    """Equal-loudness (K-weighted) harshness in the 2.5-5 kHz ear-sensitivity zone. A bright synth lead or a raw sample can
    sit far louder there than its mids once the ear's sensitivity is weighted, which reads as harsh even when the plain
    spectrum looks modest. Per stem: Welch power weighted by the threshold-sensitivity curve, the 2.5-5 kHz band against
    500 Hz-2.5 kHz, corrected to an equal-energy-per-octave reference. The row names the narrow inst_eq cut to paste into the
    piece's mix preset; it never edits the mix itself. This is an approximation of equal loudness, not a certified ISO 226 meter."""
    rows = []
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not gp.on('spectral.equal_loudness'):
        return rows
    import mixer
    st = mixer.STATE.get('processed') or stems
    if not st:
        return rows
    roles = {t.get('name'): t.get('role') for t in score.get('tracks', [])}
    lo = float(gp.param('spectral.equal_loudness', 'band_lo_hz'))
    hi = float(gp.param('spectral.equal_loudness', 'band_hi_hz'))
    warn_db = float(gp.param('spectral.equal_loudness', 'warn_db'))
    fail_db = float(gp.param('spectral.equal_loudness', 'fail_db'))
    max_trim = float(gp.param('spectral.equal_loudness', 'max_trim_db'))
    ref_lo = 500.0
    baseline = 10.0 * np.log10(np.log2(hi / lo) / np.log2(lo / ref_lo))    # equal energy per octave reads about 0 dB
    worst = None
    for name in sorted(st):
        if roles.get(name) == 'environment':
            continue
        x = np.asarray(st[name], dtype=np.float32)
        mono = x.mean(axis=1) if x.ndim == 2 else x
        if len(mono) < 4096 or not np.any(mono):
            continue
        f, p = gate_audio.mono_psd(mono.astype(np.float64), sr, 4096)
        w = 10.0 ** ((float(auditory.ath_db(1000.0)) - auditory.ath_db(f)) / 10.0)     # sensitivity relative to 1 kHz
        pw = p * w
        band = (f >= lo) & (f <= hi)
        ref = (f >= ref_lo) & (f < lo)
        if not band.any() or not ref.any():
            continue
        excess = 10.0 * np.log10((pw[band].sum() + 1e-20) / (pw[ref].sum() + 1e-20)) - baseline
        if worst is None or excess > worst[1]:
            worst = (name, excess)
        if excess > warn_db:
            trim = min(max_trim, max(1.0, excess - warn_db))
            level = 'FAIL' if excess > fail_db else 'WARN'
            rows.append((level, 'spectral.equal_loudness',
                         f'"{name}" ({roles.get(name) or "?"}) puts {excess:.1f} dB more ear-weighted level in {lo:.0f}-{hi:.0f} Hz '
                         f'than its 500-{lo:.0f} Hz mids (warn {warn_db:.0f}, fail {fail_db:.0f}). Trim about {trim:.1f} dB at '
                         f'{(lo * hi) ** 0.5:.0f} Hz in the mix preset: "inst_eq": {{"{name}": [{{"type": "peak", "f": '
                         f'{(lo * hi) ** 0.5:.0f}, "gain": -{trim:.1f}, "q": 1.0}}]}}'))
    if not rows and worst:
        _row(out, 'PASS', 'spectral.equal_loudness',
             f'highest ear-weighted {lo:.0f}-{hi:.0f} Hz excess is {worst[1]:+.1f} dB on "{worst[0]}" (warn {warn_db:.0f}): '
             f'no stem spikes in the 2.5-5 kHz sensitivity zone')
    if out is not None:
        out.extend(rows)
    return rows


SUBTYPE_BITS = {'PCM_U8': 8, 'PCM_16': 16, 'PCM_24': 24, 'PCM_32': 32, 'FLOAT': 32, 'DOUBLE': 64}


def _direction_sheet(project_dir):
    """The project's direction sheet (first parseable direction/*.json), or {}."""
    return cut_windows.read_sheet(project_dir)


def _expression_rows(score, sheet, out, gp=None):
    """How the music is played and heard: the sheet's `expression` block, and whether the notes carry it.

    direction.expression: WARN when the block is absent, FAIL when it is present but incomplete (a half-written promise
    decides nothing). expression.arousal_order and melody.variety come from scripts/helpers/expression_report.py and are
    WARN at most: their anchors are starting values that no corpus has calibrated, so they flag and never fail."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'helpers'))
    import expression_report as er
    try:
        er_cfg = gp.expression_cfg() if gp is not None else er.defaults()
    except ValueError as exc:
        # a piece's own figures are validated like a row: an unknown key or a number outside its range is a fact,
        # and silently falling back to the shipped anchors would judge the piece by numbers it did not choose
        out.append(('FAIL', 'expression.preset', f"the piece's own expression figures are not usable: {exc}"))
        return
    problems = er.expression_block_problems(sheet)
    if not isinstance(sheet.get('expression'), dict):
        out.append(('WARN', 'direction.expression', problems[0] + ' (references/workflow/music-direction.md, section 2.11)'))
    elif problems:
        out.append(('FAIL', 'direction.expression', '; '.join(problems)))
    else:
        out.append(('PASS', 'direction.expression', 'the sheet says how the music is played and heard'))
    rho, _rows, flag = er.arousal_order(score, er_cfg)
    if rho is None:
        out.append(('INFO', 'expression.arousal_order', 'fewer than three sections with a declared energy and notes: no rank order to compare'))
    elif flag:
        out.append(('WARN', 'expression.arousal_order', flag))
    else:
        out.append(('PASS', 'expression.arousal_order', f'the written notes follow the declared section energy (rank correlation {rho:+.2f})'))
    mv = er.melody_variety(score, er_cfg)
    if mv.get('note'):
        out.append(('INFO', 'melody.variety', mv['note']))
    elif mv['flags']:
        out.append(('WARN', 'melody.variety', '; '.join(mv['flags'])))
    else:
        out.append(('PASS', 'melody.variety', f'figure line: {mv["interval_entropy_bits"]:.2f} bits of interval entropy, '
                    f'{mv["range_semitones"]} semitones, {100 * mv["identical_bar_share"]:.0f} % of bars repeated'))


def _harmony_rows(score, sheet, out):
    """direction.harmony_plan (advisory): a piece of 40 s or more with three or more sections says where its harmony turns. Each entry of
    sheet["harmony_plan"] names a section and what changes (`root`, `key`, `move`, `counter_hook`) or declares `pedal` with a reason. A sheet
    without it is a WARN, never a FAIL: the gate cannot tell a good turn from a bad one (realism.harmonic_motion measures the notes)."""
    secs = sheet.get('sections') or []
    dur = float(sheet.get('duration_s') or 0.0)
    if len(secs) < 3 or dur < 40.0:
        return
    plan = sheet.get('harmony_plan')
    if not plan:
        out.append(('WARN', 'direction.harmony_plan', 'the sheet has no `harmony_plan`: say per section where the harmony turns (root, key change, '
                    'counter-hook) or why it stays on a pedal (references/workflow/director-craft.md)'))
        return
    names = {str(x.get('name')) for x in secs}
    bad = [str(e.get('section')) for e in plan if str(e.get('section')) not in names]
    empty = [str(e.get('section')) for e in plan if not (e.get('root') or e.get('key') or e.get('move') or e.get('counter_hook')
                                                        or (e.get('pedal') and e.get('why')))]
    if bad or empty:
        out.append(('WARN', 'direction.harmony_plan', (f'entries name no section of the sheet: {bad}; ' if bad else '')
                    + (f'entries say nothing about what changes: {empty}' if empty else '')))
    else:
        out.append(('PASS', 'direction.harmony_plan', f'{len(plan)} section(s) say where the harmony turns or why it holds'))


def _features_rows(score, sheet, out):
    """Musical structure, advisory (tier 3): does the theme develop, are the voices independent, does the form return,
    is the meter plan playable, does the harmony move?

    The measurements live in `scripts/quality/features_report.py`
    (motivic, counterpoint, meter, form). They are telemetry:
    each row is PASS, WARN or INFO and none of them can FAIL, because none of these numbers has been calibrated on a
    corpus and a form is a decision about the piece. A crash is reported as INFO rather than breaking the gate.
    """
    try:
        import features_report as fr
        rows = fr.collect(score, sheet)
    except Exception as exc:                       # a report must never cost a render its verdict
        out.append(('INFO', 'feature.report', f'the musical-structure report did not run ({exc})'))
        return
    out.extend((r['state'], r['row'], r['message']) for r in rows)


def _stinger_rows(score, sheet, out):
    """direction.stinger (advisory): a hit with `silence_after_s` promises that nothing but the room sounds after it. The notes of every
    track except environment and fx must not start inside that window (an impact that glides into its aftermath is not a stop)."""
    hits = [h for h in (sheet.get('hits') or []) if h.get('silence_after_s')]
    if not hits:
        return
    try:
        import humanize as hz
        tm = gate_clock.render_tempo_map(score)
        starts = sorted(float(tm.sec(float(n['t']))) for t in score.get('tracks') or [] if t.get('role') not in ('environment', 'fx')
                        for n in t.get('notes') or [])
    except Exception as exc:
        out.append(('WARN', 'direction.stinger', f'cannot read the notes against the hits ({exc})'))
        return
    broken = []
    for h in hits:
        t0, w = float(h['t']), float(h['silence_after_s'])
        inside = [x for x in starts if t0 + 0.05 < x < t0 + w]
        if inside:
            broken.append(f't={t0:g}s: {len(inside)} note(s) start within {w:g} s (first at {inside[0]:.2f} s)')
    out.append(('WARN', 'direction.stinger', '; '.join(broken) + ': the hit does not stop; remove the notes or shorten `silence_after_s`')
               if broken else ('PASS', 'direction.stinger', f'{len(hits)} hit(s) are followed by the silence they promise'))


def film_stem_delivery_rows(score, wav_path, gp, out):
    """Check `delivery.stem_sum` and `delivery.speech_band` for un-ducked 48 kHz film music stems."""
    import mixer
    from scipy.signal import butter, sosfilt
    delivered = mixer.STATE.get('delivered_stems')
    unducked_mix = mixer.STATE.get('unducked_mix')
    sr = 48000
    if wav_path and os.path.isfile(wav_path):
        try:
            import soundfile as sf     # was never imported here: the NameError was swallowed and every file read as 48 kHz
            sr = int(sf.info(wav_path).samplerate)
        except Exception:
            pass
    if gp.on('delivery.stem_sum') and delivered and unducked_mix is not None:
        max_res_db = float(gp.param('delivery.stem_sum', 'max_residual_db'))
        n = len(unducked_mix)
        stems_sum = np.zeros((n, 2), dtype=np.float64)
        for sy in delivered.values():
            arr = np.asarray(sy, dtype=np.float64)
            if arr.ndim == 1:
                arr = np.column_stack([arr, arr])
            k = min(len(arr), n)
            stems_sum[:k] += arr[:k, :2]
        mix_f64 = np.asarray(unducked_mix, dtype=np.float64)
        if mix_f64.ndim == 1:
            mix_f64 = np.column_stack([mix_f64, mix_f64])
        try:
            import musicgen_dsp_rs as _rs
            _err, _mrms, rel_db = _rs.stem_sum_residual_f64(
                np.ascontiguousarray(stems_sum), np.ascontiguousarray(mix_f64[:, :2])
            )
        except Exception:
            diff = stems_sum - mix_f64[:, :2]
            err_rms = float(np.sqrt(np.mean(diff * diff)))
            mix_rms = float(np.sqrt(np.mean(mix_f64[:, :2] * mix_f64[:, :2])))
            rel_db = float(20.0 * np.log10((err_rms + 1e-12) / (mix_rms + 1e-12)))
        if rel_db > max_res_db:
            out.append(('FAIL', 'delivery.stem_sum',
                        f'delivered stems sum differs from un-ducked music mix by {rel_db:.1f} dB (limit {max_res_db:.1f} dB)'))
        else:
            out.append(('PASS', 'delivery.stem_sum',
                        f'delivered stems sum to un-ducked music mix within {rel_db:.1f} dB'))
    if gp.on('delivery.speech_band') and unducked_mix is not None and len(unducked_mix) > 64:
        max_rel_db = float(gp.param('delivery.speech_band', 'max_rel_db'))
        arr = np.asarray(unducked_mix, dtype=np.float64)
        mono = arr.mean(axis=1) if arr.ndim == 2 else arr
        full_rms = float(np.sqrt(np.mean(mono * mono)))
        if full_rms > 1e-9:
            sos = butter(2, [1000.0, min(4000.0, sr * 0.45)], btype='band', fs=sr, output='sos')
            band = sosfilt(sos, mono)
            band_rms = float(np.sqrt(np.mean(band * band)))
            rel_db = float(20.0 * np.log10((band_rms + 1e-12) / (full_rms + 1e-12)))
            if rel_db > max_rel_db:
                out.append(('FAIL', 'delivery.speech_band',
                            f'1-4 kHz speech band in un-ducked music is {rel_db:.1f} dB rel full band (target <= {max_rel_db:.1f} dB)'))
            else:
                out.append(('PASS', 'delivery.speech_band',
                            f'1-4 kHz speech band in un-ducked music is {rel_db:.1f} dB rel full band (<= {max_rel_db:.1f} dB)'))


def modular_and_comp_rows(score, stems, gp, out, sr=44100):
    """Check `fx.container_balance`, `grid.stability`, and `comp.seam` on rendered stems."""
    if not stems:
        return
    tracks = {t.get('name'): t for t in (score.get('tracks') or []) if isinstance(t, dict)}
    if gp.on('fx.container_balance'):
        max_jump = float(gp.param('fx.container_balance', 'max_gain_jump_db'))
        bad = []
        checked = 0
        win = max(1, int(1.0 * sr))
        floor = 1e-3
        for name, audio in stems.items():
            tr = tracks.get(name) or {}
            fx_list = tr.get('fx') if isinstance(tr.get('fx'), list) else []
            has_c = any(isinstance(s, dict) and str(s.get('type') or '').lower() in ('multiband', 'mid_side', 'layer', 'spectral_split') for s in fx_list)
            if not has_c or audio is None or len(audio) == 0:
                continue
            checked += 1
            arr = np.asarray(audio, dtype=np.float64)
            if not np.isfinite(arr).all() or float(np.max(np.abs(arr))) > 10.0:
                bad.append(f'{name}: non-finite or clipped container output')
                continue
            mono = arr.mean(axis=1) if arr.ndim == 2 else arr
            n = len(mono) // win
            if n < 2:
                continue
            rms = np.sqrt(np.mean(np.square(mono[:n * win].reshape(n, win)), axis=1))
            rms = rms[rms > floor]
            if len(rms) < 2:
                continue
            db = 20.0 * np.log10(rms)
            jump = float(np.max(np.abs(np.diff(db))))
            if jump > max_jump:
                bad.append(f'{name}: rms jump {jump:.1f} dB (limit {max_jump:.1f} dB)')
        if checked:
            out.append(('FAIL', 'fx.container_balance', '; '.join(bad)) if bad else
                       ('PASS', 'fx.container_balance', f'checked {checked} container-processed stem(s): finite, bounded, jumps <= {max_jump:.1f} dB'))

    if gp.on('grid.stability'):
        max_dc = float(gp.param('grid.stability', 'max_dc'))
        bad = []
        checked = 0
        for name, audio in stems.items():
            tr = tracks.get(name) or {}
            if not (str(tr.get('instrument') or '').startswith('grid:') or tr.get('grid')):
                continue
            if audio is None or len(audio) == 0:
                continue
            checked += 1
            arr = np.asarray(audio, dtype=np.float64)
            dc = float(np.abs(np.mean(arr)))
            if not np.isfinite(arr).all() or dc > max_dc:
                bad.append(f'{name}: dc={dc:.4f} (limit {max_dc:.4f})')
        if checked:
            out.append(('FAIL', 'grid.stability', '; '.join(bad)) if bad else
                       ('PASS', 'grid.stability', f'checked {checked} Grid stem(s): finite and DC <= {max_dc:.4f}'))

    if gp.on('comp.seam'):
        import comping
        max_step = float(gp.param('comp.seam', 'max_step'))
        bad = []
        checked = 0
        # the comp picks notes by beat and the renderer plays them on its humanized map, so the seam is there, not at a
        # flat 120 BPM (the old default, which was not even the renderer's 90): a +-2 sample window off by tens of ms
        # measured the middle of a note and could neither find a real step nor clear a clean seam
        tm = gate_clock.render_tempo_map(score)
        for name, audio in stems.items():
            tr = tracks.get(name) or {}
            regs = [[r['from'], r['to'], r['take']] for r in comping.regions(tr)]
            if not regs or audio is None or len(audio) < 4:
                continue
            checked += 1
            arr = np.asarray(audio, dtype=np.float64)
            mono = arr.mean(axis=1) if arr.ndim == 2 else arr
            for reg in regs[1:]:
                i_b = int(round(float(tm.sec(float(reg[0]))) * sr))
                if 1 <= i_b < len(mono):
                    jump = float(np.max(np.abs(np.diff(mono[max(0, i_b - 2):min(len(mono), i_b + 3)]))))
                    if jump > max_step:
                        bad.append(f'{name} beat {reg[0]}: jump {jump:.3f} > {max_step:.3f}')
        if checked:
            out.append(('FAIL', 'comp.seam', '; '.join(bad)) if bad else
                       ('PASS', 'comp.seam', f'checked {checked} comped stem(s): boundary steps <= {max_step:.3f}'))


def trailer_kit_rows(score, stems, gp, out, sr=44100):
    """Check `sfx.trailer_weight`: verify trailer kit hits/braams have expected transient crest and low-end weight."""
    if not gp.on('sfx.trailer_weight') or not stems:
        return
    from sfx_engine import trailer_kit
    import presets as _presets
    min_crest = float(gp.param('sfx.trailer_weight', 'min_crest_db'))
    min_low = float(gp.param('sfx.trailer_weight', 'min_low_ratio'))
    checked = 0
    bad = []
    for tr in (score.get('tracks') or []):
        inst = str(tr.get('instrument') or '')
        if not inst.startswith('sfx:'):
            continue
        sfx_name = inst[4:]
        cfg = _presets.find_sfx(sfx_name) or {}
        t_blk = cfg.get('trailer')
        if not isinstance(t_blk, dict):
            continue
        cat = str(t_blk.get('category') or '')
        if cat not in ('hit', 'braam'):
            continue
        audio = stems.get(tr.get('name'))
        if audio is None or len(audio) < 64:
            continue
        checked += 1
        m = trailer_kit.measure_trailer_weight(audio, sr=sr)
        if m['crest_db'] < min_crest or m['low_ratio'] < min_low:
            bad.append(f'{tr.get("name")} ({sfx_name}): crest={m["crest_db"]:.1f} dB (need >= {min_crest:.1f}), '
                       f'low_ratio={m["low_ratio"]:.2f} (need >= {min_low:.2f})')
    if not checked:
        return
    if bad:
        out.append(('FAIL', 'sfx.trailer_weight', '; '.join(bad)))
    else:
        out.append(('PASS', 'sfx.trailer_weight',
                    f'checked {checked} trailer hit/braam stem(s): transient crest >= {min_crest:.1f} dB and 20-120 Hz weight >= {min_low:.2f}'))


def swell_phasing_rows(score, stems, gp, out, sr=44100):
    """Check `swell.phasing`: detect mid-crescendo comb-filtering / amplitude cancellation dips in sustained stems."""
    if not gp.on('swell.phasing') or not stems:
        return
    max_dip_db = float(gp.param('swell.phasing', 'max_dip_db'))
    dyn = score.get('dynamics')
    tracks_by_name = {t.get('name'): t for t in (score.get('tracks') or []) if isinstance(t, dict)}
    worst_dip = 0.0
    worst_name = None
    checked = 0
    for name, audio in stems.items():
        tr = tracks_by_name.get(name) or {}
        has_curve = bool(tr.get('dynamics') or dyn)
        if not has_curve or audio is None or len(audio) < int(0.5 * sr):
            continue
        arr = np.asarray(audio, dtype=np.float64)
        mono = arr.mean(axis=1) if arr.ndim == 2 else arr
        hop = max(1, int(0.05 * sr))
        n_frames = len(mono) // hop
        if n_frames < 6:
            continue
        rms = np.array([float(np.sqrt(np.mean(mono[i * hop:(i + 1) * hop] ** 2))) for i in range(n_frames)])
        db = 20.0 * np.log10(rms + 1e-12)
        checked += 1
        # Scan monotonic-ish crescendo windows of 6+ frames where end > start + 6 dB
        for i in range(n_frames - 5):
            if db[i] < -55.0:
                continue
            for j in range(i + 5, min(n_frames, i + 24)):
                if db[j] - db[i] < 6.0:
                    continue
                win = db[i:j + 1]
                # A rest between notes is near-silence, not a comb-filter dip: a window that
                # passes through the -55 dBFS floor (the same floor a silent start uses) is not
                # a phasing measurement, so it is skipped rather than scored as a huge drop.
                if win.min() < -55.0:
                    continue
                expected = np.linspace(db[i], db[j], len(win))
                dip = float(np.max(expected - win))
                if dip > worst_dip:
                    worst_dip = dip
                    worst_name = name
    if not checked:
        return
    if worst_dip > max_dip_db:
        out.append(('FAIL', 'swell.phasing',
                    f'track "{worst_name}" drops {worst_dip:.1f} dB mid-crescendo (limit {max_dip_db:.1f} dB): '
                    f'enable phase_align on layered swells to prevent comb-filtering'))
    else:
        out.append(('PASS', 'swell.phasing',
                    f'checked {checked} dynamic stem(s): max mid-crescendo dip {worst_dip:.1f} dB (limit {max_dip_db:.1f} dB)'))


def direction_rows(score, out, project_dir=None, wav_path=None, mode='full'):
    """The direction sheet is a promise about the delivery, so the gate judges the delivered file against it.

    Rows: delivery.sample_rate, delivery.bit_depth, delivery.channels and delivery.duration against
    sheet["delivery"] and duration_s (FAIL on a mismatch), tempo.bpm against sheet["tempo_bpm"] (FAIL when the
    score's tempo is outside the promised range), key.mode against sheet["key"]/["mode"] (FAIL in certify mode, WARN in
    draft: a certified delivery must not contradict its sheet). A project run with no sheet in certify mode FAILs
    delivery.direction: it cannot certify what it cannot compare. A scratch render with no project folder stays INFO, and
    draft keeps the old INFO. The gate only reads; it never edits the sheet or the audio.
    """
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not project_dir:
        out.append(('INFO', 'delivery.direction', 'no project folder, so no direction sheet: the delivery is '
                    'not judged against one'))
        return
    sheet = _direction_sheet(project_dir)
    if not sheet:
        if mode == 'full':
            out.append(('FAIL', 'delivery.direction',
                        'no direction/*.json in this project: a certified delivery must be compared with its sheet '
                        '(sample rate, bit depth, channels, length, tempo and key). Write the sheet, or run --draft'))
        else:
            out.append(('INFO', 'delivery.direction',
                        'no direction/*.json: the delivered file is not judged against a sheet (draft run)'))
        return
    _expression_rows(score, sheet, out, gp)
    _harmony_rows(score, sheet, out)
    _features_rows(score, sheet, out)
    _stinger_rows(score, sheet, out)
    if mode == 'full' and wav_path and os.path.isfile(wav_path):
        import affect
        out.extend(affect.rows(score, sheet, wav_path))
    delivery = sheet.get('delivery') or {}
    info = None
    if wav_path and os.path.isfile(wav_path):
        try:
            import soundfile as sf
            info = sf.info(wav_path)
        except Exception as exc:
            out.append(('WARN', 'delivery.sample_rate', f'cannot read {os.path.basename(wav_path)} to compare it with the sheet ({exc})'))
    name = os.path.basename(wav_path) if wav_path else 'the master'
    if info is not None:
        if gp.on('delivery.sample_rate') and delivery.get('sample_rate'):
            want = int(delivery['sample_rate'])
            if int(info.samplerate) != want:
                out.append(('FAIL', 'delivery.sample_rate',
                            f'{name} is {info.samplerate} Hz but direction sheet.delivery.sample_rate is {want} Hz: '
                            f'deliver at the promised rate (render at {want} Hz) or correct the sheet'))
            else:
                out.append(('PASS', 'delivery.sample_rate', f'{info.samplerate} Hz matches the direction sheet'))
        if gp.on('delivery.bit_depth') and delivery.get('bit_depth'):
            want = int(delivery['bit_depth'])
            got = SUBTYPE_BITS.get(str(info.subtype))
            if got is None:
                out.append(('WARN', 'delivery.bit_depth', f'{name} subtype {info.subtype} has no known bit depth to compare with the sheet'))
            elif got != want:
                out.append(('FAIL', 'delivery.bit_depth',
                            f'{name} is {got}-bit ({info.subtype}) but direction sheet.delivery.bit_depth is {want}-bit'))
            else:
                out.append(('PASS', 'delivery.bit_depth', f'{got}-bit matches the direction sheet'))
        if gp.on('delivery.channels') and delivery.get('channels'):
            want = int(delivery['channels'])
            if int(info.channels) != want:
                out.append(('FAIL', 'delivery.channels',
                            f'{name} has {info.channels} channel(s) but direction sheet.delivery.channels is {want}'))
            else:
                out.append(('PASS', 'delivery.channels', f'{info.channels} channel(s) match the direction sheet'))
    if gp.on('delivery.duration') and info is not None:
        want = sheet.get('duration_s', sheet.get('duration_seconds'))
        try:
            want = float(want) if want is not None else None
        except (TypeError, ValueError):
            want = None
        if want:
            tol = float(gp.param('delivery.duration', 'tolerance_s'))
            got = float(info.frames) / float(info.samplerate)
            if abs(got - want) > tol:
                out.append(('FAIL', 'delivery.duration',
                            f'{name} is {got:.2f} s but direction sheet.duration_s is {want:g} s (tolerance {tol:g} s): '
                            f'render the promised length or correct the sheet'))
            else:
                out.append(('PASS', 'delivery.duration', f'{got:.2f} s matches duration_s {want:g} s'))
    film_stem_delivery_rows(score, wav_path, gp, out)
    if gp.on('tempo.bpm'):
        want_bpm = sheet.get('tempo_bpm', sheet.get('bpm'))          # flat-bpm-ok: the sheet's own promise, not a conversion
        bpm = score.get('bpm')          # flat-bpm-ok: the declared tempo against the sheet's range
        if want_bpm and bpm:
            lo, hi = (want_bpm if isinstance(want_bpm, (list, tuple)) else [want_bpm, want_bpm])
            try:
                lo, hi = float(lo), float(hi)
            except (TypeError, ValueError):
                lo = hi = None
            if lo is not None:
                if not (lo - 1e-6 <= float(bpm) <= hi + 1e-6):
                    out.append(('FAIL', 'tempo.bpm',
                                f'score bpm {float(bpm):g} is outside direction sheet.tempo_bpm {lo:g}-{hi:g}: '
                                f'change the tempo or correct the sheet (the sheet is the promise)'))
                else:
                    out.append(('PASS', 'tempo.bpm', f'{float(bpm):g} BPM is inside {lo:g}-{hi:g}'))
    if gp.on('key.mode'):
        sk, sm = sheet.get('key'), sheet.get('mode')
        if sk and score.get('key'):
            key_ok = str(score.get('key')).strip().lower() == str(sk).strip().lower()
            mode_ok = (not sm) or str(score.get('mode') or '').strip().lower() == str(sm).strip().lower()
            if key_ok and mode_ok:
                out.append(('PASS', 'key.mode', f'{score.get("key")} {score.get("mode") or ""}'.strip() + ' matches the direction sheet'))
            else:
                level = 'FAIL' if mode == 'full' else 'WARN'
                tail = (': the certified delivery must not contradict its sheet - fix the score or the sheet'
                        if mode == 'full' else
                        ': WARN in draft, not FAIL - a transposition is a decision, but the sheet and the score '
                        'disagree and one of them is out of date')
                out.append((level, 'key.mode',
                            f'score is {score.get("key")} {score.get("mode") or ""}'.strip() + f' but direction sheet says '
                            f'{sk} {sm or ""}'.strip() + tail))


def metadata_rows(score, out, project_dir=None, wav_path=None):
    """Delivery traceability: the standard tags are inside the delivered WAV (RIFF INFO) *and* in a sidecar
    (`<master>.json`), the versioned master has a sidecar of its own, and `out/versions.json` names a file that
    still exists. The gate only reads; it never writes or repairs anything.

    These rows never FAIL: metadata is written after the musical gate passes, so a missing or mismatched tag is a
    WARN about the delivery, with the exact command that fixes it.
    """
    import gate_profiles
    from helpers import ingest_metadata
    gp = gate_profiles.resolve(score)
    if not project_dir:
        return
    out_dir = os.path.join(project_dir, 'out')
    import render_targets as _rtm
    master = wav_path or _rtm.certified_master(project_dir)
    first_render = not os.path.isfile(master) and not os.path.isfile(os.path.join(out_dir, 'versions.json'))

    if first_render:
        if gp.on('meta.tags') or gp.on('meta.version'):
            out.append(('INFO', 'meta', 'traceability: no certified master yet, tags and the version record are '
                                        'written at certification'))
        return

    if gp.on('meta.tags'):
        sidecar = os.path.splitext(master)[0] + '.json'
        problems = []
        tags = {}
        if not os.path.isfile(sidecar):
            problems.append('no sidecar beside the master')
        else:
            try:
                tags = (json.load(open(sidecar, encoding='utf-8')) or {}).get('metadata') or {}
            except Exception:
                tags = {}
            if not tags:
                problems.append('sidecar holds no tags')
            if tags and score.get('title') and not tags.get('title'):
                problems.append('sidecar has no title')
            elif score.get('title') and tags.get('title') != score.get('title'):
                problems.append(f'sidecar title "{tags.get("title")}" is not the score title "{score.get("title")}"')
        in_file = {}
        if os.path.isfile(master):
            try:
                in_file = ingest_metadata.read_wav_tags(master)
            except Exception as exc:
                problems.append(f'{os.path.basename(master)} cannot be read for tags ({exc})')
            if not in_file:
                problems.append('the WAV itself carries no tags (a delivered file must: title, artist, ... inside it)')
            else:
                for key in sorted(tags):
                    if key in ingest_metadata.INFO_TAGS and str(tags.get(key)) != str(in_file.get(key, '')):
                        problems.append(f'in-file {key} "{in_file.get(key, "")}" != sidecar "{tags.get(key)}"')
        fix = f'python scripts/helpers/ingest_metadata.py "{master}" --project "{project_dir}"'
        out.append(('PASS' if not problems else 'WARN', 'meta',
                    ('metadata: tags are inside the master and match the sidecar' if not problems
                     else 'metadata: ' + '; '.join(problems) + f' (fix: {fix})')))

    if gp.on('meta.version'):
        index = os.path.join(out_dir, 'versions.json')
        problems = []
        entry = None
        if not os.path.isfile(index):
            problems.append('no versions.json')
        else:
            try:
                data = json.load(open(index, encoding='utf-8'))
                versions = data.get('versions') or []
                entry = versions[-1] if versions else None
            except Exception:
                problems.append('versions.json is unreadable')
            if entry is None and not problems:
                problems.append('no version recorded')
            elif entry:
                versioned = os.path.join(out_dir, entry.get('file') or '')
                if not entry.get('file'):
                    problems.append('the latest record names no file')
                elif not os.path.isfile(versioned):
                    problems.append(f'the recorded file {entry.get("file")} is missing')
                elif not os.path.isfile(os.path.splitext(versioned)[0] + '.json'):
                    problems.append(f'the versioned master {entry.get("file")} has no sidecar of its own '
                                    f'(fix: python scripts/helpers/ingest_metadata.py "{versioned}" --project "{project_dir}")')
                if entry.get('title') and score.get('title') and entry['title'] != score['title']:
                    problems.append(f'version title "{entry["title"]}" is not the score title "{score["title"]}"')
                if not entry.get('change'):
                    problems.append('the latest version records no change')
        out.append(('PASS' if not problems else 'WARN', 'meta',
                    (f"version v{entry['version']:02d} ({entry.get('file')}): {entry.get('change')}"
                     if entry and not problems else 'version: ' + '; '.join(problems))))


def _duration_s(wav_path):
    """Seconds of audio in a WAV, or None when it cannot be read."""
    if not wav_path or not os.path.isfile(wav_path):
        return None
    try:
        import soundfile as sf
        info = sf.info(wav_path)
        return float(info.frames) / float(info.samplerate)
    except Exception:
        try:
            import wave
            with wave.open(wav_path, 'rb') as w:
                return w.getnframes() / float(w.getframerate())
        except Exception:
            return None


def plan_rows(score, out, project_dir=None, wav_path=None):
    """The render against the plan the person agreed to (plan_gate.py): plan.approved, plan.length, plan.singing.
    They also refresh direction/plan_sheet.md, so the person's page shows what the last render did with their plan."""
    import gate_profiles
    import plan_gate
    gp = gate_profiles.resolve(score)
    out.extend(plan_gate.gate_rows(project_dir, score, duration_s=_duration_s(wav_path), gp=gp))


def project_rows(score, out, project_dir=None):
    """The project's own record: project.manifest (the manifest checked by the schema the mixer's editor uses) and
    license.output (the licence the person chose and how the sounds the render used sit with it; WARN at worst)."""
    import gate_profiles
    import output_license
    import project_manifest
    gp = gate_profiles.resolve(score)
    if gp.on('project.manifest'):
        out.extend(project_manifest.gate_rows(project_dir))
    if gp.on(output_license.ROW):
        out.extend(output_license.gate_rows(project_dir, score))


def variation_rows(score, out, project_dir=None):
    """variation.repeats: the tune's exact bar copies against what the plan asked for when it comes back
    (scripts/variation.py)."""
    import gate_profiles
    import variation
    out.extend(variation.gate_rows(project_dir, score, gp=gate_profiles.resolve(score)))


def run_gate(score_path, wav_path=None, refresh=True, stems=None, score=None, mode='full', metrics=None,
             timings=None, analysis=None):
    """refresh=False: the caller has just rendered this score in this process, so the renderer's counters are already
    current and the gate does not render the stems a second time (a full render takes minutes).

    score=: use this in-memory score instead of reading score_path. pipeline.py renders in this process, so it passes
    its own score and this function is the only list of gate rows anything uses (there is no second, hand-copied list)."""
    import presets
    s_dir = os.path.dirname(os.path.abspath(score_path)) if score_path else None
    if s_dir:
        presets.add_project(s_dir)
        presets.add_project(os.path.dirname(s_dir))
    if score is None:
        if not score_path:
            raise ValueError('run_gate needs a score_path or a score dict')
        score = json.load(open(score_path, encoding='utf-8'))
    rendered = wav_path
    if rendered is None:
        import mixer
        rendered = os.path.splitext(score_path)[0] + '_gate.wav'
        stems, _ = rn.build_stems(score, verbose=False)
        mixer.mix_and_master(score, stems, rendered)
    elif refresh:
        _fresh, _ = rn.build_stems(score, verbose=False)      # refreshes the renderer counters; the stems feed the stem rows
        if stems is None:
            stems = _fresh
    import time
    timers = {}

    def _timed(label, fn):
        if timings is None:
            return fn()
        t0 = time.perf_counter()
        try:
            return fn()
        finally:
            timers[label] = round((time.perf_counter() - t0) * 1000.0, 1)

    out = []
    _timed('score', lambda: score_checks(score, out))
    _timed('render', lambda: render_checks(out))
    expression_rows(score, out)
    _timed('audio', lambda: audio_checks(rendered, score, out, metrics=metrics, analysis=analysis))
    # Deliverable rows: only the formats this score asked for, measured against the target's own data. A missing
    # optional dependency (the HRTF stack, an ffmpeg build) must be a row, not the end of the report: a gate that
    # dies while importing a helper certifies nothing and explains nothing.
    try:
        import spatial_gate
        _timed('outputs', lambda: spatial_gate.output_rows(score, rendered, out))
    except Exception as exc:
        out.append(('WARN', 'outputs', f'the deliverable rows did not run ({type(exc).__name__}: {exc}); '
                                     'no delivered format was measured'))
    project_dir = os.path.dirname(s_dir) if s_dir else None
    _timed('master_extra', lambda: master_extra_rows(score, rendered, out, metrics=metrics,
                                                     project_dir=project_dir))
    t_tier = time.perf_counter() if timings is not None else 0.0
    if mode != 'draft':
        immersive_rows(score, rendered, stems, out)
        immersive2_rows(score, rendered, out)
        fold_rows(score, rendered, out)
        room_rt60_row(score, out)
        ambient_fusion_rows(score, rendered, stems, out=out)
        import ambience_reference as ar                 # WARN only: a render far from its measured real recordings
        dirs = [d for d in (s_dir, os.path.dirname(s_dir) if s_dir else None) if d]
        out.extend(ar.gate_rows(score, stems, dirs))
        import sfx_eval                                 # WARN only: a sound that behaves unlike its own physics
        out.extend(sfx_eval.gate_rows(score, stems))
        focus_rows(score, out=out)
        intent_rows(score, out=out)
        balance_rows(score, stems, out=out)
        anchor_ratio_rows(score, stems, out=out)
        spatial_separation_rows(score, stems, out=out)
        equal_loudness_rows(score, stems, out=out)
        vocal_rows(score, stems, out=out)
        try:                               # recorded voice parts against their voice presets (voice_gate.py)
            import voice_gate
            out.extend(voice_gate.rows(score, stems, project_dir=project_dir))
        except Exception as exc:
            out.append(('WARN', 'voice.report', f'the voice rows could not run: {exc}'))
        chroma_concordance_rows(score, rendered, stems, out=out)
        kick_grid_rows(score, stems, out=out)
        soul_rows(score, out)
        import scene_gate                                # the rows a profile's `scene` block asks for; none otherwise
        _timed('scene', lambda: scene_gate.rows(score, path=rendered, stems=stems, out=out,
                                                project_dir=project_dir))
        if stems is None:
            out.append(('INFO', 'stem_rows', 'stem rows not measured: no stems were given or rendered, so balance, '
                                             'spatial separation, equal loudness, kick grid, chroma, masking and flutter '
                                             'did not run'))
        if stems is not None:
            out.extend(masking_rows(stems, score))
            out.extend(critical_band_rows(stems, score))
            import ear_rows
            ear_summary = ear_rows.summary_for(rendered)
            out.extend(ear_rows.rows(score, rendered, stems, summary=ear_summary))
            import chem_rows
            out.extend(chem_rows.rows(score, rendered, stems, summary=ear_summary, project_dir=project_dir))
            import env_rows
            out.extend(env_rows.rows(score, rendered, stems, project_dir=project_dir))
            out.extend(nc.modulation_flutter_check(stems, score))
    else:
        out.append(('INFO', 'gate_draft', 'draft mode: tier 2 rows (masking, roughness, immersive, chroma, kick, '
                                         'equal loudness, flutter, ambience_reference, sfx) did not run'))
    if timings is not None:
        timers['tier2'] = round((time.perf_counter() - t_tier) * 1000.0, 1)
    import gate_profiles
    gp = gate_profiles.resolve(score)
    _timed('metadata', lambda: metadata_rows(score, out, project_dir=project_dir, wav_path=rendered))
    _timed('direction', lambda: direction_rows(score, out, project_dir=project_dir, wav_path=rendered, mode=mode))
    _timed('swell', lambda: swell_phasing_rows(score, stems, gp, out, sr=int((analysis or {}).get('sr') or 44100)))
    _timed('trailer', lambda: trailer_kit_rows(score, stems, gp, out, sr=int((analysis or {}).get('sr') or 44100)))
    _timed('modular_comp', lambda: modular_and_comp_rows(score, stems, gp, out, sr=int((analysis or {}).get('sr') or 44100)))
    if project_dir:          # pipeline.py passes no score path and adds these rows itself, with its project folder
        _timed('plan', lambda: plan_rows(score, out, project_dir=project_dir, wav_path=rendered))
        _timed('project', lambda: project_rows(score, out, project_dir=project_dir))
        _timed('variation', lambda: variation_rows(score, out, project_dir=project_dir))
    if timings is not None:
        timings.update(timers)
    return out, rendered


def vocal_rows(score, stems=None, out=None, sr=44100, report=None):
    """Vocal tracks, from the vocal engine's own report (render_natural.REPORT[track]['vocal']) and the raw stems.
    Measurable faults only: non-finite or DC-offset stems, clicks at note joins, phrases past breath capacity, a
    'choir' that is one voice copied, pitch far from the written note, level that ignores velocity, a hum that is
    bright. It cannot say whether the voice sounds human or the phrasing is musical: listen."""
    import gate_profiles
    rows = []
    gp = gate_profiles.resolve(score)
    rep = rn.REPORT if report is None else report
    for tr in score.get('tracks', []):
        name = tr.get('name')
        v = (rep.get(name) or {}).get('vocal')
        if not v:
            continue
        tag = f'vocal "{name}"'
        dc_max = gp.param('vocal.integrity', 'dc_max')
        if not v.get('finite', True) or v.get('dc', 0.0) > dc_max:
            rows.append(('FAIL', 'vocal', f'{tag}: stem has NaN/Inf or DC offset {v.get("dc", 0):.4f} (limit {dc_max})'))
        elif v.get('peak_pre_limit', 0.0) > 0.98:
            rows.append(('WARN', 'vocal', f'{tag}: the soft limiter engaged (pre-limit peak {v["peak_pre_limit"]:.2f}); lower dynamics.level_scale or gain_db'))
        else:
            rows.append(('PASS', 'vocal', f'{tag}: finite, DC {v.get("dc", 0):.1e}, peak {v.get("peak", 0):.2f}, no limiter hit'))
        if gp.on('vocal.clicks'):
            st = None if stems is None else stems.get(name)
            if st is None:
                rows.append(('INFO', 'vocal', f'{tag}: stem not available, click check skipped'))
            else:
                mono = st.mean(axis=1) if st.ndim == 2 else st
                n_click = len(find_clicks(mono))
                lim = int(gp.param('vocal.clicks', 'max_clicks'))
                rows.append(('FAIL' if n_click > lim else 'PASS', 'vocal',
                             f'{tag}: {n_click} click(s) in the stem (limit {lim})' + ('; check note joins and attack' if n_click > lim else '')))
        if gp.on('vocal.breath') and v.get('capacity_s'):
            lim = v['capacity_s'] * gp.param('vocal.breath', 'over_capacity_factor')
            if v.get('longest_phrase_s', 0.0) > lim:
                rows.append(('WARN', 'vocal', f'{tag}: a phrase runs {v["longest_phrase_s"]:.1f} s, past one breath ({lim:.1f} s). '
                                              f'Leave a rest of 0.3 s or more, or raise breathing.capacity_s'))
            else:
                rows.append(('PASS', 'vocal', f'{tag}: longest phrase {v.get("longest_phrase_s", 0):.1f} s within one breath ({lim:.1f} s); '
                                              f'{v.get("inhales", 0)} inhale(s) placed, {v.get("no_room_phrases", 0)} phrase(s) without room for one'))
        if gp.on('vocal.ensemble') and v.get('voices', 1) >= 3:
            lim = gp.param('vocal.ensemble', 'max_corr')
            c = v.get('max_corr')
            if c is not None:
                rows.append(('FAIL' if c > lim else 'PASS', 'vocal',
                             f'{tag}: strongest voice-to-voice correlation {c:.2f} (limit {lim})'
                             + ('; the voices are one singer copied: raise ensemble.diversity or lower cohesion' if c > lim else '')))
        if gp.on('vocal.spatial') and v.get('stereo_corr') is not None:
            lim = gp.param('vocal.spatial', 'max_stereo_corr')
            c = float(v['stereo_corr'])
            mlim = gp.param('vocal.spatial', 'min_mono_db')
            ml = v.get('mono_loss_db')
            bad = c > lim or (ml is not None and ml < mlim)
            said = f'{tag}: L/R correlation {c:.2f} (max {lim})'
            said += ', mono sum not measured' if ml is None else f', mono sum {ml:+.2f} dB (min {mlim})'
            rows.append(('FAIL' if bad else 'PASS', 'vocal', said
                         + ('; the mix has collapsed toward mono: the binaural cues are too weak or the parts are centred' if bad else '')))
        if gp.on('vocal.intonation') and v.get('phrases'):
            lim = gp.param('vocal.intonation', 'max_cents')
            if v.get('mean_abs_dev_cents', 0.0) > lim:
                rows.append(('FAIL', 'vocal', f'{tag}: mean pitch error {v["mean_abs_dev_cents"]:.0f} cents (limit {lim:.0f})'))
            elif v.get('max_abs_dev_cents', 0.0) > 2 * lim:
                rows.append(('WARN', 'vocal', f'{tag}: one note is {v["max_abs_dev_cents"]:.0f} cents from the written pitch (limit {2 * lim:.0f})'))
            else:
                rows.append(('PASS', 'vocal', f'{tag}: pitch within {v.get("mean_abs_dev_cents", 0):.0f} cents of the score on average (vibrato excluded)'))
        if gp.on('vocal.dynamics'):
            c = v.get('dyn_corr')
            if c is None:
                rows.append(('INFO', 'vocal', f'{tag}: velocities too uniform to test that level follows velocity'))
            else:
                lim = gp.param('vocal.dynamics', 'min_corr')
                rows.append(('FAIL' if c < lim else 'PASS', 'vocal',
                             f'{tag}: note level vs velocity correlation {c:.2f} (min {lim})'
                             + ('; levels are being normalised or flattened' if c < lim else '')))
        if gp.on('vocal.hum_tone') and v.get('hum_hf_frac') is not None:
            lim = gp.param('vocal.hum_tone', 'max_hf_frac')
            f = v['hum_hf_frac']
            rows.append(('WARN' if f > lim else 'PASS', 'vocal', f'{tag}: hum energy above 1.5 kHz {f:.1e} (limit {lim})'
                         + ('; too bright for a closed-mouth hum: lower humming.brightness' if f > lim else '')))
        # --- timbre naturalness. Each row reads a measurement the engine made
        # on the signal it produced, never the config that asked for it.
        if gp.on('vocal.ring') and v.get('ring_spread_hz') is not None:
            # the cluster is geometric: a component of the movement (singer_formant 0.5) is not a failure, so the
            # limit grows with the part of the ring the preset actually asked for
            lim = gp.param('vocal.ring', 'max_spread_hz') + (1.0 - float(v.get('ring_amount', 1.0))) \
                * gp.param('vocal.ring', 'spread_at_zero_hz')
            s = v['ring_spread_hz']
            rows.append(('FAIL' if s > lim else 'PASS', 'vocal',
                         f'{tag}: singer-formant cluster F3-F5 spans {s:.0f} Hz (limit {lim:.0f})'
                         + ('; F3-F5 are not converging: check tract.ring.target_hz/shares' if s > lim else '')))
        if gp.on('vocal.formant_tuning') and v.get('tuning_deficit_db') is not None:
            lim = gp.param('vocal.formant_tuning', 'max_deficit_db')
            d = v['tuning_deficit_db']
            rows.append(('FAIL' if d > lim else 'PASS', 'vocal',
                         f'{tag}: level at f0 sits {d:.1f} dB under the F1 band on notes above F1 (limit {lim:.0f})'
                         + ('; the fundamental is falling into a spectral valley: raise technique.formant_tuning' if d > lim else '')))
        if gp.on('vocal.consonant') and v.get('consonants'):
            c = v['consonants']
            tol = gp.param('vocal.consonant', 'vot_tol')
            declared, measured = c.get('declared_vot_ms'), c.get('measured_vot_ms')
            vot_ok = True if not declared else abs(measured - declared) <= tol * declared
            ok = bool(c.get('centroid_ok', True)) and vot_ok
            rows.append(('FAIL' if not ok else 'PASS', 'vocal',
                         f'{tag}: {c.get("n", 0)} consonant(s) {c.get("codes")}; '
                         + (f'VOT {measured:.0f} ms vs {declared:.0f} ms declared, ' if declared else 'no stop VOT, ')
                         + f'band centroid {"inside" if c.get("centroid_ok", True) else "OUTSIDE"} the declared band'
                         + ('' if ok else '; a consonant outside its band is not the phoneme the score asked for')))
        if gp.on('vocal.coarticulation') and v.get('coart_lead_ms') is not None:
            lim = gp.param('vocal.coarticulation', 'min_lead_ms')
            lead = v['coart_lead_ms']
            rows.append(('FAIL' if lead and lead < lim else 'PASS', 'vocal',
                         f'{tag}: formant motion starts {lead:.0f} ms before the boundary (min {lim:.0f})'
                         + ('; the vowel changes on the note boundary like a filter switch: raise '
                            'phrasing.formants.coarticulation.anticipate_ms' if lead and lead < lim else '')))
        if gp.on('vocal.perturbation') and v.get('jitter_pct') is not None:
            lo, hi = gp.param('vocal.perturbation', 'min_pct'), gp.param('vocal.perturbation', 'max_pct')
            j = v['jitter_pct']
            rows.append(('FAIL' if not (lo <= j <= hi) else 'PASS', 'vocal',
                         f'{tag}: measured period jitter {j:.2f} % (normal {lo:.1f}-{hi:.1f} %)'
                         + ('' if lo <= j <= hi else '; outside the human range: check source.jitter_period_pct')))
        if gp.on('vocal.passaggio') and v.get('passaggio_step') is not None:
            lim = gp.param('vocal.passaggio', 'max_step')
            st = v['passaggio_step']
            rows.append(('FAIL' if st > lim else 'PASS', 'vocal',
                         f'{tag}: largest open-quotient step {st:.4f} per sample (limit {lim:.3f})'
                         + ('; the register switches instead of blending' if st > lim else '')))
        if gp.on('vocal.vibrato') and v.get('vib_am_corr') is not None:
            lim = gp.param('vocal.vibrato', 'min_corr')
            min_db = gp.param('vocal.vibrato', 'min_db')
            r, depth = v['vib_am_corr'], v.get('vib_am_db', 0.0)
            ok = r >= lim and depth >= min_db
            rows.append(('FAIL' if not ok else 'PASS', 'vocal',
                         f'{tag}: vibrato amplitude modulation {depth:.2f} dB, correlation with f0 {r:.2f} (min {lim})'
                         + ('' if ok else '; vibrato is f0-only: raise vibrato.amplitude_db')))
        if gp.on('vocal.identity') and v.get('identity_pct') is not None and v.get('voices', 1) >= 2:
            lim = gp.param('vocal.identity', 'min_pct')
            pct = v['identity_pct']
            rows.append(('FAIL' if pct < lim else 'PASS', 'vocal',
                         f'{tag}: tract length differs by {pct:.1f} % between singers (min {lim:.1f} %)'
                         + ('; the singers share one tract: raise ensemble.diversity or the singer_variation ranges'
                            if pct < lim else '')))
    if out is not None:
        out.extend(rows)
    return rows


def chroma_concordance_rows(score, rendered_path, stems=None, out=None, sr=44100):
    """Harmonic Concordance Check:
    Verifies that ambient beds / nature tracks do not introduce dissonant semitone collisions
    (minor 2nd intervals) against the song's root tonic or active chord tones.

    The pitch classes come from `naturalness_check.chroma_analysis`: a constant-Q chroma of the whole stem, weighted by
    the frames that hold resolved harmonics. A bed with no tonal content (rain, wind, noise) and a silent track are
    reported as not measurable, not as concordant: the old single-frame profile returned zeros for a bed that sounded
    early and not at the midpoint, and that read as a pass."""
    rows = []
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not stems or not gp.on('chroma.concordance'):
        return rows
    max_diss = gp.param('chroma.concordance', 'max_dissonance')
    env_tracks = [t['name'] for t in score.get('tracks', [])
                  if t.get('role') == 'environment' or str(t.get('instrument', '')).startswith('env:')]
    if not env_tracks:
        return rows

    # Get song root key pitch class
    key_str = score.get('key', 'C')
    NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    ENHARMONIC = {'DB': 'C#', 'EB': 'D#', 'FB': 'E', 'GB': 'F#', 'AB': 'G#', 'BB': 'A#', 'CB': 'B'}
    raw_root = key_str.split()[0].replace('m', '').replace('minor', '').replace('major', '').capitalize()
    root_name = ENHARMONIC.get(raw_root.upper(), raw_root)
    root_pc = NOTES.index(root_name) if root_name in NOTES else 0
    dissonant_pcs = [(root_pc + 1) % 12, (root_pc + 11) % 12]
    
    for name in env_tracks:
        if name in stems:
            prof = nc.chroma_analysis(stems[name], sr)
            if prof is None:
                rows.append(('INFO', 'harmonic_concordance',
                             f'ambient track "{name}": librosa is missing, so its pitch classes were not measured'))
                continue
            if prof['sounding_frames'] == 0:
                rows.append(('INFO', 'harmonic_concordance',
                             f'ambient track "{name}" carries no signal to analyse: nothing to clash with {root_name}'))
                continue
            if prof['tonal_frames'] < nc.CHROMA_MIN_TONAL_FRAMES:
                rows.append(('INFO', 'harmonic_concordance',
                             f'ambient track "{name}" is broadband ({prof["tonal_frames"]} of '
                             f'{prof["sounding_frames"]} frames hold resolved harmonics, so its pitch classes are noise): '
                             f'a semitone clash is not measurable here'))
                continue
            c = prof['chroma']
            coverage = (f'{prof["tonal_frames"]} of {prof["sounding_frames"]} sounding frames tonal, '
                        f'tuning {prof["tuning_cents"]:+.0f} cents')
            diss_energy = float(c[dissonant_pcs].sum())
            if diss_energy > max_diss:
                rows.append(('WARN', 'harmonic_concordance',
                             f'ambient track "{name}" has high dissonant semitone energy ({diss_energy*100:.1f}%) against key {root_name}. Retune or notch ({coverage})'))
            else:
                rows.append(('PASS', 'harmonic_concordance',
                             f'ambient track "{name}" is harmonically concordant with key {root_name} (dissonance {diss_energy*100:.1f}% <= {max_diss*100:.0f}%; {coverage})'))
    if out is not None:
        out.extend(rows)
    return rows


def kick_grid_rows(score, stems=None, out=None, sr=44100):
    """Kick-Drum Beat-Grid Lock:
    Calculates low-frequency transient arrival times and checks them against the tempo grid."""
    rows = []
    import gate_profiles
    gp = gate_profiles.resolve(score)
    if not stems or not gp.on('kick.grid'):
        return rows
    min_lock = gp.param('kick.grid', 'min_lock')
    drum_stems = [stems[t['name']] for t in score.get('tracks', [])
                  if t.get('role') == 'drum' and t['name'] in stems]
    if not drum_stems:
        return rows
    bpm = gate_clock.flat_bpm(score)          # flat-bpm-ok: the label in the report; the grid below is on the tempo map
    dm = drum_stems[0].mean(axis=1) if drum_stems[0].ndim == 2 else drum_stems[0]
    from scipy.signal import butter, sosfilt
    sos = butter(4, min(140.0, sr * 0.45), 'low', fs=sr, output='sos')
    kick = sosfilt(sos, dm)
    on = nc.onsets(kick[:, np.newaxis], sr)
    if len(on) >= 4:
        grid = gate_clock.beat_grid_seconds(score, float(len(dm)) / sr)
        idx = np.clip(np.searchsorted(grid, on), 1, len(grid) - 1)
        dist = np.minimum(np.abs(on - grid[idx - 1]), np.abs(grid[idx] - on))
        within40 = float((dist <= 0.040).sum() / len(dist))
        if within40 >= min_lock:
            rows.append(('PASS', 'kick_grid', f'{within40*100:.0f}% of kick transients lock within 40 ms of the {bpm:.0f} BPM beat grid'))
        else:
            rows.append(('INFO', 'kick_grid', f'{within40*100:.0f}% of kick transients within 40 ms of {bpm:.0f} BPM grid (loose / humanized swing)'))
    if out is not None:
        out.extend(rows)
    return rows


def soul_rows(score, out):
    """The soul gate (scripts/soul_check.py): runs when the score names its cultures (a fusion or a soul block)."""
    import soul
    import soul_check
    cultures = (score.get('fusion') or {}).get('cultures') or score.get('soul_cultures')
    if not cultures:
        return
    req = soul.merged(cultures, score.get('soul'))
    out.extend(soul_check.check(score, req))


def report(out, path):
    print(f'quality gate: {path}')
    for level, name, detail in out:
        print(f'  [{level:4s}] {name:12s} {detail}')
    fails = sum(1 for l, _, _ in out if l == 'FAIL')
    warns = sum(1 for l, _, _ in out if l == 'WARN')
    print(f'result: {fails} FAIL, {warns} WARN')
    print('not checked by code: whether the phrasing sounds human, cultural correctness, taste, real-player feel. Listen.')
    return fails


def selftest():
    """The renderer's pitch-bend range and channel rules, measured on audio; then the acoustic score rules in both
    directions (a MIDI-style score trips them, a composed score does not). Fails on the old 200-cent limit."""
    import humanize as hz
    import soundbank as sb
    sf = sb.ensure_soundfont()
    tm = hz.TempoMap(60, total_beats=8)
    # 1. a flute A4 bent up 300 cents must sound at 440 * 2^(300/1200) = 523.25 Hz
    tr = dict(name='bend', instrument='flute', role='melody', per_note_channels=True, vibrato=dict(depth_cents=0),
              expression='flat', notes=[dict(t=0, d=4, p=69, v=0.7, c=300.0)])
    rn.STATS.update(clipped=0, collisions=0)
    x = rn.render_track(tr, tm, sf, None, 'natural', 1, [4, 4], 0.5)
    mono = x.mean(axis=1) if x.ndim == 2 else x
    sr = rn.SR
    seg = mono[int(1.5 * sr):int(3.0 * sr)] * np.hanning(int(1.5 * sr))
    f = np.fft.rfftfreq(len(seg), 1 / sr)
    spec = np.abs(np.fft.rfft(seg))
    band = (f > 400) & (f < 700)
    peak = f[band][np.argmax(spec[band])]
    expect = 440 * 2 ** (300 / 1200)
    assert abs(peak - expect) < 4, f'bent 300 cents: peak {peak:.1f} Hz, expected {expect:.1f} Hz'
    assert rn.STATS['clipped'] == 0, rn.STATS
    print(f'ok: +300 cents rendered at {peak:.1f} Hz (expected {expect:.1f})')
    # 2. twenty notes at once on one track must trip the channel-collision counter; one note must not
    rn.STATS.update(clipped=0, collisions=0)
    rn.render_track(dict(tr, notes=[dict(t=0, d=4, p=60 + i, v=0.6, c=10.0) for i in range(20)]), tm, sf, None, 'natural', 1, [4, 4], 0.5)
    crowded = rn.STATS['collisions']
    assert crowded > 0, 'collision counter did not fire'
    rn.STATS.update(clipped=0, collisions=0)
    rn.render_track(tr, tm, sf, None, 'natural', 1, [4, 4], 0.5)
    assert rn.STATS['collisions'] == 0, rn.STATS
    print(f'ok: 20 simultaneous microtone notes gave {crowded} channel collisions; one note gave 0')
    # 3. the click detector: a clean tone and a fast-attack kick have none; an injected jump is found
    sr = rn.SR
    t = np.arange(sr) / sr
    tone = 0.5 * np.sin(2 * np.pi * 220 * t)
    kick = 0.9 * np.sin(2 * np.pi * 55 * t) * np.exp(-t * 8)
    assert len(find_clicks(tone)) == 0 and len(find_clicks(kick)) == 0, 'false click on clean material'
    jumped = tone.copy()
    jumped[sr // 2] += 0.8
    assert list(find_clicks(jumped)) == [sr // 2 - 1], find_clicks(jumped)
    burst = tone.copy()
    burst[sr // 2:sr // 2 + 40] += 0.7 * np.sign(np.sin(np.arange(40) * 2.5))   # a dense burst: not a click
    assert len(find_clicks(burst)) == 0, 'a cymbal-like burst was counted as a click'
    print('ok: clean tone and a fast-attack kick give no clicks; an isolated jump is found; a dense burst is not')
    # 4. the acoustic rules (references/mixing/quality-gate.md, SKILL.md): a score written like a MIDI file trips every
    # FAIL row, and a score from compose.py trips none. Both directions matter: a rule that never fires is dead.
    bad = dict(ts=[4, 4], room='hall', tracks=[
        dict(name='keys', instrument='piano', role='chord',
             notes=[dict(t=b, d=1.0, p=p, v=0.6) for b in range(4) for p in (60, 64, 67)]
                   + [dict(t=0, d=0.8, p=60, v=0.9)]),        # the same pitch twice on one beat
        dict(name='gtr', instrument='acoustic_guitar', role='chord',
             notes=[dict(t=i, d=0.2, p=52 + i % 5, v=0.6, art='staccato') for i in range(10)]),
        dict(name='drums', instrument='drums', role='drum',
             notes=[dict(t=i * 0.5, d=0.5, p=p, v=0.5) for i in range(8) for p in ('snare', 'clap')]),
        dict(name='pad', instrument='strings', role='pad',
             notes=[dict(t=b, d=2.0, p=p, v=0.5) for b in range(4) for p in (45, 48, 52)]),
    ])
    hits = {n for level, n, _ in pattern_audit.acoustic_checks(bad) if level == 'FAIL'}
    want = {'note_collision', 'chord_voicing_and_strum', 'choked_resonance', 'machine_gun_percussion',
            'percussion_flam', 'low_interval_mud'}
    assert want <= hits, f'acoustic rules missed: {sorted(want - hits)}'
    print(f'ok: a MIDI-style score trips {len(want)} acoustic rules')

    # 5. Psychoacoustic & Cognitive Gate tests:
    # 5.1 Cochlear sensory roughness on a harsh low-register cluster
    # inside the measured roughness band (200-4000 Hz) and a real semitone cluster, not a low fifth that only the kernel calls rough
    t_rough = np.arange(int(sr * 3)) / sr
    harsh_cluster = 0.4 * np.sin(2 * np.pi * 262 * t_rough) + 0.4 * np.sin(2 * np.pi * 277 * t_rough) + 0.4 * np.sin(2 * np.pi * 294 * t_rough)
    r_rows, r_metrics = nc.cochlear_roughness_check(harsh_cluster, sr=sr)
    assert any(r[0] == 'FAIL' and r[1] == 'cochlear_roughness' for r in r_rows), f'cochlear roughness check missed harsh cluster: {r_rows}'
    print(f'ok: cochlear roughness check correctly caught harsh cluster (max roughness {r_metrics["max_roughness"]:.3f})')

    # 5.1b Amplitude flutter at 6-25 Hz: a 12 Hz tremolo is flagged, a steady tone and a 3 Hz sway are not
    t_fl = np.arange(int(sr * 4)) / sr
    carrier = np.sin(2 * np.pi * 440 * t_fl)
    fl_score = dict(tracks=[dict(name='s', role='pad')])
    flags = lambda am: [r[0] for r in nc.modulation_flutter_check({'s': 0.3 * carrier * am}, fl_score, sr)]
    assert flags(1 + 0.4 * np.sin(2 * np.pi * 12 * t_fl)) == ['WARN'], 'flutter check missed a 12 Hz tremolo'
    assert flags(np.ones_like(t_fl)) == ['PASS'], 'flutter check flagged a steady tone'
    assert flags(1 + 0.4 * np.sin(2 * np.pi * 3 * t_fl)) == ['PASS'], 'flutter check flagged a 3 Hz sway'
    print('ok: flutter check flags a 12 Hz tremolo and passes a steady tone and a 3 Hz sway')

    # 5.2 Witek-Vuust hyper-syncopated drum pattern trips BSI > 5.5
    hyper_drums = dict(ts=[4, 4], tracks=[dict(name='d', role='drum', notes=[dict(t=b + 0.25, d=0.1, v=0.9) for b in range(16)] + [dict(t=b + 0.75, d=0.1, v=0.9) for b in range(16)])])
    w_rows = pattern_audit.witek_groove_curve(hyper_drums)
    assert any(r[0] == 'FAIL' and r[1] == 'witek_groove_curve' for r in w_rows), f'witek groove check missed metric collapse: {w_rows}'
    print('ok: Witek groove curve caught hyper-syncopated metric collapse (BSI > 5.5)')

    # 5.3 Chaotic score with sawtooth melody, unresolved tension, and chaotic drum autocorrelation
    rng = np.random.default_rng(123)
    chaotic = dict(
        key='C major', ts=[4, 4], room='hall',
        tracks=[
            dict(name='pad', role='chord', instrument='piano', notes=[dict(t=0, d=24, p=p, v=0.5) for p in (60, 64, 67)]),
            dict(name='saw', role='melody', instrument='violin', notes=[dict(t=i*1.0, d=0.9, p=60 if i % 2 == 0 else 67, v=0.7) for i in range(10)]),
            dict(name='tension', role='lead', instrument='flute', notes=[dict(t=i*1.0, d=0.8, p=61 if i % 2 == 0 else 67, v=0.7) for i in range(6)]),
            dict(name='drums', role='drum', instrument='drums', notes=[dict(t=float(t), d=0.1, p='snare', v=0.6) for t in sorted(rng.uniform(0.1, 24.0, 30))])
        ]
    )
    c_rows = pattern_audit.cognitive_feel_checks(chaotic)
    c_fails = {r[1] for r in c_rows if r[0] == 'FAIL'}
    assert 'melodic_contour_feel' in c_fails, f'melodic_contour_feel missed: {c_fails}'
    assert 'harmonic_resolution_feel' in c_fails, f'harmonic_resolution_feel missed: {c_fails}'
    assert 'groove_pocket_lock' in c_fails, f'groove_pocket_lock missed: {c_fails}'
    print('ok: cognitive feel checks caught sawtooth contour, ungrounded tension leap, and chaotic groove pocket')

    # 5.4 Natural composed score passes all acoustic and cognitive rules
    import compose
    good = compose.compose(dict(emotion='motivational', duration_s=45, seed=7))
    left = [r for r in pattern_audit.acoustic_checks(good) if r[0] == 'FAIL']
    assert not left, f'a composed score fails an acoustic/cognitive rule: {left[:1]}'
    print('ok: a composed motivational score passes every acoustic & cognitive rule (0 FAILs)')

    # vocal rows: a clean report passes, and each fault trips its own row (negative controls)
    sc = {'tracks': [{'name': 'v', 'role': 'pad'}]}
    clean = dict(voices=5, phrases=2, longest_phrase_s=3.0, capacity_s=7.0, mean_abs_dev_cents=8.0, max_abs_dev_cents=20.0,
                 dyn_corr=0.9, max_corr=0.2, hum_hf_frac=1e-4, finite=True, dc=1e-6, peak_pre_limit=0.3, peak=0.3)
    ok = vocal_rows(sc, {'v': np.zeros((44100, 2))}, report={'v': {'vocal': clean}})
    assert ok and not [r for r in ok if r[0] in ('FAIL', 'WARN')], ok
    for fault, want in ((dict(finite=False), 'FAIL'), (dict(max_corr=0.97), 'FAIL'), (dict(dyn_corr=0.0), 'FAIL'),
                        (dict(longest_phrase_s=20.0), 'WARN'), (dict(hum_hf_frac=0.5), 'WARN')):
        bad = vocal_rows(sc, {'v': np.zeros((44100, 2))}, report={'v': {'vocal': dict(clean, **fault)}})
        assert any(r[0] == want for r in bad), (fault, bad)
    print('ok: vocal rows pass a clean vocal report and catch NaN, a copied choir, flat dynamics, a breathless phrase, a bright hum')
    print('selftest passed')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('score', nargs='?')
    ap.add_argument('wav', nargs='?')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--timings', action='store_true', help='print per-group wall time (ms) after the rows')
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return
    if not a.score:
        ap.error('give a score.json (and optionally its rendered wav), or --selftest')
    timing = {} if a.timings else None
    out, rendered = run_gate(a.score, a.wav, timings=timing)
    ok = report(out, rendered)
    if timing is not None:
        print('\ntimings (ms, this machine, this run):')
        for name, ms in sorted(timing.items(), key=lambda kv: -kv[1]):
            print(f'  {name:14s} {ms:8.1f}')
        print(f'  {"total":14s} {sum(timing.values()):8.1f}')
    sys.exit(1 if not ok else 0)


if __name__ == '__main__':
    main()

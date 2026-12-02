# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""Cross-track phase coupling: players correcting toward each other, as an opt-in score block.

A real ensemble is not a set of parts each with its own stable offset; players hear an asynchrony and
correct it. The measured model is a first-order linear phase correction: each onset is pulled toward the
reference by a fraction of the observed asynchrony (J. R. Soc. Interface 2014, optimal correction gain).
Listeners with ensemble experience can hear that coordination structure (PLOS One 2025).

The correction is computed once per piece, before the parallel render, from every part's humanized
events. Each part then carries its own bounded correction curve, so a stem can still be cached: the key
includes that part's curve, and a part whose curve did not change reuses its audio.

    "coupling": {"mode": "phase", "gain": 0.6, "anchor": "auto", "window_beats": 2, "cap_ms": 25}

`mode: "off"` changes nothing. A score with no `coupling` key runs `{"mode": "soft", "strength": 0.30}`: the same correction at a gentle gain. `gain` is the correction gain (a starting value at 0.6, the
value the first-order model predicts for minimal asynchrony variance); `anchor: "auto"` uses the drums,
then the bass, then the first named part; `window_beats` smooths the curve so a correction does not
jitter note to note; `cap_ms` bounds what one player can be moved by the coupling.
"""
import numpy as np

import roles as rolelib

COUPLING_KEYS = ('mode', 'gain', 'strength', 'anchor', 'window_beats', 'cap_ms')
MODES = ('off', 'soft', 'phase')
ACTIVE = ('soft', 'phase')                  # the modes that correct onsets
SOFT_STRENGTH = 0.30                        # the gain of a score that says nothing: a light pull, not a lock (starting value)


def resolve_block(score):
    """The validated coupling block of a score.

    No `coupling` key at all -> `soft` at strength 0.30: the players of an ensemble listen to each other, so a score that
    does not say otherwise gets a light phase correction (a render-version change, natural-12). `{"mode": "off"}` is the
    old behaviour. `soft` is `phase` with `strength` as its gain; `gain` is the same number for a `phase` block.
    """
    blk = (score or {}).get('coupling')
    if blk is None:
        blk = dict(mode='soft', strength=SOFT_STRENGTH)
    if not isinstance(blk, dict):
        raise ValueError(f"score.coupling must be an object, got {type(blk).__name__}")
    unknown = sorted(set(blk) - set(COUPLING_KEYS))
    if unknown:
        raise ValueError(f"score.coupling: unknown key(s) {', '.join(unknown)}; known: {', '.join(COUPLING_KEYS)}")
    mode = str(blk.get('mode', 'off') or 'off').lower()
    if mode not in MODES:
        raise ValueError(f"score.coupling.mode: expected one of {', '.join(MODES)}, got {mode!r}")
    gain = float(blk.get('gain', 0.6))
    if not 0.0 <= gain <= 1.5:
        raise ValueError('score.coupling.gain: expected 0..1.5')
    if 'strength' in blk:
        strength = float(blk['strength'])
        if not 0.0 <= strength <= 1.5:
            raise ValueError('score.coupling.strength: expected 0..1.5')
        gain = strength
    elif mode == 'soft':
        gain = SOFT_STRENGTH
    cap_ms = float(blk.get('cap_ms', 25.0))
    if not 0.0 <= cap_ms <= 80.0:
        raise ValueError('score.coupling.cap_ms: expected 0..80')
    window = float(blk.get('window_beats', 2.0))
    if not 0.0 <= window <= 16.0:
        raise ValueError('score.coupling.window_beats: expected 0..16')
    anchor = str(blk.get('anchor', 'auto') or 'auto')
    names = [str(t.get('name')) for t in (score or {}).get('tracks', []) or [] if t.get('name')]
    if anchor != 'auto' and names and anchor not in names:
        raise ValueError(f"score.coupling.anchor: no track named {anchor!r}; tracks: {', '.join(names)}")
    return dict(mode=mode, gain=gain, anchor=anchor, window_beats=window, cap_ms=cap_ms)


def _role_of(roles, name):
    """The canonical role of a part (scripts/roles.py), or '' when it has none or an unknown one."""
    try:
        return rolelib.canonical((roles or {}).get(name))
    except rolelib.UnknownRole:
        return ''


def _pick_anchor(parts, roles, wanted):
    """The reference part: an explicit name, or drums -> bass -> the first named part.

    An explicit anchor that is not among the parts is an error: silently anchoring on the alphabetically first
    part would report a correction against a reference the score never asked for.
    """
    if wanted and wanted != 'auto':
        if wanted not in parts:
            raise ValueError(f'coupling.anchor: {wanted!r} did not render a part; parts: {", ".join(sorted(parts))}')
        return wanted
    for family in (('drum',), ('bass',)):
        for name in sorted(parts):
            if _role_of(roles, name) in family:
                return name
    return sorted(parts)[0]


def phase_correction(events_by_part, tm, block=None, roles=None):
    """Correction curves and their measured effect.

    Returns ({part: [(beat, correction_s), ...]}, stats). The anchor gets an empty curve. A part with
    fewer than two shared onsets with the anchor gets none: one observed asynchrony is not a trend.
    """
    block = block or dict(mode='phase', gain=0.6, anchor='auto', window_beats=2.0, cap_ms=25.0)
    parts = {str(n): sorted(e, key=lambda x: (x['beat'], x['p']))
             for n, e in (events_by_part or {}).items() if e}
    if str(block.get('mode', 'off')) not in ACTIVE or len(parts) < 2:
        return {}, dict(mode=str(block.get('mode', 'off')), parts=len(parts),
                        asynchrony_rms_ms_before=None, asynchrony_rms_ms_after=None, mean_abs_ms=None)
    anchor = _pick_anchor(parts, roles, block.get('anchor', 'auto'))
    # onsets are matched by nearest written beat, not by an exact float: humanization moves each part by a few
    # tens of ms, so two parts playing "the same" beat are never at the same float. 0.08 beats is well under a
    # 32nd note and well over any microtiming the engine applies, so it clusters the same written onset only.
    atimes_by_beat = {}
    for e in parts[anchor]:                       # one pass: the per-beat rescan was O(unique onsets x anchor notes)
        atimes_by_beat.setdefault(float(e['beat']), float(e['t']))
    abeats = np.array(sorted(atimes_by_beat), float)
    atimes = np.array([atimes_by_beat[b] for b in abeats], float)
    gain = float(block.get('gain', 0.6))
    cap = float(block.get('cap_ms', 25.0)) / 1000.0
    window = float(block.get('window_beats', 2.0))
    curves, stats = {}, {}
    for name, evs in parts.items():
        if name == anchor:
            curves[name] = []
            continue
        beats, devs = [], []
        for e in evs:
            b = float(e['beat'])
            k = int(np.searchsorted(abeats, b))
            j = k if k < len(abeats) and (k == 0 or abs(abeats[k] - b) <= abs(b - abeats[k - 1])) else k - 1
            if 0 <= j < len(abeats) and abs(abeats[j] - b) <= 0.08:
                beats.append(b)
                devs.append(float(e['t']) - float(atimes[j]))
        if len(beats) < 2:
            curves[name] = []
            continue
        beats = np.asarray(beats, float)
        dev = np.asarray(devs, float)
        corr = -gain * dev
        if window > 0.0 and len(corr) >= 3:
            gaps = np.abs(np.diff(beats))
            step = float(np.median(gaps)) if len(gaps) else 1.0
            k = max(1, int(round(window / max(step, 1e-6))))
            if 1 < k < len(corr):
                corr = np.convolve(corr, np.ones(k) / k, mode='same')
        corr = np.clip(corr, -cap, cap)
        curves[name] = [(float(b), float(c)) for b, c in zip(beats, corr)]
        after = dev + corr
        # RMS about the anchor, not the standard deviation: a constant offset with no jitter still IS an
        # asynchrony (the part plays 15 ms late), and it must show as one before the correction and shrink after.
        stats[name] = dict(deviation_ms_rms_before=round(float(np.sqrt(np.mean(dev ** 2))) * 1000.0, 3),
                           deviation_ms_rms_after=round(float(np.sqrt(np.mean(after ** 2))) * 1000.0, 3),
                           mean_abs_correction_ms=round(float(np.mean(np.abs(corr))) * 1000.0, 3),
                           max_abs_correction_ms=round(float(np.max(np.abs(corr))) * 1000.0, 3),
                           shared_onsets=int(len(beats)))
    if not stats:
        return curves, dict(mode=str(block.get('mode', 'phase')), parts=len(parts), asynchrony_rms_ms_before=None,
                            asynchrony_rms_ms_after=None, mean_abs_ms=None)
    before = float(np.sqrt(np.mean([s['deviation_ms_rms_before'] ** 2 for s in stats.values()])))
    after = float(np.sqrt(np.mean([s['deviation_ms_rms_after'] ** 2 for s in stats.values()])))
    out = dict(mode=str(block.get('mode', 'phase')), anchor=anchor, parts=len(parts),
               asynchrony_rms_ms_before=round(before, 3), asynchrony_rms_ms_after=round(after, 3),
               mean_abs_ms=round(float(np.mean([s['mean_abs_correction_ms'] for s in stats.values()])), 3),
               per_part=stats)
    return curves, out


def curve_at(curve, beats):
    """Correction in seconds at a beat (nearest value outside the curve)."""
    if not curve:
        return 0.0
    b = np.asarray([float(x) for x, _ in curve], float)
    v = np.asarray([float(y) for _, y in curve], float)
    return np.interp(np.asarray(beats, float), b, v)

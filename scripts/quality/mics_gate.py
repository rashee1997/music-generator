"""mics_gate.py - `preflight.mics`: the piece says how it is miked, and the numbers are physically possible.

The score's `mics` is one of:
  {"rig": "<mic_rigs preset>", "why": "<one line>", optional "mics" / "spots" / "seating" / "stage" overrides}
  false, with "mics_reason": "<one line>"          - no stage at all (a synth piece, a sound-design cue, ...)
A track may also say `"mics": false` with its own `"mics_reason"` to stay off the stage (a synth bed in an
orchestral cue). A score with no `mics` at all is an older project: a warning, and the old stereo path is kept.

This judges whether the choice is recorded and possible, never whether it is to anyone's taste.
"""
from __future__ import annotations


ROW = 'preflight.mics'
LIMITS = dict(z=(0.3, 8.0), tree_spacing=(0.5, 3.0), count=(1, 40), gain=(-40.0, 12.0),
              spot_d=(0.2, 5.0), spot_h=(0.3, 6.0))


def _reason(v):
    return isinstance(v, str) and len(v.strip()) >= 3


def _lookup(kind, name):
    import presets
    return presets.exact(kind, name)


def rig_problems(rig, lookup=_lookup):
    """Every way the rig is impossible or incomplete, as plain sentences."""
    out = []
    mics = rig.get('mics') or []
    lo, hi = LIMITS['count']
    if not lo <= len(mics) <= hi:
        out.append(f'{len(mics)} microphones: a rig has {lo} to {hi}')
    st = rig.get('stage') or {}
    w, dep = float(st.get('width_m', 0) or 0), float(st.get('depth_m', 0) or 0)
    if not (3.0 <= w <= 80.0 and 3.0 <= dep <= 80.0):
        out.append(f'stage {w} x {dep} m: give stage.width_m and stage.depth_m between 3 and 80 m')
    for m in mics:
        mid = m.get('id', '?')
        for k in ('x', 'y', 'z', 'model'):
            if m.get(k) is None:
                out.append(f'mic {mid}: no {k}')
        if m.get('model') and lookup('mic_models', m['model']) is None:
            out.append(f'mic {mid}: no mic_models preset "{m["model"]}"')
        try:
            z, x, y = float(m['z']), float(m['x']), float(m['y'])
        except (KeyError, TypeError, ValueError):
            continue
        if not LIMITS['z'][0] <= z <= LIMITS['z'][1]:
            out.append(f'mic {mid}: {z} m high; a stand or a hoist is {LIMITS["z"][0]} to {LIMITS["z"][1]} m')
        if w and dep and (abs(x) > w / 2 + 2 or not -6.0 <= y <= dep + 2):
            out.append(f'mic {mid}: at ({x}, {y}) m, off a {w} x {dep} m stage')
        g = float(m.get('gain_db', 0.0))
        if not LIMITS['gain'][0] <= g <= LIMITS['gain'][1]:
            out.append(f'mic {mid}: gain {g} dB is outside {LIMITS["gain"][0]} to {LIMITS["gain"][1]}')
        if not -1.0 <= float(m.get('pan', 0.0)) <= 1.0:
            out.append(f'mic {mid}: pan runs -1 to 1')
    tree = [m for m in mics if str(m.get('id', '')).startswith('tree_') and m.get('id') != 'tree_c']
    outs = [m for m in mics if m.get('role') == 'outrigger']
    if len(tree) == 2:
        sp = abs(float(tree[0]['x']) - float(tree[1]['x']))
        if not LIMITS['tree_spacing'][0] <= sp <= LIMITS['tree_spacing'][1]:
            out.append(f'tree left-right spacing {sp:.2f} m: a Decca tree is {LIMITS["tree_spacing"][0]} to {LIMITS["tree_spacing"][1]} m')
        if len(outs) == 2 and abs(float(outs[0]['x']) - float(outs[1]['x'])) < sp:
            out.append('outriggers closer together than the tree: they belong outside it, over the outer strings')
    spots = rig.get('spots') or {}
    for label, sp in [('spots', spots)] + [(f'spots.{k}', v) for k, v in (spots.get('by_kind') or {}).items() if v]:
        if not sp:
            continue
        if 'distance_m' in sp and not LIMITS['spot_d'][0] <= float(sp['distance_m']) <= LIMITS['spot_d'][1]:
            out.append(f'{label}: {sp["distance_m"]} m from the player; a spot is {LIMITS["spot_d"][0]} to {LIMITS["spot_d"][1]} m')
        if 'height_m' in sp and not LIMITS['spot_h'][0] <= float(sp['height_m']) <= LIMITS['spot_h'][1]:
            out.append(f'{label}: {sp["height_m"]} m high; a spot stand is {LIMITS["spot_h"][0]} to {LIMITS["spot_h"][1]} m')
        if sp.get('model') and lookup('mic_models', sp['model']) is None:
            out.append(f'{label}: no mic_models preset "{sp["model"]}"')
    for k, xy in (rig.get('seating') or {}).items():
        if not (isinstance(xy, (list, tuple)) and len(xy) == 2):
            out.append(f'seating.{k}: give [x, y] in metres')
    return out


def rows(score, lookup=_lookup):
    m = (score or {}).get('mics', None)
    tracks = (score or {}).get('tracks') or []
    if m is None:
        return [('WARN', ROW, 'no `mics` in the score: the piece keeps the older stereo placement. Choose a rig '
                 '("mics": {"rig": "decca_tree_scoring", "why": "..."}) or say "mics": false with a "mics_reason" '
                 '(references/spatial/mic-rigs.md)')]
    if m is False:
        if _reason(score.get('mics_reason')):
            return [('PASS', ROW, f'no microphones on purpose: {score["mics_reason"].strip()}')]
        return [('FAIL', ROW, '"mics": false needs a one-line "mics_reason" saying why this piece is not on a stage')]
    if not isinstance(m, dict):
        return [('FAIL', ROW, '"mics" is {"rig": ..., "why": ...} or false with a "mics_reason"')]
    probs = []
    name = str(m.get('rig') or '')
    if not name or name.upper() == 'CHOOSE':
        probs.append('choose a rig: "mics.rig" is still CHOOSE (decca_tree_scoring for an orchestra, '
                     'spaced_pair_chamber for a small group, or a project mic_rigs preset)')
    if not _reason(m.get('why')):
        probs.append('"mics.why" is empty: one line on why this rig, these distances and these heights suit the piece')
    rig = None
    if name and name.upper() != 'CHOOSE':
        rig = lookup('mic_rigs', name)
        if rig is None:
            probs.append(f'no mic_rigs preset "{name}"')
        else:
            rig = dict(rig)
            for k in ('mics', 'spots', 'seating', 'stage'):
                if k in m:
                    rig[k] = m[k]
            probs += rig_problems(rig, lookup)
    for t in tracks:
        if t.get('mics') is False and not _reason(t.get('mics_reason')):
            probs.append(f'track {t.get("name", "?")}: "mics": false needs a "mics_reason"')
        xy = (t.get('spatial') or {}).get('stage_xy')
        if xy is not None and rig:
            st = rig.get('stage') or {}
            try:
                x, y = float(xy[0]), float(xy[1])
                if abs(x) > float(st.get('width_m', 26)) / 2 or not 0 <= y <= float(st.get('depth_m', 19)):
                    probs.append(f'track {t.get("name", "?")}: stage_xy ({x}, {y}) is off the stage')
            except (TypeError, ValueError, IndexError):
                probs.append(f'track {t.get("name", "?")}: stage_xy is [x, y] in metres')
    if probs:
        return [('FAIL', ROW, '; '.join(probs))]
    out = [('PASS', ROW, f'rig {name}: {m["why"].strip()}')]
    seats = (rig or {}).get('seating') or {}
    loose = [t.get('name', '?') for t in tracks
             if t.get('mics') is not False and not (t.get('spatial') or {}).get('stage_xy')
             and not any(k in str(t.get('instrument', '')).lower() for k in seats)]
    if loose:
        out.append(('WARN', ROW, f'no seat on the stage for {", ".join(loose)}: give "spatial": {{"stage_xy": [x, y]}} '
                    'or the part is placed from its azimuth and distance'))
    return out


def readable(score):
    """One line for the plan sheet."""
    m = (score or {}).get('mics', None)
    if m is None:
        return 'Microphones: not chosen (older stereo placement)'
    if m is False:
        return f'Microphones: none, {score.get("mics_reason") or "no reason given"}'
    return f'Microphones: {m.get("rig")}, {m.get("why") or "no reason given"}'

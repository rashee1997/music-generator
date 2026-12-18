"""spatial_choice_gate.py - `preflight.spatial_3d`: every placed part says whether it gets 3D on headphones, and why.

The choice is the author's, part by part, not a rule by role. A placed part (one with a `spatial` block, on the
track or in its preset) carries:
  "binaural": true | "analytic" | false     - on the track, or inside its `spatial`
  "binaural_why": "<one line>"              - on the track, or inside its `spatial`
`"binaural": "CHOOSE"` (what setup_project writes) stops the preflight until the choice is made. A part that goes
3D must have a placement the head filters can use: azimuth -180..180, elevation -90..90, distance above 0 and at
most 200 m.

A score where no part has made a choice is an older project: one warning, and the mixer keeps its default
(`immersive.binaural_off_roles`). Once any part has chosen, every placed part must.

This judges whether the choice is recorded and possible, never whether it is to anyone's taste.
"""
from __future__ import annotations

ROW = 'preflight.spatial_3d'
LIMITS = dict(azimuth=(-180.0, 180.0), elevation=(-90.0, 90.0), distance=(0.0, 200.0))


def _reason(v):
    return isinstance(v, str) and len(v.strip()) >= 3


def _preset_spatial(tr):
    inst = tr.get('instrument', '')
    if not isinstance(inst, str) or not inst:
        return {}
    try:
        import presets
        if inst.startswith('sfx:'):
            cfg = presets.exact('sfx', inst[4:            ])
        elif inst.startswith('env:'):
            cfg = presets.exact('environments', inst[4:])
        else:
            cfg = presets.find_instrument(inst) or presets.exact('vocals', inst)
    except Exception:
        cfg = None
    return dict((cfg or {}).get('spatial') or {})


def _parts(score, preset_spatial):
    """(name, spatial, choice, why) for every placed track. The track's `spatial` replaces its preset's, as in the
    mixer; a track-level `binaural` / `binaural_why` wins over the one inside `spatial`."""
    out = []
    for i, tr in enumerate((score or {}).get('tracks') or []):
        sp = dict(tr['spatial']) if isinstance(tr.get('spatial'), dict) else preset_spatial(tr)
        if not sp:
            continue
        choice = tr['binaural'] if 'binaural' in tr else sp.get('binaural')
        why = tr.get('binaural_why') or sp.get('binaural_why')
        out.append((str(tr.get('name') or i), sp, choice, why))
    return out


def _placement_problems(sp):
    probs = []
    for k, (lo, hi) in LIMITS.items():
        if k not in sp:
            continue
        try:
            v = float(sp[k])
        except (TypeError, ValueError):
            probs.append(f'{k} is not a number')
            continue
        if k == 'distance' and not lo < v <= hi or k != 'distance' and not lo <= v <= hi:
            probs.append(f'{k} {v:g} is outside {lo:g}..{hi:g}')
    return probs


def rows(score, preset_spatial=_preset_spatial):
    parts = _parts(score, preset_spatial)
    if not parts:
        return []
    chosen = [p for p in parts if p[2] is not None]
    if not chosen:
        return [('WARN', ROW, f'no part says whether it gets 3D on headphones ({len(parts)} placed): the mixer keeps '
                 'its role default. Give each placed part "binaural": true or false with a one-line "binaural_why" '
                 '(SKILL.md, spatial staging)')]
    probs, on = [], []
    for name, sp, choice, why in parts:
        if choice is None:
            probs.append(f'{name}: no 3D choice ("binaural": true or false, with a "binaural_why")')
            continue
        if isinstance(choice, str) and choice.upper() == 'CHOOSE':
            probs.append(f'{name}: "binaural" is still CHOOSE')
            continue
        if not (isinstance(choice, bool) or choice == 'analytic'):
            probs.append(f'{name}: "binaural" is true, "analytic" or false, not {choice!r}')
            continue
        if not _reason(why):
            probs.append(f'{name}: "binaural_why" is empty: one line on why this part does or does not go 3D')
        if choice:
            bad = _placement_problems(sp)
            if bad:
                probs.append(f'{name}: 3D placement impossible ({"; ".join(bad)})')
            on.append(name)
    if probs:
        return [('FAIL', ROW, '; '.join(probs))]
    return [('PASS', ROW, f'3D on headphones for {len(on)} of {len(parts)} placed parts'
             + (f' ({", ".join(on)})' if on else ''))]

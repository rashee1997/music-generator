"""film_sections.py - `preflight.film_sections`: an orchestral film cue is missing a whole family of the orchestra.

Only ever a warning: a cue can leave out the brass on purpose. Write the choice in the score's `sections_omitted`
({"brass": "a quiet string cue, brass would weigh it down"}) and the row is quiet. The template is
references/data/presets/orchestra/film_orchestra.json; the guide is references/workflow/film-orchestra.md.
"""
from __future__ import annotations

import json
import os

ROW = 'preflight.film_sections'
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(HERE, '..', 'references', 'data', 'presets', 'orchestra', 'film_orchestra.json')
FILM_WORDS = ('cinematic', 'orchestral', 'film', 'trailer', 'score', 'epic', 'hollywood')


def template():
    with open(TEMPLATE, encoding='utf-8') as fh:
        return json.load(fh)


def _is_film(score, present):
    words = ' '.join(str(score.get(k) or '') for k in ('piece_type', 'mix_preset', 'space', 'title')).lower()
    rig = str((score.get('mics') or {}).get('rig') or '') if isinstance(score.get('mics'), dict) else ''
    return any(w in words for w in FILM_WORDS) or rig == 'decca_tree_scoring' or len(present) >= 3


def rows(score):
    try:
        tpl = template()
    except (OSError, ValueError):
        return []
    fams = tpl['families']
    present = set()
    for t in (score or {}).get('tracks') or []:
        inst = str(t.get('instrument') or '').lower()
        for fam, cfg in fams.items():
            if any(k in inst for k in cfg['keywords']):
                present.add(fam)
    if not present or not _is_film(score or {}, present):
        return []
    omitted = (score or {}).get('sections_omitted') or {}
    missing = [f for f in tpl['core_families'] if f not in present
               and not (isinstance(omitted.get(f), str) and omitted[f].strip())]
    if not missing:
        return [('PASS', ROW, f'families: {", ".join(sorted(present))}')]
    return [('WARN', ROW, f'no {", ".join(missing)} in an orchestral cue. If that is the plan, write it in "sections_omitted" '
             'with a reason; if not, see references/workflow/film-orchestra.md for sizes, seats and doublings')]

# SPDX-License-Identifier: AGPL-3.0-or-later
"""composer_brief.py - the one page a piece is composed from, written and realised before the compliance work.

    python scripts/composer_brief.py check <project>                  # the brief is complete
    python scripts/composer_brief.py check <project> --score <score>  # ... and the score realises it

<project>/direction/composer_brief.json
    {"idea": "one sentence: what happens to whom",
     "hook": {"track": "horn_theme", "at_bar": 5, "shape": "the motif in words: rises a fifth, falls to the third"},
     "form": ["what each section does to the hook", ...],
     "orchestration": ["who carries what, at which dynamic", ...],
     "bold_choices": [{"choice": "...", "why": "...", "evidence": "where in the score"}, 1 to 3],
     "generic_version": "the piece an inattentive composer would write for this brief, which this one is not"}

One to three bold choices: a brief that takes no risk produces the generic version, and a brief that takes
ten has no point of view. Three is a good number; one is enough if it is the right one. The realisation check reads
the score: the hook is played by its track at its bar, and no track repeats more than `max_copy_share` of its bars
exactly (default in references/data/presets/composition/composition.json; an ostinato that must repeat says so
in the brief's orchestration and is listed in `copy_ok`).
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import candidates  # noqa: E402

KEYS = {'idea', 'hook', 'form', 'orchestration', 'bold_choices', 'generic_version', 'copy_ok', 'max_copy_share'}
PLACEHOLDER = re.compile(r'^\s*$|\bTODO\b|\bTBD\b|^\.\.\.$|placeholder|<[^>]+>', re.I)


def _text(v, where, out, min_words=3):
    if not isinstance(v, str) or PLACEHOLDER.search(v) or len(v.split()) < min_words:
        out.append(f'{where}: write it (at least {min_words} words, no placeholder)')


def problems(b):
    out = []
    if not isinstance(b, dict):
        return ['the brief must be an object']
    for k in b:
        if k not in KEYS:
            out.append(f'unknown key "{k}"')
    _text(b.get('idea'), 'idea', out, 8)
    h = b.get('hook')
    if not isinstance(h, dict) or not h.get('track') or not isinstance(h.get('at_bar'), int):
        out.append('hook: needs "track", "at_bar" (an integer) and "shape"')
    else:
        _text(h.get('shape'), 'hook.shape', out, 3)
    for k, n, words in (('form', 2, 1), ('orchestration', 2, 3)):
        v = b.get(k)
        if not isinstance(v, list) or len(v) < n:
            out.append(f'{k}: at least {n} entries')
        else:
            for i, x in enumerate(v):
                _text(x, f'{k}[{i}]', out, words)
    bc = b.get('bold_choices')
    if not isinstance(bc, list) or not 1 <= len(bc) <= 3:
        out.append('bold_choices: one to three, each {choice, why, evidence}')
    else:
        seen = set()
        for i, c in enumerate(bc):
            if not isinstance(c, dict):
                out.append(f'bold_choices[{i}] must be an object')
                continue
            for k in ('choice', 'why', 'evidence'):
                _text(c.get(k), f'bold_choices[{i}].{k}', out, 2)
            key = str(c.get('choice', '')).strip().lower()
            if key in seen:
                out.append(f'bold_choices[{i}] repeats an earlier choice')
            seen.add(key)
    _text(b.get('generic_version'), 'generic_version', out, 5)
    return out


def realised(b, score):
    """{hook_found, copy_share: {track: share}, copy_heavy: [tracks]} for a score against the brief."""
    ts = score.get('ts') or [4, 4]
    bb = float(ts[0]) * 4.0 / float(ts[1])
    h = b.get('hook') or {}
    import engine_data
    cfg = engine_data.block('composition', 'brief')
    lim = float(b.get('max_copy_share', cfg['max_copy_share']))
    ok = set(b.get('copy_ok') or [])
    found = False
    shares, heavy = {}, []
    for tr in score.get('tracks', []):
        name = tr.get('name') or tr.get('instrument')
        notes = [n for n in tr.get('notes', []) if isinstance(n, dict) and 'p' in n]
        if name == h.get('track'):
            a = (int(h.get('at_bar', 1)) - 1) * bb
            found = any(a - 1e-6 <= float(n['t']) < a + bb for n in notes)
        bars = {int(float(n['t']) // bb) for n in notes}
        if len(bars) >= int(cfg['min_bars']):
            s = candidates.bar_copy_share(notes, bb)
            shares[name] = round(s, 3)
            if s > lim and name not in ok:
                heavy.append(name)
    return {'hook_found': found, 'copy_share': shares, 'copy_heavy': heavy, 'max_copy_share': lim}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check')
    c.add_argument('project')
    c.add_argument('--score')
    a = ap.parse_args(argv)
    path = os.path.join(a.project, 'direction', 'composer_brief.json')
    if not os.path.exists(path):
        print(f'[FAIL] no composer brief: write {path} first (the piece is composed from it)')
        return 1
    with open(path, encoding='utf-8') as fh:
        b = json.load(fh)
    bad = problems(b)
    for p in bad:
        print(f'[FAIL] composer_brief.{p}')
    rc = 1 if bad else 0
    if a.score:
        with open(a.score, encoding='utf-8') as fh:
            rep = realised(b, json.load(fh))
        print(f"[{'PASS' if rep['hook_found'] else 'FAIL'}] hook: {b['hook']['track']} at bar {b['hook']['at_bar']}")
        for name, s in sorted(rep['copy_share'].items()):
            state = 'WARN' if name in rep['copy_heavy'] else 'PASS'
            print(f'[{state}] {name}: {s:.0%} of bars repeat an earlier bar exactly (limit {rep["max_copy_share"]:.0%})')
        rc = rc or (0 if rep['hook_found'] else 1)
    if not bad:
        print('[PASS] composer brief complete')
    return rc


if __name__ == '__main__':
    raise SystemExit(main())

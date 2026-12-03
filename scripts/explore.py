#!/usr/bin/env python3
"""explore.py - several valid, different takes on one brief, instead of one template with a new seed.

    python scripts/explore.py --emotion melancholy --genre piano --duration 40 -n 6 --out-dir cand/
    python scripts/explore.py --brief brief.json -n 8 --boldness 0.8 --out-dir cand/

compose.py with a different seed changes the notes and little else: the tempo, the bar, the progression family and the
form come out the same, so ten seeds are one idea. This script varies the levers compose.py already has, each inside the
set the brief's own emotion allows (compose.EMOTIONS: its modes, tempo band, progressions, keys, arc; bars from
meter.suggest), so a different take is a different choice and never a different mood.

What it does, in order:
  1. Candidate 0 is the engine's own answer (the baseline). Candidates 1..n-1 draw their levers from the emotion's
     allowed sets; `--boldness` (0..1) is how often a lever leaves the baseline: 0 keeps the baseline everywhere,
     1 draws every lever.
  2. Each candidate is composed and measured with what the repository already has (expression_report.melody_variety,
     features_report.collect). A candidate that fails to compose, has too few figure notes, or repeats a bar too often is
     dropped, with the reason.
  3. A take may also hand its figure to a modelled instrument (synth:<name>) whose preset `range` covers the melody and
     which the brief's `avoid_sounds` allows; the chord, pad and bass parts keep playing under it. `--no-palette` turns it off.
  4. From the survivors it keeps the set that differs most from each other, starting from the best measured one.

Measurements are not taste. They drop what is plainly weak and spread the choice; a person decides which take sounds
right, and nothing here has been listened to. The scores are written for pipeline.py / render_natural.py to render.
"""
import argparse
import copy
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'helpers'))

FORMS = ('AABA', 'ABAB', 'ABAC', 'AABB')      # compose.py reads the string letter by letter
VARIATION = (0.35, 0.75)                        # compose's `variation`: 0 copies every bar, 1 changes most
BARS = (3, 4, 5)                                # beats per bar compose.py can write (quarter-note beats)
MAX_IDENTICAL_BAR_SHARE = 0.5                   # starting value: more repeated bars than this is a loop, not a take
MIN_FIGURE_NOTES = 8                            # starting value
MIN_RANGE_SEMITONES = 4                         # starting value: a figure that never leaves a third is a drone


def _pick(rng, options, baseline, boldness):
    """The baseline unless the draw says to leave it (probability = boldness)."""
    options = list(options)
    if not options or rng.random() >= boldness:
        return baseline
    return options[int(rng.integers(len(options)))]


def _meters(brief_text, bb):
    """Beats per bar the brief's own idioms allow (meter.suggest), keeping to the quarter-note bars compose.py can write."""
    import meter
    got = []
    for c in meter.suggest(brief_text, n=3)['candidates']:
        num, _, den = str(c['meter']).partition('/')
        if den == '4' and num.isdigit() and int(num) in BARS:
            got.append(int(num))
    return sorted(set(got) | {bb})


def draw(brief, i, boldness, seed):
    """The levers of candidate i. Candidate 0 changes nothing; every other lever stays inside the emotion's own set."""
    import compose
    out = copy.deepcopy(brief)
    out['seed'] = int(seed) + i
    if i == 0:
        return out, {}
    emo, known = compose.resolve_emotion(brief)
    if not known:
        raise ValueError('the brief names no emotion the engine knows (python scripts/compose.py --list); '
                         'exploring around a fallback mood would not keep the intent')
    E = compose.EMOTIONS[emo]
    rng = np.random.default_rng([int(seed), i])
    levers = {}
    mode = _pick(rng, E['modes'], brief.get('mode'), boldness)
    if mode:
        levers['mode'] = mode
    lo, hi = E['bpm']
    if rng.random() < boldness:
        levers['bpm'] = round(float(rng.uniform(lo, hi)), 1)
    progs = E['prog'].get(levers.get('mode') or brief.get('mode') or E['modes'][0]) or []
    if progs and rng.random() < boldness:
        levers['progression'] = progs[int(rng.integers(len(progs)))]
    bb = int(brief.get('beats_per_bar', 4))
    text = ' '.join(str(brief.get(k, '')) for k in ('emotion', 'scene', 'genre', 'style'))
    got = _pick(rng, _meters(text, bb), bb, boldness)
    if got != bb:
        levers['beats_per_bar'] = got
    form = _pick(rng, FORMS, None, boldness)
    if form:
        levers['form'] = form
    if rng.random() < boldness:
        levers['key'] = E['keys'][int(rng.integers(len(E['keys'])))]
    levers['variation'] = round(float(rng.uniform(*VARIATION)), 2)
    out.update(levers)
    return out, levers


def _figure_track(score):
    """The track that carries the figure: the melody or lead track with the most notes."""
    tracks = [t for t in score['tracks'] if t.get('role') in ('melody', 'lead') and t.get('notes')]
    return max(tracks, key=lambda t: len(t['notes'])) if tracks else None


def lead_options(score, avoid=()):
    """Modelled instruments that can play this take's figure as written: shipped `instrument/2` presets whose `range`
    covers every note, minus any the brief's `avoid_sounds` rules out. Range is a fact in the preset; whether the
    instrument suits the mood is not measured here (see the closing note)."""
    from instrument_engine import preset as ip
    tr = _figure_track(score)
    if tr is None:
        return []
    lo, hi = min(int(n['p']) for n in tr['notes']), max(int(n['p']) for n in tr['notes'])
    avoid = [str(a).lower().strip() for a in avoid if str(a).strip()]
    out = []
    for name, p in sorted(ip.list_presets().items()):
        r = p.get('range') or []
        text = (name + ' ' + str(p.get('summary', ''))).lower()
        if len(r) == 2 and r[0] <= lo and hi <= r[1] and not any(a in text for a in avoid):
            out.append(name)
    return out


def apply_lead(score, name):
    """Hand the figure to a modelled instrument. The chord, pad and bass parts keep playing under it, so the model is
    layered with a real section and not left alone in a band."""
    tr = _figure_track(score)
    was = tr['instrument']
    tr['instrument'] = f'synth:{name}'
    score.setdefault('meta', {})['lead_was'] = was
    return was


def _figure(score):
    """The notes of the figure (melody or lead tracks), in time order, with each note's bar."""
    bb = int((score.get('ts') or [4, 4])[0])
    notes = sorted((n for t in score['tracks'] if t.get('role') in ('melody', 'lead') for n in t['notes']), key=lambda n: n['t'])
    return [(int(n['p']), int(float(n['t']) // bb)) for n in notes]


def measure(score):
    """Figure variety from the notes themselves (expression_report refuses to measure a short piece, which reads as
    flat), plus the advisory feature rows from features_report."""
    import features_report as fr
    fig = _figure(score)
    steps = [b[0] - a[0] for a, b in zip(fig, fig[1:])]
    counts = {}
    for d in steps:
        counts[d] = counts.get(d, 0) + 1
    total = float(sum(counts.values()))
    entropy = -sum(c / total * np.log2(c / total) for c in counts.values()) if total else 0.0
    bars = {}
    for p, bar in fig:
        bars.setdefault(bar, []).append(p)
    shapes = [tuple(q - v[0] for q in v) for v in bars.values()]
    identical = (1.0 - len(set(shapes)) / len(shapes)) if shapes else 0.0
    rows = fr.collect(score) or []
    warns = [r for r in rows if r.get('state') == 'WARN']
    fails = [r for r in rows if r.get('state') == 'FAIL']
    return dict(notes=len(fig), entropy=float(entropy), range=(max(p for p, _ in fig) - min(p for p, _ in fig)) if fig else 0,
                identical=float(identical), warns=len(warns), fails=len(fails), warn_rows=[r['row'] for r in warns])


def verdict(m):
    """Why a candidate is dropped, or None."""
    if m['fails']:
        return f"{m['fails']} feature row(s) FAIL"
    if m['notes'] < MIN_FIGURE_NOTES:
        return f"only {m['notes']} figure notes"
    if m['range'] < MIN_RANGE_SEMITONES:
        return f"the figure spans {m['range']} semitones"
    if m['identical'] > MAX_IDENTICAL_BAR_SHARE:
        return f"{m['identical']:.0%} of its bars repeat exactly"
    return None


def quality(m):
    """One number to order the survivors: a varied figure with few advisory warnings. A starting value, not a judgement."""
    return min(m['entropy'], 3.5) / 3.5 + min(m['range'], 14) / 14 - 0.15 * m['warns'] - m['identical']


def distance(a, b):
    """How different two candidates are, from their levers (0 = the same take)."""
    d = 0.0
    d += abs(a['bpm'] - b['bpm']) / 30.0
    d += 0.0 if a['mode'] == b['mode'] else 0.5
    d += 0.0 if a['lead'] == b['lead'] else 0.8      # the timbre of the figure is the most audible difference
    d += 0.0 if a['ts'] == b['ts'] else 0.7
    d += 0.0 if a['progression'] == b['progression'] else 0.4
    d += 0.0 if a['form'] == b['form'] else 0.3
    d += 0.0 if a['arc'] == b['arc'] else 0.3
    d += 0.0 if a['key'] == b['key'] else 0.2
    d += 0.0 if a['contour'] == b['contour'] else 0.5
    return d


def contour(score, n=24):
    p = [x['p'] for t in score['tracks'] if t.get('role') in ('melody', 'lead') for x in t['notes']]
    return tuple((q > r) - (q < r) for r, q in zip(p, p[1:]))[:n]


def facts(score, levers):
    return dict(bpm=float(score['bpm']), mode=str(score['key']).split(' ', 1)[-1], key=str(score['key']).split(' ', 1)[0],
                lead=(_figure_track(score) or {}).get('instrument', ''), ts=list(score['ts']), progression=score.get('meta', {}).get('progression', ''), form=score.get('meta', {}).get('form', ''),
                arc=score.get('meta', {}).get('arc', ''),
                contour=contour(score))


def explore(brief, n=6, boldness=0.6, seed=None, palette=True):
    """Compose n candidates, measure them, and return (kept, dropped): both lists of dicts with the score, levers and numbers."""
    import compose
    seed = int(brief.get('seed', 7) if seed is None else seed)
    cands = []
    for i in range(max(1, n)):
        b, levers = draw(brief, i, float(boldness), seed)
        try:
            score = compose.compose(b)
        except Exception as exc:                                  # a lever combination compose.py cannot write
            cands.append(dict(i=i, levers=levers, dropped=f'compose failed: {exc}'))
            continue
        levers = dict(levers)
        if i > 0 and palette:
            opts = lead_options(score, brief.get('avoid_sounds') or ())
            r = np.random.default_rng([seed, i, 99])
            if opts and r.random() < boldness:
                pick = opts[int(r.integers(len(opts)))]
                levers['lead'] = f'synth:{pick}'
                levers['lead_was'] = apply_lead(score, pick)
        m = measure(score)
        cands.append(dict(i=i, levers=levers, score=score, m=m, dropped=verdict(m), facts=facts(score, levers), q=quality(m)))
    ok = [c for c in cands if not c.get('dropped')]
    ok.sort(key=lambda c: -c['q'])
    kept = ok[:1]
    pool = ok[1:]
    while pool and len(kept) < n:                                 # greedy: the survivor furthest from everything kept
        nxt = max(pool, key=lambda c: min(distance(c['facts'], k['facts']) for k in kept) + 0.25 * c['q'])
        kept.append(nxt)
        pool.remove(nxt)
    dropped = [c for c in cands if c.get('dropped')] + pool
    return kept, dropped


def main(argv=None):
    ap = argparse.ArgumentParser(description='Several valid, different takes on one brief.')
    ap.add_argument('--brief', help='a compose.py brief (JSON)')
    ap.add_argument('--emotion')
    ap.add_argument('--scene')
    ap.add_argument('--genre')
    ap.add_argument('--duration', type=float)
    ap.add_argument('--seed', type=int)
    ap.add_argument('-n', type=int, default=6, help='candidates to compose (candidate 0 is the engine\'s own answer)')
    ap.add_argument('--boldness', type=float, default=0.6, help='0 keeps the baseline everywhere, 1 draws every lever')
    ap.add_argument('--no-palette', action='store_true', help="keep the engine's own lead instrument in every take")
    ap.add_argument('--out-dir', default='candidates')
    a = ap.parse_args(argv)
    brief = json.load(open(a.brief)) if a.brief else {}
    for k, v in (('emotion', a.emotion), ('scene', a.scene), ('genre', a.genre), ('duration_s', a.duration), ('seed', a.seed)):
        if v is not None:
            brief[k] = v
    if not (brief.get('emotion') or brief.get('scene')):
        ap.error('give an --emotion or a --scene (or a --brief with one)')
    kept, dropped = explore(brief, a.n, a.boldness, a.seed, palette=not a.no_palette)
    os.makedirs(a.out_dir, exist_ok=True)
    rows = []
    for rank, c in enumerate(kept):
        path = os.path.join(a.out_dir, f'take{c["i"]:02d}_score.json')
        json.dump(c['score'], open(path, 'w'), indent=1)
        f = c['facts']
        rows.append(dict(take=c['i'], file=path, bpm=f['bpm'], key=f"{f['key']} {f['mode']}", ts=f['ts'], levers=c['levers'],
                         measured={k: v for k, v in c['m'].items() if k != 'warn_rows'}, warns=c['m']['warn_rows']))
        print(f"take {c['i']:>2}  {f['key']:>3} {f['mode']:<10} {f['bpm']:>5.1f} bpm  {f['ts'][0]}/{f['ts'][1]}  {f['lead']:<18} "
              f"entropy {c['m']['entropy']:.2f}  range {c['m']['range']:>2}  warns {c['m']['warns']}  -> {path}")
    for c in dropped:
        print(f"dropped {c['i']:>2}: {c.get('dropped') or 'less different than a take already kept'}")
    json.dump(dict(brief=brief, boldness=a.boldness, kept=rows,
                   dropped=[dict(take=c['i'], why=c.get('dropped') or 'near-duplicate of a kept take') for c in dropped],
                   note='measurements drop weak takes and spread the choice; nothing here was listened to'),
              open(os.path.join(a.out_dir, 'candidates.json'), 'w'), indent=1)
    print('\nNothing here was listened to. A modelled lead is chosen because its range covers the melody, not because it suits the\n'
          'mood: that is for your ear. Pick a take, then render its score with scripts/pipeline.py.')
    return 0


if __name__ == '__main__':
    sys.exit(main())

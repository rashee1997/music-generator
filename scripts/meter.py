# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""meter.py - time signatures that change, and the arithmetic around them.

A score names one `ts` today, so a bar is one length from the first note to the last. Real forms change meter:
a 7/8 section into 4/4, a 3/4 waltz into a 4/4 chorus, a 5/4 vamp under a 4/4 theme. This module is the plan and the
map for that: a validated `meter_plan` on the score, a beat-to-bar map every other module can share, metric
modulation, and tuplet durations.

    "meter_plan": [{"at_beat": 0, "num": 4, "den": 4},
                   {"at_beat": 32, "num": 7, "den": 8},
                   {"at_beat": 60, "num": 4, "den": 4}]

`at_beat` is a beat count on the score's own clock (the same clock `tempo_points` uses). A plan must start at 0,
be strictly increasing and only use denominators the engine can divide (2, 4, 8, 16). `bar_map()` returns every
bar with its meter, its start beat and its length in beats, so a renderer, a notation export or a report can all
agree on where bar 9 is.

A score without `meter_plan` behaves exactly as before: one `ts` for the whole piece.

The performance layer reads the plan per beat: `position(plan, beat)` says where a note sits in its bar and in a
compound bar's group, and `accent_at(plan, beat)` is the metric weight the humanizer accents with (1.0 bar line,
0.7 a compound group start, 0.65 an even bar's half, 0.4 on beat, 0.15 an eighth). A track that declares its own
`meter` ([num, den]) plays that cycle with no plan: polymeter, anchored by the tracks that keep the piece's bar
(see `references/workflow/meter-and-tempo.md`). `median_bar(score)` is the one bar length a report written before
plans existed should use.
"""
import argparse
import json
import os
import re
import sys

DENOMINATORS = (2, 4, 8, 16)
IDIOMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'data', 'presets', 'meter', 'idioms.json')
MIN_WHY = 24                       # a reason shorter than this is a word, not a decision
MIN_CONSIDERED = 2                 # the bars a piece in 4/4 says it weighed and why each lost


def beats_per_bar(num, den=4):
    """Quarter-note beats in one bar of num/den (a 3/8 bar is 1.5 beats at a quarter-note pulse)."""
    num, den = int(num), int(den)
    if num <= 0 or den not in DENOMINATORS:
        raise ValueError(f'{num}/{den}: a bar needs a positive numerator and a denominator in {DENOMINATORS}')
    return num * 4.0 / den


def default_plan(score):
    ts = score.get('ts') or [4, 4]
    return [dict(at_beat=0.0, num=int(ts[0]), den=int(ts[1]))]


def validate_plan(plan):
    """Return the plan normalised, or raise ValueError naming the first entry that cannot be played."""
    if not plan:
        raise ValueError('meter_plan is empty: a piece needs at least one meter')
    out = []
    prev = None
    for i, row in enumerate(plan):
        if not isinstance(row, dict):
            raise ValueError(f'meter_plan[{i}] is not an object')
        try:
            at = float(row['at_beat'])
            num = int(row['num'])
            den = int(row.get('den', 4))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f'meter_plan[{i}] needs at_beat, num and den ({exc})') from exc
        beats_per_bar(num, den)
        if at < 0:
            raise ValueError(f'meter_plan[{i}].at_beat is negative')
        if i == 0 and at != 0:
            raise ValueError(f'meter_plan[0].at_beat must be 0, not {at:g}')
        if prev is not None and at <= prev:
            raise ValueError(f'meter_plan[{i}].at_beat ({at:g}) must be greater than the previous ({prev:g})')
        out.append(dict(at_beat=at, num=num, den=den, beats_per_bar=beats_per_bar(num, den)))
        prev = at
    return out


def plan_for(score):
    """The score's validated plan, or its single `ts` as a one-entry plan."""
    if score.get('meter_plan'):
        return validate_plan(score['meter_plan'])
    return validate_plan(default_plan(score))


def bar_map(score, total_beats=None):
    """Every bar of the piece: {index, start_beat, end_beat, beats, num, den}."""
    plan = plan_for(score)
    end = float(total_beats) if total_beats is not None else _score_end(score)
    bars = []
    index = 0
    for i, seg in enumerate(plan):
        start = seg['at_beat']
        stop = plan[i + 1]['at_beat'] if i + 1 < len(plan) else max(start, end)
        if stop <= start:
            continue
        bpb = seg['beats_per_bar']
        t = start
        while t < stop - 1e-9:
            bars.append(dict(index=index, start_beat=round(t, 6), end_beat=round(min(stop, t + bpb), 6),
                             beats=round(min(stop, t + bpb) - t, 6), num=seg['num'], den=seg['den']))
            index += 1
            t += bpb
    return bars


def median_bar(score):
    """The bar length most of the piece is in (quarter-note beats), for a report that needs one number.

    A bar-block test, a motif length or a feature row written before meter plans existed needs one bar length;
    a score whose meter changes has no single one, so this returns the median bar of its plan.
    """
    if not score.get('meter_plan'):
        ts = score.get('ts') or [4, 4]
        return beats_per_bar(ts[0], ts[1] if len(ts) > 1 else 4)
    import statistics
    bars = bar_map(score)
    if not bars:
        return 4.0
    return float(statistics.median(b['beats'] for b in bars))


def bar_at(score, beat, total_beats=None):
    """The bar containing `beat` (the last bar when the beat is past the end)."""
    bars = bar_map(score, total_beats)
    if not bars:
        return None
    for b in bars:
        if b['start_beat'] <= beat < b['end_beat'] - 1e-9:
            return b
    return bars[-1]


def position(plan, beat):
    """Where `beat` sits in a validated plan: {bar_start, bar_len, pos, num, den, compound, group, group_len}.

    `pos` and `bar_len` are quarter-note beats from the start of the bar, so a 9/8 bar is 4.5 long and its three
    dotted-quarter groups start at 0, 1.5 and 3.0. This is the per-beat lookup the performance layer needs: a
    humanizer that accents `beat % 4` turns every 9/8 bar into a 4/4 bar with a beat missing.
    """
    if not plan:
        raise ValueError('position needs a validated meter plan')
    beat = float(beat)
    seg = plan[0]
    for s in plan:                       # the last segment that starts at or before the beat
        if beat >= float(s['at_beat']) - 1e-9:
            seg = s
    bpb = float(seg['beats_per_bar'])
    pos = (beat - float(seg['at_beat'])) % bpb
    num, den = int(seg['num']), int(seg['den'])
    compound = den == 8 and num > 3 and num % 3 == 0
    group_len = 1.5 if compound else bpb
    group = int(pos // group_len + 1e-9)
    return dict(bar_start=round(beat - pos, 6), bar_len=bpb, pos=round(pos, 6), num=num, den=den,
                compound=compound, group=group, group_len=group_len)


def accent_at(plan, beat, upbeat=False):
    """Metric weight 0..1 for a beat under a meter plan (same scale as humanize._beat_accent).

    The bar line is 1.0; an even bar's half is 0.65 and a compound bar's other group starts are 0.7 (a 9/8 bar
    breathes on its three dotted-quarter groups, not on a half that does not exist); an on-beat note is 0.4, an
    eighth 0.15. A phrase written in 9/8 therefore accents 1.5 and 3.0, where `beat % 4` accents 2.0.
    """
    p = position(plan, beat)
    pos, bar, num, den = p['pos'], p['bar_len'], p['num'], p['den']
    if upbeat:
        if abs(pos * 2 - round(pos * 2)) < 0.04 and abs(pos - round(pos)) > 0.04:
            return 1.0
        if abs(pos * 4 - round(pos * 4)) < 0.04 and abs(pos * 2 - round(pos * 2)) > 0.04:
            return 0.85
        if abs(pos) < 0.02:
            return 0.75
        return 0.4
    if abs(pos) < 0.02:
        return 1.0
    if p['compound']:
        # the pulse is the dotted quarter (1.5 quarter beats): its group starts are the accents, the eighths
        # between them are weak, and a quarter-note grid does not exist in this bar
        if abs(pos - round(pos / 1.5) * 1.5) < 0.02:
            return 0.7
        return 0.15 if abs(pos * 2 - round(pos * 2)) < 0.04 else 0.0
    if num % 2 == 0 and abs(pos - bar / 2.0) < 0.02:
        return 0.65
    if abs(pos - round(pos)) < 0.02:
        return 0.4
    if abs(pos * 2 - round(pos * 2)) < 0.04:
        return 0.15
    return 0.0


def metric_modulation(bpm, ratio=(3, 2)):
    """The new pulse after a metric modulation: `ratio` is (new subdivision, old subdivision)."""
    bpm = float(bpm)
    new, old = ratio
    if bpm <= 0 or new <= 0 or old <= 0:
        raise ValueError('metric_modulation needs positive tempo and ratio terms')
    return bpm * float(new) / float(old)


def tuplet(beats, n=3, in_the_time_of=2):
    """The duration of one note in an n-tuplet that fits `beats` where `in_the_time_of` normally would."""
    if beats <= 0 or n <= 0 or in_the_time_of <= 0:
        raise ValueError('tuplet needs positive beats, n and in_the_time_of')
    return float(beats) * float(in_the_time_of) / float(n)


def _score_end(score):
    end = 0.0
    for tr in score.get('tracks', []):
        for n in tr.get('notes', []):
            try:
                end = max(end, float(n['t']) + float(n.get('d', 0.0)))
            except (KeyError, TypeError, ValueError):
                continue
    if end <= 0:
        ts = score.get('ts') or [4, 4]
        end = 8 * beats_per_bar(ts[0], ts[1])
    return end


def report(score, sheet=None):
    """Validate the plan and check the sheet's section edges land on a bar line.

    A section that starts mid-bar is legal music but it is usually a mistake in a plan: the arrangement then
    changes meter in the middle of a phrase. Reported, never fatal.
    """
    out = dict(plan=[], bars=0, flags=[])
    try:
        plan = plan_for(score)
    except ValueError as exc:
        out['flags'].append(str(exc))
        return out
    out['plan'] = plan
    bars = bar_map(score)
    out['bars'] = len(bars)
    decided = decision_problems(sheet)
    if len(plan) == 1 and plan[0]['num'] == 4 and plan[0]['den'] == 4:
        # 4/4 is the default every piece falls into: it has to be a recorded choice, not an absence of one
        if decided:
            out['flags'].append('one meter for the whole piece (4/4) and no recorded decision: ' + '; '.join(decided)
                                + ". Run `python scripts/meter.py suggest \"<the brief>\"` and write the sheet's `meter` block")
    elif decided and sheet is not None:
        out['flags'].append(f"meter {plan[0]['num']}/{plan[0]['den']} has no recorded reason: " + '; '.join(decided))
    starts = [float(b['start_beat']) for b in bars]
    for sec in (sheet or {}).get('sections') or []:
        at = _section_start_beat(score, sec)
        # a section edge is written in seconds and the bar line in beats: a round-trip through the tempo is exact
        # only to a few decimals, so a 1e-4-beat tolerance keeps a rounded second from being called a mid-bar start
        if at is not None and not any(abs(at - s) < 1e-4 for s in starts):
            name = sec.get('name') or sec.get('id') or '?'
            out['flags'].append(f'section {name!r} starts at beat {at:g}, which is not a bar line')
    return out


def decision_problems(sheet):
    """What the sheet's `meter` block still lacks to be a decision: a real `why`, and (for 4/4) the bars it weighed.

    Empty = decided. `plan` may say 4/4, but only with a reason that is not the template's TODO and at least
    `MIN_CONSIDERED` alternatives, each with the reason it lost; a pulse-is-the-subject piece writes that in `why`."""
    blk = (sheet or {}).get('meter')
    if not isinstance(blk, dict):
        return ['the sheet has no `meter` block']
    out = []
    why = str(blk.get('why') or '').strip()
    if not why or why.upper().startswith('TODO') or len(why) < MIN_WHY:
        out.append('`meter.why` is empty, a TODO or too short to be a reason')
    cons = blk.get('considered')
    plan = str(blk.get('plan') or '')
    if plan.strip().startswith('4/4') and '/' not in plan.replace('4/4', ''):
        good = [c for c in (cons or []) if isinstance(c, dict) and c.get('meter') and len(str(c.get('rejected_because') or '').strip()) >= 12]
        if len(good) < MIN_CONSIDERED:
            out.append(f'4/4 only: `meter.considered` needs {MIN_CONSIDERED} other bars with `rejected_because` '
                       '(a groove, march or loop says so in `why` and still lists two)')
    return out


def idioms(project=None):
    """The idiom table, with the project's own `presets/meter/idioms.json` laid over it (its entries win by `id`)."""
    with open(IDIOMS, encoding='utf-8') as fh:
        doc = json.load(fh)
    if project:
        extra = os.path.join(project, 'presets', 'meter', 'idioms.json')
        if os.path.exists(extra):
            with open(extra, encoding='utf-8') as fh:
                mine = json.load(fh)
            by_id = {i['id']: i for i in doc['idioms']}
            by_id.update({i['id']: i for i in mine.get('idioms', [])})
            doc['idioms'] = list(by_id.values())
            doc['ladder'] = mine.get('ladder', doc['ladder'])
    return doc


def suggest(brief, project=None, n=3):
    """Candidate bars for a brief: the idioms whose words it uses, then the ladder, never fewer than `n` distinct meters.

    Returns {"candidates": [{meter, grouping, feel, why_listed, source, status}], "pulse_is_subject": bool, "rule": str}.
    4/4 appears only when the brief's idiom says the pulse is the subject; otherwise it is the baseline the others must beat,
    and the sheet records why each lost."""
    doc = idioms(project)
    text = ' ' + re.sub(r'[^a-z0-9/+ ]+', ' ', str(brief).lower()) + ' '
    hits = []
    for idm in doc['idioms']:
        got = [w for w in idm['words'] if f' {w} ' in text or (len(w) > 4 and w in text)]
        if got:
            hits.append((len(got), idm, got))
    hits.sort(key=lambda h: -h[0])
    cands, seen = [], set()

    def add(m, why, src, status):
        key = (m['meter'], m['grouping'])
        if key in seen:
            return
        seen.add(key)
        cands.append(dict(meter=m['meter'], grouping=m['grouping'], feel=m.get('feel') or m.get('does'), why_listed=why,
                          source=src, status=status))
    for _, idm, got in hits:
        for m in idm['meters']:
            add(m, f"the brief says {', '.join(got)} ({idm['id']})", idm['source'], idm['status'])
    pulse = bool(hits) and all(h[1]['pulse_is_subject'] for h in hits)
    for m in doc['ladder']:
        if len({c['meter'] for c in cands}) >= n:
            break
        add(m, 'the ladder: a bar this brief did not rule out', m['source'], m['status'])
    return dict(candidates=cands, pulse_is_subject=pulse, rule=doc['rule'])


def _section_start_beat(score, sec):
    for key in ('start_beat', 'start_bar'):
        if key in sec:
            v = float(sec[key])
            return v * (beats_per_bar(*_ts(score)) if key == 'start_bar' else 1.0)
    for key in ('start_s', 'start', 'at_s'):
        if key in sec:
            return float(sec[key]) * float(score.get('bpm', 90)) / 60.0
    return None


def _ts(score):
    ts = score.get('ts') or [4, 4]
    return int(ts[0]), int(ts[1])


def main(argv=None):
    ap = argparse.ArgumentParser(description='meter plans, bar maps, metric modulation and tuplets')
    ap.add_argument('--score', help='score JSON to validate and map')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--bars', action='store_true', help='print every bar')
    ap.add_argument('--suggest', metavar='BRIEF', help='candidate bars for a brief (and what the sheet must record)')
    ap.add_argument('--project', help='project folder whose presets/meter/idioms.json extends the idiom table')
    a = ap.parse_args(argv)
    if a.suggest:
        r = suggest(a.suggest, a.project)
        if a.json:
            print(json.dumps(r, indent=2))
            return 0
        print(r['rule'])
        for c in r['candidates']:
            print(f"  {c['meter']:>6}  {c['grouping']:<10} {c['feel']}  [{c['status']}; {c['source']}]  <- {c['why_listed']}")
        print('Write the winner as the sheet\'s `meter.plan` (and `meter_plan` if it changes); list two you rejected under '
              '`meter.considered` with `rejected_because`.' + ('' if not r['pulse_is_subject'] else ' This brief makes the pulse the subject: say so in `why`.'))
        return 0
    if not a.score:
        ap.print_help()
        return 0
    score = json.load(open(a.score, encoding='utf-8'))
    r = report(score)
    if a.bars:
        r['bar_list'] = bar_map(score)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{r['bars']} bars in {len(r['plan'])} meter(s)")
        for f in r['flags']:
            print(' -', f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

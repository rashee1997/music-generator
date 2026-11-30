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
"""
import argparse
import json
import sys

DENOMINATORS = (2, 4, 8, 16)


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


def bar_at(score, beat, total_beats=None):
    """The bar containing `beat` (the last bar when the beat is past the end)."""
    bars = bar_map(score, total_beats)
    if not bars:
        return None
    for b in bars:
        if b['start_beat'] <= beat < b['end_beat'] - 1e-9:
            return b
    return bars[-1]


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
    if len(plan) == 1:
        out['flags'].append(f"one meter for the whole piece ({plan[0]['num']}/{plan[0]['den']}): declare `meter_plan` "
                            "when the form changes meter")
    starts = {round(b['start_beat'], 6) for b in bars}
    for sec in (sheet or {}).get('sections') or []:
        at = _section_start_beat(score, sec)
        if at is not None and round(at, 6) not in starts:
            name = sec.get('name') or sec.get('id') or '?'
            out['flags'].append(f'section {name!r} starts at beat {at:g}, which is not a bar line')
    return out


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
    a = ap.parse_args(argv)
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

#!/usr/bin/env python3
"""dedupe_score.py - collapse duplicate attacks on one part before the render.

Revision 1 added doubling layers (horn unison, string cluster, trombone punches, flams)
written as separate phrases. Where a layer lands on a beat and pitch the part already
plays, the score holds two identical attacks: they phase-cancel or spike and the gate
fails note_collision. Musically it is one attack - a section doubling - so the louder
velocity and the longer duration of the pair are kept.

    python scripts/dedupe_score.py <project>/scores/main_score.json [--write]
"""
import json
import sys


def dedupe(score):
    merged = 0
    for tr in score.get('tracks') or []:
        notes = tr.get('notes') or []
        keep = {}
        order = []
        for n in notes:
            key = (round(float(n['t']), 4), int(n['p']))
            old = keep.get(key)
            if old is None:
                keep[key] = dict(n)
                order.append(key)
                continue
            merged += 1
            old['v'] = max(int(old.get('v', 0)), int(n.get('v', 0)))
            old['d'] = max(float(old.get('d', 0.0)), float(n.get('d', 0.0)))
            if not old.get('art') and n.get('art'):
                old['art'] = n['art']
        if merged:
            tr['notes'] = [keep[k] for k in sorted(order, key=lambda k: (k[0], k[1]))]
    return merged


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    write = '--write' in sys.argv
    path = args[0]
    with open(path, encoding='utf-8') as fh:
        score = json.load(fh)
    merged = dedupe(score)
    print(f'{path}: merged {merged} duplicate attack(s)')
    if write and merged:
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(score, fh, indent=1)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

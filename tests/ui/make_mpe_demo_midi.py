#!/usr/bin/env python3
"""make_mpe_demo_midi.py - write a small MPE take for the browser test.

    python tests/ui/make_mpe_demo_midi.py <out.mid>

One part, four sung notes; two of them carry a bend, one a pressure curve and one a timbre curve, so the
import path has all three per-note curves to read. The notes sit a few beats apart, so the take is short.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'scripts'))

import mpe  # noqa: E402

SCORE = {
    'bpm': 84.0,
    'tracks': [{
        'name': 'mpe_lead',
        'role': 'melody',
        'notes': [
            {'t': 0.0, 'd': 1.5, 'p': 69, 'v': 0.75,          # A4: a slow bend up to +50 cents and back
             'mpe': {'bend': [[0.25, 25.0], [0.75, 50.0], [1.25, 0.0]]}},
            {'t': 2.0, 'd': 1.0, 'p': 74, 'v': 0.8,           # D5: pressure only
             'mpe': {'pressure': [[0.2, 0.4], [0.6, 0.9]]}},
            {'t': 4.0, 'd': 1.0, 'p': 72, 'v': 0.7,           # C5: timbre only
             'mpe': {'timbre': [[0.1, 0.2], [0.5, 0.8]]}},
            {'t': 6.0, 'd': 2.0, 'p': 67, 'v': 0.65,          # G4: a bend down to -100 cents
             'mpe': {'bend': [[0.5, -100.0], [1.5, 0.0]]}},
        ],
    }],
}


def main():
    out = sys.argv[1]
    n = mpe.write_mpe(SCORE, out)
    print(f'{out}: {n} track(s), {len(SCORE["tracks"][0]["notes"])} notes')


if __name__ == '__main__':
    main()

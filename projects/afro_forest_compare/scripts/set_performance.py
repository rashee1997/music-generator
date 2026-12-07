"""Flip the project's performance declaration: `on` (three takes + legato) or `off` (one take, no slurred joins).

    python projects/afro_forest_compare/scripts/set_performance.py on|off

Only presets/performance/performance.json changes. The score, the mix, the space and the forest are untouched, so the
difference between the two certified renders is the performance layer alone.
"""
import json
import os
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(PROJECT, 'presets', 'performance', 'performance.json')

ON = {'round_robin': {'roles': ['ostinato', 'counter'], 'takes': 3, 'variation': 0.22},
      'legato': {'roles': ['counter'], 'window_s': 0.12, 'crossfade_ms': 30.0,
                 'articulations': ['legato', 'slur']}}
OFF = {'round_robin': {'roles': ['ostinato', 'counter'], 'takes': 1, 'variation': 0.0},
       'legato': {'roles': ['counter'], 'window_s': 0.12, 'crossfade_ms': 30.0, 'articulations': ['legato', 'slur'], 'enabled': False}}


def main(argv):
    which = (argv[1] if len(argv) > 1 else '').lower()
    if which not in ('on', 'off'):
        print(__doc__)
        return 2
    with open(PATH, encoding='utf-8') as f:
        d = json.load(f)
    d.update(ON if which == 'on' else OFF)
    d['note'] = ('A/B comparison: this file is the only thing flipped between the two renders. ' + d['note'])
    with open(PATH, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print(f'performance features {which.upper()}: takes={d["round_robin"]["takes"]}, '
          f'variation={d["round_robin"]["variation"]}, legato={d["legato"]["articulations"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

# SPDX-License-Identifier: AGPL-3.0-or-later
"""sketch.py - the tune, the bass and the chords on a piano, before the full arrangement is built around them.

A person who cannot read a score can still tell in ten seconds whether a tune is the one they meant. A full render
hides a weak tune under drums, reverb and atmosphere, and takes long enough that the arrangement is finished before
anyone hears it. So once the plan is approved (scripts/plan_gate.py), the figure, harmony and bass parts are written
first, played to the person as a short piano draft, and arranged only after their "yes, that is the tune".

    python scripts/sketch.py <score.json> [--project <dir>] [--bars 1:16] [--render]

Writes <project>/scores/<title>_sketch.json beside the score: every part whose role is in a kept family
(composition.json block `sketch`: figure, harmony, rhythm) and not a dropped role (drums, effects, atmosphere), each
played by the sketch instrument (a built-in GM piano), with no automation, no clips, stereo out. `--bars a:b` keeps
bars a to b (counted from 1) and moves them to the start. `--render` runs `pipeline.py --draft` on it, which never
publishes to out/. Record the person's verdict with `plan_gate.py sketch`.
"""
import argparse
import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KEEP_SCORE = ('bpm', 'ts', 'meter_plan', 'key', 'mode', 'seed', 'humanize', 'space', 'mix_preset', 'piece_type', 'plan', 'mics', 'mics_reason', 'sections_omitted')


def config():
    import engine_data
    return engine_data.block('composition', 'sketch')


def window(score, bars):
    """(start_beat, end_beat) of bars 'a:b' counted from 1, or None for the whole piece."""
    if not bars:
        return None
    import meter
    a, _, b = str(bars).partition(':')
    a, b = int(a), int(b or a)
    if a < 1 or b < a:
        raise ValueError('--bars a:b with 1 <= a <= b')
    bmap = meter.bar_map(score)
    if not bmap or a > len(bmap):
        raise ValueError(f'the score has {len(bmap)} bars')
    return bmap[a - 1]['start_beat'], bmap[min(b, len(bmap)) - 1]['end_beat']


def sketch(score, bars=None, cfg=None):
    """(sketch score, [(track, why left out)])"""
    import roles
    cfg = cfg or config()
    keep_f, drop_r, inst = set(cfg.get('keep_families', [])), set(cfg.get('drop_roles', [])), cfg.get('instrument', 'piano')
    win = window(score, bars)
    out = {k: copy.deepcopy(score[k]) for k in KEEP_SCORE if k in score}
    out['title'] = f'{score.get("title", "untitled")} (sketch)'
    out['output_targets'] = ['stereo']
    out['tracks'] = []
    left = []
    if win and score.get('meter_plan'):
        out['meter_plan'] = [dict(m, at_beat=max(0.0, m['at_beat'] - win[0])) for m in score['meter_plan'] if m['at_beat'] < win[1]]
    if win:
        out.pop('plan', None)                                   # the sections no longer line up with the window
    for tr in score.get('tracks') or []:
        role = roles.canonical(tr.get('role') or '', default='chord')
        name = tr.get('name') or tr.get('instrument') or role
        if roles.is_sound_effect(tr) or role in drop_r or roles.family(role) not in keep_f:
            left.append((name, f'{role}: waits for the full arrangement'))
            continue
        notes = [n for n in tr.get('notes') or [] if isinstance(n, dict) and isinstance(n.get('p'), (int, float))]
        if win:
            notes = [dict(n, t=round(n['t'] - win[0], 6)) for n in notes if win[0] - 1e-9 <= n['t'] < win[1] - 1e-9]
        if not notes:
            left.append((name, 'no written notes here (a pattern or clip is not sketched)'))
            continue
        notes = [{k: v for k, v in n.items() if k in ('t', 'd', 'p', 'v')} for n in notes]
        out['tracks'].append(dict(name=name, instrument=inst, role=role, notes=notes))
    return out, left


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('score')
    ap.add_argument('--project', default=None, help='the project folder (default: the folder above the score)')
    ap.add_argument('--bars', default=None, help='a:b, counted from 1')
    ap.add_argument('--render', action='store_true', help='render it with pipeline.py --draft (nothing is published)')
    a = ap.parse_args(argv)
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    project = a.project or os.path.dirname(os.path.dirname(os.path.abspath(a.score)))
    sk, left = sketch(score, a.bars)
    if not sk['tracks']:
        print('nothing to sketch: no tune, chord or bass part has written notes', file=sys.stderr)
        return 1
    base = os.path.splitext(os.path.basename(a.score))[0]
    base = base[:-len('_score')] if base.endswith('_score') else base
    path = os.path.join(project, 'scores', f'{base}_sketch.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(sk, fh, indent=2)
    print(f'wrote {path}: {", ".join(t["name"] for t in sk["tracks"])} on {config().get("instrument", "piano")}')
    for name, why in left:
        print(f'  left out {name}: {why}')
    if a.render:
        wav = os.path.join(project, 'out', f'{base}_sketch.wav')
        cmd = [sys.executable, os.path.join(HERE, 'pipeline.py'), path, '--project', project, '--draft', '--out', wav]
        print(' '.join(cmd))
        return subprocess.call(cmd)
    print('Play it to the person and ask: "Is this the tune?" Then: plan_gate.py sketch <project> --verdict go|change --words "..."')
    return 0


if __name__ == '__main__':
    sys.exit(main())

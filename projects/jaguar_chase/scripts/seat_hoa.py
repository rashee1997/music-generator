"""Seat the parts in the ambisonic field so no two that mask each other sit close.

Reads the real collision table from the rendered stems (quality_gate.z_pairs), colours that graph with azimuth
slots 30 deg apart, then writes the result back into the instrument presets and the direction sheet so the gate
finds the sheet and the presets agreeing.
"""
import json
import os
import sys

SKILL = 'D:/Vasima/.agents/skills/music-generator/scripts'
PROJ = 'D:/Vasima/test-sfx/amazon-jaguar-sf2'
sys.path.insert(0, SKILL)

import numpy as np
import soundfile as sf
import presets
import quality_gate as qg
import mix_engine.theatrical as th

presets.add_project(PROJ)
score = json.load(open(f'{PROJ}/scores/chase_score.json', encoding='utf-8'))
th.use_mix(score['mix_preset'])
stems = {}
for f in os.listdir(f'{PROJ}/stems'):
    if f.endswith('.wav'):
        x, sr = sf.read(f'{PROJ}/stems/{f}', dtype='float32', always_2d=True)
        stems[f[:-4]] = x

table = qg.z_pairs(score, stems, 44100)
ov_min = table['params']['overlap_min']
graph = {n: set() for n in table['parts']}
for q in table['pairs']:
    if q['overlap'] >= ov_min:
        graph[q['a']].add(q['b'])
        graph[q['b']].add(q['a'])

# azimuth slots, ordered around the ring; a part keeps its own slot family when it can
SLOTS = [0, 30, 60, 90, 120, 150, 180, -150, -120, -90, -60, -30]
orig = {n: float(table['parts'][n]['az']) for n in graph}
order = sorted(graph, key=lambda n: -len(graph[n]))
color = {}


def sep(a, b):
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


for n in order:
    used = {color[m] for m in graph[n] if m in color}
    free = [c for c in SLOTS if all(sep(c, u) >= 30 for u in used)]
    if not free:                     # graph is 12-colourable in practice; fall back to the farthest slot
        free = [max(SLOTS, key=lambda c: min([sep(c, u) for u in used] or [0]))]
    best = min(free, key=lambda c: abs(((c - orig[n] + 180) % 360) - 180))
    color[n] = best

# heights: pads and fx keep real elevation; everything else stays at 0 and is separated by azimuth
for n in graph:
    print(f'{n:22s} {orig[n]:6.0f} -> {color[n]:5.0f}   neighbours {len(graph[n])}')

for n, az in color.items():
    p = f'{PROJ}/presets/instruments/{n}.json'
    if not os.path.isfile(p):
        continue
    o = json.load(open(p, encoding='utf-8'))
    o.setdefault('spatial', {})['azimuth'] = float(az)
    json.dump(o, open(p, 'w', encoding='utf-8'), indent=2)

d = json.load(open(f'{PROJ}/direction/direction_chase.json', encoding='utf-8'))
st = d.setdefault('spatial_staging', {})
for n, az in color.items():
    st.setdefault(n, {}).setdefault('distance', 4.5)
    st[n]['azimuth'] = float(az)
json.dump(d, open(f'{PROJ}/direction/direction_chase.json', 'w', encoding='utf-8'), indent=2)

# re-measure with the new placement
presets.add_project(PROJ)
table2 = qg.z_pairs(score, stems, 44100)
fights = qg.z_fights(table2)
print('fights after seating:', len(fights))
for q in fights[:6]:
    print(' ', q['a'], q['b'], round(q['overlap'], 2), round(q['sep']))

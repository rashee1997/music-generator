import json, copy

p = 'projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json'
env = json.load(open(p, encoding='utf-8'))

# 1) quiet steady distant chorus under-bed (fills the 29.5 s dip and the end tail)
chorus = next(l for l in env['layers'] if l['name'] == 'dawn_chorus')
under = copy.deepcopy(chorus)
under['name'] = 'dawn_chorus_under'
under['gain_db'] = -30.0
under['event_rate'] = 3.8
under['spatial']['distance'] = 24.0
under['spatial']['azimuth'] = 55.0
under['gain_curve'] = [[0, -6], [16, -3], [34, 0], [52, 0], [60, -2]]
env['layers'].insert(env['layers'].index(chorus) + 1, under)

# 2) wind window 28-32: soften the cliff (-4 -> -13 over 4 s)
air = next(l for l in env['layers'] if l['name'] == 'canopy_air')
for pt in air['gain_curve']:
    if pt[0] == 32:
        pt[1] = -8.0
    if pt[0] == 39:
        pt[1] = -10.0

# 3) songbirds: more even phrases (bouts 9 -> 13/min)
sb = next(l for l in env['layers'] if l['name'] == 'songbirds')
sb['bouts_per_min'] = 13.0

json.dump(env, open(p, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print('inserted dawn_chorus_under; canopy 32s->-8, 39s->-10; songbirds bouts 13')

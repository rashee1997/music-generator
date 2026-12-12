import json

P = 'projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json'
with open(P, encoding='utf-8') as f:
    cfg = json.load(f)

for lyr in cfg['layers']:
    if lyr['name'] == 'leaf_gusts':
        lyr['gain_curve'] = [[0, -30], [13, -30], [17, -11], [23, -11], [27, -30],
                             [36, -30], [41, -20], [45, -15], [51, -13], [55, -30], [60, -30]]
        print('leaf_gusts updated')
    if lyr['name'] == 'dawn_chorus_under':
        lyr['gain_db'] = -26.0
        print('dawn_chorus_under gain_db -> -26.0')

with open(P, 'w', encoding='utf-8') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
print('written')

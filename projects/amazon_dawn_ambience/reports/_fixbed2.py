import json

P = 'projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json'
with open(P, encoding='utf-8') as f:
    cfg = json.load(f)

for lyr in cfg['layers']:
    if lyr['name'] == 'river_main':
        lyr['gain_db'] = -17.5
        print('river_main gain_db -> -17.5')
    if lyr['name'] == 'dawn_chorus_under':
        lyr['gain_db'] = -22.0
        print('dawn_chorus_under gain_db -> -22.0')
    if lyr['name'] == 'leaf_gusts':
        lyr['gain_curve'] = [[0, -30], [13, -30], [17, -11], [23, -11], [27, -30],
                             [36, -30], [41, -22], [45, -17], [51, -16], [55, -30], [60, -30]]
        print('leaf_gusts softened')

with open(P, 'w', encoding='utf-8') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
print('written')

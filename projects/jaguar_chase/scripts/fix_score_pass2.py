import json
P = 'scores/chase_score.json'
s = json.load(open(P, encoding='utf-8'))
tr = {t['name']: t for t in s['tracks']}

# 1. basses_stac: its first pulse sits 0.3 s before the build starts; set it on the build downbeat,
#    and let the build pulse carry (a little longer, firmer) so it does not read as a dropped part.
for n in tr['jag_basses_stac']['notes']:
    if n['t'] == 24.0:
        n['t'] = 25.0
    if 24 < n['t'] < 48:
        n['d'] = 0.45
        n['v'] = min(120, round(n['v'] * 1.45))

# 2. violins_harm: the outro shimmer was inaudible; bring it up and let it ring.
h = tr['jag_violins_harm']['notes']
for n in h:
    if n['t'] == 164.0:
        n['v'] = 92
        n['d'] = 6.0

# 3. trombones_marc: the last marcato stopped dead on the bar line; give it a short release.
tm = tr['jag_trombones_marc']['notes']
last = max(tm, key=lambda x: x['t'])
last['d'] = 2.4
last['v'] = 70

# 4. synth_cluster: the pad ended at full level; end it with a decay instead.
sc = tr['jag_synth_cluster']['notes']
l = max(sc, key=lambda x: x['t'])
l['d'] = 5.0
l['v'] = 55
sc.append({'t': 157.0, 'd': 3.0, 'p': 76, 'v': 38})

# 5. Common-tone voice leading across the climax into the close (spiral_tension_arc bar 38):
#    hold the D/A frame in the high strings and horns through the climax's last two bars.
tr['jag_violins_trem']['notes'] += [
    {'t': 144.0, 'd': 8.0, 'p': 81, 'v': 92},
    {'t': 144.0, 'd': 8.0, 'p': 86, 'v': 80},
]
tr['jag_celli_sus']['notes'].append({'t': 144.0, 'd': 8.0, 'p': 62, 'v': 85})
tr['jag_horns_sus']['notes'].append({'t': 144.0, 'd': 8.0, 'p': 69, 'v': 80})

json.dump(s, open(P, 'w', encoding='utf-8'), indent=2)
print('score fixes applied')

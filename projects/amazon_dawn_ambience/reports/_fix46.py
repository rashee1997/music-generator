import json

p = 'projects/amazon_dawn_ambience/presets/environments/amazon_dawn.json'
env = json.load(open(p, encoding='utf-8'))

for lyr in env['layers']:
    if lyr['name'] == 'dawn_chorus':
        lyr['event_rate'] = 3.4                 # was 2.2: events every ~0.45 s -> ~0.29 s, no empty 0.5 s windows
    if lyr['name'] == 'cicadas':
        lyr['gain_db'] = -29.0                  # was -31: steady floor carrier under the bird events
    if lyr['name'] == 'river_main':
        lyr['gain_db'] = -19.0                  # was -20: tiny lift, same steady carrier role
    if lyr['name'] == 'drips':
        lyr.setdefault('gain_curve', [[0, 0], [24, -5], [40, -4], [60, -9]])  # softened tails (were full on/off)
        lyr['gain_curve'] = [[0, 0], [22, -2], [40, -1], [52, -3], [60, -6]]

json.dump(env, open(p, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print('dawn_chorus event_rate 3.4; cicadas -29; river_main -19; drips curve softened')

s = 'projects/amazon_dawn_ambience/STATUS.md'
t = open(s, encoding='utf-8').read()
t += ("\nMIX NOTES 2026-12-12 (user): birds seated deeper (dark FDN space on songbirds/dawn_chorus/tinamou/oropendola/frogs), "
      "0:28-0:56 crowd lifted (amazon_dawn_pad_thin @pad in mix fx table + @environment silk tilt), noise silk "
      "(master highshelf 11500 Hz / -4.5 dB, river/stream hf_damp up). FROG FIX: shipped frog_trill (Hyla versicolor 1080 Hz trill) "
      "replaced by project physalaemus_whine (Kaefer et al. 2011, 818->840->443 Hz + chucks). ambient_bed 46 s hole: "
      "dawn_chorus event_rate 2.2->3.4, cicadas/river carriers lifted; clicks: window-end rabbit hole in chorus modulation.\n")
open(s, 'w', encoding='utf-8').write(t)
print('STATUS.md appended')

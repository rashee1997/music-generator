import json

def rd(p): return json.load(open(p, encoding='utf-8'))
def wr(p, o): json.dump(o, open(p, 'w', encoding='utf-8'), indent=2)

# 1. Track-level `dynamics` must be a mixer dict; these were beat/level lists that crashed stage 5.
#    The score's own dynamics curve already carries the arc, and the notes now decay themselves.
s = rd('scores/chase_score.json')
for t in s['tracks']:
    if isinstance(t.get('dynamics'), list):
        t.pop('dynamics')

wr('scores/chase_score.json', s)

# 2. The mix: one ambisonic field for the whole piece (real 3-D), not per-stem faked elevation.
m = rd('presets/mix/black_jaguar_mix.json')
imm = m['immersive']
imm['engine'] = 'hoa_bus'
imm['order'] = 5
imm['decoder'] = 'allrad'
imm['stereo_decode'] = 'binaural'
imm['anchor_max_span_deg'] = 6.0
imm['max_deg_per_sec'] = {'anchor': 10.0, 'mover': 120.0}
imm['height_by_role'] = {'melody': 8, 'pad': 28, 'environment': 38, 'chord': 5,
                         'counter': 0, 'bass': 0, 'drum': 0, 'fx': 22}
wr('presets/mix/black_jaguar_mix.json', m)

# 3. Real height on the three custom instruments, and two of them actually move through the field.
cluster = rd('presets/instruments/jag_synth_cluster.json')
cluster['spatial'].update(
    elevation=35.0,
    trajectory={'mode': 'keyframes', 'keyframes': [
        {'section': 'stare', 'bar': 1, 'azimuth': 0.0, 'elevation': 16.0, 'distance': 6.0},
        {'section': 'chase', 'bar': 1, 'azimuth': -8.0, 'elevation': 32.0, 'distance': 5.6},
        {'section': 'climax', 'bar': 1, 'azimuth': 6.0, 'elevation': 46.0, 'distance': 5.0},
        {'section': 'close', 'bar': 1, 'azimuth': 0.0, 'elevation': 30.0, 'distance': 5.6},
    ]})
wr('presets/instruments/jag_synth_cluster.json', cluster)

breath = rd('presets/instruments/jag_synth_breath.json')
breath['spatial'].update(
    elevation=20.0,
    trajectory={'mode': 'keyframes', 'keyframes': [
        {'section': 'chase', 'bar': 1, 'azimuth': 70.0, 'elevation': 24.0, 'distance': 7.0},
        {'section': 'climax', 'bar': 1, 'azimuth': 10.0, 'elevation': 48.0, 'distance': 5.5},
        {'section': 'close', 'bar': 1, 'azimuth': -35.0, 'elevation': 18.0, 'distance': 6.8},
        {'section': 'outro', 'bar': 1, 'azimuth': -60.0, 'elevation': 8.0, 'distance': 7.5},
    ]})
wr('presets/instruments/jag_synth_breath.json', breath)

drone = rd('presets/instruments/jag_synth_drone.json')
drone['spatial'].update(elevation=25.0)
wr('presets/instruments/jag_synth_drone.json', drone)

print('mix -> hoa_bus order 5; synth heights + trajectories written; track dynamics lists removed')

import json, copy

BASE = 'projects/amazon_dawn_ambience'
ENV_P = f'{BASE}/presets/environments/amazon_dawn.json'
MIX_P = f'{BASE}/presets/mix/amazon_dawn_ambience_mix.json'
ROOM_P = f'{BASE}/presets/spaces/amazon_dawn_ambience_room.json'
SCORE_P = f'{BASE}/scores/main_score.json'

def load(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)

def save(obj, p):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write('\n')

# ---------- 1. ENV preset: polish 1 (2 s wind fade-in) + ambient_bed lever ----------
env = load(ENV_P)
layers = {l['name']: l for l in env['layers']}

ca = layers['canopy_air']
ca['gain_curve'] = [[0, -16], [2, -8]] + [pt for pt in ca['gain_curve'] if pt[0] > 2]
print('canopy_air now:', ca['gain_curve'][:3], '...')

# ambient_bed: 43.5 s window - soften the bird layers' late gain_curve cliff
dc = layers['dawn_chorus']
if 'gain_curve' not in dc:
    dc['gain_curve'] = [[0, -4], [16, -3], [30, -1], [43, 0], [52, -2], [60, -6]]
else:
    dc['gain_curve'] = [[0, -4], [16, -3], [30, -1], [43, 0], [52, -2], [60, -6]]
print('dawn_chorus gain_curve:', dc['gain_curve'])

sb = layers['songbirds']
print('songbirds gain_curve (kept):', sb['gain_curve'])

save(env, ENV_P)

# ---------- 2. MIX preset: polish 2 (low-mid reverb cloud) via theatrical low_mid ----------
mix = load(MIX_P)
lm = mix.setdefault('theatrical', {}).setdefault('low_mid', {})
lm.update({'low_hz': 200, 'high_hz': 350, 'max_dip_db': 2.0, 'range_db': 8.0,
           'attack_ms': 60, 'release_ms': 300})
print('theatrical.low_mid now:', lm)
save(mix, MIX_P)

# ---------- 3. ROOM preset: expose the return low shelf ----------
room = load(ROOM_P)
room.setdefault('room', {})['reverb_low_db'] = -6.0
save(room, ROOM_P)
print('room.room now:', room['room'])

# ---------- 4. SCORE: pad lead-in 0.5 s (voices start at 1.5 s) ----------
score = load(SCORE_P)
for tr in score['tracks']:
    if tr.get('role') == 'pad':
        for n in tr['notes']:
            if n.get('t') == 2.0:
                n['t'] = 1.5
        print('pad track notes after lead-in:', [(n['t'], n['d'], n['p'], n['v']) for n in tr['notes']])
save(score, SCORE_P)
print('done')

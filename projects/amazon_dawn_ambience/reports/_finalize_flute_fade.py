import json, copy
# Soften attack: (0.7,-14) -> first 0.1s block was -65dBFS (very quiet first 0.5s window showed -65 because window includes -60dB start).
# Fine levels at 0.5s offsets:
ENV={"gain_db":[{"kind":"curve","points":[[0.0,-60.0],[0.6,-18.0],[1.2,-4.0],[1.8,0.0],[5.6,0.0],[6.9,-60.0]]}]}
P='projects/amazon_dawn_ambience/presets/instruments/dawn_flute.json'
with open(P,encoding='utf-8') as f: d=json.load(f)
for v in d.get('voices') or []:
    v['control']=copy.deepcopy(ENV)
with open(P,'w',encoding='utf-8') as f: json.dump(d,f,indent=2,ensure_ascii=False)
print('flute env softened')
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
print('master:', s.get('master'))
print('flute notes:', [(n['t'],n['d'],n['p'],n['v']) for n in [t for t in s['tracks'] if t['name']=='dawn_flute_trk'][0]['notes']])
print('strings notes:', [(n['t'],n['d'],n['p'],n['v']) for n in [t for t in s['tracks'] if t['name']=='dawn_strings_trk'][0]['notes']])

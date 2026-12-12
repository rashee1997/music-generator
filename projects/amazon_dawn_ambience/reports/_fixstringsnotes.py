import json
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
for t in s['tracks']:
    if t['name']=='dawn_strings_trk':
        # continuous bowed line: each note overlaps the next by 1s (legato handover), last ends 58.5
        t['notes']=[
          {"t":17.0,"d":11.0,"p":74,"v":32},  # 17-28
          {"t":27.0,"d":11.0,"p":81,"v":36},  # 27-38 overlap 1s
          {"t":37.0,"d":11.0,"p":76,"v":38},  # 37-48
          {"t":47.0,"d":11.5,"p":69,"v":34},  # 47-58.5
        ]
        print([(n['t'],n['d'],n['p']) for n in t['notes']])
    if t['name']=='dawn_flute_trk':
        print('flute unchanged', [(n['t'],n['d']) for n in t['notes']])
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('written')

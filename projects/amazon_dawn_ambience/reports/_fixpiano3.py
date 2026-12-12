import json
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
new_notes=[
 {"t":6.0,"d":3.4,"p":45,"v":34},
 {"t":18.0,"d":2.9,"p":50,"v":36},
 {"t":29.0,"d":2.9,"p":54,"v":38},
 {"t":41.0,"d":2.9,"p":57,"v":36},
 {"t":52.0,"d":1.9,"p":50,"v":34},
]
for t in s['tracks']:
    if t['name']=='woody_piano':
        t['notes']=new_notes
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('updated', [(n['t'],n['d'],n['p'],n['v']) for n in new_notes])
print('ends:', [n['t']+n['d'] for n in new_notes])

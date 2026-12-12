import json
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
for t in s['tracks']:
    if t['name']=='dawn_flute_trk':
        t['performance']={"legato":{"window_s":0.3,"articulations":["legato","slur"]}}
        print('flute performance now legal 0.3')
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('written')

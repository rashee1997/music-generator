import json
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
print('master before:', s.get('master'))
m=s.setdefault('master',{})
m['fade_out']=8.0
s['character']=(s.get('character','')+' Ending fix (user: abrupt ending, no fade): master.fade_out=8.0s on score master block - engine applies raised fade over last 8s of delivered file (bus.py fades()). Flute envelope v3 + last note retimed 52+7s so no 30ms gate chop.')
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('master after:', s['master'])

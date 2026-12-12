import json
P='projects/amazon_dawn_ambience/presets/instruments/dawn_strings.json'
with open(P,encoding='utf-8') as f: d=json.load(f)
print('before registers:', [(r.get('from'),r.get('to')) for r in d.get('registers') or []])
d['registers']=[r for r in d.get('registers') or [] if not (r.get('from',0)>=85)]
print('after registers:', [(r.get('from'),r.get('to')) for r in d['registers']])
print('range:', d.get('range'))
with open(P,'w',encoding='utf-8') as f: json.dump(d,f,indent=2,ensure_ascii=False)
print('written')

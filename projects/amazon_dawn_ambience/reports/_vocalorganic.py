import json
# Check valid keys quickly from schema file
try:
    sch=json.load(open('references/data/vocal-engine-data/vocal.schema.json',encoding='utf-8'))
    print(json.dumps(sch,indent=1)[:3000])
except Exception as e:
    print('schema read err',e)
V='projects/amazon_dawn_ambience/presets/vocals/ethereal_choir.json'
with open(V,encoding='utf-8') as f: v=json.load(f)
for lay in v.get('ensemble',{}).get('layers') or []:
    ov=lay.setdefault('overrides',{})
    vib=ov.setdefault('vibrato',{})
    if lay['name']=='air_high': vib['rate_hz']=4.4
    elif lay['name']=='women': vib['rate_hz']=5.1
    elif lay['name']=='men_low': vib['rate_hz']=4.7
    print(lay['name'], vib)
with open(V,'w',encoding='utf-8') as f: json.dump(v,f,indent=2,ensure_ascii=False)
print('written rate_hz variation')

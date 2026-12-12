import json, copy

# --- 1. Flute stem.edge fix: last note 52+7=59, audible ends 58.625 (375ms trailing). Shorten written dur to 6.6 (ends 58.6) ---
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
for t in s['tracks']:
    if t['name']=='dawn_flute_trk':
        t['notes'][-1]={"t":52.0,"d":6.6,"p":62,"v":32}
        print('flute last note ->', t['notes'][-1])
# --- 2. Vocals louder in MIX (not just preset): raise pad ref -27 -> -24.5 (2.5dB) so adaptive staging lifts it relative to bed ---
M='projects/amazon_dawn_ambience/presets/mix/amazon_dawn_ambience_mix.json'
with open(M,encoding='utf-8') as f: m=json.load(f)
gs=m.setdefault('gain_staging',{})
rbr=gs.setdefault('ref_by_role',{})
print('pad ref before:', rbr.get('pad'))
rbr['pad']=-24.5
rbr['vocal']=-19.0
m['character']=m.get('character','')+' v02.2 vocals (user: a little louder + more organic): gain_staging ref_by_role pad -27->-24.5, vocal -21->-19 (shipped defaults in mix_defaults.json; adaptive staging lifts choir ~2.5dB vs bed).'
with open(M,'w',encoding='utf-8') as f: json.dump(m,f,indent=2,ensure_ascii=False)
print('mix updated pad=-24.5 vocal=-19.0')
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('score written')

# --- 3. Ethereal choir preset: louder + organic ---
V='projects/amazon_dawn_ambience/presets/vocals/ethereal_choir.json'
with open(V,encoding='utf-8') as f: v=json.load(f)
print('vocal gain_db before:', v.get('gain_db'))
v['gain_db']=-8.5  # was -11, +2.5dB (mix staging does most; preset trim keeps headroom)
v['character']=v.get('character','')+' v02.2 organic+loud (user): gain -11->-8.5dB, breathiness up, vibrato depth/delay varied per layer, cohesion lowered for human spread, ensemble voices 10->12.'
ens=v.setdefault('ensemble',{})
ens['cohesion']=0.32
ens['voices']=12
for lay in ens.get('layers') or []:
    ov=lay.setdefault('overrides',{})
    src=ov.setdefault('source',{})
    vib=ov.setdefault('vibrato',{})
    if lay['name']=='air_high':
        src['breathiness']=0.58; vib['depth_cents']=9.0; vib['delay_s']=1.4
        # organic: slower rate if present else depth variation only (keys must be valid - check schema below via validate)
    elif lay['name']=='women':
        src['breathiness']=0.28; vib['depth_cents']=16.0; vib['delay_s']=0.9
        lay['level_db']=0.0
    elif lay['name']=='men_low':
        src['breathiness']=0.32; vib['depth_cents']=12.0; vib['delay_s']=1.1
with open(V,'w',encoding='utf-8') as f: json.dump(v,f,indent=2,ensure_ascii=False)
print('vocal preset updated gain -8.5, cohesion 0.32, voices 12')

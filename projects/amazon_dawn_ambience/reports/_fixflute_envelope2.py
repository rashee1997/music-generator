import json, copy
S='projects/amazon_dawn_ambience/scores/main_score_v02.json'
with open(S,encoding='utf-8') as f: s=json.load(f)
# Envelope v3: attack 0->1.2s to 0dB; hold to 6.8s; release 6.8->8.8s to -60. For 5s note gate cuts at -? at 5s env=0dB -> still chop!
# The 5s last note is the problem. Solution: shorten last note written dur? No - envelope is fixed seconds.
# Alternative: make score notes all >=7s by extending last note? Last note t54 d5 ends 59 (piece ends 60.69). Extend d to 6.5 ends 60.5 - stem edge risk (audible span vs notes still ok, trailing silence negative is fine).
# Better: envelope release 4.2->6.2 for 5s note, but 9s note fades 4.2-6.2 then silent 6.2-9 (dead tail inside note -> stem.dead risk? section medians use first 0.5s only; dropout row: hole inside sounding note 2.8s > max 1000ms -> FAIL risk!)
# Compromise: release 5.8->7.8s (-60). 5s note: at gate env ~0dB still chop 30ms. Hmm gate chop at full level = click/drop.
# Real fix: extend ALL flute notes so they END at >=8s after start. Change durs: 7->8, 8->9, 9->10, 8->9, 7->8, 5->7 (last t54+7=61 > piece 60.69, stem trimmed? audible end then past timeline... stem.edge trailing silence negative ok? earlier piano trailing was issue when note ended past stem. Flute stem span ends 59.17 for note ending 59.)
# Cleanest musical fix: keep notes, accept envelope release 5.8-7.8 for long notes, and for short last note set its OWN shorter envelope? Preset is shared.
# Per-note env not supported. Instead: move last note earlier: t52 d7 (52-59) same span length 7s. And first notes fine >=7s. Min dur becomes 7s.
# Envelope: attack 0-1.4s, hold to 5.6s, release 5.6-6.9s to -60 (done before 7s gate, 100ms margin).
ENV={"gain_db":[{"kind":"curve","points":[[0.0,-60.0],[0.7,-14.0],[1.4,0.0],[5.6,0.0],[6.9,-60.0]]}]}
P='projects/amazon_dawn_ambience/presets/instruments/dawn_flute.json'
with open(P,encoding='utf-8') as f: d=json.load(f)
for v in d.get('voices') or []:
    v['control']=copy.deepcopy(ENV)
with open(P,'w',encoding='utf-8') as f: json.dump(d,f,indent=2,ensure_ascii=False)
print('preset env v3 written')
for t in s['tracks']:
    if t['name']=='dawn_flute_trk':
        print('before',[(n['t'],n['d'],n['p']) for n in t['notes']])
        # last note 54+5 -> 52+7 (ends 59, starts 2s after previous ends 53? prev: 46+7=53, overlap 52-53 = legato join, good airy handover)
        t['notes'][-1]={"t":52.0,"d":7.0,"p":62,"v":32}
        # add track performance legato window 2s so overlapping/adjacent joins skip re-attack ramp (model path)
        t['performance']={"legato":{"window_s":2.0,"articulations":["legato","slur"]}}
        print('after',[(n['t'],n['d'],n['p']) for n in t['notes']])
with open(S,'w',encoding='utf-8') as f: json.dump(s,f,indent=2,ensure_ascii=False)
print('score written')

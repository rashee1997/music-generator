import sys; sys.path.insert(0,'scripts')
import presets, os
print('SKILL_PRESETS', presets.SKILL_PRESETS)
print('PROJECT_ROOTS', presets.PROJECT_ROOTS)
hit = presets.find_instrument('dawn_flute')
print('hit _source', hit.get('_source') if hit else None)
if hit:
    for v in hit.get('voices') or []:
        print(v.get('name'), list(v.keys()))
allp = presets.load('instruments')
print('dawn_flute in load:', 'dawn_flute' in allp)
if 'dawn_flute' in allp:
    print('load _source', allp['dawn_flute'].get('_source'))
    for v in allp['dawn_flute'].get('voices') or []:
        print(' loaded voice', v.get('name'), 'control' in v, v.get('control'))
# check any other file merging into dawn_flute (name key match)
import json
for root in [presets.SKILL_PRESETS]+list(presets.PROJECT_ROOTS):
    d=os.path.join(root,'instruments')
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if fn.endswith('.json'):
                try:
                    data=json.load(open(os.path.join(d,fn),encoding='utf-8'))
                    if data.get('name')=='dawn_flute':
                        print('NAME MATCH dawn_flute:', os.path.join(d,fn))
                except Exception as e: print('err',fn,e)

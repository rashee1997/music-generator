import json

# Envelope in dB over the rendered buffer (dur+0.06). -inf floor: use -60dB (inaudible edge, no click).
# Buffer length varies per note (7-9s): curve points are ABSOLUTE seconds, np.interp holds last value=-60 after 2.2s post-end if buffer longer.
# Attack: 0s=-60, 0.8s=-14, 1.8s=0  (slow airy swell, ~1.8s to full)
# Sustain until note end: we don't know dur in preset. Use points that work for 5-9s notes:
#   hold 0dB from 1.8s to 6.5s, then release: 7.5s=-14, 8.5s=-60. For a 9s note, release starts 6.5s (early fade) - acceptable swell shape.
# Better: make release long and gentle starting 7s: points below cover 5/7/8/9s notes reasonably; shortest (5s, last note) release begins after gate? Gate cuts at dur regardless.
# NOTE: _gate multiplies last 30ms to zero AFTER control. So release must END before dur for gate to be inaudible.
# For 5s note: release 4.0->4.9s. For 9s note: that would fade mid-note. Compromise: two-stage: gentle dip -6dB at 5s, full release 7.5-8.5.
# Shortest note is 5s (t54 d5). Next 7s. So design for 5s: attack to 1.5s, hold, release 3.8-4.9s. Longer notes fade earlier than written but still musical (phrase breathes out).
# Actually flute notes: d = 7,8,9,8,7,5. A release starting 3.8s on a 9s note = long fade = very smooth, still sounding (just quieter tail). Acceptable and organic.
ENV = {"gain_db": [{"kind":"curve","points":[[0.0,-60.0],[0.9,-16.0],[1.8,0.0],[3.6,0.0],[4.6,-18.0],[5.4,-60.0]]}]}

for path in ['projects/amazon_dawn_ambience/presets/instruments/dawn_flute.json']:
    with open(path,encoding='utf-8') as f: d=json.load(f)
    for v in d.get('voices') or []:
        v['control'] = ENV
        # also slow the exciter attacks a touch (jet 0.025->0.35s, breath 0.015->0.25s) so onsets are airy not tongued
        ex = v.get('excite') or {}
        if v.get('name')=='jet' and 'attack' in ex: ex['attack']=0.35
        if v.get('name')=='breath' and 'attack' in ex: ex['attack']=0.25
    d['character'] = (d.get('character','') +
      " v02.1 envelope fix (user: abrupt cut-offs do not match ambience): per-voice control curve swells in over ~1.8s and releases over ~1.8s INSIDE the note buffer, so the engine's fixed 30ms sustain gate (instrument_engine/render.py _gate) cuts only near-silence. Exciter attacks slowed (jet 0.35s, breath 0.25s).")
    with open(path,'w',encoding='utf-8') as f: json.dump(d,f,indent=2,ensure_ascii=False)
    print('updated',path)
    print(json.dumps(d['voices'][0].get('control'),indent=1))

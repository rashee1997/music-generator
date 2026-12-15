"""Scratch: where are the dropout holes in dawn_lead stem, against the notes?"""
import sys, json
sys.path.insert(0, 'scripts')
import stem_gate, gate_checks as gc, gate_audio
import numpy as np

score = json.load(open('projects/kurinji_dawn/scores/kurinji_dawn_score.json', encoding='utf-8'))
track = [t for t in score['tracks'] if t['name'] == 'dawn_lead'][0]
clk = stem_gate._clock(score)
iv = stem_gate._note_intervals(track, clk)
sig = gate_audio.load('projects/kurinji_dawn/stems/dawn_lead.wav')
res = gc.check_dropout(sig, sounding=iv, **{})
print(res.get('detail'))
holes = res.get('holes') or []
print('holes:', len(holes))
for h in holes[:60]:
    mid = h['start_s'] + h['length_ms']/2000.0
    inside = [j for j,(a,b) in enumerate(iv) if a-0.03 <= mid <= b+0.03]
    print(round(h['start_s'],3), h['length_ms'], 'mid', round(mid,3), 'notes', inside,
          [(round(iv[j][0],2), round(iv[j][1],2)) for j in inside])

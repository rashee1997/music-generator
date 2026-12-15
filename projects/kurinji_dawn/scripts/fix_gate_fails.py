"""Fix the 4 FAILs from the render on 2026-12-15 (hum contour, spiral, edge, focus).
Rerunnable; edits score + direction sheet + soft flute preset curve in place."""
import json, collections, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
SCORE = ROOT/'scores/kurinji_dawn_score.json'
SHEET = ROOT/'direction/direction_sheet.json'
FLUTE = ROOT/'presets/instruments/kurinji_soft_flute.json'

# --- 1. Lead: one sustained arch, steps + one 4th leap, ends on tonic D ---
# starts (s, tight clock 1 beat = 1 s), dur, pitch, vel. durs sum inside 12 s curve span.
# Lead written durations fit the 12 s control curve: release ends at 11 s,
# so a 13 s note is near-silent for its last ~2 s (stem.dropout holes).
LEAD_DUR = 11.0
LEAD = [
    (6.0,   LEAD_DUR, 62, 40),  # D4
    (24.0,  LEAD_DUR, 64, 41),  # E4
    (42.0,  LEAD_DUR, 66, 42),  # F#4
    (60.0,  LEAD_DUR, 69, 43),  # A4  (leap of a 4th, the one leap)
    (80.0,  LEAD_DUR, 71, 44),  # B4  peak
    (99.0,  LEAD_DUR, 69, 43),  # A4
    (118.0, LEAD_DUR, 66, 42),  # F#4
    (137.0, LEAD_DUR, 64, 41),  # E4
    (156.0, LEAD_DUR, 62, 40),  # D4 tonic, inside master fade
    (172.0,  8.0, 62, 38),  # D4 tonic, last light
]
# --- 2. Hum: one long D pedal in 3 phrases (the ground under the arch; measured:
# spiral momentum falls 1.83 -> 0.44, outro strain 0.00, contour lead PASS) ---
HUM_NOTES = [(12.0, 58.0, 50, 42), (70.0, 58.0, 50, 42), (128.0, 52.0, 50, 40)]
HUM_PITCHES = [p for _,_,p,_ in HUM_NOTES]

score = json.loads(SCORE.read_text(encoding='utf-8'))
score['focus'] = 'melody'
for t in score['tracks']:
    if t.get('name') == 'dawn_lead':
        notes = json.loads(json.dumps(t['notes'][:1])) if t['notes'] else [{}]
        tpl = dict(t['notes'][0]) if t['notes'] else {}
        new = []
        for (st, du, p, v) in LEAD:
            n = dict(tpl); n.update({'t': st, 'p': p, 'd': du, 'v': v}); new.append(n)
        t['notes'] = new
    elif t.get('name') == 'dawn_hum':
        tpl = dict(t['notes'][0]) if t['notes'] else {}
        new = []
        for (st, du, p, v) in HUM_NOTES:
            n = dict(tpl); n.update({'t': st, 'p': p, 'd': du, 'v': v,
                                     'breath': 0.2, 'consonant': 'm', 'vowel': 'm'})
            new.append(n)
        t['notes'] = new
SCORE.write_text(json.dumps(score, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

sheet = json.loads(SHEET.read_text(encoding='utf-8'))
sheet['focus'] = 'melody'
# motif prose follows the arch
for m in sheet.get('motifs', []):
    if m.get('name') == 'soft tonic breath':
        m['shape'] = ('one long slow arch: D E F# A B A F# E D D over the whole dawn, '
                      'phrases of 13 s with quiet rests between, soft and low throughout')
SHEET.write_text(json.dumps(sheet, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

fl = json.loads(FLUTE.read_text(encoding='utf-8'))
for voice in fl['voices']:
    ctrl = voice.get('control', {}).get('gain_db', [])
    for c in ctrl:
        pts = [list(p) for p in c['points']]
        # audible-fast start: -18 dB at 0.15 s crosses peak-60 dB within 25 ms frame grid;
        # still a slow bloom to 0 dB at 3.4 s. Release stays last ~1 s -> -60 at 11 s.
        c['points'] = [[0.0, -18.0], [1.2, -12.0], [2.6, -3.0], [3.4, 0.0], [9.4, 0.0], [11.0, -60.0]]
FLUTE.write_text(json.dumps(fl, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
print('focus:', score['focus'])
print('lead pitches:', [p for _,_,p,_ in LEAD])
print('lead diffs:', [LEAD[i+1][2]-LEAD[i][2] for i in range(len(LEAD)-1)])
print('hum pitches:', HUM_PITCHES)
print('hum diffs:', [HUM_PITCHES[i+1]-HUM_PITCHES[i] for i in range(len(HUM_PITCHES)-1)])
print('flute curve voice0:', fl['voices'][0]['control']['gain_db'][0]['points'])

import json, copy, os

SRC = 'projects/amazon_dawn_ambience/scores/main_score.json'
DST = 'projects/amazon_dawn_ambience/scores/main_score_v02.json'

with open(SRC, encoding='utf-8') as f:
    s = json.load(f)

# immersive stereo only: certified first deliverable + binaural headphone; drop 7.1.4/ambix/atmos extras
s['output_targets'] = ['stereo', 'binaural']
s['title'] = 'Amazon Dawn - Ethereal Immersive v02 (woody piano)'

# sparse woody felt piano: single notes only, long gaps, D dorian, low-mid register so it glues under pad+birds
# t in beats at 60bpm = seconds. Notes: A2(45) sparse entrances, then D3(50)/F#3(54)/A3(57) very sparse.
piano_notes = [
    {"t": 6.0,  "d": 6.0, "p": 45, "v": 34},   # A2 wood tickle-in under first light
    {"t": 18.0, "d": 6.0, "p": 50, "v": 36},   # D3
    {"t": 29.0, "d": 7.0, "p": 54, "v": 34},   # F#3
    {"t": 41.0, "d": 7.0, "p": 57, "v": 36},   # A3
    {"t": 52.0, "d": 6.0, "p": 50, "v": 32},   # D3 settle
]
s['tracks'] = s['tracks'] + [{
    "name": "woody_piano",
    "instrument": "woody_felt_piano",
    "role": "melody",
    "notes": piano_notes,
}]

with open(DST, 'w', encoding='utf-8') as f:
    json.dump(s, f, indent=2, ensure_ascii=False)
print('wrote', DST)
print('tracks:', [(t['name'], t.get('instrument'), len(t.get('notes') or [])) for t in s['tracks']])
print('output_targets:', s['output_targets'])

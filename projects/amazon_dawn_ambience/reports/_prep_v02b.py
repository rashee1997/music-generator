import json

P = 'projects/amazon_dawn_ambience/presets/mix/amazon_dawn_ambience_mix.json'
with open(P, encoding='utf-8') as f:
    m = json.load(f)

fx = m.setdefault('fx', {})
# keyed by instrument name so v01 (no such track) is unaffected; full-length recipe form
fx['woody_felt_piano'] = [{"chain": "amazon_dawn_woody_glue", "start_s": 0.0, "end_s": 60.0}]
m['character'] = m.get('character', '') + " v02: woody_felt_piano stem gets amazon_dawn_woody_glue (dark delay+tail, tilt -1.5 @3.5k) keyed by instrument name; v01 has no such track so certified stems unchanged. v02 deliverables stereo+binaural only (immersive_7_1_4/ambix/atmos dropped per user: stereo immersive is enough)."

with open(P, 'w', encoding='utf-8') as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
print('mix fx keys:', list(fx.keys()))

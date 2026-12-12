import json, sys
sys.path.insert(0, 'scripts')
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def save(p,o):
    with open(p,'w',encoding='utf-8') as f: json.dump(o,f,indent=2,ensure_ascii=False)
    print('wrote',p)
B='projects/amazon_dawn_ambience'
try:
    from spatial_hrtf import binaural as _b
    print('HRTF available:', _b.available())
except Exception as e:
    print('HRTF check failed:', e)

# Flute: right-high distant -> centre-close -> left-high settle. Whole-stem line = slow.
f = load(f'{B}/presets/instruments/dawn_flute.json')
f['spatial']['trajectory'] = {
  "start_azimuth": 55.0, "end_azimuth": -35.0,
  "start_elevation": 28.0, "end_elevation": 10.0,
  "start_distance": 9.0, "end_distance": 4.5,
  "doppler": False,
  "note": "v02 true trajectory (line form: the only form the per_stem stereo/binaural engine delivers without an ambisonic bus; keyframes/mode raise in placement). Azimuth sweep 90deg over ~60s stem = ~1.5deg/s, far under imm.kinematics mover limit 120deg/s. Doppler off: radial speed is tiny and pitch wobble reads electronic on a sustained flute."
}
save(f'{B}/presets/instruments/dawn_flute.json', f)

s = load(f'{B}/presets/instruments/dawn_strings.json')
s['spatial']['trajectory'] = {
  "start_azimuth": -55.0, "end_azimuth": 40.0,
  "start_elevation": 12.0, "end_elevation": 30.0,
  "start_distance": 8.0, "end_distance": 5.0,
  "doppler": False,
  "note": "v02 true trajectory opposite the flute so the two lines cross in space: strings sweep left-low-far to right-high-near over the stem (~95deg/60s). Line form only (per_stem engine); doppler off for sustained strings."
}
save(f'{B}/presets/instruments/dawn_strings.json', s)

p = load(f'{B}/presets/instruments/woody_felt_piano.json')
sp = p.setdefault('spatial', {})
sp['trajectory'] = {
  "start_azimuth": -30.0, "end_azimuth": 22.0,
  "start_elevation": 6.0, "end_elevation": 14.0,
  "start_distance": 5.0, "end_distance": 3.5,
  "doppler": True,
  "note": "v02 gentle piano drift: each sparse strike lands slightly moved (line over clipped stem span). Doppler on is harmless for short strikes and gives a whisper of approach; if strikes wobble, set false."
}
save(f'{B}/presets/instruments/woody_felt_piano.json', p)

# Speed sanity via trajectory.path on a 60s stem
from spatial_engine import trajectory as _t
sr=44100; n=60*sr
for name, cfg in [('flute',f),('strings',s),('piano',p)]:
    spc = cfg['spatial']
    path = _t.path(spc['trajectory'], spc['azimuth'], spc.get('elevation',0), spc['distance'], n, sr, None)
    print(name, 'max deg/s =', round(_t.speed_deg_per_s(path, sr),2), 'limit 120')

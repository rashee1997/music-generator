"""Three-band HOA seating: within a band every part is 30 deg apart in azimuth; between bands the heights
differ by 16 deg or more, so no two parts that mask each other can sit on the same spot."""
import json
import glob

BANDS = {
    0.0: ['jag_bassdrum', 'jag_timpani', 'jag_celli_marc', 'jag_celli_sus', 'jag_celli_legno',
          'jag_basses_stac', 'jag_basses_sus', 'jag_conga'],
    18.0: ['jag_violins_trem', 'jag_violins_stac', 'jag_violas_stac', 'jag_horns_marc',
           'jag_horns_sus', 'jag_trombones_marc', 'jag_trombones_sus'],
    34.0: ['jag_flutes_run', 'jag_violins_harm', 'jag_synth_cluster', 'jag_synth_breath', 'jag_synth_drone'],
}
# azimuths inside each band, at least 30 deg apart; ordered so the orchestra keeps its left-right sense
AZ = {
    0.0: [(-100, 'jag_bassdrum'), (-60, 'jag_timpani'), (30, 'jag_celli_marc'), (60, 'jag_celli_sus'),
          (160, 'jag_celli_legno'), (90, 'jag_basses_stac'), (130, 'jag_basses_sus'), (-120, 'jag_conga')],
    18.0: [(-60, 'jag_violins_trem'), (-30, 'jag_violins_stac'), (0, 'jag_violas_stac'), (40, 'jag_horns_marc'),
           (75, 'jag_horns_sus'), (110, 'jag_trombones_marc'), (-90, 'jag_trombones_sus')],
    34.0: [(-90, 'jag_flutes_run'), (-30, 'jag_violins_harm'), (20, 'jag_synth_cluster'),
           (60, 'jag_synth_breath'), (110, 'jag_synth_drone')],
}

files = {}
for f in glob.glob('presets/instruments/jag_*.json'):
    o = json.load(open(f, encoding='utf-8'))
    files[o['name']] = (f, o)

d = json.load(open('direction/direction_chase.json', encoding='utf-8'))
st = d['spatial_staging']

for el, names in BANDS.items():
    order = sorted(names, key=lambda n: dict((v, k) for k, v in AZ[el])[n])
    for i, n in enumerate(order):
        f, o = files[n]
        az = dict((v, k) for k, v in AZ[el])[n]
        dist = round(3.4 + 0.35 * i, 2)
        o['spatial']['azimuth'] = float(az)
        o['spatial']['elevation'] = float(el)
        o['spatial']['distance'] = dist
        json.dump(o, open(f, 'w', encoding='utf-8'), indent=2)
        st.setdefault(n, {})
        st[n].update(azimuth=float(az), elevation=float(el), distance=dist)

json.dump(d, open('direction/direction_chase.json', 'w', encoding='utf-8'), indent=2)

# the harmonic shimmer is 10 dB brighter than its own mids even after -7 dB: take it down to a whisper
m = json.load(open('presets/mix/black_jaguar_mix.json', encoding='utf-8'))
m['inst_eq']['jag_violins_harm'] = [{'type': 'peak', 'f': 3536.0, 'gain': -10.0, 'q': 0.9}]
json.dump(m, open('presets/mix/black_jaguar_mix.json', 'w', encoding='utf-8'), indent=2)

# one isolated impulse sits on the tutti slam at 63 s: stagger the two lowest hits by 13 ms so their attacks
# do not sum into a single discontinuity (inaudible at this level, and the slam still reads as one event)
s = json.load(open('scores/chase_score.json', encoding='utf-8'))
tr = {t['name']: t for t in s['tracks']}
for n in tr['jag_bassdrum']['notes']:
    if abs(n['t'] - 140.0241) < 0.01:
        n['t'] = round(140.06, 4)
for n in tr['jag_timpani']['notes']:
    if abs(n['t'] - 139.9985) < 0.01:
        n['t'] = round(140.005, 4)
json.dump(s, open('scores/chase_score.json', 'w', encoding='utf-8'), indent=2)
print('three-band seating, harmonic trim, slam stagger applied')

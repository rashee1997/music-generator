"""Make the Kurinji Dawn birds organic (2026-12-15 user complaint).

Root causes of identical loops: one_call normalized to peak 1.0 every bout,
pitch fixed for a single bird, gaps near-fixed, a flat drone hum under all,
and heavy uniform reverb. Fix: per-bout pitch/level/gap jitter in the engine
(scripts/env_engine/calls.py), wider repeat ranges here, two missing Ghats
species modelled from research, hum layer removed, reverb mix lowered,
rain drip impulses softened. Rerunnable; edits presets in place + writes
2 new call presets + research/lesson notes.
"""
import json, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
CALLS = ROOT / 'presets/calls'
ENV = ROOT / 'presets/environments'

def load(p): return json.loads(p.read_text(encoding='utf-8'))
def save(p, d): p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

# --- call presets: jitter keys + wider variation ranges ---
CALL_FIX = {
  'peacock_call.json': dict(pitch_jitter=0.05, level_jitter_db=6.0, gap_jitter=0.6, rest_every=4,
      gap_ms=[80, 240],
      ov={'pia': {'ms': [300, 520]}, 'ow': {'ms': [650, 1250]}}),
  'koel_call.json': dict(pitch_jitter=0.06, level_jitter_db=6.0, gap_jitter=0.7, rest_every=5,
      gap_ms=[100, 320],
      seq=[['ko', 1, 2], ['el', 1, 3]],
      ov={'ko': {'ms': [180, 340]}, 'el': {'ms': [240, 460]}}),
  'barbet_call.json': dict(pitch_jitter=0.04, level_jitter_db=5.0, gap_jitter=0.6, rest_every=6,
      gap_ms=[110, 300],
      seq=[['ku', 1, 3], 'turr'],
      ov={'ku': {'ms': [70, 150]}, 'turr': {'ms': [170, 380]}}),
  'redwhiskered_bulbul.json': dict(pitch_jitter=0.07, level_jitter_db=6.0, gap_jitter=0.8, individuals=2,
      individual_spread=0.06, gap_ms=[70, 260],
      seq=[['chip', 1, 3], ['chip', 2, 5], ['trill', 1, 2]],
      ov={'chip': {'ms': [60, 140]}, 'trill': {'ms': [120, 300]}}),
  'plaintive_cuckoo.json': dict(pitch_jitter=0.05, level_jitter_db=5.0, gap_jitter=0.7, rest_every=3,
      gap_ms=[160, 420],
      ov={'pee': {'ms': [140, 260]}, 'pipee': {'ms': [230, 420]}}),
  'hawk_cuckoo.json': dict(pitch_jitter=0.05, level_jitter_db=6.0, gap_jitter=0.7, rest_every=4,
      gap_ms=[120, 320],
      seq=[['brain', 1, 2], 'fe', ['ver', 1, 2]],
      ov={'brain': {'ms': [190, 340]}, 'fe': {'ms': [150, 300]}, 'ver': {'ms': [220, 420]}}),
  'scimitar_babbler.json': dict(pitch_jitter=0.05, level_jitter_db=5.0, gap_jitter=0.7, rest_every=5,
      gap_ms=[150, 400],
      ov={'hoo': {'ms': [170, 360]}, 'tu': {'ms': [130, 270]}}),
  'yellowbrowed_bulbul.json': dict(pitch_jitter=0.06, level_jitter_db=5.0, gap_jitter=0.7, rest_every=5,
      gap_ms=[110, 320],
      ov={'whit': {'ms': [85, 200]}, 'tu': {'ms': [120, 260]}}),
  'grey_junglefowl.json': dict(pitch_jitter=0.05, level_jitter_db=6.0, gap_jitter=0.8, rest_every=3,
      gap_ms=[100, 300],
      ov={'kuk': {'ms': [100, 200]}, 'ka': {'ms': [120, 220]}, 'kay': {'ms': [230, 420]}}),
  'hornbill_call.json': dict(pitch_jitter=0.04, level_jitter_db=5.0, gap_jitter=0.7, rest_every=4,
      gap_ms=[100, 300],
      seq=[['nyah', 2, 4], ['kek', 4, 9]],
      ov={'nyah': {'ms': [230, 480]}, 'kek': {'ms': [90, 210]}}),
  'malabar_parakeet_flock.json': dict(pitch_jitter=0.06, level_jitter_db=6.0, gap_jitter=0.5,
      gap_ms=[70, 220],
      ov={'screech': {'ms': [150, 340]}, 'chatter': {'ms': [80, 180]}}),
}
for fname, fx in CALL_FIX.items():
    p = CALLS / fname; d = load(p)
    for k, v in fx.items():
        if k == 'ov':
            for en, kv in v.items(): d['elements'][en].update(kv)
        else:
            d[k] = v
    save(p, d); print('call fixed:', fname)

# --- new species: Malabar Whistling Thrush (variable human-like whistles, streamside) ---
THRUSH = {
  "name": "malabar_whistling_thrush",
  "character": "The Malabar whistling-thrush at first light by a rocky stream: long, deliberate, human-like whistles that change pitch and length every phrase, with a thin high tseee call between songs. Modelled as varied whistle elements with per-bout pitch jitter; no recording is used.",
  "elements": {
    "whistle_low": {"f0_hz": [[0, 1150], [0.3, 1500], [0.7, 1450], [1, 1050]], "ms": [700, 1200], "harmonics": 3, "rolloff": 2.4, "attack": 0.2, "release": 0.35},
    "whistle_high": {"f0_hz": [[0, 1850], [0.3, 2300], [0.7, 2150], [1, 1650]], "ms": [600, 1050], "harmonics": 3, "rolloff": 2.6, "attack": 0.18, "release": 0.3},
    "whistle_rise": {"f0_hz": [[0, 1200], [0.5, 1700], [1, 2100]], "ms": [500, 900], "harmonics": 3, "rolloff": 2.4, "attack": 0.18, "release": 0.3},
    "tseee": {"f0_hz": [[0, 3200], [1, 3400]], "ms": [180, 320], "harmonics": 2, "rolloff": 3.0, "attack": 0.08, "release": 0.2}
  },
  "sequence": [["whistle_low", 1, 2], ["whistle_rise", 1, 2], ["whistle_high", 1, 2], ["tseee", 1, 2]],
  "gap_ms": [400, 1400],
  "bouts_per_min": 1.6,
  "individuals": 1,
  "pitch_jitter": 0.08,
  "level_jitter_db": 7.0,
  "gap_jitter": 0.8,
  "rest_every": 3,
  "tract_cm": 9,
  "sources": [
    "eBird species account Myophonus horsfieldii: song is an eerie human-like series of variable deliberate whistles; sticks to rocky streams (ebird.org/species/mawthr1, fetched 2026-12-15)",
    "Birds of Kaiga field guide (NPCIL 2017): male sings varied melodious whistling song from trees at dawn, sharp one/two-note whistles otherwise; all along the Western Ghats",
    "Xeno-canto Myophonus horsfieldii recordings, Palar Idukki Western Ghats (xeno-canto.org/species/myophonus-horsfieldii) - listened species ID only, nothing copied"
  ],
  "note": "STARTING VALUES: pitch contours and timings are a model from the published descriptions above, not measurements. Variation between bouts comes from wide ms/gap ranges, repeat ranges and pitch/level jitter."
}
save(CALLS / 'malabar_whistling_thrush.json', THRUSH); print('call new: malabar_whistling_thrush')

# --- new species: Greater Racket-tailed Drongo (dawn-active mimic, varied harsh+melody) ---
DRONGO = {
  "name": "greater_racket_tailed_drongo",
  "character": "The greater racket-tailed drongo at dawn: a noisy, inventive mixture of harsh chatters and clear rising whistles, never the same phrase twice, in the mid-canopy. Modelled with alternating element groups and wide per-bout jitter; no recording is used.",
  "elements": {
    "chatter": {"f0_hz": [[0, 1400], [1, 1150]], "ms": [250, 450], "harmonics": 4, "rolloff": 2.0, "noise": 0.35, "pulse_hz": 14, "pulse_duty": 0.5, "attack": 0.08, "release": 0.2},
    "squeak": {"f0_hz": [[0, 2400], [0.5, 2900], [1, 2200]], "ms": [120, 220], "harmonics": 3, "rolloff": 2.2, "noise": 0.15, "attack": 0.07, "release": 0.15},
    "whistle": {"f0_hz": [[0, 1500], [0.4, 2000], [1, 2300]], "ms": [350, 650], "harmonics": 3, "rolloff": 2.2, "attack": 0.12, "release": 0.25},
    "twang": {"f0_hz": [[0, 900], [0.5, 700], [1, 1050]], "ms": [200, 380], "harmonics": 4, "rolloff": 1.9, "noise": 0.25, "biphonation": 1.7, "attack": 0.09, "release": 0.2}
  },
  "sequence": [["chatter", 1, 2], ["squeak", 2, 4], ["whistle", 1, 2], ["twang", 1, 3]],
  "gap_ms": [150, 500],
  "bouts_per_min": 2.2,
  "individuals": 1,
  "pitch_jitter": 0.09,
  "level_jitter_db": 7.0,
  "gap_jitter": 0.8,
  "rest_every": 4,
  "tract_cm": 13,
  "sources": [
    "Current Conservation Ghats dawn study (2025): greater racket-tailed drongo among species far more vocal at dawn; mixed-species flocks vocalise at dawn (currentconservation.org/why-do-birds-sing-more-at-dawn, fetched 2026-12-15)",
    "Cornell Lab Dawn chorus summary (Ramesh et al., Royal Society 2025): greater racket-tailed drongo a dawn-biased singer in Western Ghats passive acoustic monitoring (birds.cornell.edu, fetched 2026-12-15)"
  ],
  "note": "STARTING VALUES: a mixture model from the dawn-activity evidence above; real drongos mimic other species, which no preset here attempts note-for-note. Wide jitter keeps phrases from repeating."
}
save(CALLS / 'greater_racket_tailed_drongo.json', DRONGO); print('call new: greater_racket_tailed_drongo')

# --- environments: remove drone hum, soften uniform reverb, add thrush/drongo/insects ---
def drop_layer(d, name):
    d['layers'] = [l for l in d['layers'] if l['name'] != name]
def add_layer(d, nd):
    if not any(l['name'] == nd['name'] for l in d['layers']): d['layers'].append(nd)
def space_mix(d, mix):
    d.get('blending', {}).get('space', {}).update({'mix': mix})

p = ENV / 'breath_winds.json'; d = load(p); drop_layer(d, 'drone_d'); space_mix(d, 0.22)
d['character'] = ("The moving air of a Western Ghats dawn: a low broad wind that rises and falls in uneven "
  "waves, two resonant gusts at different heights, and a granular halo, all in one long open-air room. "
  "No drone hum: the flat low tone that made the earlier render sound like a loop bed is gone.")
save(p, d); print('env fixed: breath_winds (drone removed)')

p = ENV / 'ghats_hillside.json'; d = load(p); drop_layer(d, 'drone_d'); space_mix(d, 0.22)
add_layer(d, {"name": "thrush_far", "primitive": "animal_call", "call": "malabar_whistling_thrush",
  "kind": "spot", "gain_db": -28.0, "bouts_per_min": 1.6,
  "spatial": {"azimuth": -30.0, "elevation": 4.0, "distance": 40.0}})
add_layer(d, {"name": "drongo_mid", "primitive": "animal_call", "call": "greater_racket_tailed_drongo",
  "kind": "spot", "gain_db": -30.0, "bouts_per_min": 2.2,
  "spatial": {"azimuth": 45.0, "elevation": 22.0, "distance": 32.0}})
add_layer(d, {"name": "insects", "primitive": "stridulation_bed", "kind": "bed", "gain_db": -42.0,
  "low_hz": 4800.0, "high_hz": 8000.0, "pulse_rate_hz": 8.1, "pulse_depth": 0.25, "decorrelate": 0.8,
  "spatial": {"azimuth": 0.0, "elevation": 8.0, "distance": 22.0}})
for l in d['layers']:
    if l.get('call') in ('koel_call', 'barbet_call', 'redwhiskered_bulbul'):
        l['bouts_per_min'] = round(float(l['bouts_per_min']) * 0.7, 2)
d['character'] = ("A misty hillside at first light: a soft air bed with insects under it, a far peacock, "
  "koels in the trees, a barbet and bulbuls close, a babbler near the ground, a malabar whistling-thrush "
  "far by the stream, a drongo in the canopy, and a distant chorus, all in a 2.6 s open-air tail. "
  "Every bird varies: pitch, level and gaps jitter every bout, and birds pause for stretches.")
save(p, d); print('env fixed: ghats_hillside')

p = ENV / 'ghats_clearing.json'; d = load(p); drop_layer(d, 'drone_d'); space_mix(d, 0.26)
add_layer(d, {"name": "thrush_mid", "primitive": "animal_call", "call": "malabar_whistling_thrush",
  "kind": "spot", "gain_db": -26.0, "bouts_per_min": 1.6,
  "spatial": {"azimuth": -45.0, "elevation": 5.0, "distance": 28.0}})
add_layer(d, {"name": "drongo_top", "primitive": "animal_call", "call": "greater_racket_tailed_drongo",
  "kind": "spot", "gain_db": -27.0, "bouts_per_min": 2.2,
  "spatial": {"azimuth": 25.0, "elevation": 38.0, "distance": 26.0}})
for l in d['layers']:
    if l.get('call') in ('barbet_call', 'redwhiskered_bulbul', 'koel_call'):
        l['bouts_per_min'] = round(float(l['bouts_per_min']) * 0.75, 2)
d['character'] = ("A forest clearing at 1:05: the air is fuller, the birds are close on both sides and above, "
  "a hornbill laughs far left, cuckoos answer from the depth, a whistling-thrush sings by the stream and a "
  "drongo chatters in the canopy, and the tail opens to 3.4 s. No two bouts of any bird are pitched or "
  "timed the same.")
save(p, d); print('env fixed: ghats_clearing')

p = ENV / 'ghats_stream.json'; d = load(p); drop_layer(d, 'drone_d'); space_mix(d, 0.2)
add_layer(d, {"name": "thrush_stream", "primitive": "animal_call", "call": "malabar_whistling_thrush",
  "kind": "spot", "gain_db": -24.0, "bouts_per_min": 1.6,
  "spatial": {"azimuth": -35.0, "elevation": 3.0, "distance": 15.0}})
for l in d['layers']:
    if l.get('call') in ('barbet_call', 'redwhiskered_bulbul'):
        l['bouts_per_min'] = round(float(l['bouts_per_min']) * 0.75, 2)
d['character'] = ("A hill stream at 2:15: continuous flow with a boiling foam band and clustered bubbles, "
  "a peacock close on the left, koels and bulbuls above, a whistling-thrush singing from the rocks by the "
  "water, and a shorter 1.6 s room.")
save(p, d); print('env fixed: ghats_stream')

# --- rain: kill the digital drip spikes, keep soft physical rain ---
p = ENV / 'rain_leaves_end.json'; d = load(p)
d['layers'] = [l for l in d['layers'] if l['name'] != 'drips_ground']
for l in d['layers']:
    if l['name'] == 'drips_leaf':
        l.update({'gain_db': -36.0, 'event_rate': 0.5, 'freq_low': 700.0, 'freq_high': 2200.0,
                  'decay_ms': 60.0, 'pitch_dip': False})
    if l['name'] in ('rain_leaves', 'rain_canopy', 'rain_ground'):
        l['gain_db'] = float(l['gain_db']) + 2.0
d['character'] = ("A light rain that starts near the end: soft physical drops on broad leaves, a canopy "
  "over head and ticks on wet ground, with a few slow soft leaf drips. The short high pitched-dip drip "
  "spikes that sounded like digital spills are removed.")
save(p, d); print('env fixed: rain_leaves_end')
print('DONE')

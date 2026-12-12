import json, copy, os

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def save(p, o):
    with open(p, 'w', encoding='utf-8') as f: json.dump(o, f, indent=2, ensure_ascii=False)
    print('wrote', p)

BASE = 'projects/amazon_dawn_ambience'

# ---------- 1. Flute preset (copy shipped flute, retune: softer, lower register cap, slower vibrato) ----------
flute = load('references/data/presets/instruments/flute.json')
flute['name'] = 'dawn_flute'
flute['summary'] = ("Project voicing of the shipped flute physics for v02: soft breathy air-jet tone kept LOW in the "
  "played register (D4-A4 area, below the pad's top and bird band), breath layer raised so attacks stay whispery, "
  "vibrato slower and shallower. Smooth long phrases only - see score. Copies Wolfe/CCRMA sources from shipped preset.")
flute['character'] = ("Ethereal dawn flute: one seamless breath at a time, no tongued attacks in the score (legato notes, "
  "gaps are rests with reverb tail). Glue is presets/fx/amazon_dawn_room_open.json (open) and "
  "amazon_dawn_room_cliff.json (cliff echo) timed per section, plus the shared forest room send.")
flute['range'] = [62, 79]  # D4..G5 cap; partials: top 79 -> G5 784Hz*10=7.8kHz OK
# soften jet vibrato
for v in flute.get('voices', []):
    if 'vibrato' in v:
        v['vibrato'] = {"hz": 4.6, "cents": 9, "delay_s": 0.55, "ease_s": 0.6}
    if 'velocity' in v:
        v['velocity'] = {"brightness": 0.22}
# breath louder/softer
for v in flute.get('voices', []):
    if v.get('name') == 'breath':
        v['gain_db'] = -22.0
        v['velocity'] = {"soft_gain_db": 11.0}
flute['notes'] = (flute.get('notes','') +
  " Project retune: range capped 62-79 (score plays 62-69), vibrato 4.6Hz/9c delay 0.55s, breath -22dB. "
  "Static level/EQ live in mix role levels + glue fx, not here (instrument/2 schema).")
flute['spatial'] = {"azimuth": 24.0, "elevation": 16.0, "distance": 6.0, "binaural": True}
save(f'{BASE}/presets/instruments/dawn_flute.json', flute)

# ---------- 2. Violin preset (copy shipped, retune: high register only, quiet bow, slow vibrato) ----------
violin = load('references/data/presets/instruments/violin.json')
violin['name'] = 'dawn_strings'
violin['summary'] = ("Project voicing of the shipped violin physics for v02: solo high-register bowed line (E5-A5 area "
  "in score, above flute), bow noise lowered, vibrato slower/narrower, body bridge hill kept - a smooth singing thread "
  "over the pad, never a section. Copies Wolfe/Fletcher-Rossing sources from shipped preset.")
violin['character'] = ("Ethereal dawn strings: very long soft bows, one pitch per phrase mostly, entering only in "
  "chorus_rises/full_dawn. Glue: amazon_dawn_room_dense.json (dense) and amazon_dawn_room_cliff.json (cliff) timed "
  "per section, plus shared forest room.")
violin['range'] = [67, 84]  # G4..C6 cap; keeps 16 partials Nyquist-safe (C6 1046*16=16.7kHz) - register block trims >89 only, add our own trim below
# add register trim for 79-84 (8 partials)
violin.setdefault('registers', []).insert(0, {
  "from": 79, "to": 84,
  "why": "Project cap: above B5 partials thin out and would crowd birds; 8 partials keep top Nyquist-safe and tone dark.",
  "voices": {"string": {"resonators": [
    {"kind": "modal", "law": "string", "f1": "note", "n": 8, "t60": 0.2, "damp_exp": 0.25, "gain_exp": 0.0, "strike_spread": 0.03},
    {"kind": "formant", "formants": [[290,300,1.0],[900,2500,0.55],[3000,2200,0.95]]}
  ]}}
})
for v in violin.get('voices', []):
    if 'vibrato' in v:
        v['vibrato'] = {"hz": 4.8, "cents": 12, "delay_s": 0.5, "ease_s": 0.55}
    if 'velocity' in v:
        v['velocity'] = {"brightness": 0.2}
    if v.get('name') == 'bow':
        v['gain_db'] = -36.0
violin['notes'] = (violin.get('notes','') +
  " Project retune: range 67-84, added register trim 79-84 (8 partials), vibrato 4.8Hz/12c, bow -36dB, brightness 0.2. "
  "Score plays 69-81. Level/EQ in mix + glue fx.")
violin['spatial'] = {"azimuth": -28.0, "elevation": 20.0, "distance": 7.0, "binaural": True}
save(f'{BASE}/presets/instruments/dawn_strings.json', violin)

# ---------- 3. Room fx chains (project-authored, timed in mix table) ----------
def fxchain(name, character, chain):
    o = {"name": name, "character": character,
         "provenance": "Authored for this project 2026-12-12 for v02 large expansion (user: dynamic rooms open/dense/mountain cliffs). Effect ranges from references/data/presets/fx/effects.json. NOT a shipped chain verbatim.",
         "chain": chain, "relative": True,
         "intent": [character[:120]]}
    save(f'{BASE}/presets/fx/{name}.json', o)

# OPEN: wide, airy, short reflections + gentle widening, highs open - first_light
fxchain('amazon_dawn_room_open',
  "OPEN room for v02 instruments in first_light (0-15s): short bright-ish generated tail (decay 1.1s, predelay 18ms, damp 6500Hz, -18dB wet) = open clearing air, plus stereo_width 1.25 to open the image, tilt +1.0dB about 3kHz for dawn air. Deliberately SHORT so it reads as outdoors, not a hall.",
  [{"type":"reverb","decay_s":1.1,"predelay_ms":18.0,"damp_hz":6500.0,"wet_db":-18.0},
   {"type":"stereo_width","width":1.25},
   {"type":"tilt_eq","tilt_db":1.0,"pivot_hz":3000.0}])

# DENSE: thick close canopy, darker, longer diffuse - chorus_rises (15-35s)
fxchain('amazon_dawn_room_dense',
  "DENSE room for v02 instruments in chorus_rises (15-35s): longer dark diffuse tail (decay 2.6s, predelay 32ms, damp 3400Hz, -13dB wet) = thick wet canopy around the line, chorus 0.7Hz depth 2.5ms base 18ms wet -14dB for leafy air movement (NOT vibrato wobble on pitch), tilt -1.0dB about 3.2kHz to seat under birds.",
  [{"type":"reverb","decay_s":2.6,"predelay_ms":32.0,"damp_hz":3400.0,"wet_db":-13.0},
   {"type":"chorus","rate_hz":0.7,"depth_ms":2.5,"base_ms":18.0,"wet_db":-14.0},
   {"type":"tilt_eq","tilt_db":-1.0,"pivot_hz":3200.0}])

# CLIFF: mountain cliff echoes - distinct long dark repeats + very long tail - full_dawn (35-50s)
fxchain('amazon_dawn_room_cliff',
  "CLIFF-ECHO room for v02 instruments in full_dawn (35-50s): two dark feedback echoes suggesting rock faces (delay 0.62s fb 0.45 damp 2200Hz wet -11dB; delay 0.95s fb 0.38 damp 1800Hz wet -15dB) over a long dark tail (decay 3.4s, predelay 45ms, damp 2800Hz, -14dB wet), tilt -0.8dB about 3.5kHz. Repeats are dark so they read as distant cliffs, never slapback in the bird band.",
  [{"type":"delay","time_s":0.62,"feedback":0.45,"damp_hz":2200.0,"wet_db":-11.0},
   {"type":"delay","time_s":0.95,"feedback":0.38,"damp_hz":1800.0,"wet_db":-15.0},
   {"type":"reverb","decay_s":3.4,"predelay_ms":45.0,"damp_hz":2800.0,"wet_db":-14.0},
   {"type":"tilt_eq","tilt_db":-0.8,"pivot_hz":3500.0}])

# SETTLE: morning_settles (50-60s) - return toward open, soft
fxchain('amazon_dawn_room_settle',
  "SETTLE room for v02 instruments in morning_settles (50-60s): soft medium tail (decay 1.8s, predelay 26ms, damp 4200Hz, -16dB wet) + one gentle dark echo (0.5s fb 0.32 damp 2400Hz wet -17dB), tilt -0.5dB about 3.5kHz. The rooms have opened and closed; this is the place continuing.",
  [{"type":"reverb","decay_s":1.8,"predelay_ms":26.0,"damp_hz":4200.0,"wet_db":-16.0},
   {"type":"delay","time_s":0.5,"feedback":0.32,"damp_hz":2400.0,"wet_db":-17.0},
   {"type":"tilt_eq","tilt_db":-0.5,"pivot_hz":3500.0}])

# ---------- 4. Score: add flute + strings long smooth phrases ----------
S = f'{BASE}/scores/main_score_v02.json'
s = load(S)
s['title'] = 'Amazon Dawn - Ethereal Immersive v02 (woody piano + flute + strings, dynamic rooms)'
# remove any previous copies of these tracks, keep env/voices/piano exactly
s['tracks'] = [t for t in s['tracks'] if t['name'] not in ('dawn_flute_trk','dawn_strings_trk')]
# Flute: D dorian long tones, legato, sparse entrances. Notes end <=59. Velocities soft 30-44.
# Phrase line (pitch, start, dur): contour D-F#-A descending stepwise, never fast.
flute_notes = [
  {"t":3.0,  "d":7.0,  "p":69, "v":36},  # A4 dawn call (69 in range 62-79)
  {"t":12.0, "d":8.0,  "p":66, "v":38},  # F#4 answer
  {"t":24.0, "d":9.0,  "p":62, "v":40},  # D4 low breath under chorus
  {"t":36.0, "d":8.0,  "p":69, "v":42},  # A4 full dawn (cliff room)
  {"t":46.0, "d":7.0,  "p":66, "v":38},  # F#4
  {"t":54.0, "d":5.0,  "p":62, "v":32},  # D4 settle tail (ends 59)
]
strings_notes = [
  {"t":17.0, "d":10.0, "p":74, "v":32},  # D5 high thread enters chorus_rises
  {"t":28.0, "d":9.0,  "p":81, "v":36},  # A5 peak (81 in 67-84)
  {"t":38.0, "d":10.0, "p":76, "v":38},  # E5 full dawn cliff
  {"t":48.0, "d":9.0,  "p":69, "v":34},  # A4 settle down (7s gap before? 48+9=57 ok)
]
# check overlaps within track (must not overlap same track): flute gaps ok; strings ok
s['tracks'] += [
  {"name":"dawn_flute_trk","instrument":"synth:dawn_flute","role":"melody","notes":flute_notes},
  {"name":"dawn_strings_trk","instrument":"synth:dawn_strings","role":"melody","notes":strings_notes},
]
save(S, s)
print('tracks:', [(t['name'], t['instrument']) for t in s['tracks']])

# ---------- 5. Mix wiring: room chains timed per section for BOTH instruments ----------
M = f'{BASE}/presets/mix/amazon_dawn_ambience_mix.json'
m = load(M)
fx = m.setdefault('fx', {})
rooms = [
  {"chain":"amazon_dawn_room_open","start_s":0.0,"end_s":15.0},
  {"chain":"amazon_dawn_room_dense","start_s":15.0,"end_s":35.0},
  {"chain":"amazon_dawn_room_cliff","start_s":35.0,"end_s":50.0},
  {"chain":"amazon_dawn_room_settle","start_s":50.0,"end_s":60.0},
]
# keyed by synth name AND base name to be safe (from_table matches inst variants; duplicates would double-run if both match - use ONLY synth: key since track instrument is synth:...)
fx['synth:dawn_flute'] = copy.deepcopy(rooms)
fx['synth:dawn_strings'] = copy.deepcopy(rooms)
# Also soften theatrical low_mid attack (click suspect) 60->150ms for v02+ (v01 certified mix changes? This edits shared mix preset - v01 file on disk untouched; note it)
th = (m.get('theatrical') or {}).get('low_mid') or {}
if th:
    th['attack_ms'] = 150
    th['release_ms'] = 350
m['character'] = (m.get('character','') +
  " v02 EXPANSION: dawn_flute + dawn_strings (synth modelled) long smooth phrases; dynamic rooms by section via timed fx chains keyed synth:dawn_flute/synth:dawn_strings (open 0-15, dense 15-35, cliff-echo 35-50, settle 50-60). Theatrical low_mid attack softened 60->150ms (click margin).")
save(M, m)
print('OK')

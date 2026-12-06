#!/usr/bin/env python3
"""Build the Arabian Oudh Perfume 60s commercial: presets, direction, score."""
import json, math, random
from pathlib import Path
random.seed(7)
P = Path(__file__).parent

def w(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))

# ---------- presets ----------
def inst(name, desc, eng, role, az, dist, elev=4.0, family="plucked", gm=None, extra=None):
    d = {"name": name, "description": desc, "character": desc, "engine": eng, "role": role,
         "humanize": {"preset": "natural", "timing_ms": 8, "drift_ms": 5, "vel_sigma": 6},
         "spatial": {"azimuth": az, "elevation": elev, "distance": dist, "kind": "spot", "binaural": True}}
    if family: d["family"] = family
    if gm: d["gm"] = gm
    if extra: d.update(extra)
    return d

w(P/"presets/instruments/oud.json", inst("oud",
  "The Arabian oud: the perfume hero. Played by the modelled waveguide synth:oud, warm woody pluck with a soft thumb-stroke attack. It carries the hook alone at the opening and the final note.",
  "instrument/2", "melody", 0.0, 1.5, 6.0, "plucked", None,
  {"range": [41, 77], "sustain": True,
   "sources": ["knowledgebase/world_instruments_db.md (oud, waveguide_required, synth:oud)", "reports/research_arabian_oudh.md (Khaleeji Oud tuning, risha stroke)"],
   "notes": "Custom instruments are primary: synth:oud plays this part. It is a physical model, not a recording."}))
w(P/"presets/instruments/ney.json", inst("ney",
  "The ney: a breathy reed flute answering the oud. Played by synth:ney, the long pharyngeal bloom of the desert vocal research, used as an instrumental colour.",
  "instrument/2", "lead", -35.0, 2.0, 14.0, "blown_reed", None,
  {"range": [48, 84], "sustain": True,
   "sources": ["knowledgebase/world_instruments_db.md (ney, native_instrument_2)", "reports/research_arabian_oudh.md (Oooo-Aaaaah bloom, pharyngeal formants 620-1050 Hz)"]}))
w(P/"presets/instruments/qanun.json", inst("qanun",
  "The qanun: a hammered dulcimer shimmer. Played by synth:qanun, a plucked-struck colour laying arpeggio pools under the oud hook.",
  "instrument/2", "chord", 38.0, 2.4, 10.0, "plucked", None,
  {"range": [43, 79], "sustain": True,
   "sources": ["knowledgebase/world_instruments_db.md (qanun, waveguide_required)", "reports/research_arabian_oudh.md (heterophony: qanun with tremolo)"]}))
w(P/"presets/instruments/darbuka.json", inst("darbuka",
  "The darbuka: the Khaleeji pulse. Played by synth:darbuka with doum on the deep centre and tak on the rim, separated bands, never muddy 400 Hz.",
  "instrument/2", "drum", 0.0, 2.2, 0.0, "struck_membrane", None,
  {"range": [36, 72], "sustain": False,
   "sources": ["knowledgebase/world_instruments_db.md (darbuka)", "reports/research_arabian_oudh.md (Doum 65-110 Hz, Tak 2.8-6 kHz)"]}))
w(P/"presets/instruments/strings_swell.json", inst("strings_swell",
  "Lush string pad: the luxury bed under the oud. GM string ensemble, slow swelling long notes, the room the perfume opens in.",
  "gm", "pad", -14.0, 3.4, 18.0, "bowed", "strings",
  {"sources": ["references/data/presets/instruments/ (GM fallback layer)", "reports/research_arabian_oudh.md (cinematic hybrid pressure)"]}))
w(P/"presets/instruments/oudh_choir.json", inst("oudh_choir",
  "Desert hum choir: silent-movie pharyngeal vowel without words. Vocal engine hum, a texture under the climax, never carrying the hook.",
  "vocal", "vocal", 20.0, 3.0, 22.0, "voice", None,
  {"sources": ["reports/research_arabian_oudh.md (desert vocal: sufiana hum)"]}))

w(P/"presets/spaces/oudh_room.json", {
  "name": "oudh_room",
  "character": "An Arabian majlis at golden hour: a warm wood-panelled room, short pre-delay, a soft 1.4s sandstone tail, open and intimate like the perfume bottle.",
  "room": {"rt60": 1.4, "pre_delay_ms": 14, "hf_decay": 0.5, "early_level": 0.35},
  "reflections": {"ground_delay_ms": 5.0, "ground_gain": 0.45, "ground_cutoff_hz": 4200,
    "lateral_delay_ms": 12.0, "lateral_gain": 0.5, "lateral_cutoff_hz": 3400,
    "reverb_decay_s": 1.9, "ceiling_delay_ms": 13.0, "ceiling_gain": 0.42,
    "rear_delay_ms": 20.0, "rear_gain": 0.4},
  "distance": {"ref_m": 1.5, "falloff": 0.18, "air_damping": 0.35, "min_cutoff_hz": 3400,
    "reverb_exponent": 0.6, "pre_delay_law": {"base_ms": 28.0, "per_m": 3.0, "max_ms": 28.0}},
  "binaural": {"bed": False, "spot": True},
  "sources": ["ESTIMATE: 1.4s majlis tail from the brief's intimate luxury room; no measured majlis IR found",
              "reports/research_arabian_oudh.md (desert vocal reverb 500 Hz-2.5 kHz band)"]})

w(P/"presets/mix/oudh_mix.json", {
  "name": "oudh_mix",
  "character": "A luxury perfume commercial mix: the oud hero sits forward and dry-ish, strings and choir bloom around it, darbuka pulse only in the last third, leave the 250-3800 Hz voice-over band free.",
  "carve_db": -4.0, "max_boost_db": 12.0,
  "note": "list only what differs from references/data/mix_defaults.json",
  "mastering": {"crest_floor_db": 8.0},
  "lead_carve": {"enabled": True, "from_intent": True}})

gate = json.load(open(P/"presets/gate/arabian_oudh_perfume.json"))
gate["character"] = ("A 60-second luxury perfume commercial in D Hijaz carried by the oud hero with ney, qanun, "
  "strings and choir over a majlis room, judged like a cinematic melodic piece with a groove under the climax.")
gate.setdefault("extends", "cinematic")
w(P/"presets/gate/arabian_oudh_perfume.json", gate)

# ---------- music helpers ----------
# D Hijaz semitones from root: D Eb F# G A Bb C D -> MIDI from 62 (D4)
def N(t, d, p, v): return {"t": float(t), "d": float(d), "p": int(p), "v": int(v)}
# dynamics arch across 88 beats
def arch(beat, lo=0.45, hi=1.0, floor=0.35):
    x = beat/88.0
    base = floor + (hi-floor)*(x**1.3)
    wob = 1.0 + 0.06*math.sin(beat*0.9) - 0.04*math.cos(beat*0.35)
    return base*wob

B0 = 62  # D4
# Hook motif in D Hijaz degrees: D - Eb - F# - G | A - Bb - A - G - F# - Eb - D
HOOK = [(0.0,2.0,0),(2.0,1.0,1),(3.0,1.0,4),(4.0,1.0,5),(5.0,1.5,7),(6.5,0.5,8),(7.0,1.0,7),(8.0,1.0,5),(9.0,1.0,4),(10.0,1.0,1),(11.0,2.5,0)]
ANSWER = [(0.0,1.5,0),(1.5,0.5,1),(2.0,1.0,4),(3.0,1.0,5),(4.0,2.0,7),(6.0,0.5,8),(6.5,1.5,7),(8.0,1.0,5),(9.0,1.0,4),(10.0,1.0,1),(11.0,3.0,0)]
# Qanun arpeggio pool per bar (D Hijaz chord tones)
QPOOL = [[0,7,12,13],[0,4,7,12],[0,5,7,10],[ -5,0,7,12],[0,1,4,7],[0,5,8,10]]
# String pad roots per 4 bars: D, D, C#? keep Hijaz-friendly: D, Eb(bII lift), D, D
PADROOTS = [50,50,51,50,50,50]

oud, ney, qanun, darbuka, pad, choir = [], [], [], [], [], []
bar = 4.0  # beats per bar

def add_hook(track, start_beat, mot, base, vel_scale=1.0, octv=0):
    for i,(dt,dd,deg) in enumerate(mot):
        # vary repeats: lift ornaments on later returns
        e = deg
        if i==len(mot)-1 and vel_scale>0.9: e = deg
        v = int(70*vel_scale*arch(start_beat+dt))
        v = max(30, min(110, v + random.randint(-8,8)))
        # phrase-arch velocity: swell into the long note, fall after
        if i==4: v = min(120, v+10)
        track.append(N(start_beat+dt, dd*0.96, base+e+12*octv, v))

def pad_notes(track, start_beat, bars, root, vel):
    # two-note dyad long notes, slight detune turn each bar
    for b in range(bars):
        t = start_beat + b*bar
        third = [1,4,5,8,10][b%5]
        for off, v in [(0, vel),(7, vel-5),(12, vel-8)]:
            track.append(N(t, 3.6, root+off, max(25, v + random.randint(-6,6))))
        track.append(N(t+2.0, 1.8, root+third, max(25, vel-10)))

def darbuka_cycle(track, start_beat, bars, density=1.0):
    for b in range(bars):
        t = start_beat + b*bar
        # doum on 0 and 2, tak on 1, 1.5, 3, 3.5 (Khaleeji-ish); vary per bar
        pat = [(0.0,36,75),(1.0,42,60),(1.5,42,52),(2.0,36,70),(3.0,42,62),(3.5,42,50)]
        if b%2==1: pat = [(0.0,36,72),(0.75,42,55),(1.0,42,62),(2.0,36,66),(2.5,42,54),(3.0,42,60),(3.5,42,58)]
        if density<0.6: pat = pat[:3]
        for dt,key,v in pat:
            track.append(N(t+dt, 0.22, key+12, int(v*arch(t+dt))))

def qanun_pool(track, start_beat, bars, octv=24):
    for b in range(bars):
        t = start_beat + b*bar
        pool = QPOOL[b%len(QPOOL)]
        # 4 eighth arpeggio notes, vary order
        idx = list(range(4)); random.shuffle(idx)
        for j,ix in enumerate(idx):
            deg = pool[ix%len(pool)]
            v = int(55*arch(t+j*0.5)) + random.randint(-10,10)
            track.append(N(t+j*0.5, 0.45, 50+deg+octv-24, max(25, min(110, v))))

# ---- build 22 bars = 88 beats ----
# Bars 1-2 (beats 0-8): oud solo hook + soft qanun gliss tail
add_hook(oud, 0, HOOK, B0, 0.85)
# bar 2 answer octave down for depth
add_hook(oud, 12, ANSWER, B0, 0.90)
ney.append(N(8.0, 3.5, B0+7, 60)); ney.append(N(8.0, 3.5, B0+12, 55))
# Bars 3-6 (12-28): oud hook returns varied, ney answers, qanun enters, pad enters beat 20
add_hook(oud, 28, HOOK, B0, 0.95)
add_hook(ney, 44, ANSWER, B0, 0.9)
ney.append(N(0.0,4.0, B0, 50))
ney2 = [n for n in ney]
ney = ney2
pad_notes(pad, 20, 4, 50, 55)
qanun_pool(qanun, 16, 3)
# heterophony: ney doubles oud hook at -12ms conceptually (timing humanize does it); notes same motif, different velocity
add_hook(ney, 28, HOOK, B0, 0.80)
# Bars 7-10 (28-44): ney hook, oud answers, darbuka enters
add_hook(ney, 60, HOOK, B0, 1.0)
add_hook(oud, 76, ANSWER, B0, 1.0)
darbuka_cycle(darbuka, 40, 4)
pad_notes(pad, 44, 4, 51, 62)
qanun_pool(qanun, 44, 4)
# Bars 11-14 (44-60): climax build: full oud, darbuka dense, choir hum enters
add_hook(oud, 60+0, HOOK, B0, 1.05)
# hmm overlap management: keep melodic flow, ensure sections align with plan
# Bars 15-17 choir long notes
for i,rt in enumerate([50,51,50]):
    t = 60+i*8
    choir.append(N(t, 7.5, rt+12, int(58*arch(t))))
    choir.append(N(t, 7.5, rt+19, int(52*arch(t))))
    choir.append(N(t, 7.5, rt+24, int(48*arch(t))))
# Bars 15-19 (60-80): oud climax hook in higher octave answer
add_hook(oud, 84-4, HOOK, B0, 1.05)  # near 80
darbuka_cycle(darbuka, 60, 5)
pad_notes(pad, 60, 5, 50, 68)
qanun_pool(qanun, 60, 5, octv=24)
# Bars 20-22 (80-88): button — oud final long D, strings tail
oud.append(N(80.0, 4.0, B0, 95))
oud.append(N(84.0, 3.8, B0+12, 70))
pad_notes(pad, 80, 2, 50, 60)

# ney long held notes filling
for t in [16, 24, 32, 40, 48, 56]:
    ney.append(N(float(t), 3.5, B0+[0,5,7,5,4,0][t//8 % 6], int(50*arch(t))))

for tr in (oud,ney,qanun,darbuka,pad,choir):
    tr.sort(key=lambda n: n["t"])

score = {
 "title": "Arabian Oudh Perfume",
 "bpm": 90.0, "ts": [4,4], "key": "D", "mode": "hijaz",
 "space": "oudh_room", "mix_preset": "oudh_mix", "piece_type": "arabian_oudh_perfume",
 "focus": "melody",
 "intent": {"emotions": ["mysterious","majestic"], "registers": ["cinematic"],
   "scenes": ["reveal","arrival"], "tensions": ["rising_line"], "avoid": ["tense","robotic"]},
 "mix_intent": {"hero": "oud", "support": ["ney","qanun"], "sits_under": ["voice-over"],
   "must_hear": ["oud in the first 2s", "oud hook return", "nothing masking 250-3800 Hz while VO speaks"],
   "leave_free_hz": [250, 3800]},
 "rubato": 0.0, "ritard": 0.0, "wander": 0.0,
 "master": {"profile": "default"},
 "output_targets": ["stereo"],
 "dynamics": [[0.0,0.35],[20.0,0.55],[40.0,0.75],[60.0,0.95],[80.0,0.85]],
 "plan": {"sections": [
   {"name": "Reveal", "start_bar": 1, "end_bar": 3, "start_s": 0.0, "end_s": 8.0, "energy": 0.3, "dyn": 0.35},
   {"name": "Approach", "start_bar": 3, "end_bar": 8, "start_s": 8.0, "end_s": 21.3, "energy": 0.55, "dyn": 0.6},
   {"name": "Desire", "start_bar": 8, "end_bar": 14, "start_s": 21.3, "end_s": 37.3, "energy": 0.75, "dyn": 0.8},
   {"name": "Climax", "start_bar": 14, "end_bar": 19, "start_s": 37.3, "end_s": 50.7, "energy": 1.0, "dyn": 1.0},
   {"name": "Button", "start_bar": 19, "end_bar": 22, "start_s": 50.7, "end_s": 58.7, "energy": 0.4, "dyn": 0.7}]},
 "tracks": [
   {"name": "oud", "instrument": "oud", "role": "melody", "notes": oud},
   {"name": "ney", "instrument": "ney", "role": "lead", "notes": ney},
   {"name": "qanun", "instrument": "qanun", "role": "chord", "notes": qanun},
   {"name": "darbuka", "instrument": "darbuka", "role": "drum", "notes": darbuka},
   {"name": "strings_swell", "instrument": "strings_swell", "role": "pad", "notes": pad},
   {"name": "oudh_choir", "instrument": "oudh_choir", "role": "vocal", "notes": choir},
 ]
}
w(P/"scores/oudh_score.json", score)
print("notes:", {t["name"]: len(t["notes"]) for t in score["tracks"]})
print("last beat:", max(n["t"]+n["d"] for t in score["tracks"] for n in t["notes"]))

#!/usr/bin/env python3
"""Write the notes for Tiger Night Chase: 40 bars of 7/8 at 140 BPM = 60.0 s.

Decisions live here (cells, accents, sections, placement); sound design lives in
presets/ and intent in direction/. Run from the project root:
  .venv/bin/python projects/tiger_night_chase/scripts/compose_tiger_night_chase.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
OUT = os.path.join(PROJECT, 'scores', 'tiger_night_chase_score.json')

BPM = 140
NUM, DEN = 7, 8
BAR = NUM * 4.0 / DEN          # 3.5 quarter-note beats
BEATS = 40 * BAR               # 140 beats = 60.0 s

# D phrygian pitch material: D Eb F G A Bb C
D2, C2, Bb1, A1, F2, Eb2, G2 = 38, 36, 34, 33, 41, 39, 43
D3, Eb3, F3, G3, A3, Bb3, C4, D4, Eb4, F4, G4 = 50, 51, 53, 55, 57, 58, 60, 62, 63, 65, 67
D5, Eb5, F5, A4, Bb4, C5 = 74, 75, 77, 69, 70, 72


def bt(bar, eighth=0.0):
    return (bar - 1) * BAR + eighth * 0.5


def n(t, d, p, v):
    return {"t": round(t, 4), "d": round(d, 4), "p": int(p), "v": int(round(v))}


# --------------------------------------------------------------- bass (the hero)
DM_CELLS = [
    [D2, D2, C2, D2, Bb1, D2, A1],
    [D2, C2, D2, D2, A1, D2, Bb1],
    [D2, D2, D2, Bb1, C2, A1, None],
    [D2, F2, C2, D2, Bb1, D2, A1],
    [D2, D2, A1, D2, C2, Bb1, None],
    [D2, Bb1, D2, A1, D2, C2, D2],
]
EB_CELLS = [
    [Eb2, Eb2, F2, Eb2, Bb1, Eb2, G2],
    [Eb2, F2, Eb2, Eb2, G2, Eb2, Bb1],
    [Eb2, Eb2, G2, F2, Eb2, Bb1, None],
]
C_CELLS = [[C2, C2, D2, C2, G2, C2, F2], [C2, D2, C2, G2, C2, F2, C2]]
F_CELLS = [[F2, F2, G2, F2, C4, F2, A1], [F2, G2, F2, F2, A1, F2, C4],
           [F2, F2, A1, G2, F2, C4, None]]
PIVOT = [Eb2, F2, Eb2, G2, Bb1, F2, G2]     # bar 16 pivots on G into Dm
DM_PIVOT = [G2, D2, C2, D2, Bb1, D2, A1]    # bar 17 answers the pivot

GROUPINGS = [[0, 2, 4], [0, 3, 5], [0, 2, 5], [0, 4, 6], [0, 3, 6]]


def bass_bar(bar, cell):
    groups = set(GROUPINGS[bar % len(GROUPINGS)])
    out = []
    for e in range(7):
        p = cell[e]
        if p is None:
            continue
        base = 98 if e in groups else 58
        wobble = ((bar * 7 + e * 5) % 11) - 5
        v = base + wobble + (6 if 20 <= bar <= 36 else 0)
        out.append(n(bt(bar, e), 0.5, p, max(30, min(112, v))))
    return out


bass = []
for bar in range(3, 9):                       # first snap: three notes, not the run
    cell = DM_CELLS[bar % len(DM_CELLS)]
    for e in (0, 2, 4):
        bass.append(n(bt(bar, e), 0.46, cell[e] or D2, 72 + (bar % 5) * 3))
# bar 12 turns toward Eb on a shared G, so the bII arrives by step, not by teleport
for bar in range(9, 12):
    bass += bass_bar(bar, DM_CELLS[bar % len(DM_CELLS)])
bass += bass_bar(12, [D2, D2, C2, D2, A1, C2, G2])
bass += bass_bar(13, [D2, Eb2, F2, Eb2, Bb1, Eb2, G2])   # D held over into the bII
for bar in range(14, 16):
    bass += bass_bar(bar, EB_CELLS[bar % len(EB_CELLS)])
bass += bass_bar(16, PIVOT)
bass += bass_bar(17, DM_PIVOT)
for bar in range(18, 21):
    bass += bass_bar(bar, DM_CELLS[(bar * 2) % len(DM_CELLS)])
for bar in (21, 22):
    bass += bass_bar(bar, DM_CELLS[(bar * 2) % len(DM_CELLS)])
# bar 23 is the written hole: no bass, no kit, no strings; the forest keeps sounding
bass.append(n(bt(24, 0), 2.6, D2, 96))        # one note, one player: the restart
bass += bass_bar(25, EB_CELLS[1])
bass += bass_bar(26, [Eb2, F2, Eb2, G2, Bb1, Eb2, D2])   # bar 26 leans into Dm
for bar in range(27, 31):
    bass += bass_bar(bar, DM_CELLS[(bar * 2) % len(DM_CELLS)])
for bar in (31, 32):
    bass += bass_bar(bar, EB_CELLS[(bar + 1) % len(EB_CELLS)])
for bar in (33, 34):
    bass += bass_bar(bar, F_CELLS[bar % len(F_CELLS)])
bass += bass_bar(35, EB_CELLS[1])
bass += bass_bar(36, [Eb2, F2, Eb2, G2, Bb1, G2, D2])   # bar 36 leans into D
for bar in (37, 38):                          # thinning: two notes per bar
    cell = DM_CELLS[bar % len(DM_CELLS)]
    bass.append(n(bt(bar, 0), 1.0, cell[0], 84))
    bass.append(n(bt(bar, 4), 1.2, cell[4] or D2, 66))
bass.append(n(bt(39, 0), 4.55, D2, 74))        # the bare D of the open fifth

# per-bar variation so no two bars are identical
by_bar = {}
for x in bass:
    by_bar.setdefault(int(x['t'] // BAR) + 1, []).append(x)
for bar in range(9, 39):
    notes = by_bar.get(bar) or []
    if not notes:
        continue
    if bar % 4 == 0:
        notes[-1]['p'] = min(57, notes[-1]['p'] + 12)      # one octave lift
    elif bar % 5 == 0:
        notes.append(n(bt(bar, 5), 0.4, notes[0]['p'], 54))  # a ghost eighth
    elif bar % 3 == 0:
        notes.pop()                                          # one rested eighth

# ------------------------------------------------------------------ hybrid pulse
P_CELLS = [
    [D4, C4, Bb3, A3, F4, D4, C4],
    [D4, D4, Bb3, C4, A3, D4, F4],
    [F4, D4, C4, Bb3, A3, C4, D4],
]
pulse = []
for bar in range(17, 21):
    for e in (0, 2, 4, 6):
        pulse.append(n(bt(bar, e), 0.4, P_CELLS[bar % 3][e], 61 + (6 if e == 0 else 0)))
for bar in (21, 22):
    for e in range(7):
        pulse.append(n(bt(bar, e), 0.36, P_CELLS[bar % 3][e], 73 if e in (0, 2, 4) else 56))
pulse.append(n(bt(24, 0), 2.4, D4, 78))
for bar in range(25, 37):
    cell = P_CELLS[bar % 3]
    for e in range(7):
        p = cell[e]
        if bar % 6 == 0 and e == 3:
            continue                                   # one rested eighth
        if bar % 7 == 0 and e == 6:
            p = min(72, p + 12)                        # an octave answer
        if bar % 4 == 0 and e == 2:
            p = min(72, p + 7)                         # a fifth answer
        pulse.append(n(bt(bar, e), 0.34, p,
                       (96 if e in (0, 2, 4) else 70) + ((bar + e) % 7) - 3))
for bar in (37, 38):
    pulse.append(n(bt(bar, 0), 1.0, D4, 72))
    pulse.append(n(bt(bar, 4), 1.4, C4, 60))

# ------------------------------------------------------------------------ pipa
pipa = []
snaps = [
    (1, 0, D5, 78), (2, 4, C5, 70), (3, 6, Bb4, 84), (5, 2, D5, 72),
    (6, 5, A4, 66), (8, 4, Bb4, 74),
    (9, 3, D5, 86), (11, 5, C5, 78), (13, 2, Eb5, 88), (15, 6, Bb4, 72),
    (17, 3, D5, 90), (19, 5, A4, 76),
    (21, 1, D5, 96), (21, 5, Eb5, 88), (22, 0, D5, 98), (22, 4, C5, 84),
    (24, 3, Bb4, 92),
    (25, 2, Eb5, 88), (26, 6, F5, 90),
]
for bar, e, p, v in snaps:
    pipa.append(n(bt(bar, e), 0.42, p, v))
    if v >= 84:
        pipa.append(n(bt(bar, e + 0.5), 0.3, p - 2, v - 18))

for bar in range(27, 37):
    cell = P_CELLS[bar % 3]
    for e in (0, 1, 2, 4, 5):
        pipa.append(n(bt(bar, e), 0.3, cell[e] + 12, 78 + (6 if e in (0, 4) else 0)))
for bar in (31, 35):
    for k in range(4):
        pipa.append(n(bt(bar, 3) + k * 0.17, 0.15, F5 if k % 2 else Eb5, 70 + k * 3))
for bar in (37, 38):
    pipa.append(n(bt(bar, 0), 0.8, Bb4, 62))
pipa.append(n(bt(39, 0), 1.5, A4, 56))

# ---------------------------------------------------------------- tremolo strings
CLUSTER = {
    'Dm': [D3, F3, A3], 'Dm_hi': [D3, A3, D4, F4], 'Eb': [D3, G3, Bb3, Eb4],
    'Eb_low': [Eb3, Bb3, Eb4, D4], 'Eb_hi': [Eb3, Bb3, Eb4, G4],
    'Eb_to_D': [Eb3, Bb3, D4, G4],
    'F': [F3, C4, A3], 'F_hi': [F3, A3, C4, F4],
    'D_open': [D3, A3], 'cluster': [D3, A3, Bb3, Eb4],
}
string_plan = [(1, 8, 'Dm', 46), (9, 12, 'Dm', 52), (13, 16, 'Eb', 58),
               (17, 20, 'Dm', 64), (21, 22, 'cluster', 88), (25, 26, 'Eb_low', 78),
               (27, 30, 'Dm_hi', 84), (31, 32, 'Eb_hi', 92), (33, 34, 'F_hi', 100),
               (35, 36, 'Eb_to_D', 90), (37, 38, 'D_open', 62)]
strings = []
for b0, b1, name, v in string_plan:
    dur = (b1 - b0 + 1) * BAR - 0.25
    for p in CLUSTER[name]:
        strings.append(n(bt(b0, 0), dur, p, v + ((p % 5) - 2)))
# the hole at 33.0 s: the band stops but the cluster keeps ringing through it, so the
# return to bar 24 is a common-tone arrival rather than a harmonic teleport
for p in CLUSTER['cluster']:
    strings.append(n(bt(23, 0), 2 * BAR - 0.25, p, 52 + (p % 5)))
strings.append(n(bt(39, 0), 7.0, D3, 62))
strings.append(n(bt(39, 0), 7.0, A3, 40))

# ------------------------------------------------------------------- braam hits
braam = [
    n(bt(9, 0), 1.6, D3, 82),      # the chase starts
    n(bt(24, 0), 3.2, D3, 85),    # the cluster after the pass
    n(bt(27, 0), 2.4, D3, 88),    # second wind
    n(bt(32, 0), 2.0, F3, 75),     # the rise to F
    n(bt(39, 0), 7.0, D3, 56),     # the open fifth
]

# ------------------------------------------------------------------------- kit
kit = []


def hit(bar, e, piece, v, d=0.3):
    kit.append({"t": round(bt(bar, e), 4), "d": d, "p": piece, "v": int(v)})


for bar in range(9, 23):
    groups = GROUPINGS[bar % len(GROUPINGS)]
    for e in groups:
        hit(bar, e, "taiko_don", 72 + ((bar + e) % 9) - 4, 0.42)
    for e in range(7):
        if bar % 5 == 2 and e == 3:
            continue
    if bar % 2 == 0:
        hit(bar, 6, "woodblock_high", 62 + (bar % 5), 0.14)
    if bar % 3 == 0:
        hit(bar, e, "shaker", 50 + ((bar * 3 + e) % 9), 0.16)
        hit(bar, 5, "tom_floor", 59 + (bar % 7), 0.24)
    if bar in (21, 22):
        hit(bar, 6, "tom_floor", 69, 0.3)
# bar 23: the kit stops with everything else
hit(24, 0, "taiko_don", 77, 0.6)
hit(24, 0, "tom_low", 62, 0.5)
for bar in range(25, 37):
    groups = GROUPINGS[(bar + 2) % len(GROUPINGS)]
    for e in groups:
        hit(bar, e, "taiko_don", (74 if e == 0 else 62) + ((bar * 5 + e) % 7), 0.36)
    for e in range(7):
        if (bar + e) % 5 == 0:
            continue
    if bar % 2:
        hit(bar, e, "shaker", 48 + ((bar * 5 + e) % 10), 0.15)
        hit(bar, 3, "tom_floor", 48 + (bar % 9), 0.22)
    if bar in (27, 31, 33, 35):
        hit(bar, 0, "ride", 74, 0.9)
    if bar == 36:
        for k, e in enumerate((3, 4, 5, 6)):
            hit(bar, e, "tom_mid" if k % 2 else "tom_floor", 78 + k * 4, 0.22)
# the last three bars are a heartbeat, not a groove
for bar in (37, 38, 39):
    hit(bar, 0, "kick", 88, 0.3)
    hit(bar, 1, "kick2", 62, 0.26)

# ------------------------------------------------------------------ environments
forest = [{"t": 0.0, "d": BEATS, "p": 60, "v": 100}]
tigers = [{"t": 0.0, "d": BEATS, "p": 60, "v": 100}]


score = {
    "title": "Tiger Night Chase",
    "bpm": float(BPM),
    "ts": [NUM, DEN],
    "key": "D",
    "mode": "phrygian",
    "seed": 1337,
    "humanize": "tight",
    "space": "tiger_night_chase_room",
    "mix_preset": "tiger_night_chase_mix",
    "piece_type": "tiger_night_chase",
    "focus": "groove",
    "intent": {
        "emotions": ["tense", "scary"],
        "registers": ["cinematic"],
        "scenes": ["chase", "dread"],
        "tensions": ["ostinato", "pedal", "cluster"],
        "avoid": ["triumphant", "calm", "joyful"],
    },
    "output_targets": ["stereo", "immersive_7_1_4"],
    "mix_intent": {
        "hero": "pursuit_bass",
        "support": ["pressure_pulse", "pursuit_kit"],
        "sits_under": [],
        "must_hear": ["the cell at bar 3", "the hole at 33.0 s",
                      "the doubled cell at 39.0 s", "the open fifth at 57.0 s"],
        "leave_free_hz": [],
    },
    "plan": {
        "sections": [
            {"name": "first snap", "start_bar": 1, "end_bar": 8, "start_s": 0.0, "end_s": 12.0, "energy": 0.28},
            {"name": "the pursuit", "start_bar": 9, "end_bar": 20, "start_s": 12.0, "end_s": 30.0, "energy": 0.62},
            {"name": "the pass", "start_bar": 21, "end_bar": 26, "start_s": 30.0, "end_s": 39.0, "energy": 0.92},
            {"name": "second wind", "start_bar": 27, "end_bar": 36, "start_s": 39.0, "end_s": 54.0, "energy": 1.0},
            {"name": "edge of the dark", "start_bar": 37, "end_bar": 40, "start_s": 54.0, "end_s": 60.0, "energy": 0.55},
        ]
    },
    "dynamics": [[0, 0.30], [21, 0.40], [42, 0.55], [56, 0.68], [73.5, 0.95],
                 [77.0, 0.40], [80.5, 0.95], [87, 1.0], [105, 1.0], [119, 0.82],
                 [133, 0.46], [140, 0.40]],
    "ritard": 0.0,
    "master": {"lufs": -15.0, "true_peak": -1.5, "tone": "neutral"},
    "tracks": [
        {"name": "pursuit_bass", "instrument": "pursuit_bass", "role": "bass", "notes": bass, "onset_fade_ms": 3.0,
         "spatial": {"azimuth": -30.0, "elevation": 0.0, "distance": 2.2}},
        {"name": "dread_strings", "instrument": "dread_strings", "role": "pad", "notes": strings, "onset_fade_ms": 4.0,
         "spatial": {"azimuth": 28.0, "elevation": 18.0, "distance": 3.6}},
        {"name": "paw_pipa", "instrument": "synth:pipa", "role": "arp", "notes": pipa, "onset_fade_ms": 6.0, "skip_sounding": False,
         "spatial": {"azimuth": 62.0, "elevation": 6.0, "distance": 3.0}},
        {"name": "pressure_pulse", "instrument": "hybrid:hybrid_pulse", "role": "ostinato", "notes": pulse, "onset_fade_ms": 4.0,
         "spatial": {"azimuth": -42.0, "elevation": 10.0, "distance": 3.2}},
        {"name": "braam_hits", "instrument": "hybrid:braam", "role": "fx", "notes": braam, "onset_fade_ms": 12.0,
         "spatial": {"azimuth": -60.0, "elevation": 0.0, "distance": 1.8}},
        {"name": "pursuit_kit", "instrument": "orchestral", "role": "drum", "notes": kit, "onset_fade_ms": 3.0,
         "spatial": {"azimuth": 0.0, "elevation": 0.0, "distance": 2.0}},
        {"name": "forest_bed", "instrument": "env:tiger_forest_night", "role": "environment",
         "notes": forest, "fade_in_s": 1.5, "fade_out_s": 2.0,
         "spatial": {"azimuth": 0.0, "elevation": 0.0, "distance": 1.5, "kind": "bed"}},
    ],
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w') as f:
    json.dump(score, f, indent=1)
print('wrote', OUT)
for t in score['tracks']:
    print(f"  {t['name']:16s} {len(t['notes']):4d} notes")

"""Writes projects/last_carriage/direction/notes.json: the tune, bass, chords, clock and heartbeat (sketch parts).
Composition only: every pitch here is a written decision; sound lives in presets."""
import json
import sys

PROJECT = sys.argv[1]
SEGS = [(7, 4, 4), (17, 7, 8), (2, 5, 4), (12, 7, 8), (1, 4, 4), (10, 4, 4), (3, 4, 4), (1, 7, 8), (1, 5, 4)]

bars = []          # (start_beat, length_beats, num, den)
b = 0.0
meter_plan = []
for n, num, den in SEGS:
    meter_plan.append({"at_beat": b, "num": num, "den": den})
    for _ in range(n):
        ln = num * 4 / den
        bars.append((b, ln, num, den))
        b += ln
TOTAL = b
assert len(bars) == 54 and TOTAL == 204.0

NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def midi(name):
    acc = 0
    base = name[0]
    rest = name[1:]
    while rest and rest[0] in '#b':
        acc += 1 if rest[0] == '#' else -1
        rest = rest[1:]
    return 12 * (int(rest) + 1) + NOTE[base] + acc


def name(m):
    names = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B']
    return f'{names[m % 12]}{m // 12 - 1}'


def fmt(x):
    return f'{x:g}'


def bar_at(beat):
    for i, (s, ln, _, _) in enumerate(bars):
        if s - 1e-9 <= beat < s + ln - 1e-9:
            return i + 1, beat - s
    raise ValueError(beat)


# ---------------------------------------------------------------- harmony per bar: (root for bass/ostinato, chord voicing)
CH = {
    'Dm': ('D', 'F4+A4+D5'), 'Bb': ('Bb', 'F4+Bb4+D5'), 'Gm': ('G', 'G4+Bb4+D5'), 'Eb': ('Eb', 'G4+Bb4+Eb5'),
    'A7b9': ('A', 'G4+C#5+Bb5'), 'C': ('C', 'G4+C5+E5'), 'DG#m': ('D', 'G#4+B4+D#5'),
}
harm = {}
def put(a, z, c):
    for k in range(a, z + 1):
        harm[k] = c
put(8, 11, 'Dm'); put(12, 13, 'Bb'); put(14, 15, 'Gm'); put(16, 17, 'Eb'); put(18, 19, 'A7b9')
put(20, 21, 'Dm'); put(22, 23, 'Bb'); put(24, 24, 'A7b9')
put(27, 28, 'Dm'); put(29, 30, 'Bb'); put(31, 32, 'C'); put(33, 34, 'Eb'); put(35, 38, 'A7b9')
put(40, 41, 'DG#m'); put(42, 43, 'Bb'); put(44, 45, 'Gm'); put(46, 47, 'Eb'); put(48, 49, 'A7b9')

# ostinato register: root in octave 2-3 inside D2..A3 lane, fifth below, flat-second above the root
OST_ROOT = {'D': 'D3', 'Bb': 'Bb2', 'G': 'G2', 'Eb': 'Eb3', 'A': 'A2', 'C': 'C3'}


def wiggle(i, k, amp=6):
    """a deterministic velocity drift so no two bars are identical"""
    return ((i * 7 + k * 13) % (2 * amp + 1)) - amp


parts = []
sections = [
    {"name": "The clock", "from_bar": 1, "to_bar": 7, "tension": 0.62, "devices": ["tritone_pedal"], "emotion": "scary",
     "why": "the wheel tick, a heartbeat and the dead's glass G#3 a tritone over the D pedal; nothing moves, everything waits"},
    {"name": "Breach and fight", "from_bar": 8, "to_bar": 24, "tension": 0.8, "devices": ["ostinato_odd_grouping", "minor_ninth_stack"],
     "emotion": "tense", "why": "7/8 engine against a clock that ignores the bar line; the call leans a semitone on the fifth; A7b9 turns"},
    {"name": "Lights out", "from_bar": 25, "to_bar": 26, "tension": 0.75, "devices": ["cluster_entry_staggered"], "emotion": "scary",
     "why": "5/4, near silence: D-Eb-E creeps in one voice at a time under the clock"},
    {"name": "The horde", "from_bar": 27, "to_bar": 38, "tension": 0.9, "devices": ["pedal", "minor_ninth_stack"], "emotion": "tense",
     "why": "chords climb over a held D (pedal point) while the voice climbs the call D, E, G; lands on A with the flat ninth held"},
    {"name": "Cut loose", "from_bar": 39, "to_bar": 39, "tension": 0.3, "devices": [], "emotion": "scary",
     "why": "the clock stops: the only bar without the train"},
    {"name": "Last stand", "from_bar": 40, "to_bar": 49, "tension": 0.85, "devices": ["polychord_tritone", "minor_ninth_stack"],
     "emotion": "determined", "why": "square 4/4 at last; the call at half speed over a D/G#m polychord, peak C6 at bar 47"},
    {"name": "Out of the tunnel", "from_bar": 50, "to_bar": 54, "tension": 0.85, "devices": ["semitone_cluster", "tritone_pedal"],
     "emotion": "scary", "why": "falls away to the clock, the bar stumbles 7/8 then 5/4, a last D-G#-Eb-A hit that does not resolve"},
]

# ---------------------------------------------------------------- rail clock: a double tick on every beat, absolute time
def clock_phrases(start, end, salt):
    out = []
    t = start
    k = 0
    while t < end - 1e-9:
        bar, off = bar_at(t)
        v1 = 92 + wiggle(k, salt, 8)
        v2 = 52 + wiggle(k + 3, salt, 7)
        hi = 'A5' if k % 2 == 0 else 'G#5'
        out.append({"bar": bar, "beat": round(off, 4), "notes": f"{hi}:0.25:{v1} {hi}:0.25:{v2}"})
        t += 1.0
        k += 1
    return out

clock = []
clock += clock_phrases(0.0, bars[38][0], 1)                 # bars 1-38, through every bar change
clock += clock_phrases(bars[39][0], TOTAL - 0.5, 2)         # restarts with the last stand, aligned to its bar
clock[0]['why'] = 'the train: front and rear axle over each rail joint, one per beat at 136 BPM, never on the bar line in 7/8'
parts.append({"name": "rail_clock", "role": "arp", "instrument": "rail_clock",
              "why": "the countdown is the vehicle: steady across every bar change, stops only at bar 39", "phrases": clock})

# ---------------------------------------------------------------- heartbeat: lub-dub every two beats
def heart(start, end, salt):
    out = []
    t = start
    k = 0
    while t < end - 1e-9:
        bar, off = bar_at(t)
        out.append({"bar": bar, "beat": round(off, 4), "notes": f"D2:0.25:{84 + wiggle(k, salt, 5)} D2:0.5:{62 + wiggle(k + 1, salt, 5)}"})
        t += 2.0
        k += 1
    return out

hb = heart(0.0, bars[7][0], 3) + heart(bars[24][0], bars[26][0], 4) + heart(bars[49][0], bars[53][0], 5)
hb[0]['why'] = 'the survivors, under everything when the music drops away'
parts.append({"name": "heartbeat", "role": "ostinato", "instrument": "heartbeat",
              "why": "the human pulse against the machine pulse; only where the music empties", "phrases": hb})

# ---------------------------------------------------------------- string engine: low strings ostinato
eng = []
for bi in range(8, 50):
    if bi not in harm:
        continue
    s, ln, num, den = bars[bi - 1]
    root = midi(OST_ROOT[CH[harm[bi]][0]])
    five = root - 5
    b2 = root + 1
    if num == 7:                                        # 2+2+3 eighths
        cell = [(root, 1), (five, 0), (root, 1), (five, 0), (root, 1), (b2, 0), (five, 0)]
    else:                                               # 4/4 as 3+3+2 accents
        cell = [(root, 1), (root, 0), (five, 0), (root, 1), (root, 0), (five, 0), (b2, 1), (five, 0)]
    toks = []
    sixteenths = 27 <= bi <= 38 or 46 <= bi <= 49        # the horde and the climb of the last stand double up
    for k, (p, acc) in enumerate(cell):
        v = (102 if acc else 74) + wiggle(bi, k, 5)
        if sixteenths:
            toks.append(f"{name(p)}:0.25:{v}:spiccato")
            toks.append(f"{name(p)}:0.25:{max(40, v - 22)}:spiccato")
        else:
            toks.append(f"{name(p)}:0.5:{v}:spiccato")
    eng.append({"bar": bi, "notes": " ".join(toks)})
eng[0]['why'] = 'the engine: root, fifth below and a flat second on the 2+2+3 cell, following the chord roots'
parts.append({"name": "string_engine", "role": "ostinato", "instrument": "string_engine",
              "track": {"sfz": {"library": "vsco2_ce", "instrument": "celli"}},
              "why": "the run that never stops from the breach to the end of the last stand", "phrases": eng})

# ---------------------------------------------------------------- sub bass: the one low-end owner
SUB = {'D': 'D1', 'Bb': 'Bb0', 'G': 'G1', 'Eb': 'Eb1', 'A': 'A1', 'C': 'C1'}
sub = []
def subnote(bar, note, beats, v):
    sub.append({"bar": bar, "notes": f"{note}:{fmt(beats)}:{v}"})
sub_len = lambda a, z: sum(bars[i - 1][1] for i in range(a, z + 1))
subnote(1, 'D1', sub_len(1, 7), 70)
bi = 8
while bi <= 49:
    if bi in harm:
        z = bi
        while z + 1 in harm and harm[z + 1] == harm[bi]:
            z += 1
        root = CH[harm[bi]][0]
        if 27 <= bi <= 34:
            root = 'D'                                          # the horde holds a D pedal under climbing chords
            z = min(z, 34)
            while z + 1 <= 34:
                z += 1
        subnote(bi, SUB[root], sub_len(bi, z) - 0.25, 88 if bi >= 40 else 80)
        bi = z + 1
    elif 25 <= bi <= 26:
        subnote(25, 'D1', sub_len(25, 26) - 0.25, 62)
        bi = 27
    else:
        bi += 1
subnote(50, 'D1', sub_len(50, 53), 92)
subnote(54, 'D1', 5, 112)
sub[0]['why'] = 'one owner under 80 Hz: pedal D in the calm, chord roots in the fight, D pedal in the horde'
parts.append({"name": "sub_bass", "role": "bass", "instrument": "sub_bass",
              "why": "the low end has one owner; low strings and brass stay above it", "phrases": sub})

# ---------------------------------------------------------------- high strings: the chords
hs = []
bi = 8
while bi <= 49:
    if bi in harm:
        z = bi
        while z + 1 in harm and harm[z + 1] == harm[bi]:
            z += 1
        v = 58 if bi < 27 else (70 if bi < 40 else 84)
        hs.append({"bar": bi, "notes": f"{CH[harm[bi]][1]}:{fmt(sub_len(bi, z) - 0.25)}:{v}:sustain", "cresc": [v - 10 + (bi % 3) * 2, v + 8]})
        bi = z + 1
    else:
        bi += 1
hs.append({"bar": 25, "device": "semitone_cluster", "root": "D4", "beats": 9.5, "v": 44, "cresc": [32, 60], "art": "tremolo", "stagger": 1.5,
           "why": "lights out: D-Eb-E entering one voice at a time"})
hs.append({"bar": 50, "notes": "D4+G#4+A4:2:118:marcato", "why": "out of the tunnel: the tritone and the semitone together"})
hs.append({"bar": 54, "notes": "D3+G#3+Eb4+A4:5:124:marcato", "why": "the last hit: nothing resolves"})
hs[0]['why'] = 'Dm, Bb, Gm, Eb, A with a flat ninth: away from home to the furthest chord and back to the turn, never landing'
parts.append({"name": "high_strings", "role": "pad", "instrument": "high_strings",
              "why": "the chords, high and held, out of the engine's register", "phrases": hs})

# ---------------------------------------------------------------- the tune: horns in the fight (7/8, 2+2+3)
horns = [
    (10, "D4:1:84 A4:1:92 Bb4:1.5:104", "the call: rising fifth then the semitone lean, short-short-long on 2+2+3"),
    (11, "A4:1:92 G4:0.5:84 F4:0.5:80 E4:1.5:88", "the answer lands open on the ninth"),
    (12, "D4:1:88 A4:1:96 Bb4:1.5:106", "the call again, now over Bb, where it is at home"),
    (13, "C5:1:98 Bb4:0.5:90 A4:0.5:86 F4:1.5:92", "a new answer that lands on a chord tone"),
    (14, "G4:1:96 D5:1:104 Eb5:1.5:112", "sequenced up a fourth over Gm: the lean is now a minor sixth"),
    (15, "D5:1:104 C5:0.5:96 Bb4:0.5:92 A4:1.5:98", "falls back"),
    (16, "G4:1:100 D5:1:108 Eb5:1.5:116", "the same notes over Eb: they resolve, a false hope"),
    (17, "r:2 D5:0.5:96 C5:0.5:92 Bb4:0.5:90", "a fragment, out of breath"),
    (18, "A3:1:96 E4:1:104 F4:1.5:112", "the twist: the call on A, its lean now the flat sixth over the flat ninth"),
    (19, "E4:1:100 D4:0.5:94 C#4:0.5:96 A3:1.5:102", "the leading note, refused"),
    (22, "D4:1:96 A4:1:104 Bb4:1.5:114", "the call once more, louder, over Bb"),
    (23, "Bb4:1:110 A4:2.5:104", "and stuck on the lean"),
]
parts.append({"name": "tune_horns", "role": "melody", "instrument": "tune_horns",
              "why": "the survivors' call in the fight", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in horns]})

# ---------------------------------------------------------------- the solo voice: the call sung, climbing (horde)
voice = [
    (28, "D4:1:78 A4:1:88 Bb4:1.5:100", "the first cry of the call"),
    (29, "A4:1:90 G4:0.5:82 F4:0.5:80 D4:1.5:86", "it lands home in the voice, not open"),
    (30, "r:2 A4:0.5:80 C5:0.5:86 D5:0.5:92", "a pickup that reaches up"),
    (31, "E4:1:88 B4:1:98 C5:1.5:108", "sequence one step up, over C"),
    (32, "B4:1:96 A4:0.5:90 G4:0.5:86 E4:1.5:92", "falls"),
    (33, "G4:1:96 D5:1:106 Eb5:1.5:116", "and up a fourth, over Eb: the climb D, E, G"),
    (34, "D5:1:108 C5:0.5:100 Bb4:0.5:96 G4:1.5:102", "falls"),
    (35, "A4:2:104 Bb4:1.5:114", "the lean held over the flat ninth"),
    (36, "A4:3.5:110", "a cry"),
    (37, "Bb4:3.5:118", "the semitone again, higher in pressure"),
    (38, "A4:3:100 r:0.5", "and breath before the cut"),
]
parts.append({"name": "tune_voice", "role": "vocal", "instrument": "tune_voice",
              "why": "the call becomes a human cry in the horde", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in voice]})

# ---------------------------------------------------------------- choir: the call at half speed, square (last stand)
choir = [
    (40, "D4:2:96 A4:2:102", "the call at half speed, square at last"), (41, "Bb4:4:110", "the lean, held: no longer afraid of it"),
    (42, "A4:2:100 G4:1:96 F4:1:94", "the answer"), (43, "D4:4:98", "home, briefly"),
    (44, "G4:2:104 D5:2:110", "up a fourth"), (45, "Eb5:4:116", "the lean over Gm"),
    (46, "Eb5:2:112 F5:2:118", "climbs on"), (47, "G5:4:124", "the peak of the choir, over Eb"),
    (48, "F5:2:116 E5:2:110", "falls over the A with flat ninth"), (49, "C#5:2:106 A4:2:100", "the leading note again, unanswered"),
]
parts.append({"name": "choir", "role": "vocal", "instrument": "choir",
              "why": "the last stand: the whole choir sings the survivors' call", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in choir]})

descant = [
    (40, "A5:4:96", "the solo voice over the choir, a held cry"), (41, "Bb5:2:104 A5:2:98", "the lean, up top"),
    (42, "F5:4:94", "below the peak"), (43, "D5:2:92 F5:2:98", "gathers"),
    (44, "G5:4:104", "climbs"), (45, "A5:2:108 Bb5:2:112", "and leans"),
    (46, "Bb5:4:114", "held"), (47, "C6:2:122 Bb5:2:116", "the peak of the cue: C6, once"),
    (48, "A5:4:110", "falls over A"), (49, "Bb5:2:112 A5:2:104", "the flat ninth cry, last time"),
]
parts.append({"name": "voice_descant", "role": "counter", "instrument": "voice_descant",
              "why": "the solo voice answers above the choir, never in its register", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in descant]})

# ---------------------------------------------------------------- the dead: one bowed glass note, a tritone over the D
glass = [
    {"bar": 2, "notes": "G#3:6:46:sustain", "cresc": [30, 62], "why": "the dead are in the next carriage: G#3 against the D pedal, no tune"},
    {"bar": 4, "beat": 2, "notes": "G#3:10:52:sustain", "cresc": [36, 74], "why": "again, longer, louder; the slide up is the preset's"},
    {"bar": 25, "notes": "G#3:9:50:sustain", "cresc": [40, 70], "why": "in the dark, they are close"},
    {"bar": 53, "notes": "G#3:3.5:60:sustain", "cresc": [48, 80], "why": "it is still aboard"},
    {"bar": 54, "beat": 1, "notes": "G#3:4:84:sustain", "cresc": [84, 60], "why": "the last sound of the cue: not over"},
]
parts.append({"name": "glass_cello", "role": "texture", "instrument": "glass_cello",
              "why": "the horde as a sound, not a melody (the Joker idea): one note a tritone from home", "phrases": glass})

doc = {
    "_what": "Last Carriage: the notes of every instrument (sketch parts first: tune, bass, chords, clock, heartbeat). Written by the composer; sound lives in presets.",
    "score": {"title": "Last Carriage", "bpm": 136, "ts": [4, 4], "meter_plan": meter_plan, "key": "D", "mode": "minor",
              "space": "last_carriage_room", "mix_preset": "last_carriage_mix", "piece_type": "last_carriage", "focus": "melody",
              "intent": {"emotions": ["tense", "scary", "determined"], "registers": ["cinematic"], "scenes": ["chase", "battle"],
                         "tensions": ["ostinato", "tritone", "pedal", "rising_line", "silence_before", "unresolved_dominant", "cluster"],
                         "avoid": ["joyful", "calm"],
                         "must_hear": ["the rail clock from the first second", "the horn call by 0:16", "the voice's cry at 0:44",
                                       "the choir's call at 1:03", "the glass note as the last sound"]},
              "mics": {"rig": "decca_tree_scoring", "why": "the orchestra and choir sit on a film scoring stage under a Decca tree with outriggers and section spots, as the plan says; the hybrids get their own spots, the electronic parts none"},
              "master": {"lufs": -14.0, "true_peak": -1.0, "tone": "theatrical"},
              "output_targets": ["stereo", "binaural"],
              "plan": {"sections": [{"name": n_, "start_s": a_, "end_s": b_} for n_, a_, b_ in [
                  ("The clock", 0.0, 12.35), ("Breach and fight", 12.35, 38.6), ("Lights out", 38.6, 43.01), ("The horde", 43.01, 61.54),
                  ("Cut loose", 61.54, 63.31), ("Last stand", 63.31, 80.96), ("Out of the tunnel", 80.96, 90.0)]]}},
    "sections": sections,
    "parts": parts,
}
json.dump(doc, open(f'{PROJECT}/direction/notes.json', 'w'), indent=1)
print('bars', len(bars), 'beats', TOTAL, 'parts', len(parts))

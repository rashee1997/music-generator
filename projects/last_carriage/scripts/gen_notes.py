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
put(8, 11, 'Dm'); put(12, 13, 'Bb'); put(14, 15, 'Gm'); put(16, 16, 'Eb'); put(17, 17, 'Gm'); put(18, 19, 'A7b9')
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
     "why": "the wheel tick, a heartbeat and the dead's glass G#4 a tritone over the D pedal; nothing moves, everything waits"},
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
     "emotion": "scary", "why": "falls away to the clock, the bar stumbles 7/8 on an A7 with a flat ninth, and the 5/4 bar lands one hard D minor hit; the dead glass slides back to G# under it: the sequel hook"},
]

# ---------------------------------------------------------------- rail clock: a double tick on every beat, absolute time
def clock_phrases(start, end, salt):
    out = []
    t = start
    k = 0
    while t < end - 1e-9:
        bar, off = bar_at(t)
        base = 80 if bar <= 7 else 92 if bar <= 24 else 68 if bar <= 26 else 98 if bar <= 38 else 94 if bar <= 49 else 78
        walk = wiggle(k // 3, salt + 5, 5) + wiggle(k, salt, 4)                  # drifts over a few beats, plus a jitter
        lean = 6 if abs(off) < 1e-6 else 0                                         # the first tick of a bar leans
        v1 = max(40, min(127, base + walk + lean))
        v2 = max(30, v1 - 18 - abs(wiggle(k + 3, salt, 7)))
        hi = 'A5' if k % 2 == 0 else 'G#5'
        out.append({"bar": bar, "beat": round(off, 4), "notes": f"{hi}:0.25:{v1} {hi}:0.25:{v2}"})
        t += 1.0
        k += 1
    return out

clock = []
clock += clock_phrases(0.0, bars[38][0], 1)                 # bars 1-38, through every bar change
clock += clock_phrases(bars[39][0], bars[53][0] + 0.5, 2)   # restarts with the last stand; its last tick is the final downbeat
clock[0]['why'] = 'the train: front and rear axle over each rail joint, one per beat at 136 BPM, never on the bar line in 7/8'
parts.append({"name": "rail_clock", "role": "arp", "instrument": "hybrid:lc_rail_clock",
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
parts.append({"name": "heartbeat", "role": "ostinato", "instrument": "hybrid:lc_heart_drum",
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
parts.append({"name": "string_engine", "role": "ostinato", "instrument": "lc_celli_engine",
              "why": "the run that never stops from the breach to the end of the last stand", "phrases": eng})

# ---------------------------------------------------------------- sub bass: the one low-end owner
SUB = {'D': 'D1', 'Bb': 'Bb1', 'G': 'G1', 'Eb': 'Eb1', 'A': 'A1', 'C': 'C1'}
sub = []
def subnote(bar, note, beats, v):
    sub.append({"bar": bar, "notes": f"{note}:{fmt(beats)}:{v}"})
sub_len = lambda a, z: sum(bars[i - 1][1] for i in range(a, z + 1))
subnote(1, 'D1', sub_len(1, 4) - 0.25, 84)                  # two bows: one 12 s note ran out of sample (845 ms hole)
subnote(5, 'D1', sub_len(5, 7) - 0.25, 84)
for bi in range(8, 50):
    if bi not in harm:
        continue
    root = 'D' if 27 <= bi <= 34 else CH[harm[bi]][0]          # the horde pulses a D pedal under climbing chords
    num = bars[bi - 1][2]
    if num == 7:                                                # 2+2+3 eighths: short, separated, the bite of the engine
        cell = [(0.75, 1), (0.75, 0), (1.25, 0)]
        gaps = [1.0, 1.0, 1.5]
    else:                                                       # 4/4 as 3+3+2 in the last stand
        cell = [(1.25, 1), (1.25, 0), (0.85, 0)]
        gaps = [1.5, 1.5, 1.0]
    toks = []
    for (d_, acc), g_ in zip(cell, gaps):
        v = (100 if acc else 82) + wiggle(bi, len(toks), 5) + (8 if bi >= 40 else 0)
        toks.append(f"{SUB[root]}:{fmt(d_)}:{min(127, v)}:spiccato")
        if g_ > d_:
            toks.append(f"r:{fmt(g_ - d_)}")
    sub.append({"bar": bi, "notes": " ".join(toks)})
subnote(50, 'D1', sub_len(50, 51) - 0.25, 92)
subnote(52, 'D1', sub_len(52, 52) - 0.25, 96)
subnote(53, 'A1', 3.25, 104)                                # the dominant under the 7/8 drive
subnote(54, 'D1', 4, 120)
sub[0]['why'] = 'one owner under 80 Hz: a held D in the calm; short spiccato roots on the 2+2+3 groups in the fight, a pulsed D pedal in the horde, 3+3+2 in the last stand (the producer heard the held bass smear the 7/8)'
parts.append({"name": "sub_bass", "role": "bass", "instrument": "lc_sub",
              "why": "the low end has one owner; low strings and brass stay above it", "phrases": sub})

# ---------------------------------------------------------------- high strings: the chords (top note voiced louder)
HORDE = {'Dm': 'F5+A5+D6', 'Bb': 'F5+Bb5+D6', 'C': 'E5+G5+C6', 'Eb': 'Eb5+G5+Bb5', 'A7b9': 'G5+Bb5+C#6'}
hs = []
def chord(bar, voicing, length, v, cr, art, why=None):
    ps = voicing.split('+')
    lo = {"bar": bar, "notes": f"{'+'.join(ps[:-1])}:{fmt(length)}:{v}:{art}", "cresc": [cr[0], cr[1]]}
    top = {"bar": bar, "notes": f"{ps[-1]}:{fmt(length)}:{min(127, v + 12)}:{art}", "cresc": [min(127, cr[0] + 12), min(127, cr[1] + 12)]}
    if why:
        lo['why'] = why
    hs.extend([lo, top])
bi = 8
while bi <= 38:
    if bi in harm:
        z = bi
        while z + 1 in harm and harm[z + 1] == harm[bi] and z + 1 <= 38:
            z += 1
        if bi < 27:
            v = 58
            chord(bi, CH[harm[bi]][1], sub_len(bi, z) - 0.25, v, [v - 10 + (bi % 3) * 2, v + 8], 'sustain')
        else:
            v = 72
            chord(bi, HORDE[harm[bi]], sub_len(bi, z) - 0.25, v, [v - 12 + (bi % 3) * 2, v + 10], 'tremolo')
        bi = z + 1
    else:
        bi += 1
hs[0]['why'] = 'Dm, Bb, Gm, Eb, A with a flat ninth: away from home to the furthest chord and back to the turn, never landing; the top voice sings over the rest'
hs[[i for i, h in enumerate(hs) if h['bar'] == 27][0]]['why'] = 'the horde: the chords an octave up in tremolo, clear of the solo voice (sketch note at 0:55)'
# last stand: the violins double the choir's line in unison (sketch note at 1:14), so the peak line is one line
CHOIR_LINE = [(40, "D4:2:96 A4:2:102"), (41, "Bb4:4:110"), (42, "A4:2:100 G4:1:96 F4:1:94"), (43, "D4:4:98"),
              (44, "G4:2:104 D5:2:110"), (45, "Eb5:4:116"), (46, "Eb5:2:112 F5:2:118"), (47, "G5:4:124"),
              (48, "F5:2:116 E5:2:110"), (49, "C#5:2:106 A4:1.75:100")]
for k, (b_, n_) in enumerate(CHOIR_LINE):
    ph = {"bar": b_, "notes": " ".join(t.replace(':' + t.split(':')[2], ':' + str(int(t.split(':')[2]) - 8)) + ':sustain' for t in n_.split())}
    if k == 0:
        ph['why'] = 'the violins double the choir in unison: the call is one line, not lost in the chords'
    hs.append(ph)
hs.append({"bar": 50, "notes": "D4+G#4:2:112:marcato", "why": "out of the tunnel: the tritone"})
hs.append({"bar": 50, "notes": "A4:2:124:marcato"})
hs.append({"bar": 53, "notes": "C#5+G5:3.25:70:tremolo", "cresc": [56, 116], "why": "the drive: A7 with a flat ninth, tremolo swelling into the hit"})
hs.append({"bar": 53, "notes": "Bb5:3.25:82:tremolo", "cresc": [68, 127]})
hs.append({"bar": 54, "notes": "D4+A4+F5:3:120:sustain", "why": "D minor at last, hard and short: they made it"})
hs.append({"bar": 54, "notes": "D6:3:127:sustain"})
parts.append({"name": "high_strings", "role": "pad", "instrument": "hybrid:lc_strings",
              "why": "the chords, high and held, out of the engine's register; the choir's line at the last stand", "phrases": hs})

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
horns += [
    (40, "G#4+B4+D#5:4:96", "the polychord: G# minor over the D, a tritone away"),
    (41, "G#4+B4+D#5:3.75:104", "held against the choir's Bb: the clash is the point"),
    (42, "D3+F3:4:84", "then low, under the choir: Bb"), (43, "D3+F3:3.75:80", "held"),
    (44, "D3+G3:4:88", "Gm"), (45, "D3+Bb3:3.75:92", "the third moves up"),
    (46, "Eb3+G3:4:96", "Eb"), (47, "Eb3+Bb3:3.75:102", "under the peak"),
    (48, "E3+G3:4:100", "A with its flat ninth above"), (49, "E3+G3+C#4:3.75:106", "the leading note in the brass too"),
    (53, "C#4+E4+G4:3.25:100", "the drive: the dominant, no third doubled"), (54, "F4+A4+D5:3:124", "the hit: D minor in the horns"),
]
parts.append({"name": "tune_horns", "role": "melody", "instrument": "hybrid:lc_brass",
              "why": "the survivors' call in the fight; the polychord and the low brass harmony at the last stand", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in horns]})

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
parts.append({"name": "tune_voice", "role": "vocal", "instrument": "lc_solo_voice",
              "why": "the call becomes a human cry in the horde", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in voice]})

# ---------------------------------------------------------------- choir: the call at half speed, square (last stand)
choir = [
    (40, "D4:2:96 A4:2:102", "the call at half speed, square at last"), (41, "Bb4:4:110", "the lean, held: no longer afraid of it"),
    (42, "A4:2:100 G4:1:96 F4:1:94", "the answer"), (43, "D4:4:98", "home, briefly"),
    (44, "G4:2:104 D5:2:110", "up a fourth"), (45, "Eb5:4:116", "the lean over Gm"),
    (46, "Eb5:2:112 F5:2:118", "climbs on"), (47, "G5:4:124", "the peak of the choir, over Eb"),
    (48, "F5:2:116 E5:2:110", "falls over the A with flat ninth"), (49, "C#5:2:106 A4:2:100", "the leading note again, unanswered"),
    (54, "D5:3:124", "answered at last: the whole choir on D"),
]
parts.append({"name": "choir", "role": "vocal", "instrument": "lc_choir",
              "why": "the last stand: the whole choir sings the survivors' call", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in choir]})

descant = [
    (40, "A5:4:96", "the solo voice over the choir, a held cry"), (41, "Bb5:2:104 A5:2:98", "the lean, up top"),
    (42, "F5:4:94", "below the peak"), (43, "D5:1:84 E5:1:90 F5:2:100", "gathers, with a pickup"),
    (44, "G5:4:104", "climbs"), (45, "A5:2:108 Bb5:2:112", "and leans"),
    (46, "Bb5:4:114", "held"), (47, "C6:3:124 Bb5:1:108", "the peak of the cue: C6, once, held"),
    (48, "A5:4:110", "falls over A"), (49, "Bb5:1.5:114 A5:0.5:96 A5:1.75:90", "the flat ninth cry, last time, falling away"),
]
parts.append({"name": "voice_descant", "role": "counter", "instrument": "lc_solo_descant",
              "why": "the solo voice answers above the choir, never in its register", "phrases": [{"bar": b_, "notes": n_, "why": w_} for b_, n_, w_ in descant]})

# ---------------------------------------------------------------- the dead: one bowed glass note, a tritone over the D
glass = [
    {"bar": 2, "notes": "G#4:6:46:sustain", "cresc": [30, 62], "why": "the dead are in the next carriage: G#3 against the D pedal, no tune"},
    {"bar": 4, "beat": 2, "notes": "G#4:10:52:sustain", "cresc": [36, 74], "why": "again, longer, louder; the slide up is the preset's"},
    {"bar": 25, "notes": "G#4:9:50:sustain", "cresc": [40, 70], "why": "in the dark, they are close"},
    {"bar": 53, "notes": "G#4:3.5:60:sustain", "cresc": [48, 80], "why": "it is still aboard"},
    {"bar": 54, "notes": "A4:2.5:88:sustain", "cresc": [88, 58], "why": "it resolves up a semitone into the D minor fifth"},
    {"bar": 54, "beat": 2, "notes": "G#4:2:50:sustain", "cresc": [36, 62], "why": "and slides back: the last sound of the cue, the sequel hook"},
]
parts.append({"name": "glass_cello", "role": "texture", "instrument": "hybrid:lc_glass_dead",
              "why": "the horde as a sound, not a melody (the Joker idea): one note a tritone from home", "phrases": glass})

# ================================================================ the rest of the orchestra
def P(bar, notes, why=None, beat=None, cresc=None, art=None):
    ph = {"bar": bar, "notes": notes}
    if beat:
        ph['beat'] = beat
    if cresc:
        ph['cresc'] = cresc
    if art:
        ph['art'] = art
    if why:
        ph['why'] = why
    return ph

# trombones: stabs at the turns, roots under the last stand
tb = [P(8, "D3+A3:1:116:marcato", "the breach: one stab with the BRAAM"),
      P(18, "A2+E3:1:110:marcato", "the twist"), P(19, "A2+G3:1:104:marcato", "the flat-ninth chord, the seventh in the bones"),
      P(24, "A2+G3:1.5:114:marcato", "into the dark"),
      P(27, "D3+A3:1:108:marcato", "the horde arrives"), P(31, "C3+G3:1:110:marcato", "up a step"),
      P(33, "Eb3+Bb3:1:114:marcato", "the furthest chord"), P(35, "A2+E3:1:118:marcato", "the turn"),
      P(40, "D3+A3:8:88:sustain", "the roots of the last stand, low", cresc=[80, 100]),
      P(42, "Bb2+F3:8:90:sustain", cresc=[82, 100]), P(44, "G2+D3:8:94:sustain", cresc=[86, 104]),
      P(46, "Eb3+Bb3:8:100:sustain", cresc=[92, 112]), P(48, "A2+E3:7.75:104:sustain", cresc=[96, 118]),
      P(50, "D3+G#3:1.5:120:marcato", "the tritone hit"),
      P(53, "A2+E3+G3:3.25:100:sustain", "the drive", cresc=[90, 122]), P(54, "D3+F3+A3:3:124:sustain", "the D minor hit")]
parts.append({"name": "trombones", "role": "bass", "instrument": "lc_trombones",
              "why": "stabs at the turning points, low roots under the last stand", "phrases": tb})

# tuba: the floor at the hits and the last stand (D2/Eb2 down, the rest an octave up, so the sub keeps under 80 Hz)
tu = [P(8, "D2:1.5:110:marcato", "the breach"), P(40, "D2:3.6:84:sustain", "the floor of the last stand", cresc=[78, 87]), P(41, "D2:3.6:87:sustain", cresc=[87, 96]),
      P(42, "Bb2:3.6:86:sustain", cresc=[80, 89]), P(43, "Bb2:3.6:89:sustain", cresc=[89, 98]), P(44, "G2:3.6:90:sustain", cresc=[84, 92]), P(45, "G2:3.6:92:sustain", cresc=[92, 100]),
      P(46, "Eb2:3.6:94:sustain", cresc=[88, 97]), P(47, "Eb2:3.6:97:sustain", cresc=[97, 106]), P(48, "A2:3.6:98:sustain", cresc=[92, 102]), P(49, "A2:3.6:102:sustain", cresc=[102, 112]),
      P(50, "D2:1.5:116:marcato", "the hit"),
      P(54, "D2:3:122:sustain", "the D minor hit: the tuba rests through the drive (its A1 fluttered and its A2 only doubled the trombones; both tripped stem.tick) and returns fresh on the hit")]
parts.append({"name": "tuba", "role": "bass", "instrument": "lc_tuba", "why": "weight at the hits and the last stand", "phrases": tu})

# BRAAM: real brass blasts on D3 at the three structural doors
br = [P(8, "D3:3.25:120:marcato", "the breach: the doors open"), P(40, "D3:3.75:124:marcato", "the last stand begins"),
      P(54, "D3:3:126:marcato", "out of the tunnel: the last door")]
parts.append({"name": "braam", "role": "fx", "instrument": "hybrid:lc_braam", "unpitched": False,
              "why": "the Inception blast, played by trombones and tuba with a lip-reed flare: three doors, no more", "phrases": br})

# impacts: the turning points
im = [P(8, "D2:3:122", "the breach"), P(25, "D2:4:104", "lights out"), P(40, "D2:4:124", "the last stand"),
      P(50, "D2:3:120", "out of the tunnel"), P(54, "D2:3:127", "the last hit")]
parts.append({"name": "impacts", "role": "fx", "instrument": "hybrid:lc_door_impact", "unpitched": True,
              "why": "five turning points marked by a membrane, a bass drum and a crash in one hit", "phrases": im})

# riser: strings that climb into the breach, swell through the A7b9 into the cut, and suck backwards at bar 39
ri = [P(6, "D5:7.75:30:tremolo", "into the breach: a tremolo that swells while the filter opens", cresc=[24, 112]),
      P(35, "A5:13.5:40:tremolo", "the horde's last turn: the top A swells over the voice's A, an octave above it, and stops dead", cresc=[30, 118])]
parts.append({"name": "riser", "role": "fx", "instrument": "hybrid:lc_riser", "why": "the endless rise, then dead air", "phrases": ri})

# drums: kick on the group starts, snare on the 3-group, brake drum metal; the square bar in the last stand
K, S, T, RL, BR, CR, GO = 36, 38, 37, 39, 68, 49, 46
def dbar(bar, hits):
    return P(bar, " ".join(f"{p}:{fmt(d)}:{v}" for p, d, v in hits))
dr = []
for bi_ in range(8, 25):
    hits = []
    if bi_ == 8:
        hits = [(K, 1, 120), (K, 1, 92), (S, 1.5, 100)]           # the impact hybrid carries the crash (a stacked crash clicks, M01)
    elif bi_ in (18, 19):
        hits = [(K, 1, 112), (RL, 1, 70 + (bi_ - 18) * 20), (f"{S}+{BR}", 1.5, 116)]
    elif bi_ == 24:
        hits = [(K, 0.5, 108), (RL, 2.5, 80)]
    else:
        v = 96 + wiggle(bi_, 1, 6)
        hits = [(K, 1, v), (T if bi_ % 2 else K, 1, 60 + wiggle(bi_, 2, 8) if bi_ % 2 else v - 8),
                (S, 0.5, 104 + wiggle(bi_, 3, 6)), (BR if bi_ % 3 == 0 else T, 0.5, 70 + wiggle(bi_, 4, 8)), (T, 0.5, 52 + wiggle(bi_, 5, 6))]
    dr.append(dbar(bi_, [(str(p), d, v) for p, d, v in hits]))
for bi_ in range(27, 39):
    v = 104 + wiggle(bi_, 6, 6)
    if bi_ == 38:
        hits = [(K, 0.5, v), (RL, 2.5, 96)]
    else:
        hits = [(K, 0.5, v), (T, 0.5, 64 + wiggle(bi_, 7, 8)), (K, 0.5, v - 6), (T, 0.5, 60),
                (f"{S}+{BR}" if bi_ % 2 else S, 0.5, 112), (K, 0.5, v - 10), (S, 0.5, 96 + wiggle(bi_, 8, 6))]
    dr.append(dbar(bi_, [(str(p), d, v_) for p, d, v_ in hits]))
for bi_ in range(40, 50):
    v = 110 + wiggle(bi_, 9, 5)
    first = f"{K}+{CR}" if bi_ in (44, 48) else str(K)        # bar 40: the impact's crash only
    if bi_ == 49:
        hits = [(first, 1, v), (S, 1, 108), (RL, 2, 118)]
    else:
        hits = [(first, 1.5, v), (K, 1.5, v - 8), (S, 0.5, 116), (T, 0.5, 62 + wiggle(bi_, 10, 8))]
    dr.append(dbar(bi_, [(str(p), d, v_) for p, d, v_ in hits]))
dr.append(dbar(50, [(str(K), 2, 122)]))
dr.append(dbar(51, [("34", 2, 80), ("34", 2, 86)]))
dr.append(dbar(52, [("34", 2, 90), ("34", 2, 96)]))
dr[-2]['why'] = 'the bass drum rubbed under the heartbeat: the train still rumbling as the music falls away, growing into the last hit'
dr.append(dbar(53, [("39+50", 3.25, 110)]))
dr[-1]['why'] = 'a suspended-cymbal swell into the last hit'
dr.append(dbar(54, [(str(K), 3, 118)]))                    # no crash (the impact has one) and no gong: its beating tail left a 30 ms hole in the fade
dr[0]['why'] = 'the fight: bass drum on the 2+2 group starts, snare on the 3, brake-drum metal every third bar; rolls at the twist'
parts.append({"name": "drums", "role": "drum", "instrument": "hybrid:lc_drums", "unpitched": True,
              "why": "recorded orchestral percussion on its drum-map keys", "phrases": dr})

# timpani: rolls into the doors, D and G# strokes on the fight's two-bar phrases
def roll(bar, note, beats_, lo, hi, why=None, beat=None):
    n = int(beats_ * 4)
    vs = [int(round(lo + (hi - lo) * (k / max(1, n - 1)) ** 1.6 + (5 if k % 2 == 0 else -5))) for k in range(n)]
    return P(bar, " ".join(f"{note}:0.25:{max(1, min(127, v))}" for v in vs), why, beat=beat)
tp = [roll(6, 'D2', 8, 30, 112, "the roll into the breach")]
for bi_ in range(8, 24, 2):
    tp.append(P(bi_, f"{'G#2' if bi_ in (18,) else 'D2'}:1:{100 + wiggle(bi_, 11, 6)} A2:1:{84 + wiggle(bi_, 12, 6)}"))
tp.append(roll(24, 'A2', 3.5, 50, 116, "into the dark"))
tp += [P(27, "D2:1:104 D2:1:90"), P(31, "C3:1:106 G2:1:92"), P(33, "Eb2:1:110 Bb2:1:96"), roll(35, 'A2', 14, 40, 120, "the long roll under the horde's last turn")]
tp += [P(bi_, f"{'G#2' if bi_ in (40, 41) else {42:'Bb2',43:'Bb2',44:'G2',45:'G2',46:'Eb2',47:'Eb2',48:'A2'}[bi_]}:1.5:{106 + wiggle(bi_, 13, 6)} D2:1.5:{94 + wiggle(bi_, 14, 6)}") for bi_ in range(40, 49)]
tp.append(roll(49, 'A2', 4, 70, 124, "into the tunnel mouth"))
tp.append(P(50, "D2:2:122"))
tp.append(roll(53, 'A2', 3.25, 50, 124, "the dominant roll into the last hit"))
tp.append(P(54, "D2:1:127 A2:0.5:110 D2:1.5:124", "D, A, D: the cadence struck"))
parts.append({"name": "timpani", "role": "drum", "instrument": "lc_timpani", "why": "rolls into the doors, the tritone stroke at the twist", "phrases": tp})

# low piano in the dark and at the last hits
lp = [P(25, "D1:9.5:76", "lights out: struck low octaves, the only low note in the dark"), P(25, "D2:9.5:88"),
      P(50, "D1:3.5:96", "out of the tunnel"), P(50, "D2:3.5:108"),
      P(54, "D1+D2:3:108", "the last hit, D minor at the bottom"), P(54, "A2:3:118")]
parts.append({"name": "low_piano", "role": "bass", "instrument": "hybrid:lc_piano_low", "why": "one struck instrument in the dark", "phrases": lp})

# breath: the lights-out cluster, moved from the strings
parts.append({"name": "breath", "role": "texture", "instrument": "hybrid:lc_breath_dark",
              "why": "breathing in the black carriage: D-Eb-E entering one breath at a time",
              "phrases": [{"bar": 25, "device": "semitone_cluster", "root": "D4", "beats": 9.5, "v": 50, "cresc": [34, 66], "art": "sustain_nv",
                           "stagger": 1.5, "why": "lights out: the cluster enters one voice at a time"}]})

# ---------------------------------------------------------------- dynamics: widen the written shapes of the lines and the bass
# (the gate measured them nearly flat: sd 8-11 on means of 86-107). Each velocity moves away from its part's mean by
# the factor, so every accent and every soft ending the phrases already have is kept and made larger.
import re as _re
def widen(part_name, k, lo=36, hi=127):
    part = next(p for p in parts if p['name'] == part_name)
    vs = [int(m) for ph in part['phrases'] for m in _re.findall(r':[^: ]+:(\d+)', ph.get('notes', ''))]
    mean = sum(vs) / len(vs)
    f = lambda v: max(lo, min(hi, int(round(mean + (v - mean) * k))))
    for ph in part['phrases']:
        if 'notes' in ph:
            ph['notes'] = _re.sub(r'(:[^: ]+:)(\d+)', lambda m: m.group(1) + str(f(int(m.group(2)))), ph['notes'])
        if 'cresc' in ph:
            ph['cresc'] = [f(v) for v in ph['cresc']]
for nm, k in (('tune_horns', 2.2), ('tune_voice', 1.9), ('choir', 2.3), ('sub_bass', 1.3), ('voice_descant', 1.6)):
    widen(nm, k)

# ---------------------------------------------------------------- the mix moves with the form (producer review of draft 4)
FIGHT = ["drums", "timpani", "trombones", "tune_horns", "high_strings", "string_engine", "sub_bass"]
AUTOMATION = {
    # the cut (bar 39) is dead air: the whole mix, reverb tails included, fades out in the last half-beat of bar 38
    "master": {"gain_db": [{"bar": 38, "beat": 3.0, "v": 0, "shape": "linear"}, {"bar": 38, "beat": 3.4, "v": -60, "shape": "step"},
                           {"bar": 39, "beat": 3.85, "v": 0}]},
    # the singer's climb (bars 34-38) gets 2.5 dB of room; her own reverb send is lower so she sits in front of the drums
    "tune_voice": {"send": [{"bar": 27, "v": 0.6, "shape": "step"}, {"bar": 39, "v": 0.6}]},
    # the last stand opens 4 dB under and grows to the peak; the choir steps back 2.5 dB while the descant takes C6
    "choir": {"gain_db": [{"bar": 40, "v": -4, "shape": "exp"}, {"bar": 46, "v": 0, "shape": "linear"}, {"bar": 46, "beat": 2, "v": -2.5, "shape": "step"},
                          {"bar": 48, "v": 0, "shape": "linear"}, {"bar": 49, "beat": 3, "v": 0, "shape": "exp"}, {"bar": 49, "beat": 3.9, "v": 0}],
              "send": [{"bar": 49, "beat": 2.5, "v": 1.0, "shape": "exp"}, {"bar": 49, "beat": 3.75, "v": 1.8, "shape": "step"}, {"bar": 51, "v": 1.0}]},
    "voice_descant": {"gain_db": [{"bar": 46, "v": 0, "shape": "linear"}, {"bar": 46, "beat": 2, "v": 1.5, "shape": "step"}, {"bar": 48, "v": 0}]},
    "high_strings": {"gain_db": [{"bar": 34, "v": 0, "shape": "linear"}, {"bar": 34, "beat": 1, "v": -2.5, "shape": "step"}, {"bar": 39, "v": 0, "shape": "step"},
                                 {"bar": 40, "v": -4, "shape": "exp"}, {"bar": 46, "v": 0}],
                     "send": [{"bar": 24, "v": 1.0, "shape": "linear"}, {"bar": 24, "beat": 2, "v": 0.3, "shape": "step"}, {"bar": 27, "v": 1.0, "shape": "step"},
                              {"bar": 49, "beat": 2.5, "v": 1.0, "shape": "exp"}, {"bar": 49, "beat": 3.75, "v": 1.8, "shape": "step"}, {"bar": 51, "v": 1.0}]},
    # lights out: the impact slams dry
    "impacts": {"send": [{"bar": 25, "v": 0.0, "shape": "step"}, {"bar": 26, "v": 1.0, "shape": "step"}]},
}
for nm_ in ("drums", "trombones", "timpani", "string_engine"):
    AUTOMATION[nm_] = {"gain_db": [{"bar": 34, "v": 0, "shape": "linear"}, {"bar": 34, "beat": 1, "v": -2.5, "shape": "step"}, {"bar": 39, "v": 0}],
                       "send": [{"bar": 24, "v": 1.0, "shape": "linear"}, {"bar": 24, "beat": 2, "v": 0.3, "shape": "step"}, {"bar": 27, "v": 1.0}]}
AUTOMATION["drums"]["gain_db"] += [{"bar": 40, "v": -3, "shape": "exp"}, {"bar": 44, "v": 0}]
AUTOMATION["tune_horns"] = {"send": [{"bar": 24, "v": 1.0, "shape": "linear"}, {"bar": 24, "beat": 2, "v": 0.3, "shape": "step"}, {"bar": 27, "v": 1.0, "shape": "step"},
                                     {"bar": 49, "beat": 2.5, "v": 1.0, "shape": "exp"}, {"bar": 49, "beat": 3.75, "v": 1.8, "shape": "step"}, {"bar": 51, "v": 1.0}]}

doc = {
    "_what": "Last Carriage: the notes of every instrument (sketch parts first: tune, bass, chords, clock, heartbeat). Written by the composer; sound lives in presets.",
    "score": {"title": "Last Carriage", "bpm": 136, "ts": [4, 4], "meter_plan": meter_plan, "key": "D", "mode": "minor",
              "space": "last_carriage_room", "mix_preset": "last_carriage_mix", "piece_type": "last_carriage", "focus": "melody",
              "intent": {"emotions": ["tense", "scary", "determined"], "registers": ["cinematic"], "scenes": ["chase", "battle"],
                         "tensions": ["ostinato", "tritone", "pedal", "rising_line", "silence_before", "unresolved_dominant", "cluster"],
                         "avoid": ["joyful"],
                         "must_hear": ["the rail clock from the first second", "the horn call by 0:16", "the voice's cry at 0:44",
                                       "the choir's call at 1:03", "the glass note as the last sound"]},
              "mics": {"rig": "decca_tree_scoring", "why": "the orchestra and choir sit on a film scoring stage under a Decca tree with outriggers and section spots, as the plan says; the hybrids get their own spots, the electronic parts none"},
              "master": {"lufs": -14.0, "true_peak": -1.5, "tone": "theatrical", "fade_out": 2.0},
              "output_targets": ["stereo", "binaural"],
              "automation": AUTOMATION,
              "sections_omitted": {"woodwinds": "no woodwind section: the only wind is the breath in the dark (a flute model on a recorded flute); the brief is metal, strings, brass and voices, and woodwind lines would sit in the register the solo voice needs"},
              "plan": {"sections": [{"name": n_, "start_s": a_, "end_s": b_} for n_, a_, b_ in [
                  ("The clock", 0.0, 12.35), ("Breach and fight", 12.35, 38.6), ("Lights out", 38.6, 43.01), ("The horde", 43.01, 61.54),
                  ("Cut loose", 61.54, 63.31), ("Last stand", 63.31, 80.96), ("Out of the tunnel", 80.96, 90.0)]]}},
    "sections": sections,
    "parts": parts,
}
json.dump(doc, open(f'{PROJECT}/direction/notes.json', 'w'), indent=1)
print('bars', len(bars), 'beats', TOTAL, 'parts', len(parts))

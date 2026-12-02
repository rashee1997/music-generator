#!/usr/bin/env python3
"""Corsair's Wake - write the score (notes only; sound lives in presets/).

76 bars of 6/8 (3 quarter-beats per bar), 228 beats, tempo climbing 152 -> 176.
The hook is a two-bar cell: A C B E | D C B A, answered by F E D C | B A G A.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, 'scores', 'corsairs_wake_score.json')

BARS = 76
BEATS_PER_BAR = 3
TEMPO = [(1, 152), (11, 158), (25, 162), (39, 166), (52, 170), (66, 176)]

# bar -> start beat and start second (the renderer ramps tempo linearly between points)
bar_beat = {b: (b - 1) * BEATS_PER_BAR for b in range(1, BARS + 2)}
TP = [((b - 1) * BEATS_PER_BAR, float(v)) for (b, v) in TEMPO]


def bpm_at(beat):
    if beat <= TP[0][0]:
        return TP[0][1]
    for (b0, v0), (b1, v1) in zip(TP, TP[1:]):
        if b0 <= beat <= b1:
            return v0 + (v1 - v0) * (beat - b0) / (b1 - b0)
    return TP[-1][1]


def sec_at(beat, step=0.02):
    s, b = 0.0, 0.0
    while b < beat - 1e-9:
        d = min(step, beat - b)
        s += d * 60.0 / bpm_at(b + d * 0.5)
        b += d
    return s


bar_sec = {b: sec_at(bar_beat[b]) for b in range(1, BARS + 2)}
END_SEC = sec_at(bar_beat[BARS + 1])

SECTIONS = [
    ('sails_up', 1, 10, 0.78),
    ('the_chase', 11, 24, 0.86),
    ('broadside', 25, 38, 0.94),
    ('the_kraken', 39, 51, 0.97),
    ('the_wake', 52, 65, 0.90),
    ('final_charge', 66, 76, 1.0),
]
HITS_BAR = [(11, 'the chase is sighted: drums and low brass enter together'),
            (25, 'broadside: the whole band lands on the downbeat'),
            (39, 'the kraken: the floor drops to an E-flat pedal and the choir opens'),
            (52, 'the wake: the theme returns augmented over the driving pulse'),
            (66, 'final charge: the theme is lifted a whole tone and every part plays'),
            (74, 'the last hit: the cue lands on E and does not resolve')]

MAJ, MIN = [0, 4, 7], [0, 3, 7]


def pcs(root, quality):
    iv = {'maj': MAJ, 'min': MIN, 'dom': [0, 4, 7, 10], 'min7': [0, 3, 7, 10],
          'dim': [0, 3, 6], 'sus': [0, 5, 7], 'add9': [0, 4, 7, 14], 'minadd9': [0, 3, 7, 14]}[quality]
    return [(root + i) for i in iv]


# one chord per bar: (root pitch class, quality)
PC = {'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'Eb': 3, 'E': 4, 'F': 5, 'F#': 6, 'Gb': 6,
      'G': 7, 'Ab': 8, 'A': 9, 'Bb': 10, 'B': 11}
PROG = []
PROG += [('D', 'min'), ('D', 'min'), ('Bb', 'maj'), ('C', 'maj'), ('D', 'min'), ('D', 'min'), ('Bb', 'maj'), ('C', 'maj'), ('D', 'min'), ('Bb', 'maj')]
PROG += [('D', 'min'), ('Bb', 'maj'), ('F', 'maj'), ('C', 'maj'), ('D', 'min'), ('Bb', 'maj'), ('F', 'maj'), ('C', 'maj'),
         ('Bb', 'maj'), ('C', 'maj'), ('D', 'min'), ('A', 'maj'), ('Bb', 'maj'), ('C', 'maj')]
PROG += [('F', 'maj'), ('C', 'maj'), ('D', 'min'), ('Bb', 'maj'), ('F', 'maj'), ('C', 'maj'), ('Bb', 'maj'), ('C', 'maj'),
         ('D', 'min'), ('Bb', 'maj'), ('F', 'maj'), ('C', 'maj'), ('Bb', 'maj'), ('C', 'maj')]
PROG += [('Eb', 'maj'), ('Eb', 'maj'), ('Eb', 'maj'), ('Eb', 'maj'), ('Eb', 'maj'), ('Eb', 'maj'), ('Bb', 'maj'), ('Bb', 'maj'),
         ('Eb', 'maj'), ('Eb', 'maj'), ('Db', 'maj'), ('Db', 'maj'), ('Eb', 'maj')]
PROG += [('G', 'min'), ('Eb', 'maj'), ('Bb', 'maj'), ('F', 'maj'), ('G', 'min'), ('Eb', 'maj'), ('A', 'maj'), ('A', 'maj'),
         ('D', 'min'), ('Bb', 'maj'), ('F', 'maj'), ('C', 'maj'), ('D', 'min'), ('Bb', 'maj')]
PROG += [('E', 'min'), ('C', 'maj'), ('G', 'maj'), ('D', 'maj'), ('E', 'min'), ('C', 'maj'), ('G', 'maj'), ('D', 'maj'),
         ('E', 'min'), ('C', 'maj'), ('B', 'maj')]
assert len(PROG) == BARS, (len(PROG), BARS)


def chord(b):
    root, q = PROG[b - 1]
    return PC[root], q


def bt(b, beat=0.0):
    return bar_beat[b] + beat


def add(tr, b, beat, d, p, v):
    tr.append(dict(t=round(bt(b, beat), 4), d=round(float(d), 4), p=int(p), v=round(float(v), 3)))


def trans(seq, semis):
    return [(t, d, p + semis, v) for (t, d, p, v) in seq]


# ---------------------------------------------------------------- the hook
CELL = [(0, 1.5, 69, 1.0), (1.5, 0.5, 72, 0.95), (2, 0.5, 71, 0.95), (2.5, 0.5, 76, 1.0),
        (3, 1.0, 74, 1.0), (4, 0.5, 72, 0.92), (4.5, 0.5, 71, 0.92), (5, 1.0, 69, 0.95)]
ANSWER = [(0, 1.5, 77, 1.0), (1.5, 0.5, 76, 0.95), (2, 0.5, 74, 0.95), (2.5, 0.5, 72, 0.92),
          (3, 1.0, 71, 0.95), (4, 0.5, 69, 0.9), (4.5, 0.5, 67, 0.9), (5, 1.0, 69, 0.95)]


def place(tr, bar, seq, vel=0.82):
    for item in seq:
        t, d, p = item[0], item[1], item[2]
        v = item[3] if len(item) > 3 else 1.0
        add(tr, bar, t, d, p, vel * v)


fiddle, horn, iron, bass = [], [], [], []
drum, tick, plate, bells, reed = [], [], [], [], []
choir, kraken, hurdy = [], [], []

# ---------------------------------------------------------------- section 1: sails up (bars 1-10)
place(fiddle, 1, [(t, d, p, 1.0) for (t, d, p, v) in CELL], 0.84)
place(fiddle, 3, [(t, d, p, 0.95) for (t, d, p, v) in ANSWER], 0.86)
place(fiddle, 5, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 12), 0.82)
place(fiddle, 7, [(t, d, p, 0.92) for (t, d, p, v) in ANSWER], 0.88)
place(fiddle, 9, [(0, 0.5, 74, 1.0), (0.5, 0.5, 76, 0.95), (1, 0.5, 77, 0.95), (1.5, 0.5, 79, 1.0),
                  (2, 0.5, 81, 1.0), (2.5, 0.5, 79, 0.9)], 0.9)
add(fiddle, 10, 0, 3, 81, 0.9)

# hurdy drone: root/fifth of the bar, held
for b in range(1, 11):
    root, q = chord(b)
    add(hurdy, b, 0, 2.9, root + 38, 0.62 if b < 5 else 0.7)   # ~D2-D3 register
    add(hurdy, b, 0, 2.9, root + 45, 0.5)

# bass ostinato
for b in range(1, 11):
    root, q = chord(b)
    base = root + 36
    while base > 45:
        base -= 12
    pattern = [(0, 0.5, base, 1.0), (0.5, 0.5, base, 0.8), (1, 0.5, base + 12, 0.85),
               (1.5, 0.5, base + 7, 0.9), (2, 0.5, base, 0.95), (2.5, 0.5, base + 7, 0.8)]
    for (t, d, p, v) in pattern:
        add(bass, b, t, d, p, 0.9 * v)

# war drum 6/8 + rigging ticks
for b in range(1, 11):
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.22, 36 if t in (0, 1.5) else 43, v * (0.95 if b % 4 else 1.0))
    if b % 2 == 1:
        add(tick, b, 1, 0.1, 79, 0.5)
        add(tick, b, 2.5, 0.1, 83, 0.45)


# choir: a distant whisper of the crew from bar 5, so the choir exists from the first section
for (b, p, v) in [(5, 72, 0.58), (8, 69, 0.6), (9, 74, 0.62)]:
    add(choir, b, 0, 6.0, p, v)

# ---------------------------------------------------------------- section 2: the chase (bars 11-24)
place(fiddle, 11, [(t, d, p, 1.0) for (t, d, p, v) in CELL], 0.9)
place(fiddle, 13, [(t, d, p, 0.98) for (t, d, p, v) in ANSWER], 0.92)
cell_starts = [74, 76, 77, 79]
for i, b in enumerate(range(15, 19)):
    for (t, d, p, v) in CELL[:4]:
        add(fiddle, b, t, d, cell_starts[i] + (p - 69), v)
    add(fiddle, b, 2.5, 0.5, cell_starts[i] + 12, 0.9)
place(fiddle, 19, [(t, d, p, 1.0) for (t, d, p, v) in CELL], 0.95)
place(fiddle, 21, [(t, d, p, 1.0) for (t, d, p, v) in ANSWER], 0.95)
for i, p in enumerate([74, 76, 77, 79, 81, 84]):
    add(fiddle, 23, i * 0.5, 0.45, p, 0.95)
add(fiddle, 24, 0, 3, 81, 0.98)

# horn: call in s1, then canon down an octave
place(horn, 5, [(0, 2, 57), (2, 1, 60)], 0.8)
place(horn, 6, [(0, 3, 62)], 0.82)
place(horn, 7, [(0, 1.5, 65), (1.5, 0.5, 64), (2, 1, 62)], 0.85)
place(horn, 8, [(0, 3, 57)], 0.8)
place(horn, 9, [(0, 3, 62)], 0.85)
place(horn, 10, [(0, 3, 57)], 0.8)
place(horn, 15, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -12), 0.86)
place(horn, 17, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -12), 0.88)
place(horn, 19, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -12), 0.9)
place(horn, 21, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -12), 0.9)
place(horn, 23, [(0, 1.5, 69), (1.5, 0.5, 71), (2, 1, 72)], 0.9)
add(horn, 24, 0, 3, 69, 0.92)

# choir enters at bar 15, two-bar chords
for b in range(15, 25, 2):
    root, q = chord(b)
    for k, p in enumerate([root + 48, root + 55, root + 60]):
        add(choir, b, 0, 5.8, p, 0.55 + 0.02 * (b - 15) + 0.05 * k)

for b in range(11, 25):
    root, q = chord(b)
    base = root + 36
    while base > 45:
        base -= 12
    pattern = [(0, 0.5, base, 1.0), (0.5, 0.5, base + 12, 0.85), (1, 0.5, base, 0.9),
               (1.5, 0.5, base + 7, 0.95), (2, 0.5, base, 0.9), (2.5, 0.5, base + 10, 0.85)]
    for (t, d, p, v) in pattern:
        add(bass, b, t, d, p, 0.95 * v)
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.2, 36 if t in (0, 1.5) else 43, v)
    if b % 2 == 1:
        add(tick, b, 1, 0.1, 79, 0.5)
        add(tick, b, 2.5, 0.1, 83, 0.45)
        add(tick, b, 0.5, 0.1, 81, 0.35)
add(plate, 11, 0, 5.5, 55, 0.7)
# bells: a high fifth on each two-bar turn
for b in range(13, 25, 4):
    root, q = chord(b)
    add(bells, b, 1, 0.4, root + 76 if root + 76 < 88 else root + 64, 0.5)

# low brass enters quietly under the opening and through the chase
for (b, beat, d, p, v) in [(1, 0, 5.8, 38, 0.55), (9, 0, 2.8, 38, 0.58), (10, 0, 2.8, 41, 0.6),
                           (11, 0, 2.8, 38, 0.62), (13, 0, 5.8, 38, 0.65), (23, 0, 2.8, 38, 0.72), (24, 0, 2.8, 45, 0.75)]:
    add(iron, b, beat, d, p, v)

# ---------------------------------------------------------------- section 3: broadside (bars 25-38)
place(fiddle, 25, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 3), 0.95)
place(fiddle, 27, trans([(t, d, p, 0.98) for (t, d, p, v) in ANSWER], 3), 0.95)
place(fiddle, 29, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 15), 0.92)
place(fiddle, 31, trans([(t, d, p, 0.95) for (t, d, p, v) in ANSWER], 15), 0.92)
seq = [77, 79, 81, 82]
for i, b in enumerate(range(33, 37)):
    for (t, d, p, v) in CELL[:4]:
        add(fiddle, b, t, d, seq[i] + (p - 69), v, )
    add(fiddle, b, 2.5, 0.5, seq[i] + 12, 0.92)
for i, p in enumerate([84, 82, 81, 79, 77, 76]):
    add(fiddle, 37, i * 0.5, 0.45, p, 0.95)
add(fiddle, 38, 0, 3, 72, 0.9)

place(horn, 25, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -9), 0.9)
place(horn, 27, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -9), 0.9)
place(horn, 29, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -9), 0.95)
place(horn, 31, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -9), 0.95)
place(horn, 33, [(0, 1, 65), (1, 0.5, 67), (1.5, 0.5, 69), (2, 1, 70)], 0.92)
place(horn, 34, [(0, 1, 69), (1, 0.5, 67), (1.5, 0.5, 65), (2, 1, 64)], 0.92)
place(horn, 35, [(0, 1, 65), (1, 0.5, 67), (1.5, 0.5, 69), (2, 1, 72)], 0.95)
place(horn, 36, [(0, 3, 70)], 0.95)
place(horn, 37, [(0, 1.5, 69), (1.5, 0.5, 67), (2, 1, 65)], 0.95)
add(horn, 38, 0, 3, 64, 0.92)

# low brass riff
for b in range(29, 39):
    root, q = chord(b)
    base = root + 36
    while base > 55:
        base -= 12
    hits = [(0, 1.0, base, 1.0), (1.5, 0.5, base + 7, 0.92), (2, 0.5, base + 12, 0.95), (2.5, 0.5, base, 0.88)]
    for (t, d, p, v) in hits:
        add(iron, b, t, d, p, v)

for b in range(25, 39):
    root, q = chord(b)
    for k, p in enumerate([root + 48, root + 55, root + 60]):
        if b % 2 == 1:
            add(choir, b, 0, 5.8, p, 0.7 + 0.04 * k)
    base = root + 36
    while base > 45:
        base -= 12
    pattern = [(0, 0.5, base, 1.0), (0.5, 0.5, base + 12, 0.9), (1, 0.5, base + 7, 0.9),
               (1.5, 0.5, base, 0.95), (2, 0.5, base + 12, 0.9), (2.5, 0.5, base + 10, 0.85)]
    for (t, d, p, v) in pattern:
        add(bass, b, t, d, p, 0.98 * v)
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.2, 36 if t in (0, 1.5) else 43, v)
    add(tick, b, 1, 0.1, 79, 0.5)
    add(tick, b, 2.5, 0.1, 83, 0.45)
add(plate, 25, 0, 5.5, 60, 0.85)
for b in range(25, 39, 2):
    root, q = chord(b)
    add(bells, b, 0.5, 0.4, root + 76 if root + 76 < 88 else root + 64, 0.55)

# chant reed descant
for (b, beat, d, p) in [(29, 0, 3, 77), (31, 0, 3, 81), (33, 0, 3, 84), (35, 0, 3, 82), (37, 0, 3, 81)]:
    add(reed, b, beat, d, p, 0.62)
add(reed, 38, 0, 3, 84, 0.6)

# ---------------------------------------------------------------- section 4: the kraken (bars 39-51)
add(kraken, 39, 0, 5.5, 51, 0.9)
for b in range(41, 47, 2):
    root, q = chord(b)
    for k, p in enumerate([root + 36, root + 43, root + 48]):
        add(kraken, b, 0, 5.8, p, 0.8 + 0.05 * k)
for b in range(47, 52):
    root, q = chord(b)
    add(kraken, b, 0, 2.9, root + 36, 0.85)
    add(kraken, b, 0, 2.9, root + 43, 0.7)

# low brass stabs on the Eb pedal
for b in range(39, 52):
    root, q = chord(b)
    base = root + 24
    while base > 46:
        base -= 12
    for (t, d, v) in [(0, 0.5, 1.0), (0.5, 0.5, 0.75), (1.5, 1.0, 0.9)]:
        add(iron, b, t, d, base if t != 1.5 else base + 6, v)

# bass: driving eighths on the pedal, then a rising figure
for b in range(39, 52):
    root, q = chord(b)
    base = root + 36
    while base > 43:
        base -= 12
    step = 0 if b < 47 else (b - 47)
    for i in range(6):
        p = base + ([0, 0, 7, 12, 0, 7][i]) + (step * (1 if i % 2 else 0))
        add(bass, b, i * 0.5, 0.5, p, 0.85 + 0.02 * i)

# drums: accelerating pattern
for b in range(39, 52):
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.2, 36 if t in (0, 1.5) else 43, v)
    if b >= 47:
        add(drum, b, 2.75, 0.12, 43, 0.7)
    add(tick, b, 1, 0.1, 79, 0.55)
    add(tick, b, 2.5, 0.1, 83, 0.5)
    if b % 2 == 0:
        add(tick, b, 0.5, 0.1, 81, 0.4)

# the crew keeps singing under the kraken (low, behind the glass choir)
for b in (39, 41, 43, 45, 47, 49):
    root, q = chord(b)
    add(choir, b, 0, 5.8, root + 48, 0.55)
    add(choir, b, 0, 5.8, root + 55, 0.5)

# horn: two long answers over the Eb pedal, so it does not drop out of the section
place(horn, 47, [(0, 2.5, 51), (2.5, 0.5, 58)], 0.68)
place(horn, 49, [(0, 2.5, 58), (2.5, 0.5, 59)], 0.72)
add(horn, 51, 0, 3, 59, 0.7)

# fiddle: rests, then augmented cell, then cluster rise
add(fiddle, 43, 0, 3, 75, 0.9)   # Eb5
add(fiddle, 44, 0, 3, 78, 0.9)   # Gb5
add(fiddle, 45, 0, 3, 77, 0.92)  # F5
add(fiddle, 46, 0, 3, 82, 0.95)  # Bb5
for b in range(47, 49):
    for i, p in enumerate([75, 78, 77, 82, 75, 78]):
        add(fiddle, b, i * 0.5, 0.45, p, 0.9 + 0.01 * i)
add(fiddle, 49, 0, 3, 82, 0.95)
add(fiddle, 50, 0, 3, 83, 0.98)  # B5 leading
add(fiddle, 51, 0, 3, 83, 0.9)

add(plate, 39, 0, 8.0, 50, 0.9)
add(plate, 46, 0, 5.5, 62, 0.8)

# ---------------------------------------------------------------- section 5: the wake (bars 52-65)
# augmented cell, one note per half-bar
for i, p in enumerate([74, 77, 76, 81]):
    add(fiddle, 52 + i // 2, (i % 2) * 1.5, 1.5, p, 0.95)
for i, p in enumerate([77, 76, 74, 72, 71, 69]):
    add(fiddle, 54 + i // 2, (i % 2) * 1.5, 1.5, p, 0.95)
# horn takes the theme, fiddle answers in its rests
place(horn, 56, [(t, d, p, 1.0) for (t, d, p, v) in CELL], 0.95)
for (t, d, p, v) in [(3, 0.5, 81, 0.9), (3.5, 0.5, 79, 0.9), (4, 0.5, 77, 0.9), (4.5, 0.5, 76, 0.9), (5, 1, 74, 0.9)]:
    add(fiddle, 57, t, d, p, v)
place(horn, 58, [(t, d, p, 1.0) for (t, d, p, v) in ANSWER], 0.95)
# G minor return, high
place(fiddle, 60, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 5), 0.95)
place(fiddle, 62, trans([(t, d, p, 0.95) for (t, d, p, v) in ANSWER], 5), 0.95)
place(horn, 60, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -7), 0.92)
place(horn, 62, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -7), 0.92)
for i, p in enumerate([81, 83, 84, 86, 88, 86]):
    add(fiddle, 64, i * 0.5, 0.45, p, 0.98)
add(fiddle, 65, 0, 3, 86, 1.0)

# iron riff returns
for b in range(60, 66):
    root, q = chord(b)
    base = root + 36
    while base > 55:
        base -= 12
    for (t, d, p, v) in [(0, 1.0, base, 1.0), (1.5, 0.5, base + 7, 0.92), (2, 0.5, base + 12, 0.95), (2.5, 0.5, base, 0.9)]:
        add(iron, b, t, d, p, v)

for b in range(52, 66):
    root, q = chord(b)
    if b % 2 == 0:
        for k, p in enumerate([root + 48, root + 55, root + 60]):
            add(choir, b, 0, 5.8, p, 0.78 + 0.04 * k)
    base = root + 36
    while base > 45:
        base -= 12
    for i, iv in enumerate([0, 12, 7, 0, 10, 7]):
        add(bass, b, i * 0.5, 0.5, base + iv, 0.95 if i % 3 == 0 else 0.85)
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.2, 36 if t in (0, 1.5) else 43, v)
    add(tick, b, 1, 0.1, 79, 0.5)
    add(tick, b, 2.5, 0.1, 83, 0.45)
add(plate, 52, 0, 6.0, 57, 0.8)
for (b, p) in [(54, 84), (58, 86), (62, 88), (64, 86)]:
    add(bells, b, 0.5, 0.4, p, 0.55)
for (b, p) in [(60, 79), (62, 83), (64, 86), (65, 88)]:
    add(reed, b, 0, 3, p, 0.66)

# ---------------------------------------------------------------- section 6: final charge (bars 66-76)
place(fiddle, 66, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 2), 0.98)
place(fiddle, 68, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], 2), 0.98)
place(fiddle, 70, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], 12), 0.95)
place(fiddle, 72, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], 12), 0.95)
# bar 73: everybody but the drums stops for one bar; the hit lands on 74
add(fiddle, 74, 0, 19, 76, 1.0)     # E5
add(fiddle, 74, 0, 19, 83, 1.0)     # B5

place(horn, 66, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -10), 0.98)
place(horn, 68, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -10), 0.98)
place(horn, 70, trans([(t, d, p, 1.0) for (t, d, p, v) in CELL], -10), 1.0)
place(horn, 72, trans([(t, d, p, 1.0) for (t, d, p, v) in ANSWER], -10), 1.0)
add(horn, 74, 0, 19, 64, 1.0)
add(horn, 74, 0, 19, 71, 1.0)

for b in range(66, 73):
    root, q = chord(b)
    base = root + 36
    while base > 55:
        base -= 12
    for (t, d, p, v) in [(0, 1.0, base, 1.0), (1.5, 0.5, base + 7, 0.95), (2, 0.5, base + 12, 1.0), (2.5, 0.5, base, 0.92)]:
        add(iron, b, t, d, p, v)
add(iron, 74, 0, 10, 40, 1.0)

for b in range(66, 73):
    root, q = chord(b)
    if b in (66, 68, 70, 72):
        for k, p in enumerate([root + 48, root + 55, root + 60]):
            add(choir, b, 0, 5.8, p, 0.88 + 0.03 * k)
    if b < 74:
        base = root + 36
        while base > 45:
            base -= 12
        for i, iv in enumerate([0, 12, 7, 0, 10, 12]):
            add(bass, b, i * 0.5, 0.5, base + iv, 1.0 if i % 3 == 0 else 0.9)
    for (t, v) in [(0, 1.0), (0.5, 0.62), (1, 0.70), (1.5, 0.92), (2, 0.70), (2.5, 0.82)]:
        add(drum, b, t, 0.2, 36 if t in (0, 1.5) else 43, v)
    add(tick, b, 1, 0.1, 79, 0.55)
    add(tick, b, 2.5, 0.1, 83, 0.5)
# the one-bar break: a drum roll into the last hit
for i, t in enumerate([0, 0.5, 1, 1.5, 2, 2.5]):
    add(drum, 73, t, 0.16, 43, 0.55 + 0.07 * i)
add(drum, 74, 0, 0.3, 36, 1.0)
add(tick, 74, 0, 0.1, 84, 0.7)

add(plate, 66, 0, 7.0, 54, 0.9)
add(plate, 74, 0, 19.0, 60, 1.0)
for k, p in enumerate([52, 59, 67]):
    add(choir, 74, 0, 19.0, p, 0.95)
for (b, p) in [(66, 88), (70, 86), (72, 88), (74, 84)]:
    add(bells, b, 0.5, 0.4, p, 0.6)
for (b, p) in [(66, 88), (70, 88), (74, 83)]:
    add(reed, b, 0, 6, p, 0.72)

# ---------------------------------------------------------------- tie the short gaps inside lines
def close_gaps(notes, hi=0.8, pad=0.06):
    notes.sort(key=lambda n: (n['t'], n['p']))
    for a, b in zip(notes, notes[1:]):
        if b['t'] <= a['t'] + 1e-6:
            continue
        gap = b['t'] - (a['t'] + a['d'])
        if 0.0 < gap <= hi:
            a['d'] = round(max(a['d'], b['t'] - a['t'] - pad), 4)


for _line in (fiddle, horn, iron):
    close_gaps(_line)

def overlap(notes, beats=0.28):
    notes.sort(key=lambda n: (n['t'], n['p']))
    for a, b in zip(notes, notes[1:]):
        if b['t'] > a['t'] + 1e-6 and b['t'] - a['t'] < a['d'] + 1.0:
            a['d'] = round(max(a['d'], b['t'] - a['t'] + beats), 4)

for _line in (fiddle,):
    overlap(_line)

# horn: a quiet held root through each section turn, so the section change is not a hard cut to silence
for (b, p) in [(24, 46), (38, 48), (51, 51), (65, 51)]:
    add(horn, b, 0, 3.0, p, 0.45)
iron.sort(key=lambda n: n['t'])

# ---------------------------------------------------------------- assemble
tracks = [
    dict(name='fiddle', instrument='synth:sea_fiddle', role='melody', notes=fiddle, gain_db=-1.0),
    dict(name='horn', instrument='synth:corsair_horn', role='counter', notes=horn),
    dict(name='iron', instrument='hybrid:iron_horn', role='ostinato', notes=iron),
    dict(name='bass', instrument='synth:bilge_bass', role='bass', notes=bass),
    dict(name='drum', instrument='synth:war_drum', role='drum', notes=drum),
    dict(name='ticks', instrument='synth:rigging_tick', role='drum', notes=tick, gain_db=-6.0),
    dict(name='plate', instrument='synth:storm_plate', role='fx', notes=plate, gain_db=-8.0),
    dict(name='bells', instrument='synth:tide_bells', role='arp', notes=bells, gain_db=-9.0),
    dict(name='reed', instrument='synth:chant_reed', role='texture', notes=reed, gain_db=-4.0),
    dict(name='choir', instrument='corsair_choir', role='pad', notes=choir, gain_db=-4.0),
    dict(name='kraken', instrument='hybrid:kraken_choir', role='pad', notes=kraken, gain_db=-5.0),
    dict(name='hurdy', instrument='synth:hurdy_drone', role='drone', notes=hurdy, gain_db=-7.0),
]

sections = []
for (name, b0, b1, e) in SECTIONS:
    sections.append(dict(name=name, role=('place' if b0 == 1 else 'build' if e < 0.95 else 'peak'),
                         energy=e, start_bar=b0, end_bar=b1,
                         start_s=round(bar_sec[b0], 3), end_s=round(bar_sec[b1] + BEATS_PER_BAR * 60.0 / 176.0 if b1 == BARS else bar_sec[b1 + 1], 3)))
# sections must not overlap: end_s of one = start_s of next
for i in range(len(sections) - 1):
    sections[i]['end_s'] = sections[i + 1]['start_s']
sections[-1]['end_s'] = 90.0

hits = []
for (b, why) in HITS_BAR:
    hits.append(dict(t=round(bar_sec[b], 3), kind='musical', sync='hard',
                     sound=why, why=why))

score = dict(
    title="Corsair's Wake", bpm=152, ts=[6, 8], seed=7713, humanize='natural',
    key='D', mode='dorian',
    tempo_points=[[bar_beat[b], float(t)] for (b, t) in TEMPO],
    dynamics=[[0, 0.80], [30, 0.88], [72, 0.95], [114, 0.99], [153, 0.90], [195, 1.0], [228, 1.0]],
    space='corsair_s_wake_room', mix_preset='corsair_s_wake_mix',
    output_targets=['stereo'],
    master=dict(lufs=-14.0, true_peak=-1.0, tone='theatrical', fade_out=4.5),
    piece_type='corsair_s_wake', focus='melody',
    intent=dict(emotions=['epic', 'adventure'],
                registers=['cinematic', 'hybrid'], scenes=['battle', 'build', 'chase'],
                tensions=['ostinato', 'pedal', 'tritone', 'rising_line', 'silence_before'],
                avoid=['calm', 'tender']),
    mix_intent=dict(hero='fiddle', leave_free_hz=[]),
    plan=dict(sections=sections),
    tracks=tracks,
)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(score, open(OUT, 'w'), indent=1)

print(f'wrote {OUT}')
print(f'end of music {END_SEC:.2f} s')
for s in sections:
    print(f"  {s['name']:<14} bars {s['start_bar']:>2}-{s['end_bar']:<2} {s['start_s']:>6.2f}-{s['end_s']:>6.2f} s  e={s['energy']}")
for h in hits:
    print(f"  hit {h['t']:>6.2f} s")
print('notes per track:', {t['name']: len(t['notes']) for t in tracks})

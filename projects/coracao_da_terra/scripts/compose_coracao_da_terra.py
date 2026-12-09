#!/usr/bin/env python3
"""Compose "Coracao da Terra" - a 90 s hybrid-orchestral adventure cue.

9/8 grouped 2+2+2+3 at 108 BPM: one bar is 4.5 quarter beats = 2.5 s, so 36 bars are
exactly 90.0 s. F# minor descends into an A-major gold chamber in bars 22-29 and comes
back to F# minor with a b2 for the trap. The compass cell is F#, C#, D (1-5-b6) and its
gold version is F#, C#, D# (1-5-natural-6).

Writes scores/coracao_da_terra_score.json and stamps the score's sha256 into the direction
sheet's predicted_gate_conflicts (they must be written before the first render).
"""
import hashlib
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAR = 4.5          # quarter beats in a 9/8 bar
BPM = 108.0
NBARS = 36
TOTAL_BEATS = NBARS * BAR          # 162.0
SECONDS = TOTAL_BEATS * 60.0 / BPM  # 90.0

SPACE = 'coracao_da_terra_room'

SPATIAL = {
    'bussola_quena': dict(azimuth=-8.0, elevation=6.0, distance=2.6),
    'corda_pulse': dict(azimuth=-34.0, elevation=4.0, distance=3.2),
    'abismo_low': dict(azimuth=0.0, elevation=-4.0, distance=1.6),
    'mata_strings': dict(azimuth=56.0, elevation=30.0, distance=4.0, binaural=True),
    'pedra_horn': dict(azimuth=14.0, elevation=8.0, distance=3.4),
    'metal_brass': dict(azimuth=-18.0, elevation=6.0, distance=2.8),
    'ouro_shimmer': dict(azimuth=82.0, elevation=24.0, distance=4.4),
    'golpe_hits': dict(azimuth=-58.0, elevation=0.0, distance=2.0),
    'kit_mata': dict(azimuth=0.0, elevation=0.0, distance=2.2),
    'mata_bed': dict(azimuth=0.0, elevation=0.0, distance=1.5),
}


def B(bar, beat=0.0):
    """Absolute quarter-beat position of bar (1-indexed) and beat inside the bar."""
    return (bar - 1) * BAR + beat


def N(t, d, p, v):
    pitch = p if isinstance(p, str) else int(p)
    return {'t': round(float(t), 3), 'd': round(float(d), 3), 'p': pitch,
            'v': int(max(1, min(127, round(v))))}


def phr(spec):
    """[(bar, beat, dur, pitch, vel), ...] -> note dicts."""
    return [N(B(b, off), d, p, v) for (b, off, d, p, v) in spec]


# ---------------------------------------------------------------- bussola_quena
# The compass cell, F#, C#, D, the D held across the 3-group. One breath flute.
QUENA = phr([
    # A boca verde: a breath, then the cell alone over an open fifth
    (2, 3.0, 0.5, 78, 30),
    (3, 0.0, 1.0, 78, 44), (3, 1.0, 1.0, 85, 49), (3, 2.0, 2.5, 86, 56),
    (4, 2.0, 0.5, 85, 42), (4, 2.5, 1.0, 86, 48),
    (5, 0.0, 1.0, 78, 52), (5, 1.0, 1.0, 85, 57), (5, 2.0, 2.4, 86, 62),
    (6, 0.0, 0.5, 86, 54), (6, 0.5, 0.5, 85, 57), (6, 1.0, 1.0, 81, 50),
    (7, 0.0, 2.0, 85, 58), (7, 2.0, 2.0, 81, 50),
    # A corda: the cell sequenced over F#m / D / Bm / E, octave down at the Bm
    (8, 0.0, 1.0, 78, 70), (8, 1.0, 1.0, 85, 74), (8, 2.0, 2.5, 86, 80),
    (9, 0.0, 1.0, 81, 68), (9, 1.0, 1.0, 86, 72), (9, 2.0, 2.5, 85, 77),
    (10, 0.0, 1.0, 66, 64), (10, 1.0, 1.0, 73, 69), (10, 2.0, 2.5, 74, 75),
    (11, 0.0, 1.0, 69, 63), (11, 1.0, 1.0, 74, 68), (11, 2.0, 2.5, 73, 72),
    (12, 0.0, 1.0, 76, 74), (12, 1.0, 1.0, 83, 78), (12, 2.0, 2.5, 85, 84),
    (13, 0.0, 1.0, 78, 82), (13, 1.0, 1.0, 85, 86), (13, 2.0, 2.5, 86, 92),
    (14, 0.0, 0.5, 81, 60), (14, 0.5, 0.5, 80, 56),
    (15, 0.0, 2.0, 85, 81), (15, 2.0, 2.0, 81, 70),
    # A goela de pedra: augmented, low, dying; the hole is bar 19
    (17, 0.0, 2.0, 66, 42), (17, 2.0, 2.0, 73, 46), (17, 4.0, 0.5, 74, 50),
    (18, 0.0, 3.0, 74, 54),
    (20, 0.0, 2.0, 74, 44), (20, 2.0, 2.0, 73, 38),
    # A camara de ouro: the cell with its sixth raised to D#
    (22, 0.0, 1.0, 81, 86), (22, 1.0, 1.0, 88, 90), (22, 2.0, 2.5, 90, 96),
    (23, 0.0, 1.0, 78, 82), (23, 1.0, 1.0, 85, 86), (23, 2.0, 2.5, 87, 92),
    (24, 0.0, 1.0, 83, 84), (24, 1.0, 1.0, 90, 88), (24, 2.0, 2.5, 88, 94),
    (25, 0.0, 1.0, 85, 82), (25, 1.0, 1.0, 80, 78), (25, 2.0, 2.5, 81, 86),
    (26, 0.0, 1.0, 86, 88), (26, 1.0, 1.0, 81, 84), (26, 2.0, 2.5, 83, 90),
    (27, 0.0, 1.0, 81, 92), (27, 1.0, 1.0, 88, 96), (27, 2.0, 2.5, 90, 101),
    (28, 0.0, 1.0, 80, 84), (28, 1.0, 1.0, 83, 88), (28, 2.0, 2.0, 85, 90),
    (29, 0.0, 3.0, 86, 86),
    # A armadilha: two notes of the cell, then the last statement before the door
    (32, 1.0, 0.5, 85, 84), (32, 1.5, 0.5, 86, 88),
    (34, 1.0, 1.0, 78, 78), (34, 2.0, 1.0, 85, 82), (34, 3.0, 5.0, 86, 86),
])

# ---------------------------------------------------------------- corda_pulse
# The rope: a plucked hybrid ostinato in eighths, 2+2+2+3, accents moving every bar.
BASE = [0, 0, 7, 0, 12, 7, 0, 7, 12]
VARIANTS = [
    (BASE, (0, 2, 4)),
    ([0, 0, 7, 0, 12, 5, 0, 7, 7], (2, 4, 6)),
    ([0, 0, 7, 12, 12, 7, 7, 7, 12], (0, 4, 6)),
    ([0, 12, 7, 0, 12, 7, 0, 5, 0], (1, 4, 6)),
]
ROOTS_S2 = {8: 54, 9: 50, 10: 59, 11: 52, 12: 54, 13: 50, 14: 59, 15: 52}
ROOTS_S5 = {30: 54, 31: 55, 32: 54, 33: 50, 34: 52}


def corda_notes():
    rng = random.Random(20261208)
    out = []
    for i, bar in enumerate(sorted(ROOTS_S2)):
        root = ROOTS_S2[bar]
        pat, accents = VARIANTS[i % len(VARIANTS)]
        energy = 0.5 + 0.06 * i
        for k, off in enumerate(pat):
            p = root + off
            if p > 71:
                p -= 12
            base = 46 + 32 * energy
            v = base + (16 if k in accents else -10) + rng.uniform(-4, 4)
            out.append(N(B(bar, k * 0.5), 0.42, p, v))
    # the cavern: two bars at half speed, low, with air around them
    for bar in (17, 20):
        for j, (off, p) in enumerate([(0.0, 54), (1.0, 61), (2.0, 54), (3.0, 66)]):
            out.append(N(B(bar, off), 0.85, p, 44 + j * 5))
    # the trap: compressed, chromatic, one bar then the bed
    for i, bar in enumerate(sorted(ROOTS_S5)):
        root = ROOTS_S5[bar]
        pat, accents = VARIANTS[(i + 1) % len(VARIANTS)]
        for k, off in enumerate(pat):
            if bar == 34 and k > 3:
                continue
            p = root + off
            if p > 71:
                p -= 12
            base = 74 + 10 * (i / 4.0)
            v = base + (14 if k in accents else -12) + rng.uniform(-3, 3)
            out.append(N(B(bar, k * 0.5), 0.4, p, v))
    return out


# ---------------------------------------------------------------- abismo_low
ABISMO = phr([
    (1, 0.0, 6.0, 42, 52),
    (3, 0.0, 4.4, 42, 56),
    (5, 0.0, 4.4, 42, 58),
    (6, 0.0, 4.4, 38, 60),
    (7, 0.0, 4.4, 37, 62),
    # A corda: chord roots, pedal implied by the pedal it keeps
    (8, 0.0, 2.9, 42, 68), (8, 3.0, 0.5, 49, 62), (9, 0.0, 2.9, 38, 66), (9, 3.0, 1.0, 45, 58),
    (10, 0.0, 1.9, 35, 70), (10, 2.0, 1.0, 42, 62), (11, 0.0, 2.9, 40, 68),
    (11, 3.0, 1.0, 47, 60), (12, 0.0, 3.9, 42, 74), (12, 4.0, 0.5, 45, 70), (13, 0.0, 2.9, 38, 72),
    (13, 3.0, 1.0, 45, 64), (14, 0.0, 1.9, 35, 76), (14, 2.0, 1.0, 42, 68),
    (15, 0.0, 2.9, 40, 74), (15, 3.0, 1.0, 47, 66),
    # A goela de pedra: sub weight, then a tritone
    (16, 0.0, 4.0, 30, 50), (17, 0.0, 3.9, 30, 42), (17, 4.0, 0.5, 42, 46),
    (18, 0.0, 4.4, 31, 58), (20, 0.0, 3.4, 30, 40), (20, 3.5, 0.5, 37, 46),
    (21, 0.0, 3.0, 37, 54),
    # A camara de ouro: A major floor
    (22, 0.0, 2.9, 33, 72), (22, 3.0, 1.0, 45, 66), (23, 0.0, 2.9, 40, 70),
    (23, 3.0, 1.0, 47, 62), (24, 0.0, 2.9, 42, 74), (24, 3.0, 1.0, 49, 66),
    (25, 0.0, 2.9, 38, 72), (25, 3.0, 1.0, 45, 64), (26, 0.0, 1.9, 33, 76),
    (26, 2.0, 1.0, 42, 70), (27, 0.0, 2.9, 40, 78), (27, 3.0, 1.0, 47, 70),
    (28, 0.0, 1.9, 38, 76), (28, 2.0, 1.0, 45, 72), (29, 0.0, 1.9, 40, 74),
    (29, 2.0, 1.0, 43, 68),
    # A armadilha: F# pedal, b2, then the door
    (30, 0.0, 1.9, 42, 84), (30, 2.0, 0.5, 45, 90), (31, 0.0, 1.9, 43, 90),
    (31, 2.0, 0.5, 46, 86), (32, 0.0, 2.0, 42, 82),
    (32, 2.0, 2.4, 45, 78),     (33, 0.0, 4.4, 38, 86), (34, 0.0, 1.9, 40, 70), (34, 2.0, 0.5, 45, 74),
    (35, 0.0, 4.5, 30, 98),
])

# ---------------------------------------------------------------- mata_strings
CHORDS = [
    # (bar, pitches, vel, dur)
    (4, [54, 61], 44, 4.2),
    (5, [54, 61, 69], 46, 4.2),
    (6, [54, 61, 62], 48, 4.2),
    (7, [54, 61], 42, 4.0),
    (8, [54, 57, 61], 46, 4.2),
    (9, [50, 57, 62], 44, 4.2),
    (10, [59, 62, 66], 48, 4.2),
    (11, [52, 59, 64], 50, 4.2),
    (12, [54, 57, 61], 54, 4.2),
    (13, [66, 69, 73], 58, 4.2),
    (14, [62, 66, 69], 56, 4.2),
    (15, [64, 68, 71], 62, 4.2),
    # cavern: cluster widens, then the tritone
    (16, [54, 55, 60], 32, 4.0),
    (17, [54, 55, 60, 66], 40, 4.2),
    (18, [55, 61, 62, 67], 52, 4.0),
    (20, [54, 55, 60], 38, 4.2),
    (21, [61, 67], 46, 3.0),
    # gold: A major, wide
    (22, [61, 69, 73], 66, 4.2),
    (23, [54, 57, 61], 62, 4.2),
    (24, [52, 56, 59], 64, 4.2),
    (25, [50, 54, 57], 62, 4.2),
    (26, [57, 61, 64], 70, 4.2),
    (27, [69, 73, 76], 76, 4.2),
    (28, [62, 66, 69], 72, 4.0),
    (29, [52, 59, 64], 68, 3.0),
    # trap
    (30, [54, 57, 61], 78, 4.2),
    (31, [67, 71, 74], 86, 4.2),
    (32, [54, 57, 61], 82, 4.2),
    (33, [50, 57, 62], 84, 4.2),
    (34, [52, 59, 64], 74, 2.2),
    (35, [66, 74], 72, 4.5),
]
STRINGS = [N(B(b, 0.0), d, p, v) for (b, ps, v, d) in CHORDS for p in ps]


def _bridge(notes, max_gap=2.0, extend=0.06):
    """An arco bass does not stop between its own notes: extend a sustain to the next onset so the
    stem has no digital holes inside a phrase (a written rest longer than max_gap is left alone)."""
    by_pitch = {}
    for n in notes:
        by_pitch.setdefault(n['p'], []).append(n)
    for seq in by_pitch.values():
        seq.sort(key=lambda n: n['t'])
        for a, b in zip(seq, seq[1:]):
            gap = b['t'] - (a['t'] + a['d'])
            if 0 < gap <= max_gap:
                a['d'] = round(b['t'] - a['t'] + extend, 3)
    return notes


ABISMO = _bridge(ABISMO)

# ---------------------------------------------------------------- pedra_horn
HORN = phr([
    (16, 0.0, 4.0, 54, 34),
    (17, 0.0, 4.2, 54, 38),
    (18, 0.0, 4.0, 55, 44), (18, 0.0, 4.0, 60, 40),
    (20, 0.0, 4.2, 50, 32),
    # gold: the theme, the cell with the raised sixth
    (22, 0.0, 2.0, 57, 70), (22, 2.0, 2.0, 64, 74), (22, 4.0, 0.5, 66, 78),
    (23, 0.0, 4.2, 66, 80),
    (24, 0.0, 2.0, 59, 74), (24, 2.0, 2.0, 66, 78), (24, 4.0, 0.5, 64, 80),
    (25, 0.0, 4.2, 64, 82),
    (26, 0.0, 2.0, 62, 78), (26, 2.0, 2.0, 57, 76), (26, 4.0, 0.5, 59, 80),
    (27, 0.0, 4.2, 59, 86), (27, 0.0, 4.2, 66, 82),
    (28, 0.0, 4.2, 64, 84),
    (29, 0.0, 3.0, 62, 80),
    # trap
    (30, 0.0, 4.2, 54, 66),
    (31, 0.0, 4.2, 55, 78), (31, 0.0, 4.2, 62, 72),
    (32, 0.0, 2.0, 54, 80), (32, 2.0, 2.0, 57, 76),
    (33, 0.0, 4.2, 50, 84),
    (34, 0.0, 2.0, 49, 74), (34, 2.0, 1.0, 52, 72),
    (35, 0.0, 4.5, 54, 104), (35, 0.0, 4.5, 62, 98),
])

# ---------------------------------------------------------------- metal_brass
BRASS = phr([
    (12, 0.0, 0.5, 52, 74),
    (13, 0.0, 0.5, 54, 82), (13, 2.0, 0.5, 66, 76),
    (14, 0.0, 0.5, 57, 74),
    (15, 0.0, 0.5, 49, 80),
    (18, 0.0, 4.0, 43, 58), (18, 0.0, 4.0, 48, 54),
    # gold: sustained weight under the horn
    (22, 0.0, 4.2, 45, 66), (22, 0.0, 4.2, 52, 62),
    (24, 0.0, 4.2, 59, 64), (24, 0.0, 4.2, 66, 60),
    (26, 0.0, 4.2, 50, 66), (26, 0.0, 4.2, 57, 62),
    (27, 0.0, 4.2, 45, 78), (27, 0.0, 4.2, 52, 74),
    (28, 0.0, 4.2, 52, 70), (28, 0.0, 4.2, 59, 66),
    (29, 0.0, 3.0, 50, 68), (29, 0.0, 3.0, 57, 64),
    # trap: the 2+2+2+3 grouping, hard tongue
    (30, 0.0, 0.5, 42, 92), (30, 1.0, 0.5, 42, 82), (30, 2.0, 0.5, 49, 88),
    (30, 3.0, 1.0, 54, 94),
    (31, 0.0, 0.5, 43, 100), (31, 1.0, 0.5, 43, 86), (31, 2.0, 0.5, 50, 94),
    (31, 3.0, 1.0, 55, 98),
    (32, 0.0, 0.5, 42, 90), (32, 2.0, 0.5, 54, 88), (32, 3.0, 1.0, 57, 92),
    (33, 0.0, 0.5, 42, 94), (33, 1.0, 0.5, 45, 84), (33, 2.0, 0.5, 50, 90),
    (33, 3.0, 1.0, 53, 96),
    (34, 0.0, 0.5, 40, 86), (34, 1.0, 0.5, 47, 80),
    (35, 0.0, 4.5, 42, 108), (35, 0.0, 4.5, 50, 102), (35, 0.0, 4.5, 59, 96),
])

# ---------------------------------------------------------------- ouro_shimmer
TRIADS = {  # pitch classes as MIDI in the 78-91 window
    22: [81, 85, 88],   # A
    23: [78, 81, 85],   # F#m
    24: [80, 83, 88],   # E
    25: [78, 81, 86],   # D
    26: [81, 85, 88],   # A
    27: [83, 88, 90],   # E with the added sixth above
    28: [78, 81, 86],   # D
    29: [80, 83, 88],   # E
}


def shimmer_notes():
    rng = random.Random(77)
    out = [N(B(6, 2.0), 0.5, 88, 26), N(B(15, 3.5), 0.5, 81, 30)]
    for i, bar in enumerate(sorted(TRIADS)):
        tones = TRIADS[bar]
        run = tones + [tones[0] + 12] + tones[::-1]
        start = i % 3
        for k in range(8):
            p = run[(start + k) % len(run)]
            if p > 91:
                p -= 12
            arch = 44 + 34 * (0.35 + 0.65 * (k / 7.0))
            out.append(N(B(bar, k * 0.5), 0.45, p, arch + rng.uniform(-3, 3)))
    # trap: shards, then one ping dying in the room
    out += phr([
        (30, 2.0, 0.5, 85, 62), (31, 3.0, 0.5, 88, 70), (32, 1.0, 0.5, 83, 58),
        (33, 2.0, 0.5, 86, 66), (35, 0.0, 0.5, 90, 40),
    ])
    return out


# ---------------------------------------------------------------- kit_mata
# a shaker that breathes instead of a machine-gun eighth grid: the same surface, different placements
SHAKER_S2 = [(0.0, 1.5, 2.5, 3.5), (0.0, 1.0, 2.0, 3.0, 4.0), (0.0, 1.5, 3.0),
             (0.0, 1.0, 2.5, 3.5), (0.0, 2.0, 3.0, 4.0), (0.0, 1.5, 2.5),
             (0.0, 1.0, 2.0, 3.5, 4.0), (0.0, 2.0, 3.0)]
SHAKER_S4 = [(0.0, 2.0, 3.5), (0.0, 1.5, 3.0), (0.0, 2.0, 4.0), (0.0, 1.0, 2.5, 3.5),
             (0.0, 2.0, 3.0), (0.0, 1.5, 3.5), (0.0, 2.5), (0.0, 1.0, 3.0)]
CAIXA = [(0.0,), (0.0, 1.5, 3.0), (0.0, 1.0, 2.5, 3.5), (0.0, 1.0, 2.0, 3.0)]


def kit_notes():
    rng = random.Random(4242)
    out = []
    # A boca verde: one shaker, one soft bombo, nothing else
    for k in (0.0, 1.5, 2.5, 3.5):
        out.append(N(B(5, k), 0.18, 'shaker', 24 + (6 if k == 0.0 else 0)))
    out.append(N(B(5, 0.0), 0.6, 'bombo', 46))
    for k in (0, 2, 4, 6):
        out.append(N(B(7, k * 0.5), 0.18, 'shaker', 26))
    # A corda: taiko on the grouping, surdo on the floor, shaker on the surface
    for i, bar in enumerate(range(8, 16)):
        groups = [0.0, 1.0, 2.0, 3.0]
        for j, off in enumerate(groups):
            accent = 70 + 12 * (i / 7.0) + (10 if j == i % 4 else 0)
            out.append(N(B(bar, off), 0.42, 'taiko_don', accent + rng.uniform(-3, 3)))
        out.append(N(B(bar, 0.0), 0.5, 'surdo', 64 + 8 * (i / 7.0)))
        for k in SHAKER_S2[i]:
            out.append(N(B(bar, k), 0.16, 'shaker', 30 + (7 if k == 0.0 else 0) + rng.uniform(-2, 2)))
        if i in (3, 7):
            out.append(N(B(bar, 4.0), 0.4, 'tom_floor', 62))
    # cavern: the fall, a heartbeat, the hole at bar 19
    out.append(N(B(16, 0.0), 1.2, 'crash', 96))
    out.append(N(B(16, 0.0), 1.0, 'bombo', 104))
    out.append(N(B(17, 0.0), 0.6, 'bombo', 52))
    out.append(N(B(17, 2.5), 0.6, 'bombo', 44))
    out.append(N(B(18, 3.0), 0.4, 'tom_floor', 58))
    out.append(N(B(18, 3.5), 0.4, 'tom_floor', 52))
    out.append(N(B(20, 0.0), 0.6, 'bombo', 46))
    out.append(N(B(20, 2.0), 0.6, 'bombo', 40))
    for k in (0, 2, 3, 5):
        out.append(N(B(21, k * 0.5), 0.16, 'shaker', 34))
    # gold: broad, not driving
    for i, bar in enumerate(range(22, 30)):
        out.append(N(B(bar, 0.0), 0.6, 'taiko_don', 84 + rng.uniform(-3, 3)))
        out.append(N(B(bar, 2.0), 0.5, 'taiko_don', 70 + rng.uniform(-3, 3)))
        out.append(N(B(bar, 0.0), 0.6, 'surdo', 78))
        for k in SHAKER_S4[i]:
            out.append(N(B(bar, k), 0.16, 'shaker', 28 + (6 if k == 0.0 else 0)))
        if i in (0, 5):
            out.append(N(B(bar, 0.0), 1.4, 'crash', 88))
    # trap: dense taiko, a caixa roll, the door
    for i, bar in enumerate(range(30, 34)):
        for j, off in enumerate([0.0, 1.0, 2.0, 3.0]):
            out.append(N(B(bar, off), 0.4, 'taiko_don', 96 + (8 if j == 0 else 0) + rng.uniform(-3, 3)))
        out.append(N(B(bar, 0.0), 0.5, 'surdo', 92))
        if i >= 1:
            for k in CAIXA[i]:
                out.append(N(B(bar, k), 0.14, 'caixa', 46 + (10 if k == 0.0 else 0)))
        if i == 3:
            out.append(N(B(bar, 4.0), 0.5, 'tom_floor', 74))
    out.append(N(B(30, 0.0), 1.4, 'crash', 104))
    out.append(N(B(34, 0.0), 0.8, 'bombo', 84))
    # the door
    out.append(N(B(35, 0.0), 1.6, 'crash', 110))
    out.append(N(B(35, 0.0), 1.2, 'taiko_don', 116))
    out.append(N(B(35, 0.0), 1.2, 'bombo', 112))
    return out


# ---------------------------------------------------------------- golpe_hits
GOLPE = phr([
    (16, 0.0, 2.0, 40, 108),
    (22, 0.0, 2.0, 42, 112),
    (30, 0.0, 2.0, 38, 110),
    (35, 0.0, 2.5, 40, 116),
])

SCORE = {
    'title': 'Coracao da Terra',
    'bpm': BPM,
    'ts': [9, 8],
    'key': 'F#',
    'mode': 'minor',
    'seed': 20261208,
    'humanize': 'natural',
    'space': SPACE,
    'mix_preset': 'coracao_da_terra_mix',
    'piece_type': 'coracao_da_terra',
    'focus': 'melody',
    'intent': {
        'emotions': ['adventure', 'epic', 'tense'],
        'registers': ['cinematic'],
        'scenes': ['reveal', 'chase', 'dread'],
        'tensions': ['ostinato', 'pedal', 'tritone'],
        'avoid': ['dreamy', 'playful'],
    },
    'output_targets': ['stereo'],
    'mix_intent': {
        'hero': 'bussola_quena',
        'support': ['pedra_horn', 'corda_pulse'],
        'sits_under': ['mata_strings', 'mata_bed'],
        'must_hear': [
            'the compass cell in its first three notes at 5.0 s',
            'the ostinato arriving under it at 17.5 s',
            'the bar of nothing at 45.0 s',
            'the raised sixth (D#) at 55.0 s',
            'the b6 over F# at 85.0 s',
        ],
        'leave_free_hz': [],
    },
    'plan': {
        'sections': [
            {'name': 'A boca verde', 'start_bar': 1, 'end_bar': 7,
             'start_s': 0.0, 'end_s': 17.5, 'energy': 0.18},
            {'name': 'A corda', 'start_bar': 8, 'end_bar': 15,
             'start_s': 17.5, 'end_s': 37.5, 'energy': 0.62},
            {'name': 'A goela de pedra', 'start_bar': 16, 'end_bar': 21,
             'start_s': 37.5, 'end_s': 52.5, 'energy': 0.38},
            {'name': 'A camara de ouro', 'start_bar': 22, 'end_bar': 29,
             'start_s': 52.5, 'end_s': 72.5, 'energy': 1.0},
            {'name': 'A armadilha', 'start_bar': 30, 'end_bar': 36,
             'start_s': 72.5, 'end_s': 90.0, 'energy': 0.85},
        ]
    },
    'dynamics': [
        [0.0, 0.18], [31.5, 0.24], [40.5, 0.35], [49.5, 0.55], [58.5, 0.62],
        [67.5, 0.45], [72.0, 0.6], [81.0, 0.2], [85.5, 0.3], [90.0, 0.42],
        [94.5, 0.6], [103.5, 0.85], [112.5, 0.95], [121.5, 1.0], [130.5, 0.92],
        [139.5, 1.0], [148.5, 0.35], [153.0, 0.55], [157.5, 1.0], [162.0, 0.8],
    ],
    'ritard': 0.0,
    'master': {'lufs': -14.0, 'true_peak': -1.5, 'tone': 'neutral'},
    'tracks': [
        {'name': 'mata_bed', 'instrument': 'env:coracao_canopy', 'role': 'environment',
         'fade_in_s': 2.5, 'fade_out_s': 3.0,
         'spatial': dict(SPATIAL['mata_bed'], space=SPACE, kind='bed'),
         'notes': [N(0.0, TOTAL_BEATS, 60, 100)]},
        {'name': 'abismo_low', 'instrument': 'abismo_low', 'role': 'bass',
         'spatial': dict(SPATIAL['abismo_low'], space=SPACE), 'onset_fade_ms': 4.0,
         'notes': ABISMO},
        {'name': 'mata_strings', 'instrument': 'mata_strings', 'role': 'pad',
         'spatial': dict(SPATIAL['mata_strings'], space=SPACE), 'onset_fade_ms': 8.0,
         'notes': STRINGS},
        {'name': 'corda_pulse', 'instrument': 'hybrid:corda_engine', 'role': 'ostinato',
         'spatial': dict(SPATIAL['corda_pulse'], space=SPACE), 'onset_fade_ms': 5.0,
         'notes': corda_notes()},
        {'name': 'bussola_quena', 'instrument': 'bussola_quena', 'role': 'melody',
         'spatial': dict(SPATIAL['bussola_quena'], space=SPACE), 'onset_fade_ms': 3.0,
         'notes': QUENA},
        {'name': 'pedra_horn', 'instrument': 'hybrid:pedra_horn', 'role': 'lead',
         'spatial': dict(SPATIAL['pedra_horn'], space=SPACE), 'onset_fade_ms': 8.0,
         'notes': HORN},
        {'name': 'metal_brass', 'instrument': 'metal_brass', 'role': 'chord',
         'spatial': dict(SPATIAL['metal_brass'], space=SPACE), 'onset_fade_ms': 5.0,
         'notes': BRASS},
        {'name': 'ouro_shimmer', 'instrument': 'hybrid:glass_celesta', 'role': 'arp',
         'spatial': dict(SPATIAL['ouro_shimmer'], space=SPACE), 'onset_fade_ms': 4.0,
         'notes': shimmer_notes()},
        {'name': 'kit_mata', 'instrument': 'orchestral', 'role': 'drum',
         'spatial': dict(SPATIAL['kit_mata'], space=SPACE), 'onset_fade_ms': 4.0,
         'notes': kit_notes()},
        {'name': 'golpe_hits', 'instrument': 'hybrid:trailer_impact', 'role': 'fx',
         'spatial': dict(SPATIAL['golpe_hits'], space=SPACE), 'onset_fade_ms': 4.0,
         'notes': GOLPE},
    ],
}


def main():
    for tr in SCORE['tracks']:
        tr['notes'].sort(key=lambda n: (n['t'], n['p'] if isinstance(n['p'], int) else 0))
    path = os.path.join(ROOT, 'scores', 'coracao_da_terra_score.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(SCORE, fh, indent=1)
        fh.write('\n')
    sha = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    sheet_path = os.path.join(ROOT, 'direction', 'direction_sheet.json')
    sheet = json.load(open(sheet_path, encoding='utf-8'))
    for c in sheet.get('predicted_gate_conflicts', []):
        c['score_sha256'] = sha
    with open(sheet_path, 'w', encoding='utf-8') as fh:
        json.dump(sheet, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    bars = sum(1 for _ in range(0))
    print(f'wrote {path}')
    print(f'sha256 {sha}')
    print(f'{len(SCORE["tracks"])} tracks, {sum(len(t["notes"]) for t in SCORE["tracks"])} notes, '
          f'{TOTAL_BEATS} beats = {SECONDS:.1f} s at {BPM} BPM in {SCORE["ts"][0]}/{SCORE["ts"][1]}')


if __name__ == '__main__':
    main()

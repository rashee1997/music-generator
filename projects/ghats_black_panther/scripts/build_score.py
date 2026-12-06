#!/usr/bin/env python3
"""build_score.py - writes the NOTES of "Karimpuli" (scores/karimpuli_score.json): music and ambience only.

Only note data lives here. Every sound is a preset (presets/instruments, hybrids, environments); placement is the track's `spatial`.

The clock (piece_data.py): 144 bpm, 4/4, a bar = 16 sixteenths = 1.667 s; 60 bars = 100.0 s of chase, then 12 bars of forest.
The twist is the GROUPING of a bar's 16 sixteenths: the accents (chenda open strokes, the bass drum, the brass, the cello's
leap) fall on the starts of the groups, and the groups change from bar to bar. No bar of the chase is the same twice.
After 100.0 s no instrument plays: the biome track is the only one that runs to 120 s.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import piece_data as P

rng = random.Random(2026)
BEATS_PER_S = P.BPM / 60.0
CHASE_END_BEAT = (P.CHASE_END_S + 3.5) * BEATS_PER_S      # 248.4: the last chord is let ring and decay into the forest (3.5 s), nothing else plays after 100.0 s


def b(sec):
    return round(sec * BEATS_PER_S, 4)


def note(t, d, p, v):
    return {'t': round(t, 4), 'd': round(d, 4), 'p': p if isinstance(p, str) else int(p), 'v': round(v, 3) if isinstance(v, float) else int(v)}


def fold(p, lo, hi):
    while p > hi:
        p -= 12
    while p < lo:
        p += 12
    return p


def jit(x, pct=0.06):
    return x * (1.0 + rng.uniform(-pct, pct))


GROUPS = {'A': [3, 3, 3, 3, 2, 2], 'B': [3, 3, 2, 3, 3, 2], 'C': [2, 2, 3, 3, 3, 3], 'D': [4, 4, 4, 4], 'E': [3, 3, 2, 2, 3, 3],
          'F': [2, 3, 3, 2, 3, 3], 'G': [3, 2, 3, 2, 3, 3], 'H': [5, 3, 5, 3], 'I': [3, 3, 3, 3, 4]}
assert all(sum(v) == 16 for v in GROUPS.values())


def starts_of(g):
    out, s = [], 0
    for n in GROUPS[g]:
        out.append(s)
        s += n
    return out


# ---- the bar table: mode and root for each of the 60 chase bars --------------------------------------------------------------
MODE = {}
for bar in range(1, 61):
    MODE[bar] = 'drive'
for bar in (1, 2):
    MODE[bar] = 'eyes'
for bar in (7, 20, 23, 35, 42, 47, 52, 56, 59):
    MODE[bar] = 'tutti'
for bar in (8, 18, 26, 40, 50):
    MODE[bar] = 'break'
for bar in (15, 24, 38):
    MODE[bar] = 'thin'
for bar in (10, 19, 28, 36, 44, 49, 54, 58):
    MODE[bar] = 'climb'
for bar in P.HIT_BARS:
    MODE[bar] = 'hit'
for bar in range(30, 35):
    MODE[bar] = 'hide'
MODE[60] = 'final'

ROOT = {}
for lo, hi, r in ((1, 6, 0), (7, 9, 0), (10, 10, 1), (11, 11, 0), (12, 15, 3), (16, 17, 5), (18, 18, 1), (19, 21, 0), (22, 22, 1), (23, 23, 0),
                  (24, 24, 1), (25, 26, 0), (27, 27, 1), (28, 34, 0), (35, 36, 5), (37, 37, 3), (38, 39, 5), (40, 40, 3), (41, 42, 5), (43, 43, 8), (44, 44, 5),
                  (45, 45, 0), (46, 46, 1), (47, 47, 5), (48, 48, 8), (49, 49, 10), (50, 50, 8), (51, 52, 5), (53, 53, 8), (54, 54, 10), (55, 55, 0), (56, 57, 1), (58, 58, 3),
                  (59, 60, 0)):
    for bar in range(lo, hi + 1):
        ROOT[bar] = r
assert set(ROOT) == set(range(1, 61))

# groupings: a cycle with no bar the same as the one before it or the one before that; the stop-time and hide bars choose their own
CYCLE = ['A', 'B', 'C', 'E', 'F', 'G', 'I', 'H', 'D']
GRP = {}
prev = []
k = 0
for bar in range(1, 61):
    if MODE[bar] in ('eyes',):
        GRP[bar] = 'D'
        continue
    for _ in range(len(CYCLE)):
        g = CYCLE[(k + (bar // 5)) % len(CYCLE)]
        k += 1
        if g not in prev[-2:]:
            break
    GRP[bar] = g
    prev.append(g)
for bar in P.HIT_BARS:
    GRP[bar] = 'D'
GRP[60] = 'D'

tracks = []


def add(name, instrument, role, notes, sp, **extra):
    notes = [n for n in notes if n['t'] < CHASE_END_BEAT or name == 'ghats_night']
    tr = {'name': name, 'instrument': instrument, 'role': role, 'notes': sorted(notes, key=lambda n: n['t'])}
    tr['spatial'] = dict(sp, kind=sp.get('kind', 'spot'), binaural=True)
    tr.update(extra)
    tracks.append(tr)


def traj(*keys, doppler=1.0, role='mover'):
    return {'spatial_role': role, 'doppler_strength': doppler,
            'keyframes': [dict(zip(('t_s', 'azimuth', 'elevation', 'distance'), k)) for k in keys]}


def clip_end(t, d):                      # a note never rings past the stop at 100.0 s
    return max(0.05, min(d, CHASE_END_BEAT - 0.1 - t))


orch = {n: [] for n in ('basses_sus', 'basses_spic', 'cellos_spic', 'cellos_trem', 'violins_spic', 'violins_trem', 'solo_spic', 'solo_trem',
                        'horns_sus', 'horns_stac', 'trombones_stac', 'trombones_sus', 'tuba_stac', 'tuba_sus', 'snare', 'bass_drum')}
uru, vee, sub, braam, vt = [], [], [], [], []

MOTIF = {11: (0, [0, 1, 0, 5]), 21: (0, [0, 1, 0, 5]), 29: (0, [0, -2, 0, -5]), 45: (3, [0, 1, 0, 5]), 55: (12, [0, 1, 0, 5])}
MOTIF_AT = [(1.0, 0.4), (1.5, 0.4), (2.0, 0.9), (3.0, 0.9)]          # (beat in the bar, length in beats): long-short-short-long reads as a call

for bar in range(1, 61):
    t0 = (bar - 1) * 4.0
    mode, g, r = MODE[bar], GRP[bar], ROOT[bar]
    gs = starts_of(g)
    root = 38 + r                                                   # D2 and up
    swell = 0.8 + 0.25 * min(1.0, bar / 40.0)                       # the engine pushes as the chase goes on
    sixt = lambda s: t0 + s * 0.25

    # ---- chenda uruttu: the star ---------------------------------------------------------------------------------------
    if mode in ('drive', 'tutti', 'climb', 'break'):
        for s in range(16):
            if s in gs:
                uru.append(note(sixt(s), 0.2, 70, min(127, int(jit(108 * swell + (8 if mode == 'tutti' else 0), 0.05)))))
            else:
                stroke = 66 if (s - gs[max(i for i, x in enumerate(gs) if x <= s)]) == 1 else 62
                uru.append(note(sixt(s), 0.2, stroke, int(jit((78 if stroke == 66 else 56) * swell, 0.08))))
        if bar % 2 == 0 or mode == 'break':                          # a roll across the last beat, into the next turn
            for k2 in range(8):
                tt = t0 + 3.0 + k2 * 0.125
                uru.append(note(tt, 0.1, 66, int(52 + 60 * (k2 / 7.0) ** 1.6 + (5 if k2 % 2 == 0 else -5))))
            uru = [n for n in uru if not (n['p'] in (62, 66, 70) and t0 + 3.0 - 1e-6 <= n['t'] < t0 + 4.0 - 1e-6 and n['d'] == 0.2)]
    elif mode == 'thin':
        for s in gs:
            uru.append(note(sixt(s), 0.2, 70, int(jit(96, 0.05))))
    elif mode == 'hit':
        uru.append(note(t0, 0.2, 70, 127))
        for k2 in range(8):
            uru.append(note(t0 + 3.0 + k2 * 0.125, 0.1, 66, int(54 + 66 * (k2 / 7.0) ** 1.6 + (5 if k2 % 2 == 0 else -5))))
    elif mode == 'hide':
        for s in rng.sample(range(16), 3):
            uru.append(note(sixt(s), 0.2, 62, int(jit(46, 0.15))))
        if bar == 34:
            for k2 in range(16):
                uru.append(note(t0 + 2.0 + k2 * 0.125, 0.1, 66, int(46 + 60 * (k2 / 15.0) ** 1.6 + (4 if k2 % 2 == 0 else -4))))
    elif mode == 'eyes' and bar == 2:
        for s, v in ((0, 30), (6, 40), (10, 48), (13, 56)):
            uru.append(note(sixt(s), 0.2, 62, v))
    elif mode == 'final':
        for s in range(8):
            uru.append(note(sixt(s), 0.2, 70 if s in (0, 3, 6) else 66, 120 if s in (0, 3, 6) else 84))
        uru.append(note(sixt(4), 0.2, 70, 127))
        for k2 in range(8):
            uru.append(note(t0 + 2.0 + k2 * 0.125, 0.1, 66, int(86 + 36 * (k2 / 7.0) ** 1.6 + (4 if k2 % 2 == 0 else -4))))

    # ---- chenda veekku: the thalam, one low stroke on every group start -----------------------------------------------
    if mode in ('drive', 'tutti', 'climb', 'break', 'thin', 'final'):
        for i, s in enumerate(gs[:8 if mode != 'final' else 3]):
            vee.append(note(sixt(s), 0.3, 50 if i % 2 == 0 else 55, int(jit(100 * swell, 0.05))))
        if mode == 'tutti':
            vee.append(note(sixt(8), 0.3, 45, 104))
    elif mode == 'hit':
        vee.append(note(t0, 0.4, 45, 127))
    elif mode == 'hide' and bar in (31, 33):
        vee.append(note(t0, 0.4, 45, 52))

    # ---- the orchestra's engine ------------------------------------------------------------------------------------------
    if mode in ('drive', 'tutti', 'climb'):
        for s in range(16):
            orch['basses_spic'].append(note(sixt(s), 0.2, fold(root + (0 if (s in gs or s % 4 == 1) else (12 if s % 4 == 2 else 1)), 28, 46), int(jit((100 if s in gs else 66) * swell, 0.05))))
        gi = -1
        for s in range(16):
            if s in gs:
                gi += 1
            off = (0, 7, 1, 12)[(s - gs[max(0, gi)]) % 4] if mode != 'climb' else (0, 7, 8, 12)[(s - gs[max(0, gi)]) % 4] + gi
            orch['cellos_spic'].append(note(sixt(s), 0.12, fold(root + 24 + off, 36, 60), int(jit((96 if s in gs else 62) * swell, 0.06))))
        for s in range(16):
            orch['violins_spic'].append(note(sixt(s), 0.12, fold(root + 60 + (0, 1, 7, 8, 12)[(s + bar) % 5], 55, 86),
                                             int(jit((84 if (s not in gs and s % 2 == 1) else 62) * swell, 0.07))))
        stab_every = 1 if mode == 'tutti' else 2
        before_edge = bar in (2, 10, 20, 29, 34, 46, 59)
        for i, s in enumerate(gs):
            if i % stab_every == 0 and (bar >= 5) and not (before_edge and s >= 8):
                for nm, off, lo, hi in (('tuba_stac', 12, 34, 54), ('trombones_stac', 24, 34, 62), ('horns_stac', 36, 33, 70)):
                    orch[nm].append(note(sixt(s), 0.45, fold(root + off, lo, hi), int(jit(104 * swell, 0.04))))
        for s in gs:
            orch['bass_drum'].append(note(sixt(s), 0.3, 36, int(jit(104 * swell, 0.04))))
        sub.append(note(t0, 1.0, fold(root, 38, 52), 100))
    elif mode == 'break':                                           # only the drums run: the strings drop out for the stream
        for s in gs:
            orch['bass_drum'].append(note(sixt(s), 0.3, 36, 100))
        sub.append(note(t0, 1.0, fold(root, 38, 52), 96))
    elif mode == 'thin':                                            # a ledge: cellos and a held bass only
        for s in range(16):
            orch['cellos_spic'].append(note(sixt(s), 0.12, fold(root + 24 + (0, 7)[s % 2], 36, 60), 92 if s in gs else 84))
        orch['basses_spic'].append(note(t0, 0.3, fold(root, 28, 43), 96))
        orch['bass_drum'].append(note(t0, 0.3, 36, 88))
    elif mode == 'hide':
        for bt in (0.5, 1.5, 2.5, 3.5):
            orch['horns_stac'].append(note(t0 + bt, 0.2, fold(38 + r + 36 + (0, 1)[int(bt) % 2], 33, 70), 127))
        orch['cellos_trem'].append(note(t0, 4.0 * 0.9, fold(root + 24, 36, 60), 58 + (bar - 30) * 4))
        if bar in (30, 32, 34):
            orch['basses_sus'].append(note(t0, 3.0, 38, 60))
            orch['trombones_sus'].append(note(t0 + 0.5, 3.0, fold(38 + 24, 34, 62), 78))
            orch['tuba_sus'].append(note(t0 + 0.5, 3.0, 38 + 12, 82))
        if bar in (31, 33):
            orch['horns_sus'].append(note(t0 + 1.0, 2.2, 50, 80))
        orch['violins_trem'].append(note(t0 + 1.0, 2.4, 79 + (bar % 3), 50 + 4 * (bar - 30)))
        orch['bass_drum'].append(note(t0 + (0 if bar % 2 else 2.25), 0.3, 36, 56))
    elif mode == 'eyes':
        if bar == 1:
            orch['basses_sus'].append(note(t0, 3.0, 38, 44))
            orch['horns_sus'].append(note(t0 + 1.0, 2.5, 45, 90))
        if bar == 2:
            orch['violins_trem'].append(note(t0, 2.8, 79, 42))
            sub.append(note(t0, 2.0, 38, 60))
    elif mode == 'final':
        for s in range(8):
            orch['basses_spic'].append(note(sixt(s), 0.2, (31, 31, 43, 32)[s % 4], 110))
            orch['cellos_spic'].append(note(sixt(s), 0.12, fold(62 + (0, 7, 1, 12)[s % 4], 36, 60), 104))
            orch['violins_spic'].append(note(sixt(s), 0.12, 84 if s % 2 else 79, 100))
        for s in (0, 3, 6):
            for nm, off, lo, hi in (('tuba_stac', 12, 34, 54), ('trombones_stac', 24, 34, 62), ('horns_stac', 36, 33, 70)):
                orch[nm].append(note(sixt(s), 0.45, fold(38 + off, lo, hi), 112))
            orch['bass_drum'].append(note(sixt(s), 0.3, 36, 112))

    # ---- snare: backbeats and ghosts under the chenda; a roll into every hit --------------------------------------------
    if mode in ('drive', 'tutti', 'climb', 'break', 'final', 'thin'):
        top = 16 if mode != 'final' else 8
        for s in range(top):
            if s in (4, 12):
                orch['snare'].append(note(sixt(s), 0.2, 62, int(jit(104 * swell, 0.05))))
            elif mode in ('drive', 'tutti', 'climb', 'break') and s % 2 == 1 and not (s >= 8 and (bar + 1 in P.HIT_BARS or bar == 59)):
                orch['snare'].append(note(sixt(s), 0.2, 60, int(jit((56, 34, 46, 30)[((s // 2) + bar) % 4] * swell, 0.2))))
    if bar + 1 in P.HIT_BARS or bar == 59:                          # the roll into the next hit
        for k2 in range(16):
            orch['snare'].append(note(t0 + 2.0 + k2 * 0.125, 0.1, 64, int(44 + 70 * (k2 / 15.0) ** 1.6 + (4 if k2 % 2 == 0 else -4))))

    # ---- the hit: braam, tutti chord, stop; then the call over the stop-time ------------------------------------------
    if mode == 'hit':
        braam.append(note(t0, clip_end(t0, b(1.1)), 50 + (1 if bar in (11, 29, 55) else 0), 120))
        sub.append(note(t0, 1.6, 38 + r, 124))
        orch['bass_drum'].append(note(t0, 0.4, 36, 127))
        for nm, off, lo, hi, v in (('tuba_sus', 12, 34, 54, 112), ('trombones_sus', 24, 34, 62, 110), ('horns_sus', 31, 33, 70, 100)):
            orch[nm].append(note(t0, clip_end(t0, b(1.1)), fold(38 + off + r, lo, hi), v))
        orch['basses_sus'].append(note(t0, b(1.1), fold(50 + r, 30, 52), 108))
        orch['violins_trem'].append(note(t0, b(1.6), 76, 90))
        orch['violins_trem'].append(note(t0, b(1.6), 79, 86))
        orch['solo_trem'].append(note(t0, b(1.4), 91, 96))
        sh, ivs = MOTIF[bar]
        for (bt, ln), iv in zip(MOTIF_AT, ivs):
            for nm, off, lo, hi in (('horns_stac', 48, 33, 77), ('trombones_stac', 36, 34, 62)):
                orch[nm].append(note(t0 + bt, ln, fold(38 + off + sh + iv, lo, hi), 108))
    if mode == 'final':
        t1 = t0 + 1.0                                               # 98.75 s
        braam.append(note(t1, clip_end(t1, b(4.6)), 50, 124))
        sub.append(note(t1, b(4.4), 38, 127))
        orch['bass_drum'].append(note(t1, 0.4, 36, 127))
        for nm, off, lo, hi, v in (('tuba_sus', 12, 34, 54, 116), ('trombones_sus', 24, 34, 62, 114), ('horns_sus', 31, 33, 70, 104)):
            orch[nm].append(note(t1, clip_end(t1, b(3.7 if nm == 'tuba_sus' else 4.2)), fold(38 + off, lo, hi), v))
        orch['basses_sus'].append(note(t1, clip_end(t1, b(4.2)), 38, 110))
        orch['violins_trem'].append(note(t1, clip_end(t1, b(4.0)), 79, 94))
        orch['solo_trem'].append(note(t1, clip_end(t1, b(3.8)), 91, 100))

    # ---- the cat: violin stabs circling, from the second section on -------------------------------------------------
    if mode in ('drive', 'tutti', 'climb', 'break') and bar >= 4:
        for i, s in enumerate(gs):
            if (i + bar) % 3 == 0:
                p = fold(root + 67 + (1 if (bar + i) % 4 == 0 else 0), 67, 96)
                vt.append(note(sixt(s) + 0.125 + (0.0, 0.03, -0.02, 0.05)[(bar + i) % 4], (0.18, 0.25, 0.4, 0.3, 0.22)[(bar * 3 + i) % 5], p, int((70, 118, 88, 104, 78)[(bar + 2 * i) % 5] * min(1.0, swell))))

# ---- composition of tracks ------------------------------------------------------------------------------------------------------
BIOME = [note(0.0, b(P.DUR_S), 60, 1.0)]
add('ghats_night', 'env:ghats_night', 'environment', BIOME, {'azimuth': 0, 'elevation': 0, 'distance': 8.0, 'kind': 'bed'}, full_length=True, humanize='natural')
sp = lambda k: dict(zip(('azimuth', 'elevation', 'distance'), P.SP[k]))
add('chenda_uruttu', 'hybrid:chenda_uru', 'drum', uru,
    dict(sp('chenda_uruttu'), trajectory=traj((0, 20, 0, 3.0), (16.7, 120, 0, 3.0), (33.3, 200, 0, 3.0), (46.7, 300, 0, 3.0), (56.7, 20, 0, 3.0), (73.3, 100, 0, 3.0),
                                          (90.0, 220, 0, 3.0), (100.0, 20, 0, 3.0), doppler=0.3)))
add('chenda_veekku', 'hybrid:chenda_vee', 'drum', vee, sp('chenda_veekku'))
add('contact_sub', 'hybrid:contact_sub', 'drone', sub, sp('contact_sub'))
add('braam', 'hybrid:braam', 'drone', braam, sp('braam'), dc_hp_hz=25.0, humanize='tight')
add('violin_tense', 'hybrid:violin_stab', 'counter', vt,
    dict(sp('violin_tense'), trajectory=traj((4, -52, 8, 5.0), (30, -150, 8, 4.0), (60, 150, 8, 5.0), (85, 80, 8, 3.0), (98, 0, 20, 2.0), doppler=0.3)))

# solo violin shadows the hybrid violin's stabs a late sixteenth
for n in vt:
    if n['d'] > 0.2:
        orch['solo_spic'].append(dict(n, t=n['t'] + (0.25, 0.375, 0.5)[int(n['t']) % 3], d=n['d'] * 0.8, v=int(min(127, n['v'] * (0.7 + 0.1 * (int(n['t']) % 4))))))

INST = {'basses_sus': ('orch_basses_sus', 'drone'), 'basses_spic': ('orch_basses_spic', 'bass'), 'cellos_spic': ('orch_cellos_spic', 'ostinato'),
        'cellos_trem': ('orch_cellos_trem', 'texture'), 'violins_spic': ('orch_violins_spic', 'ostinato'), 'violins_trem': ('orch_violins_trem', 'counter'),
        'solo_spic': ('orch_violin_solo_spic', 'counter'), 'solo_trem': ('orch_violin_solo_trem', 'counter'), 'horns_sus': ('orch_horns_sus', 'counter'),
        'horns_stac': ('orch_horns_stac', 'chord'), 'trombones_stac': ('orch_trombones_stac', 'chord'), 'trombones_sus': ('orch_trombones_sus', 'pad'),
        'tuba_stac': ('orch_tuba_stac', 'bass'), 'tuba_sus': ('orch_tuba_sus', 'drone'), 'snare': ('orch_snare', 'drum'), 'bass_drum': ('orch_bass_drum', 'drum')}


def seat(n):                                  # the measured trims of the orchestra presets assume this map: v 34 -> 66, 100 -> 107, 127 -> 124
    return dict(n, v=int(max(1, min(127, 80 + 0.4 * n['v'])))) if isinstance(n['v'], int) else n


for key, (inst, role) in INST.items():
    if orch[key]:
        add(key, inst, role, [seat(n) for n in orch[key]], sp(key), **({'humanize': 'tight'} if key in ('horns_stac', 'trombones_stac', 'tuba_stac') else {}))

sections = [{'name': n, 'start_bar': a, 'end_bar': z, 'energy': e, 'start_s': round(P.bar_t(a), 3), 'end_s': round(P.bar_t(z + 1), 3)} for n, a, z, e, r in P.SECTIONS]
dyn = [[round(P.bar_t(a) * BEATS_PER_S, 3), e] for n, a, z, e, r in P.SECTIONS]
score = {
    'title': 'Karimpuli: Black Panther in the Ghats', 'bpm': P.BPM, 'ts': [4, 4], 'meter_plan': [{'at_beat': 0, 'num': 4, 'den': 4}],
    'seed': 2026, 'swing': 0.0, 'humanize': 'tight', 'key': 'D', 'mode': 'phrygian',
    'space': 'karimpuli__black_panther_in_the_ghats_room', 'mix_preset': 'karimpuli__black_panther_in_the_ghats_mix',
    'piece_type': 'karimpuli__black_panther_in_the_ghats', 'focus': 'groove',
    'intent': {'emotions': ['tense', 'scary'], 'registers': ['cinematic'], 'scenes': ['build', 'arrival'], 'tensions': ['ostinato', 'silence_before'], 'avoid': ['joyful', 'playful']},
    'dynamics': dyn, 'output_targets': ['stereo', 'immersive_7_1', 'ambix', 'adm_bw64'],
    'master': {'lufs': -16.0, 'true_peak': -1.5, 'tone': 'neutral', 'fade_out': 0.55},
    'plan': {'sections': sections, 'ending': {'fade_out': 0.55}, 'hits': [{'t': t} for t in P.HITS_S]},
    'mix': {'tracks': {}}, 'tracks': tracks,
}
out = HERE / 'scores' / 'karimpuli_score.json'
out.write_text(json.dumps(score, indent=1))
last = max(n['t'] + n['d'] for t in tracks if t['name'] != 'ghats_night' for n in t['notes']) / BEATS_PER_S
print('wrote', out.name, len(tracks), 'tracks', sum(len(t['notes']) for t in tracks), 'notes; last instrument note ends at %.3f s' % last)

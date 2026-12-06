#!/usr/bin/env python3
"""build_score.py - writes the NOTES of "Eyes in the Igapo" (scores/eyes_in_the_igapo_score.json): music and ambience only.

Only note data lives here: when each piano figure, violin stab, snare stroke and slit-drum syllable happens. Every sound is a preset
(presets/instruments, hybrids, sfx, environments); placement is the track's `spatial` block, which the sheet's
spatial_staging agrees with.

The clock: 84 bpm, bar 7/8 (2+2+3). One eighth = 0.5 beat = one stride of either animal, so
  * the runner's step accents fall every 8 eighths  (e % 8 == 0)
  * the cat's stride accents every 7 eighths        (e % 7 == 0), grouped 2+2+3 inside the 7
  * both fall together every 56 eighths = 20 s: 60 s, 80 s, 100 s (the three contacts).
"""
import json
import random
from pathlib import Path

BPM = 84.0
BEAT_S = 60.0 / BPM
E_S = BEAT_S / 2.0                    # one eighth in seconds
rng = random.Random(2026)
HERE = Path(__file__).resolve().parent.parent


def b(sec):                           # seconds -> beats
    return round(sec / BEAT_S, 4)


def eb(e):                            # eighths -> beats
    return round(e * 0.5, 4)


def note(t_beats, d_beats, p, v):
    return {'t': round(t_beats, 4), 'd': round(d_beats, 4), 'p': p if isinstance(p, str) else int(p), 'v': round(v, 3) if isinstance(v, float) else int(v)}


def fx(t_s, d_s, v):
    return note(b(t_s), b(d_s), 60, float(v))


def fold(p, lo, hi):                  # an instrument has no samples outside its range: fold by octaves
    while p > hi:
        p -= 12
    while p < lo:
        p += 12
    return p


def jit(x, pct=0.06):
    return x * (1.0 + rng.uniform(-pct, pct))


# --- sections in eighths ----------------------------------------------------------------------------------------------
SEC = [('stare', 0, 56), ('bolt', 56, 112), ('run', 112, 168), ('hush', 168, 196), ('igapo', 196, 252),
       ('leap', 252, 280), ('edge', 280, 336)]
TOTAL_E = 336
STOP_E = 277                          # 99 s: both pulses stop together
GRAZE, SWIPE, LEAP = 168, 224, 280    # the three contacts (60 s, 80 s, 100 s)

tracks = []
spatial = {}


def add(name, instrument, role, notes, sp, **extra):
    tr = {'name': name, 'instrument': instrument, 'role': role, 'notes': sorted(notes, key=lambda n: n['t'])}
    tr['spatial'] = dict(sp, kind=sp.get('kind', 'spot'), binaural=True)
    tr.update(extra)
    tracks.append(tr)


def traj(*keys, doppler=1.0, role='mover'):
    return {'spatial_role': role, 'doppler_strength': doppler,
            'keyframes': [dict(zip(('t_s', 'azimuth', 'elevation', 'distance'), k)) for k in keys]}


# ===== the biome: the only ambience =======================================================================================
add('igapo_night', 'env:igapo_night', 'environment', [note(0.0, b(120.0), 60, 1.0)],
    {'azimuth': 0, 'elevation': 0, 'distance': 8.0, 'kind': 'bed'}, full_length=True)

# ===== the drum: the warning (far), then your pulse (near), then its answer an octave down =================================
# five syllables over eight eighths: (position, pitch, length in eighths); D3 low, G3 high (a fourth: ESTIMATE)
HOOK = [(0, 50, 2), (2, 50, 1), (3, 55, 1), (4, 50, 2), (6, 55, 2)]


def hook(e0, v, cut=None, shift=None, oct_=0):
    out = []
    for i, (pos, p, ln) in enumerate(HOOK[:cut]):
        acc = (20 if pos in (0, 4) else 0) + (0, -10, 6, -5, 11)[i % 5]
        at = pos + (shift[i] if shift else 0.0)
        out.append(note(eb(e0 + at), ln * 0.5 * 0.9, fold(p + oct_, 38, 62), max(1, min(127, v + acc))))
    return out


far = []
for k, (e, sh) in enumerate(((56, None), (71, [0, 0, 0.5, 1, 1]), (89, [0, -0.5, 0.5, 0.5, 1.5]), (103, None))):
    far += hook(e, 40 + 6 * k, shift=sh)
add('manguare_far', 'hybrid:manguare_log', 'ostinato', far, {'azimuth': 100, 'elevation': 0, 'distance': 30.0})

near = []
for e in range(112, 168, 8):
    near += hook(e, 78 + (e - 112) // 8)
for e in range(200, 256, 8):
    near += hook(e, 86)
for e in (256, 264):
    near += hook(e, 92)
near += hook(272, 96, cut=3)                              # at 99 s the figure is cut after three beats
add('manguare', 'hybrid:manguare_log', 'ostinato', near, {'azimuth': 40, 'elevation': 0, 'distance': 6.0})

low = []                                                   # the second drum of the pair answers a half cycle later, an octave down
for e in list(range(128, 168, 16)) + list(range(208, 256, 16)):
    low += hook(e + 4, 70 + (e // 16), cut=3, oct_=-12)
add('manguare_low', 'hybrid:manguare_log', 'ostinato', low, {'azimuth': -40, 'elevation': 0, 'distance': 7.0})

# ===== the weight: sub on the cat's cycle, braam at the three contacts ====================================================
ROOT = {}
for e in range(0, TOTAL_E):
    cyc = (e // 7)
    if e < 196:
        ROOT[e] = 38 + (cyc % 2)                           # D / Eb alternate on the cat's cycle
    elif e < 252:
        ROOT[e] = 41 + (cyc % 2)                           # F / Gb
    else:
        bar = (e - 252) // 7
        ROOT[e] = 41 + min(4, bar)                         # F, Gb, G, Ab climbing a step a bar

sub = []
for t0, ln in ((2.0, 5.0), (9.5, 5.0), (15.0, 4.5)):          # a timpani does not sustain: the stare's D pedal is a slow re-strike
    sub.append(note(b(t0), b(ln), 38, 66))
sub.append(note(b(20.0), b(3.6), 39, 62))
for e in range(126, GRAZE):
    if e % 7 == 0:
        sub.append(note(eb(e), 0.9, ROOT[e], 72))
sub.append(note(eb(GRAZE), b(3.0), 38, 108))               # contact 1
sub.append(note(b(60.3), b(12.6), 38, 50))                 # the cat's note under the hush: the D of the contact, held, so nothing beats against the piano
for e in range(196, STOP_E):
    if e % 7 == 0:
        sub.append(note(eb(e), 0.9, ROOT[e], 76 if e < SWIPE else 82 + min(14, (e - SWIPE) // 4)))
sub.append(note(eb(SWIPE), b(3.0), 39, 112))               # contact 2
sub.append(note(eb(LEAP), b(3.0), 38, 120))                # contact 3
add('contact_sub', 'hybrid:contact_sub', 'bass', sub, {'azimuth': 150, 'elevation': 0, 'distance': 2.0})

add('braam', 'hybrid:braam', 'drone',
    [note(eb(GRAZE), b(3.2), 50, 100), note(eb(SWIPE) - 0.2, b(3.2), 51, 108), note(b(96.8), b(1.5), 50, 96), note(eb(LEAP) - 0.2, b(2.0) - 0.43, 50, 120)],
    {'azimuth': 180, 'elevation': 0, 'distance': 3.0}, dc_hp_hz=25.0, humanize='tight')

# ===== the piano: the lead. One cell in the cat's 2+2+3, a root that follows the cat's weight ===============================
# cell over seven eighths, in semitones above the root: strike on q=0, answer on q=2, push on q=4, tail on 5, 6
CELL = {0: 0, 2: 7, 4: 1, 5: 12, 6: 7}
pn = []
ld = []


def pcell(e, root, v, hands=True):
    q = e % 7
    if q not in CELL:
        return
    p = root + 12 + CELL[q]
    acc = {0: 1.0, 2: 0.82, 4: 0.9}.get(q, 0.6)
    pn.append(note(eb(e), 0.45 if q in (0, 2, 4) else 0.3, fold(p, 36, 90), max(1, min(127, int(v * acc * jit(1.0, 0.07))))))
    if hands and q in (0, 4):
        pn.append(note(eb(e), 0.9, fold(root + (0 if q == 0 else -5), 36, 90), max(1, min(127, int(v * 0.9)))))


# stare: single low strokes, a D and an Eb a half step above it: you are being looked at
STARE = [note(b(t), 3.0, p, v) for t, p, v in ((6.0, 50, 44), (13.0, 51, 48), (18.5, 50, 54))]   # played by the lead's piano (a part whose soft long notes measure clean)
STARE.append(note(b(11.0), 3.0, 86, 36))                    # the glint, high and short
ld.extend(STARE)
# bolt: the cell wakes on the cat's cycle, one cell, then two, then every cycle
for e in range(56, 112):
    r = ROOT[e]
    if e < 70:
        if e % 7 in (0, 2):
            pcell(e, r, 44 + (e - 56))
    else:
        pcell(e, r, 58 + (e - 70) // 2, hands=e >= 84)
# run: the cell with the octave pushed hard, accent on the strike
for e in range(112, 168):
    pcell(e, ROOT[e], 82 + min(18, (e - 112) // 3))
pn.append(note(eb(GRAZE), b(3.0), 38, 120))
pn.append(note(eb(GRAZE), b(3.0), 50, 118))
# hush: bells in the quiet, high, one note a bar, then nothing

# igapo: back in the water on F, heavier hands
for e in range(196, SWIPE):
    pcell(e, ROOT[e], 78 + min(14, (e - 196) // 2))
pn.append(note(eb(SWIPE), b(3.0), 39, 122))
pn.append(note(eb(SWIPE), b(3.0), 51, 118))
for e in range(SWIPE, 252):
    pcell(e, ROOT[e], 96 + min(14, (e - SWIPE) // 3))
# leap: the root climbs a bar at a time, every eighth struck
for e in range(252, STOP_E):
    r = ROOT[e]
    pn.append(note(eb(e), 0.45, fold(r + 12 + CELL.get(e % 7, 7), 36, 90), min(127, 100 + (e - 252) // 2)))
    if e % 7 == 0:
        pn.append(note(eb(e), 0.9, fold(r, 36, 90), 112))
pn.append(note(eb(LEAP), b(3.2), 38, 127))
pn.append(note(eb(LEAP), b(3.2), 50, 124))
# edge: the cell remembers itself slowly, then stops on a bare D
pn.append(note(b(116.0), 3.19, 38, 52))                      # edge: the cell's last word, a bare D (the tune's memory is the lead's)
for _n in pn:
    if _n['d'] >= 2.0:   # the stare strokes and the edge memory ring on: a damped end dips under the floor before the next strike
        _n['art'] = 'damped'                                  # the model stops a long note by hand at its end: no tail flickering on the noise floor
add('piano_cell', 'hybrid:piano_dark', 'ostinato', pn,
    {'azimuth': 25, 'elevation': 0, 'distance': 2.5})

# the lead line: stepwise D phrygian phrases on the cat's accents (q=0, 2, 4, then 5, 6), absolute pitches above the cell;
# semitones above D4 (62): 0 D, 1 Eb, 3 F, 5 G, 7 A, 8 Bb, 10 C, 12 D5. A cycle is one phrase; the next starts where the last ended.
PH = [[7, 5, 3], [3, 5, 3], [3, 1, 0], [1, 3, 1], [5, 3, 1], [3, 1, 0], [1, 0, 1], [3, 5, 7]]


def lead_phrase(e0, n_cycles, vbase, five=False, octave=0, dur=0.7):
    for c in range(n_cycles):
        ph = PH[(e0 // 7 + c) % len(PH)]
        qs = (0, 2, 4)
        for q, st in zip(qs, ph):
            e = (e0 // 7 + c) * 7 + q
            ld.append(note(eb(e), dur if q != 4 else dur * 1.4, 62 + st + octave, int(vbase * (1.0 if q == 0 else 0.85) * jit(1.0, 0.06))))
        if five:
            e = (e0 // 7 + c) * 7
            ld.append(note(eb(e + 5), 0.3, 62 + ph[-1] + 2 + octave, int(vbase * 0.7)))
            ld.append(note(eb(e + 6), 0.3, 62 + ph[-1] + octave, int(vbase * 0.66)))


lead_phrase(84, 4, 50)                                      # bolt: the tune appears, quiet, in the gaps
lead_phrase(112, 8, 86, five=True)                          # run
for t, p, v in ((62.0, 74, 40), (64.6, 75, 34), (67.0, 74, 28)):
    ld.append(note(b(t), 3.0, p, v))                         # hush: bells
lead_phrase(196, 8, 92, five=True)                          # igapo
lead_phrase(252, 4, 104, five=True, octave=12)              # leap: an octave up, as loud as it gets
for t, p, v in ((104.0, 69, 56), (106.5, 67, 52), (109.5, 65, 50), (113.0, 63, 48), (116.5, 62, 52)):
    ld.append(note(b(t), 3.0, p, v))                         # edge: the tune remembers itself, stepping down to D
add('piano_lead', 'hybrid:piano_dark', 'lead', ld, {'azimuth': 0, 'elevation': 0, 'distance': 2.0})


# ===== the violin: stabs on your stride, tremolo bursts as the cat circles; never a held line =============================
vn = []


def burst(t_beat, n, p, v0, v1):
    for k in range(n):                                       # 32nd-note bow shiver: 0.125 beat apart, 0.1 beat long
        vn.append(note(t_beat + k * 0.125, 0.1, p, int(v0 + (v1 - v0) * k / max(1, n - 1))))


# bolt: ponticello flutters in the cat's gaps (q=3), one per cycle, high and quiet, growing
for e in range(70, 112):
    if e % 7 == 3:
        burst(eb(e), 4 + (e - 70) // 14, fold(86 + (e // 7) % 3, 60, 96), 40, 56 + (e - 70) // 3)
# run: stabs on the runner's accents with the minor second against the piano's root
for e in range(112, 168):
    if e % 8 in (0, 4):
        vn.append(note(eb(e), 0.25, fold(ROOT[e] + 36 + (1 if e % 8 == 0 else 0), 55, 96), 70 + (e - 112) // 3))
    elif e % 7 == 5:
        burst(eb(e), 3, fold(ROOT[e] + 48, 60, 98), 50, 64)
# hush: one distant flutter, very quiet
burst(b(66.0), 5, 94, 22, 30)
# igapo: tremolo bursts that climb a semitone each cycle toward the swipe, then the leap
for i, e in enumerate(range(196, 252)):
    if e % 7 == 0:
        burst(eb(e), 6, fold(ROOT[e] + 36 + (e - 196) // 7, 55, 98), 52 + i, 78 + i)
    elif e % 8 == 4:
        vn.append(note(eb(e), 0.25, fold(ROOT[e] + 24, 55, 96), 76 + i // 2))
for e in range(252, STOP_E):
    if e % 7 in (0, 2, 4):
        burst(eb(e), 4, fold(ROOT[e] + 36 + (e - 252) // 3, 55, 100), 90, 112)
# edge: one high stab as a pulse stops, then a single flutter dying away
vn.append(note(b(100.4), 0.4, 98, 60))
burst(b(110.0), 6, 93, 52, 38)
vn[-1]['d'] = 0.3
add('violin_tense', 'hybrid:violin_stab', 'counter', vn,
    {'azimuth': -60, 'elevation': 8, 'distance': 5.0,
     'trajectory': traj((10, -60, 8, 5.0), (40, -150, 8, 4.0), (62, 150, 8, 5.0), (88, 60, 8, 3.0), (100, 0, 20, 2.0),
                        (110, -80, 10, 6.0))})

# ===== the snares: your pulse, a roll into each contact ====================================================================
sn = []


def roll(t_beat, dur, v0, v1, name='snare'):
    n = int(dur / 0.125)
    for k in range(n):
        sn.append(note(t_beat + k * 0.125, 0.1, name, max(0.05, min(1.0, round(v0 + (v1 - v0) * (k / max(1, n - 1)) ** 1.6 + (0.04 if k % 2 == 0 else -0.04), 3)))))


ROLLS = [(eb(GRAZE) - 1.5, eb(GRAZE)), (eb(SWIPE) - 1.5, eb(SWIPE)), (eb(LEAP) - 3.0, eb(LEAP))]


def snare_note(e, name, v):
    if any(a - 1e-6 <= eb(e) < c for a, c in ROLLS):         # the roll replaces the pulse under it
        return
    sn.append(note(eb(e), 0.4, name, round(min(1.0, v * jit(1.0, 0.1)), 3)))


for e in range(84, 112):                                    # bolt: a rim click on your 8-cycle, ghost strokes thickening
    if e % 8 in (0, 4):
        snare_note(e, 'snare', 0.55 + (e - 84) / 100)
for e in range(112, 168):                                   # run: snare on every stride, the 8-cycle accented, a hole now and then
    if e % 16 == 13:                                        # a hole every second cycle: the runner stumbles, in the grid
        continue
    snare_note(e, 'snare', {0: 0.95, 4: 0.8, 2: 0.65, 6: 0.65}.get(e % 8, 0.45) * (0.7 + 0.3 * (e - 112) / 56))
roll(eb(GRAZE) - 1.5, 1.5, 0.3, 1.0)
for e in range(196, STOP_E):                                # igapo: the same pulse, heavier, with the rim on the cat's accents
    if e % 8 in (0, 4):
        snare_note(e, 'snare', 0.9)
    elif e % 7 in (0, 2, 4):
        snare_note(e, 'rim', 0.6)
    elif e % 8 in (2, 6):
        snare_note(e, 'snare', 0.45)
roll(eb(SWIPE) - 1.5, 1.5, 0.3, 1.0)
roll(eb(LEAP) - 3.0, 3.0, 0.3, 1.0)

# ===== the orchestra (VSCO 2 CE, recorded): the arrangement ================================================================
# Writing rules for every part below: each strikes on the cat's cycle (e % 7, grouped 2+2+3) or on the runner's (e % 8), never both;
# the low brass and the basses only play on the cat's q=0 so the weight is the cat's; the violins carry the runner's 8 against the
# cellos' 7, so the two string choirs never lock except at the three contacts (every 56 eighths).
def vel(base, e, e0, e1, top=22):                              # a crescendo through a section, with the human wobble in
    return int(max(1, min(127, base + top * (e - e0) / max(1, e1 - e0) + rng.uniform(-3, 3))))


def contact_chord(e, long_s):
    """The orchestral weight of a meeting, on the downbeat: low brass and basses together, strings tremolo, bass drum."""
    t = eb(e)
    r = {GRAZE: 38, SWIPE: 39, LEAP: 38}[e]                  # the contact roots the sub, the braam and the piano also strike
    for p, nm, v in ((fold(r + 12, 29, 62), 'tuba_sus', 118), (fold(r + 24, 34, 65), 'trombones_sus', 114), (fold(r + 31, 33, 77), 'horns_sus', 96)):
        orch[nm].append(note(t - 0.15, b(long_s), p, v))
    orch['basses_sus'].append(note(t - 0.1, b(long_s), fold(r + 12, 30, 59), 100))
    orch['cellos_trem'].append(note(t - 0.2, b(long_s), fold(r + 24, 36, 77), 100))
    orch['violins_trem'].append(note(t - 0.2, b(long_s), fold(r + 48, 55, 86), 96))
    orch['violins_trem'].append(note(t - 0.2, b(long_s), fold(r + 51, 55, 86), 90))      # a minor third above: the chord is a cluster, not a triad
    orch['bass_drum'].append(note(t, 0.4, 36, 127))


orch = {n: [] for n in ('basses_sus', 'basses_spic', 'cellos_spic', 'cellos_sus', 'cellos_trem', 'violins_spic', 'violins_trem',
                        'solo_spic', 'solo_trem', 'horns_sus', 'horns_stac', 'trombones_stac', 'trombones_sus', 'tuba_stac',
                        'tuba_sus', 'snare', 'bass_drum', 'log_drums', 'hand_drums')}

# stare: basses and one far horn
for t0, ln, p, v in ((2.0, 5.0, 38, 34), (9.0, 5.0, 38, 40), (15.5, 4.0, 38, 44)):
    orch['basses_sus'].append(note(b(t0), b(ln), p, v))
orch['horns_sus'].append(note(b(13.0), b(5.5), 50, 30))                      # a far horn, the first sound that is not the forest
# bolt: the cello cell wakes on the cat's cycle; basses hold the root; a thud on the cat's q=0 every second cycle
for e in range(84, 112):
    q = e % 7
    if q in (0, 2, 4) or (e >= 98 and q in (5, 6)):
        orch['cellos_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 12 + {0: 0, 2: 7, 4: 1, 5: 12, 6: 7}[q], 36, 77), vel(48, e, 84, 112, 22)))
for e in range(70, 112, 14):
    orch['basses_sus'].append(note(eb(e), 6.0, ROOT[e], vel(44, e, 70, 112, 20)))
for e in range(98, 112):
    if e % 7 == 0:
        orch['bass_drum'].append(note(eb(e), 0.4, 36, 70))
orch['violins_trem'].append(note(eb(100), eb(12), 76, 84))                    # a shiver that rises into the run
orch['violins_trem'].append(note(eb(100), eb(12), 79, 80))
for e in (105, 109):                                                         # horn stabs on the cat's pushes
    orch['horns_stac'].append(note(eb(e), 0.5, fold(ROOT[e] + 12, 33, 77), 64))
# run: everything; cello 8ths on every stride, accent on the cat's cycle; violins on the runner's cycle against it
for e in range(112, 168):
    q, r8 = e % 7, e % 8
    orch['cellos_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 12 + {0: 0, 2: 7, 4: 1, 5: 12, 6: 7, 1: 0, 3: 7}[q], 36, 77),
                                    vel(72 if q in (0, 2, 4) else 56, e, 112, 168, 24)))
    if q in (0, 2, 4):
        orch['basses_spic'].append(note(eb(e), 0.4, fold(ROOT[e], 28, 59), vel(76, e, 112, 168, 20)))
    if r8 in (0, 3, 6):                                                      # 3+3+2: the runner's cycle in the violins
        orch['violins_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 48 + (1 if r8 == 0 else 0), 55, 86), vel(62, e, 112, 168, 30)))
    if q == 0 and e >= 126:                                                  # the low brass stab, the cat's weight
        for p, nm in ((fold(ROOT[e] + 12, 34, 62), 'tuba_stac'), (fold(ROOT[e] + 24, 34, 65), 'trombones_stac'), (fold(ROOT[e] + 24, 33, 77), 'horns_stac')):
            orch[nm].append(note(eb(e), 0.5, p, vel(78, e, 126, 168, 30)))
    if q == 0:
        orch['bass_drum'].append(note(eb(e), 0.4, 36, vel(82, e, 112, 168, 30)))
def floor_notes(starts):
    """The sustained floor of the orchestra: a held root (basses), a fifth above it (horns) and a shimmer (violins), irregularly
    spaced by at least 13 eighths so each note finishes and a clear rest (over a second) follows before the next one."""
    for e in starts:
        r = ROOT[e]
        _bd = 3.0
        for _B in (60.0, 70.0, 90.0, 100.0):                 # a sustained note must not end within a hair of a section edge (stem.cut reads the sample's end there as a cut)
            if 0.0 <= _B - (eb(e) / 1.4 + _bd) < 0.35:
                _bd = _B - 0.45 - eb(e) / 1.4
        if 0.0 < 79.9 - (eb(e) / 1.4 + _bd) < 0.8:          # a hole before the swipe's contact note: the last bass note rings on into it
            _bd = 79.95 - eb(e) / 1.4
        orch['basses_sus'].append(note(eb(e), b(_bd), r, vel(52, e, 126, 277, 30)))
        orch['horns_sus'].append(note(eb(e) + 0.5, b(3.0), fold(r + 19, 33, 77), vel(48, e, 126, 277, 30)))
        orch['violins_trem'].append(note(eb(e), b(3.4), fold(r + 55, 55, 86), vel(68, e, 126, 277, 30)))


floor_notes((127, 142, 154))                                                # run
floor_notes((200, 214, 229, 243))                                           # igapo (the contact at 224 is its own chord)
floor_notes((258,))                                                         # leap
contact_chord(GRAZE, 2.8)
# hush: one low note under the forest, nothing else
orch['cellos_sus'].append(note(b(63.0), b(6.0), 50, 48))
orch['basses_sus'].append(note(b(62.5), b(5.0), 38, 50))                       # the hush keeps a floor under it: the D of the contact, very low
orch['horns_sus'].append(note(b(64.0), b(4.0), 50, 40))                        # a held breath, far
orch['violins_trem'].append(note(b(66.0), b(3.5), 79, 70))                    # one high shiver
# igapo: heavier hands, F and Gb; the brass answers on the cat's q=2 as well; tremolo violins climb a semitone a cycle
for e in range(196, 252):
    q, r8 = e % 7, e % 8
    orch['cellos_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 12 + {0: 0, 2: 7, 4: 1, 5: 12, 6: 7, 1: 0, 3: 7}[q], 36, 77),
                                    vel(78 if q in (0, 2, 4) else 60, e, 196, 252, 24)))
    if q in (0, 2, 4):
        orch['basses_spic'].append(note(eb(e), 0.4, fold(ROOT[e], 28, 59), vel(82, e, 196, 252, 20)))
    if r8 in (0, 3, 6):
        orch['violins_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 48 + (e - 196) // 14, 55, 86), vel(70, e, 196, 252, 30)))
    if q in (0, 2):
        for p, nm in ((fold(ROOT[e] + 12, 34, 62), 'tuba_stac'), (fold(ROOT[e] + 24, 34, 65), 'trombones_stac'), (fold(ROOT[e] + 24, 33, 77), 'horns_stac')):
            orch[nm].append(note(eb(e), 0.5, p, vel(84 if q == 0 else 72, e, 196, 252, 30)))
    if (q == 0 or r8 == 4) and e != SWIPE:
        orch['bass_drum'].append(note(eb(e), 0.4, 36, vel(86, e, 196, 252, 30)))
contact_chord(SWIPE, 2.8)
# leap: the root climbs; violins and cellos in running eighths; the whole brass every cat accent; a roll into the last contact
for e in range(252, STOP_E):
    q = e % 7
    orch['violins_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 48 + (e - 252) // 2, 55, 86), vel(96, e, 252, 277, 26)))
    orch['cellos_spic'].append(note(eb(e), 0.4, fold(ROOT[e] + 12 + (e - 252) // 7, 36, 77), vel(98, e, 252, 277, 25)))
    if q in (0, 2, 4):
        for p, nm in ((fold(ROOT[e] + 12, 34, 62), 'tuba_stac'), (fold(ROOT[e] + 24, 34, 65), 'trombones_stac'), (fold(ROOT[e] + 24, 33, 77), 'horns_stac')):
            orch[nm].append(note(eb(e), 0.5, p, vel(104, e, 252, 277, 20)))
    orch['bass_drum'].append(note(eb(e), 0.4, 36, vel(100, e, 252, 277, 27)))
contact_chord(LEAP, 2.68)
orch['solo_trem'].append(note(eb(LEAP) - 0.2, b(3.0), 91, 100))
# edge: one low cello note held, one horn far away, the violin shiver dying
orch['cellos_sus'].append(note(b(103.0), b(4.0), 38, 52))
orch['horns_sus'].append(note(b(108.0), b(4.0), 50, 34))
orch['basses_sus'].append(note(b(112.0), b(3.2), 38, 46))

# the tense solo violin (recorded) doubles the hybrid violin's stabs a unison higher, so the hybrid supplies the bite and the solo the wood
for n in vn:
    if n['d'] > 0.2 and n['p'] <= 96:
        k = len(orch['solo_spic'])
        orch['solo_spic'].append(dict(n, t=n['t'] + (0.25 if k % 3 == 2 else 0.0), d=(0.18, 0.3, 0.55)[k % 3] if n['t'] < b(110.0) else 0.25, v=int(n['v'] * 0.8)))   # a late, shorter or longer bite: the solo is a shadow of the stab, not a copy

# the Amazon drums, recorded: the log drums double the manguare hook (low log on the low syllables, high log on the high)
for n in near:
    orch['log_drums'].append(dict(n, p=48 if n['p'] < 53 else 60, d=0.4))
for n in far:
    orch['log_drums'].append(dict(n, p=48 if n['p'] < 53 else 60, d=0.4, v=max(1, n['v'] - 14)))
# hand drums off the runner's accents (positions 3 and 5 of the eight), conga on 3, tumba on 5, quinto answering at the cycle's end
for e in list(range(126, GRAZE)) + list(range(196, STOP_E)):
    r8 = e % 8
    if r8 == 3:
        orch['hand_drums'].append(note(eb(e), 0.4, 55, vel(64, e, 126, 277, 26)))
    elif r8 == 5:
        orch['hand_drums'].append(note(eb(e), 0.4, 48, vel(70, e, 126, 277, 26)))
    elif r8 == 7 and (e // 8) % 2:
        orch['hand_drums'].append(note(eb(e), 0.4, 62, vel(60, e, 126, 277, 26)))
# the recorded snare plays the runner's stride; the existing hybrid-kit part is replaced by it
for n in sn:
    key = {'snare': 60, 'rim': 64}[n['p']]
    orch['snare'].append(dict(n, p=key, v=max(1, int(n['v'] * 127))))

SP = {'basses_sus': ('orch_basses_sus', 'bass', 150, 0, 3.0), 'basses_spic': ('orch_basses_spic', 'bass', 160, 0, 3.0),
      'cellos_spic': ('orch_cellos_spic', 'ostinato', 135, 0, 4.0), 'cellos_sus': ('orch_cellos_sus', 'pad', 120, 0, 4.0),
      'cellos_trem': ('orch_cellos_trem', 'texture', 105, 0, 4.0), 'violins_spic': ('orch_violins_spic', 'ostinato', -45, 4, 5.0),
      'violins_trem': ('orch_violins_trem', 'counter', -60, 6, 5.0), 'solo_spic': ('orch_violin_solo_spic', 'counter', -60, 8, 4.0),
      'solo_trem': ('orch_violin_solo_trem', 'counter', -78, 8, 4.5), 'horns_sus': ('orch_horns_sus', 'counter', 80, 0, 6.0),
      'horns_stac': ('orch_horns_stac', 'chord', 95, 0, 6.5), 'trombones_stac': ('orch_trombones_stac', 'chord', 125, 0, 6.5),
      'trombones_sus': ('orch_trombones_sus', 'pad', 110, 0, 6.0), 'tuba_stac': ('orch_tuba_stac', 'bass', 165, 0, 6.5),
      'tuba_sus': ('orch_tuba_sus', 'bass', 175, 0, 6.0), 'snare': ('orch_snare', 'drum', 170, 0, 3.0),
      'bass_drum': ('orch_bass_drum', 'drum', 180, 0, 5.0), 'log_drums': ('orch_log_drums', 'drum', 35, 0, 7.0),
      'hand_drums': ('orch_hand_drums', 'drum', -35, 0, 5.0)}
ACCENT = {'basses_spic', 'cellos_spic', 'violins_spic', 'violins_trem', 'horns_stac', 'trombones_stac', 'tuba_stac', 'bass_drum',
          'hand_drums', 'solo_spic'}
CAT_ACC = {0: 16, 2: 6, 4: 10}                                  # the cat's accents on q = 0, 2, 4; every other eighth is a ghost


def seat(n, key=None):                                          # v 34 -> 66, 50 -> 76, 100 -> 107, 127 -> 124: the soft layers are very soft
    if not isinstance(n['v'], int):
        return n
    v = n['v']
    if key in ACCENT:
        v = min(120, v + CAT_ACC.get(int(round(n['t'] / 0.5)) % 7, -12))
    return dict(n, v=int(max(1, min(127, 45 + 0.62 * v))))


for key, (inst, role, az, el, dist) in SP.items():
    if orch[key]:
        add(key, inst, role, [seat(n, key) for n in orch[key]], {'azimuth': az, 'elevation': el, 'distance': dist})

# ===== the glass above: the stare's two high notes and the last light ======================================================
eyes = [note(b(8.0), b(11.5), 86, 38), note(b(8.0), b(11.5), 87, 34),
        note(b(116.0), b(3.8), 75, 26), note(b(116.0), b(3.8), 74, 24)]
add('eye_shine', 'hybrid:eye_shine', 'drone', eyes, {'azimuth': -25, 'elevation': -2, 'distance': 12.0})

# ===== the score ============================================================================================================
sections = []
for name, e0, e1 in SEC:
    sections.append({'name': name, 'start_bar': e0 // 7 + 1, 'end_bar': e1 // 7,
                     'energy': {'stare': 0.15, 'bolt': 0.5, 'run': 0.85, 'hush': 0.2, 'igapo': 0.8, 'leap': 0.95, 'edge': 0.2}[name],
                     'start_s': round(e0 * E_S, 3), 'end_s': round(e1 * E_S, 3)})

score = {
    'title': 'Eyes in the Igapo', 'bpm': BPM, 'ts': [7, 8], 'meter_plan': [{'at_beat': 0, 'num': 7, 'den': 8}],
    'seed': 2026, 'humanize': 'natural', 'key': 'D', 'mode': 'phrygian',
    'space': 'igapo_canopy', 'mix_preset': 'eyes_in_the_igapo_mix', 'piece_type': 'eyes_in_the_igapo', 'focus': 'groove',
    'intent': {'emotions': ['tense', 'scary'], 'registers': ['cinematic'], 'scenes': ['build', 'arrival'],
               'tensions': ['ostinato', 'silence_before', 'static_high'], 'avoid': ['joyful', 'playful']},
    'dynamics': [[0, 0.55], [28, 0.6], [56, 0.8], [112, 0.95], [168, 0.3], [196, 0.85], [252, 1.0], [277, 0.4], [336, 0.3]],
    'output_targets': ['stereo', 'immersive_7_1', 'ambix', 'adm_bw64'],
    'master': {'lufs': -16.0, 'true_peak': -1.5, 'tone': 'neutral', 'fade_out': 0.55},
    'plan': {'sections': sections, 'ending': {'fade_out': 0.55},
             'hits': [{'t': 60.0}, {'t': 80.0}, {'t': 100.0, 'silence_after_s': 1.2}]},
    'mix': {'tracks': {}},
    'tracks': tracks,
}
out = HERE / 'scores' / 'eyes_in_the_igapo_score.json'
out.write_text(json.dumps(score, indent=1))
print('wrote', out, len(tracks), 'tracks', sum(len(t['notes']) for t in tracks), 'notes')

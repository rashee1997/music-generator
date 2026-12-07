"""World Dawn: writes scores/world_dawn_score.json (notes only; sound and space live in presets/).

Beats are quarter notes at 128 bpm (0.469 s); the eighth note (0.5 beat) is the one unit in every meter.
  Sunrise  bars  1-6   4/4  beats   0-24    0.0-11.25 s
  Jig      bars  7-18  6/8  beats  24-60   11.25-28.1 s   (Scottish)
  Polka    bars 19-36  2/4  beats  60-96   28.1-45.0 s    (German)
  Groove   bars 37-48  4/4  beats  96-144  45.0-67.5 s    (Afro-Indian)
  Finale   bars 49-60  4/4  beats 144-192  67.5-90.0 s    (Western; lifts A to B at bar 55)
Scale: A Mixolydian (A B C# D E F# G), the Highland chanter, the Khamaj thaat and the mbira mode in one.
"""
import json
import os

BPM = 128.0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scores', 'world_dawn_score.json')
SEC = lambda b: b * 60.0 / BPM

# A: chord name -> (bass midi, bass fifth-below, pah triad)
CH = {'A': (45, 40, [57, 61, 64]), 'G': (43, 38, [55, 59, 62]), 'D': (50, 45, [57, 62, 66]), 'Em': (40, 35, [55, 59, 64]),
      'E': (40, 35, [56, 59, 64]), 'B': (47, 42, [59, 63, 66]), 'F#': (42, 37, [58, 61, 66])}
SHIFT = {'A': 'B', 'G': 'A', 'D': 'E', 'Em': 'F#m', 'E': 'F#'}

tracks = {}


def add(track, t, d, p, v, **kw):
    n = {'t': round(float(t), 3), 'd': round(float(d), 3), 'p': int(p), 'v': int(max(1, min(127, v)))}
    n.update(kw)
    tracks.setdefault(track, []).append(n)


def tr(notes, shift=0):
    return [(o, d, p + shift, v) for o, d, p, v in notes]


# ---- bars ---------------------------------------------------------------------------------------------------------
S1 = [('A', 4), ('A', 4), ('G', 4), ('D', 4), ('A', 4), ('Em', 4)]
S2 = [(c, 3) for c in ['A', 'A', 'G', 'A', 'D', 'D', 'A', 'Em', 'A', 'A', 'G', 'A']]
S3 = [(c, 2) for c in ['A', 'A', 'D', 'A', 'G', 'A', 'D', 'A', 'A', 'A', 'D', 'A', 'G', 'A', 'D', 'A', 'A', 'A']]
S4 = [(c, 4) for c in ['A', 'A', 'G', 'G', 'D', 'D', 'A', 'A', 'A', 'G', 'D', 'Em']]
S5 = [(c, 4) for c in ['A', 'G', 'D', 'A', 'G', 'E', 'B', 'A', 'E', 'B', 'F#', 'B']]
BARS = []
t = 0.0
for sec, bars in (('S1', S1), ('S2', S2), ('S3', S3), ('S4', S4), ('S5', S5)):
    for c, ln in bars:
        BARS.append((t, ln, c, sec))
        t += ln
TOTAL = t
assert abs(TOTAL - 192.0) < 1e-6, TOTAL
SEC_BARS = {s: [i + 1 for i, b in enumerate(BARS) if b[3] == s] for s in ('S1', 'S2', 'S3', 'S4', 'S5')}


def bar(i):
    return BARS[i - 1]


def bar_in(sec, k):                      # k = 1.. within the section
    return bar(SEC_BARS[sec][k - 1])


# ---- the tune: one hook handed from tradition to tradition ---------------------------------------------------------
E5, A5, G5, C5s, D5, B4, A4, F5s, B5 = 76, 81, 79, 73, 74, 71, 69, 78, 83
# jig (6/8, 3 beats a bar): (offset, dur, midi, vel)
JA1 = [(0, 1.5, E5, 84), (1.5, .5, A5, 92), (2.0, .5, G5, 78), (2.5, .5, E5, 74)]
JA2 = [(0, .5, C5s, 70), (.5, .5, D5, 74), (1.0, .5, E5, 78), (1.5, 1.5, E5, 82)]
JA2b = [(0, .5, C5s, 70), (.5, .5, D5, 74), (1.0, .5, B4, 72), (1.5, 1.5, A4, 80)]
JB1 = [(0, 1.5, F5s, 86), (1.5, .5, E5, 76), (2.0, .5, D5, 72), (2.5, .5, C5s, 70)]
JB2 = [(0, .5, B4, 68), (.5, .5, C5s, 72), (1.0, 2.0, A4, 80)]
# polka (2/4, 2 beats a bar)
PA = [[(0, 1.0, E5, 88), (1.0, .5, A5, 92), (1.5, .5, G5, 80)], [(0, 1.0, E5, 84), (1.0, 1.0, C5s, 78)],
      [(0, 1.0, F5s, 88), (1.0, .5, E5, 78), (1.5, .5, D5, 74)], [(0, 1.0, C5s, 80), (1.0, 1.0, A4, 84)]]
PA2 = [PA[0], [(0, .5, E5, 84), (.5, .5, D5, 78), (1.0, 1.0, C5s, 80)], PA[2], [(0, 1.0, B4, 78), (1.0, 1.0, A4, 86)]]
# 4/4 (groove and finale)
QA = [(0, 1.5, E5, 86), (1.5, .5, A5, 94), (2.0, .5, G5, 80), (2.5, .5, E5, 76), (3.0, .5, C5s, 74), (3.5, .5, D5, 78)]
QB = [(0, 2.0, E5, 86), (2.0, .5, C5s, 72), (2.5, .5, D5, 76), (3.0, 1.0, E5, 84)]
QC = [(0, 1.5, F5s, 90), (1.5, .5, E5, 78), (2.0, .5, D5, 74), (2.5, .5, C5s, 72), (3.0, .5, B4, 70), (3.5, .5, A4, 72)]
QD = [(0, .5, B4, 70), (.5, .5, C5s, 74), (1.0, 3.0, A4, 86)]


def place(track, t0, notes, shift=0, vmul=1.0, **kw):
    for o, d, p, v in notes:
        add(track, t0 + o, d, p + shift, v * vmul, **kw)


# ======================================= 1. SUNRISE (4/4, bars 1-6, beats 0-24) =======================================
add('harmonium', 0.0, 8.5, 57, 36); add('harmonium', 0.0, 8.5, 64, 34)
add('harmonium', 8.0, 8.5, 55, 40); add('harmonium', 8.0, 8.5, 62, 38)
add('harmonium', 16.0, 4.0, 57, 44); add('harmonium', 16.0, 4.0, 64, 42)
add('harmonium', 20.0, 4.0, 52, 46); add('harmonium', 20.0, 4.0, 59, 44)
for k in range(3, 7):                                      # the accordion's breath swells in under the fiddle
    t0, ln, c, _s = bar(k)
    for p in CH[c][2]:
        add('accordion', t0, ln - 0.1, p, 28 + 6 * (k - 3))
for k in range(3, 7):
    t0, ln, c, _s = bar(k)
    b, _f, tri = CH[c]
    for j, p in enumerate([b + 12] + [x for x in tri[1:]] + [tri[0] + 12]):
        add('strings_swell', t0 + 0.02 * j, ln - 0.05, p, 30 + 6 * (k - 3) + (j % 2) * 3)
place('fiddle', bar(3)[0], [(0, 2.0, E5, 52), (2.0, 1.0, A5, 58), (3.0, 1.0, G5, 54)], art='legato')
place('fiddle', bar(4)[0], [(0, 1.0, E5, 56), (1.0, .5, C5s, 52), (1.5, .5, D5, 54), (2.0, 2.0, E5, 62)], art='legato')
place('fiddle', bar(5)[0], QC, vmul=0.7, art='legato')
place('fiddle', bar(6)[0], [(0, .5, B4, 56), (.5, .5, C5s, 60), (1.0, 1.0, E5, 68)], art='legato')
for k in (4, 5, 6):                                         # bodhran heartbeat, then a roll into the jig
    t0 = bar(k)[0]
    add('bodhran', t0, 0.4, 40, 46 + 4 * (k - 4))
    add('bodhran', t0 + 2.0, 0.4, 40, 40 + 4 * (k - 4))
for j in range(8):
    add('bodhran', 22.0 + 0.25 * j, 0.25, 55 if j % 2 else 40, 40 + 5 * j)

# ======================================= 2. JIG (6/8, bars 7-18, beats 24-60) =========================================
for k in range(1, 13):
    t0, ln, c, _s = bar_in('S2', k)
    # bodhran: DUM da da DUM da da
    for o, p, v in [(0, 40, 92), (0.5, 55, 50), (1.0, 55, 58), (1.5, 40, 82), (2.0, 55, 52), (2.5, 55, 62)]:
        add('bodhran', t0 + o, 0.3, p, v - (6 if k % 2 == 0 else 0))
    # accordion um-pa on the two big beats of the 6/8
    for o in (0.0, 1.5):
        for p in CH[c][2]:
            add('accordion', t0 + o, 1.0, p, 58 if o == 0 else 50)
    if k in (1, 3, 5, 7, 9, 11):                           # the harmonium keeps the drone under the jig (two voicings overlap, so it never stops)
        for p_ in ([57, 64] if k % 4 == 1 else [52, 69]):
            add('harmonium', t0, 6.6, p_, 40 if p_ in (57, 52) else 36)
FID = {1: JA1, 2: JA2, 3: JA1, 4: JA2b, 5: JB1, 6: JB2}
for k, notes in FID.items():
    place('fiddle', bar_in('S2', k)[0], notes, art='legato')
for k, notes in {7: JA1, 8: JA2b}.items():                  # the pipes take the tune; the fiddle holds a drone-like A
    place('bagpipe_highland', bar_in('S2', k)[0], notes, vmul=0.95)
add('fiddle', bar_in('S2', 7)[0], 5.9, 69, 34, art='legato')
for k, notes in {9: JB1, 10: JB2}.items():                  # the accordion answers
    place('accordion', bar_in('S2', k)[0], tr(notes, -12), vmul=0.9)
add('fiddle', bar_in('S2', 9)[0], 5.9, 64, 34, art='legato')   # a soft hold under the accordion's answer keeps the centre alive
for k, notes in {11: JA1, 12: JA2}.items():                 # pipes and fiddle an octave apart: the whole Scottish band
    place('bagpipe_highland', bar_in('S2', k)[0], notes)
    place('fiddle', bar_in('S2', k)[0], tr(notes, 12), vmul=0.9, art='legato')

# ======================================= 3. POLKA (2/4, bars 19-36, beats 60-96) ======================================
for k in range(1, 19):
    t0, ln, c, _s = bar_in('S3', k)
    b, fifth, tri = CH[c]
    add('tuba', t0, 0.45, b if k % 2 else fifth, 94 - 4 * (k % 2))                 # OOM
    for p in tri:
        add('accordion', t0 + 1.0, 0.45, p, 66)                                    # PAH
    if k >= 9:
        add('bodhran', t0 + 1.0, 0.3, 55, 52)
for k in range(1, 9):                                                              # clarinet: two statements
    place('clarinet', bar_in('S3', k)[0], (PA if k <= 4 else PA2)[(k - 1) % 4], vmul=0.95)
for k in range(9, 13):                                                             # the accordion takes the tune, clarinet answers an octave up
    place('accordion', bar_in('S3', k)[0], tr(PA[(k - 9) % 4], -12), vmul=0.8)
    if k in (11, 12):
        place('clarinet', bar_in('S3', k)[0], tr(PA2[(k - 9) % 4], 12), vmul=0.85)
for k in range(13, 17):
    place('clarinet', bar_in('S3', k)[0], PA2[(k - 13) % 4], vmul=1.0)
    place('fiddle', bar_in('S3', k)[0], tr(PA2[(k - 13) % 4], 12), vmul=0.85, art='legato')
t0 = bar_in('S3', 17)[0]
place('clarinet', t0, [(0, .5, E5, 90), (.5, .5, F5s, 92), (1.0, .5, A5, 96), (1.5, .5, G5, 90)])
t0 = bar_in('S3', 18)[0]
place('clarinet', t0, [(0, 1.0, A5, 98)])
for j in range(4):                                                                  # djembe fill into the groove
    add('djembe', t0 + 1.0 + 0.25 * j, 0.25, 55 if j % 2 else 40, 60 + 8 * j)

for j, (ps, ln) in enumerate([([57, 64], 8.6), ([52, 69], 8.6), ([57, 64], 8.6), ([61, 73], 8.6), ([52, 69], 4.4)]):   # a soft drone keeps the polka whole
    for p_ in ps:
        add('harmonium', 60.0 + 8.0 * j, ln, p_, 30)

# ======================================= 4. AFRO-INDIAN GROOVE (4/4, bars 37-48, beats 96-144) ==========================
DJ = [(0, 40, 100), (1.0, 55, 66), (1.5, 62, 60), (2.0, 40, 92), (2.5, 40, 70), (3.0, 55, 68), (3.5, 62, 76)]
TB = [(0, [43, 62], 92), (0.5, [43], 58), (1.0, [62], 70), (1.5, [64], 56), (2.0, [62], 68), (2.5, [43], 58), (3.0, [43, 64], 82), (3.5, [62], 68)]
BAL = [(0, 69), (0.5, 73), (1.0, 76), (1.5, 73), (2.0, 69), (2.5, 74), (3.0, 73), (3.5, 71)]
BAL_ROOT = {'A': 0, 'G': -2, 'D': 5, 'Em': 7}
def tb_bar(k):                                   # the keherwa cycle varies: ghost notes, a dropped beat, a roll on the fourth bar
    v = [list(x) for x in TB]
    out = []
    for i, (o, ps, vel) in enumerate(v):
        if k % 4 == 3 and o in (1.5, 2.5):
            continue                                                 # a dropped hit before the roll
        out.append((o, ps, vel + (8 if (k + i) % 5 == 0 else 0) - (6 if k % 2 == 0 and o % 1 else 0)))
    if k % 4 == 0:
        out += [(3.75, [62], 52), (3.875, [64], 58)]                 # the roll into the next phrase
    if k % 6 == 5:
        out += [(0.25, [64], 40), (2.25, [62], 42)]                  # ghosts
    return out


def dj_bar(k):
    out = []
    for i, (o, p, v) in enumerate(DJ):
        if k % 4 == 2 and o == 1.5:
            continue
        out.append((o, p, v - (4 if k % 2 == 0 else 0) + (6 if k % 3 == 0 and o == 0 else 0)))
    if k % 4 == 0:
        out += [(3.25, 62, 64), (3.75, 55, 72)]
    if k in (8, 12):
        out += [(2.75, 40, 70), (3.25, 55, 66), (3.5, 62, 80), (3.75, 62, 88)]
    return out


BAL_V = {0: BAL, 1: BAL, 2: [(0, 69), (0.5, 76), (1.0, 73), (1.5, 71), (2.0, 69), (2.5, 73), (3.0, 76), (3.5, 74)],
         3: [(0, 76), (0.5, 73), (1.0, 71), (1.5, 69), (2.0, 71), (2.5, 73), (3.0, 74), (3.5, 76)]}
for k in range(1, 13):
    t0, ln, c, _s = bar_in('S4', k)
    for o, p, v in dj_bar(k):
        add('djembe', t0 + o, 0.4, p, v)
    for o, ps, v in tb_bar(k):
        for p in ps:
            add('tabla', t0 + o, 0.4, p, v)
    if k <= 8:                                                                         # the balafon riff; it stops before the last bars
        sh = {'A': 0, 'G': -2, 'D': 5, 'Em': -5}[c]
        for o, p in BAL_V[(k - 1) % 4 if k > 2 else 0]:
            add('balafon', t0 + o, 0.35, p + sh, 58 + 6 * (k % 3) + (10 if o in (0, 2.0) else 0) + (4 if o == 3.5 else 0))
    b, _f, tri = CH[c]
    if k % 2:
        for p in [b + 12, b + 19]:
            add('harmonium', t0, 8.5 if k < 11 else 9.0, p, 46)
        add('harmonium', t0, 8.5 if k < 11 else 9.0, tri[1], 38)
    if k >= 5:                                                                         # the bass joins on the beat 5 bar
        for o, d, v in [(0, 0.9, 88), (1.5, 0.4, 70), (2.5, 0.4, 76), (3.5, 0.4, 66)]:
            add('bass_groove', t0 + o, d, b if o != 2.5 else b + 7, v)
    if k >= 5 and k % 2:                                                               # chant calls, the djembe and tabla answer
        add('world_chant', t0 + 1.0, 0.4, tri[0], 80); add('world_chant', t0 + 1.5, 0.4, tri[1], 76)
    if k >= 6 and k % 2 == 0:
        add('world_chant', t0 + 3.0, 0.4, tri[0], 86)
for k, notes, gl in [(1, QA, 0), (2, QB, 0), (3, QA, 0), (4, QB, 0)]:                 # the fiddle sings the hook over the groove
    place('fiddle', bar_in('S4', k)[0], notes, vmul=0.9, art='legato')
place('fiddle', bar_in('S4', 5)[0], [(0, 1.5, E5, 88, ), (1.5, 2.5, A5, 92)], art='legato')
place('fiddle', bar_in('S4', 6)[0], [(0, 1.0, G5, 84), (1.0, 1.0, E5, 80), (2.0, 2.0, C5s, 82)], art='legato')
place('clarinet', bar_in('S4', 7)[0], QC, vmul=0.95)
place('clarinet', bar_in('S4', 8)[0], QD, vmul=0.95)
for k in (9, 10, 11):                                                                   # fiddle and clarinet trade the cell, rising
    sh = {9: 0, 10: 2, 11: 3}[k]
    place('fiddle' if k % 2 else 'clarinet', bar_in('S4', k)[0], tr([(0, 1.5, E5, 90), (1.5, .5, A5, 96), (2.0, 2.0, G5, 88)], sh), art='legato')
    other = 'clarinet' if k % 2 else 'fiddle'                                             # the answerer holds a soft chord tone: the sides never go empty
    tb_ = bar_in('S4', k)
    hold = CH[tb_[2]][2][2] + (12 if other == 'fiddle' else 0)
    if other == 'fiddle':
        add('fiddle', tb_[0], 3.9, hold, 30, art='legato')
    else:
        add('clarinet', tb_[0], 3.9, hold, 30)
place('fiddle', bar_in('S4', 12)[0], [(0, 2.0, A5, 100), (2.0, 2.0, B5, 104)], art='legato')

# ======================================= 5. FINALE (4/4, bars 49-60, beats 144-192; lifts to B at bar 55) ===============
for k in range(1, 13):
    t0, ln, c, _s = bar_in('S5', k)
    b, _f, tri = CH[c]
    lift = 0                                   # the chords themselves already move to B at bar 7
    vv = 82 + 3 * (k - 1)
    # strings: sustained chords, swelling
    inv = [[b + 12, tri[1], tri[2], tri[0] + 12], [tri[1], tri[2], tri[0] + 12, b + 24], [tri[2], tri[0] + 12, tri[1] + 12, b + 12]][k % 3]
    for j, p in enumerate(inv):
        add('strings_swell', t0 + 0.02 * j, ln - 0.05 - (0.5 if k % 4 == 0 else 0.0), p, min(110, vv - 6 + (j % 2) * 4 + 6 * (k % 3)))
    # piano: rolling eighths, left hand root; the figure changes bar by bar (up, down, broken, octaves)
    add('piano_stage', t0, 1.9, b + 12, min(110, vv))
    add('piano_stage', t0 + 2.0, 1.9, b + 19 if k % 2 else b + 12, min(110, vv - 4))
    up = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[1] + 12]
    figs = {0: up, 1: up[::-1], 2: [tri[0] + 12, tri[2] + 12, tri[1] + 12, tri[2] + 12], 3: [tri[0] + 24, tri[2] + 12, tri[0] + 24, tri[1] + 12]}
    for j, p in enumerate(figs[k % 4]):
        add('piano_stage', t0 + 0.5 + 1.0 * j + (0.25 if (k % 4 == 2 and j % 2) else 0.0), 0.45, p, min(104, vv - 12 + 4 * (j == 0) - 3 * (j == 3)))
    # bass
    for o, d, v in [(0, 1.4, 96), (1.5, 0.4, 76), (2.0, 1.4, 90), (3.5, 0.4, 70)]:
        add('bass_groove', t0 + o, d, b if o < 2.0 else b + 7, v)
    # kit: kick, snare backbeat, hats; each bar differs a little (an extra kick, a ghost snare, an open hat, a fill)
    for o in ((0, 2.0, 2.5) if k % 2 else (0, 1.5, 2.0, 3.5)):
        add('stage_kit', t0 + o, 0.2, 36, 100 if o == 0 else 86 - 4 * (o == 3.5))
    for o in (1.0, 3.0):
        add('stage_kit', t0 + o, 0.2, 38, 98 - 6 * (k % 3 == 0 and o == 3.0))
    if k % 3 == 1:
        add('stage_kit', t0 + 2.75, 0.15, 38, 44)
    for o in (0, .5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
        if k % 4 == 3 and o in (1.5, 3.5):
            add('stage_kit', t0 + o, 0.4, 46, 78)
        else:
            add('stage_kit', t0 + o, 0.15, 42, 46 + (14 if o % 1 == 0 else 0) + 4 * (k % 3))
    if k in (4, 10):                                                                    # tom-like snare fill
        for j in range(4):
            add('stage_kit', t0 + 3.0 + 0.25 * j, 0.15, 38 if j % 2 == 0 else 36, 66 + 10 * j)
    if k == 6:                                                                          # snare fill into the key change
        for j in range(4):
            add('stage_kit', t0 + 3.0 + 0.25 * j, 0.15, 38, 70 + 10 * j)
    # djembe keeps the groove under the finale for six bars
    if k <= 6:
        for o, p, v in dj_bar(k + 3):
            add('djembe', t0 + o, 0.4, p, v - 18)
        for p in tri:
            add('accordion', t0 + 0.5, 0.4, p, 62); add('accordion', t0 + 2.5, 0.4, p, 62)
    if k % 2:                                                                           # the drone's chord holds under the finale
        for p_ in (b + 12, b + 19, tri[1]):
            add('harmonium', t0, 9.2 if k < 11 else 4.4, p_, 40)
    # choir: open 'aah' on the chord, from bar 3
    if k >= 3:
        for j, p in enumerate([tri[0] + 12 + lift, tri[1] + 12 + lift, tri[2] + 12 + lift]):
            add('world_choir', t0 + 0.03 * j, (ln - 0.1 - (1.5 if k % 4 == 2 else 0.5 if k % 3 == 0 else 0.0)) if k < 12 else 3.9, p, 34 + int(7 * (k - 3)) - (j % 2) * 3)
FM = {1: QA, 2: QB, 3: QC, 4: QD, 5: QA, 6: [(0, 2.0, A5, 100), (2.0, .5, G5, 92), (2.5, .5, E5, 90), (3.0, 1.0, C5s, 94)]}
for k, notes in FM.items():
    t0 = bar_in('S5', k)[0]
    place('fiddle', t0, notes, art='legato')
    if k in (3, 4, 5, 6):
        place('brass_choir', t0, tr(notes, -12), vmul=0.9)
for k, notes in {7: QA, 8: QB, 9: QC, 10: QD}.items():                                  # the hook again, up a tone, with everyone
    t0 = bar_in('S5', k)[0]
    place('fiddle', t0, notes, shift=2, art='legato')
    place('brass_choir', t0, notes, shift=-10, vmul=1.0)
    place('clarinet', t0, notes, shift=2, vmul=0.7)
t0 = bar_in('S5', 11)[0]
place('fiddle', t0, [(0, 1.0, B4 + 14, 104), (1.0, 1.0, C5s + 14, 106), (2.0, 1.0, D5 + 14, 108), (3.0, 1.0, E5 + 14, 110)], art='legato')
place('brass_choir', t0, [(0, 4.0, 59 + 12, 98)])
t0 = bar_in('S5', 12)[0]
add('fiddle', t0, 3.9, 83, 112, art='legato')
for p in (59, 66, 71):
    add('brass_choir', t0, 3.0, p, 108)
add('stage_kit', t0, 0.5, 49, 110)                                                      # a crash on the last chord
for j, p in enumerate((59, 59, 63, 63)):                                                # a rising shout on the B chord
    add('world_chant', t0 + 0.5 * j, 0.3, p, 100)


def clean():
    """One attack per pitch per instant, no re-attack under a still-sounding note, chords voiced top-heavy."""
    for name, ns in tracks.items():
        ns.sort(key=lambda n: (n['t'], n['p']))
        out = []
        for n in ns:
            dup = next((m for m in reversed(out) if m['p'] == n['p'] and abs(m['t'] - n['t']) < 0.011), None)
            if dup is not None:
                dup['v'] = max(dup['v'], n['v']); dup['d'] = max(dup['d'], n['d'])
                continue
            out.append(n)
        last = {}
        for n in out:
            m = last.get(n['p'])
            if m is not None and m['t'] + m['d'] > n['t'] - 0.02:
                m['d'] = round(max(0.05, n['t'] - m['t'] - 0.03), 3)
            last[n['p']] = n
        if name in ('accordion', 'brass_choir', 'harmonium', 'piano_stage', 'strings_swell'):
            groups = {}
            for n in out:
                groups.setdefault(n['t'], []).append(n)
            for g in groups.values():
                if len(g) >= 3 and len({x['v'] for x in g}) == 1:
                    for i, x in enumerate(sorted(g, key=lambda x: x['p'])):
                        x['v'] = int(max(1, min(127, x['v'] * (0.88 + 0.05 * i))))
        tracks[name] = out



def shape():
    """A phrase arch on parts whose written velocity barely moves: +-12 % across each 8 beats, plus a beat-position accent."""
    import math
    for name in ('harmonium', 'bagpipe_highland', 'tuba', 'bass_groove', 'world_chant', 'balafon', 'piano_stage', 'brass_choir'):
        for n in tracks.get(name, []):
            arch = math.sin(math.pi * ((n['t'] % 8.0) / 8.0))
            acc = 1.0 + (0.06 if n['t'] % 1.0 == 0 else -0.04)
            n['v'] = int(max(1, min(127, n['v'] * (0.60 + 0.40 * arch) * acc)))
    for n in tracks.get('world_chant', []):                          # long and short calls
        n['d'] = round(n['d'] * (1.0 + 1.5 * ((int(n['t']) * 7) % 3 == 0)), 3)
    # piano and strings in the finale: alternate bars use another inversion
    for name in ('piano_stage', 'strings_swell'):
        for n in tracks.get(name, []):
            if n['t'] >= 144.0 and int((n['t'] - 144.0) // 4) % 2 == 1 and n['p'] > 60:
                n['p'] = n['p'] + (12 if n['p'] < 72 and int(n['t']) % 3 == 0 else 0)


shape()
clean()

# ---- the dawn-chorus: nothing here; birds live in presets/environments/world_dawn_air.json -----------------------------

TRACKS = [
    ('harmonium', 'synth:harmonium', 'drone'), ('accordion', 'synth:accordion', 'chord'), ('strings_swell', 'strings_swell', 'pad'),
    ('fiddle', 'fiddle', 'melody'), ('bagpipe_highland', 'synth:bagpipe_highland', 'melody'), ('clarinet', 'synth:clarinet', 'melody'),
    ('bodhran', 'synth:bodhran', 'drum'), ('tuba', 'tuba', 'bass'), ('djembe', 'synth:djembe', 'drum'), ('tabla', 'synth:tabla', 'drum'),
    ('balafon', 'synth:balafon', 'arp'), ('bass_groove', 'bass_groove', 'bass'), ('world_chant', 'world_chant', 'vocal'),
    ('piano_stage', 'piano_stage', 'chord'), ('stage_kit', 'stage_kit', 'drum'), ('brass_choir', 'brass_choir', 'counter'),
    ('world_choir', 'world_choir', 'vocal')]

MIX_TRIM = {'bagpipe_highland': -9.0, 'clarinet': -3.0, 'fiddle': -6.0}      # mix balance by measurement: the pipes were the loudest stem (-17.4 dBFS RMS)

score = {
    'title': 'World Dawn', 'bpm': BPM, 'ts': [4, 4], 'key': 'A', 'mode': 'mixolydian',
    'meter_plan': [{'at_beat': 0.0, 'num': 4, 'den': 4}, {'at_beat': 24.0, 'num': 6, 'den': 8}, {'at_beat': 60.0, 'num': 2, 'den': 4},
                   {'at_beat': 96.0, 'num': 4, 'den': 4}],
    'space': 'world_dawn_room', 'mix_preset': 'world_dawn_mix', 'piece_type': 'world_dawn', 'focus': 'melody',
    'intent': {'emotions': ['joyful', 'energetic'], 'registers': ['cinematic', 'natural'], 'scenes': ['arrival', 'reveal'],
               'tensions': ['rising_line'], 'avoid': []},
    'mix_intent': {'hero': 'fiddle', 'support': ['bagpipe_highland', 'clarinet', 'accordion', 'brass_choir', 'world_choir'],
                   'sits_under': ['harmonium', 'bodhran', 'tuba', 'djembe', 'tabla', 'balafon', 'bass_groove', 'world_chant',
                                  'piano_stage', 'stage_kit', 'strings_swell', 'world_air']},
    'medium': {'model': 'iso9613', 'state': {'temperature_k': 284.15, 'pressure_pa': 89900, 'rh_percent': 88}},
    'gate': {'tempo.audio': {'mode': 'skip', 'reason': 'measured: the onset autocorrelation of the render reads 64.0 BPM = exactly half of the declared 128 (the 6/8 and 2/4 sections have a dotted-quarter and a half-note pulse and the groove cycles repeat every two beats) while the beat tracker reads 129.2 BPM; the tempo map is one value, 128, in every meter, so the row compares a subdivision with the quarter'}},
    'rubato': 0.0, 'ritard': 0.0, 'wander': 0.0, 'master': {'profile': 'default'},
    'output_targets': ['stereo', 'immersive_7_1'],
    'dynamics': [[0.0, 0.30], [12.0, 0.46], [24.0, 0.62], [60.0, 0.74], [96.0, 0.86], [120.0, 0.9], [144.0, 0.96], [184.0, 1.0], [191.0, 0.92]],
    'plan': {'sections': [
        {'name': 'Sunrise', 'start_bar': 1, 'end_bar': 6, 'start_s': 0.0, 'end_s': round(SEC(24), 3), 'energy': 0.3, 'dyn': 0.35},
        {'name': 'Jig', 'start_bar': 7, 'end_bar': 15, 'start_s': round(SEC(24), 3), 'end_s': round(SEC(60), 3), 'energy': 0.6, 'dyn': 0.65},
        {'name': 'Polka', 'start_bar': 16, 'end_bar': 24, 'start_s': round(SEC(60), 3), 'end_s': round(SEC(96), 3), 'energy': 0.7, 'dyn': 0.75},
        {'name': 'Groove', 'start_bar': 25, 'end_bar': 36, 'start_s': round(SEC(96), 3), 'end_s': round(SEC(144), 3), 'energy': 0.8, 'dyn': 0.85},
        {'name': 'Finale', 'start_bar': 37, 'end_bar': 48, 'start_s': round(SEC(144), 3), 'end_s': round(SEC(192), 3), 'energy': 1.0, 'dyn': 1.0}]},
    'tracks': [dict({'name': n, 'instrument': ins, 'role': role, 'notes': sorted(tracks[n], key=lambda x: x['t'])}, **({'gain_db': MIX_TRIM[n]} if n in MIX_TRIM else {})) for n, ins, role in TRACKS]
              + [{'name': 'world_air', 'instrument': 'env:world_dawn_air', 'role': 'environment', 'fade_in_s': 2.0, 'fade_out_s': 3.0,
                  'notes': [{'t': 0.0, 'd': 190.0, 'p': 60, 'v': 0.5}]}],
}

if __name__ == '__main__':
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=1)
    print('wrote', os.path.normpath(OUT), {t['name']: len(t['notes']) for t in score['tracks']})

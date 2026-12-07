"""Black Jaguar: writes scores/chase_score.json (the direction sheet direction/direction_chase.json is hand-written, not touched here).
45 bars of 4/4 at a locked 134 BPM, pure music (no sound effects). Urgency comes from subdivision density: quarters, eighths, sixteenths.
Sections (0-based bars): stare 0-5, build 6-11, chase 12-23, climax 24-30, close 31-37 (lifted a half step), outro 38-44. Notes are in beats."""
import json
import pathlib
import random

root = pathlib.Path(__file__).resolve().parent.parent
rng = random.Random(21)  # fixed seed: the same loose drums every run
CH = {'Dm': (2, 5, 9), 'Eb': (3, 7, 10), 'F': (5, 9, 0), 'Gm': (7, 10, 2), 'A': (9, 1, 4)}  # D Phrygian / harmonic minor
SECTIONS = [
    ('stare', ['Dm'] * 6),
    ('build', 'Dm Dm Eb Dm Dm Eb'.split()),
    ('chase', 'Dm Dm Eb Dm F Eb Gm A Dm Eb Gm A'.split()),
    ('climax', 'Dm Eb Dm Eb F Gm A'.split()),
    ('close', 'Dm Eb Dm A Eb Dm A'.split()),
    ('outro', ['Dm'] * 7),
]
CHORDS, START = [], {}
for name, cs in SECTIONS:
    START[name] = len(CHORDS)
    CHORDS += cs
assert len(CHORDS) == 45


def shift(bar):  # the close call is lifted a half step (D to Eb) to raise the tension; the outro returns to D
    return 1 if START['close'] <= bar < START['outro'] else 0


def near(pc, target):
    base = target - ((target - pc) % 12)
    return base if target - base <= base + 12 - target else base + 12


def tone(bar, k, target):  # k: 0 root, 1 third, 2 fifth
    return near(CH[CHORDS[bar]][k] + shift(bar), target + shift(bar))


def bars(sec):
    s = START[sec]
    return range(s, s + len(dict(SECTIONS)[sec]))


def loose(t, amt=0.015, lag=0.0):  # human looseness in beats (~7 ms at 134 BPM); lag > 0 sits a little behind the beat
    return t + lag + rng.uniform(-amt, amt)


def vel(v, spread=7):
    return max(1, min(127, int(v + rng.uniform(-spread, spread))))


INSTR = ('jag_violins_trem', 'jag_violins_stac', 'jag_violins_harm', 'jag_violas_stac', 'jag_celli_marc', 'jag_celli_sus', 'jag_celli_legno',
         'jag_basses_stac', 'jag_basses_sus', 'jag_horns_marc', 'jag_horns_sus', 'jag_trombones_marc', 'jag_trombones_sus', 'jag_flutes_run',
         'jag_timpani', 'jag_bassdrum', 'jag_conga')
T = {n: [] for n in INSTR}
BD, CONGA = 36, 63  # General MIDI drum keys: kick and open high conga
D2 = 38
RUN = (74, 75, 77, 79, 81, 82, 84, 86)  # D Phrygian climb for the flute runs (branches whipping past)


def ped(b):
    return D2 + shift(b)


def roll(b, t0, n=8, step=.125, lo=46, span=70):  # exponential crescendo with alternating accents: a swell, not a machine-gun run
    T['jag_timpani'] += [(loose(b * 4 + t0 + k * step, .01), step, D2 + shift(b), int(lo + span * (k / (n - 1)) ** 1.6 + (4 if k % 2 == 0 else -4)))
                         for k in range(n)]


def flute_run(b, t0=3.0):
    T['jag_flutes_run'] += [(b * 4 + t0 + k * .125, .1, RUN[k] + shift(b), int(62 + 5 * k)) for k in range(8)]


# ================= the stare (beats 0-23, about 10 s): a low D drone, then one high voice rises from nothing to full and is CUT.
# A5 tremolo swells quiet -> full, a glassy A6 harmonic joins above, a cello D3 rises under them. At beat 23 everything stops for one beat.
for t, d, v in ((2, 4, 30), (6, 4, 46), (10, 4, 68), (14, 4, 94), (18, 4, 104), (22, 1, 114)):
    T['jag_violins_trem'].append((t, d, 81, v))
T['jag_violins_harm'] += [(10, 6, 93, 44), (16, 7, 93, 84)]
T['jag_celli_sus'] += [(6, 6, 50, 52), (12, 11, 50, 92)]
T['jag_basses_sus'] += [(0, 12, D2, 34), (12, 11, D2, 62)]

# ================= build (bars 6-11): the jaguar pulse, a D-Eb minor second: quarters, then eighths, col legno rattle, a timpani swell
for i, b in enumerate(bars('build')):
    T['jag_violins_trem'].append((b * 4, 4, 81, 44 + 3 * i))
    if i < 2:  # quarters
        T['jag_basses_stac'] += [(b * 4 + k, .2, D2 + (k % 2), 46 + 3 * i + 3 * k) for k in range(4)]
    else:  # eighths in the cellos, the basses keep the quarters
        rt = tone(b, 0, 62)  # an octave above the bass pedal: a semitone against the pedal's own D3 harmonic made a rough 9 Hz beat
        T['jag_celli_marc'] += [(b * 4 + k * .5, .15, rt + (0, 0, 7, 0, 0, 0, 7, 0)[k], 70 + 2 * i if k % 4 == 0 else 58 + 2 * i) for k in range(8)]
        T['jag_basses_stac'] += [(b * 4 + k, .2, D2 + (k % 2), 62) for k in range(4)]
    if i >= 2:  # col legno cellos: the bush rattle, ragged sixteenths
        for k in range(16):
            if rng.random() > .45:
                T['jag_celli_legno'].append((loose(b * 4 + k * .25, .02), .12, tone(b, 0, 74), vel(46 + 3 * i, 8)))
T['jag_violins_harm'] += [(8 * 4 + 1.5, 3, 88, 40), (9 * 4 + 2, 3, 93, 44), (10 * 4 + .5, 3, 86, 48)]
T['jag_basses_sus'].append((24, 24, D2, 50))
T['jag_timpani'].append((8 * 4, 2, D2, 58))
roll(11, 2.0, n=12, step=.1667, lo=40, span=76)  # the swell into the chase

# ================= the chase (bars 12-23): marcato eighth cellos, horn and trombone accents, drums that follow the strings, flute runs.
# The inner voice climbs A -> Bb -> B -> C (violas, held by the horns) over the low D pedal.
C0, SPAN = START['chase'], 26


def inner(b):
    return 69 + min(3, (b - C0) * 4 // SPAN)


def drums_a(b, i):
    g = 1.0 + 0.03 * i
    if i % 4 != 3:
        T['jag_bassdrum'] += [(loose(b * 4, lag=.01), .5, BD, vel(96 * g)), (loose(b * 4 + 2, lag=.01), .5, BD, vel(84 * g))]
        T['jag_conga'] += [(loose(b * 4 + 1.5, lag=.02), .3, CONGA, vel(60, 8)), (loose(b * 4 + 3.5, lag=.02), .3, CONGA, vel(56, 8))]
        if i % 2 == 1:
            T['jag_bassdrum'].append((loose(b * 4 + 3.5), .3, BD, vel(66)))
    else:  # fill bar: the bass drum thins out, the conga talks
        T['jag_bassdrum'].append((loose(b * 4), .5, BD, vel(90)))
        T['jag_conga'] += [(loose(b * 4 + k * .5, .02), .2, CONGA, vel(52 + 5 * k, 6)) for k in range(1, 8)]


for b in bars('chase'):
    i = b - C0
    rt, fifth = tone(b, 0, 50), tone(b, 2, 57)
    pat = [rt, rt, fifth, rt, rt, rt, fifth, rt]
    T['jag_celli_marc'] += [(b * 4 + k * .5, .45, p, 92 if k in (0, 4) else 72) for k, p in enumerate(pat)]
    T['jag_basses_stac'] += [(b * 4, .5, tone(b, 0, 38), 88), (b * 4 + 2, .5, tone(b, 0, 38), 76)]
    T['jag_violas_stac'] += [(b * 4 + k + .5, .3, inner(b), 66) for k in range(4)]
    T['jag_violins_stac'] += [(b * 4 + k, .3, tone(b, 2, 81), 84 if k == 0 else 74) for k in range(4)]
    T['jag_violins_trem'].append((b * 4, 4, tone(b, 0, 74), 60 + i))
    if i % 2 == 0:
        T['jag_horns_marc'] += [(b * 4, .5, tone(b, 0, 62), 92), (b * 4 + 1.5, .5, tone(b, 2, 69), 88), (b * 4 + 2.5, 1.5, tone(b, 0, 62), 94)]
    if i >= 4:
        T['jag_trombones_marc'].append((b * 4, 1.5, tone(b, 0, 50), 80))
    if i % 4 == 0:
        T['jag_timpani'].append((b * 4, 2, D2, 96))
    if i in (3, 7):
        roll(b, 3.0)
    if i in (1, 5, 9):
        flute_run(b)
    drums_a(b, i)

# ================= climax (bars 24-30) and close (bars 31-37): sixteenth spiccato strings, syncopated conga and timpani
SYNC = (0, .75, 1.5, 2, 2.75, 3.5)  # 3+3+2 syncopation
for b in list(bars('climax')) + list(bars('close')):
    cl = b >= START['close']
    rt = tone(b, 0, 50)
    T['jag_celli_marc'] += [(b * 4 + k * .25, .18, rt, 100 if k % 4 == 0 else 78) for k in range(16)]
    T['jag_basses_stac'] += [(b * 4, 2, tone(b, 0, 38), 98), (b * 4 + 2, 2, tone(b, 0, 38), 90)]
    r74 = tone(b, 0, 74)  # stepwise spiccato figure (root, b2, minor 3rd, b2): the top note is the loudest
    T['jag_violins_stac'] += [(b * 4 + k * .25, .12, r74 + (0, 1, 3, 1)[k % 4], (88, 92, 102, 92)[k % 4]) for k in range(16)]
    T['jag_violins_trem'].append((b * 4, 4, tone(b, 1, 86), 86 if cl else 74))
    T['jag_violas_stac'] += [(b * 4 + k + .5, .3, inner(b), 76) for k in range(4)]
    T['jag_horns_marc'].append((b * 4, 3.5, tone(b, 0, 62), 100 if cl else 94))
    T['jag_trombones_marc'].append((b * 4, 3.5, tone(b, 2, 55), 96 if cl else 88))
    for t, v in ((0, 106), (1.5, 88), (2, 96), (3.5, 92)) if cl else ((0, 104), (1.5, 84), (3.5, 90)):
        T['jag_timpani'].append((loose(b * 4 + t, lag=.01), .4, D2 + shift(b), vel(v, 4)))
    for t in (0, 1, 2, 3) if cl else (0, 2):
        T['jag_bassdrum'].append((loose(b * 4 + t, lag=.01), .3, BD, vel(104 if t == 0 else 92, 5)))
    if cl:
        T['jag_bassdrum'].append((loose(b * 4 + 3.5), .3, BD, vel(78, 5)))
    for t in SYNC:
        T['jag_conga'].append((loose(b * 4 + t, .015, lag=.02), .15, CONGA, vel(72 if t in (0, 1.5, 2.75) else 54, 10)))
    for k in range(16):  # sparse sixteenth ghosts between the accents
        if k % 4 and (k * .25) not in SYNC and rng.random() > .55:
            T['jag_conga'].append((loose(b * 4 + k * .25, .02), .12, CONGA, vel(36, 8)))
    if (b - START['climax']) % 2 == 1:
        flute_run(b)
    if cl and b % 2 == 0:  # the rattle returns, ragged sixteenths, under the close call
        T['jag_celli_legno'] += [(loose(b * 4 + k * .25, .02), .12, rt, vel(60, 8)) for k in range(16) if rng.random() > .4]

# horns hold the climbing inner voice (A3 Bb3 B3 C4); a low D pedal under the chase, climax and close
for span in range(4):
    lo, hi = C0 + (span * SPAN + 3) // 4, C0 + ((span + 1) * SPAN + 3) // 4
    T['jag_horns_sus'].append((lo * 4, (hi - lo) * 4, 57 + span, 66))
T['jag_basses_sus'] += [(C0 * 4, 24 * 4, D2, 52), (START['close'] * 4, 28, D2 + 1, 56)]

# the two slams that end the stop-time gaps (bar 24 and bar 31 in 0-based counting)
for bar in (START['climax'], START['close']):
    T['jag_bassdrum'].append((bar * 4, .6, BD, 120))
    T['jag_timpani'].append((bar * 4, 3, D2 + shift(bar), 112))
    T['jag_trombones_marc'].append((bar * 4, 2, 50 + shift(bar), 104))

# ================= outro: one hard hit, the chord rings and falls, every pulse stops, the forest returns alone
o0 = START['outro'] * 4
T['jag_timpani'].append((o0, 4, D2, 110))
T['jag_bassdrum'].append((o0, .6, BD, 112))
T['jag_horns_sus'].append((o0, 8, 62, 96))
T['jag_trombones_sus'].append((o0, 8, 50, 92))
T['jag_celli_sus'].append((o0, 8, 50, 90))
T['jag_violins_trem'].append((o0, 8, 81, 90))
T['jag_basses_sus'] += [(o0, 16, D2, 84), ((START['outro'] + 5) * 4, 4, D2, 30)]
T['jag_violins_harm'].append(((START['outro'] + 3) * 4, 4, 93, 32))

# stop-time gaps: two beats of near-silence before each slam. Everything stops except the high tremolo and the forest bed; long notes are cut.
GAPS = [((START['climax'] - 1) * 4 + 2.0, START['climax'] * 4), ((START['close'] - 1) * 4 + 2.0, START['close'] * 4)]
for name, tr in T.items():
    if name == 'jag_violins_trem':
        continue
    for lo, hi in GAPS:
        tr[:] = [(t, min(d, lo - t) if (t < lo and t + d > lo) else d, p, v) for t, d, p, v in tr if not (lo <= t < hi)]

FADE = {'jag_horns_sus': [[o0, 1], [o0 + 10, .35], [o0 + 20, .05]], 'jag_trombones_sus': [[o0, 1], [o0 + 10, .35], [o0 + 20, .05]],
        'jag_celli_sus': [[o0, 1], [o0 + 12, .3], [o0 + 22, .05]], 'jag_violins_trem': None, 'jag_basses_sus': None}

tracks, notes_total = [], 0
for name, ns in T.items():
    if not ns:
        continue
    p = json.loads((root / 'presets/instruments' / f'{name}.json').read_text())
    tr = dict(name=name, instrument=name, role=p['role'],
              notes=[dict(t=round(float(t), 4), d=round(float(d), 4), p=int(pi), v=int(max(1, min(127, v)))) for t, d, pi, v in sorted(ns)])
    if FADE.get(name):
        tr['dynamics'] = FADE[name]
    notes_total += len(tr['notes'])
    tracks.append(tr)
tracks.append(dict(name='forest_night', instrument='env:amazon_night_forest', role='environment', notes=[], full_length=True,
                   duck_by='jag_bassdrum', duck_db=-1.0))

score = dict(title='Black Jaguar (SoundFont)', bpm=134.0, ts=[4, 4], seed=21, key='D', mode='minor', humanize='natural',
             space='black_jaguar_room', room='forest_canopy', mix_preset='black_jaguar_mix', piece_type='cinematic_chase',
             tempo_points=[[0, 134], [152, 134], [162, 120], [172, 104], [180, 96]],
             dynamics=[[0, .45], [12, .8], [23, 1.0], [23.3, .45], [24, .6], [48, .75], [96, .95], [124, 1.0], [152, .9], [158, .55], [168, .3], [178, .15]],
             ritard=0.0, ritard_beats=0,
             master=dict(lufs=-16.0, true_peak=-1.5, tone='neutral'), tracks=tracks)
(root / 'scores/chase_score.json').write_text(json.dumps(score, indent=2))
print('wrote', len(tracks), 'tracks,', notes_total, 'notes/hits')

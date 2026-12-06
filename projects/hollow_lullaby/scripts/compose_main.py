"""Hollow Lullaby: writes scores/hollow_lullaby_score.json (notes only; sound and space live in presets/).

5/4 at 75 BPM: one bar = 5 beats = 4.0 s, 30 bars = 120.0 s.  D phrygian.  t is in quarter-note beats.
"""
import json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'scores', 'hollow_lullaby_score.json')
BAR = 5.0
S = {'Wall': (1, 6), 'Door': (7, 12), 'Inside': (13, 20), 'Cellar': (21, 24), 'Notice': (25, 30)}

def bt(bar, beat=0.0):                      # bar (1-based) + beat -> beats from the start
    return (bar - 1) * BAR + beat

# D phrygian as degree indices from D4: 0 D,1 Eb,2 F,3 G,4 A,5 Bb,6 C (octave = 7)
SC = [0, 1, 3, 5, 7, 8, 10]
def deg(d, base=62):
    o, i = divmod(d, 7)
    return base + 12 * o + SC[i]

# the hook: (degree, offset_beats, length) over two bars (10 beats)
HOOK = [(4, 0, 1.5), (3, 1.5, 1.5), (2, 3, 1), (1, 4, 1),
        (2, 5, 1.5), (1, 6.5, .5), (0, 7, 1), (-3, 9, 1)]

def phrase(bar, notes, vel=.5, shift=0, oct_=0, stretch=1.0, art='legato', arch=.12, mute=None):
    out = []
    n = len(notes)
    for k, (d, off, ln) in enumerate(notes):
        v = vel + arch * (1 - abs(2 * k / max(1, n - 1) - 1))     # a gentle arch over the phrase
        joined = k + 1 < n and abs(notes[k + 1][1] - (off + ln)) < 1e-6
        after_gap = k > 0 and (off - (notes[k - 1][1] + notes[k - 1][2])) * stretch > .1
        nt = dict(t=round(bt(bar) + off * stretch, 3), d=round(ln * stretch + (.08 if joined else -.04 * stretch), 3),
                  p=deg(d + shift) + 12 * oct_, v=round(min(v, .98), 3))
        if art and not after_gap:
            nt['art'] = art
        out.append(nt)
    return out

def invert(notes, about=4):
    return [(2 * about - d, off, ln) for d, off, ln in notes]

# ---- hook (wall_voice): heard through the wall, comes in, is inverted, augmented, goes under the floor, ends hanging
hook = []
for n in phrase(3, HOOK[:3], vel=.30, arch=.05, art=None):                      # Wall: half-heard A G F, each note let go before the next
    n['d'] = round(n['d'] * .55, 3)
    hook.append(n)                       # Wall: half-heard A G F
hook += phrase(4, HOOK, vel=.38)                                                  # Wall: the whole tune, far
hook += phrase(8, HOOK, vel=.48)                                                  # Door: statement
hook += phrase(10, HOOK, vel=.54, shift=2)                                        # Door: sequence up a third
hook += phrase(13, HOOK, vel=.60)                                                 # Inside: near
hook += phrase(15, invert(HOOK), vel=.62)                                         # Inside: inversion, it asks
hook += phrase(17, HOOK, vel=.66, stretch=1.7)                                    # Inside: augmentation, 3.4 bars
hook += phrase(22, [(2, 0, 1.5), (1, 1.5, 2.5)], vel=.34, arch=.04, oct_=-1)      # Cellar: two notes from below
hook += phrase(23, [(1, 0, 3.4)], vel=.30, arch=0, oct_=-1)                       # Cellar: ends on the b2
hook += phrase(26, HOOK, vel=.56, oct_=0)                                         # Notice: behind the ear
hook += phrase(28, HOOK, vel=.78, oct_=1, arch=.15)                               # Notice: high, the peak
hook += phrase(30, [(4, 0, 3.0)], vel=.40, arch=0)                                # last bar: A held, unresolved

# ---- shadow (shadow_voice): the same tune a bar late and a semitone under, never in tune with it
shadow = []
for bar, vel in ((9, .28), (11, .34), (14, .40), (18, .44)):
    for n in phrase(bar, HOOK, vel=vel, arch=.06, stretch=1.0 if bar != 18 else 1.7):
        n['p'] -= 1
        shadow.append(n)
for bar, vel in ((26, .44), (28, .70)):
    for n in phrase(bar, HOOK, vel=vel, arch=.10):
        n['p'] += (12 if bar == 28 else 0) - 1          # a semitone under; an octave up at the peak
        shadow.append(n)

# ---- answer (tin_hollow): the second bar of the tune, played back from another room
ans = []
for bar, vel, sh in ((12, .34, 0), (16, .42, 0), (19, .46, 0), (21, .30, -7)):
    ans += phrase(bar, [x for x in HOOK[4:]], vel=vel, shift=sh, oct_=-1 if bar < 21 else 0, art='staccato', arch=.05)
for bar in (26, 27, 29):
    ans += phrase(bar, HOOK[4:], vel=.58, oct_=0, art='staccato', stretch=.5 if bar == 27 else 1.0)

# ---- drone (cellar_bowl)
def hold(t, d, p, v):
    return dict(t=round(t, 3), d=round(d, 3), p=p, v=v, art='legato')
drone = [
    hold(bt(1), 21, 50, .75), hold(bt(7), 30, 50, .70),
    hold(bt(1), 21, 38, .85), hold(bt(3), 19.5, 45, .78),
    hold(bt(7), 30, 38, .78), hold(bt(7), 19.5, 45, .66), hold(bt(9), 20, 51, .60),
    hold(bt(13), 10, 38, .56), hold(bt(13), 10, 45, .44), hold(bt(13), 10, 53, .36),
    hold(bt(15), 10, 39, .46), hold(bt(15), 10, 46, .34), hold(bt(15), 10, 55, .28),
    hold(bt(17), 10, 36, .48), hold(bt(17), 10, 43, .34), hold(bt(17), 10, 51, .30),
    hold(bt(19), 10.5, 38, .50), hold(bt(19), 10.5, 45, .36), hold(bt(19), 10.5, 51, .34),
    hold(bt(21), 20, 26, .66), hold(bt(21.4), 19, 27, .56),
    hold(bt(21), 18, 50, .50), hold(bt(21.4), 17.6, 57, .42),
    hold(bt(25), 25, 26, .62), hold(bt(25), 20, 39, .52), hold(bt(25), 20, 46, .42), hold(bt(25), 20, 55, .36),
    hold(bt(29), 6, 38, .50), hold(bt(29), 5.4, 45, .40),
]

# ---- heart (house_heart): lub-dub twice a bar, then four per bar across the bar line in Notice, and one lub at the end
heart = []
def beat(t, v):
    heart.append(dict(t=round(t, 3), d=.35, p=38, v=round(v, 3)))
    heart.append(dict(t=round(t + .62, 3), d=.30, p=38, v=round(v * .66, 3)))
for bar in range(4, 21):
    g = .22 + .30 * min(1.0, (bar - 4) / 10.0)
    beat(bt(bar), g)
    beat(bt(bar, 3.0), g * .85)
beat(bt(25), .92)                                    # the house notices: double-time, 4 over 5
for bar in range(26, 30):
    for k in range(4):
        beat(bt(bar, k * 1.25), .62 + .08 * (bar - 26) * (1 if k == 0 else .6))
heart.append(dict(t=bt(30), d=.5, p=38, v=.55))      # the last lub; the dub never comes

# ---- creaks (joist_harp): irregular on purpose, never on the grid
rng = random.Random(41)
creak_at = [(2, 3.3, 50, .30), (4, 1.2, 74, .24), (5, 4.1, 57, .26), (7, 2.2, 69, .30), (9, 3.7, 52, .32),
            (10, 0.6, 81, .22), (12, 2.9, 62, .30), (13, 4.4, 45, .34), (14, 1.7, 76, .28), (16, 3.1, 55, .34),
            (17, 0.4, 84, .26), (18, 2.6, 48, .38), (19, 4.0, 70, .30), (20, 1.3, 63, .30),
            (21, 2.0, 50, .36), (21, 3.9, 49, .34), (22, 1.0, 47, .34), (22, 3.2, 44, .38), (23, 2.4, 41, .40),
            (25, 1.1, 78, .42), (26, 3.7, 86, .36), (27, 0.9, 72, .42), (28, 2.6, 83, .48), (29, 1.8, 66, .36)]
CV = {'Wall': .38, 'Door': .44, 'Inside': .78, 'Cellar': .28, 'Notice': .98}
def _sec(b):
    return next(n for n, (a, z) in S.items() if a <= b <= z)
creaks = [dict(t=round(bt(b, o), 3), d=round(rng.uniform(2.5, 4.0), 2), p=(p - 12 if p > 72 else p), v=CV[_sec(b)]) for b, o, p, v in creak_at]

# ---- breath (inhale): swells into each turn; the last one is cut
breath = [dict(t=bt(6, 1.5), d=3.5, p=70, v=.34, art='legato'), dict(t=bt(12, 1.0), d=4.0, p=72, v=.40, art='legato'),
          dict(t=bt(20, .5), d=4.5, p=74, v=.46, art='legato'), dict(t=bt(24, 1.0), d=4.0, p=67, v=.55, art='legato'),
          dict(t=bt(30, 3.0), d=1.6, p=69, v=.50, art='legato')]

# ---- knocks: three as a question at the end of the Wall, one from under the floor, one that arrives
knock = [dict(t=bt(6, 0.0), d=.3, p=45, v=.50), dict(t=bt(6, .9), d=.3, p=45, v=.56), dict(t=bt(6, 2.7), d=.3, p=45, v=.66),
         dict(t=bt(23, 2.0), d=.3, p=38, v=.58), dict(t=bt(25), d=.4, p=43, v=.92)]

def tr(name, inst, role, notes):
    return dict(name=name, instrument=inst, role=role, notes=sorted(notes, key=lambda n: n['t']))

plan = []
names = list(S)
bpm = 75.0
for nm, (a, b) in S.items():
    plan.append(dict(name=nm, start_bar=a, end_bar=b, start_s=round((a - 1) * 4.0, 1), end_s=round(b * 4.0, 1)))
energy = dict(Wall=.25, Door=.45, Inside=.70, Cellar=.22, Notice=.95)
for p in plan:
    p['energy'] = energy[p['name']]; p['dyn'] = energy[p['name']]

score = dict(
    title='Hollow Lullaby', bpm=bpm, ts=[5, 4], seed=13, humanize='natural', rubato=0.0, ritard=0.0, wander=0.0,
    key='D', mode='phrygian', space='hollow_lullaby_room', mix_preset='hollow_lullaby_mix',
    piece_type='hollow_lullaby', focus='melody',
    intent=dict(emotions=['scary', 'mysterious', 'nostalgic'], registers=['game_console'], scenes=['dread', 'establish'],
                tensions=['silence_before', 'pedal'], avoid=['triumphant', 'joyful']),
    mix_intent=dict(hero='hook', support=['drone', 'heart', 'answer', 'shadow'], sits_under=['creaks', 'breath', 'knock'],
                    must_hear=['the lullaby by 20 s, far away', 'the heart go silent at 80 s', 'the voice at the back of the ear at 104 s'],
                    leave_free_hz=[]),
    master=dict(lufs=-24.0, true_peak=-1.5, profile='default'),
    output_targets=['stereo'], duration_s=120.0,
    dynamics=[[0, .22], [25, .32], [30, .42], [55, .60], [60, .66], [95, .82], [99, .74], [100, .26], [115, .22],
              [119, .55], [120, .78], [135, .98], [145, .70], [150, .28]],
    plan=dict(sections=plan),
    tracks=[tr('drone', 'hybrid:cellar_bowl', 'drone', drone), tr('heart', 'hybrid:house_heart', 'ostinato', heart),
            tr('hook', 'hybrid:wall_voice', 'melody', hook), tr('shadow', 'hybrid:shadow_voice', 'counter', shadow),
            tr('answer', 'hybrid:tin_hollow', 'counter', ans), tr('creaks', 'hybrid:joist_harp', 'texture', creaks),
            tr('breath', 'hybrid:inhale', 'fx', breath), tr('knock', 'hybrid:knock', 'fx', knock)])

if __name__ == '__main__':
    json.dump(score, open(OUT, 'w'), indent=1)
    print('wrote', os.path.normpath(OUT), {t['name']: len(t['notes']) for t in score['tracks']})

"""Hollow Lullaby (game intro / menu theme): writes scores/hollow_lullaby_score.json (notes only; sound and space live in presets/).

5/4 at 75 BPM: one bar = 5 beats = 4.0 s, 30 bars = 120.0 s.  D phrygian.  t is in quarter-note beats.
Form of a theme, not a scene: Invocation, Theme, Haunting, Apparition, Return (the Return hands back to the Invocation, so it loops).
"""
import json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'scores', 'hollow_lullaby_score.json')
BAR = 5.0
S = {'Invocation': (1, 4), 'Theme': (5, 12), 'Haunting': (13, 20), 'Apparition': (21, 26), 'Return': (27, 30)}

def bt(bar, beat=0.0):
    return (bar - 1) * BAR + beat

SC = [0, 1, 3, 5, 7, 8, 10]                   # D phrygian from D4: D Eb F G A Bb C
def deg(d, base=62):
    o, i = divmod(d, 7)
    return base + 12 * o + SC[i]

# the hook, degrees from D4: A G F Eb | F Eb D, rest, A below   (two 5-beat bars, 3+2)
HOOK = [(4, 0, 1.5), (3, 1.5, 1.5), (2, 3, 1), (1, 4, 1),
        (2, 5, 1.5), (1, 6.5, .5), (0, 7, 1), (-3, 9, 1)]

def phrase(bar, notes, vel=.7, shift=0, oct_=0, stretch=1.0, art='legato', arch=.12):
    out, n = [], len(notes)
    for k, (d, off, ln) in enumerate(notes):
        v = vel + arch * (1 - abs(2 * k / max(1, n - 1) - 1))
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

# ---- hook (siren_voice): hinted, stated, sequenced, inverted, augmented, peaked an octave up, returned soft
hook = []
for n in phrase(3, HOOK[:3], vel=.62, arch=.04, art=None):                  # Invocation: a hum, A G F, each let go
    n['d'] = round(n['d'] * .55, 3); hook.append(n)
hook += phrase(5, HOOK, vel=.70)                                            # Theme: statement
hook += phrase(9, HOOK, vel=.72, shift=2)                                   # Theme: sequence up a third
hook += phrase(13, invert(HOOK), vel=.72)                                   # Haunting: inversion (it asks)
hook += phrase(15, HOOK, vel=.74, oct_=-1)                                  # Haunting: an octave down, in the floor
hook += phrase(17, HOOK, vel=.76, stretch=1.7)                              # Haunting: augmentation, 3.4 bars
hook += phrase(22, HOOK, vel=.88, arch=.10)                                 # Apparition: full voice
hook += phrase(24, HOOK, vel=.92, oct_=1, arch=.06)                         # Apparition: the peak, an octave up
hook += phrase(27, HOOK, vel=.62, arch=.05)                                 # Return: soft, near
hook += phrase(30, [(4, 0, 3.0)], vel=.6, arch=0)                           # last bar: A held, unresolved

# ---- shadow (rod_ghost): the tune a bar late and a semitone under, never in tune with it
shadow = []
for bar, vel, st, ov in ((10, .62, 1.0, 0), (16, .66, 1.0, 0), (18, .66, 1.7, 0), (22, .80, 1.0, 0), (24, .86, 1.0, 12)):
    for n in phrase(bar, HOOK, vel=vel, arch=.06, stretch=st):
        n['p'] += ov - 1
        shadow.append(n)

# ---- answer (thumb_answer): the second bar of the tune, plucked back
ans = []
for bar, vel, oc in ((6, .66, 0), (10, .68, 0), (14, .70, -1), (20, .70, 0), (25, .80, 1)):
    ans += phrase(bar, HOOK[4:], vel=vel, oct_=oc, art=None, arch=.05)

# ---- drone (wire_floor): re-bowed every two bars so it never decays out
def hold(t, d, p, v): return dict(t=round(t, 3), d=round(d, 3), p=p, v=v)
CH = {1: [(38, .8), (45, .72)], 3: [(38, .8), (45, .72)], 5: [(38, .8), (45, .72)], 7: [(38, .8), (45, .72), (53, .6)],
      9: [(39, .8), (46, .72), (55, .6)], 11: [(38, .8), (45, .72)],
      13: [(38, .82), (45, .74), (53, .62)], 15: [(39, .82), (46, .74), (55, .62)], 17: [(36, .82), (43, .74), (51, .62)],
      19: [(38, .82), (45, .74), (53, .62)],
      21: [(26, .85), (39, .78), (46, .70), (55, .62)], 23: [(26, .85), (39, .8), (46, .72), (55, .64)],
      25: [(26, .85), (39, .8), (46, .72), (55, .64)],
      27: [(38, .78), (45, .7)], 29: [(38, .74), (45, .66), (50, .7), (62, .5)]}
drone = [hold(bt(b), 10.5, p, v) for b, ch in CH.items() for p, v in ch]
# fix collisions: each re-bow starts as the last one is finishing
for n in drone: n['d'] = 10.0

# ---- heart (house_heart)
heart = []
def beat(t, v):
    heart.append(dict(t=round(t, 3), d=.35, p=38, v=round(v, 3)))
    heart.append(dict(t=round(t + .62, 3), d=.30, p=38, v=round(v * .66, 3)))
for bar in range(3, 21):
    g = .62 + .12 * min(1.0, (bar - 3) / 10.0)
    beat(bt(bar), g); beat(bt(bar, 3.0), g * .88)
beat(bt(21), .95)
for bar in range(21, 27):                                   # the apparition: four beats across the five-beat bar
    for k in range(4):
        if bar == 21 and k == 0: continue
        beat(bt(bar, k * 1.25), .78 + .06 * (1 if k == 0 else 0))
for bar in range(27, 30):
    g = .70 - .04 * (bar - 27)
    beat(bt(bar), g); beat(bt(bar, 3.0), g * .88)
heart.append(dict(t=bt(30), d=.5, p=38, v=.6))              # the last lub; the dub never comes

# ---- creaks (floor_creak): irregular on purpose
rng = random.Random(41)
creak_at = [(2, 3.3, 50), (4, 1.2, 62), (6, 4.1, 57), (7, 2.2, 69), (9, 3.7, 51), (10, 0.6, 70), (12, 2.9, 62),
            (13, 4.4, 45), (14, 1.7, 65), (16, 3.1, 55), (17, 0.4, 72), (18, 2.6, 48), (19, 4.0, 70), (20, 1.3, 63),
            (21, 2.0, 50), (22, 3.9, 60), (23, 1.0, 46), (24, 3.2, 67), (25, 2.4, 41), (26, 0.8, 72),
            (27, 3.5, 57), (28, 1.9, 65)]      # all in D phrygian
creaks = [dict(t=round(bt(b, o), 3), d=round(rng.uniform(2.5, 4.0), 2), p=p, v=.8) for b, o, p in creak_at]

# ---- breath (drawn_breath): swells into each turn; the last is cut
breath = [dict(t=bt(4, 1.5), d=3.5, p=70, v=.7), dict(t=bt(12, 1.0), d=4.0, p=72, v=.72),
          dict(t=bt(20, .5), d=4.5, p=74, v=.76), dict(t=bt(26, 1.0), d=4.0, p=67, v=.78),
          dict(t=bt(30, 3.0), d=1.6, p=69, v=.7)]

# ---- knocks: a question at the end of the invocation, the arrival at the Apparition, one on the way out
knock = [dict(t=bt(4, 0.0), d=.3, p=45, v=.7), dict(t=bt(4, .9), d=.3, p=45, v=.74), dict(t=bt(4, 2.7), d=.3, p=45, v=.8),
         dict(t=bt(21), d=.4, p=43, v=.98), dict(t=bt(28, 2.0), d=.3, p=38, v=.72)]

def tr(name, inst, role, notes):
    return dict(name=name, instrument=inst, role=role, notes=sorted(notes, key=lambda n: n['t']))

energy = dict(Invocation=.35, Theme=.60, Haunting=.75, Apparition=1.0, Return=.35)
plan = [dict(name=nm, start_bar=a, end_bar=b, start_s=round((a - 1) * 4.0, 1), end_s=round(b * 4.0, 1),
             energy=energy[nm], dyn=energy[nm]) for nm, (a, b) in S.items()]

score = dict(
    title='Hollow Lullaby', bpm=75.0, ts=[5, 4], seed=13, humanize='natural', rubato=0.0, ritard=0.0, wander=0.0,
    key='D', mode='phrygian', space='hollow_lullaby_room', mix_preset='hollow_lullaby_mix',
    piece_type='hollow_lullaby', focus='melody',
    intent=dict(emotions=['scary', 'mysterious', 'nostalgic'], registers=['game_console'], scenes=['establish', 'dread'],
                tensions=['pedal', 'static_high'], avoid=['triumphant', 'joyful']),
    mix_intent=dict(hero='hook', support=['drone', 'heart', 'answer', 'shadow'], sits_under=['creaks', 'breath', 'knock'],
                    must_hear=['the siren-voiced lullaby by 20 s', 'the field circling the head', 'the heart double at 80 s'],
                    leave_free_hz=[]),
    master=dict(lufs=-24.0, true_peak=-1.5, profile='default'),
    output_targets=['stereo'], duration_s=120.0,
    dynamics=[[0, .30], [15, .42], [20, .58], [45, .72], [55, .62], [75, .82], [95, .88], [100, .95], [115, 1.0],
              [128, .92], [131, .50], [145, .36], [150, .28]],
    plan=dict(sections=plan),
    tracks=[tr('drone', 'hybrid:wire_floor', 'drone', drone), tr('heart', 'hybrid:house_heart', 'ostinato', heart),
            tr('hook', 'hybrid:siren_voice', 'melody', hook), tr('shadow', 'hybrid:rod_ghost', 'counter', shadow),
            tr('answer', 'hybrid:thumb_answer', 'counter', ans), tr('creaks', 'hybrid:floor_creak', 'texture', creaks),
            tr('breath', 'hybrid:drawn_breath', 'fx', breath), tr('knock', 'hybrid:knock', 'fx', knock)])

if __name__ == '__main__':
    json.dump(score, open(OUT, 'w'), indent=1)
    print('wrote', os.path.normpath(OUT), {t['name']: len(t['notes']) for t in score['tracks']})

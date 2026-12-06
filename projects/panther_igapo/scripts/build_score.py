#!/usr/bin/env python3
"""build_score.py - writes the NOTES of "Eyes in the Igapo" (scores/eyes_in_the_igapo_score.json).

Only note data lives here: when each footfall, drum stroke, breath and cough happens. Every sound is a preset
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
    return {'t': round(t_beats, 4), 'd': round(d_beats, 4), 'p': int(p), 'v': round(v, 3) if isinstance(v, float) else int(v)}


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


# ===== the biome ===========================================================================================================
add('igapo_night', 'env:igapo_night', 'environment', [note(0.0, b(120.0), 60, 1.0)],
    {'azimuth': 0, 'elevation': 0, 'distance': 8.0, 'kind': 'bed'}, full_length=True)

# ===== your body: heartbeat, breath, steps =================================================================================
HR = [(0, 58), (8, 62), (17, 72), (20, 96), (28, 120), (40, 146), (58, 160), (60, 150), (68, 125), (70, 140), (90, 156),
      (100, 172), (104, 120), (112, 88), (120, 66)]


def hr_at(t):
    for (t0, h0), (t1, h1) in zip(HR, HR[1:]):
        if t0 <= t <= t1:
            return h0 + (h1 - h0) * (t - t0) / (t1 - t0)
    return HR[-1][1]


hb, hbf, t = [], [], 0.6
while t < 119.0:
    h = hr_at(t)
    v = min(1.0, 0.45 + 0.4 * (h - 58) / 114.0)
    if h < 105:
        hb.append(fx(t, 0.8, v))                           # lub-dub 0.28 s apart (0.7 s sound)
    else:
        hbf.append(fx(t, 0.34, v))                         # lub-dub 0.16 s apart (0.42 s sound): fits inside a sprint beat
    t += 60.0 / h * rng.uniform(0.97, 1.03)
add('heartbeat', 'sfx:heartbeat_close', 'fx', hb, {'azimuth': 0, 'elevation': -10, 'distance': 0.2}, dc_hp_hz=25.0)
add('heartbeat_run', 'sfx:heartbeat_fast', 'fx', hbf, {'azimuth': 0, 'elevation': -10, 'distance': 0.2}, dc_hp_hz=25.0)

br = []
for t in (1.4, 5.2, 9.1, 12.9, 16.4):                     # shallow, slow: you are standing still
    br.append(fx(t, 1.0, 0.32))
t = 20.4
while t < 59.5:                                            # running: a breath every four strides (1.43 s), harder as it goes
    ramp = min(1.0, (t - 20) / 30.0)
    br.append(fx(t, 1.0, 0.5 + 0.4 * ramp))
    t += 4 * E_S * (2.2 if t < 28 else 1.0) * rng.uniform(0.97, 1.04)
br.append(fx(69.4, 1.0, 0.55))                             # the held breath let out, behind the root
t = 71.0
while t < 98.6:
    br.append(fx(t, 1.0, 0.85))
    t += 4 * E_S * rng.uniform(0.95, 1.03)
br.append(fx(99.15, 1.0, 0.95))                            # the one breath before the leap
for t, v in ((101.6, 0.9), (104.6, 0.75), (108.0, 0.6), (112.2, 0.5), (116.6, 0.4)):
    br.append(fx(t, 1.0, v))
add('breath', 'sfx:breath_hard', 'fx', br, {'azimuth': 0, 'elevation': 0, 'distance': 0.15})


def step_notes(e0, e1):
    out = []
    for e in range(e0, e1):
        p = e % 8
        v = {0: 1.0, 4: 0.85, 2: 0.72, 6: 0.72}.get(p, 0.58)
        ramp = min(1.0, 0.6 + 0.4 * (e - e0) / 16.0)
        out.append(note(eb(e), 0.5, 60, round(jit(v * ramp, 0.05), 3)))
    return out


add('steps_litter', 'sfx:step_litter', 'fx', step_notes(80, GRAZE), {'azimuth': 0, 'elevation': -40, 'distance': 0.8})
wade = step_notes(196, STOP_E)
wade += [fx(t, 0.5, v) for t, v in ((101.7, 0.6), (103.2, 0.55), (105.0, 0.5), (107.2, 0.42), (109.8, 0.35))]
add('steps_water', 'sfx:step_water', 'fx', wade, {'azimuth': 0, 'elevation': -40, 'distance': 0.8})

# ===== the cat ==============================================================================================================
def stride_notes(e0, e1):
    # one note = one stride (the preset holds its four uneven footfalls); the 2+2+3 accent is in the velocity
    out = []
    for e in range(e0, e1):
        acc = {0: 0.30, 2: 0.15, 4: 0.15}.get(e % 7, 0.0)
        near = 0.38 + 0.4 * min(1.0, (e - e0) / 56.0)
        out.append(note(eb(e), 0.5, 60, round(min(1.0, jit(near + acc, 0.05)), 3)))
    return out


paws = stride_notes(98, GRAZE) + stride_notes(196, STOP_E)
add('cat_paws', 'sfx:cat_stride', 'fx', paws, {'azimuth': 210, 'elevation': -8, 'distance': 9.0})
add('cat_paw_close', 'sfx:cat_paw', 'fx', [fx(68.0, 0.4, 1.0)], {'azimuth': 70, 'elevation': -8, 'distance': 1.5})
tracks[-1]['spatial']['trajectory'] = traj(
    (35, 210, -8, 9.0), (50, 180, -8, 5.0), (58, 120, -8, 3.0), (60, 100, -8, 2.5), (68, 70, -8, 1.5), (72, 100, -8, 7.0),
    (80, 180, -8, 3.0), (88, 250, -8, 4.0), (98, 180, -8, 2.0))

add('cat_cough', 'sfx:cat_cough', 'fx', [fx(20.0, 0.8, 0.8), fx(21.7, 0.8, 0.85), fx(23.5, 0.8, 0.9), fx(74.5, 0.8, 0.85),
                                        fx(85.0, 0.8, 0.9)],
    {'azimuth': -30, 'elevation': 0, 'distance': 10.0,
     'trajectory': traj((20, -30, 0, 10.0), (36, -150, 0, 6.0), (86, -150, 0, 4.0))})

add('cat_roar', 'sfx:cat_roar', 'fx', [fx(104.0, 3.8, 1.0)],
    {'azimuth': -60, 'elevation': 2, 'distance': 30.0})

add('claw', 'sfx:claw_rip', 'fx', [fx(60.0, 0.8, 1.0), fx(98.5, 0.8, 0.7), fx(99.15, 0.8, 0.8)],
    {'azimuth': 180, 'elevation': 0, 'distance': 1.0})
add('brush', 'sfx:brush', 'fx', [fx(t, 0.7, v) for t, v in
                                  ((31.5, 0.5), (36.2, 0.55), (41.6, 0.7), (43.1, 0.75), (46.8, 0.8), (49.9, 0.85), (53.0, 0.9),
                                   (55.3, 0.9), (58.0, 1.0), (72.6, 0.7), (93.8, 0.8))],
    {'azimuth': 100, 'elevation': 0, 'distance': 1.8})
add('branch', 'sfx:branch_snap', 'fx', [fx(44.6, 1.1, 0.7), fx(51.2, 1.1, 0.8), fx(56.7, 1.1, 0.85), fx(80.0, 1.1, 1.0),
                                       fx(92.4, 1.1, 0.8)],
    {'azimuth': -90, 'elevation': 10, 'distance': 3.0})
add('splash', 'sfx:splash', 'fx', [fx(80.0, 1.2, 1.0), fx(100.6, 1.4, 1.0)],
    {'azimuth': -100, 'elevation': -20, 'distance': 2.5,
     'trajectory': traj((80, -100, -20, 2.5), (82, -100, -20, 2.5), (100.4, -25, -10, 5.0))}, dc_hp_hz=25.0)
add('leap_air', 'sfx:leap_air', 'fx', [fx(99.5, 1.3, 1.0)],
    {'azimuth': 120, 'elevation': 5, 'distance': 5.0,
     'trajectory': traj((99.5, 120, 5, 5.0), (100.0, 0, 55, 1.2), (100.6, -30, 5, 5.0))}, dc_hp_hz=25.0)

# ===== the drum: the warning (far), then your pulse (near) =================================================================
# five syllables over eight eighths: (position, pitch, length in eighths); D3 low, G3 high (a fourth: ESTIMATE)
HOOK = [(0, 50, 2), (2, 50, 1), (3, 55, 1), (4, 50, 2), (6, 55, 2)]


def hook(e0, v, cut=None, shift=None):
    # `shift` moves syllables (in eighths) the way a speaker's rhythm drifts; the pitch sentence stays low, low, high, low, high
    out = []
    for i, (pos, p, ln) in enumerate(HOOK[:cut]):
        acc = (12 if pos in (0, 4) else 0) + (0, -6, 4, -3, 7)[i % 5]           # accent by syllable: the sentence has a stress shape
        at = pos + (shift[i] if shift else 0.0)
        out.append(note(eb(e0 + at), ln * 0.5 * 0.9, p, max(1, min(127, v + acc))))
    return out


far = []
for k, (e, sh) in enumerate(((56, None), (71, [0, 0, 0.5, 1, 1]), (89, [0, -0.5, 0.5, 0.5, 1.5]), (103, None))):
    far += hook(e, 40 + 6 * k, shift=sh)
add('manguare_far', 'hybrid:manguare_log', 'ostinato', far,
    {'azimuth': 100, 'elevation': 0, 'distance': 30.0})

near = []
for e in range(112, 168, 8):
    near += hook(e, 78 + (e - 112) // 8)
for e in range(200, 256, 8):
    near += hook(e, 86)
for e in (256, 264):
    near += hook(e, 92)
near += hook(272, 96, cut=3)                              # at 99 s the figure is cut after three beats
add('manguare', 'hybrid:manguare_log', 'ostinato', near, {'azimuth': 40, 'elevation': 0, 'distance': 6.0})

# ===== the cat's weight: sub on q=0, throat on q=2 and q=4 (2+2+3) =========================================================
ROOT = {}                                                  # eighth -> root pitch by section
for e in range(0, TOTAL_E):
    cyc = (e // 7)
    if e < 196:
        ROOT[e] = 38 + (cyc % 2)                           # D / Eb alternate on the cat's cycle
    elif e < 252:
        ROOT[e] = 41 + (cyc % 2)                           # F / Gb
    else:
        bar = (e - 252) // 7                               # F, Gb, G, Ab climbing a step a bar
        ROOT[e] = 41 + min(4, bar)

sub, thr = [], []
for t0, ln in ((2.0, 5.0), (9.5, 5.0), (15.0, 4.5)):          # a timpani does not sustain: the stare's D pedal is a slow re-strike
    sub.append(note(b(t0), b(ln), 38, 66))
sub.append(note(b(20.0), b(3.6), 39, 62))                  # the pedal gives way on the first cough
for e in range(126, GRAZE):
    if e % 7 == 0:
        sub.append(note(eb(e), 0.9, ROOT[e], 72))
for e in range(70, GRAZE):
    q = e % 7
    if q in (2, 4):
        thr.append(note(eb(e) + 0.012, 0.45, fold(ROOT[e] + (12 if q == 2 else 7), 38, 55), 50 + int(14 * (e - 70) / 98) + (8 if q == 2 else 0)))
sub.append(note(eb(GRAZE), b(3.0), 38, 108))               # contact 1: the graze
sub.append(note(b(60.3), b(12.6), 39, 50))                 # the cat's note under the hush, held into the water so the F root is led from it
for e in range(196, SWIPE):
    if e % 7 == 0:
        sub.append(note(eb(e), 0.9, ROOT[e], 76))
for e in range(196, STOP_E):
    q = e % 7
    if q in (2, 4):
        thr.append(note(eb(e) + 0.012, 0.45, fold(ROOT[e] + (12 if q == 2 else 7), 38, 55), 60 + int(16 * (e - 196) / 80) + (8 if q == 2 else 0)))
    elif q == 0 and e >= SWIPE:
        sub.append(note(eb(e), 0.9, ROOT[e], 82 + min(14, (e - SWIPE) // 4)))
sub.append(note(eb(SWIPE), b(3.0), 39, 112))               # contact 2: the swipe, Eb2
sub.append(note(eb(LEAP), b(3.2), 38, 120))                # contact 3: D2 (the sampled layer is transposed down an octave, so D1 sounds under it)
add('contact_sub', 'hybrid:contact_sub', 'bass', sub, {'azimuth': 150, 'elevation': 0, 'distance': 2.0})
add('jaguar_throat', 'hybrid:jaguar_throat', 'bass', thr, {'azimuth': 180, 'elevation': 0, 'distance': 6.0})

# ===== the bamboo pair, in hocket in the gaps of the drum (positions 1, 5, 7 of the eight-cycle) ===========================
fa, fb = [], []


def flutes(e0, e1, pa, pb):
    for e in range(e0, e1 + 1):
        c, pos = divmod(e, 8)
        if pos == 1 and e >= e0:
            ob = c % 4 == 3 and pa(e) + 12 <= 81
            fa.append(note(eb(e), (0.3, 0.45, 0.7, 0.45)[c % 4], fold(pa(e) + (12 if ob else 0), 62, 81), 54 + (c * 7) % 17 + (6 if ob else 0)))
        if pos == 5:
            fb.append(note(eb(e), (0.35, 0.5, 0.8)[c % 3], fold(pb(e), 60, 79), 48 + (c * 5) % 15))
        if pos == 7 and c % 2 == 1:
            fb.append(note(eb(e), 0.3, fold(pb(e), 60, 79), 44 + (c * 3) % 9))


CA = [0, 0, 1, 0, 3, 0, -2, 1]                               # A's contour over eight cycles (semitones above the section's call)
CB = [0, 3, 0, -2, 0, 3, 0, 5]                               # B's answer: never the same cycle as A's move
flutes(84, 167, lambda e: 69 + CA[(e // 8) % 8], lambda e: 72 + CB[(e // 8) % 8])
flutes(200, 251, lambda e: 72 + CA[(e // 8) % 8], lambda e: 75 + CB[(e // 8) % 8])
flutes(256, 276, lambda e: 72 + min(3, (e - 252) // 7) + CA[(e // 8) % 8], lambda e: 75 + min(3, (e - 252) // 7) + CB[(e // 8) % 8] % 4)
add('uru_a', 'hybrid:uru_pair', 'counter', fa,
    {'azimuth': -55, 'elevation': 6, 'distance': 7.0,
     'trajectory': traj((30, -55, 6, 7.0), (50, -150, 6, 7.0), (70, -55, 6, 7.0), (98, -120, 6, 6.0))})
add('uru_b', 'hybrid:uru_pair', 'counter', fb,
    {'azimuth': 60, 'elevation': 6, 'distance': 7.0,
     'trajectory': traj((30, 60, 6, 7.0), (50, 20, 6, 7.0), (70, 150, 6, 7.0), (98, 60, 6, 6.0))})

# ===== the leaf fan on the cat's accents, between your steps; the eyes ===================================================
fan = []
for e in list(range(84, GRAZE)) + list(range(196, STOP_E)):
    if e % 7 in (0, 2, 4):
        fan.append(note(eb(e) + 0.25, 0.4, 72, 40 + min(30, (e - 84) // 3 if e < GRAZE else 24 + (e - 196) // 4)))
add('leaf_fan', 'hybrid:leaf_fan', 'texture', fan, {'azimuth': 120, 'elevation': 25, 'distance': 4.0})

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

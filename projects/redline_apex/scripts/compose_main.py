#!/usr/bin/env python3
"""Redline Apex - build the score from the brief.

168 BPM, 7/8 (2+2+3), 48 bars = 168 beats = 60.0 s. Notes are in beats, as the engine reads them.
The hook and its developments are compiled by phrase.py from one motif spec; the pulse, kit, rails, sub,
stabs, choir, risers and hits are placed as data here. Nothing about sound lives in this file: every track
names a preset, and the score carries no EQ or spatial values.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import phrase      # noqa: E402
import theory      # noqa: E402

BB = 3.5                      # 7/8 = 3.5 quarter-note beats
BPM = 168.0
BAR_S = BB * 60.0 / BPM       # 1.25 s
EIGHTH = 0.5                  # beats
TOTAL_BEATS = 48 * BB         # 168


def bar_beat(bar, eighth=0.0):
    """1-based bar and an eighth-note offset -> beat."""
    return (bar - 1) * BB + eighth * EIGHTH


def note(t, d, p, v, art=None):
    n = {'t': round(float(t), 4), 'd': round(float(d), 4), 'p': int(p), 'v': round(float(v), 3)}
    if art:
        n['art'] = art
    return n


# ------------------------------------------------------------------ the hook, compiled as a phrase
HOOK_SPEC = {
    'key': 'F#', 'mode': 'minor', 'ts': [7, 8],
    'motifs': {'gear': {'degrees': [1, 1, 5, 4, 5, 6, 5], 'rhythm': [0.5] * 7, 'octave': 4}},
    'tracks': {
        'hook': [
            {'at_bar': 9, 'motif': 'gear', 'dyn': [0.55, 0.72]},
            {'at_bar': 11, 'motif': 'gear', 'ops': [['transpose', {'degrees': 2}]], 'dyn': [0.62, 0.82]},
            {'at_bar': 13, 'motif': 'gear', 'octave': 5, 'dyn': [0.58, 0.76]},
            {'at_bar': 15, 'motif': 'gear', 'ops': [['fragment', {'at': 0.0, 'length': 0.5714}]],
             'dyn': [0.48, 0.62]},
            {'at_bar': 17, 'motif': 'gear', 'octave': 3, 'dyn': [0.68, 0.86]},
            {'at_bar': 19, 'motif': 'gear', 'ops': [['invert', {}]], 'dyn': [0.60, 0.78]},
            {'at_bar': 21, 'motif': 'gear', 'ops': [['sequence', {'copies': 3, 'degrees': 2}]],
             'dyn': [0.62, 0.90]},
            {'at_bar': 25, 'motif': 'gear', 'ops': [['fragment', {'at': 0.0, 'length': 0.4286}]],
             'dyn': [0.46, 0.55]},
            {'at_bar': 27, 'motif': 'gear', 'ops': [['retrograde', {}]], 'dyn': [0.48, 0.60]},
            {'at_bar': 29, 'motif': 'gear', 'ops': [['invert', {}]], 'octave': 5, 'dyn': [0.52, 0.64]},
            {'at_bar': 31, 'motif': 'gear', 'ops': [['fragment', {'at': 0.0, 'length': 0.4286}]],
             'dyn': [0.60, 0.86]},
            {'at_bar': 33, 'motif': 'gear', 'dyn': [0.80, 0.92]},
            {'at_bar': 35, 'motif': 'gear', 'ops': [['transpose', {'degrees': 2}]], 'dyn': [0.86, 1.0]},
            {'at_bar': 37, 'motif': 'gear', 'ops': [['invert', {}]], 'octave': 5, 'dyn': [0.80, 0.95]},
            {'at_bar': 39, 'motif': 'gear', 'octave': 3, 'dyn': [0.90, 1.0]},
            {'at_bar': 41, 'motif': 'gear', 'ops': [['fragment', {'at': 0.0, 'length': 0.5714}]],
             'dyn': [0.86, 0.96]},
            {'at_bar': 43, 'motif': 'gear', 'ops': [['augment', {'factor': 2.0}]], 'dyn': [0.80, 0.96]},
            {'at_bar': 45, 'motif': 'gear', 'octave': 5, 'dyn': [0.92, 1.0]},
            {'at_bar': 47, 'motif': 'gear', 'dyn': [0.72, 0.48]},
        ],
        'canon': [
            {'at_bar': 21, 'motif': 'gear', 'octave': 5, 'ops': [['displace', {'beats': 0.5}]],
             'dyn': [0.28, 0.38]},
            {'at_bar': 23, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['fragment', {'at': 0.0, 'length': 0.5714}]],
             'dyn': [0.30, 0.44]},
            {'at_bar': 29, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['fragment', {'at': 0.0, 'length': 0.4286}]],
             'dyn': [0.34, 0.50]},
            {'at_bar': 31, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['retrograde', {}]], 'dyn': [0.38, 0.60]},
            {'at_bar': 33, 'motif': 'gear', 'octave': 5, 'ops': [['displace', {'beats': 0.5}]],
             'dyn': [0.48, 0.62]},
            {'at_bar': 37, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['invert', {}]], 'dyn': [0.52, 0.70]},
            {'at_bar': 41, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['fragment', {'at': 0.0, 'length': 0.5714}]],
             'dyn': [0.58, 0.80]},
            {'at_bar': 45, 'motif': 'gear', 'octave': 4, 'ops': [['displace', {'beats': 0.5}]],
             'dyn': [0.64, 0.86]},
            {'at_bar': 47, 'motif': 'gear', 'octave': 5,
             'ops': [['displace', {'beats': 0.5}], ['fragment', {'at': 0.0, 'length': 0.4286}]],
             'dyn': [0.58, 0.40]},
        ],
    },
}


def compile_hook():
    parts = phrase.compile_spec(HOOK_SPEC)
    hook = [note(n['t'], n['d'], n['p'], n['v'], n.get('art')) for n in parts['hook']]
    canon = [note(n['t'], n['d'], n['p'], n['v'], n.get('art')) for n in parts['canon']]
    # the final tonic ring after the last statement: the loop's hand-back
    hook.append(note(bar_beat(48), 2.0, theory.Key('F#', 'minor', 4).pitch(0), 0.62, 'legato'))
    return sorted(hook, key=lambda n: (n['t'], n['p'])), sorted(canon, key=lambda n: (n['t'], n['p']))


# ------------------------------------------------------------------ the floor
CHORDS = ['F#', 'D', 'A', 'E', 'B', 'C#']          # one per bar, by section plan
ROOTS = {'F#': 54, 'D': 50, 'A': 57, 'E': 52, 'B': 59, 'C#': 49}   # octave 3
SUBS = {'F#': 30, 'D': 38, 'A': 33, 'E': 40, 'B': 35, 'C#': 37}    # octave 1/2

# chord per bar: Ignition 1-8, Launch 9-24, Drift 25-32, Apex 33-48
BAR_CHORD = {}
for b in range(1, 9):
    BAR_CHORD[b] = 'F#'
for i, b in enumerate(range(9, 25)):
    BAR_CHORD[b] = ['F#', 'F#', 'D', 'D', 'A', 'A', 'E', 'E',
                    'B', 'B', 'D', 'D', 'A', 'A', 'E', 'E'][i]
for i, b in enumerate(range(25, 33)):
    BAR_CHORD[b] = ['F#', 'F#', 'D', 'D', 'B', 'B', 'C#', 'C#'][i]
for i, b in enumerate(range(33, 49)):
    BAR_CHORD[b] = ['F#', 'F#', 'D', 'D', 'A', 'A', 'E', 'E',
                    'B', 'B', 'D', 'D', 'A', 'A', 'F#', 'F#'][i]

TOKEN = {0: 0, 3: 3, 4: 5, 5: 7, 7: 10, 8: 12}
PULSE_CELLS = [
    [(0, 0), (1, 0), (2, 5), (3, 0), (4, 7), (5, 5), (6, 0)],
    [(0, 0), (1, 0), (2, 5), (3, 0), (4, 8), (5, 7), (6, 5)],
    [(0, 0), (1, 3), (2, 0), (3, 5), (4, 0), (5, 7), (6, 5)],
    [(0, 0), (1, 0), (2, 8), (3, 7), (4, 5), (5, 3), (6, 0)],
    [(0, 5), (1, 0), (2, 0), (3, 5), (4, 7), (5, 8), (6, 7)],
]


def build_pulse():
    out = []
    for b in range(3, 48):
        if b in (25, 26, 27, 28):
            continue                      # the drift's first half has no pulse; the room breathes
        cell = PULSE_CELLS[(b * 3 + b // 4) % len(PULSE_CELLS)] if b < 47 else [(0, 0), (2, 5), (4, 0), (6, 5)]
        root = ROOTS[BAR_CHORD[b]]
        for i, (e, tok) in enumerate(cell):
            if b in range(25, 33) and e > 4:
                continue                  # thin the drift's second half
            acc = 0.72 if e in (0, 2, 4, 6) else 0.58
            if b >= 33:
                acc += 0.06
            out.append(note(bar_beat(b, e), 0.42, root + TOKEN[tok], min(1.0, acc), 'staccato'))
    return out


def build_sub():
    out = []
    for b in range(3, 49):
        r = SUBS[BAR_CHORD[b]]
        v = 0.62 if b < 25 else (0.54 if b < 33 else 0.70)
        d = 3.4 if b not in (28, 32) else 1.6
        if b == 48:
            d = 1.9
        out.append(note(bar_beat(b), d, r, v))
    return out


# ------------------------------------------------------------------ the clock
HATS = [0, 1, 2, 3, 4, 5, 6]


KICKS = [(0, 2, 4), (0, 2, 3, 5), (0, 3, 5), (0, 2, 4, 6), (0, 3, 5, 6), (0, 2, 5)]
SNARES = [(3, 6), (1, 6), (2, 6), (3, 5), (2, 5), (1, 3, 6)]


def roll(bar, n=7, start=0.30, end=0.62, pitch=38):
    """A snare roll that rises on an exponential curve with alternating accents (flow law 10)."""
    out = []
    for k in range(n):
        v = start + (end - start) * (k / max(1, n - 1)) ** 1.6 + (0.03 if k % 2 == 0 else -0.03)
        out.append(note(bar_beat(bar, k), 0.2, pitch, v))
    return out


def build_drive():
    out = []
    for b in range(3, 49):
        if b in range(25, 31):
            continue                              # the drift's first six bars have no clock
        if b in (31, 32):
            # a sixteenth-note build into the apex: two bars of roll, exponential, alternating accents
            out += [note(bar_beat(b, e), 0.18, 38,
                         0.24 + 0.34 * (((b - 31) * 7 + e * 2) / 13.0) ** 1.6 + (0.025 if (e * 2) % 2 == 0 else -0.025))
                    for e in [x * 0.5 for x in range(7)]]
            out += [note(bar_beat(b, e * 0.5), 0.18, 42, 0.34 + 0.02 * e) for e in range(0, 7, 2)]
            continue
        if b == 48:
            continue                              # the last bar is emptied for the final hit and the room
        if b < 9:
            # ignition: kick and hats, then a snare roll into the launch
            out += [note(bar_beat(b, e), 0.25, 36, 0.78 if e in (0, 2, 4) else 0.62) for e in (0, 2, 4)]
            out += [note(bar_beat(b, e), 0.2, 42, 0.42 if e % 2 else 0.52) for e in HATS]
            if b == 8:
                out += roll(b, n=7, start=0.42, end=0.66)
            continue
        kicks = KICKS[(b * 3 + b // 4) % len(KICKS)]
        kicks = tuple(sorted(set(kicks) | {6}))     # a kick on beat 3 as well: no 5-eighth gap into the next bar
        snares = SNARES[(b * 2 + b // 3) % len(SNARES)]
        kv = 0.78 + 0.02 * (b % 3)
        sv = 0.66 + 0.02 * (b % 4)
        out += [note(bar_beat(b, e), 0.25, 36, kv if e in (0, 2, 4, 6) else kv - 0.08) for e in kicks]
        out += [note(bar_beat(b, e), 0.22, 38, sv + 0.04 * (e == 3)) for e in snares]
        skip = (b * 5) % 7 if b % 3 == 0 else -1
        out += [note(bar_beat(b, e), 0.2, 42, 0.40 + 0.14 * (e in (0, 2, 4, 6)) + 0.02 * (b % 2))
                for e in HATS if e != skip]
        if b % 2:
            out.append(note(bar_beat(b, 3 + (b % 4)), 0.3, 46, 0.50))   # open hat on the lean
        ghost = (b * 7) % 7
        if ghost not in snares and ghost not in kicks and b % 2 == 1:
            out.append(note(bar_beat(b, ghost), 0.18, 38, 0.30))
        if b % 6 == 0:
            out += [note(bar_beat(b, e), 0.2, 45 + k, 0.38 + 0.05 * k) for k, e in enumerate((4, 5, 6))]
    return out


def build_rails():
    cells = [
        [(0, 1), (1, 5), (2, 8), (3, 5), (4, 6), (5, 5), (6, 8)],
        [(0, 1), (1, 8), (2, 5), (3, 6), (4, 5), (5, 8)],
        [(0, 5), (1, 1), (2, 5), (3, 8), (4, 6), (5, 8), (6, 5)],
        [(0, 8), (1, 5), (2, 1), (3, 5), (4, 8), (5, 6)],
        [(0, 1), (1, 3), (2, 5), (3, 8), (4, 5), (5, 3), (6, 1)],
    ]
    key = theory.Key('F#', 'minor', 3)
    out = []
    spans = list(range(19, 25)) + list(range(27, 33)) + list(range(33, 48))
    for b in spans:
        cell = cells[(b * 2 + b // 5) % len(cells)]
        shift = (b % 4) - 1               # a third up, the cell as written, a step down, a step up
        for i, (e, deg) in enumerate(cell):
            if b >= 45 and e > 3:
                continue                  # the last bars thin out for the final hit
            if b % 5 == 0 and e == 6:
                continue                  # one bar in five loses its last note
            d = deg + shift
            if d < 1:
                d += 7
            v = 0.52 + 0.16 * (e in (0, 2, 4)) + 0.03 * (i % 3)
            out.append(note(bar_beat(b, e), 0.32, key.pitch(d - 1), min(1.0, v), 'staccato'))
    return out


# ------------------------------------------------------------------ weight and air
STABS = {
    'F#': [49, 54], 'D': [45, 50], 'A': [45, 52], 'E': [47, 52], 'B': [47, 54], 'C#': [49, 54],
}


def build_stabs():
    out = []
    turns = [(8, 0.62), (9, 0.92), (16, 0.78), (24, 0.82), (25, 0.56), (32, 0.64)]
    for b, v in turns:
        for p in STABS[BAR_CHORD[b]]:
            out.append(note(bar_beat(b), 0.9, p, v, 'staccato'))
    for b in range(33, 49, 2):
        v = 0.86 + 0.04 * ((b // 2) % 2)
        for p in STABS[BAR_CHORD[b]]:
            out.append(note(bar_beat(b), 0.7, p, v, 'staccato'))
        if b in (41, 45):
            for p in STABS[BAR_CHORD[b]]:
                out.append(note(bar_beat(b, 4), 0.5, p, v * 0.8, 'staccato'))
    return out


def build_choir():
    out = []
    chords = {
        'F#': [66, 69, 73], 'D': [62, 66, 69], 'A': [64, 69, 73],
        'E': [64, 68, 71], 'B': [62, 66, 71], 'C#': [61, 68, 73],
    }
    for b, dur in [(25, 7.0), (27, 7.0), (29, 7.0), (31, 7.0)]:
        for p in chords[BAR_CHORD[b]]:
            out.append(note(bar_beat(b), dur, p, 0.26, 'legato'))
    for b, dur in [(33, 7.0), (35, 7.0), (37, 7.0), (39, 7.0), (41, 7.0), (43, 7.0), (45, 7.0)]:
        for p in chords[BAR_CHORD[b]]:
            out.append(note(bar_beat(b), dur, p, 0.30, 'legato'))
    for p in chords['F#']:
        out.append(note(bar_beat(48), 1.8, 78 if p == 66 else p, 0.24, 'legato'))
    return out


def build_risers():
    return [
        note(bar_beat(7), 7.0, 66, 0.50, 'legato'),
        note(bar_beat(29), 14.0, 73, 0.46, 'legato'),
    ]


def build_hits():
    out = []
    for beat in (0.0, 28.0, 84.0, 112.0, 164.5):
        for p in (42, 45):
            out.append(note(beat, 0.6, p, 0.90, 'staccato'))
    return out


def main():
    hook, canon = compile_hook()
    tracks = [
        {'name': 'sub', 'instrument': 'sub_bass', 'role': 'bass', 'notes': build_sub()},
        {'name': 'pulse', 'instrument': 'hybrid:hybrid_pulse', 'role': 'ostinato', 'notes': build_pulse()},
        {'name': 'drive', 'instrument': 'drive_kit', 'role': 'drum', 'notes': build_drive()},
        {'name': 'hook', 'instrument': 'hybrid:glass_cello', 'role': 'melody', 'notes': hook},
        {'name': 'canon', 'instrument': 'hybrid:steel_music_box', 'role': 'counter', 'notes': canon},
        {'name': 'rails', 'instrument': 'hybrid:rail_marimba', 'role': 'arp', 'notes': build_rails()},
        {'name': 'stabs', 'instrument': 'hybrid:braam', 'role': 'chord', 'notes': build_stabs()},
        {'name': 'choir', 'instrument': 'hybrid:breath_choir', 'role': 'pad', 'notes': build_choir()},
        {'name': 'risers', 'instrument': 'hybrid:riser', 'role': 'fx', 'notes': build_risers()},
        {'name': 'hits', 'instrument': 'hybrid:trailer_impact', 'role': 'fx', 'notes': build_hits()},
    ]

    score = {
        'title': 'Redline Apex',
        'bpm': BPM,
        'ts': [7, 8],
        'seed': 7,
        'humanize': 'tight',
        'rubato': 0.0,
        'ritard': 0.0,
        'wander': 0.0,
        'key': 'F#',
        'mode': 'minor',
        'space': 'redline_apex_tunnel',
        'mix_preset': 'redline_apex_mix',
        'piece_type': 'redline_apex',
        'focus': 'melody',
        'intent': {
            'emotions': ['determined', 'energetic', 'mysterious', 'epic'],
            'registers': ['game_console'],
            'scenes': ['chase', 'build'],
            'tensions': ['ostinato', 'rising_line'],
            'avoid': ['dreamy', 'dark_epic'],
        },
        'mix_intent': {
            'hero': 'hook',
            'support': ['pulse', 'canon', 'rails', 'stabs', 'drive'],
            'sits_under': ['sub', 'choir', 'risers', 'hits'],
            'must_hear': ['the seven-note riff by 10 s', 'the room open at 10 s and again at 40 s',
                          'the canon cross from the right shoulder to the left ear through the apex'],
            'leave_free_hz': [],
        },
        'master': {'lufs': -24.0, 'true_peak': -1.5, 'profile': 'default'},
        'output_targets': ['stereo'],
        'duration_s': 60.0,
        'dynamics': [[0, 0.35], [21, 0.40], [28, 0.78], [56, 0.80], [84, 0.50], [98, 0.42],
                     [112, 0.90], [140, 1.0], [164, 0.95], [168, 0.55]],
        'plan': {
            'sections': [
                {'name': 'Ignition', 'start_bar': 1, 'end_bar': 8, 'start_s': 0.0, 'end_s': 10.0,
                 'energy': 0.35, 'dyn': 0.35},
                {'name': 'Launch', 'start_bar': 9, 'end_bar': 24, 'start_s': 10.0, 'end_s': 30.0,
                 'energy': 0.80, 'dyn': 0.78},
                {'name': 'Drift', 'start_bar': 25, 'end_bar': 32, 'start_s': 30.0, 'end_s': 40.0,
                 'energy': 0.45, 'dyn': 0.48},
                {'name': 'Apex', 'start_bar': 33, 'end_bar': 48, 'start_s': 40.0, 'end_s': 60.0,
                 'energy': 1.0, 'dyn': 0.95},
            ]
        },
        'tracks': tracks,
    }

    out = os.path.join(HERE, '..', 'scores', 'redline_apex_score.json')
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=1)
    dur = TOTAL_BEATS * 60.0 / BPM
    print(f'wrote {os.path.normpath(out)}')
    print(f'{len(tracks)} tracks, {sum(len(t["notes"]) for t in tracks)} notes, {dur:.3f} s written')
    for t in tracks:
        last = max((n['t'] + n['d'] for n in t['notes']), default=0.0)
        print(f'  {t["name"]:8s} {t["instrument"]:26s} {len(t["notes"]):4d} notes, last at beat {last:.2f}')


if __name__ == '__main__':
    main()

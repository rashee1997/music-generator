"""Write the score of "Green Call and Answer": 30 s, 6/8 -> 9/8 -> 6/8, kora and balafon against a bowed violin.

Run from the repository root:
    python projects/afro_forest_compare/scripts/compose_main.py

The notes are written bar by bar from one cell (A-D-E-D, 5-1-2-1 in D dorian) and its developments, because a
repeat is not a return: the cell is stated, sequenced, split between two parts, inverted and augmented on the
violin at the peak, and fragmented on the kora at the end. Times are beats (a beat is a quarter note); the meter
plan gives each bar its length, so the bar map below is the only place a bar number becomes a time.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
OUT = os.path.join(PROJECT, 'scores', 'green_call_and_answer_score.json')

BPM = 96.0
# (bar, numerator, denominator) - a 6/8 bar is 3 quarter beats, a 9/8 bar is 4.5
BARS = ([(b, 6, 8) for b in range(1, 10)] + [(10, 9, 8), (11, 9, 8)] + [(b, 6, 8) for b in range(12, 16)])
BAR_START, _t, METER_PLAN = {}, 0.0, []
for bar, num, den in BARS:
    BAR_START[bar] = _t
    METER_PLAN.append({'at_beat': _t, 'num': num, 'den': den})
    _t += num * 4.0 / den
    if len(METER_PLAN) > 1 and METER_PLAN[-1]['num'] == METER_PLAN[-2]['num'] \
            and METER_PLAN[-1]['den'] == METER_PLAN[-2]['den']:
        METER_PLAN.pop()
TOTAL_BEATS = _t                      # 48 beats = 30.0 s at 96 bpm
SEC = 60.0 / BPM

# cuts of the arc, in bars
SECTIONS = [('First Light, Wet Leaves', 1, 4, 0.20, 0.34),
            ('Kora Call', 5, 9, 0.52, 0.62),
            ('Drum Answer', 10, 11, 0.82, 0.86),
            ('The Forest Keeps It', 12, 15, 0.30, 0.34)]


def at(bar, beat):
    return round(BAR_START[bar] + beat, 4)


def note(bar, beat, pitch, dur, vel, art=None):
    n = {'t': at(bar, beat), 'd': dur, 'p': pitch, 'v': vel}
    if art:
        n['art'] = art
    return n


# ---------------------------------------------------------------- kora (GM harp, melody)
KORA = []
# A: the cell, stated then varied (a repeat is not a return)
KORA += [note(1, 0.0, 69, 1.5, 62), note(1, 1.5, 74, 0.5, 70), note(1, 2.0, 76, 0.5, 66), note(1, 2.5, 74, 0.5, 72)]
KORA += [note(2, 0.0, 69, 1.0, 56), note(2, 1.0, 74, 0.5, 68), note(2, 2.0, 76, 0.5, 64), note(2, 2.5, 69, 0.5, 60)]
KORA += [note(3, 0.0, 69, 1.5, 70), note(3, 1.5, 74, 0.5, 78), note(3, 2.0, 76, 0.5, 74), note(3, 2.5, 74, 0.5, 80)]
KORA += [note(4, 0.0, 74, 0.5, 62), note(4, 1.0, 69, 0.5, 58), note(4, 2.0, 50, 1.0, 54)]
# B: statement with the balafon under it, then the answer is left to the violin
KORA += [note(5, 0.0, 69, 1.5, 74), note(5, 1.5, 74, 0.5, 82), note(5, 2.0, 76, 0.5, 78), note(5, 2.5, 74, 0.5, 84)]
KORA += [note(6, 1.5, 65, 0.5, 66), note(6, 2.0, 67, 0.5, 70), note(6, 2.5, 69, 0.5, 72)]
KORA += [note(7, 0.0, 74, 1.5, 78), note(7, 1.5, 76, 0.5, 82), note(7, 2.0, 77, 0.5, 80), note(7, 2.5, 76, 0.5, 78)]
KORA += [note(8, 0.0, 74, 1.0, 76), note(8, 1.0, 72, 0.5, 72), note(8, 1.5, 69, 1.5, 70), note(8, 2.5, 62, 0.5, 58)]
KORA += [note(9, 1.5, 69, 0.5, 64), note(9, 2.5, 74, 0.5, 82), note(9, 3.0, 50, 0.5, 60)] if False else \
        [note(9, 1.5, 69, 0.5, 64), note(9, 2.5, 74, 0.5, 82)]
# C: birimintingo - the cell broken into a running eighth-note figure across 9/8
run1 = [69, 74, 76, 77, 76, 74, 69, 74, 72]
run2 = [74, 69, 67, 69, 74, 69, 67, 69, 74]
for i, p in enumerate(run1):
    KORA.append(note(10, 0.5 * i, p, 0.45, 78 + (4 if i % 3 == 0 else 0) + (i % 4)))
for i, p in enumerate(run2):
    KORA.append(note(11, 0.5 * i, p, 0.45, 84 + (5 if i % 3 == 0 else 0) + (i % 3)))
# D: fragmented and inverted, thinning to one note
KORA += [note(12, 0.0, 69, 1.5, 56)]
KORA += [note(13, 0.0, 74, 2.0, 54), note(13, 2.0, 69, 1.0, 48)]
KORA += [note(14, 0.0, 76, 1.0, 50), note(14, 1.0, 74, 2.0, 46)]
KORA += [note(15, 0.0, 74, 3.0, 40)]

# ---------------------------------------------------------------- balafon (modelled bars, ostinato)
FULL6 = [(0.0, 50), (0.5, 62), (1.0, 57), (1.5, 62), (2.0, 65), (2.5, 62)]      # D4 three times: the round robin
FULL9 = [(0.5 * i, p) for i, p in enumerate([50, 62, 57, 62, 65, 62, 69, 62, 57])]
SPARSE6 = [(0.0, 50), (1.5, 57)]
BALAFON = []
BALAFON += [note(3, 0.0, 50, 1.4, 58), note(3, 1.5, 57, 1.4, 50)]
BALAFON += [note(4, 0.0, 50, 1.4, 62), note(4, 1.5, 62, 0.45, 56), note(4, 2.0, 57, 0.45, 60)]
for bar in (5, 6, 7, 8, 9):
    acc = {5: 0, 6: 2, 7: 4, 8: 1, 9: 6}[bar]          # the accent moves: no two bars are the same bar
    for i, (beat, pitch) in enumerate(FULL6):
        BALAFON.append(note(bar, beat, pitch, 0.45, 54 + acc + (6 if beat == 0.0 else 0) + (i % 3)))
for bar in (10, 11):
    acc = 8 if bar == 10 else 12
    for i, (beat, pitch) in enumerate(FULL9):
        BALAFON.append(note(bar, beat, pitch, 0.45, 58 + acc + (5 if beat in (0.0, 2.0, 4.0) else 0) + (i % 3)))
for bar in (12, 13):
    for beat, pitch in SPARSE6:
        BALAFON.append(note(bar, beat, pitch, 1.4, 52 if bar == 12 else 44))
BALAFON += [note(14, 0.0, 50, 1.5, 40)]

# ---------------------------------------------------------------- violin (modelled bow, counter, slurred)
LEGATO = 'legato'
VIOLIN = [
    # B: the answer speaks in the kora's rest, slurred across the barline
    note(6, 0.0, 77, 0.75, 72, LEGATO), note(6, 0.75, 76, 0.75, 68, LEGATO), note(6, 1.5, 74, 1.5, 74, LEGATO),
    note(8, 0.0, 69, 1.0, 66, LEGATO), note(8, 1.0, 72, 1.0, 70, LEGATO), note(8, 2.0, 74, 1.0, 74, LEGATO),
    note(9, 0.0, 77, 0.5, 72, LEGATO), note(9, 0.5, 76, 0.5, 70, LEGATO), note(9, 1.0, 74, 2.0, 76, LEGATO),
    # C: the cell inverted (down instead of up) and augmented to fit 9/8
    note(10, 0.0, 74, 1.5, 82, LEGATO), note(10, 1.5, 69, 1.5, 78, LEGATO), note(10, 3.0, 67, 1.5, 80, LEGATO),
    note(11, 0.0, 77, 1.5, 86, LEGATO), note(11, 1.5, 76, 1.5, 82, LEGATO), note(11, 3.0, 74, 1.5, 84, LEGATO),
    # D: one held note, then it lets go
    note(12, 0.0, 74, 2.5, 56, LEGATO),
]

# ---------------------------------------------------------------- cello (GM bow, bass floor, retriggered each bar)
CELLO_PITCH = {1: 38, 2: 45, 3: 38, 4: 45, 5: 38, 6: 48, 7: 50, 8: 48, 9: 45, 10: 43, 11: 45, 12: 38, 13: 45,
               14: 38, 15: 38}
CELLO = []
for bar, pitch in CELLO_PITCH.items():
    length = 4.5 if bar in (10, 11) else 3.0
    if bar == 15:
        length = 3.0
    vel = {1: 44, 2: 40, 3: 46, 4: 42, 5: 52, 6: 50, 7: 56, 8: 52, 9: 50, 10: 64, 11: 66, 12: 44, 13: 40, 14: 36,
           15: 34}[bar]
    CELLO.append(note(bar, 0.0, pitch, length, vel))

# ---------------------------------------------------------------- djembe (bass 64, tone 63, slap 60)
DJEMBE = []
DJ = {5: [(0.0, 64, 96), (1.0, 63, 72), (2.0, 60, 80), (2.5, 63, 64)],
      6: [(0.0, 64, 92), (1.0, 63, 68), (2.0, 60, 76), (2.5, 63, 60)],
      7: [(0.0, 64, 100), (1.0, 63, 78), (1.5, 63, 58), (2.0, 60, 84), (2.5, 63, 66)],
      8: [(0.0, 64, 98), (1.0, 63, 70), (2.0, 60, 78), (2.5, 63, 62)],
      9: [(0.0, 64, 104), (0.5, 60, 70), (1.0, 63, 76), (2.0, 60, 88), (2.5, 63, 72), (2.75, 60, 62)],
      10: [(0.0, 64, 108), (1.0, 63, 80), (2.0, 60, 90), (3.0, 63, 74), (3.5, 60, 82)],
      11: [(0.0, 64, 110), (1.0, 63, 84), (2.0, 60, 94), (3.0, 63, 76), (3.5, 60, 86), (4.0, 63, 70)],
      12: [(0.0, 64, 66)],
      13: [(0.0, 64, 54)]}
for bar, hits in DJ.items():
    for beat, pitch, vel in hits:
        DJEMBE.append(note(bar, beat, pitch, 0.25, vel))

# ---------------------------------------------------------------- shekere (beaded gourd, the up-strokes)
SHEKERE = []
for bar in (5, 6, 7, 8, 9):
    for i, beat in enumerate((0.5, 1.5, 2.5)):
        SHEKERE.append(note(bar, beat, 70, 0.2, 78 + (12 if i == 1 else 0) + (bar % 5) * 3))
for bar in (10, 11):
    for i, beat in enumerate((0.5, 1.5, 2.5, 3.5, 4.0)):
        SHEKERE.append(note(bar, beat, 70, 0.2, 88 + (14 if i % 2 == 0 else 0) + (bar % 4) * 3))
SHEKERE += [note(12, 0.5, 70, 0.2, 68), note(12, 2.5, 70, 0.2, 74)]

# ---------------------------------------------------------------- the score
score = {
    'title': 'Green Call and Answer',
    'bpm': BPM,
    'ts': [6, 8],
    'meter_plan': METER_PLAN,
    'key': 'D',
    'mode': 'dorian',
    'seed': 7,
    'humanize': {'preset': 'natural'},
    'space': 'green_call_and_answer_room',
    'mix_preset': 'green_call_and_answer_mix',
    'piece_type': 'green_call_and_answer',
    'focus': 'melody',
    'foreground': ['kora'],
    'output_targets': ['stereo'],
    'intent': {'emotions': ['wonder', 'joyful', 'calm'], 'registers': ['documentary'],
               'scenes': ['establish', 'reveal'], 'tensions': [], 'avoid': []},
    'mix_intent': {'hero': 'kora', 'support': ['balafon', 'cello_low'],
                   'sits_under': ['green_forest_deep'],
                   'must_hear': ['the kora cell before 2 s', 'the balafon answering under it by 6 s',
                                 'the violin slurring its answer by 9 s'],
                   'leave_free_hz': [900, 3400]},
    'dynamics': [[0.0, 0.34], [7.5, 0.44], [12.0, 0.52], [16.875, 0.72], [22.5, 0.5], [27.0, 0.32], [30.0, 0.22]],
    'master': {'lufs': -16.0, 'true_peak': -1.5, 'tone': 'warm'},
    'plan': {'sections': [
        {'name': name, 'start_bar': b0, 'end_bar': b1,
         'start_s': round(BAR_START[b0] * SEC, 3),
         'end_s': round((BAR_START[b1] + (4.5 if b1 in (10, 11) else 3.0)) * SEC, 3),
         'energy': energy, 'dyn': dyn}
        for name, b0, b1, energy, dyn in SECTIONS]},
    'tracks': [
        {'name': 'kora', 'instrument': 'kora', 'role': 'melody', 'notes': KORA},
        {'name': 'balafon', 'instrument': 'synth:balafon', 'role': 'ostinato', 'gain_db': -8.0, 'notes': BALAFON},
        {'name': 'violin', 'instrument': 'synth:violin', 'role': 'counter', 'gain_db': -7.5, 'notes': VIOLIN},
        {'name': 'cello', 'instrument': 'cello_low', 'role': 'bass', 'notes': CELLO},
        {'name': 'djembe', 'instrument': 'djembe', 'role': 'drum', 'notes': DJEMBE},
        {'name': 'shekere', 'instrument': 'shekere', 'role': 'drum', 'notes': SHEKERE},
        {'name': 'forest', 'instrument': 'env:green_forest_deep', 'role': 'environment', 'notes': []},
    ],
}

with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    json.dump(score, f, indent=2, ensure_ascii=False)
    f.write('\n')

print('bars', len(BARS), 'beats', TOTAL_BEATS, 'seconds', round(TOTAL_BEATS * SEC, 3))
for t in score['tracks']:
    print(f"  {t['name']:8s} {t['role']:12s} {len(t['notes']):4d} notes")
for s in score['plan']['sections']:
    print(f"  {s['name']:24s} {s['start_s']:6.3f} - {s['end_s']:6.3f} s  bars {s['start_bar']}-{s['end_bar']}")
print('wrote', OUT)

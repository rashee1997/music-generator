"""Tornado Escape: writes scores/tornado_score.json (the sheet direction/direction_tornado.json is hand-written and read here for the sections).

88 s: 60 bars of 7/8 (grouped 2+2+3) at 144 quarter-note BPM, so one bar is 3.5 beats and the eighth is 0.5 beat. Notes are in beats.
Pure orchestra: no sound effects, no ambience. Every part is a project hybrid (SSO + SoundFont, a model on timpani and choir).

The idea, the hook (the gust cell A Bb | A F | D Eb D), how it is developed, and the dynamic line are in STATUS.md and
direction/composer_brief.json; each instrument is written to its page (`python scripts/instrument_notes.py show <instrument>`).
Sections (0-based bars): green_sky 0-7, sighting 8-15, run 16-31, debris 32-39, eye 40-45, wall 46-55 (a semitone up), daybreak 56-59.
"""
import json
import pathlib
import random

PROJECT = pathlib.Path(__file__).resolve().parent.parent
rng = random.Random(77)                       # fixed seed: the same human spread on every run
BAR, EIGHTH = 3.5, 0.5
SEC = dict(green_sky=(0, 8), sighting=(8, 16), run=(16, 32), debris=(32, 40), eye=(40, 46), wall=(46, 56), daybreak=(56, 60))
SLAM = 39                                      # the stop-time bar: one tutti hit on its downbeat, then nothing until the eye
OFF = (0, 1, 3, 5, 7, 8, 10)                   # D Phrygian above D: D Eb F G A Bb C
CELL = (4, 5, 4, 2, 0, 1, 0)                   # the gust cell as scale steps above D4: A Bb A F D Eb D  (2+2+3 eighths)
CH = {'Dm': (2, 5, 9), 'Eb': (3, 7, 10), 'F': (5, 9, 0), 'Gm': (7, 10, 2), 'Bb': (10, 2, 5), 'C': (0, 4, 7), 'A': (9, 1, 4), 'D': (2, 6, 9)}
PROG = ('Dm ' * 8 + 'Dm Dm Eb Dm Dm Eb Dm A ' + 'Dm Eb F Eb Dm Eb Gm Eb Dm F Gm Bb Bb C Bb A ' + 'Bb C Dm Eb Bb C Eb Dm ' + 'Dm Dm Bb F Gm Dm '
        + 'Dm Eb F Gm Eb F Gm A Bb A ' + 'Bb Gm A D').split()
assert len(PROG) == 60


def sec_of(bar):
    return next(n for n, (a, b) in SEC.items() if a <= bar < b)


def shift(bar):                                # the wall is lifted a semitone (D to Eb)
    return 1 if SEC['wall'][0] <= bar < SEC['wall'][1] else 0


def sc(i, bar=0):                              # scale step above D4 (may be negative) -> MIDI pitch
    return 62 + 12 * (i // 7) + OFF[i % 7] + shift(bar)


def near(pc, target):                          # the pitch of this pitch class closest to target
    base = target - ((target - pc) % 12)
    return base if target - base <= base + 12 - target else base + 12


def tone(bar, k, target):                      # chord tone k (0 root, 1 third, 2 fifth) of this bar near target
    return near((CH[PROG[bar]][k] + shift(bar)) % 12, target + shift(bar))


def level(bar):                                # the written dynamic line, 0..1, per bar (STATUS.md: the dynamic line)
    s, i = sec_of(bar), bar - SEC[sec_of(bar)][0]
    return {'green_sky': lambda: 0.5 + 0.03 * i, 'sighting': lambda: 0.62 + 0.04 * i, 'run': lambda: 0.78 + 0.01 * i, 'debris': lambda: 0.95 + 0.007 * i,
            'eye': lambda: (0.5, 0.5, 0.52, 0.52, 0.55, 0.55)[i], 'wall': lambda: 0.98 + 0.002 * i, 'daybreak': lambda: (0.6, 0.55, 0.5, 0.45)[i]}[s]()


VEL_FLOOR, VEL_SPAN = 32, 91                   # the recorded layers are steepest below velocity ~40 (knowledgebase hybrid-sf2-sso-mixing): the quiet end starts at 32


def V(bar, acc=0, amp=1.0, spread=4):          # velocity: the SSO layers switch recording with it, so the whole range is used
    return max(1, min(127, int(VEL_FLOOR + VEL_SPAN * level(bar) * amp + acc + rng.randint(-spread, spread))))


def t_(bar, k=0.0):
    return round(bar * BAR + k * EIGHTH, 4)


T = {}


LEAD_BEATS = {'gale_tremolo': 0.132}            # the SSO tremolo patch speaks ~27 ms after the written beat (stem.edge, attempt 2): played that far ahead, as a section does


def n(track, bar, k, d, p, v):
    T.setdefault(track, []).append(dict(t=max(0.0, round(t_(bar, k) - LEAD_BEATS.get(track, 0.0), 4)), d=round(d, 3), p=int(p), v=int(max(1, min(127, v)))))


def roll(track, bar, count, spacing, pitch, lo, hi, d=0.24):
    """A drum roll that swells on an exponential curve with alternating accents (never a flat or linear run: machine_gun_percussion)."""
    for k in range(count):
        v = lo + (hi - lo) * (k / max(1, count - 1)) ** 1.6 + (3 if k % 2 == 0 else -3)
        T.setdefault(track, []).append(dict(t=round(bar * BAR + k * spacing, 4), d=d, p=int(pitch), v=int(max(1, min(127, v)))))


# the user asked for the piece fully on the recorded library (sfizz plays every part); SSO has no choir, so the choir part is the violas, legato
SFZ_ONLY = {'wail_choir': 'Strings - Notation/Violas Legato'}
HEADS = (0, 2, 4)                              # the 2+2+3 group heads: where the cellos accent and the brass land


def bass_root(bar, lo=26):                     # a root in D1..C#2 (basses) or D2..C#3 (timpani, lo=38)
    return near((CH[PROG[bar]][0] + shift(bar)) % 12, lo + 5)


for bar in range(60):
    s, i = sec_of(bar), bar - SEC[sec_of(bar)][0]
    # ---- floor_shaker (basses): the pedal, then the 2+2+3 heads, held in the eye, one hit on the slam
    if bar == SLAM:
        n('floor_shaker', bar, 0, 0.45, bass_root(bar), 127)
    elif s in ('green_sky', 'eye', 'daybreak') or (s == 'sighting' and bar < 12) or bar == SLAM - 1:
        n('floor_shaker', bar, 0, 3.4, 26 if s != 'wall' else 27, V(bar, 0, 0.7))
    else:
        for k, d in zip(HEADS, (0.9, 0.9, 1.5)):
            n('floor_shaker', bar, k, d, bass_root(bar), V(bar, 10 if k == 0 else 0, 0.72))
    # ---- ostinato_engine (celli): tonic, fifth, octave and a flat-second neighbour; one note changes per repeat
    if 8 <= bar < SLAM + 1 or SEC['wall'][0] <= bar < SEC['wall'][1]:
        root = near((CH[PROG[bar]][0] + shift(bar)) % 12, 43)
        if bar == SLAM:
            n('ostinato_engine', bar, 0, 0.45, root, 124)
            n('ostinato_engine', bar, 0, 0.45, root + 12, 118)
        else:
            figure = (0, 0, 7, 0, 12, 7, 1 if bar % 2 else 0)
            for k, off in enumerate(figure):
                if bar < 10 and k not in HEADS or bar == SLAM - 1 and k != 0:
                    continue
                acc = 12 if k == 0 else 8 if k == 4 else 5 if k == 2 else -7
                n('ostinato_engine', bar, k, 0.46, root + off, V(bar, acc, 0.78))
    # ---- grit_viola: the road, off the group heads; fragments of the cell in the run
    if (SEC['run'][0] <= bar < SEC['debris'][1] and bar < SLAM - 1) or SEC['wall'][0] <= bar < SEC['wall'][1] or 12 <= bar < 16:
        ks = (5,) if bar < 16 else (1, 3, 5)
        for j, k in enumerate(ks):                                              # the road: a held lean on the last hit, a ghost between, a swell over four bars
            n('grit_viola', bar, k, 0.3 if k != 5 else 0.7, tone(bar, 1 if k != 5 else 2, 59 + (bar % 3)), V(bar, (4, -16, 10)[j % 3] if len(ks) > 1 else 6, 0.55 + 0.1 * (bar % 4)))
        if SEC['run'][0] <= bar < SEC['debris'][0] and bar % 4 == 1:         # fragmentation: the last group of the cell, D Eb D
            for k, idx in zip((4, 5, 6), (0, 1, 0)):
                n('grit_viola', bar, k, 0.4, sc(idx + 0, bar), V(bar, 14, 0.9))
    if bar == SLAM:
        n('grit_viola', bar, 0, 0.45, tone(bar, 1, 57), 120)
    # ---- gale_tremolo (violins II tremolo): weather over the pedal; climbs a step per bar in the sighting
    if bar < SLAM - 0 and not (s == 'eye'):
        if s == 'green_sky' and bar >= 4:
            n('gale_tremolo', bar, 0, 3.62, (69, 69, 70, 69)[bar - 4], V(bar, 0, 0.7))
        elif s == 'sighting':
            n('gale_tremolo', bar, 0, 3.62, sc(4 + i, bar), V(bar, 0, 0.85))
        elif s == 'run':
            n('gale_tremolo', bar, 0, 3.62, tone(bar, 2, 76), V(bar, 0, 0.8))
        elif s == 'debris' and bar < SLAM:
            n('gale_tremolo', bar, 0, 3.62, tone(bar, 2, 72), V(bar, 4, 0.9))
    if s == 'wall':
        n('gale_tremolo', bar, 0, 3.62, tone(bar, 2, 88), V(bar, 0, 0.95))
    if s == 'daybreak' and bar < 58:
        n('gale_tremolo', bar, 0, 3.62, 81, V(bar, 0, 0.6))
    # ---- snap_staccato (violins II staccato): panic, a rising chord-tone figure, targets shifting every other bar
    if SEC['run'][0] <= bar < SLAM - 1 or s == 'wall':
        targets = (64, 67, 71, 76, 79, 83, 79)
        shiftup = (bar * 3) % 5 + (3 if bar >= 24 else 0)
        for k, deg in enumerate((0, 1, 2, 0, 1, 2, 1)):
            if bar % 4 == 3 and k == 3:
                continue                                                          # the figure breathes: a rest every fourth bar
            dur = 0.9 if (k == 6 and bar % 4 == 1) else 0.5 if k in HEADS else 0.3  # heads lean, the rest snap, one held pickup
            n('snap_staccato', bar, k, dur, tone(bar, deg, targets[k] + shiftup), V(bar, 10 if k in HEADS else -14 if k == 5 else -3, 0.5 + 0.08 * (bar % 4)))
    if bar == SLAM:
        for k in (0, 1, 2):
            n('snap_staccato', bar, 0, 0.45, tone(bar, k, 71), 112 + 5 * k)
    # ---- bowed_silk (violins I legato): the human voice; the cell sequenced in the sighting, a long line in the run, the cell a semitone up and late in the wall
    if s == 'sighting':
        if i % 2 == 0:                                       # a two-bar phrase: the cell, then its last note held, a step higher each time
            for k, idx in enumerate(CELL):
                n('bowed_silk', bar, k, 0.48 if k < 6 else 4.0, sc(idx + i // 2, bar), V(bar, 7 if k in HEADS else 0, 0.85))
    elif s == 'run' or (s == 'debris' and bar < SLAM):
        n('bowed_silk', bar, 0, 3.4, tone(bar, 2, 81 if s == 'run' else 84), V(bar, 0, 0.72))
    elif s == 'wall':
        if i % 2 == 0:                                       # displaced one eighth late, an octave up; the last note is held through the next bar
            for k, idx in enumerate(CELL):
                n('bowed_silk', bar, k + 1, 0.48 if k < 6 else 3.0, sc(idx + 7 + i // 2, bar), V(bar, 8 if k in HEADS else 0, 1.0))
    elif s == 'daybreak':
        n('bowed_silk', bar, 0, 3.4, (70, 74, 69, 62)[i], V(bar, 0, 0.9))
        if bar == 59:
            n('bowed_silk', bar, 0, 3.4, 66, V(bar, -4, 0.9))
            n('bowed_silk', bar, 0, 3.4, 69, V(bar, -6, 0.9))
    # ---- siren_horns: a swell in the sighting, then the cell in augmentation (each note doubled) over the debris; held fifths in the run and wall
    if 10 <= bar < 16:
        n('siren_horns', bar, 0, 3.4, tone(bar, 0, 50), 40 + 7 * (bar - 10))
        n('siren_horns', bar, 0, 3.4, tone(bar, 2, 57), 36 + 7 * (bar - 10))
    elif s == 'run':
        n('siren_horns', bar, 0, 3.4, tone(bar, 0, 48 + 2 * (bar % 3)), V(bar, 0, 0.8))
        n('siren_horns', bar, 0, 3.4, tone(bar, 2, 55 + 2 * (bar % 4)), V(bar, -4, 0.8))
    elif s == 'debris' and bar < SLAM - 1:
        j, half = (bar - 32) // 2, (bar - 32) % 2          # three statements, two bars each, a step higher each time
        for k, idx in enumerate(CELL):                      # k-th note of the statement starts k beats after the statement's first bar
            pos = k * 1.0 - half * BAR
            if 0 <= pos < BAR:
                T.setdefault('siren_horns', []).append(dict(t=round(bar * BAR + pos, 4), d=0.98, p=sc(idx - 7 + j, bar), v=V(bar, 4 if k in (0, 2, 4) else 0, 1.0)))
    elif bar == SLAM - 1:
        n('siren_horns', bar, 0, 3.4, 50, 108)
        n('siren_horns', bar, 0, 3.4, 57, 104)
    elif s == 'wall':
        n('siren_horns', bar, 0, 3.4, tone(bar, 0, 53), V(bar, 4, 1.0))
        n('siren_horns', bar, 0, 3.4, tone(bar, 2, 60), V(bar, 0, 1.0))
    elif s == 'daybreak' and bar < 58:
        n('siren_horns', bar, 0, 3.4, 50, V(bar, 0, 0.7))
    if bar == SLAM:
        n('siren_horns', bar, 0, 1.4, 50, 125)
        n('siren_horns', bar, 0, 1.4, 57, 121)
    # ---- blast_trombones: marcato accents that land with the cellos
    if bar in (14, 15):
        n('blast_trombones', bar, 0, 0.6, tone(bar, 0, 46), 66 + 12 * (bar - 14))
    elif SEC['run'][0] <= bar < SLAM - 1:
        for k in ((0, 4) if s == 'run' else HEADS):
            n('blast_trombones', bar, k, 0.55, tone(bar, 0 if k != 2 else 2, 46), V(bar, 8 if k == 0 else 2, 0.9))
    elif s == 'wall':
        for k in HEADS:
            n('blast_trombones', bar, k, 0.6, tone(bar, 0 if k != 2 else 2, 46), V(bar, 8, 1.0))
    if bar == SLAM:
        for k in (0, 2):
            n('blast_trombones', bar, 0, 1.2, tone(bar, k, 47), 127)
    # ---- gust_flutes: whispers, then runs thrown across the stage like a gust; the cell's last group in the run
    if bar == 7:
        for k, idx in zip((4, 5, 6), (7, 8, 9)):
            n('gust_flutes', bar, k, 0.35, sc(idx, bar), 50 + 4 * (k - 4))
    elif 12 <= bar < 16:
        for k in range(3, 7):
            n('gust_flutes', bar, k, 0.35, sc(7 + k - 3 + (bar - 12), bar), V(bar, 0, 0.7))
    elif s == 'run' and bar >= 19 or s == 'debris' and bar in (33, 35, 37):
        if bar % 4 == 3 and s == 'run':                    # the last group of the cell, an octave up
            for k, idx in zip((4, 5, 6), (0, 1, 0)):
                n('gust_flutes', bar, k, 0.4, sc(idx + 7, bar), V(bar, 12, 0.9))
        elif bar % 2 == 0 or s == 'debris':
            st = 7 + (bar * 3) % 5 if s == 'run' else 9
            for k in range(7):
                n('gust_flutes', bar, k, 0.9 if k == 6 else 0.5 if k in HEADS else 0.3, sc(st + k, bar), V(bar, 0, 0.72))
    elif s == 'wall':
        st = 9 + (bar - 46) % 4
        for k in range(7):
            n('gust_flutes', bar, k, 0.9 if k == 6 else 0.5 if k in HEADS else 0.3, sc(st + k, bar), V(bar, 3 if k in HEADS else 0, 0.75))
    # ---- lonely_reed (cor anglais): the hook first, alone; the eye; the resolved cell
    if bar in (2, 5):
        lo = -1 if bar == 5 else 0
        for k, idx in enumerate(CELL):
            n('lonely_reed', bar, k, 0.48 if k < 6 else 2.4, sc(idx + lo, bar), 84 + (8 if bar == 5 else 0) + (6 if k in HEADS else 0))
    elif bar == 7:
        n('lonely_reed', bar, 0, 3.4, 69, 78)
    elif s == 'eye' and bar in (41, 43, 45):
        n('lonely_reed', bar, 0, 3.4 if bar < 45 else 3.4, (69, 62, 63)[(bar - 41) // 2], 72 + 3 * ((bar - 41) // 2))
    elif bar == 56:
        for k, p in enumerate((69, 70, 69, 66, 62, 66, 69)):   # A Bb A F# | D F# A: the flat second leaves
            n('lonely_reed', bar, k, 0.48 if k < 6 else 5.0, p, 86 + (6 if k in HEADS else 0))
    # ---- glass_arp (harp): shimmer, rising runs, glissandi as wind, the final D major
    if s == 'green_sky' and bar % 2 == 1:
        n('glass_arp', bar, 0, 1.2, sc(11 + (bar // 2) % 2), 54 + 2 * bar)
        n('glass_arp', bar, 3, 1.0, sc(8), 52 + 2 * bar)
    elif s == 'sighting' and bar % 2 == 1 or bar in (16, 20, 24, 28, 32) or (s == 'wall' and bar % 2 == 0):
        up = s != 'run' and bar != 32
        for k in range(7):
            idx = (2 + k + bar % 3) if s == 'sighting' else (7 + k + (bar // 2) % 3) if s == 'wall' else (14 - k - (bar // 4) % 3)
            at = sum(0.3 * 0.92 ** j for j in range(k))        # the run accelerates: its onsets are not a grid
            T.setdefault('glass_arp', []).append(dict(t=round(bar * BAR + at, 4), d=1.0 if (s == 'wall' and k >= 5) else 0.4, p=sc(idx, bar), v=V(bar, 0, 0.7)))   # a wall run lands on a held note
    elif bar in (57, 58):
        # the climb stays inside the SSO harp's key map (it ends at MIDI 96): bar 58 climbs to F# (the major third) on top
        for k, p in enumerate((62, 66, 69, 74, 78, 81, 86) if bar == 57 else (66, 69, 74, 78, 81, 86, 90)):
            n('glass_arp', bar, k, 1.2 if k < 6 else 2.3, p, 55 - 10 * (bar - 57))
    elif bar == 59:
        n('glass_arp', bar, 0, 1.5, 74, 44)   # a harp note cannot be held 3.4 beats: written to its decay
    # ---- the sky is not empty: violas hold the pedal's fifth, a timpani swell on each pair of bars, the choir opens from bar 4
    if s == 'green_sky' and bar < 7:
        n('grit_viola', bar, 0, 3.62, near((CH[PROG[bar]][2]) % 12, 54), V(bar, -4, 0.8))
        n('bowed_silk', bar, 0, 3.4, tone(bar, 0, 69), V(bar, -10, 0.8))
        if bar % 2 == 0:
            roll('thunder_timpani', bar, 6, EIGHTH, 38, 40, 78, 0.45)
    if s == 'green_sky' and bar >= 4:
        n('wail_choir', bar, 0, 3.4, tone(bar, 1, 62), V(bar, -14, 0.8))
    # ---- ice_shimmer (glockenspiel + celesta-like ring): the bright top, on the group heads of the sighting and the wall
    if s == 'sighting' and bar % 2 == 1 or s == 'wall' and bar % 2 == 0:
        for k, idx in zip(HEADS, (4, 5, 4)):
            n('ice_shimmer', bar, k, 1.4, sc(idx + 7, bar), V(bar, 4, 0.9))
    # ---- thunder_timpani: rolls under swells, hits on the heads, a gap, one soft heartbeat in the eye
    tp = bass_root(bar, 38)
    if bar == 7:
        roll('thunder_timpani', bar, 7, EIGHTH, 38, 24, 62, 0.45)
    elif bar in (12, 13, 14):
        for k in (0, 4):
            n('thunder_timpani', bar, k, 0.9, tp, V(bar, 0, 0.9))
    elif bar == 15:
        roll('thunder_timpani', bar, 7, EIGHTH, tp, 44, 100, 0.45)
    elif s == 'run':
        for k in ((0, 4) if bar % 4 != 3 else (0,)):
            n('thunder_timpani', bar, k, 0.9, tp, V(bar, 6 if k == 0 else 0, 1.0))
    elif s == 'debris' and bar < SLAM - 1:
        for k in HEADS:
            n('thunder_timpani', bar, k, 0.9, tp, V(bar, 6, 1.0))
    elif bar == SLAM - 1:
        roll('thunder_timpani', bar, 14, 0.25, tp, 58, 118)    # a sixteenth-note roll swelling into the slam
    elif bar == SLAM:
        n('thunder_timpani', bar, 0, 0.5, tp, 127)
    elif bar == 44:
        n('thunder_timpani', bar, 0, 1.5, 38, 38)
    elif s == 'wall':
        if bar >= 54:
            roll('thunder_timpani', bar, 14, 0.25, tp, 84 + 6 * (bar - 54), 120)
        else:
            for k in HEADS:
                n('thunder_timpani', bar, k, 0.9, tp, V(bar, 6, 1.0))
    elif bar == 56:
        n('thunder_timpani', bar, 0, 1.5, 38, 58)
    # ---- wail_choir: the cell inverted and slow in the eye, a high wail over the wall
    if s == 'wall':
        n('wail_choir', bar, 0, 3.4, tone(bar, 1, 64), V(bar, -6, 0.9))
        n('wail_choir', bar, 0, 3.4, tone(bar, 1, 76), V(bar, -10, 0.9))
# the top end: a piccolo doubles the flute runs an octave up (only where it stays in its range), violin harmonics shimmer over the run and the wall
T['frost_piccolo'] = [dict(n, p=n['p'] + 12, v=max(1, n['v'] - 14 + 4 * (int(n['t'] // BAR) % 4))) for n in T.get('gust_flutes', []) if n['t'] >= 16 * BAR and n['p'] + 12 <= 100 and int(n['t'] // BAR) % 3 != 0]

# the eye: the choir sings the cell inverted around A, an octave down, one note every three beats; the glockenspiel answers with the cell itself
for k, idx in enumerate(CELL):
    inv = 8 - idx
    ts = t_(40) + 3.0 * k
    T.setdefault('wail_choir', []).append(dict(t=round(ts, 4), d=3.1, p=sc(inv - 7), v=34 + 3 * min(k, 6 - k) + rng.randint(-2, 2)))
for rep, (t0, v0) in enumerate(((t_(40), 34), (t_(43) + 0.5, 26))):
    for k, idx in enumerate(CELL):
        T.setdefault('ice_shimmer', []).append(dict(t=round(t0 + 1.5 * k, 4), d=1.4, p=sc(idx + 7), v=v0 + rng.randint(-2, 2) + (4 if k in (0, 2, 4) else 0)))

with open(PROJECT / "direction" / "direction_tornado.json", encoding='utf-8') as fh:
    sheet = json.load(fh)
parts = {p['part']: p for p in sheet['instrumentation']['parts']}
order = [p['part'] for p in sheet['instrumentation']['parts']]
tracks = []
for name in order:
    notes = sorted(T.get(name, []), key=lambda e: (e['t'], e['p']))
    if not notes:
        continue
    tracks.append(dict(name=name, instrument=name, role=parts[name]['role'], notes=notes))

total = 60 * BAR
score = dict(
    title='Tornado Escape', bpm=144.0, ts=[7, 8], seed=77, key='D', mode='phrygian', humanize='natural',
    space='tornado_escape_room', mix_preset='tornado_escape_mix', piece_type='tornado_escape',
    dynamics=[[0, 0.55], [28, 0.6], [56, 0.74], [112, 0.93], [136.0, 1.0], [136.6, 0.45], [140, 0.45], [160.9, 0.55], [161, 1.0], [196, 1.0], [200, 0.55], [210, 0.2]],
    ritard=0.0, ritard_beats=0, duration_s=87.5,
    master=dict(lufs=-16.0, true_peak=-1.5, tone='neutral'), output_targets=['stereo'],
    focus='groove', intent=sheet['intent'],
    plan=dict(sections=[dict(name=s['name'], start_s=s['start_s'], end_s=s['end_s'], energy=s['energy']) for s in sheet['sections']]),
    tracks=tracks)
out = PROJECT / "scores" / "tornado_score.json"
out.write_text(json.dumps(score, indent=1), encoding='utf-8')
print(f'wrote {out}: {len(tracks)} tracks, {sum(len(t["notes"]) for t in tracks)} notes, {total:.1f} beats')

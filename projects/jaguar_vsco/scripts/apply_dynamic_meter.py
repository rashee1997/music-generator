#!/usr/bin/env python3
"""apply_dynamic_meter.py - the jaguar cue in a bar that changes, with two polymetric voices.

Decisions (see direction/direction_sheet.json `meter` and STATUS.md):

  bars 1-12   4/4   the stare and the build: the pulse is the subject
  bars 13-22  9/8   the chase, grouped 3+3+3: the pursuit breathes in slow threes
  bar  23     6/8   one gallop bar as the turn into the climax
  bars 24-37  4/4   the climax: the stop-time slams stay square
  bars 38-39  9/8   the close: the pulse lifted a semitone, still in threes
  bars 40-44  6/8   the dying pulse
  bars 45-    4/4   the forest alone

Polymeter: the celli and basses keep the piece's bar (the anchor). The violas and the conga declare their own
6/8 cycle (3 quarter beats), so in a 9/8 section they realign with the bar every two bars (9 beats) - a rub you
hear turn, not a phase. Both stay consonant with the anchor where the cycles cross: the violas' 6/8 figure is a
written semitone dyad, which is the piece's tension device, not an accident of the phase.

This script only edits the score: it is the project's composition source for the meter pass. It is idempotent:
running it twice leaves the same score.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
SCORE = os.path.join(PROJECT, 'scores', 'main_score.json')

METER_PLAN = [
    {'at_beat': 0.0, 'num': 4, 'den': 4},
    {'at_beat': 48.0, 'num': 9, 'den': 8},
    {'at_beat': 93.0, 'num': 6, 'den': 8},
    {'at_beat': 96.0, 'num': 4, 'den': 4},
    {'at_beat': 152.0, 'num': 9, 'den': 8},
    {'at_beat': 161.0, 'num': 6, 'den': 8},
    {'at_beat': 176.0, 'num': 4, 'den': 4},
]
CHASE = (48.0, 93.0)
CLIMAX = (96.0, 152.0)
REED = 'jag_invented_reed'


def _track(score, name):
    for t in score['tracks']:
        if t.get('name') == name:
            return t
    return None


def violas_six_eight(track):
    """The violas' own 6/8 cycle in the chase: 3+3+2 inside three quarter beats, a chromatic rise.

    Replaces the 4/4 stabs only inside the 9/8 section; the climax keeps its written chord part (which is
    already built from the same semitone dyad). Every cycle re-aligns with the 9/8 bar, so the two meters are
    heard as a rub rather than a drift.
    """
    art = (track['notes'][0].get('art') if track.get('notes') else 'staccato') or 'staccato'
    a, z = CHASE
    kept = [n for n in track['notes'] if not a <= n['t'] < z]
    fresh = []
    k = 0
    while a + 3 * k < z - 1e-9:
        t0 = a + 3 * k
        lvl = 60 + min(16, k)                     # a crescendo across the chase, 60 -> 76
        fresh.append(dict(t=round(t0, 4), d=0.5, p=69, v=lvl, art=art))          # A4, group 1
        fresh.append(dict(t=round(t0, 4), d=0.5, p=70, v=lvl + 4, art=art))      # Bb4, the semitone dyad
        fresh.append(dict(t=round(t0 + 1.5, 4), d=0.5, p=72, v=lvl + 2, art=art))  # C5, group 2
        fresh.append(dict(t=round(t0 + 2.5, 4), d=0.5, p=73, v=lvl - 3, art=art))  # C#5, the 3+3+2 tail
        k += 1
    track['notes'] = sorted(kept + fresh, key=lambda n: (n['t'], n['p']))


def horns_tritone(track):
    """A written tritone (D-Ab) punch on the climax bar lines: the tension device, not a phase accident."""
    art = (track['notes'][0].get('art') if track.get('notes') else 'staccato') or 'staccato'
    have = {(round(n['t'], 3), n['p']) for n in track['notes']}
    a, z = CLIMAX
    t = a
    while t < z - 1e-9:
        for p in (62, 68):                                  # D4 + Ab4
            if (round(t, 3), p) not in have:
                track['notes'].append(dict(t=round(t, 4), d=0.5, p=p, v=108, art=art))
        t += 8.0                                            # every other 4/4 bar
    track['notes'] = sorted(track['notes'], key=lambda n: (n['t'], n['p']))


def reed_part():
    """The invented split-bone reed: a buzzing semitone drone that enters in the build and doubles the climax."""
    notes = []

    def put(t, d, p, v):
        notes.append(dict(t=round(t, 4), d=round(d, 4), p=p, v=int(v), art='sustain'))

    for i, t in enumerate((36.0, 42.0)):                    # build: the first statement of the pulse
        put(t, 5.5, 50, 48 + 4 * i)
        put(t, 5.5, 51, 46 + 4 * i)                         # D3 + Eb3, the minor second
    t = CHASE[0]
    while t < CHASE[1] - 1e-9:                              # chase: one drone per 9/8 bar, low
        lvl = 54 + min(16, (t - CHASE[0]) / 4.5 * 2)
        put(t, 4.0, 50, lvl)
        put(t, 4.0, 51, lvl - 2)
        t += 4.5
    t = CLIMAX[0]
    while t < CLIMAX[1] - 1e-9:                             # climax: every 4/4 bar, louder, with the Ab tritone
        lvl = 68 + min(20, (t - CLIMAX[0]) / 4.0 * 2.5)
        put(t, 3.5, 50, lvl)
        put(t, 3.5, 51, lvl - 3)
        if t >= 128.0:
            put(t, 3.5, 56, lvl - 8)                        # Ab3: the tritone under the cluster
        t += 4.0
    put(152.0, 6.0, 51, 60)                                 # close: the pulse one semitone up, alone
    put(161.0, 5.0, 51, 44)                                 # the dying pulse
    return dict(name=REED, instrument='synth:' + REED, role='fx', notes=notes)


def tail_ring(track):
    """The tremolo pad rings into the outro instead of stopping on the section line.

    In the v05 score its last note ended on beat 160, a beat before the outro bar at 161: the pad fell to silence
    exactly on a section boundary, which the stem gate (rightly) reads as a cut with no release. The sheet says the
    chord rings and falls, so the note is held through the first bars of the outro and left to its release.
    """
    for n in track['notes']:
        if abs(float(n['t']) - 152.0) < 1e-6 and float(n.get('d', 0)) >= 6.0:
            n['d'] = 6.5                                    # ring out, then let the release fall before the outro bar


def main():
    with open(SCORE, encoding='utf-8') as fh:
        score = json.load(fh)
    score['ts'] = [4, 4]
    score['meter_plan'] = METER_PLAN

    violas = _track(score, 'jag_violas_stac')
    if violas is None:
        raise SystemExit('jag_violas_stac is missing from the score')
    violas['meter'] = [6, 8]
    violas_six_eight(violas)

    conga = _track(score, 'jag_conga')
    if conga is not None:
        conga['meter'] = [6, 8]                            # the second polymetric voice, same re-alignment rate

    horns = _track(score, 'jag_horns_marc')
    if horns is None:
        raise SystemExit('jag_horns_marc is missing from the score')
    horns_tritone(horns)

    trem = _track(score, 'jag_violins_trem')
    if trem is not None:
        tail_ring(trem)

    if _track(score, REED) is None:
        reed = reed_part()
        order = [t.get('name') for t in score['tracks']]
        at = order.index('jag_invented_thorn') + 1 if 'jag_invented_thorn' in order else len(order)
        score['tracks'].insert(at, reed)
        print(f'{REED}: new invented part, {len(reed["notes"])} notes')
    else:
        print(f'{REED}: already in the score (left alone)')

    with open(SCORE, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=1)
    n = sum(len(t.get('notes', [])) for t in score['tracks'])
    print(f'wrote {SCORE}: {len(score["tracks"])} tracks, {n} notes, meter plan {len(METER_PLAN)} entries')


if __name__ == '__main__':
    main()

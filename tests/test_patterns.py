# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pattern clips, step clips and the chord lane (scripts/patterns.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import patterns as P  # noqa: E402
import theory  # noqa: E402

SCORE = dict(key='D', mode='minor', ts=[4, 4], chords=[dict(t=0, chord='i'), dict(t=4, chord='VI'),
                                                        dict(t=8, chord='III'), dict(t=12, chord='VII')],
             tracks=[dict(name='keys', notes=[]), dict(name='bass', notes=[])])


def arp(**k):
    return dict(dict(id='a', mode='arp', place=[dict(at=0, length=16)]), **k)


def test_named_and_roman_chords():
    k = theory.Key('D', 'minor')
    assert P.chord_info('Bbmaj7', k)['pcs'] == {10, 2, 5, 9}
    assert P.chord_info('Bm7', k)['pcs'] == {11, 2, 6, 9}
    assert P.chord_info('C/E', k)['bass_pc'] == 4
    assert P.chord_info('VI', k)['root_pc'] == 10
    assert P.in_key('VI', k) and not P.in_key('Bm', k)
    assert P.diatonic(k) == ['i', 'iidim', 'III', 'iv', 'v', 'VI', 'VII']
    assert P.diatonic(theory.Key('C', 'major'), True)[:5] == ['Imaj7', 'ii7', 'iii7', 'IVmaj7', 'V7']


def test_arp_follows_the_lane():
    notes = P.generate(arp(rate=1.0), SCORE)
    assert len(notes) == 16 and all(n['kw'] == {'pattern': 'a'} for n in notes)
    k = theory.Key('D', 'minor')
    for n in notes:
        ch = P.chord_at(P.lane(SCORE), n['t'], k)
        assert n['p'] % 12 in ch['pcs']


def test_every_mode_and_style_makes_notes_in_range():
    for mode, styles in P.STYLES.items():
        for st in styles:
            pat = dict(id=mode, mode=mode, style=st, place=[dict(at=4, length=8)])
            if mode == 'steps':
                pat['rows'] = [dict(p=36, cells=[1, 0, 0.5, 0])]
            notes = P.generate(pat, SCORE)
            assert notes, (mode, st)
            assert all(4 <= n['t'] < 12 and 0 < n['v'] <= 1 and 0 <= n['p'] <= 127 for n in notes), (mode, st)


def test_same_seed_same_notes():
    a = P.generate(dict(id='m', mode='melody', seed=7, place=[dict(at=0, length=16)]), SCORE)
    b = P.generate(dict(id='m', mode='melody', seed=7, place=[dict(at=0, length=16)]), SCORE)
    c = P.generate(dict(id='m', mode='melody', seed=8, place=[dict(at=0, length=16)]), SCORE)
    assert a == b and a != c


def test_steps_repeat_their_cells():
    pat = dict(id='s', mode='steps', rate=0.25, velocity=1.0, rows=[dict(p=36, cells=[1, 0, 0, 0]),
                                                                  dict(p=42, cells=[0, 0.5])], place=[dict(at=0, length=4)])
    notes = P.generate(pat, SCORE)
    kicks = [n['t'] for n in notes if n['p'] == 36]
    hats = [n for n in notes if n['p'] == 42]
    assert kicks == [0, 1, 2, 3] and len(hats) == 8 and all(abs(h['v'] - 0.5) < 1e-6 for h in hats)


def test_regenerate_keeps_hand_edits():
    old = arp(rate=1.0)
    made = P.generate(old, SCORE)
    hand = [dict(n) for n in made]
    hand[2]['v'] = 0.2                       # a softer third note
    del hand[5]                              # a removed note
    hand.append(dict(t=0.5, d=0.25, p=81, v=0.7, kw={'pattern': 'a'}))   # an added note
    new = dict(old, style='down')
    notes, kept = P.regenerate(old, new, hand, SCORE)
    assert len(kept['overrides']) == 3
    by = {(n['t'], n['p']): n for n in notes}
    assert (0.5, 81) in by
    again = P.generate(new, SCORE)
    k2 = (made[2]['t'], made[2]['p'])
    if k2 in {(n['t'], n['p']) for n in again}:
        assert by[k2]['v'] == 0.2
    assert (made[5]['t'], made[5]['p']) not in by


def test_problems():
    assert P.problems(SCORE) == []
    bad = dict(SCORE, chords=[dict(t=-1, chord='i'), dict(t=0, chord='Qx')],
               patterns={'keys': [dict(id='x', mode='arp', place=[]), dict(id='y', mode='nope', place=[dict(at=0, length=4)])],
                         'ghost': [arp()]})
    msgs = ' | '.join(P.problems(bad))
    for frag in ('chords[0]', 'chords[1]', 'place is a list', 'mode "nope"', 'patterns.ghost'):
        assert frag in msgs, frag
    dup = dict(SCORE, patterns={'keys': [arp(), arp()]})
    assert any('twice' in m for m in P.problems(dup))


def test_guess_reads_the_harmony():
    sc = dict(key='C', mode='major', ts=[4, 4], tracks=[
        dict(name='pad', role='pad', notes=[dict(t=0, d=4, p=p, v=0.5) for p in (60, 64, 67)] +
             [dict(t=4, d=4, p=p, v=0.5) for p in (57, 60, 64)] + [dict(t=8, d=4, p=p, v=0.5) for p in (55, 59, 62)]),
        dict(name='bass', role='bass', notes=[dict(t=0, d=4, p=36, v=0.5), dict(t=4, d=4, p=45, v=0.5),
                                              dict(t=8, d=4, p=43, v=0.5)])])
    assert [c['chord'] for c in P.guess(sc)] == ['I', 'vi', 'V']
    assert P.guess(dict(key='C', tracks=[])) == []

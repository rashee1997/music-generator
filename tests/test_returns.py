"""A returning phrase is developed, not copied; the motif measure sees contour inversions and displacements."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import compose, form, motivic


def _phrase(sc, i):
    t = form.figure_track(sc)
    return [(round(n['t'] - i * 16, 2), n['p']) for n in t['notes'] if i * 16 <= n['t'] < i * 16 + 16]


def test_returning_phrase_is_not_a_copy():
    checked = 0
    for mood in ('melancholy', 'joyful', 'tense'):
        for seed in range(1, 9):
            sc = compose.compose({'emotion': mood, 'seed': seed, 'bars': 16})
            f = sc['meta'].get('form')
            if f not in ('AABA', 'AB', 'ABAB'):
                continue
            a, b = _phrase(sc, 0), _phrase(sc, 1 if f == 'AABA' else 2)
            if a and b:
                checked += 1
                assert a != b, (mood, seed, f)
    assert checked >= 10


def _bar(ps, ts, d):
    return [dict(t=t, p=p, d=d) for t, p in zip(ts, ps)]


def test_measure_sees_contour_inversion_and_displacement():
    motif = _bar([60, 64, 62], [0, 1, 2], 1.0)
    inv = _bar([60, 55, 58], [4, 5, 6], 1.0)            # contour mirrored, intervals shifted by chord snapping
    disp = _bar([60, 64, 62], [8.5, 9.5, 10.5], 1.0)    # same pitches, moved inside the bar
    e = motivic.economy(motif + inv + disp, bar_beats=4.0, motif_bars=1.0)
    kinds = {r['bar']: r['kind'] for r in e['returns']}
    assert kinds.get(2) == 'inversion' and kinds.get(3) == 'displace', e

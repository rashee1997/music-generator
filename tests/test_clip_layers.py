# SPDX-License-Identifier: AGPL-3.0-or-later
"""Clip layers on recorded clips (scripts/clip_layers.py) and frozen parts (scripts/freeze.py)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import clip_layers as L  # noqa: E402
import freeze  # noqa: E402

SR = 1000
RAMP = np.repeat(np.linspace(0.0, 0.5, 4000, dtype=np.float32)[:, None], 2, axis=1)


def test_problems_and_clean():
    assert L.problems(None) == []
    assert L.problems([dict(type='reverse'), dict(type='gain', points=[[0, -6], [1, 0]])]) == []
    assert L.problems([dict(type='warp')])
    assert L.problems([dict(type='gain', points=[[0.5, 0], [0.2, 0]])])          # out of order
    assert L.problems([dict(type='gain', points=[[0, 40]])])                      # too loud
    assert L.problems([dict(type='varispeed', semitones=3), dict(type='varispeed', semitones=1)])
    assert L.problems([dict(type='normalise', peak_db=3)])
    assert not L.problems([dict(type='invert')] * 17)                               # more than 16 is allowed (render_budget.py)
    assert L.clean([dict(type='normalise'), dict(type='reverse', junk=1)]) == [dict(type='normalise', peak_db=-1.0),
                                                                                  dict(type='reverse')]


def test_reverse_gain_normalise_invert():
    y = L.render(RAMP, 1000, 500, [dict(type='reverse')])
    assert y.shape == (500, 2) and y[0, 0] > y[-1, 0]
    assert np.allclose(y[::-1], RAMP[1000:1500])
    g = L.render(RAMP, 0, 1000, [dict(type='gain', points=[[0, 0], [1, -60]])])
    assert np.isclose(g[0, 0], RAMP[0, 0]) and g[-1, 0] < RAMP[999, 0] * 0.002
    n = L.render(RAMP, 0, 1000, [dict(type='normalise', peak_db=-6)])
    assert np.isclose(np.max(np.abs(n)), 10 ** (-6 / 20), atol=1e-4)
    i = L.render(RAMP, 0, 100, [dict(type='invert')])
    assert np.allclose(i, -RAMP[:100])


def test_varispeed_reads_more_of_the_file():
    up = L.render(RAMP, 0, 1000, [dict(type='varispeed', semitones=12)])        # twice the speed: 2000 file frames
    assert np.isclose(up[-1, 0], RAMP[1998, 0], atol=1e-3)
    assert L.rate([dict(type='varispeed', semitones=-12)]) == 0.5
    end = L.render(RAMP, 3900, 300, [])                                          # past the end of the file: silence
    assert end.shape == (300, 2) and not end[150:].any()


def test_cache_hits_and_order_matters():
    L._CACHE.clear()
    a = L.render(RAMP, 0, 400, [dict(type='reverse'), dict(type='gain', points=[[0, -20], [1, 0]])], key=('f', 1))
    b = L.render(RAMP, 0, 400, [dict(type='reverse'), dict(type='gain', points=[[0, -20], [1, 0]])], key=('f', 1))
    assert a is b and len(L._CACHE) == 1
    c = L.render(RAMP, 0, 400, [dict(type='gain', points=[[0, -20], [1, 0]]), dict(type='reverse')], key=('f', 1))
    assert not np.allclose(a, c)


def test_split_keeps_the_sound_in_place():
    sec = lambda b: b * 0.5                                                      # 120 bpm
    note = dict(t=2.0, d=4.0, p=60, v=0.8, kw=dict(offset_s=1.0, fade_in=1.0, fade_out=0.5, fade_shape='s',
                                                  layers=[dict(type='gain', points=[[0, -12], [1, 0]])]))
    left, right = L.split(note, 3.0, sec)
    assert (left['t'], left['d'], right['t'], right['d']) == (2.0, 1.0, 3.0, 3.0)
    assert left['kw']['offset_s'] == 1.0 and right['kw']['offset_s'] == 1.5
    assert left['kw']['fade_in'] == 0.5 and 'fade_out' not in left['kw']          # clamped to half the new length
    assert right['kw']['fade_out'] == 0.5 and 'fade_in' not in right['kw']
    assert left['kw']['layers'][0]['points'] == [[0.0, -12.0], [1.0, -9.0]]
    assert right['kw']['layers'][0]['points'] == [[0.0, -9.0], [1.0, 0.0]]
    assert L.split(note, 2.0, sec) is None and L.split(note, 7.0, sec) is None
    # reversed and at double speed: the left half plays the end of the stretch it read
    rv = dict(t=0.0, d=4.0, p=60, v=1.0, kw=dict(layers=[dict(type='reverse'), dict(type='varispeed', semitones=12)]))
    a, b = L.split(rv, 1.0, sec)
    assert a['kw']['offset_s'] == 3.0 and 'offset_s' not in b['kw']
    whole = L.render(RAMP, 0, 2000, rv['kw']['layers'])
    parts = np.concatenate([L.render(RAMP, 3000, 500, a['kw']['layers']), L.render(RAMP, 0, 1500, b['kw']['layers'])])
    assert np.allclose(whole, parts, atol=1e-5)


def test_frozen_block(tmp_path):
    score = dict(tracks=[dict(name='pad'), dict(name='bass')], frozen=dict(pad=dict(file='stems/frozen/pad.wav', start_s=0.5)))
    assert freeze.problems(score) == []
    assert freeze.problems(score, str(tmp_path)) == ['frozen.pad: stems/frozen/pad.wav does not exist (freeze the part again)']
    (tmp_path / 'stems' / 'frozen').mkdir(parents=True)
    (tmp_path / 'stems' / 'frozen' / 'pad.wav').write_bytes(b'RIFF')
    assert freeze.problems(score, str(tmp_path)) == []
    assert freeze.problems(dict(score, frozen=dict(lead=dict(file='stems/frozen/lead.wav'))))[0].startswith('frozen: lead')
    assert freeze.problems(dict(score, frozen=dict(pad=dict(file='../x.wav'))))
    assert freeze.problems(dict(score, frozen=dict(pad=dict(file='stems/frozen/pad.wav', start_s=-1))))


def test_preflight_clip_rows():
    import preflight_lint
    good = dict(tracks=[dict(name='vox', notes=[dict(t=0, d=4, kw=dict(layers=[dict(type='reverse')]))])])
    assert [r[0] for r in preflight_lint.clip_rows(good)] == ['PASS']
    bad = dict(tracks=[dict(name='vox', notes=[dict(t=0, d=4, kw=dict(layers=[dict(type='stretch')]))])])
    assert preflight_lint.clip_rows(bad)[0][0] == 'FAIL'
    assert preflight_lint.clip_rows(dict(tracks=[])) == []

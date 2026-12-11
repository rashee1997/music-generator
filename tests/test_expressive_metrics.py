"""The GigaMIDI detectors (scripts/expressive_metrics.py) on parts whose answer is known."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import expressive_metrics as em  # noqa: E402

TPQ = 480


def test_metric_levels_follow_the_grid_order():
    assert em.metric_level(0, TPQ) == 0                 # on the beat
    assert em.metric_level(240, TPQ) == 2               # an 8th
    assert em.metric_level(120, TPQ) == 4               # a 16th
    assert em.metric_level(320, TPQ) == 1               # a half-note triplet (period 2 tpq / 3)
    assert em.metric_level(160, TPQ) == 3               # an 8th triplet: no duple grid holds it
    assert em.metric_level(15, TPQ) == 10               # a 32nd
    assert em.metric_level(7, TPQ) == 12                # on no grid
    assert em.metric_level(7, TPQ, tol=8) == 0          # within half a hop of the beat (audio)


def test_a_sequenced_line_is_not_expressive():
    ticks = [i * 120 for i in range(64)]                # 16ths
    m = em.measure(ticks, [100] * 64, TPQ)
    assert m['nomml'] <= 4 and m['dnodr'] < 1.0 and m['dnvr'] < 1.0
    assert not any(m['expressive'].values())


def test_a_played_line_is_expressive():
    rng = np.random.default_rng(3)
    ticks = [i * 120 + int(rng.normal(0, 12)) + 1000 for i in range(128)]
    vel = [int(rng.integers(20, 127)) for _ in range(128)]          # a wide dynamic range: well over 52 levels
    m = em.measure(ticks, vel, TPQ)
    assert m['nomml'] == 12 and m['expressive']['nomml'] and m['expressive']['dnodr'] and m['expressive']['dnvr']


def test_a_midi_file_round_trip(tmp_path):
    import mido
    mf = mido.MidiFile(ticks_per_beat=TPQ)
    tr = mido.MidiTrack(); mf.tracks.append(tr)
    for i in range(16):
        tr.append(mido.Message('note_on', note=60, velocity=90, time=0 if i == 0 else 300))      # quarters
        tr.append(mido.Message('note_off', note=60, velocity=0, time=180))
    path = tmp_path / 'q.mid'; mf.save(path)
    tracks, tpq = em.from_midi(str(path))
    assert tpq == TPQ and len(tracks) == 1 and len(tracks[0][1]) == 16
    assert em.measure(tracks[0][1], tracks[0][2], tpq)['nomml'] == 0
    assert tracks[0][1][:3] == [0, 480, 960]


def test_beats_and_eighths_alternating_take_the_truncated_median():
    assert em.nomml([0, 240, 480, 720], TPQ) == 1       # levels 0, 2, 0, 2: the median 1.0, as the paper's int()


def test_audio_clicks_on_the_beat_read_as_quantised(tmp_path):
    import soundfile as sf
    sr, bpm = 48000, 120
    y = np.zeros(sr * 9, np.float32)
    for b in range(16):                                  # a click every beat, starting 0.3 s in (a lead-in)
        i = int((0.3 + b * 0.5) * sr)
        y[i:i + 2000] += np.exp(-np.arange(2000) / 200.0).astype(np.float32) * 0.8
    path = tmp_path / 'clicks.wav'; sf.write(path, y, sr)
    ticks, res_ms, t0 = em.from_audio(str(path), bpm, TPQ)
    tol = res_ms / 2000.0 / (60.0 / bpm) * TPQ
    m = em.measure(ticks, None, TPQ, tol=tol)
    assert abs(t0 - 0.3) < 0.01 and m['notes'] == 16 and m['nomml'] == 0 and m['dnvr'] is None

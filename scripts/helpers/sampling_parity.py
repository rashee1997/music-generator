# SPDX-License-Identifier: AGPL-3.0-or-later
"""sampling_parity.py - a part rendered from recordings, compared with the same part on its GM program.

    python scripts/helpers/sampling_parity.py <gm stems dir> <recorded stems dir> --score <score> [--parts a,b,c]

Render the piece twice (`pipeline.py --sampling gm`, then `--sampling recorded`), keep both stems folders, and run this. It
reports, per part, the two things a listener hears when a recorded part does not match the design it was written for:

  silent while written   the share of the time the score writes a note as sounding that the part is quiet (notes that do not
                         connect: a short articulation on a long note, a recording that runs out, a note cut at its end)
  onset burst            the energy above 3 kHz at the start of a note that follows another, against the held tone (notes that
                         restart with their recorded bow attack instead of joining)

A FLAG line says a recorded part is further from the GM design than `max_extra_silent_pct` / `max_extra_burst_db`. It is
advisory (it never changes a verdict) and it does not say which one sounds better. Numbers and their provenance:
references/data/presets/sampler/sampler.json `parity`.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))


def _cfg():
    import engine_data
    return engine_data.block('sampler', 'parity')


def _levels(m, sr, win):
    n = int(len(m) // (win * sr))
    w = int(win * sr)
    return 20 * np.log10(np.sqrt((m[:n * w].reshape(n, w) ** 2).mean(axis=1)) + 1e-9)


def silent_share(m, sr, spans):
    """Percent of the windows inside the written `spans` (seconds, stem time) that are quiet against the part's own level."""
    c = _cfg()
    win = float(c['window_s'])
    lv = _levels(np.asarray(m, dtype=np.float64), sr, win)
    inside = np.zeros(len(lv), dtype=bool)
    for a, b in spans:
        inside[max(int(a / win), 0):max(int(b / win), 0)] = True
    if not inside.any():
        return 0.0
    ref = np.percentile(lv[inside], 90)
    return float(100.0 * ((lv < ref - float(c['quiet_below_p90_db'])) & inside).sum() / inside.sum())


def onset_bursts(m, sr, onsets):
    """dB of the energy above the high-pass in each onset's first window against the held tone shortly after."""
    from scipy.signal import butter, sosfilt
    c = _cfg()
    hp = sosfilt(butter(4, float(c['burst_highpass_hz']), 'high', fs=sr, output='sos'), np.asarray(m, dtype=np.float64))

    def rms(a, b):
        seg = hp[int(a * sr):int(b * sr)]
        return float(np.sqrt(np.mean(seg ** 2)) + 1e-12) if len(seg) else 1e-12
    bw, h0, h1 = float(c['burst_window_s']), float(c['held_from_s']), float(c['held_to_s'])
    return [20 * np.log10(rms(t, t + bw) / rms(t + h0, t + h1)) for t in onsets if t + h1 < len(m) / sr]


def part_measures(stem_dir, name, score):
    import gate_clock
    import soundfile as sf
    c = _cfg()
    sec = gate_clock.seconds_fn(score)
    notes = sorted([t for t in score['tracks'] if t['name'] == name][0]['notes'], key=lambda n: n['t'])
    x, sr = sf.read(os.path.join(stem_dir, name + '.wav'), dtype='float64')
    off = json.load(open(os.path.join(stem_dir, 'stems.json')))[name]['start_s']
    spans = [(float(sec(n['t'])) - off, float(sec(n['t'] + n['d'])) - off) for n in notes]
    joined = [spans[i + 1][0] for i in range(len(spans) - 1) if 0 <= spans[i + 1][0] - spans[i][1] <= float(c['max_gap_s'])]
    m = x.mean(axis=1) if x.ndim == 2 else x
    b = onset_bursts(m, sr, joined)
    return dict(silent=silent_share(m, sr, spans), burst=float(np.percentile(b, 90)) if b else 0.0)


def flags(name, gm, rec):
    c = _cfg()
    out = []
    if rec['silent'] - gm['silent'] > float(c['max_extra_silent_pct']):
        out.append(f"FLAG {name}: silent while written {rec['silent']:.1f} % recorded against {gm['silent']:.1f} % GM "
                   f"(more than {float(c['max_extra_silent_pct']):g} points over): its notes do not connect")
    if rec['burst'] - gm['burst'] > float(c['max_extra_burst_db']):
        out.append(f"FLAG {name}: onset burst {rec['burst']:+.1f} dB recorded against {gm['burst']:+.1f} dB GM "
                   f"(more than {float(c['max_extra_burst_db']):g} dB over): each note starts harder than the GM design: its recorded attack")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('gm_stems')
    ap.add_argument('recorded_stems')
    ap.add_argument('--score', required=True)
    ap.add_argument('--parts', default=None, help='comma separated; default every track both folders hold')
    a = ap.parse_args(argv)
    import presets
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    proj = os.path.dirname(os.path.dirname(os.path.abspath(a.score)))
    if os.path.isdir(os.path.join(proj, 'presets')):
        presets.add_project(proj)
    names = a.parts.split(',') if a.parts else [t['name'] for t in score['tracks']
                                                if all(os.path.exists(os.path.join(d, t['name'] + '.wav')) for d in (a.gm_stems, a.recorded_stems))]
    print(f'{"part":16s} {"silent% GM":>11s} {"silent% rec":>12s} {"burst GM":>10s} {"burst rec":>10s}')
    allflags = []
    for n in names:
        try:
            g, r = part_measures(a.gm_stems, n, score), part_measures(a.recorded_stems, n, score)
        except (KeyError, IndexError, ValueError):
            continue
        print(f'{n:16s} {g["silent"]:10.1f}% {r["silent"]:11.1f}% {g["burst"]:+9.1f} {r["burst"]:+9.1f}')
        allflags += flags(n, g, r)
    print('\n'.join(allflags) if allflags else 'no flags: the recorded parts connect as the GM design does')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

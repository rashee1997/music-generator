# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""bench_room_engine.py - timings and A/B renders for the physical room engine.

    python scripts/helpers/bench_room_engine.py --out /tmp/room_ab          # timings + renders + EDC plot

Timings: the ray tracer (Rust vs numpy), the image sources (Rust vs Python) and a full stereo room IR (legacy
shoebox vs physical engine). Renders: one dry test phrase (claps and plucked notes, synthesised here, seeded)
through the stereo bus IR of the shipped shoebox spaces (legacy engine, A) and the physical spaces (P), plus an
EDC plot of every IR.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

SR = 44100
LEGACY = ('chamber', 'hall', 'cathedral')
PHYSICAL = ('treated_live_room', 'stone_dome', 'barrel_vault_tunnel', 'nave_and_chapel', 'bigger_inside',
            'liquid_glass_hall', 'portal_chamber', 'singing_cavern')


def dry_phrase(sr=SR, seed=5):
    """Two claps, a rest, a plucked arpeggio, a rest: transients to hear the early field, gaps to hear the tail."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int(6.0 * sr))
    for t0 in (0.1, 0.55):
        n = int(0.03 * sr)
        burst = rng.standard_normal(n) * np.exp(-np.arange(n) / (0.006 * sr))
        out[int(t0 * sr):int(t0 * sr) + n] += 0.7 * burst
    for i, f in enumerate((220.0, 277.18, 329.63, 440.0, 329.63)):
        t0 = 1.4 + 0.32 * i
        p = int(sr / f)
        buf = rng.uniform(-1, 1, p)
        n = int(0.9 * sr)
        y = np.zeros(n)
        for k in range(n):                       # Karplus-Strong
            y[k] = buf[k % p]
            buf[k % p] = 0.996 * 0.5 * (buf[k % p] + buf[(k + 1) % p])
        s = int(t0 * sr)
        out[s:s + n] += 0.35 * y[:len(out) - s]
    return out.astype(np.float32)


def edc_db(ir):
    e = np.cumsum((ir.astype(np.float64) ** 2).sum(axis=1)[::-1])[::-1]
    return 10 * np.log10(np.maximum(e / e[0], 1e-12))


def t30(ir, sr=SR, band=None):
    if band:
        from scipy import signal
        sos = signal.butter(3, [band / 2 ** 0.5, band * 2 ** 0.5], 'band', fs=sr, output='sos')
        ir = signal.sosfilt(sos, ir, axis=0)
    e = edc_db(ir)
    t = np.arange(len(e)) / sr
    sel = (e <= -5) & (e >= -35)
    return float(-60.0 / np.polyfit(t[sel], e[sel], 1)[0]) if sel.sum() > 10 else float('nan')


def timings():
    from room_engine import tracer, ism
    import presets
    rows = []
    g = presets.find_space('stone_dome')['reflections']['geometry']
    tracer._CACHE.clear()
    t0 = time.perf_counter(); tracer.trace(g, rays=20000); tr = time.perf_counter() - t0
    tracer._CACHE.clear()
    t0 = time.perf_counter(); tracer.trace(g, rays=20000, force_python=True); tp = time.perf_counter() - t0
    rows.append(('ray tracer, dome, 20k rays', tp, tr))
    have = tracer.HAVE_RUST
    t0 = time.perf_counter(); ism.taps(g, 20, 0, 3); ir_ = time.perf_counter() - t0
    tracer.HAVE_RUST = False
    t0 = time.perf_counter(); ism.taps(g, 20, 0, 3); ip = time.perf_counter() - t0
    tracer.HAVE_RUST = have
    rows.append(('image sources, dome, order 3', ip, ir_))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    import soundfile as sf
    import presets
    from mix_engine import dsp_utils
    from scipy import signal
    report = dict(timings=[], spaces=[])
    for name, py_s, rs_s in timings():
        report['timings'].append(dict(what=name, python_s=round(py_s, 3), rust_s=round(rs_s, 3),
                                      speedup=round(py_s / max(rs_s, 1e-9), 1)))
        print(f'{name:34s} python {py_s:7.3f} s   rust {rs_s:7.3f} s   x{py_s / max(rs_s, 1e-9):.1f}')
    dry = dry_phrase()
    sf.write(os.path.join(a.out, '00_dry.wav'), dry, SR)
    curves = {}

    def render(tag, space):
        t0 = time.perf_counter()
        dsp_utils._IR_CACHE.clear()
        ir = dsp_utils.make_ir(space, SR)
        dt = time.perf_counter() - t0
        wet = signal.oaconvolve(np.stack([dry, dry], 1), ir, mode='full', axes=0)
        n = min(len(wet), len(dry) + int(8 * SR))
        d2 = np.zeros((n, 2), np.float32)
        d2[:len(dry)] = dry[:, None]
        mix = d2 * 0.8 + 0.35 * wet[:n] / (np.abs(wet).max() + 1e-9)
        mix = mix / (np.abs(mix).max() + 1e-9) * 0.89
        sf.write(os.path.join(a.out, f'{tag}.wav'), mix.astype(np.float32), SR)
        curves[tag] = edc_db(ir)
        bands = {f: t30(ir, band=f) for f in (125, 500, 1000, 4000)}
        row = dict(render=tag, ir_build_s=round(dt, 3), ir_len_s=round(len(ir) / SR, 2),
                   t30_s={str(k): round(v, 2) for k, v in bands.items()},
                   declared_rt60_s=(space.get('room') or {}).get('rt60'))
        report['spaces'].append(row)
        print(f'{tag:28s} IR {dt:5.2f} s  len {len(ir) / SR:5.2f} s  T30 125/500/1k/4k '
              + ' '.join(f'{v:5.2f}' for v in bands.values()) + f'   declared {row["declared_rt60_s"]}')

    for name in LEGACY:
        # the shipped shoebox spaces stay on the legacy engine: their materials and absorbers were tuned so Eyring
        # gives the declared decay, and the tracer (which does not assume a diffuse field) hears them much longer
        render(f'A_{name}_legacy', presets.find_space(name))
    for name in PHYSICAL:
        render(f'P_{name}', presets.find_space(name))
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(10, 6))
        for tag, e in curves.items():
            t = np.arange(len(e)) / SR
            ax.plot(t, e, label=tag, lw=1.2, ls='--' if tag.startswith('A_') else '-')
        ax.set_ylim(-70, 2)
        ax.set_xlim(0, 12)
        ax.set_xlabel('time (s)')
        ax.set_ylabel('energy decay (dB)')
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, ncol=2)
        fig.tight_layout()
        fig.savefig(os.path.join(a.out, 'edc.png'), dpi=110)
    except Exception as exc:                       # pragma: no cover
        print('no plot:', exc)
    json.dump(report, open(os.path.join(a.out, 'report.json'), 'w'), indent=2)


if __name__ == '__main__':
    main()

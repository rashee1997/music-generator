# SPDX-License-Identifier: AGPL-3.0-or-later
"""ir_convert.py - turn an open-array room impulse response into the stereo IR a space preset plays.

An open array of omni capsules (the Detmold SRIR "OpenArray": front, back, right, left, top, bottom, 10 cm apart) is not
a stereo pair: two omnis 10 cm apart are almost the same signal below 1 kHz, so using them directly gives a narrow,
mono-like tail. This decodes the array to first order instead:

    W = mean of every capsule                         (an omni at the centre)
    Y = (left - right) x c / d, integrated            (a figure-of-eight pointing left: the pressure gradient)
    L = (W + width x Y) / 2,  R = (W - width x Y) / 2 (two virtual cardioids pointing left and right)

The gradient is exact while the spacing is small against the wavelength (d = 10 cm: about 1.7 kHz). Above that the
estimate of Y loses level (spatial aliasing): the decoded pair narrows towards the top, which in a diffuse tail reads as a
slightly narrower air band, not as a wrong image. Starting value: width 1.0 (true cardioids).

    python scripts/helpers/ir_convert.py in.wav out.wav --order front,back,right,left,top,bottom --spacing 0.1
"""
import argparse

import numpy as np

C = 343.0


def array_to_stereo(x, sr, spacing_m=0.1, order=('front', 'back', 'right', 'left', 'top', 'bottom'), width=1.0, hp_hz=30.0):
    """(N, 2) float64 virtual cardioid pair from an (N, k) open-array recording."""
    x = np.asarray(x, dtype=np.float64)
    idx = {name: i for i, name in enumerate(order)}
    if 'left' not in idx or 'right' not in idx:
        raise ValueError('the array needs a "left" and a "right" capsule to form the lateral gradient')
    w = x.mean(axis=1)
    diff = x[:, idx['left']] - x[:, idx['right']]
    from scipy.signal import butter, lfilter, sosfilt
    # integrate the difference (a pressure gradient rises 6 dB/octave): leaky integrator, then a high-pass so the
    # integral of a measurement's DC never wanders
    y = lfilter([C / (spacing_m * sr)], [1.0, -0.9995], diff)
    y = sosfilt(butter(2, hp_hz, 'high', fs=sr, output='sos'), y)
    w = sosfilt(butter(2, hp_hz, 'high', fs=sr, output='sos'), w)
    return np.stack([0.5 * (w + width * y), 0.5 * (w - width * y)], axis=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--order', default='front,back,right,left,top,bottom')
    ap.add_argument('--spacing', type=float, default=0.1)
    ap.add_argument('--width', type=float, default=1.0)
    a = ap.parse_args(argv)
    import soundfile as sf
    x, sr = sf.read(a.src, dtype='float64', always_2d=True)
    st = array_to_stereo(x, sr, a.spacing, tuple(a.order.split(',')), a.width)
    st /= np.abs(st).max() / 0.5
    sf.write(a.dst, st.astype(np.float32), sr, subtype='FLOAT')
    print(f'{a.dst}: {len(st) / sr:.2f} s stereo at {sr} Hz from {x.shape[1]} capsules')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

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

"""outdoor.py - sound outdoors: the ground, the bending air, turbulence and distant reflectors.

    y = outdoor.apply(x, sr, cfg)          # cfg below; x mono or [n, ch]

Physics (all classic outdoor-propagation results, Attenborough, Li & Horoshenkov, "Predicting Outdoor Sound", 2007):

    ground       Delany-Bazley normalised impedance of a ground of effective flow resistivity sigma (kPa s/m2):
                 Zn = 1 + 9.08 (f/sigma)^-0.75 + 11.9 j (f/sigma)^-0.73   (e^{-jwt})
                 plane-wave reflection Rp = (sin psi - 1/Zn)/(sin psi + 1/Zn) at grazing angle psi, and the
                 spherical-wave coefficient Q = Rp + (1 - Rp) F(w), F(w) = 1 + j sqrt(pi) w W(w), where W is the
                 Faddeeva function and w^2 = j k r2 / 2 (sin psi + 1/Zn)^2. This is what makes the "ground dip" of
                 grass at 300-600 Hz and the near-mirror of asphalt or water
    refraction   a linear sound-speed gradient g = 0.6 dT/dz + du/dz cos(wind angle) (1/s). Upward (g < 0, a warm
                 afternoon or upwind) bends sound away from the ground: past the shadow boundary
                 x_s = sqrt(2 c0/|g|) (sqrt(h_s) + sqrt(h_r)) the level falls with frequency into a shadow,
                 limited by turbulence scattering (ESTIMATE shape, bounded at the measured 20-30 dB). Downward
                 (g > 0, a night inversion or downwind) brings extra ground-grazing paths: the far field gains up to
                 ~6 dB and the ground dip fills in (ESTIMATE)
    turbulence   `turbulence` 0..1: the ground interference loses coherence with frequency and distance, and the
                 level fluctuates slowly (log-normal, 0.2-3 Hz) as eddies cross the path
    air          ISO 9613-1 (airabs) over the direct and every reflected path
    reflectors   [{distance_m, azimuth_deg, material, area_m2}]: a cliff, a building face, a tree line far away: a
                 discrete echo through its material's absorption, spread over its distance (and
                 Fraunhofer-limited when the face is small compared to the Fresnel zone)

cfg keys: distance_m (40), source_h_m (1.5), receiver_h_m (1.6), ground (material name or {flow_resistivity}),
temp_c, rh, temp_gradient_k_per_m (0), wind_m_s (0) at 10 m, wind_angle_deg (0 = from source to receiver),
turbulence (0.2), reflectors ([]), seed. Distance attenuation of the direct path relative to `ref_m` (1) is applied.
"""
import numpy as np
from scipy import signal, special

C0 = 343.2
N_FFT = 4096


def _sigma_kpa(ground):
    from . import materials as mat
    if isinstance(ground, (int, float)):
        return float(ground)
    m = mat.resolve(ground or 'grass_ground')
    if m.get('kind') == 'porous':
        return float(m.get('flow_resistivity', 200000.0)) / 1000.0
    if m.get('kind') in ('rigid', 'table'):
        return 2.0e4                                            # asphalt, water, stone: acoustically hard
    return 200.0


def ground_q(f, sigma_kpa, r2, psi):
    """Spherical-wave reflection coefficient of the ground (complex, per frequency)."""
    f = np.maximum(np.asarray(f, float), 1.0)
    x = f / max(sigma_kpa, 1e-3)
    zn = 1.0 + 9.08 * x ** -0.75 + 11.9j * x ** -0.73
    beta = 1.0 / zn
    s = np.sin(psi)
    rp = (s - beta) / (s + beta)
    k = 2.0 * np.pi * f / C0
    w = np.sqrt(0.5j * k * r2) * (s + beta)
    fw = 1.0 + 1j * np.sqrt(np.pi) * w * special.wofz(w)
    return rp + (1.0 - rp) * fw


def gradient(cfg):
    """The effective linear sound-speed gradient (1/s): temperature plus the wind component along the path."""
    dtdz = float(cfg.get('temp_gradient_k_per_m', 0.0) or 0.0)
    u10 = float(cfg.get('wind_m_s', 0.0) or 0.0)
    ang = np.radians(float(cfg.get('wind_angle_deg', 0.0) or 0.0))
    # a log wind profile u(z) = u10 ln(z/z0)/ln(10/z0), z0 = 0.05 m, linearised between ground and 10 m
    dudz = u10 / 10.0
    return 0.6 * dtdz + dudz * np.cos(ang)


def response(cfg, f):
    """(H_direct-relative excess response [F] complex, extra delay of the ground path s, shadow dB [F])."""
    r = max(0.5, float(cfg.get('distance_m', 40.0)))
    hs = max(0.01, float(cfg.get('source_h_m', 1.5)))
    hr = max(0.01, float(cfg.get('receiver_h_m', 1.6)))
    r1 = np.hypot(r, hs - hr)
    r2 = np.hypot(r, hs + hr)
    psi = np.arctan2(hs + hr, r)
    sigma = _sigma_kpa(cfg.get('ground', 'grass_ground'))
    q = ground_q(f, sigma, r2, psi)
    k = 2.0 * np.pi * np.maximum(f, 1.0) / C0
    turb = float(np.clip(cfg.get('turbulence', 0.2), 0.0, 1.0))
    # coherence of the two paths falls with frequency and range as eddies decorrelate them (ESTIMATE: a Gaussian
    # phase variance growing with k^2 r, scaled so that turbulence 1 removes the interference above ~2 kHz at 100 m)
    coh = np.exp(-turb * (k / 36.6) ** 2 * (r / 100.0))
    g = gradient(cfg)
    shadow = np.zeros(len(f))
    boost = 0.0
    if g < -1e-6:
        R = C0 / abs(g)
        xs = np.sqrt(2.0 * R) * (np.sqrt(hs) + np.sqrt(hr))
        if r > xs:
            depth = (r / xs - 1.0)
            cap = 30.0 - 12.0 * turb                            # turbulence scatters sound into the shadow
            shadow = np.minimum(cap, 8.0 * depth * (np.maximum(f, 50.0) / 500.0) ** (1.0 / 3.0) + 4.0)
    elif g > 1e-6:
        R = C0 / g
        boost = 6.0 * (1.0 - np.exp(-r * r / (8.0 * R * max(hs + hr, 0.5))))    # ESTIMATE: extra grazing paths
        coh = coh * (1.0 - 0.5 * boost / 6.0)
    dt = (r2 - r1) / C0
    # relative to the direct path: 1 + Q coh (r1/r2) e^{-j w dt}; Q is e^{-jwt}, the DSP here is e^{+jwt}: conj
    h = 1.0 + q.conj() * coh * (r1 / r2) * np.exp(-1j * 2.0 * np.pi * f * dt)
    h = h * 10.0 ** ((boost - shadow) / 20.0)                # a receiver in the shadow hears both paths shadowed
    return h, dt, shadow


def fir(cfg, sr=44100, n=N_FFT):
    """The excess-attenuation FIR (ground + refraction + coherence), minimum-phase-free: linear phase, centred."""
    f = np.fft.rfftfreq(n, 1.0 / sr)
    h, dt, _ = response(cfg, f)
    ir = np.fft.irfft(h, n)
    ir = np.roll(ir, n // 2) * signal.windows.tukey(n, 0.1)
    return ir, n // 2


def _fluctuation(n, sr, turb, rng):
    """Slow log-normal level fluctuation: eddies crossing the path (sigma up to 3 dB at turbulence 1)."""
    if turb <= 0 or n == 0:
        return np.ones(n)
    k = max(2, int(n / sr * 8))
    pts = rng.standard_normal(k)
    t = np.linspace(0, n, k)
    curve = np.interp(np.arange(n), t, pts)
    sos = signal.butter(1, 2.0, fs=sr, output='sos')
    curve = signal.sosfiltfilt(sos, curve)
    curve /= np.std(curve) + 1e-12
    return 10.0 ** (3.0 * turb * curve / 20.0)


def apply(x, sr=44100, cfg=None):
    """Propagate `x` (mono or [n, ch]) outdoors as `cfg` describes. Same length out as in."""
    import airabs
    cfg = dict(cfg or {})
    x = np.asarray(x, np.float64)
    mono = x.ndim == 1
    xx = x[:, None] if mono else x
    n = len(xx)
    r = max(0.5, float(cfg.get('distance_m', 40.0)))
    ref = float(cfg.get('ref_m', 1.0))
    h, g = fir(cfg, sr)
    y = signal.oaconvolve(xx, h[:, None], mode='full', axes=0)[g:g + n]
    y = airabs.apply(y, r, temp_c=cfg.get('temp_c'), rh=cfg.get('rh'), sr=sr) * (ref / r)
    rng = np.random.default_rng(int(cfg.get('seed', 3)))
    y *= _fluctuation(n, sr, float(np.clip(cfg.get('turbulence', 0.2), 0, 1)), rng)[:, None]
    for refl in cfg.get('reflectors') or []:
        y += _reflector(xx, sr, cfg, refl)
    return (y[:, 0] if mono else y).astype(np.float32)


def _reflector(x, sr, cfg, refl):
    """A distant face: an echo over (source -> face -> listener) with the face's absorption and size."""
    from . import materials as mat
    import airabs
    d = max(1.0, float(refl.get('distance_m', 200.0)))
    r = max(0.5, float(cfg.get('distance_m', 40.0)))
    path = 2.0 * d                                              # a listener near the source, the face far away
    n = len(x)
    lag = int((path - r) / C0 * sr)
    if lag >= n or lag < 0:
        return np.zeros_like(x)
    bands = mat.OCTAVES_HZ
    a = mat.alpha_bands(refl.get('material', 'rough_stone'), bands)
    s = mat.scattering(refl.get('material', 'rough_stone'), bands)
    amp = np.sqrt(np.clip((1 - a) * (1 - s), 0, 1))
    # a face smaller than its first Fresnel zone (sqrt(lambda d / 2)) reflects only above the frequency where it is not
    area = float(refl.get('area_m2', 2000.0))
    fz = C0 * d / 2.0 / max(area / np.pi, 1e-3)                # frequency whose Fresnel zone radius^2 = area/pi
    amp *= np.clip(np.asarray(bands) / fz, 0.0, 1.0) ** 0.5
    fr = np.concatenate([[0.0], np.asarray(bands) / (sr / 2.0), [1.0]])
    gn = np.concatenate([[amp[0]], amp, [amp[-1]]])
    fr, idx = np.unique(np.clip(fr, 0, 1), return_index=True)
    taps = signal.firwin2(257, fr, gn[idx])
    y = np.zeros_like(x)
    y[lag:] = signal.oaconvolve(x, taps[:, None], mode='full', axes=0)[128:128 + n - lag]
    y = airabs.apply(y, path, temp_c=cfg.get('temp_c'), rh=cfg.get('rh'), sr=sr)
    return y * (float(cfg.get('ref_m', 1.0)) / path)

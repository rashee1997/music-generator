#!/usr/bin/env python3
"""coupled.py - the physics a linear exciter -> resonator chain cannot express: a sound that changes the system it plays in.

Four primitives, each a sample-by-sample recursion (the Rust kernels of rust_engine/src/coupled.rs when the extension is
built; else compiled by numba when it is installed, plain Python otherwise; MUSICGEN_NO_RUST=1 forces the Python):

  contact_string   a waveguide string that grazes a curved bridge or a loose neck: a unilateral contact whose effective
                   string length shortens while the string is displaced into it (the jawari of the sitar and the tanpura,
                   the sawari of the shamisen, the coin pressed on a berimbau string). Siddiq (2012) models the jawari as
                   exactly this displacement-dependent length; the buzz and the slow "bloom" of the upper partials come
                   from the delay changing within every period. Starting values, not a measurement of one bridge.
  reed_bore        a reed valve coupled to a bore: the pressure difference across the reed sets how far the reed opens,
                   the flow through it drives the bore, and the bore's reflected pressure closes the loop. This is the
                   McIntyre, Schumacher and Woodhouse (1983) self-sustained oscillator in the digital waveguide form of
                   Smith (1986) and Cook and Scavone's Synthesis ToolKit: a reflection table for the reed, one delay line
                   for a cylindrical bore (odd harmonics) or two for a conical one (all harmonics, Scavone 1997). Nothing
                   imposes the pitch: the bore's length does, and the reed only sustains it.
  sweep_modes      a bank of modes whose frequencies follow a curve over the note: the tension of a struck membrane
                   falling back as its amplitude decays (Rossing, The Science of Percussion Instruments, ch. 3), or a hand
                   squeezing a talking drum's lacing.
  sweep_formant    a two-pole resonance whose centre moves over the note: a berimbau gourd opened and closed against the
                   body, the vocal tract under a didgeridoo drone.
  barrier          a memoryless unilateral barrier on a signal: whatever crosses `threshold` (a share of the running
                   level) bounces back with `restitution`. A hurdy-gurdy's trompette bridge (the chien) hammering the
                   soundboard. It adds the buzz partials a contact makes; it is not a model of the bridge's own motion.

Every kernel takes plain arrays and floats and returns one array, so sound_model only has to build the arguments.
"""
import math
import os

import numpy as np

from jit_compat import njit

try:                                                 # the same recursions in Rust (rust_engine/src/coupled.rs)
    if os.environ.get('MUSICGEN_NO_RUST'):
        raise ImportError('Rust disabled by MUSICGEN_NO_RUST')
    import musicgen_dsp_rs as _rs
    if not hasattr(_rs, 'contact_string_f64'):
        _rs = None
except ImportError:
    _rs = None


def backend():
    """'rust' when the compiled kernels run, else 'numba' or 'python' (jit_compat decides)."""
    if _rs is not None:
        return 'rust'
    from jit_compat import HAVE_NUMBA
    return 'numba' if HAVE_NUMBA else 'python'


def _f(a):
    return np.ascontiguousarray(a, dtype=np.float64)


# ------------------------------------------------------------------------------------------------ contact string
@njit(fastmath=True)
def _contact_string_py(x, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, contact, offset, env_s, n_out):
    """The waveguide string of sound_model._waveguide_string_jit with a unilateral bridge contact.

    The loop delay each sample is (sr/f - comp) * (1 - contact * c), c = clip(u/e - offset, 0, 1), where u is the sample
    leaving the delay line (the displacement arriving at the bridge) and e its running peak (released over `env_s`). A
    string pushed into the bridge is a shorter string for as long as it is pushed: the pitch of every half-cycle is a
    little different, which is the buzz, and the share of each period spent in contact falls as the note decays, which is
    why a jawari note opens out instead of only fading. `contact` 0 is the linear string, sample for sample.
    """
    out = np.zeros(n_out)
    nbuf = int(sr / max(f0, 1.0)) + 16
    buf = np.zeros(nbuf)
    wp = 0
    ln2_1200 = 0.5776226504666211e-3
    th_x1 = 0.0
    th_y1 = 0.0
    ds_x1 = 0.0
    ds_y1 = 0.0
    lp_y1 = 0.0
    env = 1e-9
    rel = math.exp(-1.0 / (max(env_s, 1e-4) * sr))
    for n in range(n_out):
        t = n / sr
        cents = droop_cents * math.exp(-t / droop_tau) if droop_cents != 0.0 else 0.0
        f = f0 * math.exp(cents * ln2_1200)
        base = sr / f - comp
        u_prev = buf[(wp - int(base - 0.5)) % nbuf]
        a = abs(u_prev)
        env = a if a > env else env * rel
        c = u_prev / (env + 1e-12) - offset
        if c < 0.0:
            c = 0.0
        elif c > 1.0:
            c = 1.0
        dt = base * (1.0 - contact * c)
        if dt < 1.6:
            dt = 1.6
        if dt > nbuf - 3:
            dt = nbuf - 3
        ni = int(dt - 0.5)
        d = dt - ni
        cc = (1.0 - d) / (1.0 + d)
        u = buf[(wp - ni) % nbuf]
        v = cc * u + th_x1 - cc * th_y1
        th_x1 = u
        th_y1 = v
        w = stiffness * v + ds_x1 - stiffness * ds_y1
        ds_x1 = v
        ds_y1 = w
        lp_y1 = brightness * w + (1.0 - brightness) * lp_y1
        s = (x[n] if n < x.shape[0] else 0.0) + loop_gain * lp_y1
        buf[wp] = s
        wp = (wp + 1) % nbuf
        out[n] = s
    return out


# ------------------------------------------------------------------------------------------------ reed and bore
@njit(fastmath=True)
def _read(buf, wp, delay, nbuf):
    """A delay line read `delay` samples back (linear interpolation, the STK DelayL)."""
    i = int(delay)
    fr = delay - i
    a = buf[(wp - i) % nbuf]
    b = buf[(wp - i - 1) % nbuf]
    return a + fr * (b - a)


@njit(fastmath=True)
def _reed_bore_py(p, f, sr, conical, offset, slope, loss, bright, position, comp):
    """Pressure at the bell of a reed driving a bore, one output sample per mouth-pressure sample `p` (f: Hz per sample).

    Reed: the reflection coefficient r = clip(offset + slope * dp, -1, 1) of the pressure difference dp across it (the STK
    ReedTable: a stiff valve that closes as dp grows, beating shut at r = 1). Bore loss: a one-pole low-pass `bright` and
    a gain `loss` per round trip (wall friction and radiation from the open end both grow with frequency).

    cylindrical (conical = 0): one delay line, half the period long; the open end inverts, so the round trip is half a
    period and only odd harmonics survive (a clarinet).
    conical (conical = 1): Cook and Scavone's Saxofony (Scavone 1997): the reed `position` of the way along a two-line
    loop one period long; the cone's truncation makes the even harmonics speak (an oboe, a shawm, a sax). Its pressure
    difference is taken the other way round to the clarinet's, so the slope is negated here: one `slope` means the same
    reed in both bores (negative: closes as the blowing pressure grows). With the sign the other way the long line rings
    on its own, 1/(1 - position) sharp.
    """
    n = len(p)
    fmin = 1e9
    for i in range(n):
        if f[i] < fmin:
            fmin = f[i]
    nbuf = int(sr / max(fmin, 5.0)) + 8
    b0 = np.zeros(nbuf)
    b1 = np.zeros(nbuf)
    w0 = 0
    w1 = 0
    lp = 0.0
    out = np.zeros(n)
    for i in range(n):
        if conical == 0:
            dl = 0.5 * sr / f[i] - comp
            if dl < 2.0:
                dl = 2.0
            if dl > nbuf - 3:
                dl = nbuf - 3
            back = _read(b0, w0, dl, nbuf)
            lp = bright * back + (1.0 - bright) * lp
            dp = -loss * lp - p[i]
            r = offset + slope * dp
            if r > 1.0:
                r = 1.0
            elif r < -1.0:
                r = -1.0
            s = p[i] + dp * r
            w0 = (w0 + 1) % nbuf
            b0[w0] = s
            out[i] = back
        else:
            ln = sr / f[i] - comp
            if ln < 4.0:
                ln = 4.0
            d0 = (1.0 - position) * ln
            d1 = position * ln
            if d1 < 1.0:
                d1 = 1.0
            if d0 > nbuf - 3:
                d0 = nbuf - 3
            if d1 > nbuf - 3:
                d1 = nbuf - 3
            o0 = _read(b0, w0, d0, nbuf)
            o1 = _read(b1, w1, d1, nbuf)
            lp = bright * o0 + (1.0 - bright) * lp
            temp = -loss * lp
            last = temp - o1
            dp = p[i] - last
            r = offset - slope * dp
            if r > 1.0:
                r = 1.0
            elif r < -1.0:
                r = -1.0
            w1 = (w1 + 1) % nbuf
            b1[w1] = temp
            w0 = (w0 + 1) % nbuf
            b0[w0] = p[i] - dp * r - temp
            out[i] = last
    return out


# ------------------------------------------------------------------------------------------------ time-varying resonances
@njit(fastmath=True)
def _sweep_modes_py(x, f1, ratios, decay, gains, mult, sr):
    """Modes at f1 * ratios[k] * mult[n], each a complex one-pole (Im z_n = r^n sin(n th) for an impulse, the same response as
    the fixed bank's two-pole) whose angle follows `mult` sample by sample, so the pitch moves without a click."""
    n = len(x)
    out = np.zeros(n)
    for k in range(len(ratios)):
        r = math.exp(-decay[k] / sr)
        zr = 0.0
        zi = 0.0
        g = gains[k]
        fk = f1 * ratios[k]
        for i in range(n):
            th = 2.0 * math.pi * fk * mult[i] / sr
            if th > math.pi * 0.98:
                th = math.pi * 0.98
            c = math.cos(th)
            s = math.sin(th)
            nr = r * (c * zr - s * zi) + x[i]
            ni = r * (s * zr + c * zi)
            zr = nr
            zi = ni
            out[i] += g * zi
    return out


@njit(fastmath=True)
def _sweep_formant_py(x, fc, bw, gain, mult, sr):
    """A two-pole resonance (gain 1 - r, the fixed `formant` stage's) whose centre is fc * mult[n]."""
    n = len(x)
    out = np.zeros(n)
    r = math.exp(-math.pi * bw / sr)
    y1 = 0.0
    y2 = 0.0
    for i in range(n):
        f = fc * mult[i]
        if f > sr / 2 - 200.0:
            f = sr / 2 - 200.0
        th = 2.0 * math.pi * f / sr
        y = (1.0 - r) * x[i] + 2.0 * r * math.cos(th) * y1 - r * r * y2
        y2 = y1
        y1 = y
        out[i] = gain * y
    return out


# ------------------------------------------------------------------------------------------------ unilateral barrier
@njit(fastmath=True)
def _barrier_py(x, threshold, restitution, env_s, sr):
    """y = x below the barrier; above it the excess comes back reflected: b - restitution * (x - b), b = threshold x running
    peak. Restitution 0 is a hard stop (a clipped half-wave), 1 a full bounce (the strongest buzz)."""
    n = len(x)
    out = np.zeros(n)
    env = 1e-9
    rel = math.exp(-1.0 / (max(env_s, 1e-4) * sr))
    for i in range(n):
        a = abs(x[i])
        env = a if a > env else env * rel
        b = threshold * env
        v = x[i]
        if v > b:
            v = b - restitution * (v - b)
        out[i] = v
    return out


# ------------------------------------------------------------------------------------------------ the public kernels
def contact_string(x, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, contact, offset, env_s, n_out):
    if _rs is not None:
        return _rs.contact_string_f64(_f(x), float(f0), float(sr), float(comp), float(stiffness), float(brightness),
                                      float(loop_gain), float(droop_cents), float(droop_tau), float(contact),
                                      float(offset), float(env_s), int(n_out))
    return _contact_string_py(x, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, contact,
                              offset, env_s, n_out)


def reed_bore(p, f, sr, conical, offset, slope, loss, bright, position, comp):
    if _rs is not None:
        return _rs.reed_bore_f64(_f(p), _f(f), float(sr), int(conical), float(offset), float(slope), float(loss),
                                 float(bright), float(position), float(comp))
    return _reed_bore_py(p, f, sr, conical, offset, slope, loss, bright, position, comp)


def sweep_modes(x, f1, ratios, decay, gains, mult, sr):
    if _rs is not None:
        return _rs.sweep_modes_f64(_f(x), float(f1), _f(ratios), _f(decay), _f(gains), _f(mult), float(sr))
    return _sweep_modes_py(x, f1, ratios, decay, gains, mult, sr)


def sweep_formant(x, fc, bw, gain, mult, sr):
    if _rs is not None:
        return _rs.sweep_formant_f64(_f(x), float(fc), float(bw), float(gain), _f(mult), float(sr))
    return _sweep_formant_py(x, fc, bw, gain, mult, sr)


def barrier(x, threshold, restitution, env_s, sr):
    if _rs is not None:
        return _rs.barrier_f64(_f(x), float(threshold), float(restitution), float(env_s), float(sr))
    return _barrier_py(x, threshold, restitution, env_s, sr)


for _pub, _ref in ((contact_string, _contact_string_py), (reed_bore, _reed_bore_py), (sweep_modes, _sweep_modes_py),
                   (sweep_formant, _sweep_formant_py), (barrier, _barrier_py)):
    _pub.__doc__ = _ref.__doc__


def curve(points, n, sr, default=1.0):
    """[[seconds, value], ...] sampled at every sample (held past the ends)."""
    if not points:
        return np.full(n, float(default))
    t = np.arange(n) / float(sr)
    pts = sorted((float(a), float(b)) for a, b in points)
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts])


def lfo(hz, cents, n, sr, phase=0.0):
    """A pitch-ratio LFO: 2^(cents/1200 * sin(2 pi hz t + phase))."""
    t = np.arange(n) / float(sr)
    return 2.0 ** (float(cents) / 1200.0 * np.sin(2.0 * math.pi * float(hz) * t + float(phase)))

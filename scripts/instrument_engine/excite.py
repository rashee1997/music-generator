"""excite.py - the exciter of one note, as `sound_model.excitation` takes it.

An exciter is what sets the instrument in motion, and the choice is the physics, not a label:

    impact     a hammer, a beater, a key  (contact time `tau`; a harder hit is shorter and brighter)
    friction   a bow, a finger on glass, a rubber wheel  (surface exponent `beta`, contact speed)
    periodic   a reed, a lip, an air jet, a bowed string's Helmholtz motion, an oscillator
               (`harmonics`, `noise_mix` for the turbulence at a reed, `am_hz` for a buzz bridge)
    noise      the air itself, a rush, a breath that is not pitched
    burst      a short cloud: a mallet's contact noise, a clave's click

Two things the engine adds on top of `sound_model`'s numbers, both declared in the preset and never in code:

    vibrato    a pitch curve compiled from `hz`, `cents`, `delay_s` and `ease_s` (a player starts a vibrato
               after the note has settled, so the depth ramps in)
    velocity   `brightness` (a louder note has more upper partials), `tau_shorten` (a harder contact is
               shorter), `soft_gain_db` (a layer that is louder when played softly - bow hair, breath)
"""
import numpy as np

import families
import sound_model


def _defaults(ex):
    """The exciter with every default `sound_model` needs, filled from its own table (one source of truth)."""
    kind = ex['kind']
    out = {'kind': kind}
    for k, spec in sound_model.EXCITE[kind].items():
        out[k] = spec[0] if isinstance(spec, tuple) else spec
    out.update({k: v for k, v in ex.items() if k != 'kind'})
    return out


def build_exciter(ex, vel_spec, f_note, vel):
    """The exciters spec for one note, plus the pitch multiplier that puts a periodic source on the note.

    Returns `(spec, pitch_scale)`. `f0: "note"` means the source sits exactly on the written pitch;
    a numeric `f0` is a reference frequency, and the engine scales it by note/reference (so a preset can
    declare `f0: 440` and mean "this is its middles").
    """
    v = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    ex = _defaults(ex)
    kind = ex['kind']
    pitch_scale = 1.0
    if kind == 'periodic':
        ref = ex.get('f0', 'note')
        if ref == 'note' or ref is None:
            ex['f0'] = float(f_note)
        else:
            pitch_scale = float(f_note) / float(ref)
        if ex.get('am_hz') == 'note':
            ex['am_hz'] = float(f_note)
        b = float((vel_spec or {}).get('brightness', 0.0))
        if b:
            h = float(ex.get('harmonics', 12))
            ex['harmonics'] = max(1, int(round(h * (1.0 - b * (1.0 - v)))))
            # Counting harmonics is not brightness. A reed or a bow at a soft dynamic loses its *upper* partials far
            # more than its lower ones: the source spectrum's roll-off steepens (Campbell and Greated, The Musician's
            # Guide to Acoustics, ch. 5-6: harmonic amplitude falls faster than 1/n as blowing pressure or bow force
            # drops). So the exponent of the 1/n^rolloff law follows velocity too, and a hard note is measurably
            # brighter rather than just louder. `rolloff` multiplies the 1/n default; 1.0 is the unchanged source.
            ex['rolloff'] = float(ex.get('rolloff', 1.0)) * (1.0 + float(families.dsp('soft_rolloff_span')) * b * (1.0 - v))
    if kind == 'impact':
        # `tau_at_hz`: above this frequency the contact time follows the period (tau ~ 1/f). A finger, a plectrum or a
        # stick is a fixed width, but the string or note area under it gets shorter as the pitch rises, so the release
        # (or the Hertzian contact on a smaller, stiffer note) gets shorter with it. With a fixed tau the pulse's own
        # roll-off (-12 dB/octave above 1/(2 pi tau)) leaves the top notes' fundamentals 30-40 dB under their attack
        # thump, and a fixed body voice then carries the pitch instead of the string. Below `tau_at_hz` nothing changes.
        ref = ex.pop('tau_at_hz', None)
        if ref:
            ex['tau'] = float(ex['tau']) * min(1.0, float(ref) / max(float(f_note), 1e-6))
        s = float((vel_spec or {}).get('tau_shorten', 0.0))
        if s:
            ex['tau'] = float(ex['tau']) * (1.0 - s * v)
    if kind == 'blow':
        # a softer note is a lower mouth (or bag) pressure. The reed answers that by itself: less pressure, a smaller
        # share of each cycle with the reed beating shut, fewer upper partials. So velocity moves the pressure, not a filter.
        ex['pressure'] = float(ex['pressure']) * (1.0 - float(ex.get('vel_pressure', 0.35)) * (1.0 - v))
    if kind == 'friction' and ex.get('slip_hz') == 'note':
        # stick-slip: the contact grabs and releases once per cycle of the thing it rubs, which is what a bow or a
        # wet finger on a rim actually does. White-noise friction fills a high-Q mode only as slowly as the mode
        # decays (tau = t60/6.9); a slip at the note's own rate makes the mode speak in a few cycles.
        ex['slip_hz'] = float(f_note)
    return ex, pitch_scale


JITTER_KEYS = ('rate_jitter', 'depth_jitter', 'am_db')


def _walk(rng, n, step, tau):
    """A unit-variance Ornstein-Uhlenbeck walk sampled every `step` s with time constant `tau` s."""
    a = float(np.exp(-step / max(float(tau), step)))
    z = rng.standard_normal(n)
    w = np.empty(n)
    w[0] = z[0]
    s = float(np.sqrt(1.0 - a * a))
    for i in range(1, n):
        w[i] = a * w[i - 1] + s * z[i]
    return np.clip(w, -2.5, 2.5)


def _tracks(vib, sec, rng):
    """(t, ramp, phase, depth_cents) on a 10 ms grid. Without jitter keys the phase is the old fixed-rate sine (so a
    preset that never asked for wandering renders exactly as before); with them the rate and depth follow two seeded
    random walks (what a player's vibrato does: Prame 1994 measured rate and extent varying within and across notes)."""
    sec = max(float(sec), 1e-3)
    hz = float(vib.get('hz', 5.5))
    cents = float(vib.get('cents', 0.0))
    delay = float(vib.get('delay_s', 0.0))
    ease = max(float(vib.get('ease_s', 0.0)), 1e-3)
    step = 0.01                                     # 100 points a second: smooth for a 1.5 kHz mod rate
    t = np.arange(0.0, sec, step)
    if not len(t):
        t = np.zeros(1)
    ramp = np.clip((t - delay) / ease, 0.0, 1.0)
    rj, dj = float(vib.get('rate_jitter', 0.0)), float(vib.get('depth_jitter', 0.0))
    if (rj or dj) and rng is not None:
        tau = float(vib.get('jitter_s', 0.6))
        rate = hz * (1.0 + rj * _walk(rng, len(t), step, tau))
        depth = np.maximum(cents * (1.0 + dj * _walk(rng, len(t), step, tau)), 0.0)
        live = (t >= delay).astype(float)
        phase = np.cumsum(2.0 * np.pi * rate * step * live)
    else:
        phase = 2.0 * np.pi * hz * np.maximum(t - delay, 0.0)
        depth = np.full(len(t), cents)
    return t, ramp, phase, depth


def vibrato_curve(vib, sec, sr, rng=None):
    """A pitch multiplier over one note as `[[t, mult], ...]`, for `control.pitch`.

    Depth ramps in over `ease_s` after `delay_s`, which is what a player does: the note speaks in tune and
    the vibrato arrives once the pitch has settled. Peak deviation is `cents`. `rate_jitter` / `depth_jitter` (shares of
    the rate and the depth) and `jitter_s` (how fast they wander) need `rng`; without it the vibrato is fixed.
    """
    t, ramp, phase, depth = _tracks(vib, sec, rng)
    mult = 2.0 ** ((depth / 1200.0) * ramp * np.sin(phase))
    return [[float(a), float(b)] for a, b in zip(t, mult)]


def vibrato_gain(vib, sec, sr, rng=None, n=None):
    """The level a vibrato carries with it, as a per-sample gain: `am_db` peak, in phase with the pitch (a bowed or blown
    note gets louder and softer as its partials cross the body's resonances). Give it a generator seeded like the one the
    pitch curve used, and both follow the same phase."""
    am = float(vib.get('am_db', 0.0))
    n = int(n if n is not None else round(float(sec) * sr))
    if not am:
        return np.ones(n)
    t, ramp, phase, _depth = _tracks(vib, sec, rng)
    db = am * ramp * np.sin(phase)
    return 10.0 ** (np.interp(np.arange(n) / float(sr), t, db, right=db[-1]) / 20.0)


def pitch_array(vib, sec, sr, n, rng=None):
    """The same vibrato as a sample-rate pitch multiplier, for a source read once over the whole note."""
    pts = vibrato_curve(vib, sec, sr, rng=rng)
    t = np.arange(n) / float(sr)
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts], right=pts[-1][1])


def velocity_gain_db(vel_spec, vel):
    """The dB a layer adds at this velocity: `soft_gain_db` is 0 dB at full velocity and the full value at 0."""
    soft = float((vel_spec or {}).get('soft_gain_db', 0.0))
    v = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    return soft * (1.0 - v)

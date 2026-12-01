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
    if kind == 'impact':
        s = float((vel_spec or {}).get('tau_shorten', 0.0))
        if s:
            ex['tau'] = float(ex['tau']) * (1.0 - s * v)
    if kind == 'friction' and ex.get('slip_hz') == 'note':
        # stick-slip: the contact grabs and releases once per cycle of the thing it rubs, which is what a bow or a
        # wet finger on a rim actually does. White-noise friction fills a high-Q mode only as slowly as the mode
        # decays (tau = t60/6.9); a slip at the note's own rate makes the mode speak in a few cycles.
        ex['slip_hz'] = float(f_note)
    return ex, pitch_scale


def vibrato_curve(vib, sec, sr):
    """A pitch multiplier over one note as `[[t, mult], ...]`, for `control.pitch`.

    Depth ramps in over `ease_s` after `delay_s`, which is what a player does: the note speaks in tune and
    the vibrato arrives once the pitch has settled. Peak deviation is `cents`.
    """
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
    depth = (cents / 1200.0) * ramp
    mult = 2.0 ** (depth * np.sin(2.0 * np.pi * hz * np.maximum(t - delay, 0.0)))
    return [[float(a), float(b)] for a, b in zip(t, mult)]


def pitch_array(vib, sec, sr, n):
    """The same vibrato as a sample-rate pitch multiplier, for a source read once over the whole note."""
    pts = vibrato_curve(vib, sec, sr)
    t = np.arange(n) / float(sr)
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts], right=pts[-1][1])


def velocity_gain_db(vel_spec, vel):
    """The dB a layer adds at this velocity: `soft_gain_db` is 0 dB at full velocity and the full value at 0."""
    soft = float((vel_spec or {}).get('soft_gain_db', 0.0))
    v = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    return soft * (1.0 - v)

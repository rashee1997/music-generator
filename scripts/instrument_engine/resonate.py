"""resonate.py - the resonator chain of one note.

A real instrument is a chain, not a bank: a violin string's modes feed a body whose resonances colour them; a
clarinet's air column feeds a bell; a marimba bar feeds a tuned tube. `resonators` is therefore a list, and the
signal passes through every stage in order:

    [{"kind": "modal", "law": "string", "n": 16, "t60": 0.35},
     {"kind": "formant", "formants": [[280, 60], [480, 90], [2900, 500]]}]

`f1: "note"` puts a mode bank on the written pitch; a number is a fixed body resonance (a soundboard, a
kettle, a Helmholtz cavity) that does not transpose with the part. A formant stage is always fixed, which is
what makes a vowel, a violin body or a brass bell keep its identity across the register.
"""
import sound_model


def _defaults(rs):
    kind = rs['kind']
    out = {'kind': kind}
    for k, spec in sound_model.RESONATOR[kind].items():
        out[k] = spec[0] if isinstance(spec, tuple) else spec
    out.update({k: v for k, v in rs.items() if k != 'kind'})
    return out


def build_stage(stage, f_note):
    """One stage as `sound_model.resonate` takes it, with the note's pitch substituted."""
    rs = _defaults(stage)
    if rs['kind'] == 'waveguide':
        # a string course sits on the written pitch (`f1: "note"`) or on a fixed frequency, and its T60 may follow 1/f like a bar's
        f1 = rs.get('f1', 'note')
        rs['f1'] = float(f_note) if f1 == 'note' or f1 is None else float(f1)
        ref = rs.pop('t60_at_hz', None)
        if ref:
            rs['t60'] = float(rs.get('t60', 2.4)) * (float(ref) / max(rs['f1'], 1e-6))
        rs['t60'] = min(rs['t60'], sound_model.MAX_RING_S)
        return rs
    if rs['kind'] == 'reed_bore':
        # the bore is as long as the written note needs; nothing else in the chain moves with the fingering
        f1 = rs.get('f1', 'note')
        rs['f1'] = float(f_note) if f1 == 'note' or f1 is None else float(f1)
        return rs
    if rs['kind'] == 'modal':
        f1 = rs.get('f1', 'note')
        rs['f1'] = float(f_note) if f1 == 'note' else float(f1)
        # `t60_at_hz` makes the decay follow the note: a struck bar's loss factor is roughly constant, so its
        # T60 is inverse to frequency (T60 ~ 1/f). Declared in Hz, never assumed.
        ref = rs.pop('t60_at_hz', None)
        if ref:
            rs['t60'] = float(rs.get('t60', 0.5)) * (float(ref) / max(rs['f1'], 1e-6))
        ratios = rs.get('ratios')
        if ratios:
            rs['n'] = len(ratios)
            rs.setdefault('law', 'custom')
        elif rs.get('law', 'custom') == 'custom':
            rs['law'] = 'string'                 # a mode bank with neither a law nor ratios is a string
        if not rs.get('n'):
            rs['n'] = 8
    return rs


def build_chain(voice, f_note):
    """Every stage of a voice, in order."""
    stages = voice.get('resonators')
    if not isinstance(stages, list):
        stages = [voice.get('resonator') or {'kind': 'none'}]
    return [build_stage(s, f_note) for s in stages]


def ring_s(chain, voice=None):
    """How long this voice still sounds after the note is released: its longest decay, capped."""
    ring = 0.0
    for rs in chain:
        if rs.get('kind') == 'modal':
            ring = max(ring, float(rs.get('t60', 0.3)) * 1.6)
        elif rs.get('kind') == 'waveguide':
            ring = max(ring, float(rs.get('t60', 2.4)) * float(rs.get('decay_scale', 1.0)) * 1.6)
        elif rs.get('kind') == 'reed_bore':
            # a bore stops within a few dozen round trips once the breath does
            ring = max(ring, 0.15)
    if voice and voice.get('ring_s') is not None:
        ring = max(ring, float(voice['ring_s']))
    return min(max(ring, 0.15), 12.0)

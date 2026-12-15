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

"""voice.synth: f0 track -> voiced signal (source -> tract or nasal hum). No envelope, no peak normalisation:
dynamics and articulation are applied by the caller, so loudness is never re-normalised per note."""
import numpy as np

from . import data, geometry, nasal, source, tract
from .utils import hz_to_midi


def resolve_register(cfg, name=None):
    regs = cfg['source']['registers']
    reg = dict(regs.get(name or cfg['source']['register'], regs['modal']))
    # one singer's glottal closure is not the next one's: scale the quotient so the ensemble is not one larynx
    sc = float(cfg['source'].get('open_quotient_scale', 1.0))
    if sc != 1.0 and 'open_quotient' in reg:
        reg['open_quotient'] = float(np.clip(float(reg['open_quotient']) * sc, 0.05, 0.98))
    return reg


def register_track(cfg, name, f0):
    """Register parameters per sample: the chosen register blended toward the next rung of `source.register_ladder`
    across `source.passaggio` (a semitone band around `midi`). Without this, a line crossing into head voice either
    never changes register or switches dicts at a note boundary - a hard passaggio break is a synthetic cue."""
    s = cfg['source']
    base = resolve_register(cfg, name)
    p = s.get('passaggio') or {}
    if not p.get('enabled', False):
        return base
    ladder = list(s.get('register_ladder') or [])
    nm = name or s['register']
    if nm not in ladder or ladder.index(nm) + 1 >= len(ladder):
        return base
    other = resolve_register(cfg, ladder[ladder.index(nm) + 1])
    f0 = np.asarray(f0, dtype=float)
    midi = hz_to_midi(np.maximum(f0, 20.0))
    width = max(float(p.get('width_semitones', 2.0)), 1e-3)
    w = np.clip((midi - float(p.get('midi', 60.0)) + 0.5 * width) / width, 0.0, 1.0)
    out = {}
    for k, v in base.items():
        out[k] = (1.0 - w) * float(v) + w * float(other[k]) if isinstance(v, (int, float)) and k in other else v
    return out


def tract_params(cfg, sr, F, block, n, bandwidths=None, gains=None):
    """Bandwidth and gain per formant for a target `F`: the one place that decides physical against table.

    `waveguide.mode` chooses: `physical` measures both from the tube solved to have these resonances, `table` keeps the
    fixed lists. A caller that passes them explicitly (a preset's own numbers, an instrument clone) always wins - that
    is the override the physical model demotes, not replaces. The level calibration in `performance.py` asks this same
    function, so what it measures and what the render uses cannot drift apart.
    """
    F = np.asarray(F, dtype=float)
    k = 1 if F.ndim == 1 else F.shape[0]
    if bandwidths is None and gains is None and cfg['waveguide'].get('mode', 'physical') == 'physical':
        BW, G = geometry.as_track(geometry.table(cfg, sr), F, block, n, tract.block_track)
        return list(BW), list(G)
    BW = np.asarray(bandwidths if bandwidths is not None else cfg['tract']['bandwidths'][:k],
                    dtype=float).reshape(k, -1)
    return list(BW), list(gains if gains is not None else cfg['tract']['gains'])[:k]


def synth(f0, sr, rng, cfg, formants=None, bandwidths=None, gains=None, hum=False, nasality=0.0, register=None,
          style=None, breathiness=None, phase0=0.0, tilt_hz=None, formant_scale=1.0, creak=0.0, stats=None,
          vib_am=None, stats_gate=None, stats_notes=None):
    """f0: Hz per sample. formants/bandwidths: (k,) or (k,n) arrays (moving vowel). cfg: merged defaults.
    `creak` is a 0..1 track for period-doubling (vocal fry) at phrase ends and low pitches.
    Returns (signal, end_cycles)."""
    f0 = np.asarray(f0, dtype=float)
    n = len(f0)
    if n == 0:
        return np.zeros(0), phase0
    s = cfg['source']
    st = style or {}
    reg = register_track(cfg, register or (cfg['humming']['register'] if hum else st.get('register')), f0)
    block = max(16, int(cfg['tract']['block_ms'] * 1e-3 * sr))
    br = s['breathiness'] if breathiness is None else breathiness
    if s.get('rd') is not None:                           # one voice-quality control for the whole voice
        reg = dict(reg, rd=float(s['rd']))
    src, c, flow = source.glottal_source(
        f0, sr, rng, reg, breathiness=br, phase0=phase0,
        subharmonic=bool(st.get('subharmonic')), sub_weight=s['subharmonic_weight'],
        whistle_hz=s['whistle_hz'] if st.get('whistle_overtone') else 0.0, whistle_weight=s['whistle_weight'],
        aspiration_depth=s['aspiration_pulse_depth'], tilt_hz=tilt_hz,
        jitter_pct=float(s.get('jitter_period_pct', 0.0)),
        jitter_shimmer_corr=float(s.get('jitter_shimmer_corr', 0.5)), sub_extra=creak, stats=stats, amp_mod=vib_am,
        stats_gate=stats_gate, stats_notes=stats_notes, tilt_poles=int(s.get('tilt_poles', 1)),
        model=str(s.get('model', 'pulse')), oversample=int(s.get('oversample', 1)))
    if hum:
        y = nasal.hum_branch(src, sr, cfg['humming'], rng, flow=flow, block=block, wv=cfg['waveguide'])
    else:
        F = np.asarray(formants if formants is not None else cfg['tract']['vowels']['a'], dtype=float) * formant_scale
        k = len(F)
        if st.get('harmonic_lock'):
            F = tract.lock_to_harmonics(F.reshape(k, -1), f0[None, :] if F.ndim > 1 else np.mean(f0), s['harmonic_lock_amount'])
        tract_mode = (cfg.get('waveguide') or {}).get('render_mode', 'bank')
        use_kl = tract_mode == 'kl' and F_arr.ndim == 1 and F_arr.size >= 3
        if use_kl:
            y = _kl_render(src, sr, F, cfg, block)
        else:
            BW, G = tract_params(cfg, sr, F, block, n, bandwidths=bandwidths, gains=gains)
            y = tract.bank(src, list(F), BW, G, sr, block)
        if nasality > 0:
            y = nasal.nasalize(y, src, sr, nasality, cfg['humming'], block, wv=cfg['waveguide'])
    return y, float(c[-1])


def _kl_render(src, sr, F, cfg, block):
    """Time-domain KL waveguide render for a static vowel. Falls back to the
    resonator bank when the Rust kernel is not built; `waveguide.render_mode`
    defaults to 'bank' so existing presets are unchanged."""
    try:
        from . import geometry, waveguide as wg
    except Exception:
        from vocal_engine import geometry, waveguide as wg  # type: ignore
    F_arr = np.asarray(F, dtype=float)
    F_stat = F_arr.ravel()[:5]
    if len(F_stat) < 3:
        from .tract import bank as _bank
        BW, G = (None, None)
        return _bank(src, list(F_arr), [120.0] * len(F_arr.reshape(-1)), [1.0] * len(F_arr.reshape(-1)), sr, block)
    # Build a tube for this static formant set and run the KL network
    # via the Rust kernel when available (waveguide.kl prefers Rust).
    wv = cfg['waveguide']
    sol = geometry.solve(F_stat, wv)
    areas = sol['areas']
    y = wg.kl(np.asarray(src, dtype=float), areas)
    return y

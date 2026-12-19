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

"""Subglottal and intraoral pressure: the air that drives the voice.

Subglottal pressure is air pressure under the vocal folds. It rises with
loudness and with pitch (Hertergard 1995; NATS voice pedagogy). Intraoral
pressure is air pressure in the mouth. During a stop closure it builds up,
then releases as the burst. During a fricative it feeds the noise.

All pressure stays normalised. Defaults are neutral (amount 0) so an old
render is unchanged. A preset turns the amount up to hear the physics.
"""
import numpy as np


def subglottal_pressure(level, f0_hz, subglottal_cfg):
    """Level (0..1) and f0 (Hz) -> pressure in cmH2O.

    P = base + loud_gain * level + pitch_gain * octaves above ref.
    base 5, loud 10, pitch 2 per octave, ref MIDI 60 (C4) are starting
    values from Hertergard and Titze. They are not tuned by ear.
    """
    cfg = subglottal_cfg or {}
    base = float(cfg.get("base_cmH2O", 5.0))
    loud = float(cfg.get("loud_gain_cmH2O", 10.0))
    pitch_gain = float(cfg.get("pitch_gain_per_octave_cmH2O", 2.0))
    ref_midi = float(cfg.get("ref_midi", 60.0))
    lvl = np.clip(np.asarray(level, dtype=float), 0.0, 1.0)
    f0 = np.maximum(np.asarray(f0_hz, dtype=float), 20.0)
    midi = 69.0 + 12.0 * np.log2(f0 / 440.0)
    octs = (midi - ref_midi) / 12.0
    return base + loud * lvl + pitch_gain * octs


def subglottal_curve(level, f0_hz, breathing_cfg):
    """Per-sample pressure normalised to 0..1, or ones when amount is 0.

    Ones means no pressure modulation. Amount blends 1.0 with the
    normalised curve so a preset can turn it up in steps.
    """
    cfg = (breathing_cfg or {}).get("subglottal") or {}
    amount = float(cfg.get("amount", 0.0))
    if amount <= 0.0:
        return None
    p = subglottal_pressure(level, f0_hz, cfg)
    base = float(cfg.get("base_cmH2O", 5.0))
    loud = max(float(cfg.get("loud_gain_cmH2O", 10.0)), 1e-6)
    # Normalise loud part only; pitch part is small and stays inside.
    norm = np.clip((p - base) / loud, 0.0, 2.0)
    # Map norm 0..1 to gain 0.8..1.2 around unity so mean level is kept.
    gain = 1.0 + float(cfg.get("depth", 0.2)) * (norm - float(np.clip(np.mean(norm), 0.0, 2.0)))
    return 1.0 + amount * (gain - 1.0)


def intraoral_closure_envelope(n, sr, subglottal_norm=1.0, drive=0.0):
    """Pressure build-up during a stop closure.

    During closure the mouth is sealed, so pressure rises while the
    subglottal pressure pushes against it. The envelope is 1.0 (flat)
    when drive is 0. With drive > 0 it rises from 0.6 to 1.0
    across the closure, which the burst then releases.
    """
    if n <= 0:
        return np.zeros(0)
    if drive <= 0.0:
        return np.ones(n)
    x = np.linspace(0.0, 1.0, n)
    rise = 0.6 + 0.4 * (1.0 - np.cos(np.pi * x)) / 2.0
    scale = 1.0 + drive * (np.clip(subglottal_norm, 0.0, 2.0) - 1.0) * 0.3
    return rise * max(scale, 0.2)

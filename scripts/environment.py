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

#!/usr/bin/env python3
"""environment.py - Universal Parameter-Driven Procedural Soundscape Engine.

Generates any environmental soundscape (rainforests, oceans, deserts, bazaars, temples, savannahs)
using generic DSP acoustic primitives configured via JSON presets:
  1. noise_bed: Continuous band-limited stochastic energy (air, breeze, wind floor, ocean base).
  2. resonant_gust: Swept resonant bandpass noise (howling wind, cavern drafts, sand drift).
  3. fm_chirp_cluster: Frequency-modulated vocal/harmonic chirps (birds, whistles, wildlife calls).
  4. impulse_cluster: Poisson-distributed transient impacts (rain drops, footsteps, water drips, clatter).
  5. stridulation_bed: Amplitude-pulsed high-frequency band noise (insects, cicadas, crickets).
  6. water_flow: Periodic surge rumble coupled with turbulent wash (rivers, rapids, surf, waterfalls).
  7. formant_babble: Formant-filtered noise clusters (crowds, bazaars, pedestrian murmurs).
  8. doppler_sweep: FM pitch/noise sweeps (vehicle passes, sirens, swooping objects).
  9. voice_bouts: bouts of a pitched, formant-filtered voice (roars, calls, hums); every number comes from the preset.
 10. syllable_bouts: bouts of short swept tonal syllables (whistles, squeaks, chirps); every number comes from the preset.
     Every primitive in PRIMITIVES takes any of its parameters straight from the layer's keys (see --primitives).

All parameters, layer configurations, spatial positions, and blending curves are read dynamically
from presets; nothing musical or species-specific is hard-coded in the engine.
"""
import inspect
import json
import os
import sys
import zlib
import numpy as np
import scipy.signal as signal
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import airabs
import auditory
import presets
from phys_core import excite

SR = 44100
NORMALIZED = ('rain_physical', 'cricket_chorus', 'bird_chorus', 'model_layer', 'noise_bed',
              'stridulation_bed', 'recorded_bed', 'granular_texture', 'drone_pad')   # layers on these start at RMS 0.1 (-20 dBFS), so gain_db is comparable
BED_REF_RMS = 0.25          # the amplitude a noise/stridulation bed is normalized to before gain_db


# ---------------------------------------------------------------------------------------------
# Core Filters
# ---------------------------------------------------------------------------------------------

def _opt(v):
    return None if v is None else float(v)


def _bandpass(x, low, high, sr=SR):
    sos = signal.butter(2, [max(10.0, low), min(sr * 0.49, high)], btype='bandpass', fs=sr, output='sos')
    return signal.sosfilt(sos, x).astype(np.float32)


def _impact_rise(sr):
    """(samples, raised-cosine ramp) of a real impact's 2.5 ms rise, so a ring never starts with a one-sample step."""
    att = max(2, int(0.0025 * sr))
    return att, (0.5 - 0.5 * np.cos(np.pi * np.arange(att) / att)).astype(np.float32)


def _highpass(x, cutoff, sr=SR):
    sos = signal.butter(2, max(10.0, cutoff), btype='highpass', fs=sr, output='sos')
    return signal.sosfilt(sos, x).astype(np.float32)


# ---------------------------------------------------------------------------------------------
# Generic Procedural DSP Primitives
# ---------------------------------------------------------------------------------------------

_PINK_B = [0.049922035, -0.095993537, 0.050612699, -0.004408786]     # -3 dB/octave
_PINK_A = [1.0, -2.494956002, 2.017265875, -0.522189400]


def _slow_mod(n, sr, rate_hz, turbulence, rng, smooth_x=0.0):
    """Slow modulation in [-1, 1]: (1 - turbulence) of a sine plus `turbulence` of an irregular gust series with the same corner
    rate, so wind and water never pulse on a predictable cycle. turbulence=0 is the plain sine.
    The gust series is seeded from the generator's current state WITHOUT drawing from it, so no other layer's random numbers move."""
    s = np.sin(2 * np.pi * rate_hz * np.arange(n) / sr)
    if turbulence <= 0:
        return s
    seed = zlib.crc32(repr(rng.bit_generator.state).encode())
    z = _turbulence(n, sr, np.random.default_rng(seed), rate_hz, smooth_x)
    # Soft clip, never a hard one: clipping at +-1 made flat swell tops with abrupt corners where the
    # sine and the gust series crossed the clip bound - the ear hears that as a digital level jump.
    return np.tanh((1.0 - turbulence) * s + turbulence * 0.7071 * z)


def synth_noise_bed(sec, sr=SR, rng=None, color='pink', low_hz=80.0, high_hz=2400.0,
                    mod_rate_hz=0.06, mod_depth=0.15, mod_turbulence=0.7, gust_smooth_x=0.0):
    """Continuous band-limited noise bed with slow breathing modulation (mod_turbulence: share of irregular gusts in it, 0 = sine)."""
    rng = rng or np.random.default_rng(101)
    n = int(sec * sr)
    white = rng.standard_normal(n).astype(np.float32)

    if color == 'brown':
        base = np.cumsum(white).astype(np.float32)
    elif color == 'pink':
        base = signal.lfilter(_PINK_B, _PINK_A, white).astype(np.float32)
    else:
        base = white
    if color in ('brown', 'pink'):
        # RMS, not peak: a Gaussian draw's peak is an extreme-value statistic, so peak-normalizing made the bed's
        # level depend on its duration and on the seed (+-1-2 dB). RMS is the physical calibration.
        rms = float(np.sqrt(np.mean(base.astype(np.float64) ** 2)))
        if rms > 1e-9:
            base = (base * (BED_REF_RMS / rms)).astype(np.float32)

    filtered = _bandpass(base, low_hz, high_hz, sr=sr)
    mod = (1.0 - mod_depth) + mod_depth * _slow_mod(n, sr, mod_rate_hz, mod_turbulence, rng, gust_smooth_x)
    return (filtered * mod).astype(np.float32)


def synth_resonant_gust(sec, sr=SR, rng=None, center_hz=450.0, q=7.0, mod_rate_hz=0.15, mod_depth=0.55,
                        turbulence=False, gust_smooth_x=0.0):
    """Swept resonant bandpass noise (desert wind howling, cavern drafts).

    turbulence=True drives both the centre frequency and the loudness from one -5/3 gust series
    (corner = mod_rate_hz) instead of a sine, so gusts are irregular and pitch follows strength.
    """
    rng = rng or np.random.default_rng(202)
    n = int(sec * sr)
    t = np.arange(n) / sr
    white = rng.standard_normal(n).astype(np.float32)

    if turbulence:
        z = _turbulence(n, sr, rng, mod_rate_hz, gust_smooth_x)
        lfo = center_hz * np.clip(1.0 + 0.5 * mod_depth * z, 0.3, 2.0)
    else:
        lfo = center_hz * (1.0 + mod_depth * np.sin(2 * np.pi * mod_rate_hz * t))
    lfo = np.clip(lfo, 50.0, sr * 0.45)
    lfo = _smooth_boxcar(lfo, max(1, int(0.05 * sr)))   # the swept centre moves in 10 ms steps below; smooth it first so no step is audible
    
    block_size = max(64, int(0.01 * sr))   # 10 ms not 50 ms: a held cutoff at q=7 was audible as a 20 Hz wobble
    n_blocks = int(np.ceil(n / block_size))
    out = np.zeros(n, dtype=np.float32)
    zi = None   # carry filter state across blocks, or every block starts from silence (a 20 Hz level dip)

    for i in range(n_blocks):
        i0 = i * block_size
        i1 = min(n, (i + 1) * block_size)
        if i1 <= i0:
            break
        fc = float(lfo[i0])
        bw = max(20.0, fc / float(q))
        sos = signal.butter(2, [max(10.0, fc - bw / 2), min(sr * 0.48, fc + bw / 2)], btype='bandpass', fs=sr, output='sos')
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        out[i0:i1], zi = signal.sosfilt(sos, white[i0:i1], zi=zi)

    if turbulence:
        out *= np.clip(1.0 + 0.45 * np.tanh(z), 0.35, 1.7)   # soft peaks: a hard clip here stamped flat gust tops on the sound
    return out.astype(np.float32)


def synth_fm_chirp_cluster(sec, sr=SR, rng=None, f0_low=1400.0, f0_high=3800.0,
                           mod_rate_hz=24.0, mod_depth_hz=22.0, event_rate=0.8,
                           dur_low=0.15, dur_high=0.45, harmonics=2,
                           nonlinearity=0.35, biphonation=True,
                           biphonation_detune_cents=18.0, biphonation_ratio=0.32,
                           trachea_q=3.8, aspiration_gain=0.025, contour='natural',
                           echo_ms=38.0, echo_db=-12.0, echo_lp_hz=3200.0):
    """Universal frequency-modulated chirps and melodic calls with biological syrinx physical dynamics.

    Models:
      1. Mindlin-Goller non-linear labial limit-cycle saturation (tanh pressure waveshaping).
      2. Dual syringeal labia biphonation (micro-detuned acoustic beating between bronchus sources).
      3. Dynamic tracheal/beak acoustic cavity formant tracking (warm, resonant biological filter).
      4. Aerodynamic aspiration breath turbulence at syllable onset.
      5. Natural physiological pitch trajectories (exponential inflections and syringeal tremolo that blooms mid-call).
    echo_ms / echo_db / echo_lp_hz: one soft canopy echo behind each call, so a call is never bone-dry (echo_db null = off).
    """
    rng = rng or np.random.default_rng(303)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    
    t_curr = rng.uniform(0.5, 2.5)
    while t_curr < sec - 1.0:
        dur = float(rng.uniform(dur_low, dur_high))
        n_call = int(dur * sr)
        if n_call < 64:
            t_curr += 0.5
            continue
        t = np.arange(n_call) / sr
        tau = (t / dur).astype(np.float32)
        
        f_base = float(rng.uniform(f0_low, f0_high))
        f_end = f_base * float(rng.uniform(0.75, 1.35))
        
        # Physiological pitch trajectory
        if contour == 'linear':
            pitch_base = np.linspace(f_base, f_end, n_call)
        elif contour == 'inflected':
            peak_f = max(f_base, f_end) * float(rng.uniform(1.1, 1.3))
            pitch_base = f_base + (peak_f - f_base) * np.sin(np.pi * tau) + (f_end - f_base) * (tau ** 2)
        else: # 'natural'
            curve_pow = float(rng.uniform(0.8, 1.4))
            pitch_base = f_base + (f_end - f_base) * (tau ** curve_pow)
            
        # Syringeal motor tremolo / vibrato
        tremolo = mod_depth_hz * np.sin(2 * np.pi * mod_rate_hz * t) * np.sin(np.pi * tau) ** 2   # blooms mid-call, silent at both ends
        pitch_t = np.clip(pitch_base + tremolo, 100.0, sr * 0.45)
        
        # Primary labium phase
        phase1 = 2 * np.pi * np.cumsum(pitch_t) / sr
        carrier1 = np.sin(phase1)
        for h in range(2, max(2, harmonics + 1)):
            carrier1 += (0.35 / h) * np.sin(h * phase1)
            
        # Dual-source biphonation (secondary bronchus oscillator)
        if biphonation and biphonation_ratio > 0.01:
            detune_mult = 2.0 ** (biphonation_detune_cents / 1200.0)
            phase2 = 2 * np.pi * np.cumsum(pitch_t * detune_mult) / sr
            carrier2 = np.sin(phase2)
            labia_signal = carrier1 + biphonation_ratio * carrier2
        else:
            labia_signal = carrier1
            
        # Physiological pressure envelope (smooth onset, rounded peak, natural release)
        env = (np.sin(np.pi * tau) ** 1.6).astype(np.float32)
        
        # Mindlin-Goller non-linear labial limit-cycle saturation
        drive = 1.0 + 1.8 * nonlinearity * env
        sat_signal = np.tanh(drive * labia_signal)
        
        # Aerodynamic aspiration breath turbulence
        if aspiration_gain > 0.005:
            white = rng.standard_normal(n_call).astype(np.float32)
            f_mid = float(np.mean(pitch_t))
            sos_breath = signal.butter(2, [max(100.0, f_mid * 0.7), min(sr * 0.48, f_mid * 1.5)], btype='bandpass', fs=sr, output='sos')
            breath = signal.sosfilt(sos_breath, white)
            breath_env = np.sin(np.pi * np.clip(tau * 1.6, 0, 1)) ** 2
            raw_call = sat_signal * 0.85 + breath * breath_env * (aspiration_gain * 1.2)
        else:
            raw_call = sat_signal
            
        # Dynamic vocal tract / beak formant acoustic cavity resonance
        if trachea_q > 0.5:
            f_res = float(np.mean(pitch_t))
            bw = max(50.0, f_res / max(1.0, trachea_q))
            sos_formant = signal.butter(2, [max(50.0, f_res - bw / 2), min(sr * 0.48, f_res + bw / 2)], btype='bandpass', fs=sr, output='sos')
            call_filtered = signal.sosfilt(sos_formant, raw_call) * 1.6 + raw_call * 0.4
        else:
            call_filtered = raw_call
            
        # Normalize peak of call before applying level envelope
        peak_val = max(1e-5, float(np.max(np.abs(call_filtered))))
        call_normalized = (call_filtered / peak_val) * env * float(rng.uniform(0.65, 0.95))
        if echo_db is not None:
            d = int(echo_ms / 1000.0 * sr)
            sos_echo = signal.butter(2, min(echo_lp_hz, sr * 0.45), btype='lowpass', fs=sr, output='sos')
            with_echo = np.zeros(len(call_normalized) + d, dtype=np.float32)
            with_echo[:len(call_normalized)] = call_normalized
            with_echo[d:] += signal.sosfilt(sos_echo, call_normalized) * 10.0 ** (float(echo_db) / 20.0)
            call_normalized = with_echo

        i0 = int(t_curr * sr)
        i1 = min(n, i0 + len(call_normalized))
        out[i0:i1] += call_normalized[:i1 - i0]
        
        t_curr += float(rng.exponential(1.0 / max(0.1, event_rate))) + 0.6
        
    return out.astype(np.float32)


def synth_impulse_cluster(sec, sr=SR, rng=None, event_rate=8.0, freq_low=1400.0,
                          freq_high=4200.0, decay_ms=18.0, pitch_dip=True):
    """Poisson-distributed transient impacts (rain drops, footsteps, water drips, clatter)."""
    rng = rng or np.random.default_rng(404)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    
    total_events = int(sec * event_rate)
    decay_samps = max(20, int((decay_ms / 1000.0) * sr))
    dt = np.arange(decay_samps) / sr
    att, rise = _impact_rise(sr)                                      # finite impact rise, not a single-sample step
    
    for _ in range(total_events):
        pos = int(rng.uniform(0, n - decay_samps - 1))
        fc = float(rng.uniform(freq_low, freq_high))
        d_rate = float(rng.uniform(0.005, max(0.006, decay_ms / 1000.0)))
        if pitch_dip:
            pitch_t = fc * np.exp(-dt * 40.0) + fc * 0.75
            phase = 2 * np.pi * np.cumsum(pitch_t) / sr
            click = np.sin(phase)
        else:
            click = np.sin(2 * np.pi * fc * dt)
        env = np.exp(-dt / d_rate)
        ev = (click * env * float(rng.uniform(0.2, 0.9))).astype(np.float32)
        if ev.size > att:
            ev[:att] *= rise
        out[pos:pos + decay_samps] += ev
        
    return out.astype(np.float32)


def synth_stridulation_bed(sec, sr=SR, rng=None, low_hz=5200.0, high_hz=8500.0,
                           pulse_rate_hz=11.5, pulse_depth=0.5):
    """Amplitude-pulsed high-frequency band noise (cicadas, crickets, insects, sand drift)."""
    rng = rng or np.random.default_rng(505)
    n = int(sec * sr)
    white = rng.standard_normal(n).astype(np.float32)
    
    band = _bandpass(white, low_hz, high_hz, sr=sr)
    # A real cicada bed is not a phase-0 sine: each layer starts at a random phase, its pulse rate wanders a few
    # percent, and its swell follows turbulence. Two deterministic sines summed coherently and flanged.
    phase0 = float(rng.uniform(0.0, 2.0 * np.pi))
    jitter = 1.0 + 0.18 * _slow_mod(n, sr, 0.9, 0.7, rng)
    phase = 2.0 * np.pi * np.cumsum(pulse_rate_hz * jitter) / sr + phase0
    pulse = (1.0 - pulse_depth) + pulse_depth * np.sin(phase)
    macro_swell = 0.75 + 0.25 * _slow_mod(n, sr, 0.15, 0.75, rng)
    return (band * pulse * macro_swell).astype(np.float32)


def _peaking(x, fc_hz, db, q=0.9, sr=SR):
    """One peaking biquad (RBJ cookbook) at fc_hz with gain `db` and quality q; db=0 is a no-op."""
    if not db:
        return x
    a = 10.0 ** (float(db) / 40.0)
    w0 = 2.0 * np.pi * float(fc_hz) / sr
    alpha = np.sin(w0) / (2.0 * float(q))
    b = np.array([1.0 + alpha * a, -2.0 * np.cos(w0), 1.0 - alpha * a])
    aa = np.array([1.0 + alpha / a, -2.0 * np.cos(w0), 1.0 - alpha / a])
    return signal.lfilter(b, aa, x).astype(np.float32)


def synth_water_flow(sec, sr=SR, rng=None, swell_period_s=6.0, low_cutoff_hz=480.0, foam_cutoff_hz=3600.0,
                     hf_damp=0.65, bubble_rate=10.0, swell_turbulence=0.7, foam_color='pink',
                     distance_m=None, flow_variation=0.0, fast_turbulence=0.0, foam_swell_couple=0.0,
                     swell_depth=0.3, upper_mid_hz=2800.0, upper_mid_db=0.0,
                     bubble_attack_ms=0.0, bubble_rise=0.0, bubble_level=0.35,
                     bubble_low_hz=350.0, bubble_high_hz=1600.0, bubble_cluster=0.0, gust_smooth_x=0.0):
    """Surge rumble coupled with turbulent wash and Minnaert bubble resonances.

    Includes high-frequency damping (hf_damp) to eliminate white-noise hiss walls that mask
    hi-hats, shakers, and acoustic pick attacks. swell_turbulence: share of irregular gusts in the swell (0 = sine);
    foam_color 'pink' (-3 dB/oct, like real water wash) or 'white', at the same level either way.

    Soft-flow shaping (all optional, 0/None keeps the plain behaviour):
      fast_turbulence (0..1): irregular ~1.5 Hz-corner modulation of the foam only, so the wash boils
        instead of holding a steady level; foam_swell_couple (0..1): share of the slow swell also
        driving the foam, so rumble and wash surge together; flow_variation (0..1): slow wander of
        the whole flow's level on a ~0.07 Hz tumour, so the stream never sits at one loudness.
      upper_mid_db at upper_mid_hz: one peaking cut (typically -2..-5 dB near 2.5-3.5 kHz) where a
        close synthetic wash reads as hissy/thin; distance_m: in-primitive distance darkening
        (1-pole lowpass falling with metres), for a bed placed by ear rather than by the spatial layer.
      bubbles: bubble_attack_ms softens the onset (raised-cosine rise instead of a sample step),
        bubble_rise sweeps the pitch up as the bubble rings (a real Minnaert bubble rises a few
        percent, exaggerated here only to kill the ping), bubble_level scales the layer,
        bubble_low_hz/bubble_high_hz move its band, and bubble_cluster (0..1) gathers bubbles into
        short bursts instead of a uniform Poisson rain, which is what reads as droplets.
    """
    rng = rng or np.random.default_rng(606)
    n = int(sec * sr)
    white = rng.standard_normal(n).astype(np.float32)

    rumble = _bandpass(white, 50.0, low_cutoff_hz, sr=sr)
    foam = _bandpass(white, low_cutoff_hz, min(foam_cutoff_hz, sr * 0.45), sr=sr)
    if foam_color == 'pink':
        pink = _bandpass(signal.lfilter(_PINK_B, _PINK_A, white).astype(np.float32), low_cutoff_hz, min(foam_cutoff_hz, sr * 0.45), sr=sr)
        foam = (pink * float(np.sqrt(np.mean(foam ** 2)) / max(1e-9, np.sqrt(np.mean(pink ** 2))))).astype(np.float32)
    
    # High-frequency damping shelf to prevent hiss wall
    if hf_damp > 0:
        roll_hz = min(sr * 0.45, max(1200.0, foam_cutoff_hz * (1.0 - hf_damp * 0.4)))
        sos_damp = signal.butter(1, roll_hz, btype='lowpass', fs=sr, output='sos')
        foam = signal.sosfilt(sos_damp, foam).astype(np.float32)
        
    swell = ((1.0 - swell_depth) + swell_depth * _slow_mod(n, sr, 1.0 / swell_period_s, swell_turbulence, rng, gust_smooth_x)).astype(np.float32)
    if foam_swell_couple > 0:
        # mean-normalised swell so coupling changes the motion, not the level
        foam = (foam * ((1.0 - foam_swell_couple) + foam_swell_couple * swell / max(1e-9, float(swell.mean())))).astype(np.float32)
    if fast_turbulence > 0:
        z = np.clip(_turbulence(n, sr, rng, 1.5, gust_smooth_x), -2.5, 2.5)
        foam = (foam * np.clip(1.0 + float(fast_turbulence) * 0.35 * z, 0.25, 2.0)).astype(np.float32)
    base_flow = (rumble * swell * 0.65 + foam * 0.35).astype(np.float32)
    if flow_variation > 0:
        wander = _slow_mod(n, sr, 0.07, 0.85, rng)
        base_flow = (base_flow * (1.0 - 0.5 * float(flow_variation) + float(flow_variation) * wander)).astype(np.float32)
    if upper_mid_db:
        base_flow = _peaking(base_flow, upper_mid_hz, upper_mid_db, sr=sr)
    
    # Fluid bubble resonant micro-transients (Minnaert resonant micro-bubbles)
    if bubble_rate > 0 and bubble_level > 0:
        b_dur_ms = 22.0
        b_samps = max(20, int((b_dur_ms / 1000.0) * sr))
        n_bubbles = int(sec * bubble_rate) if n > b_samps + 1 else 0     # a < 22 ms spot has no room for a bubble
        bubble_layer = np.zeros(n, dtype=np.float32)
        dt = np.arange(b_samps) / sr
        att_n = int(float(bubble_attack_ms) / 1000.0 * sr)
        if att_n > 0:
            att_n = min(att_n, b_samps - 1)
            rise = (0.5 - 0.5 * np.cos(np.pi * np.arange(att_n) / max(1, att_n))).astype(np.float32)
        else:
            rise = None
        hi_pos = max(0, n - b_samps - 1)
        if bubble_cluster > 0 and n_bubbles > 0:
            # gather the same count into bursts: a uniform Poisson rain of pings is the synthetic tell
            positions = []
            n_clusters = max(1, int(round(n_bubbles * (1.0 - bubble_cluster) + n_bubbles * bubble_cluster / 3.0)))
            per = max(1, n_bubbles // n_clusters)
            for _ in range(n_clusters):
                c = int(rng.uniform(0, hi_pos))
                for _k in range(per):
                    positions.append(int(np.clip(c + rng.uniform(0, 0.08) * sr, 0, hi_pos)))
            while len(positions) < n_bubbles:
                positions.append(int(rng.uniform(0, hi_pos)))
        else:
            positions = [int(rng.uniform(0, hi_pos)) for _ in range(n_bubbles)]
        for pos in positions:
            f_bub = float(rng.uniform(float(bubble_low_hz), float(bubble_high_hz)))
            decay_bub = float(rng.uniform(0.006, 0.018))
            if bubble_rise:
                f_t = f_bub * (1.0 + float(bubble_rise) * 0.3 * (1.0 - np.exp(-dt / decay_bub)))
                phase_bub = 2 * np.pi * np.cumsum(f_t) / sr
            else:
                phase_bub = 2 * np.pi * f_bub * dt
            click_bub = np.sin(phase_bub) * np.exp(-dt / decay_bub)
            if rise is not None:
                click_bub[:len(rise)] *= rise
            bubble_layer[pos:pos + b_samps] += click_bub * float(rng.uniform(0.05, 0.22))
        base_flow += bubble_layer * float(bubble_level)

    if distance_m is not None:
        d = max(0.0, float(distance_m))
        if d > 1.0:
            fc = float(np.clip(16000.0 / (1.0 + 0.15 * d), 900.0, sr * 0.45))
            sos_dist = signal.butter(1, fc, btype='lowpass', fs=sr, output='sos')
            base_flow = signal.sosfilt(sos_dist, base_flow).astype(np.float32)
    
    return base_flow.astype(np.float32)


def synth_formant_babble(sec, sr=SR, rng=None, formants=None, rate_hz=4.5, voices=4):
    """Formant-filtered noise clusters (crowds, bazaars, pedestrian murmurs)."""
    rng = rng or np.random.default_rng(707)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    formants = formants or [
        [(700, 1200, 2800), (300, 2200, 3000)],
        [(500, 1800, 2500), (400, 1000, 2400)]
    ]
    for v in range(voices):
        white = rng.standard_normal(n).astype(np.float32)
        f_pair = formants[v % len(formants)]
        f1, f2, f3 = f_pair[0]
        f_track = _bandpass(white, f1 * 0.85, f1 * 1.15, sr=sr) * 0.5 + \
                  _bandpass(white, f2 * 0.85, f2 * 1.15, sr=sr) * 0.35 + \
                  _bandpass(white, f3 * 0.85, f3 * 1.15, sr=sr) * 0.2
        t = np.arange(n) / sr
        mod = 0.5 + 0.5 * np.sin(2 * np.pi * (rate_hz * rng.uniform(0.8, 1.2)) * t + rng.uniform(0, 2 * np.pi))
        out += (f_track * mod).astype(np.float32)
    return out / max(1, voices)


def synth_doppler_sweep(sec, sr=SR, rng=None, f_start=350.0, f_end=170.0, pass_time=None, width_s=1.4):
    """FM pitch and noise sweep for passing objects."""
    rng = rng or np.random.default_rng(808)
    n = int(sec * sr)
    t = np.arange(n) / sr
    p_time = float(pass_time) if pass_time is not None else float(sec * 0.5)
    w_s = max(0.2, float(width_s))
    env = np.exp(-((t - p_time) / (w_s * 0.45)) ** 2)
    k = 8.0 / w_s
    pitch_t = f_end + (f_start - f_end) / (1.0 + np.exp(k * (t - p_time)))
    phase = 2 * np.pi * np.cumsum(pitch_t) / sr
    tone = np.sin(phase).astype(np.float32) * 0.35
    white = rng.standard_normal(n).astype(np.float32)
    hiss = _bandpass(white, 400.0, 3200.0, sr=sr) * 0.65
    return ((tone + hiss) * env).astype(np.float32)


# ---------------------------------------------------------------------------------------------
# Preset-Driven Environmental Soundscape Renderer
# ---------------------------------------------------------------------------------------------

def _turbulence(n, sr, rng, corner_hz, smooth_x=0.0):
    """Unit-variance gust series: PSD ~ (1+(f/fc)^2)^(-5/6), the -5/3 turbulence slope above fc (von Karman/Kaimal).

    By default the series keeps its physical -5/3 tail. `smooth_x` > 0 is an opt-in, non-physical taste choice:
    it low-passes the series above `smooth_x` times the corner, for a quiet bed where the tail near a hertz
    reads as a fader move (kurinji_dawn sets `gust_smooth_x: 8` on its wind layers). It steepens the slope
    above the cut, so it is never the default (tests/test_ambience_realism.py checks the -5/3 law)."""
    z = excite.gust_series(n, sr, rng, corner_hz)
    if smooth_x and smooth_x > 0:
        try:
            cut = float(min(sr * 0.45, max(corner_hz * float(smooth_x), corner_hz + 0.3)))
            sos = signal.butter(2, cut, btype='lowpass', fs=sr, output='sos')
            z = signal.sosfilt(sos, z)
            z = z - z.mean()
        except Exception:
            pass
    return (z / max(1e-9, z.std())).astype(np.float32)


def _curve_db(gc, times):
    """Gain curve in dB at `times` seconds: a PCHIP curve through the points, so the level bends smoothly at
    every point. Linear interpolation made each point a kink - a slope step the ear hears as a digital
    move, worst where two points are seconds apart and several dB apart."""
    t = np.asarray([p[0] for p in gc], dtype=float)
    v = np.asarray([p[1] for p in gc], dtype=float)
    if len(t) < 2:
        return np.full(np.shape(times), float(v[0]) if len(v) else 0.0, dtype=np.float32)
    try:
        from scipy.interpolate import PchipInterpolator
        return PchipInterpolator(t, v)(np.clip(times, t[0], t[-1])).astype(np.float32)
    except Exception:
        return np.interp(times, t, v).astype(np.float32)


def _smooth_boxcar(y, w):
    """Moving-average smoothing with an edge pad (a stepped control signal made gradual, butter-smooth)."""
    if w <= 1 or len(y) <= w:
        return y
    pad = w // 2
    yp = np.pad(y.astype(np.float64), (pad, pad), mode='edge')
    cs = np.concatenate([[0.0], np.cumsum(yp)])
    return ((cs[w:w + len(y)] - cs[0:len(y)]) / float(w)).astype(y.dtype)


def synth_rain(sec, sr=SR, rng=None, rate_mm_h=5.0, surface='water', bubble_prob=0.35, drops_per_s=None):
    """Physical rain: Marshall-Palmer drop sizes, a damped impact ring per drop, plus a Minnaert bubble on water.

    Sizes: N(D)=N0 exp(-L D), L = 4.1 R^-0.21 per mm (R mm/h); fall speed v = 3.778 D^0.67 m/s. Bubble pitch
    f = 3.26 / a (a = radius in m) rising a few percent as it rings. Solid surfaces get the impact only.
    shortcut: audible drops/s (30*sqrt(R)) and the impact-frequency ranges are tuned by ear, not measured;
    tune them against a reference recording when one exists.
    """
    rng = rng or np.random.default_rng(909)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    lam = 4.1 * max(0.05, float(rate_mm_h)) ** -0.21
    rate = float(drops_per_s) if drops_per_s else float(np.clip(30.0 * np.sqrt(max(0.05, rate_mm_h)), 10.0, 600.0))
    # (impact f range Hz, impact decay 1/s, loudness)
    f_rng, beta, loud = {'water': ((2000.0, 12000.0), 2500.0, 1.0), 'solid': ((3000.0, 10000.0), 1800.0, 1.2),
                         'leaf': ((800.0, 4000.0), 900.0, 0.7)}.get(surface, ((2000.0, 12000.0), 2500.0, 1.0))
    ev_len = int(0.025 * sr)
    t = np.arange(ev_len) / sr
    # a real impact builds over two or three milliseconds; starting a 12 kHz ring at full level on the first sample
    # is a single-sample step, which the stem gate rightly reads as a click (12 isolated impulses in one rain bed)
    att, rise = _impact_rise(sr)
    for pos in rng.integers(0, max(1, n - ev_len - 1), int(sec * rate)):
        d = float(np.clip(0.3 + rng.exponential(1.0 / lam), 0.3, 6.0))
        amp = loud * 3.778 * d ** 0.67 * d ** 2 / 60.0            # momentum-like, ~1 for a 4 mm drop
        f_i = float(rng.uniform(*f_rng))
        ev = amp * np.exp(-beta * t) * np.sin(2 * np.pi * f_i * t)
        if surface == 'water' and rng.random() < bubble_prob:
            f_b = min(sr * 0.45, 3.26 / float(rng.uniform(0.25, 1.0) * 1e-3))
            ev = ev + 1.8 * amp * np.exp(-t / 0.004) * np.sin(2 * np.pi * f_b * t * (1.0 + 3.0 * t))
        ev = ev.astype(np.float32)
        ev[:att] *= rise
        out[pos:pos + ev_len] += ev * float(rng.uniform(0.7, 1.0))
    return (out / max(1e-6, float(np.max(np.abs(out)))) * 0.8).astype(np.float32)


def synth_cricket_chorus(sec, sr=SR, rng=None, voices=5, temp_c=20.0, carrier_hz=2300.0,
                         syllables=8, syl_ms=17.0, gap_ms=2.0):
    """Cricket chorus: each chirp is N amplitude-ramped pure-tone syllables; chirp rate follows temperature.

    Rate = (deg F - 40) / 15 chirps per second (Dolbear's law).
    shortcut: Dolbear holds well only for the snowy tree cricket (about 13-30 C); other species need their own
    rate and carrier, so pass carrier_hz / syllables for them.
    """
    rng = rng or np.random.default_rng(1001)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    rate0 = max(0.3, (temp_c * 9.0 / 5.0 + 32.0 - 40.0) / 15.0)
    syl_n, gap_n = int(syl_ms / 1000 * sr), int(gap_ms / 1000 * sr)
    t = np.arange(syl_n) / sr
    ramp = np.sin(np.pi * np.arange(syl_n) / syl_n) ** 2
    for _ in range(int(voices)):
        f = carrier_hz * rng.uniform(0.94, 1.06)
        syl = ramp * np.sin(2 * np.pi * f * t)
        chirp = np.concatenate([np.concatenate([syl, np.zeros(gap_n)]) for _ in range(int(syllables))])
        period = sr / (rate0 * rng.uniform(0.93, 1.07))
        pos = rng.uniform(0, period)
        while pos + len(chirp) < n:
            i0 = int(pos)
            out[i0:i0 + len(chirp)] += chirp * float(rng.uniform(0.6, 1.0)) * 0.3
            pos += period * rng.uniform(0.97, 1.03)
    return out


def synth_bird_chorus(sec, sr=SR, rng=None, species=5, f_lo=1500.0, f_hi=7500.0, event_rate=0.5, dawn_s=0.0,
                      mod_rate_hz=24.0, mod_depth_hz=22.0, aspiration_gain=0.025, echo_ms=38.0, echo_db=-12.0, echo_lp_hz=3200.0):
    """Several species, each in its own log-spaced frequency band (acoustic niche partitioning, Krause).

    dawn_s > 0 ramps the whole chorus in over that many seconds, like a dawn chorus building.
    The call keys (mod_*, aspiration_gain, echo_*) go to every species' calls; see synth_fm_chirp_cluster.
    """
    rng = rng or np.random.default_rng(1103)
    n = int(sec * sr)
    edges = np.geomspace(f_lo, f_hi, int(species) + 1)
    out = np.zeros(n, dtype=np.float32)
    for i in range(int(species)):
        sub = np.random.default_rng(int(rng.integers(1 << 31)))
        out += synth_fm_chirp_cluster(sec, sr, sub, f0_low=float(edges[i] * 1.04), f0_high=float(edges[i + 1] / 1.04),
                                      event_rate=event_rate * float(rng.uniform(0.6, 1.4)), mod_rate_hz=mod_rate_hz,
                                      mod_depth_hz=mod_depth_hz, aspiration_gain=aspiration_gain, echo_ms=echo_ms,
                                      echo_db=echo_db, echo_lp_hz=echo_lp_hz)
    if dawn_s > 0:
        x = np.clip(np.arange(n) / sr / dawn_s, 0.0, 1.0)
        out *= (0.15 + 0.85 * x * x * (3 - 2 * x)).astype(np.float32)
    return out / max(1, species) ** 0.5


def _bout_starts(sec, rng, per_min, first_s=None, min_gap_s=2.0):
    """Start times (s) of calls that come about `per_min` times a minute, never closer than min_gap_s."""
    mean_gap = 60.0 / max(0.05, per_min)
    t = float(first_s) if first_s is not None else float(rng.uniform(0.2, 0.6) * mean_gap)
    out = []
    while t < sec - 0.5:
        out.append(t)
        t += max(min_gap_s, mean_gap * float(rng.uniform(0.7, 1.3)))
    return out


def synth_voice_bouts(sec, sr=SR, rng=None, bouts_per_min=1.0, bout_s=(3.0, 6.0), f0_hz=100.0, f0_contour=(1.0, 1.0),
                      jitter=0.02, harmonics=30, rolloff=1.2, formants_hz=(), formant_weights=(), breath=0.0,
                      chop_hz=0.0, chop_depth=0.0, first_s=None):
    """Bouts of a pitched, formant-filtered voice: a harmonic stack on a gliding f0 with jitter, optional breath noise,
    optional formant resonators and optional pulsing. Animal calls, roars, humming crowds: all of it comes from the preset.

    f0_contour = (multiplier at the start, multiplier at the end) of each bout; formants_hz / formant_weights are the
    resonances (empty = unfiltered); chop_hz / chop_depth pulse the loudness. The peak of the whole layer is 0.5, so gain_db
    is relative to that.
    shortcut: one voice per bout; for a chorus raise bouts_per_min or stack two layers with different seeds.
    """
    rng = rng or np.random.default_rng(1301)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    sos = [signal.butter(2, [fc * 0.8, fc * 1.25], btype='bandpass', fs=sr, output='sos') for fc in formants_hz]
    w = list(formant_weights) + [1.0] * (len(sos) - len(formant_weights))
    for t0 in _bout_starts(sec, rng, bouts_per_min, first_s, min_gap_s=float(bout_s[1]) + 2.0):
        m = min(int(rng.uniform(*bout_s) * sr), n - int(t0 * sr))
        if m < sr // 4:
            continue
        x = np.arange(m) / m
        jit = signal.sosfilt(signal.butter(1, 12.0, fs=sr, output='sos'), rng.standard_normal(m)) * jitter
        f0 = f0_hz * (f0_contour[0] + (f0_contour[1] - f0_contour[0]) * x) * (1.0 + jit)
        phase = 2 * np.pi * np.cumsum(f0) / sr
        top = int(min(harmonics, 0.45 * sr / f0_hz))
        src = sum(np.sin(h * phase) / h ** rolloff for h in range(1, top + 1)) + breath * 0.25 * rng.standard_normal(m)
        voiced = sum(wi * signal.sosfilt(s, src) for wi, s in zip(w, sos)) if sos else src
        pulse = 1.0 - chop_depth + chop_depth * (0.5 + 0.5 * np.sin(2 * np.pi * chop_hz * np.arange(m) / sr)) if chop_hz else 1.0
        seg = voiced * np.sin(np.pi * x) ** 0.8 * pulse
        seg /= max(1e-9, np.abs(seg).max())
        i0 = int(t0 * sr)
        out[i0:i0 + m] += seg.astype(np.float32)
    return out * 0.5 / max(1e-9, float(np.abs(out).max())) if out.any() else out


def synth_syllable_bouts(sec, sr=SR, rng=None, bouts_per_min=6.0, syl_per_bout=(3, 8), f_start_hz=3400.0, f_end_hz=1700.0,
                         spread=0.08, sweep_shape=0.8, syl_ms=(70.0, 170.0), gap_ms=(60.0, 160.0), harmonics=3,
                         vibrato_hz=0.0, vibrato_depth=0.0, saturation=1.6, noise=0.02, first_s=None):
    """Bouts of short swept tonal syllables: whistles, squeaks, chirps, clicks of a tone. Each syllable glides from f_start_hz
    to f_end_hz (up or down) with optional vibrato, a few harmonics and soft saturation; bouts are Poisson in time.

    spread randomises the two end frequencies per syllable (fraction); sweep_shape < 1 front-loads the glide.
    The peak of the whole layer is 0.5, so gain_db is relative to that.
    shortcut: a call shape, not a species model; the preset carries the numbers, tune them by ear.
    """
    rng = rng or np.random.default_rng(1303)
    n = int(sec * sr)
    out = np.zeros(n, dtype=np.float32)
    for t0 in _bout_starts(sec, rng, bouts_per_min, first_s, min_gap_s=2.5):
        pos = int(t0 * sr)
        for _ in range(int(rng.integers(syl_per_bout[0], syl_per_bout[1] + 1))):
            m = int(rng.uniform(*syl_ms) / 1000 * sr)
            if pos + m >= n:
                break
            x = np.arange(m) / m
            a = f_start_hz * float(rng.uniform(1 - spread, 1 + spread))
            b = f_end_hz * float(rng.uniform(1 - spread, 1 + spread))
            f = a * (b / a) ** (x ** sweep_shape) * (1.0 + vibrato_depth * np.sin(2 * np.pi * vibrato_hz * x * m / sr))
            phase = 2 * np.pi * np.cumsum(f) / sr
            tone = sum(np.sin(h * phase) / h ** 1.5 for h in range(1, int(harmonics) + 1) if h * float(f.max()) < 0.45 * sr)
            seg = np.tanh(saturation * tone) * np.sin(np.pi * x) ** 0.6
            out[pos:pos + m] += (0.7 * seg + noise * rng.standard_normal(m) * np.sin(np.pi * x)).astype(np.float32)
            pos += m + int(rng.uniform(*gap_ms) / 1000 * sr)
    return out * 0.5 / max(1e-9, float(np.abs(out).max())) if out.any() else out


# ---------------------------------------------------------------------------------------------
# Primitive registry. ONE table decides what a layer can say: a layer's keys are the primitive's own parameters, and the
# defaults live in the function signatures only. To add a primitive: write the function above, add one line here.
# `python environment.py --primitives` prints every name, its parameters and defaults.
# ---------------------------------------------------------------------------------------------
def synth_model_layer(sec, sr=SR, rng=None, voices=None, free=None):
    """Any sound as data: a stack of voices (excitation -> resonator -> events), see sound_model.py laws. Rain on a roof, a frog
    chorus, a creaking door, boiling water: choose the parts and their numbers in the preset, not a recipe in code.
    `free` lists the parameters sound_fit.py may move to match a real recording; it does not change the render."""
    import sound_model
    rng = rng if rng is not None else np.random.default_rng(0)
    model = dict(seconds=float(sec), voices=voices or sound_model.DEFAULT_VOICES)
    return sound_model.render(model, sr, int(rng.integers(0, 2 ** 31 - 1))).astype(np.float32)


from env_engine.calls import synth_animal_call   # noqa: E402  any animal's call as data (env_engine/calls.py)
import texture  # noqa: E402  recordings, granular clouds, drones and the FDN space (texture.py, shared with sfx and vocals)


def _recordings(files, sr):
    if not files:
        raise ValueError('a recorded layer needs "files" (sounds/ambience/<environment>/<file>.wav)')
    return [texture.load(p, sr) for p in files]


def synth_recorded_bed(sec, sr=SR, rng=None, files=None, source='', licence='', url='', segment_s=(4.0, 9.0), crossfade_s=1.5):
    """A recorded ambience as an endless stereo bed: random segments of the files joined with equal-power crossfades, no
    segment twice in a row, so a short take never loops audibly (texture.TextureStream). Keeps the recording's stereo;
    source and licence are required. segment_s and crossfade_s are starting values."""
    return texture.shuffle_bed(_recordings(files, sr), sec, sr, rng, segment_s=segment_s, crossfade_s=crossfade_s)


def synth_recorded_events(sec, sr=SR, rng=None, files=None, source='', licence='', url='', rate_per_min=6.0,
                          level_range_db=(-6.0, 0.0), varispeed_cents=(-100.0, 100.0), pan=(-0.9, 0.9), distance_m=(5.0, 40.0),
                          min_gap_s=0.5, temp_c=None, rh=None):
    """Recorded one-shots (a call, a branch, a distant bell) scattered at Poisson times, each with its own level, varispeed,
    side and distance (1/r and ISO 9613-1 air). Starting values: 6 a minute, +-1 semitone, 5-40 m."""
    return texture.scatter(_recordings(files, sr), sec, sr, rng, rate_per_min=rate_per_min, level_range_db=level_range_db,
                           varispeed_cents=varispeed_cents, pan=pan, distance_m=distance_m, min_gap_s=min_gap_s,
                           temp_c=temp_c, rh=rh)


def synth_granular_texture(sec, sr=SR, rng=None, files=None, source='', licence='', url='', band_hz=(400.0, 6000.0),
                           grain_ms=(40.0, 120.0), density_hz=30.0, pitch_semitones=(0.0,), jitter_cents=8.0, scan=0.25,
                           position_jitter_s=0.4, spread=0.8, reverse=0.0):
    """An asynchronous granular cloud of a recording (files) or, without one, of band noise (band_hz): a shimmering air,
    a frozen choir, a halo. Grains 10-100 ms are the documented range (Roads; Truax); the rest are starting values."""
    rng = rng if rng is not None else np.random.default_rng(0)
    if files:
        src = np.concatenate([r.mean(axis=1) for r in _recordings(files, sr)])
    else:
        src = texture.band_noise(max(float(sec), 8.0), sr, rng, tuple(band_hz))
    return texture.granulate(src, sec, sr, rng, grain_ms=tuple(grain_ms) if isinstance(grain_ms, list) else grain_ms,
                             density_hz=density_hz, pitch_semitones=pitch_semitones, jitter_cents=jitter_cents, scan=scan,
                             position_jitter_s=position_jitter_s, spread=spread, reverse=reverse)


def synth_drone_pad(sec, sr=SR, rng=None, root_hz=110.0, ratios=(1.0, 1.5, 2.0, 3.0), voices=3, detune_cents=7.0, harmonics=6,
                    tilt_db_oct=-9.0, breathe_hz=(0.03, 0.12), breathe_depth=0.6, drift_cents=4.0, spread=0.7):
    """Sustained, breathing partials (ratios of root_hz, each sung by detuned voices with their own slow swell and
    drift): the held layer of an ethereal bed. Every default is a starting value."""
    return texture.drone(sec, sr, rng, root_hz=root_hz, ratios=ratios, voices=voices, detune_cents=detune_cents,
                         harmonics=harmonics, tilt_db_oct=tilt_db_oct, breathe_hz=tuple(breathe_hz),
                         breathe_depth=breathe_depth, drift_cents=drift_cents, spread=spread)


def synth_sfx_hits(sec, sr=SR, rng=None, hits=None, sfx='', t0_s=0.0):
    """One-hit effects at set times of the environment's own clock: thunder at 0:42, a branch crack at 1:10. `hits` is
    [{"at_s": seconds, "sfx": an sfx preset (else the layer's `sfx`), "seconds": length (default 3), "gain_db": 0}, ...];
    each is rendered by the sfx engine (sfx.make, its hit seed drawn from the layer's own random stream) and placed
    where it falls in this render, so a preview that starts at `t0_s` hears a hit already sounding from its middle."""
    import sfx as _sfx
    rng = np.random.default_rng(0) if rng is None else rng
    n = int(round(sec * sr))
    out = np.zeros(n, np.float32)
    for k, hit in enumerate(hits or []):
        seed = int(rng.integers(1 << 30))                          # drawn for every hit, so a hit's take does not depend on t0
        at = float(hit.get('at_s', 0.0)) - float(t0_s)
        dur = float(hit.get('seconds', 3.0))
        if at >= sec or at + dur <= 0:
            continue
        name = hit.get('sfx') or sfx
        x, _, _ = _sfx.make(name, seconds=dur, sr=sr, seed=seed)
        x = np.asarray(x, np.float32) * np.float32(10.0 ** (float(hit.get('gain_db', 0.0)) / 20.0))
        i0 = int(round(at * sr))
        a = max(0, -i0)
        b = min(len(x), n - i0)
        if b > a:
            out[i0 + a:i0 + b] += x[a:b]
    return out


SFX_HIT_KEYS = {'at_s', 'sfx', 'seconds', 'gain_db'}


PRIMITIVES = {
    'animal_call': synth_animal_call,
    'noise_bed': synth_noise_bed, 'resonant_gust': synth_resonant_gust, 'fm_chirp_cluster': synth_fm_chirp_cluster,
    'impulse_cluster': synth_impulse_cluster, 'stridulation_bed': synth_stridulation_bed, 'water_flow': synth_water_flow,
    'formant_babble': synth_formant_babble, 'doppler_sweep': synth_doppler_sweep, 'rain_physical': synth_rain,
    'cricket_chorus': synth_cricket_chorus, 'bird_chorus': synth_bird_chorus, 'voice_bouts': synth_voice_bouts,
    'syllable_bouts': synth_syllable_bouts, 'model_layer': synth_model_layer,
    'recorded_bed': synth_recorded_bed, 'recorded_events': synth_recorded_events,
    'granular_texture': synth_granular_texture, 'drone_pad': synth_drone_pad, 'sfx_hits': synth_sfx_hits,
}
RECORDED = ('recorded_bed', 'recorded_events', 'granular_texture')   # primitives that read files (source and licence required)
STEREO = ('recorded_bed', 'recorded_events', 'granular_texture', 'drone_pad')   # primitives that return (n, 2)
ALIASES = {   # older names that still work
    'canopy_birds': 'fm_chirp_cluster', 'tropical_birds': 'fm_chirp_cluster', 'birds': 'fm_chirp_cluster',
    'birdsong': 'fm_chirp_cluster', 'rain_drops': 'impulse_cluster', 'rain': 'impulse_cluster', 'water_drip': 'impulse_cluster',
    'footsteps': 'impulse_cluster', 'clatter': 'impulse_cluster', 'insects': 'stridulation_bed', 'cicadas': 'stridulation_bed',
    'crickets': 'stridulation_bed', 'water_surf': 'water_flow', 'waves': 'water_flow', 'river': 'water_flow',
    'waterfall': 'water_flow', 'gust': 'resonant_gust', 'howling_wind': 'resonant_gust', 'sand_drift': 'resonant_gust',
    'crowd': 'formant_babble', 'babble': 'formant_babble', 'bazaar': 'formant_babble', 'chatter': 'formant_babble',
    'car_pass': 'doppler_sweep', 'traffic_pass': 'doppler_sweep', 'siren': 'doppler_sweep',
}
# keys the renderer itself reads from a layer (the rest must be the primitive's own parameters)
LAYER_KEYS = {'name', 'primitive', 'type', 'kind', 'gain_db', 'gain_curve', 'spatial', 'decorrelate', 'decorrelate_radius',
              'trajectory', 'pan', 'normalize', 'diffuse', 'atmosphere', 'physical', 'species', 'space', 'width', 'follow',
              'start_s', 'end_s', 'fade_s'}
# a layer's window on the environment's own clock: it sounds from start_s to end_s (seconds; either may be left out),
# rising and falling over fade_s (default 2 s, an equal-power fade); a layer without them sounds the whole time
WINDOW_DEFAULT_FADE_S = 2.0
BLENDING_KEYS = {'high_pass_hz', 'vocal_pocket_notch_hz', 'vocal_pocket_notch_db', 'target_lufs', 'overall_gain_db', 'space'}
KINDS = ('bed', 'spot')         # bed: steady, wide, nothing recognisable in it. spot: an event with a place of its own
EVENT_PRIMITIVES = {'sfx_hits', 'animal_call', 'fm_chirp_cluster', 'impulse_cluster', 'cricket_chorus', 'bird_chorus', 'voice_bouts', 'syllable_bouts',
                    'doppler_sweep', 'recorded_events'}
EVENT_RADIUS = 0.86             # allpass radius for decorrelating spots / event primitives: short ring, so syllables stay clean
BED_RADIUS = 0.985


def _params(fn):
    return [p for p in inspect.signature(fn).parameters if p not in ('sec', 'sr', 'rng', 't0_s')]


def _window_gain(lyr, t):
    """The layer's window (start_s, end_s, fade_s) as a gain at times `t` on the environment's clock, or None."""
    s0, s1 = lyr.get('start_s'), lyr.get('end_s')
    if s0 is None and s1 is None:
        return None
    fade = max(1e-3, float(lyr.get('fade_s', WINDOW_DEFAULT_FADE_S)))
    g = np.ones(len(t), np.float64)
    if s0 is not None:
        g *= np.clip((t - float(s0)) / fade, 0.0, 1.0)
    if s1 is not None:
        g *= np.clip((float(s1) - t) / fade, 0.0, 1.0)
    return np.sin(0.5 * np.pi * g).astype(np.float32)          # equal power through each fade


def resolve_primitive(lyr):
    """Canonical primitive name of a layer, or None when its name is unknown."""
    prim = lyr.get('primitive') or lyr.get('type') or 'noise_bed'
    if prim in ('rain', 'rain_drops') and lyr.get('physical'):
        return 'rain_physical'
    if prim in ('crickets', 'insects') and lyr.get('species') == 'cricket':
        return 'cricket_chorus'
    return prim if prim in PRIMITIVES else ALIASES.get(prim)


def layer_problems(lyr, source=None):
    """Plain-language problems of one layer: unknown primitive, keys no primitive reads, bad kind or gain_curve, a
    recording without its source, licence or file (`source` is the preset's file, to find files relative to it)."""
    prim = lyr.get('primitive') or lyr.get('type') or 'noise_bed'
    label = f'layer "{lyr.get("name", prim)}"'
    canon = resolve_primitive(lyr)
    if canon is None:
        return [f'{label}: unknown primitive "{prim}" (it would render as a pink noise bed). Valid: {", ".join(sorted(PRIMITIVES))}; '
                f'older names: {", ".join(sorted(ALIASES))}']
    out = []
    valid = set(_params(PRIMITIVES[canon])) | LAYER_KEYS
    bad = sorted(k for k in lyr if k not in valid)
    if bad:
        out.append(f'{label} ({canon}): key(s) {bad} are never read. Valid keys: {", ".join(sorted(valid))}')
    if canon == 'animal_call':
        from env_engine import calls
        out += [f'{label}: {p}' for p in calls.problems({k: lyr[k] for k in ('call', 'elements', 'sequence') if k in lyr})]
    if canon == 'model_layer':
        import sound_model
        out += [f'{label}: {p}' for p in sound_model.problems(dict(seconds=1.0, voices=lyr.get('voices') or sound_model.DEFAULT_VOICES))]
    if canon in RECORDED and (canon != 'granular_texture' or lyr.get('files')):
        files = lyr.get('files')
        out += texture.provenance_problems(label, files, lyr.get('source'), lyr.get('licence'),
                                           texture.resolve(files if isinstance(files, list) else [], source))
    if lyr.get('space') is not None:
        out += texture.space_problems(lyr['space'], f'{label}.space')
    if lyr.get('width') is not None and not (isinstance(lyr['width'], (int, float)) and 0.0 <= lyr['width'] <= 2.0):
        out.append(f'{label}.width: a number from 0 (mono) to 2 (wider than recorded); 1 keeps the stereo as it is')
    if 'kind' in lyr and lyr['kind'] not in KINDS:
        out.append(f'{label}: kind "{lyr["kind"]}" must be one of {KINDS}')
    for k in ('start_s', 'end_s', 'fade_s'):
        v = lyr.get(k)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0):
            out.append(f'{label}.{k}: seconds, 0 or more')
    if isinstance(lyr.get('start_s'), (int, float)) and isinstance(lyr.get('end_s'), (int, float)) and lyr['end_s'] <= lyr['start_s']:
        out.append(f'{label}: end_s ({lyr["end_s"]}) must be after start_s ({lyr["start_s"]})')
    if canon == 'sfx_hits':
        hits = lyr.get('hits')
        if not isinstance(hits, list) or not hits:
            out.append(f'{label}: hits is a list of {{"at_s", "sfx", "seconds", "gain_db"}}, one per hit')
        else:
            import presets as _presets
            import sfx as _sfx
            for j, h in enumerate(hits):
                if not isinstance(h, dict):
                    out.append(f'{label}.hits[{j}]: an object'); continue
                bad_h = sorted(set(h) - SFX_HIT_KEYS)
                if bad_h:
                    out.append(f'{label}.hits[{j}]: unknown key(s) {bad_h} (known: {", ".join(sorted(SFX_HIT_KEYS))})')
                nm = h.get('sfx') or lyr.get('sfx')
                if not nm:
                    out.append(f'{label}.hits[{j}]: no "sfx" (on the hit or the layer)')
                elif _presets.find_sfx(nm) is None and nm not in _sfx.GENERATORS:
                    out.append(f'{label}.hits[{j}]: no sfx preset "{nm}"')
                if not isinstance(h.get('at_s', 0), (int, float)) or h.get('at_s', 0) < 0:
                    out.append(f'{label}.hits[{j}].at_s: seconds, 0 or more')
                if not (0.05 <= float(h.get('seconds', 3.0) if isinstance(h.get('seconds', 3.0), (int, float)) else -1) <= 60):
                    out.append(f'{label}.hits[{j}].seconds: 0.05 to 60')
    gc = lyr.get('gain_curve')
    if gc is not None:
        ok = isinstance(gc, list) and len(gc) >= 2 and all(isinstance(p, (list, tuple)) and len(p) == 2 for p in gc) \
            and all(gc[i][0] < gc[i + 1][0] for i in range(len(gc) - 1))
        if not ok:
            out.append(f'{label}: gain_curve must be [[seconds, dB], ...] with rising seconds, at least two points')
    return out


LEGACY_NAMES = ('rain', 'rain_drops', 'water_drip', 'birdsong', 'birds', 'crickets', 'insects')   # old fixed-recipe names


def legacy_alias_warnings(cfg):
    """Layers that use an older fixed-recipe name. They still render (same keys, same sound); the named primitive
    is the one to write, because it exposes rate, surface and species. Never blocks."""
    out = []
    for lyr in cfg.get('layers', []):
        prim = lyr.get('primitive') or lyr.get('type')
        canon = resolve_primitive(lyr)
        if prim in LEGACY_NAMES and canon and canon != prim:
            hint = ' (rain_physical: rate_mm_h, surface water|solid|leaf)' if prim in ('rain', 'rain_drops') else ''
            out.append(f'layer "{lyr.get("name", prim)}": "{prim}" is an older name for {canon}; write primitive "{canon}"{hint}')
    return out


def preset_problems(cfg):
    """Every problem of an environment preset (a dict): its layers and its blending keys.

    A preset may also be a physical scene (`scene`, or `scene_layers`: a list of scenes mixed as one bed). Those go to
    phys_core for validation, and nothing is validated twice.
    """
    if cfg.get('schema'):                                    # a `biome/1` preset: its own validator owns every key
        import biome.schema as _bs
        return _bs.problems(cfg)
    if isinstance(cfg.get('scene'), dict):
        import phys_core.scene as _scene
        return [f'scene: {p}' for p in _scene.problems(cfg['scene'])]
    if cfg.get('scene_layers'):
        import phys_core.scene as _scene
        out = []
        for i, layer in enumerate(cfg['scene_layers']):
            out += [f'scene_layers[{i}]: {p}' for p in _scene.problems(layer.get('scene') or {})]
        return out
    out = []
    for lyr in cfg.get('layers', []):
        out += layer_problems(lyr, cfg.get('_source'))
    bad = sorted(k for k in cfg.get('blending', {}) if k not in BLENDING_KEYS)
    if bad:
        out.append(f'blending key(s) {bad} are never read. Valid: {", ".join(sorted(BLENDING_KEYS))}')
    if (cfg.get('blending') or {}).get('space') is not None:
        out += texture.space_problems(cfg['blending']['space'], 'blending.space')
    return out


def _complain(problems):
    """Project mode (presets.STRICT): a bad layer or key is an error. Otherwise print it and keep the old behaviour."""
    if not problems:
        return
    if presets.STRICT:
        raise ValueError('environment preset: ' + '; '.join(problems))
    for p in problems:
        print(f'[environment] WARNING {p}', file=sys.stderr)


def preset_is_bed(cfg):
    """True when an environment preset describes a place that keeps sounding (the bed the project gate asks for):
    a layer whose kind is 'bed', several physical scenes mixed as one bed (`scene_layers`), or one scene built from
    a continuous mechanism (flow, foliage, granular, rolling, gait, repeated impact). A one-shot scene is a spot.

    One owner for the rule: project_gate, the docs and any caller ask this instead of reading `layers` themselves."""
    if not isinstance(cfg, dict):
        return False
    if cfg.get('schema'):                                    # a biome is a bed when any generator is one (salience defaults to bed)
        return any(g.get('salience', 'bed') == 'bed' for g in cfg.get('generators', []))
    if cfg.get('scene') or cfg.get('scene_layers'):
        import env_engine.render as _env_render
        return _env_render.is_bed(cfg)
    for lyr in cfg.get('layers', []):
        kind = lyr.get('kind', 'spot' if resolve_primitive(lyr) in EVENT_PRIMITIVES else 'bed')
        if kind == 'bed':
            return True
    return False


def list_primitives():
    """Text table of every primitive: parameters with defaults, aliases, first line of its doc."""
    lines = []
    for name, fn in sorted(PRIMITIVES.items()):
        alias = sorted(a for a, c in ALIASES.items() if c == name)
        sig = inspect.signature(fn).parameters
        params = ', '.join(f'{p}={sig[p].default!r}' for p in _params(fn))
        doc = (inspect.getdoc(fn) or '').splitlines()[0] if inspect.getdoc(fn) else ''
        lines.append(f'{name}' + (f'   (also: {", ".join(alias)})' if alias else '') + f'\n    {doc}\n    params: {params}')
    lines.append('\nlayer keys read by the renderer: ' + ', '.join(sorted(LAYER_KEYS)) + f'\nkind: {" | ".join(KINDS)}'
                 '   gain_curve: [[seconds, dB], ...]   decorrelate_radius: allpass radius (beds 0.985, spots/events 0.86)')
    return '\n'.join(lines)


def decorrelate(mono, sr=SR, seed=0, stages=32, f_lo=100.0, f_hi=16000.0, r_hi=0.985):
    """Mono -> (N, 2) with low inter-channel correlation, using cascaded allpass biquads on an ERB scale.

    Allpass keeps the magnitude spectrum, so the mono fold-down stays close in level (no Haas comb notches).
    Measured on white noise: L/R correlation ~0.35, mono sum ~-1.7 dB. High radii (r_hi) ring, so beds (rain wash, wind)
    keep 0.985 and event layers (calls, syllables, bubbles) use a lower r_hi such as 0.86 (see EVENT_RADIUS).
    """
    centres = auditory.erb_centres(f_lo, f_hi, stages)
    tables = []
    for ch in (0, 1):
        r = np.random.default_rng(seed * 2 + ch)
        sos = []
        for fc in centres:
            w = 2 * np.pi * float(fc) * r.uniform(0.9, 1.1) / sr
            rad = float(r.uniform(r_hi - 0.085, r_hi))
            c = -2.0 * rad * np.cos(w)
            sos.append([rad * rad, c, 1.0, 1.0, c, rad * rad])
        tables.append(np.array(sos))
    # kernels.sos_cascade is scipy's sosfilt with subnormal state flushed: a high-radius chain on a sparse layer
    # decays into subnormals, which made this one call most of an ambience render (4.6 of 5.2 s, amazon_rainforest)
    from phys_core import kernels
    return kernels.sos_cascade(np.asarray(mono, np.float64), tables).astype(np.float32)


def _pan_stereo(mono, pan_val):
    """Clean constant-power stereo panning (-1.0 left to +1.0 right)."""
    p = np.clip(float(pan_val), -1.0, 1.0)
    angle = (p + 1.0) * (np.pi / 4.0)
    return np.stack([mono * np.cos(angle), mono * np.sin(angle)], axis=1).astype(np.float32)


def _match_lufs(x, target_lufs, sr=SR):
    """Bring a bed to its preset's loudness target, measured, then guard the peak.

    The old conversion (10 ** (lufs / 20) * 0.5) treated LUFS as an RMS: it is not, so a preset that asked for
    -28 LUFS was never delivered at -28, and the error grew with the bed's spectrum. This measures with the
    same K-weighted meter the mixer uses and applies one scalar, so the bed's internal balance is untouched.
    """
    import dsp
    orig = np.asarray(x, dtype=np.float32)
    probe = orig
    if probe.size < int(0.5 * sr):                     # the meter needs half a second; the bed keeps its length
        probe = np.pad(probe, ((0, int(0.5 * sr) - probe.size), (0, 0)))
    try:
        cur = float(dsp.meter(sr).integrated_loudness(np.asarray(probe, dtype=np.float64)))
    except Exception:
        return orig                                    # a bed too short or silent to meter: leave it as rendered
    if not np.isfinite(cur) or cur < -60.0:
        return orig
    y = orig * np.float32(10.0 ** ((float(target_lufs) - cur) / 20.0))
    peak = float(np.abs(y).max())
    if peak > 0.89:                                     # about -1 dBFS sample peak: the master owns the ceiling
        y = y * np.float32(0.89 / peak)
    return y.astype(np.float32)


def render_environment_parts(name_or_dict, duration_s=30.0, sr=SR, seed=42, context=None):
    """{part name: dict(audio=(n, 2), placed=bool, spatial=dict, kind=str)} for an environment preset.

    The same sounds `render_environment_preset` mixes into one bed, kept apart: a `layers` preset gives one part per
    layer, `scene_layers` one per scene, a single `scene` one part, and a `biome/1` preset one per source (which is
    what its bed sums). `placed` says whether the audio already carries its own pan and width: a layer or a scene does
    (False is not used here), so a remix must not pan it again; a part that is mono and unplaced would say False and
    carry its own `spatial` place.

    The bed's shaping is applied to each part when it is linear (high-pass, vocal notch, overall gain), so summing the
    parts gives the bed. A `target_lufs` match measures the whole and stays on the bed: with one, the parts are the
    layers before that match and `target_lufs_bed_only` says so.
    """
    if isinstance(name_or_dict, dict):
        cfg = name_or_dict
        label = str(cfg.get('name') or 'environment')
    else:
        cfg = presets.find_environment(name_or_dict)
        label = str(name_or_dict)
        if not cfg:
            raise ValueError(f'unknown environment "{name_or_dict}"; known: {", ".join(sorted(presets.load("environments")))}')
    ctx = context or {}
    out = {}
    if cfg.get('schema'):                                  # a biome: one part per source
        import biome.engine as _biome
        b = _biome.Biome(cfg, sr=sr, seed=seed, score=ctx.get('score'), direction=ctx.get('direction'),
                         t0_s=float(ctx.get('t0_s', 0.0)))
        for name, audio in b.render_parts(duration_s).items():
            out[str(name)] = dict(audio=np.asarray(audio, np.float32), placed=True, kind='biome', spatial={})
        for r in b.report():                                # where each source sits: metadata, not a second pan
            if r.get('name') in out:
                out[r['name']]['spatial'] = {k: r[k] for k in ('azimuth', 'elevation', 'distance_m') if r.get(k) is not None}
        return out
    import env_engine.render as _env_render
    if isinstance(cfg.get('scene'), dict):
        return {str(cfg.get('name') or label): dict(audio=_env_render.render_preset(cfg, duration_s=duration_s, sr=sr, seed=seed),
                                                    placed=True, kind='scene', spatial={})}
    if _env_render.has_scene_layers(cfg):
        n = int(round(float(duration_s) * sr))
        for i, layer in enumerate(cfg['scene_layers']):
            st = _env_render.render_scene_layer(layer.get('scene') or {}, duration_s, sr, seed + 101 * i, layer)
            if len(st) < n:
                st = np.pad(st, ((0, n - len(st)), (0, 0)))
            sp = dict(layer.get('spatial') or {})
            out[str(layer.get('name') or f'scene_{i + 1}')] = dict(audio=np.asarray(st[:n], np.float32), placed=True,
                                                                  kind='scene_layer', spatial=sp)
        return out
    # the bed's own shaping is applied to each layer as well: the high-pass, the notch and the overall gain are
    # linear, so the parts still sum to the bed. A `target_lufs` match is a measurement of the whole and is left to
    # the bed; with one, the parts are the layers before that match and `gain_applied` is 1.0.
    one = (cfg.get('blending') or {}).get('target_lufs') is not None
    for name, audio in _layer_parts(cfg, duration_s, sr, seed, t0_s=float(ctx.get('t0_s', 0.0))).items():
        lyr = next((l for l in (cfg.get('layers') or [])
                    if str(l.get('name') or l.get('primitive') or l.get('type')) == name), {})
        y = np.asarray(audio, np.float32)
        if not one:
            y = _blend(cfg, y.astype(np.float64), sr).astype(np.float32)
        out[name] = dict(audio=y, placed=True, kind='layer', spatial=dict(lyr.get('spatial') or {}),
                         target_lufs_bed_only=bool(one))
    return out


def _layer_stereo(lyr, cfg, sr=SR, rng=None, n=None, duration_s=30.0, t0_s=0.0, clock_seed=None):
    y = _layer_stereo_body(lyr, cfg, sr, rng, n, duration_s, t0_s, clock_seed)
    w = _window_gain(lyr, float(t0_s) + np.arange(len(y)) / sr)
    return y if w is None else (y * w[:, None]).astype(np.float32)


def _layer_stereo_body(lyr, cfg, sr=SR, rng=None, n=None, duration_s=30.0, t0_s=0.0, clock_seed=None):
    """One layer of a `layers` environment preset as a stereo layer.

    This is the body every part shares: `render_environment_preset` sums the parts, and
    `render_environment_parts` hands them over one by one so a layer can be a stem of its own.
    The preset's `blending` and `target_lufs` are applied to the bed, not here (a loudness match
    is a measurement of the whole, not of each layer).
    """
    rng = np.random.default_rng(0) if rng is None else rng
    n = int(duration_s * sr) if n is None else int(n)
    prim = lyr.get('primitive') or lyr.get('type', 'noise_bed')
    _complain(layer_problems(lyr, cfg.get('_source')))   # project mode stops here; legacy mode prints and carries on
    canon = resolve_primitive(lyr) or 'noise_bed'
    fn = PRIMITIVES[canon]
    gain_db = float(lyr.get('gain_db', -18.0))
    gain_lin = 10.0 ** (gain_db / 20.0)

    kw = {k: lyr[k] for k in _params(fn) if k in lyr and not (k == 'species' and canon != 'bird_chorus')}
    if canon == 'animal_call' and kw.get('call'):       # the layer's own keys over the named calls preset
        from env_engine import calls
        kw = calls.resolve(kw['call'], kw)
    if canon in ('cricket_chorus', 'animal_call') and 'temp_c' not in kw:   # cold-blooded callers follow the air
        kw['temp_c'] = float((lyr.get('atmosphere') or cfg.get('atmosphere') or {}).get('temp_c', 20.0))
    if canon == 'recorded_events':                      # each event's own distance goes through the preset's air
        atm0 = lyr.get('atmosphere') or cfg.get('atmosphere') or {}
        kw.setdefault('temp_c', _opt(atm0.get('temp_c')))
        kw.setdefault('rh', _opt(atm0.get('rh')))
    if canon in RECORDED and kw.get('files'):
        kw['files'] = texture.resolve(kw['files'], cfg.get('_source'))
    prng = rng
    if 't0_s' in inspect.signature(fn).parameters:      # a primitive placed on the clock (sfx_hits) hears where it starts,
        kw['t0_s'] = float(t0_s)                        # and draws from a stream of its own, so a hit is the same take
        if clock_seed is not None:                      # whatever the render's start and length
            prng = np.random.default_rng(list(clock_seed))
    mono = fn(duration_s, sr, prng, **kw)
    if np.ndim(mono) == 2:                 # a recording, a cloud or a drone: already stereo
        return _stereo_layer(mono, lyr, cfg, canon, sr, n, gain_lin, t0_s)
    if len(mono) != n:                     # a primitive's own rounding can land 1 sample off duration_s*sr
        mono = np.pad(mono, (0, n - len(mono))) if len(mono) < n else mono[:n]

    # new physical primitives are brought to a common RMS first, so gain_db means the same for each of them.
    # Every bed primitive is on this scale now (a cicada layer and an air layer used to sit on different axes).
    # `normalize: "none"` is the explicit opt-out for a layer whose own level is the point.
    do_norm = (canon in NORMALIZED or bool(lyr.get('physical')) or lyr.get('species') == 'cricket'
               or bool(lyr.get('turbulence')))
    nrm = lyr.get('normalize')
    if isinstance(nrm, str):
        do_norm = nrm.strip().lower() not in ('none', 'off', 'raw')
    elif isinstance(nrm, bool):
        do_norm = nrm
    if do_norm:
        mono = mono / max(1e-9, float(np.sqrt(np.mean(mono ** 2)))) * 0.1
    mono *= gain_lin
    gc = lyr.get('gain_curve')             # [[seconds, dB], ...]: the layer's level over time, on top of gain_db
    if gc:
        mono *= (10.0 ** (_curve_db(gc, float(t0_s) + np.arange(len(mono)) / sr) / 20.0)).astype(mono.dtype)
    
    # Distance air absorption (physics-based high frequency attenuation)
    sp = lyr.get('spatial', {})
    dist = max(0.5, float(sp.get('distance', 2.0)))
    atm = lyr.get('atmosphere') or cfg.get('atmosphere')   # {"temp_c": 20, "rh": 50} -> real ISO 9613-1
    if atm and dist > 1.0:
        mono = airabs.apply(mono, dist - 1.0, temp_c=_opt(atm.get('temp_c')), rh=_opt(atm.get('rh')), sr=sr)
    elif dist > 2.0:
        cutoff = max(3200.0, min(sr * 0.45, 22000.0 / (1.0 + 0.35 * (dist - 2.0))))
        sos_air = signal.butter(1, cutoff, btype='lowpass', fs=sr, output='sos')
        mono = signal.sosfilt(sos_air, mono).astype(np.float32)

    # 3D Spatial Pan & Distribution (a path's distance also rides the level: the pass swells at its closest point)
    traj = lyr.get('trajectory')
    follow = lyr.get('follow')          # a layer name: this layer rides that layer's path (the wing air rides its bird)
    dec = float(np.clip(float(lyr.get('decorrelate', 0.0)), 0.0, 1.0))
    if dec > 0 and not traj:
        p = np.sin(np.radians(float(sp['azimuth']))) if 'azimuth' in sp else float(lyr.get('pan', 0.0))
        ang = (np.clip(p, -1.0, 1.0) + 1.0) * (np.pi / 4.0)
        spot = lyr.get('kind', 'spot' if canon in EVENT_PRIMITIVES else 'bed') == 'spot'
        r_hi = float(lyr.get('decorrelate_radius', EVENT_RADIUS if spot else BED_RADIUS))
        wide = decorrelate(mono, sr, seed=int(rng.integers(1 << 20)), r_hi=r_hi) * np.array([np.cos(ang), np.sin(ang)], np.float32)
        stereo_layer = dec * wide + (1.0 - dec) * _pan_stereo(mono, p)
    elif traj:
        # A pass-by is one straight line in Cartesian metres: azimuth, elevation and the r(t) level (loudest at the
        # closest point) all come from that same line, so pan, height and swell agree. The pitch bend is NOT done
        # here: one master only. The mixer or the ambisonic bus bends pitch from the same path (trajectory.py /
        # binaural.py); a second doppler effect on top would bend it twice.
        if traj.get('mode') == 'line_cartesian':
            _a = np.array(traj.get('from_xyz') or [0.0, float(sp.get('distance', 2.0)), 0.0], dtype=float)
            _b = np.array(traj.get('to_xyz') or _a, dtype=float)
            _m = min(len(mono), n)
            _f = np.clip(np.arange(_m) / max(1.0, n - 1.0), 0.0, 1.0)
            _line = _a[None, :] + _f[:, None] * (_b - _a)[None, :]
            _r = np.maximum(np.linalg.norm(_line, axis=1), 0.2)
            _az = np.degrees(np.arctan2(_line[:, 0], _line[:, 1]))
            _el = np.degrees(np.arcsin(np.clip(_line[:, 2] / _r, -1.0, 1.0)))
            _gain = (np.maximum(_r.min(), 1.0) / np.maximum(_r, 1.0)).astype(np.float32)
            _pan = np.clip(np.sin(np.radians(_az)), -1.0, 1.0)
            _ang = (_pan + 1.0) * (np.pi / 4.0)
            _st = np.zeros((n, 2), np.float32)
            _st[:_m, 0] = mono[:_m] * np.cos(_ang) * _gain
            _st[:_m, 1] = mono[:_m] * np.sin(_ang) * _gain
            if traj.get('elevation_pan') and _m:
                _st *= (0.85 + 0.15 * np.clip(np.sin(np.radians(_el)), 0.0, 1.0))[:, None].astype(np.float32)
            stereo_layer = _st
        else:
            az0 = float(traj.get('start_azimuth', -60.0))
            az1 = float(traj.get('end_azimuth', 60.0))
            pan_curve = np.linspace(np.sin(np.radians(az0)), np.sin(np.radians(az1)), n)
            angle = (pan_curve + 1.0) * (np.pi / 4.0)
            stereo_layer = np.stack([mono * np.cos(angle), mono * np.sin(angle)], axis=1)
    elif lyr.get('diffuse', False) or prim in ('rain_drops', 'rain'):
        # Ambient diffuse scatter across stereo field
        pan_r = rng.uniform(-0.85, 0.85, n)
        angle = (pan_r + 1.0) * (np.pi / 4.0)
        stereo_layer = np.stack([mono * np.cos(angle), mono * np.sin(angle)], axis=1)
    elif sp:
        az = float(sp.get('azimuth', 0.0))
        stereo_layer = _pan_stereo(mono, np.sin(np.radians(az)))
    else:
        pan_val = float(lyr.get('pan', 0.0))
        stereo_layer = _pan_stereo(mono, pan_val)
    if lyr.get('space'):
        stereo_layer = texture.space(stereo_layer, sr, lyr['space'])
    return stereo_layer


def _stereo_layer(x, lyr, cfg, canon, sr, n, gain_lin, t0_s=0.0):
    """A layer whose primitive is stereo (a recording, a granular cloud, a drone): its own stereo is kept; level,
    gain_curve, distance air, width (mid/side: 0 mono, 1 as recorded) and a balance toward `pan` / spatial.azimuth.
    A recording already holds its room, so it gets no space unless the layer asks for one."""
    x = np.asarray(x, np.float32)
    x = np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n]
    nrm = lyr.get('normalize')
    do_norm = canon in NORMALIZED if nrm is None else (nrm.strip().lower() not in ('none', 'off', 'raw')
                                                       if isinstance(nrm, str) else bool(nrm))
    if do_norm:
        x = x / max(1e-9, float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))) * 0.1
    x = x * gain_lin
    gc = lyr.get('gain_curve')
    if gc:
        x *= (10.0 ** (_curve_db(gc, float(t0_s) + np.arange(n) / sr) / 20.0)).astype(np.float32)[:, None]
    sp = lyr.get('spatial', {}) or {}
    dist = max(0.5, float(sp.get('distance', 1.0)))
    atm = lyr.get('atmosphere') or cfg.get('atmosphere')
    if dist > 1.0 and canon != 'recorded_events':      # events carry their own distances
        x = airabs.apply(x, dist - 1.0, temp_c=_opt((atm or {}).get('temp_c')), rh=_opt((atm or {}).get('rh')), sr=sr)
    w = float(lyr.get('width', 1.0))
    if w != 1.0:
        mid, side = 0.5 * (x[:, 0] + x[:, 1]), 0.5 * (x[:, 0] - x[:, 1]) * w
        x = np.stack([mid + side, mid - side], axis=1)
    p = np.sin(np.radians(float(sp['azimuth']))) if 'azimuth' in sp else float(lyr.get('pan', 0.0))
    if p:                                  # balance: the far side falls, the near side stays (equal power at the centre)
        a = (np.clip(p, -1.0, 1.0) + 1.0) * np.pi / 4.0
        x = x * (np.array([np.cos(a), np.sin(a)], np.float32) * np.sqrt(2.0)).clip(0.0, 1.0)
    if lyr.get('space'):
        x = texture.space(x, sr, lyr['space'])
    return x.astype(np.float32)


def _layer_parts(cfg, duration_s=30.0, sr=SR, seed=42, n=None, t0_s=0.0):
    """{part name: stereo layer} for a `layers` environment preset, in the preset's order.

    A part is named after its layer (`name`, else its primitive), numbered when two layers would
    collide, so the stems a project exports are stable across renders.
    """
    n = int(duration_s * sr) if n is None else int(n)
    rng = np.random.default_rng(seed)
    layers = cfg.get('layers') or []
    by_name = post = {}
    for lyr in layers:                     # a layer that `follow`s another rides its path; resolve it before rendering
        if lyr.get('follow'):
            post.setdefault('follow', []).append(lyr)
        else:
            by_name[str(lyr.get('name') or lyr.get('primitive') or '')] = lyr
    out = {}
    for i, lyr in enumerate(layers):
        base = str(lyr.get('name') or lyr.get('primitive') or lyr.get('type') or f'layer{i + 1}')
        seen, k = base, 1
        while seen in out:
            k += 1
            seen = f'{base}_{k}'
        if lyr.get('follow'):
            target = by_name.get(str(lyr['follow']))
            if target is None:
                raise ValueError(f'layer "{base}" follows "{lyr["follow"]}", which is not a layer of this preset')
            lyr = dict(lyr)                # the wing air takes its bird's spatial place and path
            lyr['spatial'] = dict(target.get('spatial') or {})
            if target.get('trajectory'):
                lyr['trajectory'] = target['trajectory']
            lyr['follow'] = None           # resolved: the child never re-resolves against its own name
        out[seen] = _layer_stereo(lyr, cfg, sr, rng, n, duration_s, t0_s, clock_seed=(int(seed) & 0xFFFFFFFF, i))
    return out


def _blend(cfg, x, sr=SR):
    """The preset's bed-level shaping: high-pass, vocal-pocket notch, then a loudness target or an overall gain.

    Linear, except for the loudness match (a measurement of the whole), so a part can be shaped with it too and still
    sum to the bed, which is what lets a layer be exported as its own stem.
    """
    if x.ndim != 2:
        raise ValueError('a bed is stereo')
    # Spectral unmasking according to preset's blending configuration
    blend = cfg.get('blending', {})
    hp_hz = float(blend.get('high_pass_hz', 0.0))
    if hp_hz > 20:
        x[:, 0] = _highpass(x[:, 0], hp_hz, sr)
        x[:, 1] = _highpass(x[:, 1], hp_hz, sr)
        
    notch_hz = float(blend.get('vocal_pocket_notch_hz', 0.0))
    if notch_hz > 100:
        notch_db = float(blend.get('vocal_pocket_notch_db', -3.5))
        b, a = signal.iirnotch(min(sr * 0.45, notch_hz), 3.0, fs=sr)
        g_notch = 10.0 ** (notch_db / 20.0)
        x[:, 0] = (1.0 - g_notch) * signal.lfilter(b, a, x[:, 0]) + g_notch * x[:, 0]
        x[:, 1] = (1.0 - g_notch) * signal.lfilter(b, a, x[:, 1]) + g_notch * x[:, 1]

    if blend.get('space'):                 # one shared space for the whole place: linear, so each part gets it too
        x = texture.space(x, sr, blend['space']).astype(np.float64)

    # Target loudness or gain scaling from preset
    target_lufs = blend.get('target_lufs')
    if target_lufs is not None:
        x = _match_lufs(x, float(target_lufs), sr)
    else:
        overall_db = float(blend.get('overall_gain_db', 0.0))
        x *= (10.0 ** (overall_db / 20.0))
    return x


def render_environment_preset(name_or_dict, duration_s=30.0, sr=SR, seed=42, context=None):
    """Renders any environmental soundscape preset driven entirely by JSON configuration.

    `context` ({"score", "direction", "t0_s"}) is what a biome's ecology reads of the piece; the layer and scene engines ignore it."""
    if isinstance(name_or_dict, dict):
        cfg = name_or_dict
    else:
        cfg = presets.find_environment(name_or_dict)
        if not cfg:
            preset_file = os.path.join(os.path.dirname(__file__), '..', 'references', 'data', 'presets', 'environments', f'{name_or_dict}.json')
            if os.path.exists(preset_file):
                with open(preset_file, 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            else:
                known = ', '.join(sorted(presets.load('environments')))
                raise ValueError(f'unknown environment "{name_or_dict}" (it would render as silence). Known: {known}')

    if cfg.get('schema'):                                # `biome/1`: the universal, medium-aware engine (scripts/biome)
        import biome.engine as _biome
        return _biome.render_preset(cfg, duration_s=duration_s, sr=sr, seed=seed, **{k: v for k, v in (context or {}).items() if k in ('score', 'direction', 't0_s')})

    import env_engine.render as _env_render           # the physical scene path; the layer path below is unchanged
    if isinstance(cfg.get('scene'), dict) or _env_render.has_scene_layers(cfg):
        return _env_render.render_preset(cfg, duration_s=duration_s, sr=sr, seed=seed)

    rng = np.random.default_rng(seed)
    n = int(duration_s * sr)
    out_stereo = np.zeros((n, 2), dtype=np.float32)
    
    parts = _layer_parts(cfg, duration_s, sr, seed, n, t0_s=float((context or {}).get('t0_s', 0.0)))
    for _part_name, _part in parts.items():      # the bed is the sum of its parts, in the preset's order
        out_stereo += _part
        
    return _blend(cfg, out_stereo, sr).astype(np.float32)


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('preset', nargs='?', help='Name of environment preset or path to JSON file')
    ap.add_argument('--primitives', action='store_true', help='List every primitive, its parameters and defaults, then exit')
    ap.add_argument('--call', help='Render one calls preset on its own (an animal_call layer), to hear it')
    ap.add_argument('--project', help='Project folder whose presets/ are read as well')
    ap.add_argument('--seconds', type=float, default=10.0, help='Duration in seconds')
    ap.add_argument('--out', default='environment_out.wav', help='Output WAV path')
    ap.add_argument('--parts', action='store_true',
                    help='List the layers, scenes or biome sources this preset is made of (the stems stage 4 exports)')
    args = ap.parse_args()
    if args.primitives:
        print(list_primitives())
        return
    if args.project:
        presets.add_project(args.project)
    if args.call:
        args.preset = dict(layers=[dict(name=args.call, primitive='animal_call', call=args.call, gain_db=-12.0, first_s=0.5)])
    if not args.preset:
        ap.error('give a preset name, --call <calls preset>, or --primitives')
    if args.parts:
        parts = render_environment_parts(args.preset, duration_s=args.seconds)
        print(f'{len(parts)} part(s) of "{args.preset}":')
        for name, p in parts.items():
            y = np.asarray(p['audio'], np.float64)
            rms = float(np.sqrt(np.mean(y ** 2))) if y.size else 0.0
            print(f"  {name:<24} {p.get('kind', ''):<12} {len(y) / SR:5.1f} s  {20 * np.log10(rms + 1e-12):6.1f} dBFS rms"
                  f"{'  placed' if p.get('placed') else ''}")
        return
    audio = render_environment_preset(args.preset, duration_s=args.seconds)
    sf.write(args.out, audio, SR, subtype='PCM_16')
    print(f'Wrote environmental soundscape: {args.out} ({len(audio)/SR:.1f} s, shape {audio.shape})')


if __name__ == '__main__':
    main()

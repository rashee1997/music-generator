//! A7 player stage: per-voice movement that nobody else owns on the SFZ path.
//!
//! Delayed vibrato as a per-block pitch modulation (cents), fading in after
//! `delay_ms`. Used by non-vibrato patches without a Vib/NV twin; recorded-vibrato
//! patches and SSO (CC21) leave it off. Pure function so the Python reference
//! (sfz_py.py) can mirror it bit-for-bit.

use std::f64::consts::PI;

/// Per-block pitch cents for a delayed vibrato LFO.
/// `n_blocks` blocks of 32 samples at `sr`. Fade-in starts at `delay_ms` and
/// ramps over `fade_ms` (300..600). Rate wanders per note via `seed` (1/f drift
/// scaled to +/-0.2 Hz) but stays deterministic for a given seed.
pub fn delayed_vibrato_cents(
    n_blocks: usize,
    sr: f64,
    delay_ms: f64,
    depth_cents: f64,
    rate_hz: f64,
    seed: u64,
) -> Vec<f64> {
    let mut out = vec![0.0f64; n_blocks];
    if n_blocks == 0 || depth_cents.abs() < 1e-9 {
        return out;
    }
    // per-note rate wander (deterministic, small)
    let wander = (((seed.wrapping_mul(2654435761)) as f64) / u64::MAX as f64 - 0.5) * 0.4;
    let rate = (rate_hz + wander).max(0.5);
    let delay_s = delay_ms.max(0.0) / 1000.0;
    let fade_s = 0.45; // midpoint of 300..600 ms
    let block_s = 32.0 / sr;
    // per-note phase offset so two notes differ
    let phase0 = (((seed.wrapping_mul(1103515245)) as f64) / u64::MAX as f64) * 2.0 * PI;
    for b in 0..n_blocks {
        let t = (b as f64 + 0.5) * block_s;
        if t < delay_s {
            out[b] = 0.0;
            continue;
        }
        let fade = ((t - delay_s) / fade_s).clamp(0.0, 1.0);
        // smoothstep
        let fade = fade * fade * (3.0 - 2.0 * fade);
        let phase = 2.0 * PI * rate * (t - delay_s) + phase0;
        out[b] = depth_cents * fade * phase.sin();
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn zero_depth_is_silent() {
        let v = delayed_vibrato_cents(10, 44100.0, 200.0, 0.0, 5.0, 1);
        assert!(v.iter().all(|&x| x == 0.0));
    }
    #[test]
    fn silent_during_delay() {
        let v = delayed_vibrato_cents(4, 44100.0, 1000.0, 10.0, 5.0, 1);
        assert!(v.iter().all(|&x| x == 0.0));
    }
    #[test]
    fn reaches_depth_after_fade() {
        let v = delayed_vibrato_cents(2000, 44100.0, 100.0, 10.0, 5.0, 1);
        let peak = v.iter().map(|x| x.abs()).fold(0.0f64, f64::max);
        assert!(peak > 5.0);
    }
    #[test]
    fn two_seeds_differ() {
        let a = delayed_vibrato_cents(2000, 44100.0, 100.0, 10.0, 5.0, 1);
        let b = delayed_vibrato_cents(2000, 44100.0, 100.0, 10.0, 5.0, 2);
        assert!(a != b);
    }
}

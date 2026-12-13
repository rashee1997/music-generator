//! Multiband dynamics for a whole sound field.
//!
//! Every SH channel is split into the same bands by Linkwitz-Riley crossovers (LR4: two Butterworth sections;
//! the bands below a crossover pass that crossover's all-pass so all bands stay phase-aligned and sum flat).
//! Each band's level is read from the omni channel W only, and the gain it computes is applied to every
//! channel of that band, so the field is compressed without moving anything in it: a direction-independent
//! gain commutes with any rotation or decode.
//!
//! The gain computer is the feed-forward, log-domain design with a soft knee and a decoupled attack and
//! release smoother (Giannoulis, Massberg and Reiss, JAES 2012). Gain reduction is also reported per band,
//! averaged over `trace_hop` samples, for the mixer page.

use crate::biquad::{Biquad, Coefs, Q_BUTTER};

/// One band's gain computer.
#[derive(Clone, Copy, Debug)]
pub struct BandParams {
    pub threshold_db: f64,
    pub ratio: f64,
    pub knee_db: f64,
    pub attack_s: f64,
    pub release_s: f64,
    pub makeup_db: f64,
}

impl Default for BandParams {
    fn default() -> Self {
        BandParams { threshold_db: 0.0, ratio: 1.0, knee_db: 6.0, attack_s: 0.01, release_s: 0.15, makeup_db: 0.0 }
    }
}

impl BandParams {
    /// The static curve: gain change in dB for an input level in dB.
    pub fn curve(&self, x_db: f64) -> f64 {
        let slope = 1.0 / self.ratio.max(1.0) - 1.0;
        let over = x_db - self.threshold_db;
        let w = self.knee_db.max(0.0);
        if 2.0 * over < -w {
            0.0
        } else if w > 0.0 && 2.0 * over.abs() <= w {
            slope * (over + w / 2.0).powi(2) / (2.0 * w)
        } else {
            slope * over
        }
    }
}

struct Split {
    lp: [Biquad; 2],
    hp: [Biquad; 2],
}

pub struct AmbiDynamics {
    k: usize,
    bands: usize,
    params: Vec<BandParams>,
    /// `[channel][crossover]`
    split: Vec<Split>,
    /// `[channel][band][later crossover]` all-passes, flattened per channel
    ap: Vec<Biquad>,
    ap_per_ch: usize,
    gain_db: Vec<f64>,
    lin: Vec<f64>,
    att: Vec<f64>,
    rel: Vec<f64>,
    band_buf: Vec<f64>,
    trace_hop: usize,
    trace_acc: Vec<f64>,
    trace_n: usize,
}

fn smooth(tau_s: f64, sr: f64) -> f64 {
    if tau_s <= 0.0 {
        0.0
    } else {
        (-1.0 / (tau_s * sr)).exp()
    }
}

impl AmbiDynamics {
    /// `channels` SH channels (W first), `crossovers` in ascending Hz, one `BandParams` per band
    /// (`crossovers.len() + 1`), gain reduction traced every `trace_hop` samples (0 = no trace).
    pub fn new(channels: usize, sr: f64, crossovers: &[f64], params: &[BandParams], trace_hop: usize) -> Self {
        assert!(channels >= 1, "AmbiDynamics: no channels");
        assert_eq!(params.len(), crossovers.len() + 1, "AmbiDynamics: need one band setting per band");
        assert!(crossovers.windows(2).all(|w| w[0] < w[1]), "AmbiDynamics: crossovers must ascend");
        let nc = crossovers.len();
        let bands = nc + 1;
        let mut split = Vec::with_capacity(channels * nc);
        for _ in 0..channels {
            for &fc in crossovers {
                let lp = Biquad::new(Coefs::lowpass(fc, Q_BUTTER, sr));
                let hp = Biquad::new(Coefs::highpass(fc, Q_BUTTER, sr));
                split.push(Split { lp: [lp; 2], hp: [hp; 2] });
            }
        }
        // band b (< nc) passes the all-pass of every crossover above it
        let ap_per_ch: usize = (0..nc).map(|b| nc - 1 - b).sum();
        let mut ap = Vec::with_capacity(channels * ap_per_ch);
        for _ in 0..channels {
            for b in 0..nc {
                for &fc in &crossovers[b + 1..] {
                    ap.push(Biquad::new(Coefs::allpass(fc, Q_BUTTER, sr)));
                }
            }
        }
        AmbiDynamics {
            k: channels,
            bands,
            params: params.to_vec(),
            split,
            ap,
            ap_per_ch,
            gain_db: vec![0.0; bands],
            lin: vec![1.0; bands],
            att: params.iter().map(|p| smooth(p.attack_s, sr)).collect(),
            rel: params.iter().map(|p| smooth(p.release_s, sr)).collect(),
            band_buf: vec![0.0; channels * bands],
            trace_hop,
            trace_acc: vec![0.0; bands],
            trace_n: 0,
        }
    }

    pub fn bands(&self) -> usize {
        self.bands
    }

    pub fn channels(&self) -> usize {
        self.k
    }

    /// Process `n` frames of `[frame][channel]` interleaved data in place; gain-reduction rows (dB, <= 0
    /// before makeup) are appended to `trace` as `[bands]` per finished hop.
    pub fn process(&mut self, data: &mut [f32], n: usize, trace: &mut Vec<f32>) {
        assert_eq!(data.len(), n * self.k, "AmbiDynamics: data is not frames x channels");
        let (k, bands, nc) = (self.k, self.bands, self.bands - 1);
        for t in 0..n {
            let frame = &mut data[t * k..(t + 1) * k];
            // split every channel
            for c in 0..k {
                let mut rest = frame[c] as f64;
                let mut api = c * self.ap_per_ch;
                for b in 0..nc {
                    let s = &mut self.split[c * nc + b];
                    let l1 = s.lp[0].tick(rest);
                    let low = s.lp[1].tick(l1);
                    let h1 = s.hp[0].tick(rest);
                    rest = s.hp[1].tick(h1);
                    let mut v = low;
                    for _ in (b + 1)..nc {
                        v = self.ap[api].tick(v);
                        api += 1;
                    }
                    self.band_buf[c * bands + b] = v;
                }
                self.band_buf[c * bands + nc] = rest;
            }
            // gains from W, applied to all channels
            for b in 0..bands {
                let p = &self.params[b];
                let x_db = 20.0 * (self.band_buf[b].abs() + 1e-12).log10();
                let target = p.curve(x_db);
                let g = &mut self.gain_db[b];
                let a = if target < *g { self.att[b] } else { self.rel[b] };
                *g = a * *g + (1.0 - a) * target;
                self.trace_acc[b] += *g;
                self.lin[b] = 10f64.powf((*g + p.makeup_db) / 20.0);
            }
            for c in 0..k {
                let mut y = 0.0;
                for b in 0..bands {
                    y += self.band_buf[c * bands + b] * self.lin[b];
                }
                frame[c] = y as f32;
            }
            if self.trace_hop > 0 {
                self.trace_n += 1;
                if self.trace_n == self.trace_hop {
                    for b in 0..bands {
                        trace.push((self.trace_acc[b] / self.trace_hop as f64) as f32);
                        self.trace_acc[b] = 0.0;
                    }
                    self.trace_n = 0;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sine(f: f64, sr: f64, n: usize, amp: f64) -> Vec<f64> {
        (0..n).map(|t| amp * (2.0 * core::f64::consts::PI * f * t as f64 / sr).sin()).collect()
    }

    #[test]
    fn unity_settings_sum_flat() {
        // ratio 1: the split must sum back to an all-pass, so the RMS of a sweep of tones is unchanged
        let sr = 48000.0;
        for f in [60.0, 400.0, 2500.0, 9000.0] {
            let n = 24000;
            let x = sine(f, sr, n, 0.5);
            let mut data: Vec<f32> = x.iter().flat_map(|v| [*v as f32, (*v * 0.5) as f32]).collect();
            let mut d = AmbiDynamics::new(2, sr, &[200.0, 2000.0, 6000.0], &[BandParams::default(); 4], 0);
            d.process(&mut data, n, &mut Vec::new());
            let rms_in: f64 = (x[n / 2..].iter().map(|v| v * v).sum::<f64>() / (n / 2) as f64).sqrt();
            let rms_out: f64 =
                (data.chunks(2).skip(n / 2).map(|c| (c[0] as f64).powi(2)).sum::<f64>() / (n / 2) as f64).sqrt();
            assert!((rms_out / rms_in - 1.0).abs() < 0.01, "{f} Hz: {}", rms_out / rms_in);
        }
    }

    #[test]
    fn compresses_the_band_that_is_loud_and_keeps_the_field_shape() {
        let sr = 48000.0;
        let n = 48000;
        let x = sine(100.0, sr, n, 0.9);
        // W and a first-order channel in fixed proportion: the proportion must survive
        let mut data: Vec<f32> = x.iter().flat_map(|v| [*v as f32, (*v * 0.3) as f32]).collect();
        let loud = BandParams { threshold_db: -20.0, ratio: 4.0, knee_db: 0.0, attack_s: 0.005, release_s: 0.1, makeup_db: 0.0 };
        let mut d = AmbiDynamics::new(2, sr, &[1000.0], &[loud, BandParams::default()], 4800);
        let mut trace = Vec::new();
        d.process(&mut data, n, &mut trace);
        let last = &trace[trace.len() - 2..];
        assert!(last[0] < -6.0, "low band not reduced: {}", last[0]);
        assert!(last[1].abs() < 0.5, "high band touched: {}", last[1]);
        let w: f64 = data.chunks(2).skip(n / 2).map(|c| (c[0] as f64).powi(2)).sum();
        let y: f64 = data.chunks(2).skip(n / 2).map(|c| (c[1] as f64).powi(2)).sum();
        assert!(((y / w).sqrt() - 0.3).abs() < 1e-3, "field shape changed: {}", (y / w).sqrt());
    }
}

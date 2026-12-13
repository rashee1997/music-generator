//! Spatial analysis of a sound field: a steered-response power map and an intensity direction of arrival,
//! per STFT frame and frequency band.
//!
//! For each frame the SH signals are windowed (Hann) and transformed; each band's spatial covariance
//! `C = sum_bins X X^H` is accumulated in f64. The power map steers a beam at every grid direction,
//! `P(q) = y_q^T Re(C) y_q`, with `y_q` the caller's beam weights (the plane-wave-decomposition row, usually
//! tapered with max-rE weights so the sidelobes stay low). Only the real part of `C` matters because the
//! beams are real.
//!
//! From the first-order channels the same pass estimates the active intensity
//! `I = Re(W^* [X, Y, Z]) / sqrt3` and the energy `E = (|W|^2 + (|X|^2 + |Y|^2 + |Z|^2) / 3) / 2` in N3D, so a
//! single plane wave gives `|I| = E`. The direction of arrival is `I / |I|` and the diffuseness
//! `psi = 1 - |I| / E` (the DirAC estimators of Pulkki 2007; SPARTA's power maps and DoA meters show the same
//! quantities). Angles come out in the SH convention: azimuth `atan2(y, x)` counter-clockwise from the front,
//! elevation up from the horizon, both in radians.

use crate::fft::{Cpx, RealFft};

/// One analyser: owns the FFT, the window and the scratch for one thread.
pub struct FieldAnalyser {
    k: usize,
    win: usize,
    window: Vec<f32>,
    fft: RealFft,
    bands: Vec<(usize, usize)>,
    grid: Vec<f64>,
    q: usize,
    buf: Vec<f32>,
    spec: Vec<Cpx>,
    cov: Vec<f64>,
    tmp: Vec<f64>,
}

impl FieldAnalyser {
    /// `k` SH channels (at least 4 for the direction of arrival), window `win` (power of two), band edges in Hz
    /// (ascending; `edges.len() - 1` bands), and the beam grid `grid` as `[q][k]` row-major.
    pub fn new(k: usize, sr: f64, win: usize, edges_hz: &[f64], grid: &[f64]) -> Result<Self, String> {
        if k < 4 {
            return Err(format!("FieldAnalyser: {k} channels; a first-order field (4) is the minimum"));
        }
        if !win.is_power_of_two() || win < 16 {
            return Err(format!("FieldAnalyser: window {win} is not a power of two >= 16"));
        }
        if edges_hz.len() < 2 || edges_hz.windows(2).any(|w| w[0] >= w[1]) {
            return Err("FieldAnalyser: band edges must be at least two ascending frequencies".into());
        }
        if grid.is_empty() || grid.len() % k != 0 {
            return Err(format!("FieldAnalyser: the grid has {} values, not a multiple of {k} channels", grid.len()));
        }
        let bins = win / 2 + 1;
        let to_bin = |f: f64| ((f / sr * win as f64).round().max(0.0) as usize).min(bins);
        let mut bands = Vec::with_capacity(edges_hz.len() - 1);
        for w in edges_hz.windows(2) {
            let lo = to_bin(w[0]).max(1);
            let hi = to_bin(w[1]).max(lo + 1).min(bins);
            bands.push((lo.min(hi - 1), hi));
        }
        let window = (0..win)
            .map(|i| (0.5 - 0.5 * (2.0 * core::f64::consts::PI * i as f64 / win as f64).cos()) as f32)
            .collect();
        Ok(FieldAnalyser {
            k,
            win,
            window,
            fft: RealFft::new(win),
            bands,
            grid: grid.to_vec(),
            q: grid.len() / k,
            buf: vec![0.0; win],
            spec: vec![Cpx::ZERO; k * bins],
            cov: vec![0.0; k * k],
            tmp: vec![0.0; k],
        })
    }

    pub fn bands(&self) -> usize {
        self.bands.len()
    }

    pub fn directions(&self) -> usize {
        self.q
    }

    pub fn window(&self) -> usize {
        self.win
    }

    /// Analyse one frame: `frame` is `[win][k]` interleaved (zero-padded by the caller at the end of a signal).
    /// Writes `[band][q]` powers to `map` and `[band][4]` = (azimuth, elevation, diffuseness, energy) to `doa`.
    pub fn frame(&mut self, frame: &[f32], map: &mut [f32], doa: &mut [f32]) {
        let (k, win, q) = (self.k, self.win, self.q);
        let bins = win / 2 + 1;
        assert_eq!(frame.len(), win * k, "FieldAnalyser: frame is not window x channels");
        assert_eq!(map.len(), self.bands.len() * q, "FieldAnalyser: map is not bands x directions");
        assert_eq!(doa.len(), self.bands.len() * 4, "FieldAnalyser: doa is not bands x 4");
        for c in 0..k {
            for t in 0..win {
                self.buf[t] = frame[t * k + c] * self.window[t];
            }
            let (buf, out) = (&self.buf, &mut self.spec[c * bins..(c + 1) * bins]);
            self.fft.forward(buf, out);
        }
        let inv3 = 1.0 / 3.0f64.sqrt();
        for (b, &(lo, hi)) in self.bands.iter().enumerate() {
            self.cov.fill(0.0);
            let (mut ix, mut iy, mut iz, mut e) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
            for bin in lo..hi {
                for i in 0..k {
                    let xi = self.spec[i * bins + bin];
                    for j in i..k {
                        let xj = self.spec[j * bins + bin];
                        self.cov[i * k + j] += xi.re as f64 * xj.re as f64 + xi.im as f64 * xj.im as f64;
                    }
                }
                let w = self.spec[bin];
                let re = |c: usize| {
                    let v = self.spec[c * bins + bin];
                    w.re as f64 * v.re as f64 + w.im as f64 * v.im as f64
                };
                // ACN: 1 = Y, 2 = Z, 3 = X
                ix += re(3) * inv3;
                iy += re(1) * inv3;
                iz += re(2) * inv3;
                let p = |c: usize| self.spec[c * bins + bin].norm_sqr() as f64;
                e += 0.5 * (p(0) + (p(1) + p(2) + p(3)) / 3.0);
            }
            for i in 0..k {
                for j in 0..i {
                    self.cov[i * k + j] = self.cov[j * k + i];
                }
            }
            for qi in 0..q {
                let y = &self.grid[qi * k..(qi + 1) * k];
                for i in 0..k {
                    self.tmp[i] = (0..k).map(|j| self.cov[i * k + j] * y[j]).sum();
                }
                let p: f64 = (0..k).map(|i| y[i] * self.tmp[i]).sum();
                map[b * q + qi] = p.max(0.0) as f32;
            }
            let norm = (ix * ix + iy * iy + iz * iz).sqrt();
            let (az, el) = if norm > 0.0 { (iy.atan2(ix), (iz / norm).clamp(-1.0, 1.0).asin()) } else { (0.0, 0.0) };
            let psi = if e > 0.0 { (1.0 - norm / e).clamp(0.0, 1.0) } else { 1.0 };
            doa[b * 4..b * 4 + 4].copy_from_slice(&[az as f32, el as f32, psi as f32, e as f32]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sh::{count, real_row};

    fn grid(order: usize, n_az: usize, n_el: usize) -> (Vec<f64>, Vec<(f64, f64)>) {
        let k = count(order);
        let mut g = Vec::new();
        let mut dirs = Vec::new();
        for e in 0..n_el {
            let zen = core::f64::consts::PI * (e as f64 + 0.5) / n_el as f64;
            for a in 0..n_az {
                let azi = 2.0 * core::f64::consts::PI * a as f64 / n_az as f64 - core::f64::consts::PI;
                let mut row = vec![0.0; k];
                real_row(order, azi, zen, &mut row);
                g.extend(row);
                dirs.push((azi, zen));
            }
        }
        (g, dirs)
    }

    #[test]
    fn a_plane_wave_peaks_at_its_direction_and_is_not_diffuse() {
        let order = 3;
        let k = count(order);
        let sr = 48000.0;
        let win = 1024;
        let (azi, zen) = (1.0f64, 1.2f64);
        let mut y = vec![0.0; k];
        real_row(order, azi, zen, &mut y);
        let mut s = 9u64;
        let frame: Vec<f32> = (0..win)
            .flat_map(|_| {
                s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                let v = ((s >> 40) as f64 / (1u64 << 24) as f64) * 2.0 - 1.0;
                y.iter().map(move |c| (c * v) as f32).collect::<Vec<_>>()
            })
            .collect();
        let (g, dirs) = grid(order, 72, 36);
        let mut a = FieldAnalyser::new(k, sr, win, &[200.0, 2000.0, 8000.0], &g).unwrap();
        let mut map = vec![0.0; 2 * a.directions()];
        let mut doa = vec![0.0; 8];
        a.frame(&frame, &mut map, &mut doa);
        for b in 0..2 {
            let row = &map[b * a.directions()..(b + 1) * a.directions()];
            let best = row.iter().enumerate().fold((0, 0.0f32), |m, (i, v)| if *v > m.1 { (i, *v) } else { m }).0;
            let (pa, pz) = dirs[best];
            assert!((pa - azi).abs() < 0.1 && (pz - zen).abs() < 0.1, "band {b}: peak at {pa}, {pz}");
            assert!((doa[b * 4] as f64 - azi).abs() < 1e-3, "doa azimuth {}", doa[b * 4]);
            assert!((doa[b * 4 + 1] as f64 - (core::f64::consts::FRAC_PI_2 - zen)).abs() < 1e-3);
            assert!(doa[b * 4 + 2] < 1e-3, "plane wave diffuseness {}", doa[b * 4 + 2]);
        }
    }
}

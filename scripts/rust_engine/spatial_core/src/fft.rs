//! Radix-2 FFT (f32) and the real-input FFT built from a half-length complex one.
//!
//! The real transform packs even and odd samples into one complex sequence of length n/2, transforms it, and
//! separates the two spectra with the usual twiddle step, so a real block costs one n/2-point complex FFT.
//! Forward transforms are unscaled; `RealFft::inverse` returns the original block exactly (1/n included).

use core::f64::consts::PI;
use core::ops::{Add, Mul, Sub};

/// A complex number in f32, laid out as (re, im).
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Cpx {
    pub re: f32,
    pub im: f32,
}

impl Cpx {
    pub const ZERO: Cpx = Cpx { re: 0.0, im: 0.0 };

    #[inline]
    pub fn new(re: f32, im: f32) -> Self {
        Cpx { re, im }
    }

    #[inline]
    pub fn conj(self) -> Self {
        Cpx { re: self.re, im: -self.im }
    }

    #[inline]
    pub fn norm_sqr(self) -> f32 {
        self.re * self.re + self.im * self.im
    }

    /// `self += a * b`
    #[inline]
    pub fn mul_add(&mut self, a: Cpx, b: Cpx) {
        self.re += a.re * b.re - a.im * b.im;
        self.im += a.re * b.im + a.im * b.re;
    }
}

impl Add for Cpx {
    type Output = Cpx;
    #[inline]
    fn add(self, o: Cpx) -> Cpx {
        Cpx { re: self.re + o.re, im: self.im + o.im }
    }
}

impl Sub for Cpx {
    type Output = Cpx;
    #[inline]
    fn sub(self, o: Cpx) -> Cpx {
        Cpx { re: self.re - o.re, im: self.im - o.im }
    }
}

impl Mul for Cpx {
    type Output = Cpx;
    #[inline]
    fn mul(self, o: Cpx) -> Cpx {
        Cpx { re: self.re * o.re - self.im * o.im, im: self.re * o.im + self.im * o.re }
    }
}

impl Mul<f32> for Cpx {
    type Output = Cpx;
    #[inline]
    fn mul(self, s: f32) -> Cpx {
        Cpx { re: self.re * s, im: self.im * s }
    }
}

/// An in-place complex FFT of one power-of-two length, with its twiddles and bit-reversal table precomputed.
pub struct Fft {
    n: usize,
    twiddle: Vec<Cpx>,
    bitrev: Vec<u32>,
}

impl Fft {
    /// `n` must be a power of two, at least 1.
    pub fn new(n: usize) -> Self {
        assert!(n >= 1 && n.is_power_of_two(), "Fft: length {n} is not a power of two");
        let twiddle = (0..n / 2)
            .map(|k| {
                let a = -2.0 * PI * (k as f64) / (n as f64);
                Cpx::new(a.cos() as f32, a.sin() as f32)
            })
            .collect();
        let bits = n.trailing_zeros();
        let bitrev = (0..n as u32)
            .map(|i| if bits == 0 { 0 } else { i.reverse_bits() >> (32 - bits) })
            .collect();
        Fft { n, twiddle, bitrev }
    }

    pub fn len(&self) -> usize {
        self.n
    }

    pub fn is_empty(&self) -> bool {
        self.n == 0
    }

    /// Unscaled forward transform, `X[k] = sum x[t] e^{-2 pi i k t / n}`.
    pub fn forward(&self, a: &mut [Cpx]) {
        let n = self.n;
        debug_assert_eq!(a.len(), n);
        for i in 0..n {
            let j = self.bitrev[i] as usize;
            if j > i {
                a.swap(i, j);
            }
        }
        let mut size = 2;
        while size <= n {
            let half = size / 2;
            let step = n / size;
            let mut start = 0;
            while start < n {
                for j in 0..half {
                    let w = self.twiddle[j * step];
                    let t = w * a[start + j + half];
                    let u = a[start + j];
                    a[start + j] = u + t;
                    a[start + j + half] = u - t;
                }
                start += size;
            }
            size *= 2;
        }
    }

    /// Inverse transform including the 1/n scale.
    pub fn inverse(&self, a: &mut [Cpx]) {
        for v in a.iter_mut() {
            *v = v.conj();
        }
        self.forward(a);
        let s = 1.0 / self.n as f32;
        for v in a.iter_mut() {
            *v = v.conj() * s;
        }
    }
}

/// A real-input FFT of even power-of-two length `n`, giving the `n/2 + 1` non-negative-frequency bins.
pub struct RealFft {
    n: usize,
    half: Fft,
    /// `e^{-2 pi i k / n}` for `k` in `0..=n/2`
    w: Vec<Cpx>,
    work: Vec<Cpx>,
}

impl RealFft {
    /// `n` must be a power of two, at least 2.
    pub fn new(n: usize) -> Self {
        assert!(n >= 2 && n.is_power_of_two(), "RealFft: length {n} is not a power of two >= 2");
        let w = (0..=n / 2)
            .map(|k| {
                let a = -2.0 * PI * (k as f64) / (n as f64);
                Cpx::new(a.cos() as f32, a.sin() as f32)
            })
            .collect();
        RealFft { n, half: Fft::new(n / 2), w, work: vec![Cpx::ZERO; n / 2] }
    }

    pub fn len(&self) -> usize {
        self.n
    }

    pub fn is_empty(&self) -> bool {
        self.n == 0
    }

    /// Number of output bins, `n/2 + 1`.
    pub fn bins(&self) -> usize {
        self.n / 2 + 1
    }

    /// Unscaled forward transform of `x` (length `n`) into `spec` (length `n/2 + 1`).
    pub fn forward(&mut self, x: &[f32], spec: &mut [Cpx]) {
        let h = self.n / 2;
        debug_assert_eq!(x.len(), self.n);
        debug_assert_eq!(spec.len(), h + 1);
        for k in 0..h {
            self.work[k] = Cpx::new(x[2 * k], x[2 * k + 1]);
        }
        self.half.forward(&mut self.work);
        for k in 0..=h {
            let zk = self.work[k % h];
            let zc = self.work[(h - k) % h].conj();
            let even = (zk + zc) * 0.5;
            // (zk - zc) / 2i
            let d = zk - zc;
            let odd = Cpx::new(d.im * 0.5, -d.re * 0.5);
            spec[k] = even + self.w[k] * odd;
        }
    }

    /// Inverse of `forward`: `spec` (length `n/2 + 1`) back to `x` (length `n`), 1/n included.
    pub fn inverse(&mut self, spec: &[Cpx], x: &mut [f32]) {
        let h = self.n / 2;
        debug_assert_eq!(spec.len(), h + 1);
        debug_assert_eq!(x.len(), self.n);
        for k in 0..h {
            let xk = spec[k];
            let xc = spec[h - k].conj();
            let even = (xk + xc) * 0.5;
            let odd = (xk - xc) * 0.5 * self.w[k].conj();
            // Z = E + i O
            self.work[k] = Cpx::new(even.re - odd.im, even.im + odd.re);
        }
        self.half.inverse(&mut self.work);
        for k in 0..h {
            x[2 * k] = self.work[k].re;
            x[2 * k + 1] = self.work[k].im;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dft(x: &[f32]) -> Vec<(f64, f64)> {
        let n = x.len();
        (0..=n / 2)
            .map(|k| {
                let mut re = 0.0;
                let mut im = 0.0;
                for (t, &v) in x.iter().enumerate() {
                    let a = -2.0 * PI * (k * t) as f64 / n as f64;
                    re += v as f64 * a.cos();
                    im += v as f64 * a.sin();
                }
                (re, im)
            })
            .collect()
    }

    fn noise(n: usize, seed: u64) -> Vec<f32> {
        let mut s = seed;
        (0..n)
            .map(|_| {
                s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                ((s >> 40) as f32 / (1u64 << 24) as f32) * 2.0 - 1.0
            })
            .collect()
    }

    #[test]
    fn real_fft_matches_dft_and_inverts() {
        for &n in &[2usize, 4, 8, 64, 256, 1024] {
            let x = noise(n, n as u64);
            let mut r = RealFft::new(n);
            let mut spec = vec![Cpx::ZERO; r.bins()];
            r.forward(&x, &mut spec);
            for (k, (re, im)) in dft(&x).into_iter().enumerate() {
                assert!((spec[k].re as f64 - re).abs() < 1e-3 * (n as f64).sqrt(), "n {n} bin {k} re");
                assert!((spec[k].im as f64 - im).abs() < 1e-3 * (n as f64).sqrt(), "n {n} bin {k} im");
            }
            let mut back = vec![0.0f32; n];
            r.inverse(&spec, &mut back);
            for t in 0..n {
                assert!((back[t] - x[t]).abs() < 1e-5, "n {n} sample {t}");
            }
        }
    }

    #[test]
    fn complex_fft_inverts() {
        let n = 128;
        let re = noise(n, 3);
        let im = noise(n, 4);
        let orig: Vec<Cpx> = (0..n).map(|i| Cpx::new(re[i], im[i])).collect();
        let mut a = orig.clone();
        let f = Fft::new(n);
        f.forward(&mut a);
        f.inverse(&mut a);
        for i in 0..n {
            assert!((a[i] - orig[i]).norm_sqr() < 1e-10);
        }
    }
}

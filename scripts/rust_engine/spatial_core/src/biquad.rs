//! Second-order IIR sections in transposed direct form II, with the RBJ cookbook designs the
//! crossovers and shelves of this crate need. State is f64 so slow crossovers stay quiet at low levels.

use core::f64::consts::PI;

/// Normalised coefficients `(b0, b1, b2, a1, a2)` with `a0 = 1`.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Coefs {
    pub b0: f64,
    pub b1: f64,
    pub b2: f64,
    pub a1: f64,
    pub a2: f64,
}

/// Butterworth Q, the section a Linkwitz-Riley crossover cascades twice.
pub const Q_BUTTER: f64 = core::f64::consts::FRAC_1_SQRT_2;

impl Coefs {
    fn norm(b0: f64, b1: f64, b2: f64, a0: f64, a1: f64, a2: f64) -> Self {
        Coefs { b0: b0 / a0, b1: b1 / a0, b2: b2 / a0, a1: a1 / a0, a2: a2 / a0 }
    }

    fn wq(fc: f64, q: f64, sr: f64) -> (f64, f64) {
        let w0 = 2.0 * PI * (fc / sr).clamp(1e-6, 0.499);
        (w0.cos(), w0.sin() / (2.0 * q))
    }

    pub fn lowpass(fc: f64, q: f64, sr: f64) -> Self {
        let (c, al) = Self::wq(fc, q, sr);
        Self::norm((1.0 - c) / 2.0, 1.0 - c, (1.0 - c) / 2.0, 1.0 + al, -2.0 * c, 1.0 - al)
    }

    pub fn highpass(fc: f64, q: f64, sr: f64) -> Self {
        let (c, al) = Self::wq(fc, q, sr);
        Self::norm((1.0 + c) / 2.0, -(1.0 + c), (1.0 + c) / 2.0, 1.0 + al, -2.0 * c, 1.0 - al)
    }

    pub fn allpass(fc: f64, q: f64, sr: f64) -> Self {
        let (c, al) = Self::wq(fc, q, sr);
        Self::norm(1.0 - al, -2.0 * c, 1.0 + al, 1.0 + al, -2.0 * c, 1.0 - al)
    }

    /// First-order shelf with DC gain `g0` and high-frequency gain `ginf` (linear), corner `fc`,
    /// by the bilinear transform of `(ginf s + g0 wc) / (s + wc)` with the corner prewarped.
    pub fn shelf1(g0: f64, ginf: f64, fc: f64, sr: f64) -> Self {
        let t = (PI * (fc / sr).clamp(1e-6, 0.499)).tan();
        let a0 = 1.0 + t;
        Self::norm(ginf + g0 * t, g0 * t - ginf, 0.0, a0, t - 1.0, 0.0)
    }
}

/// One section's state.
#[derive(Clone, Copy, Debug, Default)]
pub struct Biquad {
    pub c: Coefs,
    s1: f64,
    s2: f64,
}

impl Biquad {
    pub fn new(c: Coefs) -> Self {
        Biquad { c, s1: 0.0, s2: 0.0 }
    }

    pub fn reset(&mut self) {
        self.s1 = 0.0;
        self.s2 = 0.0;
    }

    #[inline]
    pub fn tick(&mut self, x: f64) -> f64 {
        let c = &self.c;
        let y = c.b0 * x + self.s1;
        self.s1 = c.b1 * x - c.a1 * y + self.s2;
        self.s2 = c.b2 * x - c.a2 * y;
        y
    }
}

/// Magnitude of a section at `f` Hz (for tests and design checks).
pub fn magnitude(c: &Coefs, f: f64, sr: f64) -> f64 {
    let w = 2.0 * PI * f / sr;
    let (c1, s1) = (w.cos(), -w.sin());
    let (c2, s2) = ((2.0 * w).cos(), -(2.0 * w).sin());
    let nr = c.b0 + c.b1 * c1 + c.b2 * c2;
    let ni = c.b1 * s1 + c.b2 * s2;
    let dr = 1.0 + c.a1 * c1 + c.a2 * c2;
    let di = c.a1 * s1 + c.a2 * s2;
    ((nr * nr + ni * ni) / (dr * dr + di * di)).sqrt()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shelf_reaches_both_gains() {
        let c = Coefs::shelf1(2.0, 0.5, 1000.0, 48000.0);
        assert!((magnitude(&c, 1.0, 48000.0) - 2.0).abs() < 1e-3);
        assert!((magnitude(&c, 23999.0, 48000.0) - 0.5).abs() < 1e-3);
    }

    #[test]
    fn allpass_is_flat() {
        let c = Coefs::allpass(800.0, Q_BUTTER, 48000.0);
        for f in [20.0, 300.0, 800.0, 5000.0, 20000.0] {
            assert!((magnitude(&c, f, 48000.0) - 1.0).abs() < 1e-9);
        }
    }
}

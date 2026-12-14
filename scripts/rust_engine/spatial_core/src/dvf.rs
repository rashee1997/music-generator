//! Near-field distance-variation filter (DVF) from the rigid-sphere head model.
//!
//! The pressure on a rigid sphere of radius `a` from a point source at distance `r` (Duda and Martens,
//! JASA 104, 1998) is, with `rho = r / a`, `mu = 2 pi f a / c` and `theta` the angle between the source and the
//! ear,
//!
//! `H(rho, mu, theta) = -(rho / mu) e^{-i mu rho} sum_m (2m + 1) P_m(cos theta) h_m(mu rho) / h'_m(mu)`,
//!
//! normalised to the free-field pressure at the head centre, with `h_m` the spherical Hankel function of the
//! first kind. As `rho -> inf` the sum tends to the far-field head response. The DVF is the ratio of the two,
//! `|H(rho)| / |H(inf)|`: what a near source adds to a far-field HRTF at the same direction (Romblom and Cook,
//! AES 2008, used the same ratio). It boosts low frequencies at the near ear and shadows the far ear more.
//!
//! For real-time use the ratio is reduced to a first-order shelf per ear (`shelf`): its DC gain, its gain at
//! high frequencies (the mean over 12-18 kHz) and the frequency where the curve crosses their mid-point in dB.

use crate::biquad::Coefs;
use core::f64::consts::PI;

/// Head radius used when the caller gives none, metres (the engine's `binaural.near_field_gains` value).
pub const HEAD_RADIUS_M: f64 = 0.0875;
pub const SPEED_OF_SOUND: f64 = 343.0;
/// Closest source the model is evaluated for, in head radii (about 1.8 cm from the surface of an average head).
pub const MIN_RHO: f64 = 1.2;

#[derive(Clone, Copy, Debug)]
struct C64 {
    re: f64,
    im: f64,
}

impl C64 {
    fn new(re: f64, im: f64) -> Self {
        C64 { re, im }
    }
    fn add(self, o: C64) -> C64 {
        C64::new(self.re + o.re, self.im + o.im)
    }
    fn sub(self, o: C64) -> C64 {
        C64::new(self.re - o.re, self.im - o.im)
    }
    fn mul(self, o: C64) -> C64 {
        C64::new(self.re * o.re - self.im * o.im, self.re * o.im + self.im * o.re)
    }
    fn scale(self, s: f64) -> C64 {
        C64::new(self.re * s, self.im * s)
    }
    fn div(self, o: C64) -> C64 {
        let d = o.re * o.re + o.im * o.im;
        C64::new((self.re * o.re + self.im * o.im) / d, (self.im * o.re - self.re * o.im) / d)
    }
    fn abs(self) -> f64 {
        self.re.hypot(self.im)
    }
    fn expi(a: f64) -> C64 {
        C64::new(a.cos(), a.sin())
    }
}

/// Spherical Hankel functions of the first kind `h_0 .. h_{m_max}` at `x` by upward recurrence (stable, since
/// the Neumann part grows).
fn hankel(x: f64, m_max: usize, out: &mut Vec<C64>) {
    out.clear();
    let e = C64::expi(x);
    // h0 = -i e^{ix} / x, h1 = -e^{ix} (x + i) / x^2
    out.push(C64::new(e.im / x, -e.re / x));
    if m_max >= 1 {
        out.push(e.mul(C64::new(x, 1.0)).scale(-1.0 / (x * x)));
    }
    for m in 1..m_max {
        let next = out[m].scale((2 * m + 1) as f64 / x).sub(out[m - 1]);
        if !(next.re.is_finite() && next.im.is_finite()) || next.abs() > 1e250 {
            break; // the remaining terms of the series are negligible long before this
        }
        out.push(next);
    }
}

/// Response of the sphere at normalised distance `rho` (`None` = infinitely far), `mu`, and `cos(theta)`.
fn sphere(rho: Option<f64>, mu: f64, cos_t: f64) -> C64 {
    // the near-field series converges like rho^-m, so a close source needs more terms
    let geometric = match rho {
        Some(r) => 21.0 / r.ln(),
        None => 0.0,
    };
    let want = ((mu * 1.5 + 30.0 + geometric) as usize).min(400);
    let mut hm = Vec::with_capacity(want + 2);
    hankel(mu, want + 1, &mut hm);
    let mut hr = Vec::new();
    let mut m_max = hm.len() - 2;
    if let Some(r) = rho {
        hankel(mu * r, want, &mut hr);
        m_max = m_max.min(hr.len() - 1);
    }
    let (mut p0, mut p1) = (1.0f64, cos_t);
    let mut sum = C64::new(0.0, 0.0);
    for m in 0..=m_max {
        let pm = if m == 0 { p0 } else { p1 };
        // h'_m(mu) = h_{m-1} - (m+1)/mu h_m, and h'_0 = -h_1
        let dh = if m == 0 { hm[1].scale(-1.0) } else { hm[m - 1].sub(hm[m].scale((m + 1) as f64 / mu)) };
        let num = match rho {
            Some(_) => hr[m],
            // h_m(x) -> (-i)^{m+1} e^{ix} / x; the e^{ix}/x factor cancels against the prefactor below
            None => match (m + 1) % 4 {
                0 => C64::new(1.0, 0.0),
                1 => C64::new(0.0, -1.0),
                2 => C64::new(-1.0, 0.0),
                _ => C64::new(0.0, 1.0),
            },
        };
        let term = num.div(dh).scale((2 * m + 1) as f64 * pm);
        sum = sum.add(term);
        if m >= 1 {
            let next = ((2 * m + 1) as f64 * cos_t * p1 - m as f64 * p0) / (m + 1) as f64;
            p0 = p1;
            p1 = next;
        }
        if m > mu as usize + 10 && term.abs() < 1e-12 * sum.abs() {
            break;
        }
    }
    match rho {
        Some(r) => sum.mul(C64::expi(-mu * r)).scale(-r / mu),
        None => sum.scale(-1.0 / (mu * mu)),
    }
}

/// DVF magnitude in dB at `f_hz` (20 Hz and up) for a source at `distance_m` and `theta_deg` from the ear axis
/// (0 = straight at the ear, 180 = opposite side), relative to the same direction at `reference_m` (`None` =
/// infinitely far). The offline engine uses its `nfc.max_m` as the reference, so a source at or beyond it is
/// unfiltered; pass the same value here and the two agree.
pub fn magnitude_db(distance_m: f64, theta_deg: f64, f_hz: f64, head_radius_m: f64, reference_m: Option<f64>) -> f64 {
    let a = head_radius_m;
    if let Some(r) = reference_m {
        if distance_m >= r {
            return 0.0;
        }
    }
    let rho = (distance_m / a).max(MIN_RHO);
    let mu = 2.0 * PI * f_hz.max(20.0) * a / SPEED_OF_SOUND;
    let c = theta_deg.to_radians().cos();
    let near = sphere(Some(rho), mu, c).abs();
    let far = sphere(reference_m.map(|r| (r / a).max(MIN_RHO)), mu, c).abs();
    20.0 * (near / far.max(1e-12)).log10()
}

/// The first-order shelf that stands in for the DVF.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Shelf {
    pub dc_db: f64,
    pub hf_db: f64,
    pub fc_hz: f64,
}

impl Shelf {
    pub const FLAT: Shelf = Shelf { dc_db: 0.0, hf_db: 0.0, fc_hz: 1000.0 };

    pub fn coefs(&self, sr: f64) -> Coefs {
        Coefs::shelf1(10f64.powf(self.dc_db / 20.0), 10f64.powf(self.hf_db / 20.0), self.fc_hz, sr)
    }
}

/// Fit the shelf for one ear, relative to `reference_m` as in `magnitude_db` (flat at and beyond it).
pub fn shelf(distance_m: f64, theta_deg: f64, head_radius_m: f64, reference_m: Option<f64>) -> Shelf {
    let dc = magnitude_db(distance_m, theta_deg, 20.0, head_radius_m, reference_m);
    let hf_freqs = [12000.0, 14000.0, 16000.0, 18000.0];
    let hf = hf_freqs.iter().map(|&f| magnitude_db(distance_m, theta_deg, f, head_radius_m, reference_m)).sum::<f64>() / 4.0;
    if (dc - hf).abs() < 0.05 {
        return Shelf { dc_db: dc, hf_db: hf, fc_hz: 1000.0 };
    }
    let mid = 0.5 * (dc + hf);
    // walk up a log grid to the first crossing of the mid level, then refine by bisection in log f
    let grid = 48;
    let (lo_f, hi_f) = (20.0f64, 18000.0f64);
    let at = |i: usize| lo_f * (hi_f / lo_f).powf(i as f64 / grid as f64);
    let side = |f: f64| (magnitude_db(distance_m, theta_deg, f, head_radius_m, reference_m) - mid) * (dc - hf).signum();
    let mut fc = 1000.0;
    for i in 1..=grid {
        if side(at(i)) <= 0.0 {
            let (mut a, mut b) = (at(i - 1).ln(), at(i).ln());
            for _ in 0..30 {
                let m = 0.5 * (a + b);
                if side(m.exp()) > 0.0 {
                    a = m;
                } else {
                    b = m;
                }
            }
            fc = (0.5 * (a + b)).exp();
            break;
        }
    }
    Shelf { dc_db: dc, hf_db: hf, fc_hz: fc }
}

/// Angle in degrees between a source direction and the left (`+1`) or right (`-1`) ear axis, for a unit
/// direction `(x front, y left, z up)`.
pub fn ear_angle_deg(dir: [f64; 3], ear_sign: f64) -> f64 {
    (dir[1] * ear_sign).clamp(-1.0, 1.0).acos().to_degrees()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn far_source_is_flat() {
        for f in [100.0, 1000.0, 8000.0] {
            let db = magnitude_db(20.0, 30.0, f, HEAD_RADIUS_M, None);
            assert!(db.abs() < 0.3, "{f} Hz: {db} dB");
        }
    }

    #[test]
    fn far_field_low_frequency_is_unity() {
        // the far-field sphere response tends to the free field as the head becomes small
        let h = sphere(None, 1e-3, 0.3).abs();
        assert!((h - 1.0).abs() < 1e-3, "{h}");
    }

    #[test]
    fn near_source_boosts_the_near_ear_more_than_the_far_ear() {
        let near_ear = shelf(0.2, 10.0, HEAD_RADIUS_M, None);
        let far_ear = shelf(0.2, 170.0, HEAD_RADIUS_M, None);
        assert!(near_ear.dc_db > 3.0, "near ear DC {}", near_ear.dc_db);
        assert!(near_ear.dc_db > far_ear.dc_db, "{near_ear:?} vs {far_ear:?}");
        // and the effect grows as the source comes closer
        let closer = shelf(0.12, 10.0, HEAD_RADIUS_M, None);
        assert!(closer.dc_db > near_ear.dc_db);
        assert!(near_ear.fc_hz > 20.0 && near_ear.fc_hz < 18000.0);
    }

    #[test]
    fn a_finite_reference_is_flat_at_and_beyond_it() {
        assert_eq!(magnitude_db(1.0, 30.0, 500.0, HEAD_RADIUS_M, Some(1.0)), 0.0);
        assert_eq!(shelf(1.5, 30.0, HEAD_RADIUS_M, Some(1.0)), Shelf { dc_db: 0.0, hf_db: 0.0, fc_hz: 1000.0 });
        // closer than the reference still boosts the near ear, by less than against an infinite reference
        let finite = magnitude_db(0.2, 10.0, 100.0, HEAD_RADIUS_M, Some(1.0));
        let infinite = magnitude_db(0.2, 10.0, 100.0, HEAD_RADIUS_M, None);
        assert!(finite > 3.0 && finite < infinite, "{finite} vs {infinite}");
    }
}

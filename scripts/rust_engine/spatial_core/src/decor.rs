//! A seeded all-pass decorrelator with a transient ducker, for widening a bed or a set of speaker feeds
//! without smearing attacks.
//!
//! Each channel runs its own cascade of second-order all-pass sections. Each section is centred on a frequency
//! drawn by the seed, uniformly on a log axis between `f_lo` and `f_hi`, with a bandwidth that is a
//! random fraction of that frequency, so the group delay it adds is a few cycles of its own band at every
//! frequency (Kendall 1995; Schlecht and Habets 2017 for all-pass decorrelation). The magnitude response is
//! flat by construction; only the phase differs between channels.
//!
//! A decorrelated attack loses its edge, so a ducker follows each channel's envelope twice: a fast follower
//! (attack and release in milliseconds) and a slow one. While the fast one rises above `duck_ratio` times
//! the slow one, a transient is under way and the wet part is pulled back toward the dry signal by the same
//! ratio; the gain glides back with `duck_release`. Output is `x + amount * g * (allpass(x) - x)`.

use core::f64::consts::PI;

/// What the decorrelator does; every value comes from the caller's preset.
#[derive(Clone, Copy, Debug)]
pub struct DecorParams {
    /// Number of all-pass sections per channel.
    pub sections: usize,
    /// Lowest and highest section centre, Hz.
    pub f_lo: f64,
    pub f_hi: f64,
    /// Seed of the per-channel pole layout; the same seed gives the same filters.
    pub seed: u64,
    /// 0 = dry, 1 = fully decorrelated between transients.
    pub amount: f64,
    /// Fast/slow envelope ratio above which the wet part is ducked; 0 turns the ducker off.
    pub duck_ratio: f64,
    /// Fast follower attack and release, and the gain's release, in seconds.
    pub fast_attack_s: f64,
    pub fast_release_s: f64,
    pub slow_s: f64,
    pub duck_release_s: f64,
}

impl Default for DecorParams {
    fn default() -> Self {
        DecorParams {
            sections: 8,
            f_lo: 200.0,
            f_hi: 12000.0,
            seed: 1,
            amount: 1.0,
            duck_ratio: 2.0,
            fast_attack_s: 0.0005,
            fast_release_s: 0.015,
            slow_s: 0.08,
            duck_release_s: 0.05,
        }
    }
}

#[derive(Clone, Copy, Default)]
struct Section {
    a1: f64,
    a2: f64,
    s1: f64,
    s2: f64,
}

impl Section {
    #[inline]
    fn tick(&mut self, x: f64) -> f64 {
        // numerator a2 + a1 z^-1 + z^-2 over 1 + a1 z^-1 + a2 z^-2
        let y = self.a2 * x + self.s1;
        self.s1 = self.a1 * x - self.a1 * y + self.s2;
        self.s2 = x - self.a2 * y;
        y
    }
}

#[derive(Clone, Copy, Default)]
struct Duck {
    fast: f64,
    slow: f64,
    g: f64,
}

/// SplitMix64, a small seeded generator so the filters are the same on every platform.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^= z >> 31;
        (z >> 11) as f64 / (1u64 << 53) as f64
    }
}

pub struct Decorrelator {
    ch: usize,
    p: DecorParams,
    sec: Vec<Section>,
    duck: Vec<Duck>,
    fa: f64,
    fr: f64,
    sa: f64,
    gr: f64,
}

fn coef(tau_s: f64, sr: f64) -> f64 {
    if tau_s <= 0.0 {
        0.0
    } else {
        (-1.0 / (tau_s * sr)).exp()
    }
}

impl Decorrelator {
    pub fn new(channels: usize, sr: f64, p: DecorParams) -> Self {
        let n = p.sections.max(1);
        let f_hi = p.f_hi.min(0.45 * sr).max(p.f_lo * 1.01);
        let f_lo = p.f_lo.max(10.0);
        let mut sec = vec![Section::default(); channels * n];
        for c in 0..channels {
            let mut rng = Rng(p.seed.wrapping_mul(0x2545_F491_4F6C_DD1D).wrapping_add(c as u64 + 1));
            for slot in sec[c * n..(c + 1) * n].iter_mut() {
                // centres drawn independently on a log axis: how many sections lie below a frequency, and so the
                // phase there, then differs between channels (one centre per fixed slot would give every
                // channel nearly the same phase curve)
                let t = rng.next();
                let f = f_lo * (f_hi / f_lo).powf(t);
                let bw = f * (0.3 + 0.5 * rng.next());
                let r = (-PI * bw / sr).exp();
                let th = 2.0 * PI * f / sr;
                *slot = Section { a1: -2.0 * r * th.cos(), a2: r * r, s1: 0.0, s2: 0.0 };
            }
        }
        Decorrelator {
            ch: channels,
            p: DecorParams { sections: n, ..p },
            sec,
            duck: vec![Duck { g: 1.0, ..Duck::default() }; channels],
            fa: coef(p.fast_attack_s, sr),
            fr: coef(p.fast_release_s, sr),
            sa: coef(p.slow_s, sr),
            gr: coef(p.duck_release_s, sr),
        }
    }

    pub fn channels(&self) -> usize {
        self.ch
    }

    pub fn reset(&mut self) {
        for s in &mut self.sec {
            s.s1 = 0.0;
            s.s2 = 0.0;
        }
        for d in &mut self.duck {
            *d = Duck { g: 1.0, ..Duck::default() };
        }
    }

    /// Process one channel's block in place.
    pub fn process_channel(&mut self, c: usize, x: &mut [f32]) {
        let n = self.p.sections;
        let amount = self.p.amount;
        let ratio = self.p.duck_ratio;
        let (fa, fr, sa, gr) = (self.fa, self.fr, self.sa, self.gr);
        let secs = &mut self.sec[c * n..(c + 1) * n];
        let d = &mut self.duck[c];
        for v in x.iter_mut() {
            let dry = *v as f64;
            let mut w = dry;
            for s in secs.iter_mut() {
                w = s.tick(w);
            }
            let mut g = 1.0;
            if ratio > 0.0 {
                let a = dry.abs();
                d.fast = if a > d.fast { fa * d.fast + (1.0 - fa) * a } else { fr * d.fast + (1.0 - fr) * a };
                d.slow = sa * d.slow + (1.0 - sa) * a;
                let r = d.fast / (d.slow + 1e-9);
                let target = if r > ratio { ratio / r } else { 1.0 };
                // drop at once, recover with the release
                d.g = if target < d.g { target } else { gr * d.g + (1.0 - gr) * target };
                g = d.g;
            }
            *v = (dry + amount * g * (w - dry)) as f32;
        }
    }

    /// Process `[channel][n]` channel-major data in place.
    pub fn process(&mut self, data: &mut [f32], n: usize) {
        assert_eq!(data.len(), self.ch * n, "Decorrelator: data is not channels x n");
        for c in 0..self.ch {
            self.process_channel(c, &mut data[c * n..(c + 1) * n]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn noise(n: usize) -> Vec<f32> {
        let mut r = Rng(42);
        (0..n).map(|_| (r.next() * 2.0 - 1.0) as f32).collect()
    }

    fn corr(a: &[f32], b: &[f32]) -> f64 {
        let (mut ab, mut aa, mut bb) = (0.0, 0.0, 0.0);
        for (x, y) in a.iter().zip(b) {
            ab += (*x as f64) * (*y as f64);
            aa += (*x as f64).powi(2);
            bb += (*y as f64).powi(2);
        }
        ab / (aa * bb).sqrt()
    }

    #[test]
    fn decorrelates_and_keeps_energy() {
        let sr = 48000.0;
        let n = 48000;
        let x = noise(n);
        let mut data: Vec<f32> = x.iter().chain(x.iter()).copied().collect();
        let mut d = Decorrelator::new(2, sr, DecorParams { duck_ratio: 0.0, sections: 12, ..Default::default() });
        d.process(&mut data, n);
        let (l, r) = data.split_at(n);
        let c = corr(l, r);
        assert!(c.abs() < 0.3, "channels still correlated: {c}");
        let ex: f64 = x.iter().map(|v| (*v as f64).powi(2)).sum();
        let el: f64 = l.iter().map(|v| (*v as f64).powi(2)).sum();
        assert!((el / ex - 1.0).abs() < 0.1, "energy changed by {}", el / ex);
    }

    #[test]
    fn ducker_keeps_an_attack_dry() {
        let sr = 48000.0;
        let mut x = vec![0.0f32; 4800];
        x[2400] = 1.0; // a click after silence
        let mut y = x.clone();
        let mut d = Decorrelator::new(1, sr, DecorParams::default());
        d.process_channel(0, &mut y);
        assert!((y[2400] - 1.0).abs() < 0.05, "the click lost its edge: {}", y[2400]);
    }

    #[test]
    fn same_seed_same_output() {
        let x = noise(1000);
        let mut a = x.clone();
        let mut b = x.clone();
        Decorrelator::new(1, 44100.0, DecorParams::default()).process_channel(0, &mut a);
        Decorrelator::new(1, 44100.0, DecorParams::default()).process_channel(0, &mut b);
        assert_eq!(a, b);
    }
}

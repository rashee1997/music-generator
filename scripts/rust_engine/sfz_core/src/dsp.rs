//! The small DSP pieces `sfz_py` takes from numpy and scipy: RBJ biquad coefficients, the 8th-order Butterworth
//! anti-alias low-pass (`scipy.signal.butter(8, fc, fs=fs, output='sos')` + `sosfilt`), equal-power pan, the SFZ
//! crossfade gain law and the auto-loop crossfade.

use std::f64::consts::PI;

/// RBJ cookbook coefficients (b0, b1, b2, a1, a2), normalised by a0, as `sfz_py._biquad`. None for an unknown type.
pub fn biquad(kind: &str, fc: f64, q: f64, sr: f64) -> Option<[f64; 5]> {
    let fc = fc.clamp(20.0, sr * 0.49);
    let w0 = 2.0 * PI * fc / sr;
    let (cw, sw) = (w0.cos(), w0.sin());
    let alpha = sw / (2.0 * q.max(1e-3));
    let a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha];
    let b = if kind.starts_with("lpf") || kind.starts_with("lp") {
        [(1.0 - cw) / 2.0, 1.0 - cw, (1.0 - cw) / 2.0]
    } else if kind.starts_with("hpf") || kind.starts_with("hp") {
        [(1.0 + cw) / 2.0, -(1.0 + cw), (1.0 + cw) / 2.0]
    } else if kind.starts_with("bpf") || kind.starts_with("bp") {
        [alpha, 0.0, -alpha]
    } else if kind.starts_with("brf") || kind.starts_with("br") || kind.starts_with("notch") {
        [1.0, -2.0 * cw, 1.0]
    } else {
        return None;
    };
    let a0 = a[0];
    Some([b[0] / a0, b[1] / a0, b[2] / a0, a[1] / a0, a[2] / a0])
}

/// The two section Qs of a 4th-order Butterworth (`sfz_py.BUTTER4_Q`).
pub const BUTTER4_Q: [f64; 2] = [0.5412, 1.3066];

/// Run biquads in series over interleaved stereo f32, in f64 state (transposed direct form II).
pub fn biquads_stereo(y: &mut [f32], bqs: &[[f64; 5]]) {
    for bq in bqs {
        let [b0, b1, b2, a1, a2] = *bq;
        let (mut l1, mut l2, mut r1, mut r2) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
        for fr in y.chunks_exact_mut(2) {
            let (xl, xr) = (fr[0] as f64, fr[1] as f64);
            let ol = b0 * xl + l1;
            let or = b0 * xr + r1;
            l1 = b1 * xl - a1 * ol + l2;
            r1 = b1 * xr - a1 * or + r2;
            l2 = b2 * xl - a2 * ol;
            r2 = b2 * xr - a2 * or;
            if l1.abs() < 1e-300 { l1 = 0.0; }
            if l2.abs() < 1e-300 { l2 = 0.0; }
            if r1.abs() < 1e-300 { r1 = 0.0; }
            if r2.abs() < 1e-300 { r2 = 0.0; }
            fr[0] = ol as f32;
            fr[1] = or as f32;
        }
    }
}

/// `scipy.signal.butter(8, fc, 'lowpass', fs=fs, output='sos')`: the bilinear transform of the analog prototype
/// with the cutoff prewarped, four sections ordered from the pole farthest from the unit circle to the nearest
/// (`zpk2sos`'s 'nearest' pairing), the overall gain in the first section. Each section is (b0, b1, b2, a1, a2).
pub fn butter8_lowpass(fc: f64, fs: f64) -> [[f64; 5]; 4] {
    const N: usize = 8;
    let wn = 2.0 * fc / fs; // scipy normalises by Nyquist and designs at fs = 2
    let warped = 4.0 * (PI * wn / 2.0).tan();
    // analog prototype poles -exp(j pi m / 2N), m = -N+1, -N+3, ..., N-1; the upper half-plane ones
    let mut poles: Vec<(f64, f64)> = Vec::new(); // digital poles with im > 0
    let mut k_den_re = 1.0f64; // prod(4 - p) over all poles (real, as the poles come in conjugate pairs)
    let mut k_den_im = 0.0f64;
    for i in 0..N {
        let m = -(N as f64) + 1.0 + 2.0 * i as f64;
        let ang = PI * m / (2.0 * N as f64);
        let (pr, pi) = (-ang.cos() * warped, -ang.sin() * warped);
        // (4 - p)
        let (dr, di) = (4.0 - pr, -pi);
        let (nr, ni) = (k_den_re * dr - k_den_im * di, k_den_re * di + k_den_im * dr);
        k_den_re = nr;
        k_den_im = ni;
        // z = (4 + p) / (4 - p)
        let (ar, ai) = (4.0 + pr, pi);
        let den = dr * dr + di * di;
        let zr = (ar * dr + ai * di) / den;
        let zi = (ai * dr - ar * di) / den;
        if zi > 0.0 {
            poles.push((zr, zi));
        }
    }
    let _ = k_den_im;
    let k = warped.powi(N as i32) / k_den_re;
    poles.sort_by(|a, b| {
        let ma = (a.0 * a.0 + a.1 * a.1).sqrt();
        let mb = (b.0 * b.0 + b.1 * b.1).sqrt();
        ma.partial_cmp(&mb).unwrap()
    });
    let mut sos = [[0.0; 5]; 4];
    for (s, &(re, im)) in poles.iter().enumerate() {
        let g = if s == 0 { k } else { 1.0 };
        sos[s] = [g, 2.0 * g, g, -2.0 * re, re * re + im * im];
    }
    sos
}

/// `sosfilt(sos, x, axis=0)` on interleaved stereo f32, computed in f64 and stored as f32 at the end.
pub fn sosfilt_stereo(x: &[f32], sos: &[[f64; 5]]) -> Vec<f32> {
    let frames = x.len() / 2;
    let mut out = vec![0f32; x.len()];
    let mut z = vec![[0.0f64; 4]; sos.len()]; // (l1, l2, r1, r2) per section
    for f in 0..frames {
        let mut l = x[f * 2] as f64;
        let mut r = x[f * 2 + 1] as f64;
        for (s, c) in sos.iter().enumerate() {
            let [b0, b1, b2, a1, a2] = *c;
            let st = &mut z[s];
            let ol = b0 * l + st[0];
            st[0] = b1 * l - a1 * ol + st[1];
            st[1] = b2 * l - a2 * ol;
            let or = b0 * r + st[2];
            st[2] = b1 * r - a1 * or + st[3];
            st[3] = b2 * r - a2 * or;
            l = ol;
            r = or;
        }
        out[f * 2] = l as f32;
        out[f * 2 + 1] = r as f32;
    }
    out
}

/// Equal-power pan (-100 hard left, 0 centre, 100 hard right), `sfz_py._pan_gains`.
pub fn pan_gains(pan: f64) -> [f32; 2] {
    let th = (pan.clamp(-100.0, 100.0) + 100.0) / 200.0 * (PI / 2.0);
    [(th.cos() * 2f64.sqrt()) as f32, (th.sin() * 2f64.sqrt()) as f32]
}

/// SFZ crossfade gain for a controller or velocity value: in over [lo_in, hi_in], out over [lo_out, hi_out];
/// `power` is the equal-power curve (sqrt), else linear (`sfz_py._xf_gain`).
pub fn xf_gain(x: f64, lo_in: f64, hi_in: f64, lo_out: f64, hi_out: f64, power: bool) -> f64 {
    let mut g = 1.0;
    if hi_in > lo_in {
        g *= ((x - lo_in) / (hi_in - lo_in)).clamp(0.0, 1.0);
    } else if hi_in == lo_in && hi_in > 0.0 {
        g *= if x >= hi_in { 1.0 } else { 0.0 };
    }
    if hi_out > lo_out {
        g *= ((hi_out - x) / (hi_out - lo_out)).clamp(0.0, 1.0);
    } else if hi_out == lo_out && lo_out < 127.0 {
        g *= if x <= lo_out { 1.0 } else { 0.0 };
    }
    if power {
        g.sqrt()
    } else {
        g
    }
}

/// A copy of the sample whose loop end is equal-power crossfaded into the audio before the loop start
/// (`sfz_py._xfade_loop`), so the jump from `le` back to `ls` is seamless.
pub fn xfade_loop(data: &[f32], ls: usize, le: usize, xf: usize) -> Vec<f32> {
    let xf = xf.min(ls).min(le.saturating_sub(ls).saturating_sub(1));
    let mut out = data.to_vec();
    if xf >= 16 {
        let pi = std::f32::consts::PI; // numpy computes t * np.pi in f32 here (t is an f32 array)
        for i in 0..xf {
            let t = crate::voice::linspace_at(0.0, 1.0, xf, i) as f32;
            let (fo, fi) = ((t * pi / 2.0).cos(), (t * pi / 2.0).sin());
            let a = le - xf + 1 + i;
            let b = ls - xf + 1 + i;
            for c in 0..2 {
                out[a * 2 + c] = data[a * 2 + c] * fo + data[b * 2 + c] * fi;
            }
        }
    }
    out
}

/// `np.interp` over breakpoints sorted by x (held flat past both ends).
pub fn interp_points(x: f64, pts: &[(f64, f64)]) -> f64 {
    if pts.is_empty() {
        return 0.0;
    }
    if x <= pts[0].0 {
        return pts[0].1;
    }
    let last = pts[pts.len() - 1];
    if x >= last.0 {
        return last.1;
    }
    let j = pts.partition_point(|p| p.0 <= x) - 1;
    let (x0, y0) = pts[j];
    let (x1, y1) = pts[j + 1];
    if x1 <= x0 {
        return y1;
    }
    y0 + (y1 - y0) * (x - x0) / (x1 - x0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn butter8_matches_scipy() {
        // scipy.signal.butter(8, 1000, fs=44100, output='sos')
        let sos = butter8_lowpass(1000.0, 44100.0);
        assert!((sos[0][0] / 4.664617116653e-10 - 1.0).abs() < 1e-9, "{}", sos[0][0]);
        assert!((sos[0][3] + 1.737728550766).abs() < 1e-11);
        assert!((sos[3][4] - 0.9460899660849).abs() < 1e-11);
        // unity gain at DC
        let mut g = 1.0;
        for s in &sos {
            g *= (s[0] + s[1] + s[2]) / (1.0 + s[3] + s[4]);
        }
        assert!((g - 1.0).abs() < 1e-9, "{g}");
    }

    #[test]
    fn xf_law() {
        assert_eq!(xf_gain(64.0, 0.0, 127.0, 127.0, 127.0, false), 64.0 / 127.0);
        assert_eq!(xf_gain(10.0, 0.0, 0.0, 0.0, 64.0, true), (54.0f64 / 64.0).sqrt());
    }
}

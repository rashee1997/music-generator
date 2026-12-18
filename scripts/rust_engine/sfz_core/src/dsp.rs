//! The small DSP pieces `sfz_py` takes from numpy and scipy: RBJ biquad coefficients, the 8th-order Butterworth
//! anti-alias low-pass (`scipy.signal.butter(8, fc, fs=fs, output='sos')` + `sosfilt`), equal-power pan, the SFZ
//! crossfade gain law and the auto-loop crossfade.

use std::f64::consts::PI;

/// The SFZ `fil_type` values this engine plays (`docs/plans/sfz-parity-01-filters.md`). A region with any other
/// value is reported in the opcode report (`fil_type=<name>`) and plays unfiltered, never as lpf_2p by accident.
pub const FILTER_TYPES: &[&str] = &[
    "lpf_1p", "hpf_1p", "lpf_2p", "hpf_2p", "bpf_2p", "brf_2p", "lpf_4p", "hpf_4p", "lpf_6p", "hpf_6p", "pkf_2p",
    "peq", "lsh", "hsh",
];

pub fn is_filter_type(kind: &str) -> bool {
    FILTER_TYPES.contains(&kind)
}

/// RBJ cookbook coefficients (b0, b1, b2, a1, a2), normalised by a0, as `sfz_py._biquad`. None for an unknown type.
/// `gain_db` is used by the peaking (`pkf_2p`, `peq`) and shelving (`lsh`, `hsh`) types (`fil_gain`); `*_1p` types
/// use the bilinear one-pole forms. The second filter's `peq` is the same as `pkf_2p`.
pub fn biquad_gain(kind: &str, fc: f64, q: f64, gain_db: f64, sr: f64) -> Option<[f64; 5]> {
    let fc = fc.clamp(20.0, sr * 0.49);
    if kind == "lpf_1p" || kind == "hpf_1p" {
        // bilinear transform of 1/(s+1) and s/(s+1): one pole, 6 dB/octave
        let k = (PI * fc / sr).tan();
        let a1 = (k - 1.0) / (k + 1.0);
        return Some(if kind == "lpf_1p" {
            [k / (1.0 + k), k / (1.0 + k), 0.0, a1, 0.0]
        } else {
            [1.0 / (1.0 + k), -1.0 / (1.0 + k), 0.0, a1, 0.0]
        });
    }
    let w0 = 2.0 * PI * fc / sr;
    let (cw, sw) = (w0.cos(), w0.sin());
    if kind == "pkf_2p" || kind == "peq" {
        let a = 10f64.powf(gain_db / 40.0);
        let alpha = sw / (2.0 * q.max(1e-3));
        let b = [1.0 + alpha * a, -2.0 * cw, 1.0 - alpha * a];
        let d = [1.0 + alpha / a, -2.0 * cw, 1.0 - alpha / a];
        return Some([b[0] / d[0], b[1] / d[0], b[2] / d[0], d[1] / d[0], d[2] / d[0]]);
    }
    if kind == "lsh" || kind == "hsh" {
        // RBJ shelving with slope S = 1 (`alpha = sin(w0)/2 * sqrt((A + 1/A)(1/S - 1) + 2)`)
        let a = 10f64.powf(gain_db / 40.0);
        let sa = 2.0 * a.sqrt() * sw / 2.0 * 2f64.sqrt();
        let (b, d) = if kind == "lsh" {
            (
                [a * ((a + 1.0) - (a - 1.0) * cw + sa), 2.0 * a * ((a - 1.0) - (a + 1.0) * cw), a * ((a + 1.0) - (a - 1.0) * cw - sa)],
                [(a + 1.0) + (a - 1.0) * cw + sa, -2.0 * ((a - 1.0) + (a + 1.0) * cw), (a + 1.0) + (a - 1.0) * cw - sa],
            )
        } else {
            (
                [a * ((a + 1.0) + (a - 1.0) * cw + sa), -2.0 * a * ((a - 1.0) + (a + 1.0) * cw), a * ((a + 1.0) + (a - 1.0) * cw - sa)],
                [(a + 1.0) - (a - 1.0) * cw + sa, 2.0 * ((a - 1.0) - (a + 1.0) * cw), (a + 1.0) - (a - 1.0) * cw - sa],
            )
        };
        return Some([b[0] / d[0], b[1] / d[0], b[2] / d[0], d[1] / d[0], d[2] / d[0]]);
    }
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

/// `biquad_gain` with no gain (`fil_gain = 0`): every two-pole type.
pub fn biquad(kind: &str, fc: f64, q: f64, sr: f64) -> Option<[f64; 5]> {
    biquad_gain(kind, fc, q, 0.0, sr)
}

/// The Butterworth section Qs of a 4-pole and a 6-pole filter (`lpf_4p`, `hpf_4p`, `lpf_6p`, `hpf_6p`).
pub const BUTTER6_Q: [f64; 3] = [0.5176, 0.7071, 1.9319];

/// The biquad sections one SFZ filter type is (filter 1 or 2): one section for a two-pole type, two for a 4-pole
/// type, three for a 6-pole type; [] for an unsupported type. `q` is the resonance-derived Q of a two-pole type;
/// the multi-pole types use the Butterworth Qs. Shared with `sfz_py._filter_sections`.
pub fn filter_sections(kind: &str, fc: f64, q: f64, gain_db: f64, sr: f64) -> Vec<[f64; 5]> {
    let mk = |k: &str, qq: f64| biquad_gain(k, fc, qq, 0.0, sr).into_iter().collect::<Vec<_>>();
    match kind {
        "lpf_4p" => BUTTER4_Q.iter().flat_map(|&qq| mk("lpf_2p", qq)).collect(),
        "hpf_4p" => BUTTER4_Q.iter().flat_map(|&qq| mk("hpf_2p", qq)).collect(),
        "lpf_6p" => BUTTER6_Q.iter().flat_map(|&qq| mk("lpf_2p", qq)).collect(),
        "hpf_6p" => BUTTER6_Q.iter().flat_map(|&qq| mk("hpf_2p", qq)).collect(),
        k if is_filter_type(k) => biquad_gain(k, fc, q, gain_db, sr).into_iter().collect(),
        _ => Vec::new(),
    }
}

/// The two section Qs of a 4th-order Butterworth (`sfz_py.BUTTER4_Q`).
pub const BUTTER4_Q: [f64; 2] = [0.5412, 1.3066];

/// Run biquads in series over interleaved stereo f32, in f64 state (transposed direct form II).
/// A4 LFO waves (sfizz/ARIA numbers, `LFO.cpp::evalWave`): 0 triangle, 1 sine, 2 pulse 75, 3 square,
/// 4 pulse 25, 5 pulse 12.5, 6 ramp, 7 saw. Uses the raw phase `u` in `[0, 1)`; the pulses are unipolar
/// (0..1), all others bipolar (-1..1). Any other number is triangle-shaped after wrap, as sfizz's switch
/// defaults defensively (wave 12 sample-&-hold has no holder here and is asibo triangle).
pub fn lfo_wave(wave: i32, u: f64) -> f64 {
    match wave {
        1 => { // sine: -4 x (1 - |x|), x = 2u - 1
            let x = 2.0 * u - 1.0;
            -4.0 * x * (1.0 - x.abs())
        }
        2 => if u < 0.75 { 1.0 } else { -1.0 },   // pulse 75
        3 => if u < 0.5 { 1.0 } else { -1.0 },    // square
        4 => if u < 0.25 { 1.0 } else { -1.0 },   // pulse 25
        5 => if u < 0.125 { 1.0 } else { -1.0 },  // pulse 12.5
        6 => 2.0 * u - 1.0,                       // ramp
        7 => 1.0 - 2.0 * u,                       // saw
        _ => if u < 0.5 { 4.0 * u - 1.0 } else { 3.0 - 4.0 * u }, // triangle
    }
}

/// A4 EQ (`eqN_type`/`eqN_freq`/`eqN_bw`/`eqN_gain`): the RBJ Audio EQ Cookbook biquads (W3C `audio-eq-cookbook`),
/// normalised by a0, as in `sfz_py._eq_coeffs`. `kind` is `peak` (default), `lshelf` or `hshelf`; `bw` in octaves
/// (0.001..4) enters through the cookbook's bandwidth alpha `sin(w0) * sinh((ln2/2) * bw * w0 / sin(w0))`, and
/// the shelf slope is the bandwidth-driven one (the cookbook notes only `S = 1` is strictly monotonic, so a
/// bandwidth shelf can overshoot slightly near the corner, as this one does). Returns `(b0, b1, b2, a1, a2)`.
pub fn eq_biquad(kind: &str, freq: f64, bw: f64, gain: f64, sr: f64) -> [f64; 5] {
    let f0 = freq.clamp(0.5, 0.495 * sr);
    let bw = bw.clamp(0.001, 4.0);
    let g = 10f64.powf(gain / 40.0);
    let w0 = 2.0 * PI * f0 / sr;
    let (cw, sw) = (w0.cos(), w0.sin());
    let alpha = sw * ((0.5 * std::f64::consts::LN_2 * bw) * w0 / sw.max(1e-9)).sinh();
    let sa = 2.0 * g.sqrt() * alpha;
    let (mut b0, mut b1, mut b2, a0, a1, a2) = match kind {
        "lshelf" => {
            let a = [g * ((g + 1.0) - (g - 1.0) * cw + sa),
                     2.0 * g * ((g - 1.0) - (g + 1.0) * cw),
                     g * ((g + 1.0) - (g - 1.0) * cw - sa)];
            let d = [(g + 1.0) + (g - 1.0) * cw + sa,
                     -2.0 * ((g - 1.0) + (g + 1.0) * cw),
                     (g + 1.0) + (g - 1.0) * cw - sa];
            (a[0], a[1], a[2], d[0], d[1], d[2])
        }
        "hshelf" => {
            let a = [g * ((g + 1.0) + (g - 1.0) * cw + sa),
                     -2.0 * g * ((g - 1.0) + (g + 1.0) * cw),
                     g * ((g + 1.0) + (g - 1.0) * cw - sa)];
            let d = [(g + 1.0) - (g - 1.0) * cw + sa,
                     2.0 * ((g - 1.0) - (g + 1.0) * cw),
                     (g + 1.0) - (g - 1.0) * cw - sa];
            (a[0], a[1], a[2], d[0], d[1], d[2])
        }
        _ => { // peak (default for any unknown type, as sfizz's EqType default)
            (1.0 + alpha * g, -2.0 * cw, 1.0 - alpha * g,
             1.0 + alpha / g, -2.0 * cw, 1.0 - alpha / g)
        }
    };
    b0 /= a0; b1 /= a0; b2 /= a0;
    [b0, b1, b2, a1 / a0, a2 / a0]
}

/// Apply one biquad section to a mono buffer, carrying the two state samples.
pub fn biquad_run(x: &[f64], bq: [f64; 5], st: &mut [f64; 2]) -> Vec<f64> {
    x.iter().map(|&x| {
        let y = bq[0] * x + st[0];
        st[0] = bq[1] * x - bq[3] * y + st[1];
        st[1] = bq[2] * x - bq[4] * y;
        y
    }).collect()
}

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

/// `np.interp` over breakpoints sorted by x (held flat past both ends). One implementation: `json::interp`.
pub fn interp_points(x: f64, pts: &[(f64, f64)]) -> f64 {
    crate::json::interp(pts, x)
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

    // A1 filter types
    #[test]
    fn filter_one_pole_dc_and_nyquist() {
        // lpf_1p at 1 kHz / 44.1 kHz: DC gain 1, Nyquist gain ~k/(1+k)
        let b = biquad("lpf_1p", 1000.0, 0.7071, 44100.0).unwrap();
        let dc = (b[0] + b[1] + b[2]) / (1.0 + b[3] + b[4]);
        assert!((dc - 1.0).abs() < 1e-12, "{dc}");
        let h = biquad("hpf_1p", 1000.0, 0.7071, 44100.0).unwrap();
        let dc_h = (h[0] + h[1] + h[2]) / (1.0 + h[3] + h[4]);
        assert!(dc_h.abs() < 1e-12, "{dc_h}");
    }

    #[test]
    fn filter_sections_counts() {
        assert_eq!(filter_sections("lpf_2p", 1000.0, 0.7071, 0.0, 44100.0).len(), 1);
        assert_eq!(filter_sections("lpf_4p", 1000.0, 0.7071, 0.0, 44100.0).len(), 2);
        assert_eq!(filter_sections("lpf_6p", 1000.0, 0.7071, 0.0, 44100.0).len(), 3);
        assert_eq!(filter_sections("hpf_6p", 1000.0, 0.7071, 0.0, 44100.0).len(), 3);
        assert_eq!(filter_sections("pkf_2p", 1000.0, 0.7071, 6.0, 44100.0).len(), 1);
        assert_eq!(filter_sections("lsh", 1000.0, 0.7071, 6.0, 44100.0).len(), 1);
        assert_eq!(filter_sections("hsh", 1000.0, 0.7071, 6.0, 44100.0).len(), 1);
        assert_eq!(filter_sections("comb", 1000.0, 0.7071, 0.0, 44100.0).len(), 0);
        assert!(!is_filter_type("comb"));
        assert!(is_filter_type("lpf_1p"));
    }

    #[test]
    fn filter_peaking_gain_at_centre() {
        // pkf_2p with +6 dB at its centre frequency gives ~+6 dB at fc
        let b = biquad_gain("pkf_2p", 1000.0, 1.0, 6.0, 44100.0).unwrap();
        let w0 = 2.0 * std::f64::consts::PI * 1000.0 / 44100.0;
        // response at w0: |H(e^jw0)|
        let cos = w0.cos();
        let sin = w0.sin();
        let num = ((b[0] + b[1] * cos + b[2] * (2.0 * cos * cos - 1.0)).powi(2)
            + (b[1] * sin + b[2] * 2.0 * sin * cos).powi(2)).sqrt();
        let den = ((1.0 + b[3] * cos + b[4] * (2.0 * cos * cos - 1.0)).powi(2)
            + (b[3] * sin + b[4] * 2.0 * sin * cos).powi(2)).sqrt();
        let db = 20.0 * (num / den).log10();
        assert!((db - 6.0).abs() < 0.5, "{db}");
    }

    #[test]
    fn lfo_wave_shapes() {
        // triangle: 0->-1, 0.25->0, 0.5->1, 0.75->0
        assert!((lfo_wave(0, 0.0) + 1.0).abs() < 1e-12);
        assert!(lfo_wave(0, 0.25).abs() < 1e-12);
        assert!((lfo_wave(0, 0.5) - 1.0).abs() < 1e-12);
        // sine: sfizz's -4x(1-|x|) form peaks at u=0.25 (+1) and u=0.75 (-1)
        assert!((lfo_wave(1, 0.25) - 1.0).abs() < 1e-12);
        assert!((lfo_wave(1, 0.75) + 1.0).abs() < 1e-12);
        assert!(lfo_wave(1, 0.0).abs() < 1e-12);
        // pulses are unipolar: high for frac < width
        assert_eq!(lfo_wave(2, 0.5), 1.0);
        assert_eq!(lfo_wave(2, 0.8), -1.0);
        assert_eq!(lfo_wave(5, 0.1), 1.0);
        assert_eq!(lfo_wave(5, 0.2), -1.0);
        // square
        assert_eq!(lfo_wave(3, 0.5), -1.0);
        // ramp and saw are the two bipolar ramps
        assert!(lfo_wave(6, 0.0) < -0.9 && lfo_wave(6, 0.9) > 0.7);
        assert!(lfo_wave(7, 0.0) > 0.9 && lfo_wave(7, 0.9) < -0.7);
    }

    #[test]
    fn eq_peak_gives_its_gain_at_centre() {
        let b = eq_biquad("peak", 1000.0, 1.0, 6.0, 44100.0);
        let w0 = 2.0 * std::f64::consts::PI * 1000.0 / 44100.0;
        let (cos, sin) = (w0.cos(), w0.sin());
        let num = ((b[0] + b[1] * cos + b[2] * (2.0 * cos * cos - 1.0)).powi(2)
            + (b[1] * sin + b[2] * 2.0 * sin * cos).powi(2)).sqrt();
        let den = ((1.0 + b[3] * cos + b[4] * (2.0 * cos * cos - 1.0)).powi(2)
            + (b[3] * sin + b[4] * 2.0 * sin * cos).powi(2)).sqrt();
        let db = 20.0 * (num / den).log10();
        assert!((db - 6.0).abs() < 0.5, "{db}");
        // a shelf at 100 Hz with +6 dB gives ~+6 dB at DC and ~0 at Nyquist
        let s = eq_biquad("lshelf", 100.0, 1.0, 6.0, 44100.0);
        let (n, d) = (s[0] + s[1] + s[2], 1.0 + s[3] + s[4]);
        let db = 20.0 * (n / d).log10();
        assert!((db - 6.0).abs() < 0.35, "{db}");
    }
}

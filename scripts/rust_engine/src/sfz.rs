//! One SFZ voice, rendered in Rust: the per-note DSP of `scripts/sfz_py.py::_render_voice`.
//!
//! `sfz_py.py` decides *what* plays (the `.sfz` parse, region selection, round robin, keyswitches, crossfades,
//! chokes): that logic is library-agnostic and cheap. What costs is turning one region into audio: the read
//! positions (loop, glide, reverse, release), the amp envelope, the four-point cubic read and the region's
//! filters. Profiling the jaguar_vsco stems put 97% of the SFZ stage inside that function, 63% of it in the
//! per-note filters, which the Python path applies through a padded FFT.
//!
//! Everything up to the filters reproduces the numpy code operation for operation (same f64 positions, same f32
//! cubic arithmetic, `np.interp` and `np.linspace` semantics), so a voice with no filter is bit-identical. The
//! filters run the biquad's difference equation (transposed direct form II, f64) instead of multiplying by its
//! frequency response in a padded FFT: the same filter without the FFT's circular wrap, at O(n) instead of
//! O(n log n). The GIL is released for the whole voice, so stems rendered on several threads really run in parallel.

use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Everything `_render_voice` decides before it touches audio.
pub struct VoicePlan {
    pub start: usize,
    pub stop: usize,
    pub step: f64,
    pub n_hold: usize,
    pub n_rel: usize,
    pub looping: bool,
    pub ls: usize,
    pub le: usize,
    pub reverse: bool,
    pub n_glide: usize,
    pub glide_cents: f64,
    /// delay, hold, attack, decay (seconds), sustain (0..100)
    pub env: [f64; 5],
    pub sr: f64,
    pub end_fade: usize,
    pub gain: f32,
    /// biquads (b0, b1, b2, a1, a2), applied in order
    pub biquads: Vec<[f64; 5]>,
    pub pan: [f32; 2],
}

#[cfg(test)]
/// `np.interp(x, xp, yp)` for increasing `xp` (duplicates allowed), the numpy formula.
fn interp(x: f64, xp: &[f64], yp: &[f64]) -> f64 {
    let n = xp.len();
    if x.is_nan() {
        return x;
    }
    if x >= xp[n - 1] {
        return yp[n - 1];
    }
    if x < xp[0] {
        return yp[0];
    }
    // last j with xp[j] <= x (binary search, as numpy)
    let mut lo = 0usize;
    let mut hi = n - 1;
    while hi - lo > 1 {
        let mid = (lo + hi) / 2;
        if xp[mid] <= x {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    let j = lo;
    if x == xp[j] {
        return yp[j];
    }
    let slope = (yp[j + 1] - yp[j]) / (xp[j + 1] - xp[j]);
    let r = slope * (x - xp[j]) + yp[j];
    if r.is_nan() {
        let r2 = slope * (x - xp[j + 1]) + yp[j + 1];
        if r2.is_nan() && yp[j] == yp[j + 1] {
            return yp[j];
        }
        return r2;
    }
    r
}

/// `np.linspace(a, b, n)` element i (endpoint included, last element exactly b).
#[inline]
fn linspace_at(a: f64, b: f64, n: usize, i: usize) -> f64 {
    if n == 1 {
        return a;
    }
    if i == n - 1 {
        return b;
    }
    let step = (b - a) / ((n - 1) as f64);
    (i as f64) * step + a
}

fn read_positions(p: &VoicePlan) -> (Vec<f64>, Option<usize>) {
    let start = p.start as f64;
    let stop1 = (p.stop - 1) as f64;
    let (ls, le) = (p.ls as f64, p.le as f64);
    let span = (p.le.saturating_sub(p.ls) + 1) as f64;
    let mut idx: Vec<f64> = Vec::with_capacity(p.n_hold + p.n_rel);
    if p.n_glide > 0 {
        // a per-sample rate ramped from glide_cents off pitch to on pitch, then the constant rate; idx is its running sum
        let mut acc = 0.0f64;
        for i in 0..p.n_hold {
            idx.push(start + acc);
            let s = if i < p.n_glide {
                let ramp = p.glide_cents * (1.0 - (i as f64) / (p.n_glide as f64));
                p.step * 2f64.powf(ramp / 1200.0)
            } else {
                p.step
            };
            acc += s;
        }
    } else {
        for i in 0..p.n_hold {
            idx.push(start + p.step * (i as f64));
        }
    }
    if p.reverse {
        for v in idx.iter_mut() {
            *v = stop1 - (*v - start);
        }
    }
    let mut ran_out: Option<usize> = None;
    if p.looping {
        for v in idx.iter_mut() {
            if *v > le {
                *v = ls + (*v - ls).rem_euclid(span);
            }
        }
    } else {
        if !p.reverse {
            ran_out = idx.iter().position(|&v| v > stop1);
        }
        for v in idx.iter_mut() {
            if *v > stop1 {
                *v = stop1;
            }
        }
    }
    if p.n_rel > 0 {
        let last = *idx.last().unwrap();
        if p.looping {
            for k in 1..=p.n_rel {
                // np.mod is non-negative for a positive divisor: a note released before it reached the loop start
                // wraps into the loop, as the Python voice does (Rust's `%` would keep the sign)
                idx.push(ls + ((last - ls) + p.step * (k as f64)).rem_euclid(span));
            }
        } else if p.reverse {
            for k in 1..=p.n_rel {
                idx.push((last - p.step * (k as f64)).max(start));
            }
        } else {
            for k in 1..=p.n_rel {
                let v = last + p.step * (k as f64);
                if ran_out.is_none() && v > stop1 {
                    ran_out = Some(p.n_hold + k - 1);
                }
                idx.push(v.min(stop1));
            }
        }
    }
    (idx, ran_out)
}

fn gains(p: &VoicePlan, ran_out: Option<usize>) -> Vec<f64> {
    let [delay, hold, attack, decay, sustain] = p.env;
    let d = delay.max(0.0);
    let h = hold.max(0.0);
    let a = attack.max(1e-6);
    let dec = decay.max(0.0);
    let sus = sustain.clamp(0.0, 100.0) / 100.0;
    let xp = [0.0, d, d + a, d + a + h, d + a + h + dec, 1e9];
    let yp = [0.0, 0.0, 1.0, 1.0, sus, sus];
    let mut g: Vec<f64> = Vec::with_capacity(p.n_hold + p.n_rel);
    // numpy precomputes the same per-segment slopes when x is longer than xp
    let slopes: Vec<f64> = (0..xp.len() - 1)
        .map(|k| if xp[k + 1] > xp[k] { (yp[k + 1] - yp[k]) / (xp[k + 1] - xp[k]) } else { 0.0 })
        .collect();
    let mut j = 0usize; // last breakpoint with xp[j] <= t; t only grows, so it only moves forward
    for i in 0..p.n_hold {
        let t = (i as f64) / p.sr;
        while j + 1 < xp.len() && xp[j + 1] <= t {
            j += 1;
        }
        g.push(if j + 1 >= xp.len() || t == xp[j] { yp[j] } else { slopes[j] * (t - xp[j]) + yp[j] });
    }
    if p.n_rel > 0 {
        let g0 = g[p.n_hold - 1];
        for i in 0..p.n_rel {
            g.push(linspace_at(g0, 0.0, p.n_rel, i));
        }
    }
    if let Some(r) = ran_out {
        let k = p.end_fade.max(2);
        let a0 = r.saturating_sub(k);
        let m = r - a0;
        for i in 0..m {
            g[a0 + i] *= linspace_at(1.0, 0.0, m, i);
        }
        for v in g[r..].iter_mut() {
            *v = 0.0;
        }
    }
    g
}

/// Four-point cubic Hermite (Catmull-Rom) read, in f32 exactly as `sfz_py._cubic_read` computes it.
#[inline]
fn cubic(src: &[f32], n: usize, ch: usize, pos: f64) -> f32 {
    // positions are never negative (clamped to the sample window), so truncation is the floor; `f64::floor` is a
    // libm call on the x86-64 baseline (no SSE4.1 roundsd) and cost a third of the voice
    let fl = if pos >= 0.0 { (pos as i64) as f64 } else { pos.floor() };
    let i = fl as i64;
    let f = (pos - fl) as f32;
    let at = |k: i64| -> f32 {
        let j = k.clamp(0, n as i64 - 1) as usize;
        src[j * 2 + ch]
    };
    let (x0, x1, x2, x3) = (at(i - 1), at(i), at(i + 1), at(i + 2));
    let c1 = 0.5f32 * (x2 - x0);
    let c2 = x0 - 2.5f32 * x1 + 2.0f32 * x2 - 0.5f32 * x3;
    let c3 = 0.5f32 * (x3 - x0) + 1.5f32 * (x1 - x2);
    ((c3 * f + c2) * f + c1) * f + x1
}

/// Render one voice from an interleaved stereo f32 sample. Returns interleaved stereo f32.
pub fn render_voice(src: &[f32], p: &VoicePlan) -> Vec<f32> {
    let n_src = src.len() / 2;
    let (pos, ran_out) = read_positions(p);
    let g = gains(p, ran_out);
    let m = pos.len();
    let mut y = vec![0f32; m * 2];
    for i in 0..m {
        let gi = g[i] as f32;
        for c in 0..2 {
            y[i * 2 + c] = cubic(src, n_src, c, pos[i]) * gi * p.gain;
        }
    }
    // `_filter_fft` leaves a voice shorter than eight frames unfiltered; so does this
    let biquads: &[[f64; 5]] = if m < 8 { &[] } else { &p.biquads };
    for bq in biquads {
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
            // a decaying tail drives the state into f64 subnormals, ~30x slower per operation on x86; below
            // 1e-300 the state is inaudible by 6000 dB, so it is flushed to zero
            if l1.abs() < 1e-300 { l1 = 0.0; }
            if l2.abs() < 1e-300 { l2 = 0.0; }
            if r1.abs() < 1e-300 { r1 = 0.0; }
            if r2.abs() < 1e-300 { r2 = 0.0; }
            // each pass lands in the f32 voice, as the Python path stores it
            fr[0] = ol as f32;
            fr[1] = or as f32;
        }
    }
    for i in 0..m {
        y[i * 2] *= p.pan[0];
        y[i * 2 + 1] *= p.pan[1];
    }
    y
}

/// Python entry: see `sfz_py._render_voice_rs` for the argument meanings.
#[pyfunction]
#[pyo3(signature = (src, start, stop, step, n_hold, n_rel, looping, ls, le, reverse, n_glide, glide_cents, env, sr, end_fade, gain, biquads, pan))]
#[allow(clippy::too_many_arguments)]
pub fn sfz_voice_f32<'py>(
    py: Python<'py>,
    src: PyReadonlyArray2<'py, f32>,
    start: usize,
    stop: usize,
    step: f64,
    n_hold: usize,
    n_rel: usize,
    looping: bool,
    ls: usize,
    le: usize,
    reverse: bool,
    n_glide: usize,
    glide_cents: f64,
    env: [f64; 5],
    sr: f64,
    end_fade: usize,
    gain: f32,
    biquads: Vec<[f64; 5]>,
    pan: [f32; 2],
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    if src.shape()[1] != 2 {
        return Err(PyValueError::new_err("sfz_voice_f32: the sample must be stereo [n, 2]"));
    }
    if src.shape()[0] == 0 {
        return Err(PyValueError::new_err("sfz_voice_f32: the sample is empty"));
    }
    if n_hold == 0 || stop == 0 || stop <= start || stop > src.shape()[0] {
        return Err(PyValueError::new_err("sfz_voice_f32: empty hold or a sample window outside the sample"));
    }
    if looping && le < ls {
        return Err(PyValueError::new_err("sfz_voice_f32: a looping voice needs loop_end >= loop_start"));
    }
    let view = src.as_array();
    let data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("sfz_voice_f32: sample is not C-contiguous"))?;
    let plan = VoicePlan {
        start, stop, step, n_hold, n_rel, looping, ls, le, reverse, n_glide, glide_cents, env, sr, end_fade, gain,
        biquads, pan,
    };
    let y = py.allow_threads(|| render_voice(data, &plan));
    let m = y.len() / 2;
    let arr = numpy::ndarray::Array2::from_shape_vec((m, 2), y)
        .map_err(|e| PyValueError::new_err(format!("sfz_voice_f32: {e}")))?;
    Ok(PyArray2::from_owned_array_bound(py, arr))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plan(n_hold: usize, n_rel: usize) -> VoicePlan {
        VoicePlan {
            start: 0, stop: 100, step: 1.0, n_hold, n_rel, looping: false, ls: 0, le: 99, reverse: false, n_glide: 0,
            glide_cents: 0.0, env: [0.0, 0.0, 0.0, 0.0, 100.0], sr: 100.0, end_fade: 2, gain: 1.0, biquads: vec![],
            pan: [1.0, 1.0],
        }
    }

    #[test]
    fn interp_matches_numpy_edges() {
        let xp = [0.0, 0.0, 1.0, 2.0];
        let yp = [0.0, 0.0, 1.0, 1.0];
        assert_eq!(interp(0.0, &xp, &yp), 0.0);
        assert_eq!(interp(0.5, &xp, &yp), 0.5);
        assert_eq!(interp(5.0, &xp, &yp), 1.0);
    }

    #[test]
    fn integer_step_reads_the_sample() {
        let src: Vec<f32> = (0..100).flat_map(|i| [i as f32, -(i as f32)]).collect();
        let y = render_voice(&src, &plan(10, 0));
        // attack 1e-6 s: the first sample is gain 0, then full
        assert_eq!(y[0], 0.0);
        assert_eq!(y[2 * 5], 5.0);
        assert_eq!(y[2 * 5 + 1], -5.0);
    }

    #[test]
    fn running_out_fades_to_zero() {
        let src = vec![1.0f32; 200];
        let y = render_voice(&src, &plan(150, 0));
        assert_eq!(y[2 * 120], 0.0);
        assert!(y[2 * 50] > 0.99);
    }

    #[test]
    fn loop_wraps_inside_the_loop() {
        let mut p = plan(400, 10);
        p.looping = true;
        p.ls = 10;
        p.le = 19;
        let (pos, _) = read_positions(&p);
        assert!(pos.iter().all(|&v| v <= 19.0));
        assert!(pos[300] >= 10.0);
    }
}


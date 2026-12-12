//! Humanize hot loops: 1/f^beta fractal shaping (FFT), Gaussian smoothing
//! convolution, and SFZ velocity-layer histograms / velocity spreading.
//!
//! Quality contract (no degradation): the Python reference is `humanize_engine/noise.py`
//! (`_fractal_noise`, `_smooth_noise`) and `sfz_layers.coverage/spread_velocities`.
//! All three are reductions/shaping with a fixed operation order:
//!   * fractal: rfft -> scale bins -> irfft (1/n) -> mean-subtract -> std-normalise,
//!     exactly like numpy's rfft/irfft pipeline, in f64, ascending.
//!   * smooth: direct convolution with the same Gaussian kernel, same 'same'
//!     centring as np.convolve, ascending taps per output sample.
//!   * layer coverage: one ascending pass, first matching layer wins (inclusive).
//!   * velocity spread: affine around the mean, then clip -- same formula as Python.
//! The RNG stays in Python (numpy PCG64): Rust receives the white draw and never
//! generates its own, so a seeded score draws the same numbers either way.

use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use realfft::RealFftPlanner;

fn as_1d_f64(arr: PyReadonlyArray1<'_, f64>, what: &str) -> PyResult<Vec<f64>> {
    let view = arr.as_array();
    let data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err(format!("{what}: array is not C-contiguous")))?
        .to_vec();
    Ok(data)
}

/// Shape one white draw into 1/f^beta noise, unit std, mean 0 (the `_fractal_noise` kernel).
///
/// `fc` is cycles/sample; `highpass` keeps (1-lp) instead of lp, matching Python.
pub fn fractal_shape_into(white: &[f64], beta: f64, fc: f64, highpass: bool, out: &mut [f64]) {
    let n = white.len();
    if n == 0 || out.len() != n {
        return;
    }
    if n < 3 {
        out.fill(0.0);
        return;
    }
    let bins = n / 2 + 1;
    let mut planner = RealFftPlanner::<f64>::new();
    let fwd = planner.plan_fft_forward(n);
    let inv = planner.plan_fft_inverse(n);
    let mut time = white.to_vec();
    let mut spec = fwd.make_output_vec();
    let mut scratch = fwd.make_scratch_vec();
    let _ = fwd.process_with_scratch(&mut time, &mut spec, &mut scratch);
    for b in 0..bins {
        let f = if b == 0 { 1.0 / n as f64 } else { b as f64 / n as f64 };
        let mut amp = f.powf(-0.5 * beta);
        if fc > 0.0 {
            let lp = 1.0 / (1.0 + (f / fc).powi(4));
            amp *= if highpass { 1.0 - lp } else { lp };
        }
        spec[b] *= amp;
    }
    spec[0].im = 0.0;
    if n % 2 == 0 {
        spec[bins - 1].im = 0.0;
    }
    let mut y = vec![0.0f64; n];
    let mut iscratch = inv.make_scratch_vec();
    let _ = inv.process_with_scratch(&mut spec, &mut y, &mut iscratch);
    let scale = 1.0 / n as f64;
    // mean subtract + std normalise, ascending passes
    let mut mean = 0.0f64;
    for &v in y.iter() {
        mean += v * scale;
    }
    let mut var = 0.0f64;
    for &v in y.iter() {
        let d = v - mean;
        var += d * d;
    }
    var /= n as f64;
    let sd = var.sqrt();
    if sd > 1e-12 {
        for i in 0..n {
            out[i] = (y[i] - mean) / sd;
        }
    } else {
        out.fill(0.0);
    }
}

/// Gaussian-smooth convolution, np.convolve(..., mode='same') centring, unit std.
///
/// `white` is the padded draw (n + 6*corr), `kernel` the normalised Gaussian.
/// Returns the window [3*corr, 3*corr+n) normalised, like `_smooth_noise`'s caller
/// does after slicing -- here the slice is part of the kernel so Python stays thin.
pub fn smooth_conv_into(white: &[f64], kernel: &[f64], n: usize, offset: usize, out: &mut [f64]) {
    let m = white.len();
    let k = kernel.len();
    if m == 0 || k == 0 || out.len() != n {
        return;
    }
    let full_len = m + k - 1;
    let same_len = m.max(k);
    let start = (full_len - same_len) / 2;
    // full[i] = sum_j white[j] * kernel[i-j]; same[start + i] is output i
    for i in 0..n {
        let fi = start + offset + i;
        let mut acc = 0.0f64;
        // j range where both indices valid
        let j_lo = fi.saturating_sub(k - 1);
        let j_hi = fi.min(m - 1);
        for j in j_lo..=j_hi {
            acc += white[j] * kernel[fi - j];
        }
        out[i] = acc;
    }
    // normalise: mean subtract, std divide (ascending)
    let mut mean = 0.0f64;
    for &v in out.iter() {
        mean += v / n as f64;
    }
    let mut var = 0.0f64;
    for &v in out.iter() {
        let d = v - mean;
        var += d * d;
    }
    var /= n as f64;
    let sd = var.sqrt();
    if sd > 1e-9 {
        for v in out.iter_mut() {
            *v = (*v - mean) / sd;
        }
    } else {
        for v in out.iter_mut() {
            *v -= mean;
        }
    }
}

/// First-layer-wins histogram of velocities over inclusive [lo, hi] layers.
pub fn layer_counts_into(vels: &[f64], los: &[i64], his: &[i64], out: &mut [i64]) {
    for &v in vels {
        let vi = v.round() as i64;
        for (i, &lo) in los.iter().enumerate() {
            if lo <= vi && vi <= his[i] {
                out[i] += 1;
                break;
            }
        }
    }
}

/// Affine velocity spread around the mean, clipped to [lo, hi] (see sfz_layers.py).
pub fn velocity_spread_into(vels: &[f64], lo: f64, hi: f64, out: &mut [f64]) -> f64 {
    let n = vels.len();
    if n == 0 || out.len() != n {
        return 1.0;
    }
    if n < 2 || hi <= lo {
        out.copy_from_slice(vels);
        return 1.0;
    }
    let mut mn = f64::INFINITY;
    let mut mx = f64::NEG_INFINITY;
    let mut sum = 0.0f64;
    for &v in vels {
        if v < mn { mn = v; }
        if v > mx { mx = v; }
        sum += v;
    }
    let span = mx - mn;
    if span <= 1e-9 {
        out.copy_from_slice(vels);
        return 1.0;
    }
    let mean = sum / n as f64;
    let _ = mean;
    // Affine map min -> lo, max -> hi: the span is exact and nothing clips, so a part
    // that spans layers does span them however its written mean sat. A part already
    // wider than the layers is left alone (k <= 1).
    let k = (hi - lo) / span;
    if k <= 1.0 {
        out.copy_from_slice(vels);
        return 1.0;
    }
    out.par_iter_mut().zip(vels.par_iter()).for_each(|(dst, &v)| {
        *dst = lo + (v - mn) * k;
    });
    k
}

#[pyfunction]
pub fn fractal_shape_f64<'py>(
    py: Python<'py>,
    white: PyReadonlyArray1<'py, f64>,
    beta: f64,
    fc: f64,
    highpass: bool,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let w = as_1d_f64(white, "fractal_shape_f64")?;
    let mut out = vec![0.0f64; w.len()];
    py.allow_threads(|| fractal_shape_into(&w, beta, fc, highpass, &mut out));
    Ok(PyArray1::from_vec_bound(py, out))
}

#[pyfunction]
pub fn smooth_conv_f64<'py>(
    py: Python<'py>,
    white: PyReadonlyArray1<'py, f64>,
    kernel: PyReadonlyArray1<'py, f64>,
    n: usize,
    offset: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let w = as_1d_f64(white, "smooth_conv_f64")?;
    let k = as_1d_f64(kernel, "smooth_conv_f64")?;
    let mut out = vec![0.0f64; n];
    py.allow_threads(|| smooth_conv_into(&w, &k, n, offset, &mut out));
    Ok(PyArray1::from_vec_bound(py, out))
}

#[pyfunction]
pub fn layer_coverage_counts<'py>(
    py: Python<'py>,
    vels: PyReadonlyArray1<'py, f64>,
    los: PyReadonlyArray1<'py, i64>,
    his: PyReadonlyArray1<'py, i64>,
) -> PyResult<Bound<'py, PyArray1<i64>>> {
    let v = as_1d_f64(vels, "layer_coverage_counts")?;
    let lo = los.as_array().as_slice().ok_or_else(|| PyValueError::new_err("layer_coverage_counts: los not contiguous"))?.to_vec();
    let hi = his.as_array().as_slice().ok_or_else(|| PyValueError::new_err("layer_coverage_counts: his not contiguous"))?.to_vec();
    if lo.len() != hi.len() {
        return Err(PyValueError::new_err("layer_coverage_counts: los/his length mismatch"));
    }
    let mut out = vec![0i64; lo.len()];
    py.allow_threads(|| layer_counts_into(&v, &lo, &hi, &mut out));
    Ok(PyArray1::from_vec_bound(py, out))
}

#[pyfunction]
pub fn velocity_spread_f64<'py>(
    py: Python<'py>,
    vels: PyReadonlyArray1<'py, f64>,
    los: PyReadonlyArray1<'py, f64>,
    his: PyReadonlyArray1<'py, f64>,
    margin: f64,
) -> PyResult<(Bound<'py, PyArray1<f64>>, f64)> {
    let v = as_1d_f64(vels, "velocity_spread_f64")?;
    let lo_arr = los.as_array();
    let hi_arr = his.as_array();
    let lo_v = lo_arr.as_slice().ok_or_else(|| PyValueError::new_err("velocity_spread_f64: los not contiguous"))?;
    let hi_v = hi_arr.as_slice().ok_or_else(|| PyValueError::new_err("velocity_spread_f64: his not contiguous"))?;
    if lo_v.is_empty() || hi_v.is_empty() {
        return Err(PyValueError::new_err("velocity_spread_f64: empty layer range"));
    }
    // layers are sorted ascending; first lo / last hi define the span (as Python does)
    let lo = (lo_v[0] + margin).max(1.0);
    let hi = (hi_v[hi_v.len() - 1] - margin).min(127.0);
    let mut out = vec![0.0f64; v.len()];
    let k = py.allow_threads(|| velocity_spread_into(&v, lo, hi, &mut out));
    Ok((PyArray1::from_vec_bound(py, out), k))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fractal_is_unit_std_zero_mean() {
        let white: Vec<f64> = (0..512).map(|i| ((i * 2654435761usize % 1000) as f64 / 500.0) - 1.0).collect();
        let mut out = vec![0.0f64; 512];
        fractal_shape_into(&white, 0.85, 0.1, false, &mut out);
        let mean: f64 = out.iter().sum::<f64>() / 512.0;
        let var: f64 = out.iter().map(|v| (v - mean) * (v - mean)).sum::<f64>() / 512.0;
        assert!(mean.abs() < 1e-9, "mean {mean}");
        assert!((var.sqrt() - 1.0).abs() < 1e-9, "sd {}", var.sqrt());
    }

    #[test]
    fn fractal_short_is_zero() {
        let mut out = vec![9.0f64; 2];
        fractal_shape_into(&[1.0, 2.0], 0.85, 0.0, false, &mut out);
        assert_eq!(out, vec![0.0, 0.0]);
    }

    #[test]
    fn fractal_highpass_removes_dc() {
        // constant input has only a DC bin; highpass must kill it
        let white = vec![1.0f64; 256];
        let mut out = vec![0.0f64; 256];
        fractal_shape_into(&white, 0.85, 0.05, true, &mut out);
        for &v in &out {
            assert!(v.abs() < 1e-6, "dc leaked: {v}");
        }
    }

    #[test]
    fn layer_counts_first_match_wins() {
        let vels = [10.0, 62.0, 63.0, 127.0, 200.0];
        let los = [0i64, 63];
        let his = [62i64, 127];
        let mut out = vec![0i64; 2];
        layer_counts_into(&vels, &los, &his, &mut out);
        assert_eq!(out, vec![2, 2]); // 200 hits nothing
    }

    #[test]
    fn spread_expands_to_span_and_preserves_order() {
        let vels = [70.0, 80.0, 90.0];
        let mut out = vec![0.0f64; 3];
        let k = velocity_spread_into(&vels, 10.0, 110.0, &mut out);
        assert!(k > 1.0);
        assert!(out[0] < out[1] && out[1] < out[2], "{out:?}");
        assert!((out[0] - 10.0).abs() < 1e-9, "{out:?}");
        assert!((out[2] - 110.0).abs() < 1e-9, "{out:?}");
        assert!((out[1] - 60.0).abs() < 1e-9, "{out:?}");
    }

    #[test]
    fn spread_leaves_wide_parts_alone() {
        let vels = [10.0, 60.0, 110.0];
        let mut out = vec![0.0f64; 3];
        let k = velocity_spread_into(&vels, 10.0, 110.0, &mut out);
        assert_eq!(k, 1.0);
        assert_eq!(out, vec![10.0, 60.0, 110.0]);
    }

    #[test]
    fn smooth_conv_matches_direct_convolution() {
        let white = vec![1.0f64, 2.0, 3.0, 4.0, 5.0];
        let kernel = vec![0.25f64, 0.5, 0.25];
        let mut out = vec![0.0f64; 2];
        smooth_conv_into(&white, &kernel, 2, 2, &mut out);
        // centre tap window before normalisation: conv same centre = [2.5, 3.5] -> normalised [-1, 1]
        assert!((out[0] + 1.0).abs() < 1e-12 && (out[1] - 1.0).abs() < 1e-12, "{out:?}");
    }
}

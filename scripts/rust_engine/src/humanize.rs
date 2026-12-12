//! The humanizer's two hot loops: 1/f^beta fractal shaping (FFT) and Gaussian
//! smoothing convolution. Nothing else of the engine is here on purpose -- the
//! velocity histogram and the layer stretch of `sfz_layers.py` are O(n) Python
//! scans over a few thousand notes, where a kernel buys nothing and adds a second
//! implementation to keep in step.
//!
//! Quality contract (no degradation): the Python reference is
//! `humanize_engine/noise.py` (`_fractal_noise`, `_smooth_noise`). Both are a fixed
//! operation order, reproduced here in f64, ascending:
//!   * fractal: rfft -> scale bins -> irfft (1/n) -> mean-subtract -> std-normalise.
//!   * smooth: direct convolution with the same Gaussian kernel, same 'same'
//!     centring as np.convolve, ascending taps per output sample.
//! The RNG stays in Python (numpy PCG64): Rust receives the white draw and never
//! generates its own, so a seeded score draws the same numbers either way.

use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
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

/// Shape one white draw into 1/f^beta noise (Python fallback: `_fractal_noise`).
///
/// The draw itself stays in Python: numpy's PCG64 still produces every random
/// number, so a seeded score renders identically with or without this kernel and
/// only the FFT shaping moves.
#[pyfunction(name = "fractal_shape_f64")]
#[pyo3(signature = (white, beta, fc=0.0, highpass=false))]
pub fn fractal_shape_f64<'py>(
    py: Python<'py>,
    white: PyReadonlyArray1<'py, f64>,
    beta: f64,
    fc: f64,
    highpass: bool,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let w = as_1d_f64(white, "fractal_shape_f64: white not contiguous")?;
    let n = w.len();
    let mut out = vec![0.0f64; n];
    fractal_shape_into(&w, beta, fc, highpass, &mut out);
    Ok(PyArray1::from_vec_bound(py, out))
}

/// Gaussian-smooth a padded draw and return the normalised window (Python: `_smooth_noise`).
#[pyfunction(name = "smooth_conv_f64")]
#[pyo3(signature = (white, kernel, n, offset=0))]
pub fn smooth_conv_f64<'py>(
    py: Python<'py>,
    white: PyReadonlyArray1<'py, f64>,
    kernel: PyReadonlyArray1<'py, f64>,
    n: usize,
    offset: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let w = as_1d_f64(white, "smooth_conv_f64: white not contiguous")?;
    let k = as_1d_f64(kernel, "smooth_conv_f64: kernel not contiguous")?;
    if n == 0 {
        return Ok(PyArray1::from_vec_bound(py, Vec::<f64>::new()));
    }
    if w.is_empty() || k.is_empty() {
        return Err(PyValueError::new_err("smooth_conv_f64: empty input"));
    }
    let mut out = vec![0.0f64; n];
    smooth_conv_into(&w, &k, n, offset, &mut out);
    Ok(PyArray1::from_vec_bound(py, out))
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

}

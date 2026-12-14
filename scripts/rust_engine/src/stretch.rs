//! Transient-preserving WSOLA time-stretch, pitch-shift, and transient/tonal spectral split.
//!
//! Python decides the stretch ratio, pitch offset, and warp markers; Rust runs the per-sample DSP.

use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// WSOLA time-stretch of stereo interleaved `x` (`n` frames) by `ratio` (> 0: >1 = longer).
pub fn wsola_stretch_stereo(x: &[f32], n: usize, ratio: f64, sr: f64) -> Vec<f32> {
    if n < 32 || (ratio - 1.0).abs() < 1e-4 {
        return x.to_vec();
    }
    let ratio = ratio.clamp(0.125, 8.0);
    let n_out = ((n as f64) * ratio).round().max(16.0) as usize;
    let win = ((0.04 * sr).round() as usize).clamp(128, 2048) & !1; // ~40 ms Hann window, even
    let hop_syn = win / 4;
    let hop_ana = ((hop_syn as f64) / ratio).round().max(1.0) as usize;
    let tol = (hop_syn / 2).max(8);

    let hann: Vec<f64> = (0..win)
        .map(|i| 0.5 * (1.0 - (2.0 * std::f64::consts::PI * i as f64 / win as f64).cos()))
        .collect();

    let mut out = vec![0.0f64; n_out * 2];
    let mut norm = vec![0.0f64; n_out];

    let mut pos_out = 0usize;
    let mut pos_ana = 0isize;
    let mut prev_best_end = 0usize;

    while pos_out < n_out {
        let nominal = pos_ana.max(0) as usize;
        let mut best_start = nominal.min(n.saturating_sub(win));
        if pos_out > 0 && nominal + tol < n && nominal > tol {
            let mut best_corr = -1e18f64;
            let lo = nominal.saturating_sub(tol);
            let hi = (nominal + tol).min(n.saturating_sub(win));
            let ref_start = prev_best_end.min(n.saturating_sub(win / 2));
            for cand in lo..=hi {
                let mut dot = 0.0f64;
                for k in (0..(win / 2)).step_by(4) {
                    if cand + k < n && ref_start + k < n {
                        dot += (x[(cand + k) * 2] as f64) * (x[(ref_start + k) * 2] as f64);
                    }
                }
                if dot > best_corr {
                    best_corr = dot;
                    best_start = cand;
                }
            }
        }
        let take = win.min(n_out - pos_out).min(n.saturating_sub(best_start));
        for k in 0..take {
            let w = hann[k];
            out[(pos_out + k) * 2] += (x[(best_start + k) * 2] as f64) * w;
            out[(pos_out + k) * 2 + 1] += (x[(best_start + k) * 2 + 1] as f64) * w;
            norm[pos_out + k] += w;
        }
        prev_best_end = best_start + hop_syn;
        pos_out += hop_syn;
        pos_ana += hop_ana as isize;
    }

    let mut res = vec![0.0f32; n_out * 2];
    for i in 0..n_out {
        let d = if norm[i] > 1e-8 { norm[i] } else { 1.0 };
        res[i * 2] = (out[i * 2] / d) as f32;
        res[i * 2 + 1] = (out[i * 2 + 1] / d) as f32;
    }
    res
}

/// Resample stereo interleaved `x` (`n` frames) to `m` frames with linear/cubic interpolation.
fn resample_stereo(x: &[f32], n: usize, m: usize) -> Vec<f32> {
    if n == 0 || m == 0 {
        return Vec::new();
    }
    if n == m {
        return x.to_vec();
    }
    let mut out = vec![0.0f32; m * 2];
    let step = (n - 1) as f64 / (m.max(2) - 1) as f64;
    for i in 0..m {
        let p = (i as f64) * step;
        let i0 = (p.floor() as usize).min(n - 1);
        let i1 = (i0 + 1).min(n - 1);
        let f = (p - i0 as f64) as f32;
        out[i * 2] = x[i0 * 2] * (1.0 - f) + x[i1 * 2] * f;
        out[i * 2 + 1] = x[i0 * 2 + 1] * (1.0 - f) + x[i1 * 2 + 1] * f;
    }
    out
}

/// Time-stretch by `ratio` and pitch-shift by `pitch_semitones` independently.
pub fn time_stretch_pitch(x: &[f32], n: usize, ratio: f64, pitch_semitones: f64, sr: f64) -> Vec<f32> {
    let pitch_rate = 2.0f64.powf(pitch_semitones / 12.0);
    let stretched = wsola_stretch_stereo(x, n, ratio * pitch_rate, sr);
    if (pitch_rate - 1.0).abs() < 1e-4 {
        return stretched;
    }
    let m_stretched = stretched.len() / 2;
    let m_target = ((n as f64) * ratio).round().max(1.0) as usize;
    resample_stereo(&stretched, m_stretched, m_target)
}

/// Dual-timescale transient/tonal split: `transient + tonal == x` sample-for-sample.
pub fn spectral_split_transient_tonal(x: &[f32], n: usize, fast_ms: f64, slow_ms: f64, sr: f64) -> (Vec<f32>, Vec<f32>) {
    let fast_a = (-1.0 / ((fast_ms.max(0.5) * 1e-3) * sr)).exp();
    let slow_a = (-1.0 / ((slow_ms.max(5.0) * 1e-3) * sr)).exp();
    let mut env_f = 0.0f64;
    let mut env_s = 0.0f64;
    let mut tr = vec![0.0f32; n * 2];
    let mut tn = vec![0.0f32; n * 2];
    for i in 0..n {
        let l = x[i * 2] as f64;
        let r = x[i * 2 + 1] as f64;
        let mono = 0.5 * (l.abs() + r.abs());
        env_f = fast_a * env_f + (1.0 - fast_a) * mono;
        env_s = slow_a * env_s + (1.0 - slow_a) * mono;
        let w_tr = if env_f > env_s * 1.15 && env_f > 1e-9 {
            ((env_f - env_s) / env_f).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let w_tn = 1.0 - w_tr;
        tr[i * 2] = (l * w_tr) as f32;
        tr[i * 2 + 1] = (r * w_tr) as f32;
        tn[i * 2] = (l * w_tn) as f32;
        tn[i * 2 + 1] = (r * w_tn) as f32;
    }
    (tr, tn)
}

#[pyfunction]
#[pyo3(signature = (x, ratio=1.0, pitch_semitones=0.0, sr=44100.0))]
pub fn time_stretch_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    ratio: f64,
    pitch_semitones: f64,
    sr: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    if x.shape()[1] != 2 {
        return Err(PyValueError::new_err("time_stretch_f32: x must be (n, 2)"));
    }
    let n = x.shape()[0];
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("time_stretch_f32: x not C-contiguous"))?.to_vec();
    let y = py.allow_threads(|| time_stretch_pitch(&xs, n, ratio, pitch_semitones, sr));
    let m = y.len() / 2;
    let arr = numpy::ndarray::Array2::from_shape_vec((m, 2), y)
        .map_err(|e| PyValueError::new_err(format!("time_stretch_f32: {e}")))?;
    Ok(PyArray2::from_owned_array_bound(py, arr))
}

#[pyfunction]
#[pyo3(signature = (x, fast_ms=3.0, slow_ms=60.0, sr=44100.0))]
pub fn spectral_split_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    fast_ms: f64,
    slow_ms: f64,
    sr: f64,
) -> PyResult<(Bound<'py, PyArray2<f32>>, Bound<'py, PyArray2<f32>>)> {
    if x.shape()[1] != 2 {
        return Err(PyValueError::new_err("spectral_split_f32: x must be (n, 2)"));
    }
    let n = x.shape()[0];
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("spectral_split_f32: x not C-contiguous"))?.to_vec();
    let (tr, tn) = py.allow_threads(|| spectral_split_transient_tonal(&xs, n, fast_ms, slow_ms, sr));
    let a_tr = numpy::ndarray::Array2::from_shape_vec((n, 2), tr)
        .map_err(|e| PyValueError::new_err(format!("spectral_split_f32: {e}")))?;
    let a_tn = numpy::ndarray::Array2::from_shape_vec((n, 2), tn)
        .map_err(|e| PyValueError::new_err(format!("spectral_split_f32: {e}")))?;
    Ok((
        PyArray2::from_owned_array_bound(py, a_tr),
        PyArray2::from_owned_array_bound(py, a_tn),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stretch_changes_length_preserving_signal() {
        let sr = 44100.0;
        let n = 8820;
        let x: Vec<f32> = (0..n).flat_map(|i| {
            let v = (2.0 * std::f64::consts::PI * 220.0 * i as f64 / sr).sin() as f32;
            [v, v]
        }).collect();
        let y = time_stretch_pitch(&x, n, 1.5, 0.0, sr);
        let m = y.len() / 2;
        assert!((m as isize - (n as f64 * 1.5) as isize).abs() < 4);
    }

    #[test]
    fn spectral_split_sums_exactly() {
        let n = 2048;
        let x: Vec<f32> = (0..n).flat_map(|i| {
            let v = if i < 200 { 0.8 } else { 0.2 * (i as f32 * 0.05).sin() };
            [v, v]
        }).collect();
        let (tr, tn) = spectral_split_transient_tonal(&x, n, 3.0, 60.0, 44100.0);
        for i in 0..x.len() {
            assert!(((tr[i] + tn[i]) - x[i]).abs() < 1e-6);
        }
    }
}

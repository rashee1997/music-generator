//! Voice repair kernels (`voice_engine/ops.py`): the per-bin gain of the spectral noise reduction and of the
//! late-reverberation suppression. Python keeps every decision (the noise estimate, the T60, the floors); these only
//! run the per-bin, per-frame arithmetic, in `f64`, in the Python order, so both paths give the same gains.
//!
//! The arrays are C-contiguous `(rows, frames)`: one row per channel and frequency bin of the STFT.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;
use rayon::prelude::*;

const EPS: f64 = 1e-12;

/// Spectral subtraction gain (Boll 1979, with Berouti's over-subtraction `sensitivity`), clipped to `[floor, 1]`,
/// then smoothed over time by `y[t] = (1 - a) g[t] + a y[t - 1]` from rest (scipy `lfilter`) and floored again.
pub fn subtract_gain(mag: &[f64], noise: &[f64], frames: usize, sensitivity: f64, floor: f64, smooth: f64, out: &mut [f64]) {
    out.par_chunks_mut(frames.max(1)).enumerate().for_each(|(r, row)| {
        let n = noise[r];
        let m = &mag[r * frames..(r + 1) * frames];
        let mut prev = 0.0f64;
        for t in 0..frames {
            let g = (1.0 - sensitivity * n / (m[t] + EPS)).clamp(floor, 1.0);
            if smooth > 0.0 {
                prev = (1.0 - smooth) * g + smooth * prev;
                row[t] = prev.max(floor);
            } else {
                row[t] = g;
            }
        }
    });
}

/// Lebart et al. 2001: late power `decay * p[t - lag]` taken off the power, gain `sqrt(clip(1 - late / p, floor, 1))`.
pub fn late_gain(power: &[f64], frames: usize, lag: usize, decay: f64, floor_power: f64, out: &mut [f64]) {
    out.par_chunks_mut(frames.max(1)).enumerate().for_each(|(r, row)| {
        let p = &power[r * frames..(r + 1) * frames];
        for t in 0..frames {
            let late = if t >= lag { decay * p[t - lag] } else { 0.0 };
            row[t] = (1.0 - late / (p[t] + EPS)).clamp(floor_power, 1.0).sqrt();
        }
    });
}

#[pyfunction]
pub fn voice_subtract_gain_f64<'py>(
    py: Python<'py>,
    mag: PyReadonlyArray2<'py, f64>,
    noise: PyReadonlyArray1<'py, f64>,
    sensitivity: f64,
    floor: f64,
    smooth: f64,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (rows, frames) = (mag.shape()[0], mag.shape()[1]);
    let m: Vec<f64> = mag.as_array().iter().copied().collect();
    let n: Vec<f64> = noise.as_array().iter().copied().collect();
    if n.len() != rows {
        return Err(pyo3::exceptions::PyValueError::new_err("one noise value per row"));
    }
    let mut out = vec![0.0f64; rows * frames];
    py.allow_threads(|| subtract_gain(&m, &n, frames, sensitivity, floor, smooth, &mut out));
    PyArray1::from_vec_bound(py, out).reshape([rows, frames])
}

#[pyfunction]
pub fn voice_late_gain_f64<'py>(
    py: Python<'py>,
    power: PyReadonlyArray2<'py, f64>,
    lag: usize,
    decay: f64,
    floor_power: f64,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (rows, frames) = (power.shape()[0], power.shape()[1]);
    let p: Vec<f64> = power.as_array().iter().copied().collect();
    let mut out = vec![0.0f64; rows * frames];
    py.allow_threads(|| late_gain(&p, frames, lag.max(1), decay, floor_power, &mut out));
    PyArray1::from_vec_bound(py, out).reshape([rows, frames])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn subtraction_floors_and_smooths_from_rest() {
        let mag = [1.0, 1.0, 10.0];
        let mut out = [0.0; 3];
        subtract_gain(&mag, &[0.5], 3, 1.0, 0.1, 0.5, &mut out);
        // g = 0.5, 0.5, 0.95; smoothed 0.25, 0.375, 0.6625
        assert!((out[0] - 0.25).abs() < 1e-9 && (out[1] - 0.375).abs() < 1e-9 && (out[2] - 0.6625).abs() < 1e-9);
    }

    #[test]
    fn late_gain_leaves_the_first_frames() {
        let p = [1.0, 1.0, 1.0];
        let mut out = [0.0; 3];
        late_gain(&p, 3, 1, 0.5, 0.01, &mut out);
        assert!((out[0] - 1.0).abs() < 1e-6 && (out[1] - 0.5f64.sqrt()).abs() < 1e-6);
    }
}

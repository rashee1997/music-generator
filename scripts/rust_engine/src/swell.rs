//! Phase-aligned layer blending and continuous expression spectral bloom for smooth dynamic swells.
//!
//! Python decides *which* layers crossfade and supplies the weight curves (`pp` / `mf` / `ff`) and `f0_hz`.
//! Rust performs the onset alignment, local period cross-correlation phase alignment, correlation-aware
//! crossfade weighting, and continuous expression-driven harmonic tilt.

use numpy::{PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub use sfz_core::blend::phase_align_blend;

/// Continuous expression-driven harmonic tilt / brightness bloom (zero multi-sample phasing).
/// `expr` in `[0.0, 1.0]` per sample drives a smooth dynamic high-shelf above `2.5 * f0_hz`.
pub fn spectral_bloom(x: &[f64], expr: &[f64], f0_hz: f64, tilt_db: f64, sr: f64) -> Vec<f64> {
    let n = x.len().min(expr.len());
    if n == 0 || tilt_db.abs() < 1e-6 {
        return x.to_vec();
    }
    let fc = (f0_hz.max(80.0) * 2.5).clamp(250.0, sr * 0.42);
    let g = (std::f64::consts::PI * fc / sr).tan();
    let k = std::f64::consts::SQRT_2;
    let a1 = 1.0 / (1.0 + g * (g + k));
    let a2 = g * a1;
    let a3 = g * a2;
    let (mut ic1, mut ic2) = (0.0f64, 0.0f64);
    let mut out = Vec::with_capacity(n);
    for i in 0..n {
        let u = expr[i].clamp(0.0, 1.0);
        let v0 = x[i];
        let v3 = v0 - ic2;
        let v1 = a1 * ic1 + a2 * v3;
        let v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0 * v1 - ic1;
        ic2 = 2.0 * v2 - ic2;
        if ic1.abs() < 1e-300 { ic1 = 0.0; }
        if ic2.abs() < 1e-300 { ic2 = 0.0; }
        let hp = v0 - k * v1 - v2;
        let lp = v2 + k * v1;
        // High-shelf boost/cut proportional to u (0 -> -0.5*tilt_db, 1 -> +0.5*tilt_db)
        let db = (u - 0.5) * tilt_db;
        let h_gain = 10.0f64.powf(db / 20.0);
        out.push(lp + hp * h_gain);
    }
    out
}

#[pyfunction]
#[pyo3(signature = (layers, weights, f0_hz, sr, align_onsets=true, corr_aware=true))]
pub fn phase_align_blend_f32<'py>(
    py: Python<'py>,
    layers: Vec<PyReadonlyArray2<'py, f32>>,
    weights: PyReadonlyArray2<'py, f64>,
    f0_hz: f64,
    sr: f64,
    align_onsets: bool,
    corr_aware: bool,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    if layers.is_empty() {
        return Err(PyValueError::new_err("phase_align_blend_f32: layers must not be empty"));
    }
    let n = layers[0].shape()[0];
    if layers[0].shape()[1] != 2 {
        return Err(PyValueError::new_err("phase_align_blend_f32: each layer must be (n, 2)"));
    }
    for (idx, l) in layers.iter().enumerate() {
        if l.shape()[0] != n || l.shape()[1] != 2 {
            return Err(PyValueError::new_err(format!("phase_align_blend_f32: layer {idx} shape mismatch")));
        }
    }
    if weights.shape()[0] != layers.len() || weights.shape()[1] != n {
        return Err(PyValueError::new_err("phase_align_blend_f32: weights must be (K, n)"));
    }
    let mut layer_vecs: Vec<Vec<f32>> = Vec::with_capacity(layers.len());
    for l in &layers {
        let sl = l.as_slice().map_err(|_| PyValueError::new_err("phase_align_blend_f32: layer not C-contiguous"))?;
        layer_vecs.push(sl.to_vec());
    }
    let w_slice = weights.as_slice().map_err(|_| PyValueError::new_err("phase_align_blend_f32: weights not C-contiguous"))?.to_vec();
    let y = py.allow_threads(|| {
        let refs: Vec<&[f32]> = layer_vecs.iter().map(|v| v.as_slice()).collect();
        phase_align_blend(&refs, n, &w_slice, f0_hz, sr, align_onsets, corr_aware)
    });
    let arr = numpy::ndarray::Array2::from_shape_vec((n, 2), y)
        .map_err(|e| PyValueError::new_err(format!("phase_align_blend_f32: {e}")))?;
    Ok(PyArray2::from_owned_array_bound(py, arr))
}

#[pyfunction]
pub fn spectral_bloom_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    expr: PyReadonlyArray1<'py, f64>,
    f0_hz: f64,
    tilt_db: f64,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("spectral_bloom_f64: x not contiguous"))?.to_vec();
    let es = expr.as_slice().map_err(|_| PyValueError::new_err("spectral_bloom_f64: expr not contiguous"))?.to_vec();
    if xs.len() != es.len() {
        return Err(PyValueError::new_err("spectral_bloom_f64: x and expr length mismatch"));
    }
    let y = py.allow_threads(|| spectral_bloom(&xs, &es, f0_hz, tilt_db, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn phase_align_eliminates_anti_phase_cancellation() {
        let sr = 48000.0;
        let f0 = 220.0;
        let n = 4800;
        let mut l0 = Vec::with_capacity(n * 2);
        let mut l1 = Vec::with_capacity(n * 2);
        for i in 0..n {
            let t = i as f64 / sr;
            let s0 = (2.0 * std::f64::consts::PI * f0 * t).sin() as f32;
            // 180-degree out-of-phase layer: naive 50/50 sum would be 0.0!
            let s1 = -s0;
            l0.push(s0);
            l0.push(s0);
            l1.push(s1);
            l1.push(s1);
        }
        let mut weights = vec![0.5f64; n * 2];
        // Crossfade 0->1 and 1->0, mid-point at 0.5/0.5
        for i in 0..n {
            let u = i as f64 / (n - 1) as f64;
            weights[i] = 1.0 - u;
            weights[n + i] = u;
        }
        let out = phase_align_blend(&[&l0, &l1], n, &weights, f0, sr, true, true);
        // Check mid-crescendo RMS (around n/2) is preserved, not cancelled!
        let mid_start = n / 2 - 200;
        let mid_end = n / 2 + 200;
        let rms: f64 = (out[mid_start * 2..mid_end * 2]
            .iter()
            .map(|&v| (v as f64) * (v as f64))
            .sum::<f64>()
            / ((mid_end - mid_start) * 2) as f64)
            .sqrt();
        assert!(rms > 0.5, "expected preserved RMS > 0.5 at mid-crossfade, got {rms}");
    }

    #[test]
    fn spectral_bloom_brightens_high_expression() {
        let sr = 48000.0;
        let n = 4096;
        let x: Vec<f64> = (0..n).map(|i| (2.0 * std::f64::consts::PI * 3000.0 * i as f64 / sr).sin()).collect();
        let low_e = vec![0.0; n];
        let high_e = vec![1.0; n];
        let y_low = spectral_bloom(&x, &low_e, 220.0, 12.0, sr);
        let y_high = spectral_bloom(&x, &high_e, 220.0, 12.0, sr);
        let rms_low = (y_low[1000..].iter().map(|v| v * v).sum::<f64>() / (n - 1000) as f64).sqrt();
        let rms_high = (y_high[1000..].iter().map(|v| v * v).sum::<f64>() / (n - 1000) as f64).sqrt();
        assert!(rms_high > rms_low * 2.0, "expected high expression to boost 3kHz: low={rms_low}, high={rms_high}");
    }
}

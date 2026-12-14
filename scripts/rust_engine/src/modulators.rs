//! Device-chain modulators (envelope follower) and signal-splitting containers (LR4 multiband, M/S).
//!
//! Python decides the topology and parameter mappings; Rust runs the per-sample DSP loops.

use numpy::{PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Per-sample envelope follower (0..1+) with independent attack and release time constants.
pub fn envelope_follower(x: &[f64], attack_ms: f64, release_ms: f64, sr: f64) -> Vec<f64> {
    let n = x.len();
    let mut out = vec![0.0f64; n];
    if n == 0 || !(sr > 0.0) {
        return out;
    }
    let att_a = (-1.0 / ((attack_ms.max(0.1) * 1e-3) * sr)).exp();
    let rel_a = (-1.0 / ((release_ms.max(1.0) * 1e-3) * sr)).exp();
    let mut env = 0.0f64;
    for i in 0..n {
        let rect = x[i].abs();
        let a = if rect > env { att_a } else { rel_a };
        env = a * env + (1.0 - a) * rect;
        if env < 1e-300 {
            env = 0.0;
        }
        out[i] = env;
    }
    out
}

#[derive(Clone, Copy)]
struct Bq {
    b0: f64,
    b1: f64,
    b2: f64,
    a1: f64,
    a2: f64,
    z: [[f64; 2]; 2],
}

impl Bq {
    fn bw2_lp(fc: f64, sr: f64) -> Self {
        let f = fc.clamp(10.0, sr * 0.48);
        let k = (std::f64::consts::PI * f / sr).tan();
        let q = std::f64::consts::FRAC_1_SQRT_2;
        let a0 = 1.0 + k / q + k * k;
        Self {
            b0: (k * k) / a0,
            b1: (2.0 * k * k) / a0,
            b2: (k * k) / a0,
            a1: (2.0 * (k * k - 1.0)) / a0,
            a2: (1.0 - k / q + k * k) / a0,
            z: [[0.0; 2]; 2],
        }
    }
    fn bw2_hp(fc: f64, sr: f64) -> Self {
        let f = fc.clamp(10.0, sr * 0.48);
        let k = (std::f64::consts::PI * f / sr).tan();
        let q = std::f64::consts::FRAC_1_SQRT_2;
        let a0 = 1.0 + k / q + k * k;
        Self {
            b0: 1.0 / a0,
            b1: -2.0 / a0,
            b2: 1.0 / a0,
            a1: (2.0 * (k * k - 1.0)) / a0,
            a2: (1.0 - k / q + k * k) / a0,
            z: [[0.0; 2]; 2],
        }
    }
    #[inline(always)]
    fn tick(&mut self, ch: usize, x: f64) -> f64 {
        let z = &mut self.z[ch];
        let y = self.b0 * x + z[0];
        z[0] = self.b1 * x - self.a1 * y + z[1];
        z[1] = self.b2 * x - self.a2 * y;
        if z[0].abs() < 1e-300 { z[0] = 0.0; }
        if z[1].abs() < 1e-300 { z[1] = 0.0; }
        y
    }
}

/// Phase-coherent 2-band LR4 split of stereo interleaved `x` (`n * 2`): returns `(low, high)`.
pub fn lr4_split_stereo(x: &[f32], n: usize, fc: f64, sr: f64) -> (Vec<f32>, Vec<f32>) {
    let mut lp1 = Bq::bw2_lp(fc, sr);
    let mut lp2 = Bq::bw2_lp(fc, sr);
    let mut hp1 = Bq::bw2_hp(fc, sr);
    let mut hp2 = Bq::bw2_hp(fc, sr);
    let mut lo = vec![0.0f32; n * 2];
    let mut hi = vec![0.0f32; n * 2];
    for i in 0..n {
        for ch in 0..2 {
            let v = x[i * 2 + ch] as f64;
            lo[i * 2 + ch] = lp2.tick(ch, lp1.tick(ch, v)) as f32;
            hi[i * 2 + ch] = hp2.tick(ch, hp1.tick(ch, v)) as f32;
        }
    }
    (lo, hi)
}

#[pyfunction]
pub fn eval_envelope_follower_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    attack_ms: f64,
    release_ms: f64,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("eval_envelope_follower_f64: x not contiguous"))?.to_vec();
    let y = py.allow_threads(|| envelope_follower(&xs, attack_ms, release_ms, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[pyfunction]
pub fn multiband_split_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    crossovers_hz: Vec<f64>,
    sr: f64,
) -> PyResult<Vec<Bound<'py, PyArray2<f32>>>> {
    if x.shape()[1] != 2 {
        return Err(PyValueError::new_err("multiband_split_f32: x must be (n, 2)"));
    }
    let n = x.shape()[0];
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("multiband_split_f32: x not C-contiguous"))?.to_vec();
    let bands = py.allow_threads(|| {
        let mut out: Vec<Vec<f32>> = Vec::with_capacity(crossovers_hz.len() + 1);
        let mut rem = xs;
        for &fc in &crossovers_hz {
            let (lo, hi) = lr4_split_stereo(&rem, n, fc, sr);
            out.push(lo);
            rem = hi;
        }
        out.push(rem);
        out
    });
    let mut py_bands = Vec::with_capacity(bands.len());
    for b in bands {
        let arr = numpy::ndarray::Array2::from_shape_vec((n, 2), b)
            .map_err(|e| PyValueError::new_err(format!("multiband_split_f32: {e}")))?;
        py_bands.push(PyArray2::from_owned_array_bound(py, arr));
    }
    Ok(py_bands)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lr4_split_sums_magnitude_flat() {
        let sr = 48000.0;
        let n = 4096;
        let x: Vec<f32> = (0..n).flat_map(|i| {
            let v = (2.0 * std::f64::consts::PI * 1000.0 * i as f64 / sr).sin() as f32;
            [v, v]
        }).collect();
        let (lo, hi) = lr4_split_stereo(&x, n, 1000.0, sr);
        // At crossover frequency, LR4 low + high sum to unity magnitude (0 dB)
        let rms_in = (x[2000..].iter().map(|&v| (v as f64).powi(2)).sum::<f64>() / (n * 2 - 2000) as f64).sqrt();
        let rms_sum = (lo[2000..].iter().zip(&hi[2000..]).map(|(&a, &b)| ((a + b) as f64).powi(2)).sum::<f64>() / (n * 2 - 2000) as f64).sqrt();
        assert!((rms_sum - rms_in).abs() < 0.05, "rms_in={rms_in}, rms_sum={rms_sum}");
    }

    #[test]
    fn follower_tracks_step() {
        let sr = 1000.0;
        let x = vec![1.0; 200];
        let env = envelope_follower(&x, 5.0, 50.0, sr);
        assert!(env[199] > 0.99);
        assert!(env[0] < 0.5);
    }
}

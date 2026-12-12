//! A modulated state-variable filter (the designer's per-voice filter, `instrument_engine/shaping.py`).
//!
//! The topology-preserving SVF of Zavalishin / Simper ("Solving the continuous SVF equations using trapezoidal
//! integration", Cytomic 2013): stable under per-sample cutoff and resonance changes, which a biquad recomputed per
//! sample is not. The cutoff (Hz) and the damping `k` arrive per sample from Python; this kernel decides nothing
//! musical. Modes: 0 low-pass, 1 high-pass, 2 band-pass, 3 notch. `stages` cascades identical-cutoff sections
//! (2 = 24 dB/oct); `k_first` is the damping of every stage before the last (the last uses the per-sample `k`).

use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub fn svf(x: &[f64], fc: &[f64], k: &[f64], mode: u8, stages: usize, k_first: f64, sr: f64) -> Vec<f64> {
    let n = x.len();
    let mut y: Vec<f64> = x.to_vec();
    let nyq = 0.49 * sr;
    for s in 0..stages.max(1) {
        let last = s + 1 == stages.max(1);
        let (mut ic1, mut ic2) = (0.0f64, 0.0f64);
        for i in 0..n {
            let f = fc[i].clamp(10.0, nyq);
            let g = (std::f64::consts::PI * f / sr).tan();
            let kk = if last { k[i] } else { k_first };
            let a1 = 1.0 / (1.0 + g * (g + kk));
            let a2 = g * a1;
            let a3 = g * a2;
            let v0 = y[i];
            let v3 = v0 - ic2;
            let v1 = a1 * ic1 + a2 * v3;
            let v2 = ic2 + a2 * ic1 + a3 * v3;
            ic1 = 2.0 * v1 - ic1;
            ic2 = 2.0 * v2 - ic2;
            if ic1.abs() < 1e-300 {
                ic1 = 0.0;
            }
            if ic2.abs() < 1e-300 {
                ic2 = 0.0;
            }
            let lp = v2;
            let bp = v1;
            let hp = v0 - kk * v1 - v2;
            y[i] = match mode {
                0 => lp,
                1 => hp,
                2 => bp * kk,          // unity gain at the centre whatever the resonance
                _ => lp + hp,
            };
        }
    }
    y
}

#[pyfunction]
pub fn svf_mod_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    fc: PyReadonlyArray1<'py, f64>,
    k: PyReadonlyArray1<'py, f64>,
    mode: u8,
    stages: usize,
    k_first: f64,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs: Vec<f64> = x.as_array().iter().copied().collect();
    let fs: Vec<f64> = fc.as_array().iter().copied().collect();
    let ks: Vec<f64> = k.as_array().iter().copied().collect();
    if fs.len() != xs.len() || ks.len() != xs.len() {
        return Err(PyValueError::new_err("svf_mod_f64: x, fc and k must have one value per sample"));
    }
    if mode > 3 || stages == 0 || stages > 4 || !(sr > 0.0) {
        return Err(PyValueError::new_err("svf_mod_f64: mode 0..3, stages 1..4, sr > 0"));
    }
    let y = py.allow_threads(|| svf(&xs, &fs, &ks, mode, stages, k_first, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lowpass_passes_dc_and_kills_nyquist() {
        let n = 4000;
        let dc = vec![1.0; n];
        let fc = vec![1000.0; n];
        let k = vec![1.414; n];
        let y = svf(&dc, &fc, &k, 0, 2, 1.848, 44100.0);
        assert!((y[n - 1] - 1.0).abs() < 1e-6);
        let alt: Vec<f64> = (0..n).map(|i| if i % 2 == 0 { 1.0 } else { -1.0 }).collect();
        let y = svf(&alt, &fc, &k, 0, 1, 1.848, 44100.0);
        assert!(y[n - 1].abs() < 1e-3);
    }
}

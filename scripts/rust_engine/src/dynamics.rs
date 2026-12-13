//! Dynamics kernels: the attack/release follower of `dsp._follow_rows` (compressor, envelope, ducking).
//!
//! The coefficients come from Python (`exp(-1 / (ms * rate))`); this only runs the recursion, in `f64`, in the
//! Python order: `coef = attack if cur > prev else release`, `prev = coef * prev + (1 - coef) * cur`, so a NaN in
//! the control releases exactly as `np.where` does.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;

/// Follow each column of a C-contiguous `(n, c)` control array from rest.
pub fn follow_rows(x: &[f64], n: usize, c: usize, attack: f64, release: f64, out: &mut [f64]) {
    let mut prev = vec![0.0f64; c];
    for i in 0..n {
        for ch in 0..c {
            let cur = x[i * c + ch];
            let coef = if cur > prev[ch] { attack } else { release };
            prev[ch] = coef * prev[ch] + (1.0 - coef) * cur;
            out[i * c + ch] = prev[ch];
        }
    }
}

/// `(n, c)` float64 envelope of the `(n, c)` control array `x`.
#[pyfunction]
pub fn follow_rows_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    attack: f64,
    release: f64,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (n, c) = (x.shape()[0], x.shape()[1]);
    let xv: Vec<f64> = x.as_array().iter().copied().collect();
    let mut out = vec![0.0f64; n * c];
    py.allow_threads(|| follow_rows(&xv, n, c, attack, release, &mut out));
    PyArray1::from_vec_bound(py, out).reshape([n, c])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rises_on_attack_and_falls_on_release() {
        let x = [1.0, 1.0, 0.0];
        let mut out = [0.0; 3];
        follow_rows(&x, 3, 1, 0.5, 0.9, &mut out);
        assert_eq!(out, [0.5, 0.75, 0.675]);
    }
}

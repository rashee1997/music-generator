//! Time-domain Kelly-Lochbaum vocal-tract waveguide (`vocal_engine/waveguide.py:kl`).
//!
//! Zero per-sample heap allocations; `float64` preserved for exact parity.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub fn kl_waveguide_into(
    x: &[f64],
    areas: &[f64],
    r_glottis: f64,
    r_lip: f64,
    out: &mut [f64],
) {
    let n = areas.len();
    if n == 0 || x.is_empty() {
        return;
    }
    let m = n - 1;
    let mut k = vec![0.0f64; m];
    let mut fwd = vec![0.0f64; m];
    let mut bwd = vec![0.0f64; m];
    for j in 0..m {
        let kj = (areas[j] - areas[j + 1]) / (areas[j] + areas[j + 1]);
        k[j] = kj;
        fwd[j] = 1.0 + kj;
        bwd[j] = 1.0 - kj;
    }
    let mut f = vec![0.0f64; n];
    let mut b = vec![0.0f64; n];
    let mut fn_buf = vec![0.0f64; n];
    let mut bn_buf = vec![0.0f64; n];
    let rad = 1.0 - r_lip;

    for (i, &xi) in x.iter().enumerate() {
        for j in 0..m {
            fn_buf[j + 1] = fwd[j] * f[j] - k[j] * b[j + 1];
            bn_buf[j] = k[j] * f[j] + bwd[j] * b[j + 1];
        }
        fn_buf[0] = xi + r_glottis * b[0];
        bn_buf[m] = r_lip * f[m];
        out[i] = rad * f[m];
        core::mem::swap(&mut f, &mut fn_buf);
        core::mem::swap(&mut b, &mut bn_buf);
    }
}

#[pyfunction]
pub fn kl_waveguide<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    areas: PyReadonlyArray1<'py, f64>,
    r_glottis: f64,
    r_lip: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xv = x.as_array();
    let xs = xv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("kl_waveguide: x is not contiguous"))?;
    let av = areas.as_array();
    let a_s = av
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("kl_waveguide: areas is not contiguous"))?;
    if a_s.is_empty() {
        return Err(PyValueError::new_err("kl_waveguide: areas must be non-empty"));
    }
    let arr = PyArray1::<f64>::zeros_bound(py, [xs.len()], false);
    if !xs.is_empty() {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("kl_waveguide: output not contiguous"))?;
        kl_waveguide_into(xs, a_s, r_glottis, r_lip, out);
    }
    Ok(arr)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uniform_tube_zero_reflections_is_exact_delay() {
        let areas = [1.0f64; 8];
        let mut x = vec![0.0f64; 16];
        x[0] = 1.0;
        let mut y = vec![0.0f64; 16];
        kl_waveguide_into(&x, &areas, 0.0, 0.0, &mut y);
        // 8-section delay -> impulse arrives at index 8
        for (i, &val) in y.iter().enumerate() {
            let want = if i == 8 { 1.0 } else { 0.0 };
            assert!((val - want).abs() < 1e-15, "idx {i}: got {val}, want {want}");
        }
    }
}

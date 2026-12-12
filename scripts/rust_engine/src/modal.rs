//! Banks of two-pole resonators summed over one excitation: `sound_model.modal_bank` and the `formant` resonator.
//!
//! The Python path runs one `scipy.signal.lfilter` per mode and adds `gain * filtered` to the output, so a nine-mode
//! note walks its excitation nine times through numpy with the GIL held. This runs every mode in one call with the
//! GIL released, using scipy's own transposed direct-form II recursion in the same operation order
//! (`y = z0 + b0 x; z0 = z1 + x b1 - y a1; z1 = x b2 - y a2`) and the same accumulation order over modes, so the
//! result is bit-identical to the Python loop. Coefficients are computed in Python (`math.sin`/`math.cos`), so no
//! libm difference can enter.

use numpy::{PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// `coefs` rows: [b0, b1, b2, a1, a2, gain] (a0 = 1). Returns sum_k gain_k * lfilter(b_k, a_k, x).
pub fn resonator_sum(x: &[f64], coefs: &[[f64; 6]]) -> Vec<f64> {
    let n = x.len();
    let mut y = vec![0.0f64; n];
    // Modes run four at a time: four independent recursions per sample hide each one's multiply-add latency. Each
    // sample still adds the modes into y in their own order, so the sum is the Python loop's to the bit.
    for grp in coefs.chunks(4) {
        let k = grp.len();
        let mut c = [[0.0f64; 6]; 4];
        c[..k].copy_from_slice(grp);
        let mut z0 = [0.0f64; 4];
        let mut z1 = [0.0f64; 4];
        for i in 0..n {
            let xi = x[i];
            let mut acc = y[i];
            for m in 0..4 {
                if m < k {
                    let [b0, b1, b2, a1, a2, g] = c[m];
                    let yi = z0[m] + b0 * xi;
                    z0[m] = z1[m] + xi * b1 - yi * a1;
                    z1[m] = xi * b2 - yi * a2;
                    acc += g * yi;
                }
            }
            y[i] = acc;
        }
    }
    y
}

#[pyfunction]
pub fn resonator_sum_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    coefs: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if coefs.shape()[1] != 6 {
        return Err(PyValueError::new_err("resonator_sum_f64: coefs must be [k, 6] = b0, b1, b2, a1, a2, gain"));
    }
    let xv = x.as_array();
    let xs: Vec<f64> = xv.iter().copied().collect();
    let cv = coefs.as_array();
    let cs: Vec<[f64; 6]> = cv.rows().into_iter().map(|r| [r[0], r[1], r[2], r[3], r[4], r[5]]).collect();
    let y = py.allow_threads(|| resonator_sum(&xs, &cs));
    Ok(PyArray1::from_vec_bound(py, y))
}

/// `np.convolve(x, np.ones(n) / n, mode='same')`, in O(len) instead of O(len * n).
///
/// A sliding window sum with Neumaier compensation, re-summed from scratch every `n` samples so no drift can build
/// up, and exactly zero wherever the window holds only zeros (as the direct sum is). It agrees with numpy's direct
/// convolution to ~1e-16 relative, not to the bit: numpy multiplies each term by 1/n before summing, this divides once.
pub fn boxcar_same(x: &[f64], n: usize) -> Vec<f64> {
    let len = x.len();
    if len == 0 || n == 0 {
        return vec![0.0; len];
    }
    let w = 1.0 / n as f64;
    let off = (n - 1) / 2; // 'same' keeps full-convolution indices off .. off + len
    let mut out = vec![0.0f64; len];
    // output i sums x[j] for j in [i + off - (n - 1), i + off], clipped to the signal
    let window = |i: usize| -> (usize, usize) {
        let hi = (i + off).min(len - 1);
        let lo = (i + off).saturating_sub(n - 1);
        (lo, hi)
    };
    let exact = |lo: usize, hi: usize| -> (f64, f64, usize) {
        let (mut s, mut c, mut nz) = (0.0f64, 0.0f64, 0usize);
        for &v in &x[lo..=hi] {
            let t = s + v;
            c += if s.abs() >= v.abs() { (s - t) + v } else { (v - t) + s };
            s = t;
            nz += (v != 0.0) as usize;
        }
        (s, c, nz)
    };
    let (mut lo, mut hi) = window(0);
    let (mut s, mut c, mut nz) = exact(lo, hi);
    for i in 0..len {
        if i > 0 {
            let (nlo, nhi) = window(i);
            if i % n == 0 {
                let r = exact(nlo, nhi);
                s = r.0;
                c = r.1;
                nz = r.2;
            } else {
                for j in hi + 1..=nhi {
                    let v = x[j];
                    let t = s + v;
                    c += if s.abs() >= v.abs() { (s - t) + v } else { (v - t) + s };
                    s = t;
                    nz += (v != 0.0) as usize;
                }
                for j in lo..nlo {
                    let v = -x[j];
                    let t = s + v;
                    c += if s.abs() >= v.abs() { (s - t) + v } else { (v - t) + s };
                    s = t;
                    nz -= (v != 0.0) as usize;
                }
            }
            lo = nlo;
            hi = nhi;
        }
        out[i] = if nz == 0 { 0.0 } else { (s + c) * w };
    }
    out
}

#[pyfunction]
pub fn boxcar_same_f64<'py>(py: Python<'py>, x: PyReadonlyArray1<'py, f64>, n: usize) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs: Vec<f64> = x.as_array().iter().copied().collect();
    let y = py.allow_threads(|| boxcar_same(&xs, n));
    Ok(PyArray1::from_vec_bound(py, y))
}

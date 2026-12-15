//! QA-gate kernels: band-pass levels in fixed windows (`quality_gate.masking_rows`, `quality_gate._band_frames`).
//!
//! The filters are designed in Python (`butter(..., output='sos')`) and the gate decides what a level means; this
//! module only filters and averages. Per band, the arithmetic is the Python path's in `f64`: `scipy.signal.sosfilt`
//! sample by sample, the square, then numpy's own pairwise sum of each window (`np.mean(..., axis=1)` on a
//! C-contiguous `(windows, win)` array) divided by the window length. Bands run in parallel; nothing is reduced
//! across bands.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// numpy's `pairwise_sum` for float64 (`numpy/_core/src/umath/loops_utils.h.src`): eight accumulators up to 128
/// values, halves (on a multiple of eight) above that.
pub fn pairwise_sum(a: &[f64]) -> f64 {
    let n = a.len();
    if n < 8 {
        let mut res = 0.0;
        for &v in a {
            res += v;
        }
        res
    } else if n <= 128 {
        let mut r = [a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]];
        let mut i = 8;
        while i < n - (n % 8) {
            for j in 0..8 {
                r[j] += a[i + j];
            }
            i += 8;
        }
        let mut res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        while i < n {
            res += a[i];
            i += 1;
        }
        res
    } else {
        let mut n2 = n / 2;
        n2 -= n2 % 8;
        pairwise_sum(&a[..n2]) + pairwise_sum(&a[n2..])
    }
}

/// Mean square of `sosfilt(sos, x)` in each whole window of `win` samples (a trailing part window is dropped).
pub fn band_mean_square(x: &[f64], sos: &[f64], win: usize, out: &mut [f64]) {
    let sections = sos.len() / 6;
    let mut z = vec![0.0f64; sections * 2];
    let mut sq = vec![0.0f64; win];
    for (w, o) in out.iter_mut().enumerate() {
        for (i, s) in sq.iter_mut().enumerate() {
            let mut cur = x[w * win + i];
            for k in 0..sections {
                let c = &sos[k * 6..k * 6 + 6];
                let nw = c[0] * cur + z[k * 2];
                z[k * 2] = c[1] * cur - c[4] * nw + z[k * 2 + 1];
                z[k * 2 + 1] = c[2] * cur - c[5] * nw;
                cur = nw;
            }
            *s = cur * cur;
        }
        *o = pairwise_sum(&sq) / (win as f64);
    }
}

/// `(bands, len(x) // win)` mean squares of `x` band-passed by each `(sections, 6)` table of `sos` `(bands, 6 * sections)`.
#[pyfunction]
pub fn band_mean_square_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    sos: PyReadonlyArray2<'py, f64>,
    win: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (bands, width) = (sos.shape()[0], sos.shape()[1]);
    if win == 0 || width == 0 || width % 6 != 0 {
        return Err(PyValueError::new_err("band_mean_square_f64: sos must be (bands, 6 * sections) and win > 0"));
    }
    let xv: Vec<f64> = x.as_array().iter().copied().collect();
    let sv: Vec<f64> = sos.as_array().iter().copied().collect();
    let nw = xv.len() / win;
    let mut out = vec![0.0f64; bands * nw];
    if nw > 0 {
        py.allow_threads(|| {
            out.par_chunks_mut(nw)
                .zip(sv.par_chunks(width))
                .for_each(|(o, s)| band_mean_square(&xv, s, win, o));
        });
    }
    PyArray1::from_vec_bound(py, out).reshape([bands, nw])
}

/// One `sosfilt` pass over `x` (forward, or backward when `rev`), state `z` `(sections, 2)` set from `zi * x0`.
fn sos_pass(x: &[f64], sos: &[f64], zi: &[f64], rev: bool, out: &mut [f64]) {
    let sections = sos.len() / 6;
    let n = x.len();
    let x0 = if rev { x[n - 1] } else { x[0] };
    let mut z: Vec<f64> = zi.iter().map(|v| v * x0).collect();
    for i in 0..n {
        let j = if rev { n - 1 - i } else { i };
        let mut cur = x[j];
        for k in 0..sections {
            let c = &sos[k * 6..k * 6 + 6];
            let nw = c[0] * cur + z[k * 2];
            z[k * 2] = c[1] * cur - c[4] * nw + z[k * 2 + 1];
            z[k * 2 + 1] = c[2] * cur - c[5] * nw;
            cur = nw;
        }
        out[j] = cur;
    }
}

/// Mean square of `scipy.signal.sosfiltfilt(sos, x)` given the odd-extended input `ext` (`padlen` samples each side)
/// and `sosfilt_zi(sos)` as `zi`: the forward pass from `zi * ext[0]`, the backward pass from `zi * y[-1]`, the pad
/// cut off, then numpy's pairwise mean of the squares in time order.
pub fn filtfilt_mean_square(ext: &[f64], sos: &[f64], zi: &[f64], padlen: usize) -> f64 {
    let n = ext.len();
    let mut fwd = vec![0.0f64; n];
    sos_pass(ext, sos, zi, false, &mut fwd);
    let mut back = vec![0.0f64; n];
    sos_pass(&fwd, sos, zi, true, &mut back);
    drop(fwd);
    let body = &mut back[padlen..n - padlen];
    for v in body.iter_mut() {
        *v *= *v;
    }
    pairwise_sum(body) / (body.len() as f64)
}

/// `(bands,)` mean squares of `sosfiltfilt` of one odd-extended signal through each band. `sos` `(bands, 6 * sections)`,
/// `zi` `(bands, 2 * sections)`. Bands run in parallel.
#[pyfunction]
pub fn filtfilt_mean_square_f64<'py>(
    py: Python<'py>,
    ext: PyReadonlyArray1<'py, f64>,
    sos: PyReadonlyArray2<'py, f64>,
    zi: PyReadonlyArray2<'py, f64>,
    padlen: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let (bands, width) = (sos.shape()[0], sos.shape()[1]);
    if width == 0 || width % 6 != 0 || zi.shape() != [bands, width / 3] {
        return Err(PyValueError::new_err("filtfilt_mean_square_f64: sos must be (bands, 6 * sections) and zi (bands, 2 * sections)"));
    }
    let xv: Vec<f64> = ext.as_array().iter().copied().collect();
    if xv.len() <= 2 * padlen {
        return Err(PyValueError::new_err("filtfilt_mean_square_f64: the signal is not longer than its padding"));
    }
    let sv: Vec<f64> = sos.as_array().iter().copied().collect();
    let zv: Vec<f64> = zi.as_array().iter().copied().collect();
    let mut out = vec![0.0f64; bands];
    py.allow_threads(|| {
        out.par_iter_mut()
            .zip(sv.par_chunks(width))
            .zip(zv.par_chunks(width / 3))
            .for_each(|((o, s), z)| *o = filtfilt_mean_square(&xv, s, z, padlen));
    });
    Ok(PyArray1::from_vec_bound(py, out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pairwise_sum_of_ones_is_the_count() {
        for n in [0usize, 3, 8, 127, 128, 129, 1000, 22050] {
            assert_eq!(pairwise_sum(&vec![1.0; n]), n as f64);
        }
    }

    #[test]
    fn identity_filtfilt_is_the_signal_power() {
        let x: Vec<f64> = (0..64).map(|i| if i % 2 == 0 { 0.5 } else { -0.5 }).collect();
        let sos = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
        let zi = [0.0, 0.0];
        assert_eq!(filtfilt_mean_square(&x, &sos, &zi, 4), 0.25);
    }

    #[test]
    fn identity_section_gives_the_signal_power() {
        let x: Vec<f64> = (0..100).map(|i| if i % 2 == 0 { 1.0 } else { -1.0 }).collect();
        let sos = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
        let mut out = [0.0; 3];
        band_mean_square(&x, &sos, 30, &mut out);
        assert!(out.iter().all(|&v| v == 1.0));
    }
}

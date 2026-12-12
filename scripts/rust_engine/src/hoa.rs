//! Ambisonic encode and decode kernels for `spatial_engine/hoa.py`.
//!
//! NumPy `complex64` maps to `num_complex::Complex32` (`Complex<f32>`) — **never** `Complex64`,
//! which is `Complex<f64>` (NumPy `complex128`) and would double the spectra's memory.
//!
//! The summations here are tiny reductions of 1–4 terms per output sample; they run in the same
//! ascending order as the NumPy expressions (`signals[a:b] @ gains`), so they agree to <1e-6.

use num_complex::Complex32;
use numpy::{
    Complex32 as NpC32, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3,
    PyReadwriteArray1, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// `out[t, k] = s[t] * g[k]` — one fixed-direction source into all harmonics (`hoa.encode`, `g.ndim == 1`).
pub fn encode_block_into(s: &[f32], g: &[f32], out: &mut [f32], n: usize, k: usize) {
    if n * k >= 4096 && k > 0 {
        out.par_chunks_mut(k).enumerate().for_each(|(t, row)| {
            let st = s[t];
            for j in 0..k {
                row[j] = st * g[j];
            }
        });
        return;
    }
    for t in 0..n {
        let st = s[t];
        let row = &mut out[t * k..(t + 1) * k];
        for j in 0..k {
            row[j] = st * g[j];
        }
    }
}

/// `out[t, k] = sum_j signals[t, j] * gains[j, k]` — several signals in one pass (`hoa.encode_many`).
///
/// The inner sum is ascending in `j`, one `+=` at a time, matching the NumPy matmul's order.
pub fn encode_many_block_into(sig: &[f32], gains: &[f32], out: &mut [f32], n: usize, taps: usize, k: usize) {
    if n * k >= 4096 && k > 0 {
        out.par_chunks_mut(k).enumerate().for_each(|(t, row)| {
            let src = &sig[t * taps..(t + 1) * taps];
            for j in 0..k {
                row[j] = 0.0;
            }
            for (j, &sv) in src.iter().enumerate() {
                let g = &gains[j * k..(j + 1) * k];
                for h in 0..k {
                    row[h] += sv * g[h];
                }
            }
        });
        return;
    }
    for t in 0..n {
        let src = &sig[t * taps..(t + 1) * taps];
        let row = &mut out[t * k..(t + 1) * k];
        for j in 0..k {
            row[j] = 0.0;
        }
        for (j, &sv) in src.iter().enumerate() {
            let g = &gains[j * k..(j + 1) * k];
            for h in 0..k {
                row[h] += sv * g[h];
            }
        }
    }
}

/// `prod = spec * resp`, elementwise, into `prod` (in place, `complex64`).
pub fn tap_multiply_into(spec: &[Complex32], resp: &[Complex32], prod: &mut [Complex32]) {
    for i in 0..prod.len() {
        prod[i] = spec[i] * resp[i];
    }
}

/// `y[e, f] = sum_k f[f, k] * h[e, f, k]` — the MagLS decode of one block of harmonic signals.
///
/// `f` is `(bins, k)`, `h` is `(2, bins, k)`, `y` is `(2, bins)`. The sum over `k` is ascending,
/// so the result is deterministic and thread-count independent.
pub fn binaural_block_into(f: &[Complex32], h: &[Complex32], y: &mut [Complex32], bins: usize, k: usize) {
    if bins * k >= 2048 && bins > 0 {
        let (y0, y1) = y.split_at_mut(bins);
        let h0 = &h[..bins * k];
        let h1 = &h[bins * k..2 * bins * k];
        let solve = |yo: &mut [Complex32], he: &[Complex32]| {
            yo.par_iter_mut().enumerate().for_each(|(b, dst)| {
                let frow = &f[b * k..(b + 1) * k];
                let hrow = &he[b * k..(b + 1) * k];
                let mut acc = Complex32::new(0.0, 0.0);
                for j in 0..k {
                    acc += frow[j] * hrow[j];
                }
                *dst = acc;
            });
        };
        rayon::join(|| solve(y0, h0), || solve(y1, h1));
        return;
    }
    for e in 0..2usize {
        let hoff = e * bins * k;
        for b in 0..bins {
            let frow = &f[b * k..(b + 1) * k];
            let hrow = &h[hoff + b * k..hoff + (b + 1) * k];
            let mut acc = Complex32::new(0.0, 0.0);
            for j in 0..k {
                acc += frow[j] * hrow[j];
            }
            y[e * bins + b] = acc;
        }
    }
}

#[pyfunction]
pub fn encode_block<'py>(
    py: Python<'py>,
    s: PyReadonlyArray1<'py, f32>,
    g: PyReadonlyArray1<'py, f32>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let sv = s.as_array();
    let gv = g.as_array();
    let s = sv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_block: signal is not contiguous"))?;
    let g = gv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_block: gains are not contiguous"))?;
    let (n, k) = (s.len(), g.len());
    let arr = PyArray2::<f32>::zeros_bound(py, [n, k], false);
    if n > 0 && k > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("encode_block: output not contiguous"))?;
        py.allow_threads(|| encode_block_into(s, g, out, n, k));
    }
    Ok(arr)
}

#[pyfunction]
pub fn encode_many_block<'py>(
    py: Python<'py>,
    signals: PyReadonlyArray2<'py, f32>,
    gains: PyReadonlyArray2<'py, f32>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let shape = signals.shape().to_vec();
    let gshape = gains.shape().to_vec();
    if shape[1] != gshape[0] {
        return Err(PyValueError::new_err(format!(
            "encode_many_block: {} signals but {} gain rows",
            shape[1], gshape[0]
        )));
    }
    let (n, taps, k) = (shape[0], shape[1], gshape[1]);
    let sig = signals.as_array();
    let sig = sig
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_many_block: signals are not contiguous"))?;
    let gv = gains.as_array();
    let gv = gv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_many_block: gains are not contiguous"))?;
    let arr = PyArray2::<f32>::zeros_bound(py, [n, k], false);
    if n > 0 && k > 0 && taps > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("encode_many_block: output not contiguous"))?;
        py.allow_threads(|| encode_many_block_into(sig, gv, out, n, taps, k));
    }
    Ok(arr)
}

#[pyfunction]
pub fn tap_multiply<'py>(
    py: Python<'py>,
    spec: PyReadonlyArray1<'py, NpC32>,
    resp: PyReadonlyArray1<'py, NpC32>,
) -> PyResult<Bound<'py, numpy::PyArray1<NpC32>>> {
    let s = spec.as_array();
    let r = resp.as_array();
    if s.len() != r.len() {
        return Err(PyValueError::new_err(format!(
            "tap_multiply: {} bins but {} response",
            s.len(),
            r.len()
        )));
    }
    let s = s
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("tap_multiply: spectrum is not contiguous"))?;
    let r = r
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("tap_multiply: response is not contiguous"))?;
    let mut prod = vec![Complex32::new(0.0, 0.0); s.len()];
    py.allow_threads(|| tap_multiply_into(s, r, &mut prod));
    Ok(numpy::PyArray1::from_vec_bound(py, prod))
}

#[pyfunction]
pub fn binaural_block<'py>(
    py: Python<'py>,
    f: PyReadonlyArray2<'py, NpC32>,
    h: PyReadonlyArray3<'py, NpC32>,
) -> PyResult<Bound<'py, PyArray2<NpC32>>> {
    let fshape = f.shape().to_vec();
    let hshape = h.shape().to_vec();
    if hshape[0] != 2 {
        return Err(PyValueError::new_err(format!(
            "binaural_block: filters must be (2, bins, K), got ({}, {}, {})",
            hshape[0], hshape[1], hshape[2]
        )));
    }
    if fshape[0] != hshape[1] || fshape[1] != hshape[2] {
        return Err(PyValueError::new_err(format!(
            "binaural_block: field is ({}, {}) but the filters are ({}, {}, {})",
            fshape[0], fshape[1], hshape[0], hshape[1], hshape[2]
        )));
    }
    let (bins, k) = (fshape[0], fshape[1]);
    let fv = f.as_array();
    let fv = fv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("binaural_block: field is not contiguous"))?;
    let hv = h.as_array();
    let hv = hv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("binaural_block: filters are not contiguous"))?;
    let mut y = vec![Complex32::new(0.0, 0.0); 2 * bins];
    py.allow_threads(|| binaural_block_into(fv, hv, &mut y, bins, k));
    let arr = PyArray2::<NpC32>::zeros_bound(py, [2, bins], false);
    if bins > 0 {
        let mut rw = arr.try_readwrite()?;
        let dst = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("binaural_block: output not contiguous"))?;
        dst[..2 * bins].copy_from_slice(&y);
    }
    Ok(arr)
}

/// `acc[i] += sig[i] * gain` in place (`LayoutBus._add`, `float64` preserved).
pub fn layout_add_f64_into(acc: &mut [f64], sig: &[f64], gain: f64) {
    let n = acc.len().min(sig.len());
    for i in 0..n {
        acc[i] += sig[i] * gain;
    }
}

#[pyfunction]
pub fn encode_moving_block<'py>(
    py: Python<'py>,
    s: PyReadonlyArray1<'py, f32>,
    g: PyReadonlyArray2<'py, f32>,
    start: usize,
    hop: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let sv = s.as_array();
    let ss = sv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_moving_block: signal is not contiguous"))?;
    let gshape = g.shape();
    let (m, k) = (gshape[0], gshape[1]);
    let gv = g.as_array();
    let gs = gv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("encode_moving_block: gains is not contiguous"))?;
    let n = ss.len();
    let arr = PyArray2::<f32>::zeros_bound(py, [n, k], false);
    if n == 0 || k == 0 || m < 2 || hop == 0 {
        return Ok(arr);
    }
    let mut rw = arr.try_readwrite()?;
    let out = rw
        .as_slice_mut()
        .map_err(|_| PyValueError::new_err("encode_moving_block: output not contiguous"))?;
    let max_i = m - 2;
    let inv_hop = 1.0f64 / (hop as f64);
    if n * k >= 4096 {
        out.par_chunks_mut(k).enumerate().for_each(|(t, row)| {
            let at = ((start + t) as f64) * inv_hop;
            let idx = (at.floor() as usize).min(max_i);
            let fr = (at - (idx as f64)).clamp(0.0, 1.0) as f32;
            let one_m = 1.0f32 - fr;
            let st = ss[t];
            let g0 = &gs[idx * k..(idx + 1) * k];
            let g1 = &gs[(idx + 1) * k..(idx + 2) * k];
            for j in 0..k {
                row[j] = st * (g0[j] * one_m + g1[j] * fr);
            }
        });
        return Ok(arr);
    }
    for t in 0..n {
        let at = ((start + t) as f64) * inv_hop;
        let idx = (at.floor() as usize).min(max_i);
        let fr = (at - (idx as f64)).clamp(0.0, 1.0) as f32;
        let one_m = 1.0f32 - fr;
        let st = ss[t];
        let g0 = &gs[idx * k..(idx + 1) * k];
        let g1 = &gs[(idx + 1) * k..(idx + 2) * k];
        let row = &mut out[t * k..(t + 1) * k];
        for j in 0..k {
            row[j] = st * (g0[j] * one_m + g1[j] * fr);
        }
    }
    Ok(arr)
}

#[pyfunction]
pub fn layout_add_f64<'py>(
    mut acc: PyReadwriteArray1<'py, f64>,
    sig: PyReadonlyArray1<'py, f64>,
    gain: f64,
) -> PyResult<()> {
    let sig_arr = sig.as_array();
    let sig_slice = sig_arr
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("layout_add_f64: signal is not contiguous"))?;
    let mut acc_arr = acc.as_array_mut();
    let acc_slice = acc_arr
        .as_slice_mut()
        .ok_or_else(|| PyValueError::new_err("layout_add_f64: accumulator is not contiguous"))?;
    if acc_slice.len() < sig_slice.len() {
        return Err(PyValueError::new_err("layout_add_f64: accumulator shorter than signal"));
    }
    layout_add_f64_into(acc_slice, sig_slice, gain);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn encode_block_is_outer_product() {
        let s = [1.0f32, -2.0];
        let g = [0.5f32, 1.0, -0.25];
        let mut out = vec![0.0f32; 6];
        encode_block_into(&s, &g, &mut out, 2, 3);
        assert_eq!(out, vec![0.5, 1.0, -0.25, -1.0, -2.0, 0.5]);
    }

    #[test]
    fn encode_many_sums_ascending_in_taps() {
        // s = [[1, 2]], g = [[1, 0], [0, 1]] -> [1, 2]
        let sig = [1.0f32, 2.0];
        let gains = [1.0f32, 0.0, 0.0, 1.0];
        let mut out = vec![0.0f32; 2];
        encode_many_block_into(&sig, &gains, &mut out, 1, 2, 2);
        assert_eq!(out, vec![1.0, 2.0]);
    }

    #[test]
    fn encode_many_matches_naive_matmul() {
        let (n, taps, k) = (4usize, 3usize, 5usize);
        let sig: Vec<f32> = (0..n * taps).map(|i| (i as f32) * 0.25 - 1.0).collect();
        let gains: Vec<f32> = (0..taps * k).map(|i| ((i % 7) as f32) * 0.1).collect();
        let mut got = vec![0.0f32; n * k];
        encode_many_block_into(&sig, &gains, &mut got, n, taps, k);
        for t in 0..n {
            for j in 0..k {
                let mut want = 0.0f32;
                for q in 0..taps {
                    want += sig[t * taps + q] * gains[q * k + j];
                }
                assert!((got[t * k + j] - want).abs() < 1e-7);
            }
        }
    }

    #[test]
    fn tap_multiply_is_elementwise() {
        let spec = [Complex32::new(1.0, 2.0), Complex32::new(-1.0, 0.5)];
        let resp = [Complex32::new(0.5, 0.0), Complex32::new(2.0, -1.0)];
        let mut prod = vec![Complex32::new(0.0, 0.0); 2];
        tap_multiply_into(&spec, &resp, &mut prod);
        assert_eq!(prod[0], spec[0] * resp[0]);
        assert_eq!(prod[1], spec[1] * resp[1]);
    }

    #[test]
    fn binaural_block_matches_einsum() {
        let (bins, k) = (3usize, 4usize);
        let f: Vec<Complex32> = (0..bins * k)
            .map(|i| Complex32::new((i as f32) * 0.1, -(i as f32) * 0.05))
            .collect();
        let h: Vec<Complex32> = (0..2 * bins * k)
            .map(|i| Complex32::new(1.0 + (i % 5) as f32 * 0.01, 0.0))
            .collect();
        let mut y = vec![Complex32::new(0.0, 0.0); 2 * bins];
        binaural_block_into(&f, &h, &mut y, bins, k);
        for e in 0..2 {
            for b in 0..bins {
                let mut want = Complex32::new(0.0, 0.0);
                for j in 0..k {
                    want += f[b * k + j] * h[e * bins * k + b * k + j];
                }
                let got = y[e * bins + b];
                assert!((got.re - want.re).abs() < 1e-6 && (got.im - want.im).abs() < 1e-6);
            }
        }
    }

    #[test]
    fn empty_inputs_are_noops() {
        let mut out: Vec<f32> = vec![];
        encode_block_into(&[], &[1.0, 2.0], &mut out, 0, 2);
        assert!(out.is_empty());
        let mut y: Vec<Complex32> = vec![];
        binaural_block_into(&[], &[], &mut y, 0, 0);
        assert!(y.is_empty());
    }

    #[test]
    fn layout_add_f64_matches_slice_add() {
        let sig = [1.0f64, -2.0, 0.5, 4.0];
        let mut acc = [0.25f64, 0.5, -0.5, 1.0];
        layout_add_f64_into(&mut acc, &sig, 0.5);
        assert_eq!(acc, [0.75, -0.5, -0.25, 3.0]);
    }
}

//! Mix-check kernels: the peak envelope of `dsp.envelope` and the masked-attack count of
//! `mix_diagnostics._transients`.
//!
//! Each kernel reproduces the NumPy expression it replaces, operation for operation, so the numbers are the same
//! bits: `np.abs(x).max(1)` then the per-block max of the zero-padded result, and `np.interp` on the block centres
//! (NumPy's own `arr_interp`: pre-computed slopes, `slope * (x - xp[j]) + fp[j]`, the exact-knot and NaN rules).
//! Nothing here chooses a threshold or a window: those stay in Python.

use numpy::{PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::prelude::*;

/// Per-block peak of `|x|` across the channels of a C-contiguous `(n, c)` array, `n / blk + 1` blocks, the last one
/// zero-padded. A NaN anywhere in a block makes that block NaN, as `ndarray.max` does.
pub fn block_peak<T: Copy + Into<f64>>(x: &[T], n: usize, c: usize, blk: usize) -> Vec<f64> {
    let nb = n / blk + 1;
    let mut out = vec![0.0f64; nb];
    for (b, o) in out.iter_mut().enumerate() {
        let lo = b * blk;
        let hi = ((b + 1) * blk).min(n);
        let mut acc = 0.0f64;
        let mut nan = false;
        for i in lo..hi {
            for ch in 0..c {
                let v: f64 = x[i * c + ch].into();
                let a = v.abs();
                if a.is_nan() {
                    nan = true;
                } else if a > acc {
                    acc = a;
                }
            }
        }
        *o = if nan { f64::NAN } else { acc };
    }
    out
}

/// `np.interp(np.arange(len), np.arange(n) * blk + blk / 2, fp)`: the follower's control values read back at every
/// sample, with NumPy's arithmetic on its uniform grid.
pub fn interp_centres(fp: &[f64], blk: usize, len: usize) -> Vec<f64> {
    let n = fp.len();
    let mut out = vec![0.0f64; len];
    if n == 0 {
        return out;
    }
    let half = blk as f64 / 2.0;
    let xp = |j: usize| (j * blk) as f64 + half;
    let lval = fp[0];
    let rval = fp[n - 1];
    if n == 1 {
        let x0 = xp(0);
        for (i, o) in out.iter_mut().enumerate() {
            let x = i as f64;
            *o = if x < x0 { lval } else if x > x0 { rval } else { fp[0] };
        }
        return out;
    }
    let slopes: Vec<f64> = (0..n - 1).map(|j| (fp[j + 1] - fp[j]) / (xp(j + 1) - xp(j))).collect();
    let first = xp(0);
    let last = xp(n - 1);
    for (i, o) in out.iter_mut().enumerate() {
        let x = i as f64;
        if x < first {
            *o = lval;
            continue;
        }
        if x > last {
            *o = rval;
            continue;
        }
        // largest j with xp[j] <= x, in integers: 2 * j * blk + blk <= 2 * i
        let mut j = (2 * i - blk) / (2 * blk);
        if j >= n {
            j = n - 1;
        }
        let xj = xp(j);
        if j == n - 1 || xj == x {
            *o = fp[j];
            continue;
        }
        let slope = slopes[j];
        let mut r = slope * (x - xj) + fp[j];
        if r.is_nan() {
            r = slope * (x - xp(j + 1)) + fp[j + 1];
            if r.is_nan() && fp[j] == fp[j + 1] {
                r = fp[j];
            }
        }
        *o = r;
    }
    out
}

/// How many attack indices see `e_bed[a - win .. a + win].max() > e_lead[a] * 1.4` (the slice clipped to the bed).
pub fn masked_attacks(e_lead: &[f64], e_bed: &[f64], attacks: &[i64], win: usize) -> usize {
    let nb = e_bed.len();
    let mut masked = 0usize;
    for &a in attacks {
        let a = a as usize;
        let lo = a.saturating_sub(win);
        let hi = (a + win).min(nb);
        if hi <= lo {
            continue;
        }
        let mut m = e_bed[lo];
        let mut nan = m.is_nan();
        for &v in &e_bed[lo + 1..hi] {
            if v.is_nan() {
                nan = true;
            } else if v > m {
                m = v;
            }
        }
        if nan {
            continue; // NaN > anything is False
        }
        if m > e_lead[a] * 1.4 {
            masked += 1;
        }
    }
    masked
}

fn peak_py<'py, T: Copy + Into<f64> + numpy::Element + Send + Sync>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, T>,
    blk: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if blk == 0 {
        return Err(pyo3::exceptions::PyValueError::new_err("blk must be positive"));
    }
    let (n, c) = (x.shape()[0], x.shape()[1]);
    let xs = x.as_slice()?;
    let out = py.allow_threads(|| block_peak(xs, n, c, blk));
    Ok(PyArray1::from_vec_bound(py, out))
}

/// `(n / blk + 1,)` float64 block peaks of a C-contiguous float32 `(n, c)` array.
#[pyfunction]
pub fn block_peak_f32<'py>(py: Python<'py>, x: PyReadonlyArray2<'py, f32>, blk: usize) -> PyResult<Bound<'py, PyArray1<f64>>> {
    peak_py(py, x, blk)
}

/// `(n / blk + 1,)` float64 block peaks of a C-contiguous float64 `(n, c)` array.
#[pyfunction]
pub fn block_peak_f64<'py>(py: Python<'py>, x: PyReadonlyArray2<'py, f64>, blk: usize) -> PyResult<Bound<'py, PyArray1<f64>>> {
    peak_py(py, x, blk)
}

/// `np.interp(np.arange(len), np.arange(n) * blk + blk / 2, fp)` as float64.
#[pyfunction]
pub fn interp_centres_f64<'py>(
    py: Python<'py>,
    fp: PyReadonlyArray1<'py, f64>,
    blk: usize,
    len: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if blk == 0 {
        return Err(pyo3::exceptions::PyValueError::new_err("blk must be positive"));
    }
    let f = fp.as_slice()?;
    let out = py.allow_threads(|| interp_centres(f, blk, len));
    Ok(PyArray1::from_vec_bound(py, out))
}

/// The count of masked attacks (see `masked_attacks`).
#[pyfunction]
pub fn masked_attacks_f64(
    py: Python<'_>,
    e_lead: PyReadonlyArray1<'_, f64>,
    e_bed: PyReadonlyArray1<'_, f64>,
    attacks: PyReadonlyArray1<'_, i64>,
    win: usize,
) -> PyResult<usize> {
    let (l, b, a) = (e_lead.as_slice()?, e_bed.as_slice()?, attacks.as_slice()?);
    if a.iter().any(|&i| i < 0 || i as usize >= l.len()) {
        return Err(pyo3::exceptions::PyValueError::new_err("attack index out of range"));
    }
    Ok(py.allow_threads(|| masked_attacks(l, b, a, win)))
}

/// Residual between `sum_of_stems` and `target_mix`: `(residual_rms, mix_rms, residual_db)`.
pub fn stem_sum_residual(stems_sum: &[f64], mix: &[f64]) -> (f64, f64, f64) {
    let n = stems_sum.len().min(mix.len());
    if n == 0 {
        return (0.0, 0.0, -120.0);
    }
    let mut err_sq = 0.0f64;
    let mut mix_sq = 0.0f64;
    for i in 0..n {
        let d = stems_sum[i] - mix[i];
        err_sq += d * d;
        mix_sq += mix[i] * mix[i];
    }
    let err_rms = (err_sq / n as f64).sqrt();
    let mix_rms = (mix_sq / n as f64).sqrt();
    let rel_db = 20.0 * ((err_rms + 1e-12) / (mix_rms + 1e-12)).log10();
    (err_rms, mix_rms, rel_db)
}

#[pyfunction]
pub fn stem_sum_residual_f64(
    py: Python<'_>,
    stems_sum: PyReadonlyArray2<'_, f64>,
    mix: PyReadonlyArray2<'_, f64>,
) -> PyResult<(f64, f64, f64)> {
    let s = stems_sum.as_slice()?;
    let m = mix.as_slice()?;
    if s.len() != m.len() {
        return Err(pyo3::exceptions::PyValueError::new_err("stem_sum_residual_f64: shape mismatch"));
    }
    Ok(py.allow_threads(|| stem_sum_residual(s, m)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn peak_pads_last_block_and_keeps_nan() {
        let x = [0.5f32, -1.0, 0.25, 0.0, f32::NAN, 0.1];
        let out = block_peak(&x, 3, 2, 2);
        assert_eq!(out[0], 1.0);
        assert!(out[1].is_nan());
    }

    #[test]
    fn interp_matches_hand_values() {
        // blk 4: knots at 2, 6, 10
        let out = interp_centres(&[0.0, 4.0, 8.0], 4, 12);
        assert_eq!(out, vec![0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 8.0]);
    }

    #[test]
    fn masked_counts_louder_bed() {
        let lead = [1.0, 1.0, 1.0];
        let bed = [0.0, 2.0, 0.0];
        assert_eq!(masked_attacks(&lead, &bed, &[0], 1), 0);
        assert_eq!(masked_attacks(&lead, &bed, &[0, 2], 1), 1);
        assert_eq!(masked_attacks(&lead, &bed, &[1], 1), 1);
    }
}

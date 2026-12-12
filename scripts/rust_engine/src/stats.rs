//! Block statistics: the loops that walk a whole stem to produce one number per window.
//!
//! These are reductions, so the accumulation order matters: each window's sum is a single ascending
//! pass in `f64`, exactly like `np.einsum('ij,ij->', seg, seg, dtype=np.float64)`. Nothing here is
//! parallelised across samples — a parallel sum would reorder the additions and change the last bit.

use numpy::{PyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Sum of squares of every row `[i, i + win)` over a `(n, c)` block, ascending in `i` then channel.
///
/// Returns one value per window: `sum_{i, j} x[i, j]^2`, i.e. what `np.einsum('ij,ij->', seg, seg,
/// dtype=np.float64)` adds up. The final square root stays with the caller.
pub fn window_energy_into(x: &[f64], c: usize, win: usize, out: &mut [f64]) {
    for (k, slot) in out.iter_mut().enumerate() {
        let base = k * win * c;
        let mut acc = 0.0f64;
        for i in 0..win {
            let row = base + i * c;
            for j in 0..c {
                let v = x[row + j];
                acc += v * v;
            }
        }
        *slot = acc;
    }
}

/// Largest `|x|` in a `(n, c)` block.
pub fn abs_max(x: &[f64]) -> f64 {
    let mut peak = 0.0f64;
    for &v in x {
        let a = v.abs();
        if a > peak {
            peak = a;
        }
    }
    peak
}

/// Largest `|x|` per row of a `(n, c)` block — the envelope `trim_tail` reads.
pub fn abs_max_rows_into(x: &[f64], n: usize, c: usize, out: &mut [f64]) {
    for i in 0..n {
        let row = &x[i * c..(i + 1) * c];
        let mut peak = 0.0f64;
        for &v in row {
            let a = v.abs();
            if a > peak {
                peak = a;
            }
        }
        out[i] = peak;
    }
}

fn as_2d_f64(arr: PyReadonlyArray2<'_, f64>, what: &str) -> PyResult<(Vec<f64>, usize, usize)> {
    let shape = arr.shape().to_vec();
    let view = arr.as_array();
    let data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err(format!("{what}: array is not C-contiguous")))?
        .to_vec();
    Ok((data, shape[0], shape[1]))
}

#[pyfunction]
pub fn window_energy<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    win: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let (data, n, c) = as_2d_f64(x, "window_energy")?;
    if win == 0 {
        return Err(PyValueError::new_err("window_energy: win must be positive"));
    }
    let count = n / win;
    let mut out = vec![0.0f64; count];
    py.allow_threads(|| window_energy_into(&data, c, win, &mut out));
    Ok(PyArray1::from_vec_bound(py, out))
}

#[pyfunction]
pub fn absolute_peak<'py>(py: Python<'py>, x: PyReadonlyArray2<'py, f64>) -> PyResult<f64> {
    let (data, _n, _c) = as_2d_f64(x, "absolute_peak")?;
    Ok(py.allow_threads(|| abs_max(&data)))
}

#[pyfunction]
pub fn envelope<'py>(py: Python<'py>, x: PyReadonlyArray2<'py, f64>) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let (data, n, c) = as_2d_f64(x, "envelope")?;
    let mut out = vec![0.0f64; n];
    py.allow_threads(|| abs_max_rows_into(&data, n, c, &mut out));
    Ok(PyArray1::from_vec_bound(py, out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn window_energy_sums_rows_in_order() {
        // 2 windows of 2 rows x 2 channels
        let x = [1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 4.0, 4.0];
        let mut out = vec![0.0f64; 2];
        window_energy_into(&x, 2, 2, &mut out);
        assert_eq!(out, vec![1.0 + 1.0 + 4.0 + 4.0, 9.0 + 9.0 + 16.0 + 16.0]);
    }

    #[test]
    fn window_energy_is_a_single_ascending_pass() {
        // 0.1 has no exact binary representation: the order of the additions is observable here
        let x = [0.1f64; 8];
        let mut out = vec![0.0f64; 1];
        window_energy_into(&x, 1, 8, &mut out);
        let mut want = 0.0f64;
        for _ in 0..8 {
            want += 0.1 * 0.1;
        }
        assert_eq!(out[0], want);
    }

    #[test]
    fn abs_max_picks_the_largest_magnitude() {
        assert_eq!(abs_max(&[0.5, -2.0, 1.5]), 2.0);
        assert_eq!(abs_max(&[]), 0.0);
    }

    #[test]
    fn envelope_is_per_row() {
        let x = [0.1, -0.4, 0.9, 0.2];
        let mut out = vec![0.0f64; 2];
        abs_max_rows_into(&x, 2, 2, &mut out);
        assert_eq!(out, vec![0.4, 0.9]);
    }

    #[test]
    fn partial_window_is_not_reported() {
        // 3 rows, win 2 -> 1 whole window; the trailing row is dropped, as `range(0, len-win+1, win)` does
        let x = [1.0, 1.0, 1.0];
        let mut out = vec![0.0f64; 1];
        window_energy_into(&x, 1, 2, &mut out);
        assert_eq!(out, vec![2.0]);
    }
}

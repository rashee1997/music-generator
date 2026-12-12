//! Feedback-free overlap-add kernels for the STFT stage (`spatial_hrtf/binaural.py:_ola_rows`).
//!
//! Both accumulation kernels must be **bit-identical** to the Python/numba loops: same
//! ascending frame order, same ascending tap order, one `+=` at a time, `f64`.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// `buf[starts[i] + j] += rows[i, j]` for every frame `i` and tap `j`, in place.
///
/// Order is fixed (frame ascending, tap ascending) so the running sum is bit-identical
/// to `binaural_jit.ola_add`.
pub fn ola_add_inplace(buf: &mut [f64], rows: &[f64], n_rows: usize, width: usize, starts: &[i64]) {
    for i in 0..n_rows {
        let base = starts[i] as usize;
        let row = &rows[i * width..(i + 1) * width];
        let dst = &mut buf[base..base + width];
        for j in 0..width {
            dst[j] += row[j];
        }
    }
}

/// `wsum[starts[i] + j] += w[j]` for every frame `i`, in place.
pub fn ola_wsum_inplace(wsum: &mut [f64], w: &[f64], starts: &[i64]) {
    let block = w.len();
    for &st in starts {
        let base = st as usize;
        let dst = &mut wsum[base..base + block];
        for j in 0..block {
            dst[j] += w[j];
        }
    }
}

/// 4-point cubic Lagrange read of `x` at `k - delay[k]`, clamped to the signal.
///
/// Same weights and same clamp band (`i0` in `[1, n-3]`) as `binaural_jit.lagrange4`,
/// so a delay of 0 is the identity for every sample, including both edges.
pub fn lagrange4_into(x: &[f64], delay: &[f64], out: &mut [f64]) {
    let n = x.len();
    if n == 0 {
        return;
    }
    if n < 4 {
        out[..n].copy_from_slice(x);
        return;
    }
    let last = (n - 3) as f64;
    let eval = |k: usize| -> f64 {
        let mut pos = k as f64 - delay[k];
        if pos < 0.0 {
            pos = 0.0;
        }
        if pos > (n - 1) as f64 {
            pos = (n - 1) as f64;
        }
        let mut i0 = pos as usize;
        if (i0 as f64) < 1.0 {
            i0 = 1;
        }
        if (i0 as f64) > last {
            i0 = n - 3;
        }
        let t = pos - i0 as f64;
        let v0 = x[i0 - 1];
        let v1 = x[i0];
        let v2 = x[i0 + 1];
        let v3 = x[i0 + 2];
        let w0 = -t * (t - 1.0) * (t - 2.0) / 6.0;
        let w1 = (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0;
        let w2 = -(t + 1.0) * t * (t - 2.0) / 2.0;
        let w3 = (t + 1.0) * t * (t - 1.0) / 6.0;
        w0 * v0 + w1 * v1 + w2 * v2 + w3 * v3
    };
    if n >= 4096 {
        out.par_iter_mut().enumerate().for_each(|(k, dst)| *dst = eval(k));
    } else {
        for k in 0..n {
            out[k] = eval(k);
        }
    }
}

fn check_bounds(total: usize, starts: &[i64], span: usize) -> PyResult<()> {
    for &st in starts {
        if st < 0 || (st as usize).saturating_add(span) > total {
            return Err(PyValueError::new_err(format!(
                "ola_add/ola_wsum: frame start {st} + width {span} exceeds buffer length {total}"
            )));
        }
    }
    Ok(())
}

// The OLA kernels mutate a NumPy buffer in place. `try_readwrite` is the crate's
// safe aliasing check (it fails rather than aliasing); the Python shim falls back
// to the numba path on error, so a rejected view is never a render failure.
#[pyfunction]
pub fn ola_add<'py>(
    buf: &Bound<'py, PyArray1<f64>>,
    rows: PyReadonlyArray2<'py, f64>,
    starts: PyReadonlyArray1<'py, i64>,
    width: usize,
) -> PyResult<()> {
    let rows = rows.as_array();
    let starts = starts.as_array();
    let shape = rows.shape();
    if shape[1] != width {
        return Err(PyValueError::new_err(format!(
            "ola_add: rows has width {} but width={width}",
            shape[1]
        )));
    }
    if shape[0] != starts.len() {
        return Err(PyValueError::new_err(format!(
            "ola_add: {} frames but {} starts",
            shape[0],
            starts.len()
        )));
    }
    let n = buf.shape()[0];
    let rows = rows
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("ola_add: rows not contiguous"))?;
    let starts = starts
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("ola_add: starts not contiguous"))?;
    check_bounds(n, starts, width)?;
    let mut rw = buf.try_readwrite()?;
    let dst = rw
        .as_slice_mut()
        .map_err(|e| PyValueError::new_err(format!("ola_add: buffer not contiguous: {e}")))?;
    ola_add_inplace(dst, rows, shape[0], width, starts);
    Ok(())
}

#[pyfunction]
pub fn ola_wsum<'py>(
    wsum: &Bound<'py, PyArray1<f64>>,
    w: PyReadonlyArray1<'py, f64>,
    starts: PyReadonlyArray1<'py, i64>,
    block: usize,
) -> PyResult<()> {
    let w = w.as_array();
    let starts = starts.as_array();
    if w.len() != block {
        return Err(PyValueError::new_err(format!(
            "ola_wsum: window has {} samples but block={block}",
            w.len()
        )));
    }
    let n = wsum.shape()[0];
    let w = w
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("ola_wsum: window not contiguous"))?;
    let starts = starts
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("ola_wsum: starts not contiguous"))?;
    check_bounds(n, starts, block)?;
    let mut rw = wsum.try_readwrite()?;
    let dst = rw
        .as_slice_mut()
        .map_err(|e| PyValueError::new_err(format!("ola_wsum: sum not contiguous: {e}")))?;
    ola_wsum_inplace(dst, w, starts);
    Ok(())
}

#[pyfunction]
pub fn lagrange4<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    delay: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let x = x.as_array();
    let delay = delay.as_array();
    if x.len() != delay.len() {
        return Err(PyValueError::new_err(format!(
            "lagrange4: {} samples but {} delays",
            x.len(),
            delay.len()
        )));
    }
    // The inputs are borrowed, not copied: on a 3-minute stem each copy is ~20 MB, which cost more
    // than the interpolation itself. Only the output is allocated.
    let xs = x
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("lagrange4: x not contiguous"))?;
    let ds = delay
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("lagrange4: delay not contiguous"))?;
    let mut out = vec![0.0f64; xs.len()];
    lagrange4_into(xs, ds, &mut out);
    Ok(PyArray1::from_vec_bound(py, out))
}

/// `hoa.read(x, pos)` — 4-point Lagrange interpolation at explicit sample positions `pos`.
#[pyfunction]
pub fn lagrange4_pos_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    pos: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xv = x.as_array();
    let xs = xv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("lagrange4_pos_f64: x not contiguous"))?;
    let pv = pos.as_array();
    let ps = pv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("lagrange4_pos_f64: pos not contiguous"))?;
    let n = xs.len();
    let m = ps.len();
    let mut out = vec![0.0f64; m];
    if n < 4 {
        let fill = if n > 0 { xs[0] } else { 0.0 };
        out.fill(fill);
        return Ok(PyArray1::from_vec_bound(py, out));
    }
    let max_pos = (n - 1) as f64;
    let max_i0 = n - 3;
    py.allow_threads(|| {
        let eval = |k: usize| -> f64 {
            let p = ps[k].clamp(0.0, max_pos);
            let i0 = (p.floor() as isize).clamp(1, max_i0 as isize) as usize;
            let t = p - (i0 as f64);
            let w0 = -t * (t - 1.0) * (t - 2.0) / 6.0;
            let w1 = (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0;
            let w2 = -(t + 1.0) * t * (t - 2.0) / 2.0;
            let w3 = (t + 1.0) * t * (t - 1.0) / 6.0;
            w0 * xs[i0 - 1] + w1 * xs[i0] + w2 * xs[i0 + 1] + w3 * xs[i0 + 2]
        };
        if m >= 4096 {
            out.par_iter_mut().enumerate().for_each(|(k, dst)| *dst = eval(k));
        } else {
            for k in 0..m {
                out[k] = eval(k);
            }
        }
    });
    Ok(PyArray1::from_vec_bound(py, out))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ola_add_sums_in_frame_order() {
        let mut buf = vec![0.0f64; 8];
        let rows = vec![1.0, 2.0, 3.0, 4.0, 10.0, 20.0, 30.0, 40.0];
        let starts = vec![0i64, 2];
        ola_add_inplace(&mut buf, &rows, 2, 4, &starts);
        assert_eq!(buf, vec![1.0, 2.0, 13.0, 24.0, 30.0, 40.0, 0.0, 0.0]);
    }

    #[test]
    fn ola_wsum_adds_window_per_frame() {
        let mut wsum = vec![0.0f64; 6];
        let w = vec![0.5, 1.0, 0.5];
        ola_wsum_inplace(&mut wsum, &w, &[0i64, 2]);
        assert_eq!(wsum, vec![0.5, 1.0, 1.0, 1.0, 0.5, 0.0]);
    }

    #[test]
    fn lagrange4_zero_delay_is_identity() {
        let x: Vec<f64> = (0..32).map(|i| (i as f64).sin()).collect();
        let delay = vec![0.0f64; 32];
        let mut out = vec![0.0f64; 32];
        lagrange4_into(&x, &delay, &mut out);
        for i in 0..32 {
            assert!((out[i] - x[i]).abs() < 1e-15, "sample {i}");
        }
    }

    #[test]
    fn lagrange4_reproduces_a_line() {
        // A cubic Lagrange read is exact on a linear signal away from the clamp band.
        let x: Vec<f64> = (0..64).map(|i| 2.0 * i as f64 + 1.0).collect();
        let delay: Vec<f64> = (0..64).map(|i| 0.25 + (i as f64) * 0.0).collect();
        let mut out = vec![0.0f64; 64];
        lagrange4_into(&x, &delay, &mut out);
        for i in 1..61 {
            let pos = i as f64 - 0.25;
            assert!((out[i] - (2.0 * pos + 1.0)).abs() < 1e-12, "sample {i}");
        }
    }

    #[test]
    fn lagrange4_short_signal_copies() {
        let x = vec![0.1, 0.2];
        let mut out = vec![0.0f64; 2];
        lagrange4_into(&x, &[0.0, 0.0], &mut out);
        assert_eq!(out, x);
    }
}

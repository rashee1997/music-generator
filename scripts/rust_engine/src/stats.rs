//! Block statistics: the loops that walk a whole stem to produce one number per window.
//!
//! These are reductions, so the accumulation order matters: each window's sum is a single ascending
//! pass in `f64`, exactly like `np.einsum('ij,ij->', seg, seg, dtype=np.float64)`. Nothing here is
//! parallelised across samples — a parallel sum would reorder the additions and change the last bit.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use realfft::RealFftPlanner;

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

#[inline]
fn to_db(p: f64) -> f64 {
    if p > 1e-12 {
        10.0 * p.log10()
    } else {
        -120.0
    }
}

/// Fast `stem_telemetry.frame_features` kernel: computes `(rms_db, bands_db, flux)` across `n_frames`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn telemetry_frames<'py>(
    py: Python<'py>,
    y: PyReadonlyArray1<'py, f64>,
    pad: PyReadonlyArray1<'py, f64>,
    window: PyReadonlyArray1<'py, f64>,
    hop: usize,
    win_size: usize,
    n_frames: usize,
    band_ranges: PyReadonlyArray2<'py, usize>,
    norm: f64,
) -> PyResult<(Bound<'py, PyArray1<f64>>, Bound<'py, PyArray2<f64>>, Bound<'py, PyArray1<f64>>)> {
    let ys = y.as_slice()?;
    let ps = pad.as_slice()?;
    let ws = window.as_slice()?;
    if ws.len() != win_size {
        return Err(PyValueError::new_err("telemetry_frames: window length mismatch"));
    }
    let br_shape = band_ranges.shape();
    let n_bands = br_shape[0];
    if br_shape[1] != 2 {
        return Err(PyValueError::new_err("telemetry_frames: band_ranges must be (B, 2)"));
    }
    let brs = band_ranges.as_slice()?;
    let bins = win_size / 2 + 1;
    let mut planner = RealFftPlanner::<f64>::new();
    let fwd = planner.plan_fft_forward(win_size);

    let frame_results: Vec<(f64, Vec<f64>, Vec<f64>)> = py.allow_threads(|| {
        (0..n_frames)
            .into_par_iter()
            .map(|i| {
                let c0 = (i * hop).min(ys.len());
                let c1 = ((i + 1) * hop).min(ys.len());
                let rms = if c1 > c0 {
                    let mut sum = 0.0f64;
                    for &v in &ys[c0..c1] {
                        sum += v * v;
                    }
                    to_db(sum / ((c1 - c0) as f64))
                } else {
                    -120.0
                };

                let p0 = i * hop;
                let mut seg = vec![0.0f64; win_size];
                for j in 0..win_size {
                    seg[j] = ps[p0 + j] * ws[j];
                }
                let mut spec = fwd.make_output_vec();
                let mut scratch = fwd.make_scratch_vec();
                let _ = fwd.process_with_scratch(&mut seg, &mut spec, &mut scratch);
                let mut mag = vec![0.0f64; bins];
                for b in 0..bins {
                    mag[b] = spec[b].norm();
                }

                let mut bands = vec![0.0f64; n_bands];
                for bi in 0..n_bands {
                    let lo = brs[bi * 2].min(bins);
                    let hi = brs[bi * 2 + 1].min(bins);
                    let mut psum = 0.0f64;
                    for b in lo..hi {
                        let m = mag[b];
                        psum += (m * m) / norm;
                    }
                    bands[bi] = to_db(psum);
                }
                (rms, bands, mag)
            })
            .collect()
    });

    let mut rms_out = vec![0.0f64; n_frames];
    let mut flux_out = vec![0.0f64; n_frames];
    let bands_arr = PyArray2::<f64>::zeros_bound(py, [n_frames, n_bands], false);
    {
        let mut rw = bands_arr.try_readwrite()?;
        let bslice = rw.as_slice_mut()?;
        for i in 0..n_frames {
            rms_out[i] = frame_results[i].0;
            for bi in 0..n_bands {
                bslice[i * n_bands + bi] = frame_results[i].1[bi];
            }
            if i > 0 {
                let prev = &frame_results[i - 1].2;
                let cur = &frame_results[i].2;
                let mut fsum = 0.0f64;
                for b in 0..bins {
                    let d = cur[b] - prev[b];
                    if d > 0.0 {
                        fsum += d;
                    }
                }
                flux_out[i] = fsum;
            }
        }
    }
    Ok((
        PyArray1::from_vec_bound(py, rms_out),
        bands_arr,
        PyArray1::from_vec_bound(py, flux_out),
    ))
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

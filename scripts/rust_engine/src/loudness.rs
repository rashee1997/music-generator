//! BS.1770 gating-block energies for `scripts/loudness.py` (`Blocks`): the one expensive part of the meter.
//!
//! K-weighting (the stages and their passband gains come from Python, pyloudnorm's own coefficients), the
//! weighted instantaneous power summed over channels, then the mean of each `n_block`-sample block every `hop`
//! samples, through one running sum, exactly as the Python path does it with `np.cumsum`. Gating, the short-term
//! series and the loudness range stay in Python: they are decisions on these numbers, not arithmetic.
//!
//! Arithmetic order matches the numpy path: each channel filtered in `f64` with `lfilter`'s direct form II
//! transposed from rest, `power[i] = sum_j k[i, j] * k[i, j] * w[j]` in channel order, a sequential running sum,
//! and `(c[s + n_block] - c[s]) / n_block`. Agreement is to rounding (about 1e-12 relative), not bit for bit,
//! because numpy's `einsum` may sum the channels in another order.

use numpy::{PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// One normalised biquad stage: `b`, `a` (a[0] == 1) and the passband gain applied to its output.
pub type Stage = ([f64; 3], [f64; 3], f64);

/// `gain * lfilter(b, a, x)` in place, from rest.
fn stage_in_place(x: &mut [f64], st: &Stage) {
    let (b, a, gain) = (&st.0, &st.1, st.2);
    let (mut z0, mut z1) = (0.0f64, 0.0f64);
    for v in x.iter_mut() {
        let xi = *v;
        let y = b[0] * xi + z0;
        z0 = b[1] * xi - a[1] * y + z1;
        z1 = b[2] * xi - a[2] * y;
        *v = gain * y;
    }
}

/// Block energies `z[j]` of an interleaved `(n, c)` signal: K-weighted, channel-weighted power averaged over
/// blocks of `n_block` samples starting every `hop` samples (the last block ends at or before `n`).
pub fn block_energies(
    x: &[f64],
    n: usize,
    c: usize,
    stages: &[Stage],
    weights: &[f64],
    n_block: usize,
    hop: usize,
) -> Vec<f64> {
    if n < n_block || n_block == 0 || hop == 0 || c == 0 {
        return Vec::new();
    }
    let cols: Vec<Vec<f64>> = (0..c)
        .into_par_iter()
        .map(|ch| {
            let mut col: Vec<f64> = (0..n).map(|i| x[i * c + ch]).collect();
            for st in stages {
                stage_in_place(&mut col, st);
            }
            col
        })
        .collect();
    let mut cum = vec![0.0f64; n + 1];
    let mut acc = 0.0f64;
    for i in 0..n {
        let mut p = 0.0f64;
        for ch in 0..c {
            let k = cols[ch][i];
            p += k * k * weights[ch];
        }
        acc += p;
        cum[i + 1] = acc;
    }
    let count = (n - n_block) / hop + 1;
    (0..count)
        .map(|j| {
            let s = j * hop;
            (cum[s + n_block] - cum[s]) / n_block as f64
        })
        .collect()
}

/// `loudness.Blocks(x, sr, weights).z`: the K-weighted block energies of an `(n, c)` float64 signal. `b`/`a` are
/// `(S, 3)` stages and `gains` their passband gains (pyloudnorm's meter), `weights` the per-channel power weights.
/// The caller pads a signal shorter than one block, as the Python path does.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn loudness_blocks<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    b: PyReadonlyArray2<'py, f64>,
    a: PyReadonlyArray2<'py, f64>,
    gains: PyReadonlyArray1<'py, f64>,
    weights: PyReadonlyArray1<'py, f64>,
    n_block: usize,
    hop: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let shape = x.shape().to_vec();
    let (n, c) = (shape[0], shape[1]);
    let xs = x
        .as_slice()
        .map_err(|_| PyValueError::new_err("loudness_blocks: x is not contiguous"))?;
    let (bs, as_, gs) = (b.as_slice()?, a.as_slice()?, gains.as_slice()?);
    let ws = weights.as_slice()?;
    let ns = gs.len();
    if bs.len() != 3 * ns || as_.len() != 3 * ns {
        return Err(PyValueError::new_err(
            "loudness_blocks: b and a must be (stages, 3)",
        ));
    }
    if ws.len() != c {
        return Err(PyValueError::new_err(format!(
            "loudness_blocks: {} weights for {c} channels",
            ws.len()
        )));
    }
    if n_block == 0 || hop == 0 || n < n_block {
        return Err(PyValueError::new_err(
            "loudness_blocks: need n >= n_block > 0 and hop > 0",
        ));
    }
    let mut stages = Vec::with_capacity(ns);
    for s in 0..ns {
        let a0 = as_[3 * s];
        if a0 == 0.0 {
            return Err(PyValueError::new_err("loudness_blocks: a[0] is zero"));
        }
        stages.push((
            [bs[3 * s] / a0, bs[3 * s + 1] / a0, bs[3 * s + 2] / a0],
            [1.0, as_[3 * s + 1] / a0, as_[3 * s + 2] / a0],
            gs[s],
        ));
    }
    let z = py.allow_threads(|| block_energies(xs, n, c, &stages, ws, n_block, hop));
    Ok(PyArray1::from_vec_bound(py, z))
}

#[cfg(test)]
mod tests {
    use super::*;

    const PASS: Stage = ([1.0, 0.0, 0.0], [1.0, 0.0, 0.0], 1.0);

    #[test]
    fn constant_signal_has_its_mean_square_in_every_block() {
        let (n, c) = (1000usize, 2usize);
        let x: Vec<f64> = (0..n * c)
            .map(|i| if i % 2 == 0 { 0.5 } else { -0.25 })
            .collect();
        let z = block_energies(&x, n, c, &[PASS], &[1.0, 2.0], 400, 100);
        assert_eq!(z.len(), (n - 400) / 100 + 1);
        for v in z {
            assert!((v - (0.25 + 2.0 * 0.0625)).abs() < 1e-12, "{v}");
        }
    }

    #[test]
    fn gain_stage_scales_power_by_its_square() {
        let x = vec![1.0f64; 50];
        let st: Stage = ([1.0, 0.0, 0.0], [1.0, 0.0, 0.0], 3.0);
        let z = block_energies(&x, 50, 1, &[st], &[1.0], 10, 10);
        assert!(z.iter().all(|v| (v - 9.0).abs() < 1e-12));
    }

    #[test]
    fn short_signal_has_no_blocks() {
        assert!(block_energies(&[0.0; 5], 5, 1, &[PASS], &[1.0], 10, 2).is_empty());
    }
}

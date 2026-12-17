//! Kernels behind the fx engine's mixing effects (`fx_engine/mixfx.py`, `fx_engine/_fast.py`), so an effect print of a whole
//! stem costs the effect and not the interpreter:
//!
//! * `delay_taps_f32`: the feedback taps of `ping_delay` summed in one pass (numpy adds them one full-stem pass per tap);
//!   the f32 products and the tap order are numpy's, so the wet signal is bit-identical.
//! * `peak_follow_f64` / `_f32`: the one-pole attack/release follower of `mixfx._ctrl_env` at its control rate, and
//!   `ctrl_env_f32` / `_f64`: the whole detector (block peaks, follower, `np.interp` back to every sample) in one pass.

use numpy::{PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// The taps of a delay line: `wet[i] = sum_k gains[k-1] * x[i - k*d]`, k = 1..K in that order, the channels swapped on odd
/// taps when `swap_odd`. x `(N, 2)` f32 C-contiguous.
#[pyfunction]
pub fn delay_taps_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    d: usize,
    gains: PyReadonlyArray1<'py, f32>,
    swap_odd: bool,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (n, c) = (x.shape()[0], x.shape()[1]);
    if c != 2 || d == 0 {
        return Err(PyValueError::new_err("delay_taps_f32: x must be (N, 2) and d > 0"));
    }
    let src = x.as_slice().map_err(|_| PyValueError::new_err("delay_taps_f32: x is not C-contiguous"))?;
    let g = gains.as_slice()?.to_vec();
    let mut wet = vec![0f32; n * 2];
    py.allow_threads(|| {
        const BLOCK: usize = 4096;
        wet.par_chunks_mut(BLOCK * 2).enumerate().for_each(|(b, out)| {
            let i0 = b * BLOCK;
            for (k1, &gk) in g.iter().enumerate() {
                let off = (k1 + 1) * d;
                let swap = swap_odd && (k1 + 1) % 2 == 1;
                let (a, z) = if swap { (1, 0) } else { (0, 1) };
                for (j, fr) in out.chunks_exact_mut(2).enumerate() {
                    let i = i0 + j;
                    if i < off {
                        continue;
                    }
                    let s = (i - off) * 2;
                    fr[0] += gk * src[s + a];
                    fr[1] += gk * src[s + z];
                }
            }
        });
    });
    let arr = numpy::ndarray::Array2::from_shape_vec((n, 2), wet).map_err(|e| PyValueError::new_err(e.to_string()))?;
    Ok(PyArray2::from_owned_array_bound(py, arr))
}

/// `e = v + c * (e - v)` with c = ca while rising, cr while falling, from e = 0.
#[pyfunction]
pub fn peak_follow_f64<'py>(py: Python<'py>, peaks: PyReadonlyArray1<'py, f64>, ca: f64, cr: f64) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let pk = peaks.as_slice()?;
    let mut out = Vec::with_capacity(pk.len());
    let mut e = 0.0f64;
    for &v in pk {
        let c = if v > e { ca } else { cr };
        e = v + c * (e - v);
        out.push(e);
    }
    Ok(PyArray1::from_vec_bound(py, out))
}

/// The same follower when the peaks are float32: numpy then runs the whole update in float32 (the Python constants are weak).
#[pyfunction]
pub fn peak_follow_f32<'py>(py: Python<'py>, peaks: PyReadonlyArray1<'py, f32>, ca: f64, cr: f64) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let pk = peaks.as_slice()?;
    let (ca, cr) = (ca as f32, cr as f32);
    let mut out = Vec::with_capacity(pk.len());
    let mut e = 0.0f32;
    for &v in pk {
        let c = if v > e { ca } else { cr };
        e = v + c * (e - v);
        out.push(e as f64);
    }
    Ok(PyArray1::from_vec_bound(py, out))
}

/// `np.interp(arange(n), (arange(m) + 0.5) * hop, env)` (numpy's formula: precomputed slopes, the breakpoint itself returned
/// exactly, the ends held).
fn interp_centres(env: &[f64], hop: usize, n: usize) -> Vec<f64> {
    let m = env.len();
    let xp = |j: usize| (j as f64 + 0.5) * hop as f64;
    let slopes: Vec<f64> = (0..m.saturating_sub(1)).map(|j| (env[j + 1] - env[j]) / (xp(j + 1) - xp(j))).collect();
    let mut out = Vec::with_capacity(n);
    let mut j = 0usize; // last breakpoint with xp(j) <= x
    for i in 0..n {
        let x = i as f64;
        if m == 1 || x < xp(0) {
            out.push(env[0]);
            continue;
        }
        while j + 1 < m && xp(j + 1) <= x {
            j += 1;
        }
        out.push(if j == m - 1 || x == xp(j) { env[j] } else { slopes[j] * (x - xp(j)) + env[j] });
    }
    out
}

macro_rules! ctrl_env_kernel {
    ($name:ident, $t:ty) => {
        /// `mixfx._ctrl_env`: block peaks every `hop` samples (the tail padded with zeros), the attack/release follower in the
        /// peaks' own dtype, interpolated back to every sample at the block centres. float64 out.
        #[pyfunction]
        pub fn $name<'py>(py: Python<'py>, mono: PyReadonlyArray1<'py, $t>, hop: usize, ca: f64, cr: f64) -> PyResult<Bound<'py, PyArray1<f64>>> {
            let x = mono.as_slice()?;
            if hop == 0 || x.is_empty() || x.iter().any(|v| !v.is_finite()) {
                return Err(PyValueError::new_err("ctrl_env: hop 0, empty or non-finite input"));
            }
            let n = x.len();
            let out = py.allow_threads(|| {
                let (ca, cr) = (ca as $t, cr as $t);
                let mut e: $t = 0.0;
                let env: Vec<f64> = x
                    .chunks(hop)
                    .map(|b| {
                        let mut v = b.iter().copied().fold(<$t>::NEG_INFINITY, <$t>::max);
                        if b.len() < hop {
                            v = v.max(0.0);
                        }
                        let c = if v > e { ca } else { cr };
                        e = v + c * (e - v);
                        e as f64
                    })
                    .collect();
                interp_centres(&env, hop, n)
            });
            Ok(PyArray1::from_vec_bound(py, out))
        }
    };
}
ctrl_env_kernel!(ctrl_env_f32, f32);
ctrl_env_kernel!(ctrl_env_f64, f64);

pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(delay_taps_f32, m)?)?;
    m.add_function(wrap_pyfunction!(peak_follow_f64, m)?)?;
    m.add_function(wrap_pyfunction!(peak_follow_f32, m)?)?;
    m.add_function(wrap_pyfunction!(ctrl_env_f32, m)?)?;
    m.add_function(wrap_pyfunction!(ctrl_env_f64, m)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn follower_rises_with_attack_and_falls_with_release() {
        let (ca, cr) = (0.5f64, 0.9f64);
        let mut e = 0.0f64;
        let mut out = vec![];
        for &v in &[1.0f64, 1.0, 0.0] {
            let c = if v > e { ca } else { cr };
            e = v + c * (e - v);
            out.push(e);
        }
        assert_eq!(out, vec![0.5, 0.75, 0.675]);
    }
}

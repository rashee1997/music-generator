//! Recursive IIR kernels: LR4 crossovers, first-order all-pass decorrelators and the bass-head split.
//!
//! All in `f64`, sample-by-sample in the same order as `scipy.signal.sosfilt` / `lfilter`, so the
//! recursion is identical to the Python path (only FMA contraction could differ, and release builds
//! here do not contract across the recursion). Coefficients are designed in Python (`butter()`); this
//! module never designs a filter.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// `y = sosfilt(sos, x, axis=0)` for a `(S, 6)` SOS table and an `(N, C)` signal.
///
/// C-contiguous `(N, C)` f64 in, same shape out. Each section runs over the whole signal before
/// the next (`sosfilt` order), with `zi` carried across samples.
pub fn sosfilt_axis0(x: &[f64], n: usize, c: usize, sos: &[f64], sections: usize, out: &mut [f64]) {
    if c >= 2 && n >= 2048 {
        let cols: Vec<Vec<f64>> = (0..c)
            .into_par_iter()
            .map(|ch| {
                let mut col: Vec<f64> = (0..n).map(|i| x[i * c + ch]).collect();
                for s in 0..sections {
                    let b0 = sos[s * 6];
                    let b1 = sos[s * 6 + 1];
                    let b2 = sos[s * 6 + 2];
                    let a0 = sos[s * 6 + 3];
                    let a1 = sos[s * 6 + 4];
                    let a2 = sos[s * 6 + 5];
                    let (b0, b1, b2, a1, a2) = (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
                    let mut z1 = 0.0f64;
                    let mut z2 = 0.0f64;
                    for xi in col.iter_mut() {
                        let v = *xi;
                        let yi = b0 * v + z1;
                        z1 = b1 * v - a1 * yi + z2;
                        z2 = b2 * v - a2 * yi;
                        *xi = yi;
                    }
                }
                col
            })
            .collect();
        for (ch, col) in cols.iter().enumerate() {
            for i in 0..n {
                out[i * c + ch] = col[i];
            }
        }
        return;
    }
    out[..n * c].copy_from_slice(&x[..n * c]);
    for s in 0..sections {
        let b0 = sos[s * 6];
        let b1 = sos[s * 6 + 1];
        let b2 = sos[s * 6 + 2];
        let a0 = sos[s * 6 + 3];
        let a1 = sos[s * 6 + 4];
        let a2 = sos[s * 6 + 5];
        let (b0, b1, b2, a1, a2) = (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
        for ch in 0..c {
            let mut z1 = 0.0f64;
            let mut z2 = 0.0f64;
            for i in 0..n {
                let idx = i * c + ch;
                let xi = out[idx];
                let yi = b0 * xi + z1;
                z1 = b1 * xi - a1 * yi + z2;
                z2 = b2 * xi - a2 * yi;
                out[idx] = yi;
            }
        }
    }
}

/// One first-order all-pass section `y[n] = -a*x[n] + x[n-1] + a*y[n-1]`, in place.
pub fn allpass_1_inplace(x: &mut [f64], a: f64) {
    let mut prev_in = 0.0f64;
    let mut prev_out = 0.0f64;
    for xi in x.iter_mut() {
        let v = *xi;
        let y = -a * v + prev_in + a * prev_out;
        prev_in = v;
        prev_out = y;
        *xi = y;
    }
}

/// A cascade of first-order all-passes, applied in order, in place.
pub fn allpass_cascade_inplace(x: &mut [f64], coeffs: &[f64]) {
    for &a in coeffs {
        allpass_1_inplace(x, a);
    }
}

fn as_2d<'py>(arr: PyReadonlyArray2<'py, f64>, what: &str) -> PyResult<(Vec<f64>, usize, usize)> {
    let shape = arr.shape();
    let (n, c) = (shape[0], shape[1]);
    let view = arr.as_array();
    let data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err(format!("{what}: array is not C-contiguous")))?
        .to_vec();
    Ok((data, n, c))
}

#[pyfunction]
pub fn lr4_sos<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    sos: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (data, n, c) = as_2d(x, "lr4_sos")?;
    let (coefs, sections) = sos_table(sos, "lr4_sos")?;
    let mut out = vec![0.0f64; n * c];
    py.allow_threads(|| sosfilt_axis0(&data, n, c, &coefs, sections, &mut out));
    cols_to_array(py, &out, n, c)
}

#[pyfunction]
pub fn allpass_1<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    a: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let view = x.as_array();
    let mut data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("allpass_1: array is not contiguous"))?
        .to_vec();
    py.allow_threads(|| allpass_1_inplace(&mut data, a));
    Ok(PyArray1::from_vec_bound(py, data))
}

#[pyfunction]
pub fn allpass_cascade<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    coeffs: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let view = x.as_array();
    let mut data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("allpass_cascade: array is not contiguous"))?
        .to_vec();
    let cs = coeffs.as_array();
    let coefs = cs
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("allpass_cascade: coeffs are not contiguous"))?
        .to_vec();
    py.allow_threads(|| allpass_cascade_inplace(&mut data, &coefs));
    Ok(PyArray1::from_vec_bound(py, data))
}

#[pyfunction]
pub fn bass_head_split<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    sos_lo: PyReadonlyArray2<'py, f64>,
    sos_hi: PyReadonlyArray2<'py, f64>,
) -> PyResult<(Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<f64>>)> {
    let (data, n, c) = as_2d(x, "bass_head_split")?;
    let (lo_coefs, lo_sections) = sos_table(sos_lo, "bass_head_split")?;
    let (hi_coefs, hi_sections) = sos_table(sos_hi, "bass_head_split")?;
    let mut lo = vec![0.0f64; n * c];
    let mut hi = vec![0.0f64; n * c];
    py.allow_threads(|| {
        sosfilt_axis0(&data, n, c, &lo_coefs, lo_sections, &mut lo);
        sosfilt_axis0(&data, n, c, &hi_coefs, hi_sections, &mut hi);
    });
    Ok((cols_to_array(py, &lo, n, c)?, cols_to_array(py, &hi, n, c)?))
}

/// `(S, 6)` SOS table as a flat `Vec<f64>` plus its section count.
fn sos_table(tab: PyReadonlyArray2<'_, f64>, what: &str) -> PyResult<(Vec<f64>, usize)> {
    let s = tab.as_array();
    let shape = s.shape();
    if shape[1] != 6 {
        return Err(PyValueError::new_err(format!(
            "{what}: sos must be (S, 6), got ({}, {})",
            shape[0], shape[1]
        )));
    }
    let coefs = s
        .as_slice()
        .ok_or_else(|| PyValueError::new_err(format!("{what}: sos is not C-contiguous")))?
        .to_vec();
    Ok((coefs, shape[0]))
}

/// A C-contiguous `(N, C)` f64 buffer as a NumPy 2-D array with its exact shape.
///
/// Built with an explicit shape (not from rows) so `(0, C)` keeps its column count.
fn cols_to_array<'py>(py: Python<'py>, buf: &[f64], n: usize, c: usize) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let arr = PyArray2::<f64>::zeros_bound(py, [n, c], false);
    if n > 0 && c > 0 {
        let mut view = arr.try_readwrite()?;
        let dst = view
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("internal: output not contiguous"))?;
        dst[..n * c].copy_from_slice(&buf[..n * c]);
    }
    Ok(arr)
}

/// `placement.micro_itd`: `ch + (fractional_delay(lp, tau) - lp)` where `lp[n] = (1 - a)*ch[n] + a*lp[n-1]`,
/// and `fractional_delay` uses zero-padded 4-point Lagrange at `k - tau`.
pub fn micro_itd_f64_into(ch: &[f64], a: f64, tau: f64, out: &mut [f64]) {
    let n = ch.len();
    if n == 0 || tau <= 0.0 {
        out[..n].copy_from_slice(ch);
        return;
    }
    let k = tau.floor() as isize;
    let f = tau - (k as f64);
    let w = [
        -f * (f - 1.0) * (f - 2.0) / 6.0,
        (f + 1.0) * (f - 1.0) * (f - 2.0) / 2.0,
        -(f + 1.0) * f * (f - 2.0) / 2.0,
        (f + 1.0) * f * (f - 1.0) / 6.0,
    ];
    let mut lp = vec![0.0f64; n];
    let b0 = 1.0 - a;
    let mut prev = 0.0f64;
    for i in 0..n {
        let y = b0 * ch[i] + a * prev;
        lp[i] = y;
        prev = y;
    }
    for i in 0..n {
        let mut del = 0.0f64;
        for (idx, &wt) in w.iter().enumerate() {
            let tap = k - 1 + (idx as isize);
            let src = (i as isize) - tap;
            if src >= 0 && (src as usize) < n {
                del += wt * lp[src as usize];
            }
        }
        out[i] = ch[i] + del - lp[i];
    }
}

#[pyfunction]
pub fn micro_itd_f64<'py>(
    py: Python<'py>,
    ch: PyReadonlyArray1<'py, f64>,
    a: f64,
    tau: f64,
) -> PyResult<Bound<'py, numpy::PyArray1<f64>>> {
    let cv = ch.as_array();
    let cs = cv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("micro_itd_f64: channel is not contiguous"))?;
    let arr = numpy::PyArray1::<f64>::zeros_bound(py, [cs.len()], false);
    if !cs.is_empty() {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("micro_itd_f64: output not contiguous"))?;
        micro_itd_f64_into(cs, a, tau, out);
    }
    Ok(arr)
}

/// Blockwise time-varying 1st-order allpass cascade (`fx_engine/genericfx.py:phaser`).
///
/// Exact Direct Form II Transposed parity with `scipy.signal.lfilter([-g, 1.0], [1.0, g], seg, zi=zi[k])`.
pub fn phaser_allpass_f64_into(
    sub: &[f64],
    n: usize,
    c: usize,
    g_blocks: &[f64],
    block: usize,
    stages: usize,
    out: &mut [f64],
) {
    out[..n * c].copy_from_slice(&sub[..n * c]);
    if n == 0 || c == 0 || stages == 0 || block == 0 {
        return;
    }
    let mut zi = vec![0.0f64; stages * c];
    for (b_idx, &g) in g_blocks.iter().enumerate() {
        let s = b_idx * block;
        if s >= n {
            break;
        }
        let e = (s + block).min(n);
        for k in 0..stages {
            let z_off = k * c;
            for ch in 0..c {
                let mut z = zi[z_off + ch];
                for i in s..e {
                    let idx = i * c + ch;
                    let x = out[idx];
                    let y = -g * x + z;
                    z = x - g * y;
                    out[idx] = y;
                }
                zi[z_off + ch] = z;
            }
        }
    }
}

#[pyfunction]
pub fn phaser_allpass_f64<'py>(
    py: Python<'py>,
    sub: PyReadonlyArray2<'py, f64>,
    g_blocks: PyReadonlyArray1<'py, f64>,
    block: usize,
    stages: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let shape = sub.shape();
    let (n, c) = (shape[0], shape[1]);
    let sv = sub.as_array();
    let ss = sv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("phaser_allpass_f64: sub is not contiguous"))?;
    let gv = g_blocks.as_array();
    let gs = gv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("phaser_allpass_f64: g_blocks is not contiguous"))?;
    let arr = PyArray2::<f64>::zeros_bound(py, [n, c], false);
    if n > 0 && c > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("phaser_allpass_f64: output not contiguous"))?;
        phaser_allpass_f64_into(ss, n, c, gs, block, stages, out);
    }
    Ok(arr)
}

/// Blockwise time-varying biquad filter (`fx_engine/modfx.py:filter_sweep`).
///
/// Exact Direct Form II Transposed parity with `scipy.signal.lfilter(b[b_idx], a[b_idx], seg, axis=0, zi=zi)`.
#[pyfunction]
pub fn biquad_sweep_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    b_blocks: PyReadonlyArray2<'py, f64>,
    a_blocks: PyReadonlyArray2<'py, f64>,
    block: usize,
    zi_init: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let shape = x.shape();
    let (n, c) = (shape[0], shape[1]);
    let xs = x.as_slice()?;
    let bs = b_blocks.as_slice()?;
    let as_ = a_blocks.as_slice()?;
    let zis = zi_init.as_slice()?;
    if b_blocks.shape()[1] != 3 || a_blocks.shape()[1] != 3 {
        return Err(PyValueError::new_err("biquad_sweep_f64: b/a must be (B, 3)"));
    }
    if zi_init.shape()[0] != 2 || zi_init.shape()[1] != c {
        return Err(PyValueError::new_err("biquad_sweep_f64: zi must be (2, C)"));
    }
    let arr = PyArray2::<f64>::zeros_bound(py, [n, c], false);
    if n == 0 || c == 0 || block == 0 {
        return Ok(arr);
    }
    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    let mut zi = zis.to_vec();
    let n_blocks = b_blocks.shape()[0];
    for b_idx in 0..n_blocks {
        let s = b_idx * block;
        if s >= n {
            break;
        }
        let e = (s + block).min(n);
        let b = &bs[b_idx * 3..(b_idx + 1) * 3];
        let a = &as_[b_idx * 3..(b_idx + 1) * 3];
        let inv_a0 = 1.0 / a[0];
        let (b0, b1, b2) = (b[0] * inv_a0, b[1] * inv_a0, b[2] * inv_a0);
        let (a1, a2) = (a[1] * inv_a0, a[2] * inv_a0);
        for ch in 0..c {
            let mut z0 = zi[ch];
            let mut z1 = zi[c + ch];
            for i in s..e {
                let idx = i * c + ch;
                let xv = xs[idx];
                let yv = b0 * xv + z0;
                z0 = b1 * xv - a1 * yv + z1;
                z1 = b2 * xv - a2 * yv;
                out[idx] = yv;
            }
            zi[ch] = z0;
            zi[c + ch] = z1;
        }
    }
    Ok(arr)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Butterworth 2nd-order lowpass at 1 kHz / 48 kHz: `butter(2, 1000.0, 'low', fs=48000.0, output='sos')`.
    fn lpf_sos() -> Vec<f64> {
        vec![
            0.003916129112573481, 0.007832258225146962, 0.003916129112573481,
            1.0, -1.8153410827902236, 0.8310055897061751,
        ]
    }

    fn reference_sosfilt(x: &[f64], sos: &[f64]) -> Vec<f64> {
        let mut out = x.to_vec();
        let sections = sos.len() / 6;
        for s in 0..sections {
            let (b0, b1, b2) = (sos[s * 6], sos[s * 6 + 1], sos[s * 6 + 2]);
            let (a0, a1, a2) = (sos[s * 6 + 3], sos[s * 6 + 4], sos[s * 6 + 5]);
            let (b0, b1, b2, a1, a2) = (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0);
            let (mut z1, mut z2) = (0.0f64, 0.0f64);
            for v in out.iter_mut() {
                let xi = *v;
                let yi = b0 * xi + z1;
                z1 = b1 * xi - a1 * yi + z2;
                z2 = b2 * xi - a2 * yi;
                *v = yi;
            }
        }
        out
    }

    #[test]
    fn sos_matches_direct_form_ii_transposed() {
        let n = 4096;
        let x: Vec<f64> = (0..n).map(|i| ((i as f64) * 0.01).sin()).collect();
        let sos = lpf_sos();
        let mut out = vec![0.0f64; n];
        sosfilt_axis0(&x, n, 1, &sos, 1, &mut out);
        let want = reference_sosfilt(&x, &sos);
        for i in 0..n {
            assert!((out[i] - want[i]).abs() < 1e-15, "sample {i}");
        }
    }

    #[test]
    fn sos_two_channels_independent() {
        let n = 512;
        let mut x = vec![0.0f64; n * 2];
        for i in 0..n {
            x[i * 2] = 1.0;
        }
        let sos = lpf_sos();
        let mut out = vec![0.0f64; n * 2];
        sosfilt_axis0(&x, n, 2, &sos, 1, &mut out);
        assert!(out[1] == 0.0, "silent channel must stay silent");
        assert!(out[n * 2 - 2] > 0.9, "step response settles at 1");
    }

    #[test]
    fn allpass_is_flat_and_delayed() {
        // A first-order all-pass has unit magnitude: an impulse train's energy is preserved.
        let n = 1024;
        let mut x = vec![0.0f64; n];
        x[0] = 1.0;
        let a = 0.5;
        allpass_1_inplace(&mut x, a);
        let energy: f64 = x.iter().map(|v| v * v).sum();
        assert!((energy - 1.0).abs() < 1e-12, "energy {energy}");
        assert!((x[0] + a).abs() < 1e-15);
    }

    #[test]
    fn allpass_zero_is_identity() {
        let mut x: Vec<f64> = (0..64).map(|i| (i as f64).cos()).collect();
        let orig = x.clone();
        allpass_1_inplace(&mut x, 0.0);
        // a=0: y[n] = x[n-1] -> a one-sample delay
        assert_eq!(x[0], 0.0);
        for i in 1..64 {
            assert!((x[i] - orig[i - 1]).abs() < 1e-15);
        }
    }

    #[test]
    fn cascade_applies_each_section_in_order() {
        let n = 256;
        let x: Vec<f64> = (0..n).map(|i| ((i as f64) * 0.05).sin()).collect();
        let mut a = x.clone();
        allpass_cascade_inplace(&mut a, &[0.3, 0.6]);
        let mut b = x.clone();
        allpass_1_inplace(&mut b, 0.3);
        allpass_1_inplace(&mut b, 0.6);
        assert_eq!(a, b);
    }

    #[test]
    fn empty_signal_is_noop() {
        let mut x: Vec<f64> = vec![];
        allpass_1_inplace(&mut x, 0.5);
        allpass_cascade_inplace(&mut x, &[0.2]);
        assert!(x.is_empty());
        let mut out: Vec<f64> = vec![];
        sosfilt_axis0(&[], 0, 1, &lpf_sos(), 1, &mut out);
        assert!(out.is_empty());
    }

    #[test]
    fn micro_itd_zero_delay_is_identity() {
        let ch = [0.1f64, -0.4, 0.7, 0.2, -0.3];
        let mut out = vec![0.0f64; ch.len()];
        micro_itd_f64_into(&ch, 0.8, 0.0, &mut out);
        assert_eq!(out, ch);
    }
}

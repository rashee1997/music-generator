//! In-house Rust mixing DSP kernels (`mix_engine/chains.py`, `mix_engine/dsp_utils.py`):
//! RBJ Audio EQ Cookbook biquads (f64 DF2T), feed-forward Compressor, NoiseGate,
//! and fused `reverb_bus` (`realfft` convolution + HP/LP + optional gate).
//!
//! Zero external DSP crate dependencies; `float64` biquad & envelope precision.

use core::f64::consts::PI;
use num_complex::Complex32;
use numpy::{PyArray2, PyArrayMethods, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use realfft::RealFftPlanner;

#[derive(Clone, Copy)]
struct Biquad {
    b0: f64,
    b1: f64,
    b2: f64,
    a1: f64,
    a2: f64,
}

impl Biquad {
    /// RBJ Audio EQ Cookbook coefficients in `f64`.
    /// `kind`: 0=peak, 1=highpass, 2=lowpass, 3=lowshelf, 4=highshelf.
    fn rbj(kind: u8, f0: f64, gain_db: f64, q: f64, sr: f64) -> Self {
        let fc = f0.clamp(5.0, sr * 0.495);
        let q_safe = q.max(0.05);
        let w0 = 2.0 * PI * fc / sr;
        let cos_w = w0.cos();
        let sin_w = w0.sin();
        let alpha = sin_w / (2.0 * q_safe);
        let a_lin = 10.0_f64.powf(gain_db / 40.0);

        let (b0, b1, b2, a0, a1, a2) = match kind {
            0 => {
                // Peaking EQ
                (
                    1.0 + alpha * a_lin,
                    -2.0 * cos_w,
                    1.0 - alpha * a_lin,
                    1.0 + alpha / a_lin,
                    -2.0 * cos_w,
                    1.0 - alpha / a_lin,
                )
            }
            1 => {
                // Highpass
                (
                    (1.0 + cos_w) * 0.5,
                    -(1.0 + cos_w),
                    (1.0 + cos_w) * 0.5,
                    1.0 + alpha,
                    -2.0 * cos_w,
                    1.0 - alpha,
                )
            }
            2 => {
                // Lowpass
                (
                    (1.0 - cos_w) * 0.5,
                    1.0 - cos_w,
                    (1.0 - cos_w) * 0.5,
                    1.0 + alpha,
                    -2.0 * cos_w,
                    1.0 - alpha,
                )
            }
            3 => {
                // LowShelf
                let sq = 2.0 * a_lin.sqrt() * alpha;
                (
                    a_lin * ((a_lin + 1.0) - (a_lin - 1.0) * cos_w + sq),
                    2.0 * a_lin * ((a_lin - 1.0) - (a_lin + 1.0) * cos_w),
                    a_lin * ((a_lin + 1.0) - (a_lin - 1.0) * cos_w - sq),
                    (a_lin + 1.0) + (a_lin - 1.0) * cos_w + sq,
                    -2.0 * ((a_lin - 1.0) + (a_lin + 1.0) * cos_w),
                    (a_lin + 1.0) + (a_lin - 1.0) * cos_w - sq,
                )
            }
            _ => {
                // HighShelf
                let sq = 2.0 * a_lin.sqrt() * alpha;
                (
                    a_lin * ((a_lin + 1.0) + (a_lin - 1.0) * cos_w + sq),
                    -2.0 * a_lin * ((a_lin - 1.0) + (a_lin + 1.0) * cos_w),
                    a_lin * ((a_lin + 1.0) + (a_lin - 1.0) * cos_w - sq),
                    (a_lin + 1.0) - (a_lin - 1.0) * cos_w + sq,
                    2.0 * ((a_lin - 1.0) - (a_lin + 1.0) * cos_w),
                    (a_lin + 1.0) - (a_lin - 1.0) * cos_w - sq,
                )
            }
        };
        let inv_a0 = 1.0 / a0;
        Self {
            b0: b0 * inv_a0,
            b1: b1 * inv_a0,
            b2: b2 * inv_a0,
            a1: a1 * inv_a0,
            a2: a2 * inv_a0,
        }
    }

    #[inline]
    fn process_channel(&self, buf: &mut [f64], n: usize, c: usize, ch: usize) {
        let mut z0 = 0.0f64;
        let mut z1 = 0.0f64;
        for i in 0..n {
            let idx = i * c + ch;
            let x = buf[idx];
            let y = self.b0 * x + z0;
            z0 = self.b1 * x - self.a1 * y + z1;
            z1 = self.b2 * x - self.a2 * y;
            buf[idx] = y;
        }
    }
}

pub fn apply_compressor_inplace(
    buf: &mut [f64],
    n: usize,
    c: usize,
    threshold_db: f64,
    ratio: f64,
    attack_ms: f64,
    release_ms: f64,
    sr: f64,
) {
    if n == 0 || c == 0 || ratio <= 1.0 {
        return;
    }
    let atk_a = (-1.0 / ((attack_ms.max(0.05) * 1e-3) * sr)).exp();
    let rel_a = (-1.0 / ((release_ms.max(1.0) * 1e-3) * sr)).exp();
    let slope = 1.0 - 1.0 / ratio;
    let mut env = 0.0f64;

    for i in 0..n {
        let row = &mut buf[i * c..(i + 1) * c];
        let mut pk = 0.0f64;
        for &v in row.iter() {
            let av = v.abs();
            if av > pk {
                pk = av;
            }
        }
        let coeff = if pk > env { atk_a } else { rel_a };
        env = coeff * env + (1.0 - coeff) * pk;
        if env > 1e-12 {
            let env_db = 20.0 * env.log10();
            if env_db > threshold_db {
                let gr_db = -slope * (env_db - threshold_db);
                let g = 10.0_f64.powf(gr_db / 20.0);
                for v in row.iter_mut() {
                    *v *= g;
                }
            }
        }
    }
}

pub fn apply_noise_gate_inplace(
    buf: &mut [f64],
    n: usize,
    c: usize,
    threshold_db: f64,
    release_ms: f64,
    sr: f64,
) {
    if n == 0 || c == 0 {
        return;
    }
    let thr = 10.0_f64.powf(threshold_db / 20.0);
    let atk_a = (-1.0 / (0.002 * sr)).exp();
    let rel_a = (-1.0 / ((release_ms.max(1.0) * 1e-3) * sr)).exp();
    let mut env = 0.0f64;
    let mut gate = 0.0f64;

    for i in 0..n {
        let row = &mut buf[i * c..(i + 1) * c];
        let mut pk = 0.0f64;
        for &v in row.iter() {
            let av = v.abs();
            if av > pk {
                pk = av;
            }
        }
        let ec = if pk > env { atk_a } else { rel_a };
        env = ec * env + (1.0 - ec) * pk;
        let target = if env >= thr { 1.0 } else { 0.0 };
        let gc = if target > gate { atk_a } else { rel_a };
        gate = gc * gate + (1.0 - gc) * target;
        for v in row.iter_mut() {
            *v *= gate;
        }
    }
}

fn apply_biquads_parallel(buf: &mut [f64], n: usize, c: usize, filters: &[Biquad]) {
    if filters.is_empty() || n == 0 || c == 0 {
        return;
    }
    if c >= 2 && n >= 2048 {
        let cols: Vec<Vec<f64>> = (0..c)
            .into_par_iter()
            .map(|ch| {
                let mut col: Vec<f64> = (0..n).map(|i| buf[i * c + ch]).collect();
                for f in filters {
                    let mut z1 = 0.0f64;
                    let mut z2 = 0.0f64;
                    for xi in col.iter_mut() {
                        let x = *xi;
                        let y = f.b0 * x + z1;
                        z1 = f.b1 * x - f.a1 * y + z2;
                        z2 = f.b2 * x - f.a2 * y;
                        *xi = y;
                    }
                }
                col
            })
            .collect();
        for (ch, col) in cols.iter().enumerate() {
            for i in 0..n {
                buf[i * c + ch] = col[i];
            }
        }
    } else {
        for f in filters {
            for ch in 0..c {
                f.process_channel(buf, n, c, ch);
            }
        }
    }
}

/// Apply RBJ EQ bands `(kind, f0, gain_db, q)` in `f64` DF2T, returning `(N, C) f32`.
#[pyfunction]
pub fn rbj_biquad_chain_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    bands: Vec<(u8, f64, f64, f64)>,
    sr: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let shape = x.shape();
    let (n, c) = (shape[0], shape[1]);
    let xs = x.as_slice()?;
    let arr = PyArray2::<f32>::zeros_bound(py, [n, c], false);
    if n == 0 || c == 0 {
        return Ok(arr);
    }
    let filters: Vec<Biquad> = bands
        .into_iter()
        .map(|(k, f, g, q)| Biquad::rbj(k, f, g, q, sr))
        .collect();
    let mut buf: Vec<f64> = xs.iter().map(|&v| v as f64).collect();
    py.allow_threads(|| {
        apply_biquads_parallel(&mut buf, n, c, &filters);
    });
    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for i in 0..n * c {
        out[i] = buf[i] as f32;
    }
    Ok(arr)
}

/// Fused `stem_chain_f32`: RBJ EQ bands + optional feed-forward Compressor, in one GIL-free pass.
#[pyfunction]
#[pyo3(signature = (x, bands, sr, comp=None))]
pub fn stem_chain_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    bands: Vec<(u8, f64, f64, f64)>,
    sr: f64,
    comp: Option<(f64, f64, f64, f64)>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let shape = x.shape();
    let (n, c) = (shape[0], shape[1]);
    let xs = x.as_slice()?;
    let arr = PyArray2::<f32>::zeros_bound(py, [n, c], false);
    if n == 0 || c == 0 {
        return Ok(arr);
    }
    let filters: Vec<Biquad> = bands
        .into_iter()
        .map(|(k, f, g, q)| Biquad::rbj(k, f, g, q, sr))
        .collect();
    let mut buf: Vec<f64> = xs.iter().map(|&v| v as f64).collect();
    py.allow_threads(|| {
        apply_biquads_parallel(&mut buf, n, c, &filters);
        if let Some((thr, ratio, atk, rel)) = comp {
            apply_compressor_inplace(&mut buf, n, c, thr, ratio, atk, rel, sr);
        }
    });
    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for i in 0..n * c {
        out[i] = buf[i] as f32;
    }
    Ok(arr)
}

/// Fused `reverb_bus_f32`: parallel `realfft` convolution + HP/LP biquads + optional NoiseGate.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn reverb_bus_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    ir: PyReadonlyArray2<'py, f32>,
    sr: f64,
    hp_hz: f64,
    lp_hz: f64,
    gated: bool,
    gate_thr_db: f64,
    gate_rel_ms: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let x_shape = x.shape();
    let ir_shape = ir.shape();
    let (n, c_x) = (x_shape[0], x_shape[1]);
    let (m, c_ir) = (ir_shape[0], ir_shape[1]);
    if c_x == 0 || c_ir == 0 {
        return Err(PyValueError::new_err("reverb_bus_f32: channel count must be > 0"));
    }
    let out_len = n + m;
    let arr = PyArray2::<f32>::zeros_bound(py, [out_len, c_x], false);
    if n == 0 || m == 0 {
        return Ok(arr);
    }
    let xs = x.as_slice()?;
    let irs = ir.as_slice()?;

    let size = (n + m - 1).next_power_of_two();
    let bins = size / 2 + 1;
    let mut planner = RealFftPlanner::<f32>::new();
    let fwd = planner.plan_fft_forward(size);
    let inv = planner.plan_fft_inverse(size);
    let scale = 1.0f32 / (size as f32);
    let even = size % 2 == 0;

    let conv_cols: Vec<Vec<f32>> = py.allow_threads(|| {
        (0..c_x)
            .into_par_iter()
            .map(|ch| {
                let irc = ch.min(c_ir - 1);
                let mut bx = vec![0.0f32; size];
                let mut bi = vec![0.0f32; size];
                for i in 0..n {
                    bx[i] = xs[i * c_x + ch];
                }
                for i in 0..m {
                    bi[i] = irs[i * c_ir + irc];
                }
                let mut sx = vec![Complex32::new(0.0, 0.0); bins];
                let mut si = vec![Complex32::new(0.0, 0.0); bins];
                let mut fs = fwd.make_scratch_vec();
                let _ = fwd.process_with_scratch(&mut bx, &mut sx, &mut fs);
                let _ = fwd.process_with_scratch(&mut bi, &mut si, &mut fs);
                for b in 0..bins {
                    sx[b] *= si[b];
                }
                sx[0].im = 0.0;
                if even {
                    sx[bins - 1].im = 0.0;
                }
                let mut time = vec![0.0f32; size];
                let mut isc = inv.make_scratch_vec();
                let _ = inv.process_with_scratch(&mut sx, &mut time, &mut isc);
                let mut col = vec![0.0f32; out_len];
                for i in 0..(n + m - 1) {
                    col[i] = time[i] * scale;
                }
                col
            })
            .collect()
    });

    let mut buf = vec![0.0f64; out_len * c_x];
    for ch in 0..c_x {
        let col = &conv_cols[ch];
        for i in 0..out_len {
            buf[i * c_x + ch] = col[i] as f64;
        }
    }

    let hp = Biquad::rbj(1, hp_hz, 0.0, core::f64::consts::FRAC_1_SQRT_2, sr);
    let lp = Biquad::rbj(2, lp_hz, 0.0, core::f64::consts::FRAC_1_SQRT_2, sr);
    py.allow_threads(|| {
        for ch in 0..c_x {
            hp.process_channel(&mut buf, out_len, c_x, ch);
            lp.process_channel(&mut buf, out_len, c_x, ch);
        }
        if gated {
            apply_noise_gate_inplace(&mut buf, out_len, c_x, gate_thr_db, gate_rel_ms, sr);
        }
    });

    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for i in 0..out_len * c_x {
        out[i] = buf[i] as f32;
    }
    Ok(arr)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rbj_highpass_attenuates_dc() {
        let hp = Biquad::rbj(1, 500.0, 0.0, core::f64::consts::FRAC_1_SQRT_2, 44100.0);
        let mut buf = vec![1.0f64; 4096];
        hp.process_channel(&mut buf, 4096, 1, 0);
        assert!(buf[4095].abs() < 1e-5, "DC not attenuated: {}", buf[4095]);
    }

    #[test]
    fn compressor_reduces_loud_signal() {
        let mut buf = vec![0.9f64; 4410];
        apply_compressor_inplace(&mut buf, 4410, 1, -20.0, 4.0, 5.0, 50.0, 44100.0);
        assert!(buf[4409] < 0.35, "expected gain reduction, got {}", buf[4409]);
    }
}

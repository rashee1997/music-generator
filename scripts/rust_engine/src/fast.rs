//! Kernels added by the Dec 2026 performance pass (see `docs/rust_performance_2026-12.md`).
//!
//! - `encode_moving_many_block`: several moving signals into the field in one pass (one decode per group
//!   of image sources instead of one per image).
//! - `late_tails_chunk`: the late field's per-direction tails, *without* encoding them, so a fixed-direction
//!   decoder can take them straight to the ears.
//! - `fir_centered_f32`: a long linear-phase FIR read out centred (the air filter), overlap-save in parallel
//!   blocks instead of one whole-signal float64 FFT.
//! - `bs1770_windows`: ITU-R BS.1770-4 integrated loudness of many windows at once, the same algorithm and
//!   block arithmetic as pyloudnorm 0.2 (the meter the engine uses), so the numbers agree to ~1e-9 LU.
//!
//! Nothing here decides anything: filters, gains, windows and thresholds come from Python.

use num_complex::Complex32;
use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use realfft::RealFftPlanner;

/// `out[t, :] = sum_j s_j[t] * lerp(g_j)[t]`: the moving-gain encode of `hoa.encode` for T signals at once.
///
/// `gains` is `(T, m, K)` on the control grid (`hop` samples apart); row `t` of this block is absolute
/// sample `start + t`. The per-signal term is the exact expression of `encode_moving_block`
/// (`s * (g0 * (1 - fr) + g1 * fr)`), summed over signals in ascending order.
pub fn encode_moving_many_into(
    sig: &[f32],
    gains: &[f32],
    out: &mut [f32],
    t_count: usize,
    m: usize,
    k: usize,
    start: usize,
    hop: usize,
) {
    let max_i = m - 2;
    let inv_hop = 1.0f64 / (hop as f64);
    let row_fn = |(t, row): (usize, &mut [f32])| {
        let at = ((start + t) as f64) * inv_hop;
        let idx = (at.floor() as usize).min(max_i);
        let fr = (at - (idx as f64)).clamp(0.0, 1.0) as f32;
        let one_m = 1.0f32 - fr;
        row.fill(0.0);
        let src = &sig[t * t_count..(t + 1) * t_count];
        for (j, &st) in src.iter().enumerate() {
            if st == 0.0 {
                continue;
            }
            let base = j * m * k;
            let g0 = &gains[base + idx * k..base + (idx + 1) * k];
            let g1 = &gains[base + (idx + 1) * k..base + (idx + 2) * k];
            for h in 0..k {
                row[h] += st * (g0[h] * one_m + g1[h] * fr);
            }
        }
    };
    out.par_chunks_mut(k).enumerate().with_min_len(256).for_each(row_fn);
}

#[pyfunction]
pub fn encode_moving_many_block<'py>(
    py: Python<'py>,
    signals: PyReadonlyArray2<'py, f32>,
    gains: PyReadonlyArray3<'py, f32>,
    start: usize,
    hop: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let s_shape = signals.shape().to_vec();
    let g_shape = gains.shape().to_vec();
    let (n, t_count) = (s_shape[0], s_shape[1]);
    let (gt, m, k) = (g_shape[0], g_shape[1], g_shape[2]);
    if gt != t_count {
        return Err(PyValueError::new_err(format!(
            "encode_moving_many_block: {t_count} signals but {gt} gain tracks"
        )));
    }
    if m < 2 || hop == 0 {
        return Err(PyValueError::new_err("encode_moving_many_block: need >= 2 control points and hop > 0"));
    }
    let sig = signals
        .as_slice()
        .map_err(|_| PyValueError::new_err("encode_moving_many_block: signals are not contiguous"))?;
    let g = gains
        .as_slice()
        .map_err(|_| PyValueError::new_err("encode_moving_many_block: gains are not contiguous"))?;
    let arr = PyArray2::<f32>::zeros_bound(py, [n, k], false);
    if n > 0 && k > 0 && t_count > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("encode_moving_many_block: output not contiguous"))?;
        py.allow_threads(|| encode_moving_many_into(sig, g, out, t_count, m, k, start, hop));
    }
    Ok(arr)
}

/// The late field's tails, one column per direction: `tails[:, j] = (send * irs[j])[:n] * level / ||irs[j]||`.
///
/// The same arithmetic as `stream::late_encode_chunk` before its encode step (the fallback path in `hoa._late`
/// builds exactly these columns and hands them to `encode_many`).
#[pyfunction]
pub fn late_tails_chunk<'py>(
    py: Python<'py>,
    send: PyReadonlyArray1<'py, f32>,
    irs: PyReadonlyArray2<'py, f32>,
    level: f32,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let ss = send.as_slice()?;
    let ir_shape = irs.shape().to_vec();
    let (n, t_cnt, ir_len) = (ss.len(), ir_shape[0], ir_shape[1]);
    let arr = PyArray2::<f32>::zeros_bound(py, [n, t_cnt], false);
    if n == 0 || t_cnt == 0 || ir_len == 0 {
        return Ok(arr);
    }
    let ir_s = irs.as_slice()?;
    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    py.allow_threads(|| {
        let size = (n + ir_len - 1).next_power_of_two();
        let bins = size / 2 + 1;
        let mut planner = RealFftPlanner::<f32>::new();
        let fwd = planner.plan_fft_forward(size);
        let inv = planner.plan_fft_inverse(size);
        let scale = 1.0f32 / (size as f32);
        let even = size % 2 == 0;
        let mut send_buf = vec![0.0f32; size];
        send_buf[..n].copy_from_slice(ss);
        let mut send_spec = vec![Complex32::new(0.0, 0.0); bins];
        let mut fscratch = fwd.make_scratch_vec();
        let _ = fwd.process_with_scratch(&mut send_buf, &mut send_spec, &mut fscratch);
        drop(send_buf);
        let tails: Vec<Vec<f32>> = (0..t_cnt)
            .into_par_iter()
            .map(|j| {
                let ir_row = &ir_s[j * ir_len..(j + 1) * ir_len];
                let norm_sq: f64 = ir_row.iter().map(|&v| (v as f64) * (v as f64)).sum();
                let gain_s = if norm_sq > 0.0 { level / (norm_sq.sqrt() as f32) } else { 0.0 };
                let mut ir_buf = vec![0.0f32; size];
                ir_buf[..ir_len].copy_from_slice(ir_row);
                let mut ir_spec = vec![Complex32::new(0.0, 0.0); bins];
                let mut fs = fwd.make_scratch_vec();
                let _ = fwd.process_with_scratch(&mut ir_buf, &mut ir_spec, &mut fs);
                for b in 0..bins {
                    ir_spec[b] *= send_spec[b];
                }
                ir_spec[0].im = 0.0;
                if even {
                    ir_spec[bins - 1].im = 0.0;
                }
                let mut isc = inv.make_scratch_vec();
                let _ = inv.process_with_scratch(&mut ir_spec, &mut ir_buf, &mut isc);
                let mul = scale * gain_s;
                ir_buf.truncate(n);
                for v in ir_buf.iter_mut() {
                    *v *= mul;
                }
                ir_buf
            })
            .collect();
        for (j, tail) in tails.iter().enumerate() {
            for i in 0..n {
                out[i * t_cnt + j] = tail[i];
            }
        }
    });
    Ok(arr)
}

/// `y[t, c] = sum_tau h[tau] x[t + centre - tau, c]` for `t` in `0..n`: a full convolution read out from
/// `centre` (a linear-phase FIR with its delay taken out), as `airabs.apply_fir` does with SciPy.
///
/// Overlap-save with a power-of-two transform (>= 4x the filter), blocks independent and run in parallel,
/// float32 arithmetic (the result is float32 either way; SciPy's float64 path agrees to ~1e-7 relative).
pub fn fir_centered_into(x: &[f32], n: usize, c: usize, h: &[f32], centre: usize, out: &mut [f32]) {
    let m = h.len();
    let size = (4 * m).next_power_of_two().max(4096);
    let step = size - (m - 1);
    let bins = size / 2 + 1;
    let mut planner = RealFftPlanner::<f32>::new();
    let fwd = planner.plan_fft_forward(size);
    let inv = planner.plan_fft_inverse(size);
    let mut hb = vec![0.0f32; size];
    hb[..m].copy_from_slice(h);
    let mut hs = vec![Complex32::new(0.0, 0.0); bins];
    let _ = fwd.process_with_scratch(&mut hb, &mut hs, &mut fwd.make_scratch_vec());
    let scale = 1.0f32 / size as f32;
    let blocks = (n + step - 1) / step;
    // (channel, block) jobs; each writes its own disjoint rows of one channel
    let jobs: Vec<(usize, usize)> = (0..c).flat_map(|ch| (0..blocks).map(move |b| (ch, b))).collect();
    let results: Vec<(usize, usize, Vec<f32>)> = jobs
        .into_par_iter()
        .map_init(
            || {
                (
                    vec![0.0f32; size],
                    vec![Complex32::new(0.0, 0.0); bins],
                    fwd.make_scratch_vec(),
                    inv.make_scratch_vec(),
                )
            },
            |(buf, spec, fs, is), (ch, b)| {
                // output rows t in [t0, t1) need full-conv indices i = t + centre, i.e. x[i - m + 1 ..= i]
                let t0 = b * step;
                let t1 = (t0 + step).min(n);
                let i0 = t0 as isize + centre as isize - (m as isize - 1);
                for (p, v) in buf.iter_mut().enumerate() {
                    let xi = i0 + p as isize;
                    *v = if xi >= 0 && (xi as usize) < n { x[xi as usize * c + ch] } else { 0.0 };
                }
                let _ = fwd.process_with_scratch(buf, spec, fs);
                for (s, hv) in spec.iter_mut().zip(hs.iter()) {
                    *s *= *hv;
                }
                spec[0].im = 0.0;
                spec[bins - 1].im = 0.0;
                let _ = inv.process_with_scratch(spec, buf, is);
                let seg: Vec<f32> = buf[m - 1..m - 1 + (t1 - t0)].iter().map(|v| v * scale).collect();
                (ch, t0, seg)
            },
        )
        .collect();
    for (ch, t0, seg) in results {
        for (i, v) in seg.into_iter().enumerate() {
            out[(t0 + i) * c + ch] = v;
        }
    }
}

#[pyfunction]
pub fn fir_centered_f32<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    h: PyReadonlyArray1<'py, f32>,
    centre: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let shape = x.shape().to_vec();
    let (n, c) = (shape[0], shape[1]);
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("fir_centered_f32: x is not contiguous"))?;
    let hs = h.as_slice().map_err(|_| PyValueError::new_err("fir_centered_f32: h is not contiguous"))?;
    if hs.is_empty() || centre >= n + hs.len() {
        return Err(PyValueError::new_err("fir_centered_f32: empty filter or centre out of range"));
    }
    let arr = PyArray2::<f32>::zeros_bound(py, [n, c], false);
    if n > 0 && c > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw.as_slice_mut()?;
        py.allow_threads(|| fir_centered_into(xs, n, c, hs, centre, out));
    }
    Ok(arr)
}

/// `lfilter(b, a, x)` (direct form II transposed, a[0] == 1), float64, from rest.
fn biquad_df2t(x: &mut [f64], b: &[f64; 3], a: &[f64; 3], gain: f64) {
    let (mut z0, mut z1) = (0.0f64, 0.0f64);
    for v in x.iter_mut() {
        let xi = *v;
        let y = b[0] * xi + z0;
        z0 = b[1] * xi - a[1] * y + z1;
        z1 = b[2] * xi - a[2] * y;
        *v = gain * y;
    }
}

/// pyloudnorm's `Meter.integrated_loudness` on one `(n, c)` float64 signal (c <= 5), from filter state zero.
pub fn bs1770_integrated(x: &[f64], n: usize, c: usize, stages: &[([f64; 3], [f64; 3], f64)], rate: f64, t_g: f64, overlap: f64) -> f64 {
    const G: [f64; 5] = [1.0, 1.0, 1.0, 1.41, 1.41];
    let step = 1.0 - overlap;
    let t = n as f64 / rate;
    let num_blocks = (((t - t_g) / (t_g * step)).round_ties_even() as i64 + 1).max(0) as usize;
    let mut z = vec![0.0f64; c * num_blocks];
    let mut col = vec![0.0f64; n];
    for ch in 0..c {
        for i in 0..n {
            col[i] = x[i * c + ch];
        }
        for (b, a, g) in stages {
            biquad_df2t(&mut col, b, a, *g);
        }
        for j in 0..num_blocks {
            let l = (t_g * (j as f64 * step) * rate) as usize;
            let u = ((t_g * (j as f64 * step + 1.0) * rate) as usize).min(n);
            let mut acc = 0.0f64;
            if l < u {
                for v in &col[l..u] {
                    acc += v * v;
                }
            }
            z[ch * num_blocks + j] = (1.0 / (t_g * rate)) * acc;
        }
    }
    let block_l: Vec<f64> = (0..num_blocks)
        .map(|j| {
            let s: f64 = (0..c).map(|i| G[i] * z[i * num_blocks + j]).sum();
            -0.691 + 10.0 * s.log10()
        })
        .collect();
    let gamma_a = -70.0;
    let mean_over = |sel: &dyn Fn(f64) -> bool| -> Option<Vec<f64>> {
        let idx: Vec<usize> = (0..num_blocks).filter(|&j| sel(block_l[j])).collect();
        if idx.is_empty() {
            return None;
        }
        Some((0..c).map(|i| idx.iter().map(|&j| z[i * num_blocks + j]).sum::<f64>() / idx.len() as f64).collect())
    };
    let Some(avg) = mean_over(&|l| l >= gamma_a) else { return f64::NEG_INFINITY };
    let gamma_r = -0.691 + 10.0 * (0..c).map(|i| G[i] * avg[i]).sum::<f64>().log10() - 10.0;
    let Some(avg2) = mean_over(&|l| l > gamma_r && l > gamma_a) else { return f64::NEG_INFINITY };
    -0.691 + 10.0 * (0..c).map(|i| G[i] * avg2[i]).sum::<f64>().log10()
}

/// Integrated loudness of each window `x[starts[i] .. starts[i] + win]` of an `(n, c)` float64 signal, every
/// window measured on its own (filters from rest), windows in parallel. `b`/`a` are `(S, 3)` K-weighting
/// stages (normalised, a[0] == 1) and `gains` their passband gains, as pyloudnorm's meter holds them.
#[pyfunction]
#[pyo3(signature = (x, starts, win, b, a, gains, rate, block_s=0.4, overlap=0.75))]
#[allow(clippy::too_many_arguments)]
pub fn bs1770_windows<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    starts: PyReadonlyArray1<'py, i64>,
    win: usize,
    b: PyReadonlyArray2<'py, f64>,
    a: PyReadonlyArray2<'py, f64>,
    gains: PyReadonlyArray1<'py, f64>,
    rate: f64,
    block_s: f64,
    overlap: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let shape = x.shape().to_vec();
    let (n, c) = (shape[0], shape[1]);
    if c == 0 || c > 5 {
        return Err(PyValueError::new_err("bs1770_windows: 1 to 5 channels"));
    }
    let xs = x.as_slice().map_err(|_| PyValueError::new_err("bs1770_windows: x is not contiguous"))?;
    let st = starts.as_slice()?;
    let (bs, as_, gs) = (b.as_slice()?, a.as_slice()?, gains.as_slice()?);
    let ns = gs.len();
    if bs.len() != 3 * ns || as_.len() != 3 * ns {
        return Err(PyValueError::new_err("bs1770_windows: b and a must be (stages, 3)"));
    }
    let mut stages = Vec::with_capacity(ns);
    for s in 0..ns {
        let a0 = as_[3 * s];
        if a0 == 0.0 {
            return Err(PyValueError::new_err("bs1770_windows: a[0] is zero"));
        }
        stages.push((
            [bs[3 * s] / a0, bs[3 * s + 1] / a0, bs[3 * s + 2] / a0],
            [1.0, as_[3 * s + 1] / a0, as_[3 * s + 2] / a0],
            gs[s],
        ));
    }
    for &s0 in st {
        if s0 < 0 || s0 as usize + win > n {
            return Err(PyValueError::new_err("bs1770_windows: window outside the signal"));
        }
    }
    if (win as f64) < block_s * rate {
        return Err(PyValueError::new_err("bs1770_windows: window shorter than one gating block"));
    }
    let res: Vec<f64> = py.allow_threads(|| {
        st.par_iter()
            .map(|&s0| {
                let s0 = s0 as usize;
                bs1770_integrated(&xs[s0 * c..(s0 + win) * c], win, c, &stages, rate, block_s, overlap)
            })
            .collect()
    });
    Ok(PyArray1::from_vec_bound(py, res))
}

/// Real spherical harmonics, ACN order, N3D (orthonormal), as `spatial_hrtf.sph.sh_matrix(..., 'real')` builds
/// them from SciPy's `sph_harm_y`: `Y_n0 = K P_n`, `Y_nm = sqrt2 K P_n^|m| cos(m azi)` (m > 0) and
/// `sqrt2 K P_n^|m| sin(|m| azi)` (m < 0), Legendre functions without the Condon-Shortley phase (the
/// `(-1)^m` of `sh_matrix` cancels SciPy's). One row per direction, rows in parallel; agrees to ~1e-14.
pub fn sh_real_row(order: usize, azi: f64, zen: f64, row: &mut [f64]) {
    let x = zen.cos();
    let s = (1.0 - x * x).max(0.0).sqrt();
    let n1 = order + 1;
    // p[n][m] for 0 <= m <= n <= order, no Condon-Shortley phase
    let mut p = vec![0.0f64; n1 * n1];
    let mut pmm = 1.0f64;
    for m in 0..=order {
        if m > 0 {
            pmm *= (2 * m - 1) as f64 * s;
        }
        p[m * n1 + m] = pmm;
        if m + 1 <= order {
            p[(m + 1) * n1 + m] = x * (2 * m + 1) as f64 * pmm;
        }
        for n in (m + 2)..=order {
            p[n * n1 + m] = ((2 * n - 1) as f64 * x * p[(n - 1) * n1 + m] - (n + m - 1) as f64 * p[(n - 2) * n1 + m])
                / (n - m) as f64;
        }
    }
    let four_pi = 4.0 * core::f64::consts::PI;
    let mut idx = 0;
    for n in 0..=order {
        for mm in -(n as i64)..=(n as i64) {
            let m = mm.unsigned_abs() as usize;
            // (n - m)! / (n + m)! as a running product, exact for the orders an HOA bus uses
            let mut ratio = 1.0f64;
            for f in (n - m + 1)..=(n + m) {
                ratio /= f as f64;
            }
            let k = (((2 * n + 1) as f64) / four_pi * ratio).sqrt();
            let v = k * p[n * n1 + m];
            row[idx] = if mm == 0 {
                v
            } else if mm > 0 {
                core::f64::consts::SQRT_2 * v * ((m as f64) * azi).cos()
            } else {
                core::f64::consts::SQRT_2 * v * ((m as f64) * azi).sin()
            };
            idx += 1;
        }
    }
}

#[pyfunction]
pub fn sh_real_n3d<'py>(
    py: Python<'py>,
    order: usize,
    azi: PyReadonlyArray1<'py, f64>,
    zen: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let a = azi.as_slice()?;
    let z = zen.as_slice()?;
    if a.len() != z.len() {
        return Err(PyValueError::new_err("sh_real_n3d: azimuth and zenith differ in length"));
    }
    if order > 30 {
        return Err(PyValueError::new_err("sh_real_n3d: order above 30"));
    }
    let k = (order + 1) * (order + 1);
    let q = a.len();
    let arr = PyArray2::<f64>::zeros_bound(py, [q, k], false);
    if q > 0 {
        let mut rw = arr.try_readwrite()?;
        let out = rw.as_slice_mut()?;
        py.allow_threads(|| {
            out.par_chunks_mut(k)
                .with_min_len(64)
                .enumerate()
                .for_each(|(i, row)| sh_real_row(order, a[i], z[i], row));
        });
    }
    Ok(arr)
}

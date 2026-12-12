//! Streaming binaural decode of the ambisonic field — the `_FieldSink` overlap-save loop, in Rust.
//!
//! One block in, one block out, with the cross-block state (the carried `taps - 1` rows) held here:
//!
//! ```text
//!   buf = [hist (taps-1 rows); block (n rows)]  ->  rfft(size)  ->  sum_k f[k] * h[ear][k]
//!        ->  irfft(size)  ->  out[t, ear] += y[taps-1 + t]
//! ```
//!
//! The transform size and the decoder spectra come from Python (`HoaBus.decoder_spectra()`); this module
//! never builds a filter. `realfft` plans the transforms once per stream, so a block costs no allocation
//! (all scratch is owned by the stream).
//!
//! Block size is **not** a parameter of the algorithm: `push` accepts any number of rows up to
//! `size - (taps - 1)`, so 4096-sample blocks and one whole-piece block produce the same samples.
//! `reset` is the "new contribution" signal: a different tap group, tail or source starts from silence,
//! exactly like `_FieldSink.add` zeroing `_hist` when `start != cursor`.

use num_complex::Complex32;
use numpy::{
    Complex32 as NpC32, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2,
    PyReadonlyArray3, PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};
use std::sync::Arc;

/// Overlap-save state for one contribution stream of the field.
#[pyclass]
pub struct BinauralStream {
    k: usize,
    taps: usize,
    size: usize,
    bins: usize,
    hist: Vec<f32>,
    h: Vec<Complex32>,
    freqs: Vec<Complex32>,
    acc: Vec<Complex32>,
    col: Vec<f32>,
    time: Vec<f32>,
    fwd: Arc<dyn RealToComplex<f32>>,
    inv: Arc<dyn ComplexToReal<f32>>,
    fwd_scratch: Vec<Complex32>,
    inv_scratch: Vec<Complex32>,
}

impl BinauralStream {
    /// The `_FieldSink._binaural` block: carried rows + this block, one transform per harmonic,
    /// one accumulator per ear, one inverse transform per ear.
    fn decode_block(&mut self, block: &[f32], n: usize, out: &mut [f32]) {
        let BinauralStream { k, taps, bins, hist, h, freqs, acc, col, time, fwd, inv, fwd_scratch,
                             inv_scratch, .. } = self;
        let (k, taps, bins) = (*k, *taps, *bins);
        let carry = taps - 1;
        // `realfft`'s inverse transform is unnormalised (rustfft scales by N); `np.fft.irfft` divides by
        // it. The stream must match the Python path, so the 1/N is applied here.
        let scale = 1.0 / self.size as f32;
        for ch in 0..k {
            col.iter_mut().for_each(|v| *v = 0.0);
            for row in 0..carry {
                col[row] = hist[row * k + ch];
            }
            for row in 0..n {
                col[carry + row] = block[row * k + ch];
            }
            let dst = &mut freqs[ch * bins..(ch + 1) * bins];
            // a plan error cannot happen: both lengths come from the plan itself
            fwd.process_with_scratch(col, dst, fwd_scratch)
                .expect("forward transform of the plan's own size");
        }
        for e in 0..2usize {
            for b in 0..bins {
                let mut a = Complex32::new(0.0, 0.0);
                for ch in 0..k {
                    a += freqs[ch * bins + b] * h[e * bins * k + b * k + ch];
                }
                acc[b] = a;
            }
            inv.process_with_scratch(acc, time, inv_scratch)
                .expect("inverse transform of the plan's own size");
            for t in 0..n {
                out[t * 2 + e] = time[carry + t] * scale;
            }
        }
    }
}

#[pymethods]
impl BinauralStream {
    #[new]
    fn new(k: usize, taps: usize, decoder: PyReadonlyArray3<'_, num_complex::Complex32>) -> PyResult<Self> {
        let shape = decoder.shape().to_vec();
        if shape[0] != 2 || shape[2] != k {
            return Err(PyValueError::new_err(format!(
                "BinauralStream: decoder must be (2, bins, {k}), got {:?}",
                shape
            )));
        }
        if taps < 2 {
            return Err(PyValueError::new_err("BinauralStream: taps must be >= 2"));
        }
        let bins = shape[1];
        let size = 2 * (bins - 1);
        let view = decoder.as_array();
        let h: Vec<Complex32> = view
            .as_slice()
            .ok_or_else(|| PyValueError::new_err("BinauralStream: decoder spectra are not C-contiguous"))?
            .to_vec();
        let mut planner = RealFftPlanner::<f32>::new();
        let fwd = planner.plan_fft_forward(size);
        let inv = planner.plan_fft_inverse(size);
        let mut fwd_scratch = fwd.make_scratch_vec();
        let mut inv_scratch = inv.make_scratch_vec();
        fwd_scratch.clear();
        inv_scratch.clear();
        Ok(BinauralStream {
            k,
            taps,
            size,
            bins,
            hist: vec![0.0f32; (taps - 1) * k],
            h,
            freqs: vec![Complex32::new(0.0, 0.0); k * bins],
            acc: vec![Complex32::new(0.0, 0.0); bins],
            col: vec![0.0f32; size],
            time: vec![0.0f32; size],
            fwd,
            inv,
            fwd_scratch,
            inv_scratch,
        })
    }

    /// Filter length the stream was built for (the MagLS taps).
    #[getter]
    fn taps(&self) -> usize {
        self.taps
    }

    /// Transform size the decoder spectra were built at.
    #[getter]
    fn size(&self) -> usize {
        self.size
    }

    #[getter]
    fn harmonics(&self) -> usize {
        self.k
    }

    /// The largest block `push` accepts.
    #[getter]
    fn max_block(&self) -> usize {
        self.size - (self.taps - 1)
    }

    /// Forget the carried rows: the next `push` starts from silence (a new contribution).
    fn reset(&mut self) {
        self.hist.iter_mut().for_each(|v| *v = 0.0);
    }

    /// Decode one block of the field: `(n, K)` float32 in, `(n, 2)` float32 out.
    fn push<'py>(
        &mut self,
        py: Python<'py>,
        block: PyReadonlyArray2<'py, f32>,
    ) -> PyResult<Bound<'py, PyArray2<f32>>> {
        let shape = block.shape().to_vec();
        if shape[1] != self.k {
            return Err(PyValueError::new_err(format!(
                "BinauralStream.push: block has {} harmonics, stream has {}",
                shape[1], self.k
            )));
        }
        let n = shape[0];
        if n > self.max_block() {
            return Err(PyValueError::new_err(format!(
                "BinauralStream.push: block of {n} rows exceeds the {} this stream can decode",
                self.max_block()
            )));
        }
        let view = block.as_array();
        let data = view
            .as_slice()
            .ok_or_else(|| PyValueError::new_err("BinauralStream.push: block is not C-contiguous"))?;
        let mut out = vec![0.0f32; n * 2];
        self.decode_block(data, n, &mut out);

        // carry the last rows of [hist; block] into the next block
        let k = self.k;
        let carry = self.taps - 1;
        let total = carry + n;
        let mut joined = vec![0.0f32; total * k];
        joined[..carry * k].copy_from_slice(&self.hist);
        joined[carry * k..].copy_from_slice(&data[..n * k]);
        self.hist.copy_from_slice(&joined[(total - carry) * k..]);

        let arr = PyArray2::<f32>::zeros_bound(py, [n, 2], false);
        if n > 0 {
            let mut rw = arr.try_readwrite()?;
            let dst = rw
                .as_slice_mut()
                .map_err(|_| PyValueError::new_err("BinauralStream.push: output not contiguous"))?;
            dst[..n * 2].copy_from_slice(&out);
        }
        Ok(arr)
    }

    fn __repr__(&self) -> String {
        format!(
            "BinauralStream(k={}, taps={}, size={})",
            self.k, self.taps, self.size
        )
    }
}

/// Parallel reflection-tap spectral multiply + IRFFT + sample-delay scatter into `(n, T) f32`.
///
/// Mirrors `hoa.tap_signals`: each tap `j` multiplies `spec * fir_specs[fir_idx[j]] * inv_dist[j]`
/// (and `exp(air * air_dist[j])` when `air` is provided and `air_dist[j] > 0`), takes `irfft(size)`,
/// and places `y[..n - d]` at `out[d..n, j]`.
#[pyfunction]
#[pyo3(signature = (spec, fir_specs, fir_idx, inv_dist, air, air_dist, delays, size, n))]
#[allow(clippy::too_many_arguments)]
pub fn tap_convolve_chunk<'py>(
    py: Python<'py>,
    spec: PyReadonlyArray1<'py, NpC32>,
    fir_specs: PyReadonlyArray2<'py, NpC32>,
    fir_idx: PyReadonlyArray1<'py, u32>,
    inv_dist: PyReadonlyArray1<'py, f32>,
    air: Option<PyReadonlyArray1<'py, f32>>,
    air_dist: PyReadonlyArray1<'py, f32>,
    delays: PyReadonlyArray1<'py, u32>,
    size: usize,
    n: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let bins = size / 2 + 1;
    let spec_s = spec.as_slice()?;
    if spec_s.len() != bins {
        return Err(PyValueError::new_err("tap_convolve_chunk: spec length mismatch"));
    }
    let fir_shape = fir_specs.shape();
    if fir_shape[1] != bins {
        return Err(PyValueError::new_err("tap_convolve_chunk: fir_specs bins mismatch"));
    }
    let fir_s = fir_specs.as_slice()?;
    let fir_idx_s = fir_idx.as_slice()?;
    let inv_s = inv_dist.as_slice()?;
    let air_d_s = air_dist.as_slice()?;
    let del_s = delays.as_slice()?;
    let t_count = fir_idx_s.len();
    if inv_s.len() != t_count || air_d_s.len() != t_count || del_s.len() != t_count {
        return Err(PyValueError::new_err("tap_convolve_chunk: tap array length mismatch"));
    }
    let air_s = match &air {
        Some(a) => {
            let s = a.as_slice()?;
            if s.len() != bins {
                return Err(PyValueError::new_err("tap_convolve_chunk: air length mismatch"));
            }
            Some(s)
        }
        None => None,
    };

    let spec_c: &[Complex32] = unsafe {
        core::slice::from_raw_parts(spec_s.as_ptr() as *const Complex32, bins)
    };
    let fir_c: &[Complex32] = unsafe {
        core::slice::from_raw_parts(fir_s.as_ptr() as *const Complex32, fir_s.len())
    };

    let arr = PyArray2::<f32>::zeros_bound(py, [n, t_count], false);
    if n == 0 || t_count == 0 {
        return Ok(arr);
    }

    let mut planner = RealFftPlanner::<f32>::new();
    let inv_fft = planner.plan_fft_inverse(size);
    let scale = 1.0f32 / (size as f32);
    let even = size % 2 == 0;

    let cols: Vec<Vec<f32>> = (0..t_count)
        .into_par_iter()
        .map(|j| {
            let f_row = &fir_c[(fir_idx_s[j] as usize) * bins..((fir_idx_s[j] as usize) + 1) * bins];
            let g = inv_s[j];
            let ad = air_d_s[j];
            let mut prod = vec![Complex32::new(0.0, 0.0); bins];
            if let (Some(air_arr), true) = (air_s, ad > 0.0) {
                for b in 0..bins {
                    let att = g * (air_arr[b] * ad).exp();
                    prod[b] = spec_c[b] * f_row[b] * att;
                }
            } else {
                for b in 0..bins {
                    prod[b] = spec_c[b] * (f_row[b] * g);
                }
            }
            prod[0].im = 0.0;
            if even {
                prod[bins - 1].im = 0.0;
            }
            let mut time = vec![0.0f32; size];
            let mut scratch = inv_fft.make_scratch_vec();
            let _ = inv_fft.process_with_scratch(&mut prod, &mut time, &mut scratch);
            let d = (del_s[j] as usize).min(n);
            let keep = n - d;
            let mut col = vec![0.0f32; keep];
            for i in 0..keep {
                col[i] = time[i] * scale;
            }
            col
        })
        .collect();

    let mut rw = arr.try_readwrite()?;
    let out = rw
        .as_slice_mut()
        .map_err(|_| PyValueError::new_err("tap_convolve_chunk: output not contiguous"))?;
    for j in 0..t_count {
        let d = (del_s[j] as usize).min(n);
        let col = &cols[j];
        for (i, &val) in col.iter().enumerate() {
            out[(d + i) * t_count + j] = val;
        }
    }
    Ok(arr)
}

/// Parallel multi-channel linear FFT convolution (`x: (N, C) f32`, `ir: (M, C_ir) f32` -> `(N + M - 1, C) f32`).
///
/// Matches `[scipy.signal.fftconvolve(x[:, c], ir[:, min(c, C_ir - 1)]) for c in range(C)]`.
#[pyfunction]
pub fn stereo_convolve<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f32>,
    ir: PyReadonlyArray2<'py, f32>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let x_shape = x.shape();
    let ir_shape = ir.shape();
    let (n, c_x) = (x_shape[0], x_shape[1]);
    let (m, c_ir) = (ir_shape[0], ir_shape[1]);
    if c_x == 0 || c_ir == 0 {
        return Err(PyValueError::new_err("stereo_convolve: channel count must be > 0"));
    }
    if n == 0 || m == 0 {
        return Ok(PyArray2::<f32>::zeros_bound(py, [0, c_x], false));
    }
    let xs = x
        .as_slice()
        .map_err(|_| PyValueError::new_err("stereo_convolve: x must be contiguous"))?;
    let irs = ir
        .as_slice()
        .map_err(|_| PyValueError::new_err("stereo_convolve: ir must be contiguous"))?;

    let out_len = n + m - 1;
    let size = out_len.next_power_of_two();
    let bins = size / 2 + 1;
    let mut planner = RealFftPlanner::<f32>::new();
    let fwd = planner.plan_fft_forward(size);
    let inv = planner.plan_fft_inverse(size);
    let scale = 1.0f32 / (size as f32);
    let even = size % 2 == 0;

    let ch_outputs: Vec<Vec<f32>> = (0..c_x)
        .into_par_iter()
        .map(|ch| {
            let irc = ch.min(c_ir - 1);
            let mut buf_x = vec![0.0f32; size];
            let mut buf_ir = vec![0.0f32; size];
            for i in 0..n {
                buf_x[i] = xs[i * c_x + ch];
            }
            for i in 0..m {
                buf_ir[i] = irs[i * c_ir + irc];
            }
            let mut spec_x = vec![Complex32::new(0.0, 0.0); bins];
            let mut spec_ir = vec![Complex32::new(0.0, 0.0); bins];
            let mut fscratch = fwd.make_scratch_vec();
            let _ = fwd.process_with_scratch(&mut buf_x, &mut spec_x, &mut fscratch);
            let _ = fwd.process_with_scratch(&mut buf_ir, &mut spec_ir, &mut fscratch);
            for b in 0..bins {
                spec_x[b] *= spec_ir[b];
            }
            spec_x[0].im = 0.0;
            if even {
                spec_x[bins - 1].im = 0.0;
            }
            let mut time = vec![0.0f32; size];
            let mut iscratch = inv.make_scratch_vec();
            let _ = inv.process_with_scratch(&mut spec_x, &mut time, &mut iscratch);
            let mut out = vec![0.0f32; out_len];
            for i in 0..out_len {
                out[i] = time[i] * scale;
            }
            out
        })
        .collect();

    let arr = PyArray2::<f32>::zeros_bound(py, [out_len, c_x], false);
    let mut rw = arr.try_readwrite()?;
    let out = rw
        .as_slice_mut()
        .map_err(|_| PyValueError::new_err("stereo_convolve: output not contiguous"))?;
    for ch in 0..c_x {
        let col = &ch_outputs[ch];
        for i in 0..out_len {
            out[i * c_x + ch] = col[i];
        }
    }
    Ok(arr)
}

/// Parallel late-field convolution + HOA encode (`hoa._late`):
/// takes `send: (n,) f32`, `irs: (T, ir_len) f32`, `gains: (T, K) f32`, `level: f32`,
/// returns `(n, K) f32` field contribution summed in fixed direction index order.
#[pyfunction]
pub fn late_encode_chunk<'py>(
    py: Python<'py>,
    send: PyReadonlyArray1<'py, f32>,
    irs: PyReadonlyArray2<'py, f32>,
    gains: PyReadonlyArray2<'py, f32>,
    level: f32,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let ss = send.as_slice()?;
    let ir_shape = irs.shape();
    let g_shape = gains.shape();
    let (n, t_cnt, ir_len, k) = (ss.len(), ir_shape[0], ir_shape[1], g_shape[1]);
    if g_shape[0] != t_cnt {
        return Err(PyValueError::new_err("late_encode_chunk: irs/gains row count mismatch"));
    }
    let arr = PyArray2::<f32>::zeros_bound(py, [n, k], false);
    if n == 0 || t_cnt == 0 || ir_len == 0 || k == 0 {
        return Ok(arr);
    }
    let ir_s = irs.as_slice()?;
    let g_s = gains.as_slice()?;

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

    let tails: Vec<Vec<f32>> = py.allow_threads(|| {
        (0..t_cnt)
            .into_par_iter()
            .map(|j| {
                let ir_row = &ir_s[j * ir_len..(j + 1) * ir_len];
                let norm_sq: f64 = ir_row.iter().map(|&v| (v as f64) * (v as f64)).sum();
                let gain_s = if norm_sq > 0.0 {
                    level / (norm_sq.sqrt() as f32)
                } else {
                    0.0
                };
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
                let mut time = vec![0.0f32; size];
                let mut isc = inv.make_scratch_vec();
                let _ = inv.process_with_scratch(&mut ir_spec, &mut time, &mut isc);
                let mut tail = vec![0.0f32; n];
                let mul = scale * gain_s;
                for i in 0..n {
                    tail[i] = time[i] * mul;
                }
                tail
            })
            .collect()
    });

    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for j in 0..t_cnt {
        let tail = &tails[j];
        let g = &g_s[j * k..(j + 1) * k];
        for i in 0..n {
            let tv = tail[i];
            let row = &mut out[i * k..(i + 1) * k];
            for h in 0..k {
                row[h] += tv * g[h];
            }
        }
    }
    Ok(arr)
}

/// Full STFT binaural frame placement (`binaural.py:_stft_place`):
/// computes `rfft(seg * w)`, `rfft(g[f] @ dec[e])`, `irfft(X * H)`, and OLA-adds into `(2, out_len) f64`.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn stft_place_f64<'py>(
    py: Python<'py>,
    xp: PyReadonlyArray1<'py, f64>,
    w: PyReadonlyArray1<'py, f64>,
    starts: PyReadonlyArray1<'py, i64>,
    g: PyReadonlyArray2<'py, f64>,
    dec: PyReadonlyArray3<'py, f64>,
    block: usize,
    nfft: usize,
    out_len: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    use num_complex::Complex64;
    let xps = xp.as_slice()?;
    let ws = w.as_slice()?;
    let sts = starts.as_slice()?;
    let g_shape = g.shape();
    let d_shape = dec.shape();
    let (f_cnt, k) = (g_shape[0], g_shape[1]);
    let taps = d_shape[2];
    if d_shape[0] != 2 || d_shape[1] != k || sts.len() != f_cnt || ws.len() != block {
        return Err(PyValueError::new_err("stft_place_f64: shape mismatch"));
    }
    let gs = g.as_slice()?;
    let ds = dec.as_slice()?;
    let arr = PyArray2::<f64>::zeros_bound(py, [2, out_len], false);
    if f_cnt == 0 || out_len == 0 {
        return Ok(arr);
    }

    let bins = nfft / 2 + 1;
    let mut planner = RealFftPlanner::<f64>::new();
    let fwd = planner.plan_fft_forward(nfft);
    let inv = planner.plan_fft_inverse(nfft);
    let scale = 1.0f64 / (nfft as f64);
    let even = nfft % 2 == 0;

    let frames: Vec<(Vec<f64>, Vec<f64>)> = py.allow_threads(|| {
        (0..f_cnt)
            .into_par_iter()
            .map(|fi| {
                let st = sts[fi] as usize;
                let mut seg = vec![0.0f64; nfft];
                for j in 0..block {
                    if st + j < xps.len() {
                        seg[j] = xps[st + j] * ws[j];
                    }
                }
                let mut x_spec = vec![Complex64::new(0.0, 0.0); bins];
                let mut fscratch = fwd.make_scratch_vec();
                let _ = fwd.process_with_scratch(&mut seg, &mut x_spec, &mut fscratch);

                let g_row = &gs[fi * k..(fi + 1) * k];
                let mut ears = [Vec::new(), Vec::new()];
                let mut iscratch = inv.make_scratch_vec();
                for e in 0..2 {
                    let mut h_time = vec![0.0f64; nfft];
                    let d_off = e * k * taps;
                    for kk in 0..k {
                        let gk = g_row[kk];
                        let d_row = &ds[d_off + kk * taps..d_off + (kk + 1) * taps];
                        for t in 0..taps {
                            h_time[t] += gk * d_row[t];
                        }
                    }
                    let mut h_spec = vec![Complex64::new(0.0, 0.0); bins];
                    let _ = fwd.process_with_scratch(&mut h_time, &mut h_spec, &mut fscratch);
                    for b in 0..bins {
                        h_spec[b] *= x_spec[b];
                    }
                    h_spec[0].im = 0.0;
                    if even {
                        h_spec[bins - 1].im = 0.0;
                    }
                    let mut y = vec![0.0f64; nfft];
                    let _ = inv.process_with_scratch(&mut h_spec, &mut y, &mut iscratch);
                    for v in &mut y {
                        *v *= scale;
                    }
                    ears[e] = y;
                }
                (core::mem::take(&mut ears[0]), core::mem::take(&mut ears[1]))
            })
            .collect()
    });

    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for fi in 0..f_cnt {
        let st = sts[fi] as usize;
        let (ref yl, ref yr) = frames[fi];
        let lim = nfft.min(out_len.saturating_sub(st));
        for j in 0..lim {
            out[st + j] += yl[j];
            out[out_len + st + j] += yr[j];
        }
    }
    Ok(arr)
}

/// Time-varying zero-phase STFT filter (`binaural.py:stft_gain`).
#[pyfunction]
pub fn stft_gain_f64<'py>(
    py: Python<'py>,
    xp: PyReadonlyArray2<'py, f64>,
    w: PyReadonlyArray1<'py, f64>,
    g_frames: PyReadonlyArray3<'py, f64>,
    hop: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    use num_complex::Complex64;
    let x_shape = xp.shape();
    let (n_pad, c) = (x_shape[0], x_shape[1]);
    let ws = w.as_slice()?;
    let block = ws.len();
    let g_shape = g_frames.shape();
    let (f_cnt, g_c, bins) = (g_shape[0], g_shape[1], g_shape[2]);
    if bins != block / 2 + 1 || (g_c != 1 && g_c != c) {
        return Err(PyValueError::new_err("stft_gain_f64: shape mismatch"));
    }
    let xps = xp.as_slice()?;
    let gs = g_frames.as_slice()?;
    let arr = PyArray2::<f64>::zeros_bound(py, [n_pad, c], false);
    if f_cnt == 0 || n_pad < block {
        return Ok(arr);
    }

    let mut planner = RealFftPlanner::<f64>::new();
    let fwd = planner.plan_fft_forward(block);
    let inv = planner.plan_fft_inverse(block);
    let scale = 1.0f64 / (block as f64);
    let even = block % 2 == 0;

    let frames: Vec<Vec<f64>> = py.allow_threads(|| {
        (0..f_cnt)
            .into_par_iter()
            .map(|fi| {
                let i0 = fi * hop;
                let mut f_out = vec![0.0f64; block * c];
                let mut fscratch = fwd.make_scratch_vec();
                let mut iscratch = inv.make_scratch_vec();
                for ch in 0..c {
                    let mut seg = vec![0.0f64; block];
                    for j in 0..block {
                        seg[j] = xps[(i0 + j) * c + ch] * ws[j];
                    }
                    let mut spec = vec![Complex64::new(0.0, 0.0); bins];
                    let _ = fwd.process_with_scratch(&mut seg, &mut spec, &mut fscratch);
                    let gch = if g_c == 1 { 0 } else { ch };
                    let g_row = &gs[(fi * g_c + gch) * bins..(fi * g_c + gch + 1) * bins];
                    for b in 0..bins {
                        spec[b] *= g_row[b];
                    }
                    spec[0].im = 0.0;
                    if even {
                        spec[bins - 1].im = 0.0;
                    }
                    let mut y = vec![0.0f64; block];
                    let _ = inv.process_with_scratch(&mut spec, &mut y, &mut iscratch);
                    for j in 0..block {
                        f_out[j * c + ch] = y[j] * scale * ws[j];
                    }
                }
                f_out
            })
            .collect()
    });

    let mut rw = arr.try_readwrite()?;
    let out = rw.as_slice_mut()?;
    for fi in 0..f_cnt {
        let i0 = fi * hop;
        let fo = &frames[fi];
        for j in 0..block {
            for ch in 0..c {
                out[(i0 + j) * c + ch] += fo[j * c + ch];
            }
        }
    }
    Ok(arr)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plan(size: usize) -> (Arc<dyn RealToComplex<f32>>, Arc<dyn ComplexToReal<f32>>) {
        let mut p = RealFftPlanner::<f32>::new();
        (p.plan_fft_forward(size), p.plan_fft_inverse(size))
    }

    /// A stream built directly (no Python), with a decoder whose ear filters are a unit gain
    /// on harmonic 0 and zero elsewhere: the decode then equals the input's harmonic 0 delayed
    /// by `taps - 1` and windowed by the overlap-save carry.
    fn unit_stream(k: usize, taps: usize, size: usize) -> BinauralStream {
        let bins = size / 2 + 1;
        let mut h = vec![Complex32::new(0.0, 0.0); 2 * bins * k];
        for e in 0..2 {
            for b in 0..bins {
                h[e * bins * k + b * k] = Complex32::new(1.0, 0.0);
            }
        }
        let (fwd, inv) = plan(size);
        let mut fwd_scratch = fwd.make_scratch_vec();
        let mut inv_scratch = inv.make_scratch_vec();
        fwd_scratch.clear();
        inv_scratch.clear();
        BinauralStream {
            k, taps, size, bins, h,
            hist: vec![0.0f32; (taps - 1) * k],
            freqs: vec![Complex32::new(0.0, 0.0); k * bins],
            acc: vec![Complex32::new(0.0, 0.0); bins],
            col: vec![0.0f32; size],
            time: vec![0.0f32; size],
            fwd, inv, fwd_scratch, inv_scratch,
        }
    }

    fn push(s: &mut BinauralStream, block: &[f32], n: usize, k: usize) -> Vec<f32> {
        let mut out = vec![0.0f32; n * 2];
        s.decode_block(block, n, &mut out);
        let carry = s.taps - 1;
        let total = carry + n;
        let mut joined = vec![0.0f32; total * k];
        joined[..carry * k].copy_from_slice(&s.hist);
        joined[carry * k..].copy_from_slice(&block[..n * k]);
        s.hist.copy_from_slice(&joined[(total - carry) * k..]);
        out
    }

    #[test]
    fn block_size_does_not_change_the_output() {
        let (k, taps, size, n) = (2usize, 8usize, 256usize, 200usize);
        let field: Vec<f32> = (0..n * k).map(|i| ((i as f32) * 0.37).sin()).collect();

        let mut whole = unit_stream(k, taps, size);
        let a = push(&mut whole, &field, n, k);

        let mut split = unit_stream(k, taps, size);
        let mut b = Vec::new();
        let mut at = 0;
        for step in [37usize, 1, 100, 62] {
            let m = step.min(n - at);
            let part = push(&mut split, &field[at * k..(at + m) * k], m, k);
            b.extend_from_slice(&part);
            at += m;
        }
        assert_eq!(at, n);
        for i in 0..a.len() {
            assert!((a[i] - b[i]).abs() < 1e-4, "sample {i}: {} vs {}", a[i], b[i]);
        }
    }

    #[test]
    fn reset_starts_the_next_block_from_silence() {
        let (k, taps, size) = (1usize, 4usize, 64usize);
        let mut s = unit_stream(k, taps, size);
        let burst: Vec<f32> = vec![1.0; 32];
        let _ = push(&mut s, &burst, 32, k);
        s.reset();
        assert!(s.hist.iter().all(|v| *v == 0.0));
        // after a reset the first `taps - 1` output samples are silent again
        let out = push(&mut s, &vec![0.0f32; 32], 32, k);
        assert!(out.iter().all(|v| v.abs() < 1e-6));
    }

    #[test]
    fn a_block_of_silence_into_a_fresh_stream_is_silent() {
        let (k, taps, size) = (1usize, 4usize, 64usize);
        let mut s = unit_stream(k, taps, size);
        let out = push(&mut s, &vec![0.0f32; 20], 20, k);
        assert!(out.iter().all(|v| v.abs() < 1e-9));
    }

    #[test]
    fn empty_block_is_a_noop() {
        let (k, taps, size) = (1usize, 4usize, 64usize);
        let mut s = unit_stream(k, taps, size);
        let out = push(&mut s, &[], 0, k);
        assert!(out.is_empty());
        assert!(s.hist.iter().all(|v| *v == 0.0));
    }

    #[test]
    fn max_block_is_the_size_minus_the_carry() {
        let (k, taps, size) = (1usize, 16usize, 128usize);
        let s = unit_stream(k, taps, size);
        assert_eq!(s.max_block(), 128 - 15);
    }
}

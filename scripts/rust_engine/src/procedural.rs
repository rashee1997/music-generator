//! Procedural ambience and effect kernels: the per-sample and per-event loops of `phys_core`, `environment` and
//! `texture` that Python ran one small numpy call at a time.
//!
//! Nothing here decides anything about a sound. Every parameter (mode tables, event times, amplitudes, delays, filter
//! coefficients) is computed in Python from the scene or preset and passed in; these functions only run the loops.
//!
//!   sos_cascade_f64      scipy `sosfilt` (transposed direct form II, same operation order), with subnormal state
//!                        flushed to zero. The decorrelator's high-radius allpass chain on a sparse layer (drips, calls)
//!                        decays into subnormals, where x86 arithmetic is ~100x slower; that, not the filter, was 4.6 s
//!                        of a 5.2 s ambience render. Flushing below 1e-300 changes nothing a float32 stem can hold.
//!   schroeder_ap_f64     `lfilter([-g, 0.., 1], [1, 0.., -g], x)`, the FDN's input diffusers, in O(n) not O(n m).
//!   fdn8_f64             `texture.fdn`'s 8-line Hadamard network, per sample instead of per block of lfilter calls.
//!   modal_events_f64     many short contacts (grains, drops, crackles, leaves) into one buffer: each event is a force
//!                        pulse into its own small modal bank, peak-scaled to its own amplitude (`render._modal_hit`).
//!   bubble_events_f64    Minnaert bubbles: exp(-d t) sin(2 pi f0 (t + rise d t^2 / 2)), after van den Doel (2005).
//!   tv_resonator_f64     a two-pole resonator whose centre and bandwidth move every sample (Strouhal tones, cavity
//!                        tones, exhaust resonances that follow speed or rpm).

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

const TINY: f64 = 1e-300;

#[inline(always)]
fn flush(v: f64) -> f64 {
    if v.abs() < TINY {
        0.0
    } else {
        v
    }
}

fn slice1<'a>(a: &'a PyReadonlyArray1<'_, f64>, what: &str) -> PyResult<&'a [f64]> {
    a.as_slice().map_err(|_| PyValueError::new_err(format!("{what}: array is not contiguous")))
}

fn slice2<'a>(a: &'a PyReadonlyArray2<'_, f64>, what: &str) -> PyResult<&'a [f64]> {
    a.as_slice().map_err(|_| PyValueError::new_err(format!("{what}: array is not C-contiguous")))
}

// ------------------------------------------------------------------------------------------------ sos cascade
/// scipy.signal.sosfilt over one channel, a0 assumed 1 (as scipy normalises). Same recursion and operation order:
/// `y = b0 x + z0; z0 = b1 x - a1 y + z1; z1 = b2 x - a2 y`.
pub fn sos_cascade(x: &[f64], sos: &[[f64; 6]]) -> Vec<f64> {
    let mut z = vec![[0.0f64; 2]; sos.len()];
    let mut out = Vec::with_capacity(x.len());
    for &xi in x {
        let mut cur = xi;
        for (s, c) in sos.iter().enumerate() {
            let y = c[0] * cur + z[s][0];
            z[s][0] = flush(c[1] * cur - c[4] * y + z[s][1]);
            z[s][1] = flush(c[2] * cur - c[5] * y);
            cur = y;
        }
        out.push(cur);
    }
    out
}

/// `x` (n,), `sos` (k, 6) per channel stacked as (channels * k, 6): returns (n, channels), channels run in parallel.
#[pyfunction]
pub fn sos_cascade_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    sos: PyReadonlyArray2<'py, f64>,
    channels: usize,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    if sos.shape()[1] != 6 || channels == 0 || sos.shape()[0] % channels != 0 {
        return Err(PyValueError::new_err("sos_cascade_f64: sos must be (channels * k, 6)"));
    }
    let xs = slice1(&x, "sos_cascade_f64")?.to_vec();
    let ss = slice2(&sos, "sos_cascade_f64")?;
    let k = sos.shape()[0] / channels;
    let tables: Vec<Vec<[f64; 6]>> = (0..channels)
        .map(|c| (0..k).map(|s| {
            let r = &ss[(c * k + s) * 6..(c * k + s) * 6 + 6];
            let a0 = r[3];
            [r[0] / a0, r[1] / a0, r[2] / a0, 1.0, r[4] / a0, r[5] / a0]
        }).collect())
        .collect();
    let n = xs.len();
    let cols: Vec<Vec<f64>> = py.allow_threads(|| tables.par_iter().map(|t| sos_cascade(&xs, t)).collect());
    let arr = PyArray2::<f64>::zeros_bound(py, [n, channels], false);
    {
        let mut rw = arr.try_readwrite()?;
        let out = rw.as_slice_mut().map_err(|_| PyValueError::new_err("sos_cascade_f64: output"))?;
        for (c, col) in cols.iter().enumerate() {
            for i in 0..n {
                out[i * channels + c] = col[i];
            }
        }
    }
    Ok(arr)
}

// ------------------------------------------------------------------------------------------------ FDN
/// lfilter([-g, 0 .. 0, 1], [1, 0 .. 0, -g], x) with the 1 and -g at lag m: y[n] = -g x[n] + (x[n-m] + g y[n-m]).
pub fn schroeder_ap(x: &[f64], m: usize, g: f64) -> Vec<f64> {
    let n = x.len();
    let mut y = vec![0.0f64; n];
    for i in 0..n {
        let z = if i >= m { x[i - m] * 1.0 - y[i - m] * (-g) } else { 0.0 };
        y[i] = (-g) * x[i] + z;
    }
    y
}

/// (n, c) column-wise Schroeder allpass.
#[pyfunction]
pub fn schroeder_ap_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    m: usize,
    g: f64,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let (n, c) = (x.shape()[0], x.shape()[1]);
    let xs = slice2(&x, "schroeder_ap_f64")?;
    let cols: Vec<Vec<f64>> = (0..c).map(|j| (0..n).map(|i| xs[i * c + j]).collect()).collect();
    let ys: Vec<Vec<f64>> = py.allow_threads(|| cols.par_iter().map(|col| schroeder_ap(col, m, g)).collect());
    let arr = PyArray2::<f64>::zeros_bound(py, [n, c], false);
    {
        let mut rw = arr.try_readwrite()?;
        let out = rw.as_slice_mut().map_err(|_| PyValueError::new_err("schroeder_ap_f64: output"))?;
        for (j, col) in ys.iter().enumerate() {
            for i in 0..n {
                out[i * c + j] = col[i];
            }
        }
    }
    Ok(arr)
}

/// The 8-line FDN of `texture.fdn` after its diffusers: per line a one-pole loss filter g (1 - p) / (1 - p z^-1),
/// output taps `c_out` (8, 2), Hadamard feedback `h` (8, 8), input gains `b_in` (8, 2). x is (n, 2).
pub fn fdn8(x: &[f64], n: usize, d: &[usize; 8], g: &[f64; 8], p: &[f64; 8], b_in: &[f64], c_out: &[f64], h: &[f64]) -> Vec<f64> {
    let mut lines: Vec<Vec<f64>> = d.iter().map(|&m| vec![0.0f64; n + m + 1]).collect();
    let mut z = [0.0f64; 8];
    let mut y = vec![0.0f64; n * 2];
    let mut o = [0.0f64; 8];
    for t in 0..n {
        for i in 0..8 {
            let v = g[i] * (1.0 - p[i]) * lines[i][t] + p[i] * z[i];
            z[i] = flush(v);
            o[i] = v;
        }
        let (mut l, mut r) = (0.0, 0.0);
        for i in 0..8 {
            l += o[i] * c_out[i * 2];
            r += o[i] * c_out[i * 2 + 1];
        }
        y[t * 2] = l;
        y[t * 2 + 1] = r;
        let (x0, x1) = (x[t * 2], x[t * 2 + 1]);
        for i in 0..8 {
            let mut w = 0.0;
            for j in 0..8 {
                w += h[i * 8 + j] * o[j];
            }
            w += b_in[i * 2] * x0 + b_in[i * 2 + 1] * x1;
            lines[i][t + d[i]] += w;
        }
    }
    y
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn fdn8_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray2<'py, f64>,
    delays: Vec<usize>,
    g: Vec<f64>,
    p: Vec<f64>,
    b_in: PyReadonlyArray2<'py, f64>,
    c_out: PyReadonlyArray2<'py, f64>,
    h: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    if x.shape()[1] != 2 || delays.len() != 8 || g.len() != 8 || p.len() != 8 {
        return Err(PyValueError::new_err("fdn8_f64: x (n, 2), 8 delays, 8 gains, 8 poles"));
    }
    let n = x.shape()[0];
    let xs = slice2(&x, "fdn8_f64")?.to_vec();
    let bi = slice2(&b_in, "fdn8_f64")?.to_vec();
    let co = slice2(&c_out, "fdn8_f64")?.to_vec();
    let hm = slice2(&h, "fdn8_f64")?.to_vec();
    let mut d = [0usize; 8];
    let mut gg = [0.0f64; 8];
    let mut pp = [0.0f64; 8];
    for i in 0..8 {
        d[i] = delays[i].max(1);
        gg[i] = g[i];
        pp[i] = p[i];
    }
    let y = py.allow_threads(|| fdn8(&xs, n, &d, &gg, &pp, &bi, &co, &hm));
    let arr = PyArray2::<f64>::zeros_bound(py, [n, 2], false);
    {
        let mut rw = arr.try_readwrite()?;
        rw.as_slice_mut().map_err(|_| PyValueError::new_err("fdn8_f64: output"))?.copy_from_slice(&y);
    }
    Ok(arr)
}

// ------------------------------------------------------------------------------------------------ event banks
/// One event: a force pulse F(t) = (t/tau) exp(1 - t/tau) (unit area, 6 tau long) into its modes, then scaled so its
/// own peak is `amp`. Returns the rendered event (length `len`).
fn modal_event(tau_s: f64, len: usize, sr: f64, modes: &[[f64; 3]]) -> Vec<f64> {
    let tau = tau_s.max(1e-6);
    let pn = ((tau * 6.0 * sr).round() as usize).max(2).min(len.max(2));
    let mut pulse = vec![0.0f64; pn];
    let mut s = 0.0;
    for (i, v) in pulse.iter_mut().enumerate() {
        let t = i as f64 / sr;
        *v = (t / tau) * (1.0 - t / tau).exp();
        s += *v;
    }
    let s = s.max(1e-12);
    for v in pulse.iter_mut() {
        *v /= s;
    }
    let mut y = vec![0.0f64; len];
    for &[f, decay, gain] in modes {
        if !(f > 0.0 && f < 0.5 * sr - 100.0) || gain == 0.0 {
            continue;
        }
        let rad = (-decay / sr).exp();
        let th = 2.0 * std::f64::consts::PI * f / sr;
        let b1 = rad * th.sin();
        let a1 = -2.0 * rad * th.cos();
        let a2 = rad * rad;
        let (mut y1, mut y2, mut xp) = (0.0f64, 0.0f64, 0.0f64);
        for (i, out) in y.iter_mut().enumerate() {
            let xi = if i < pn { pulse[i] } else { 0.0 };
            let yi = b1 * xp - a1 * y1 - a2 * y2;
            y2 = y1;
            y1 = flush(yi);
            xp = xi;
            *out += gain * yi;
        }
    }
    let peak = y.iter().fold(0.0f64, |m, v| m.max(v.abs()));
    if peak < 1e-12 {
        return vec![0.0; len];
    }
    for v in y.iter_mut() {
        *v /= peak;
    }
    y
}

/// Render E events into an n-sample buffer. Per event: start sample, amplitude (its peak), contact time tau (s),
/// length (samples), and its modes as rows [f_hz, decay_per_s, gain] in `modes` from mode_start[e] to mode_start[e+1].
/// Events are rendered in parallel and added in event order, so the sum does not depend on thread count.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn modal_events_f64<'py>(
    py: Python<'py>,
    n: usize,
    sr: f64,
    start: PyReadonlyArray1<'py, i64>,
    amp: PyReadonlyArray1<'py, f64>,
    tau: PyReadonlyArray1<'py, f64>,
    length: PyReadonlyArray1<'py, i64>,
    mode_start: PyReadonlyArray1<'py, i64>,
    modes: PyReadonlyArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let st = start.as_slice()?.to_vec();
    let am = amp.as_slice()?.to_vec();
    let ta = tau.as_slice()?.to_vec();
    let le = length.as_slice()?.to_vec();
    let ms = mode_start.as_slice()?.to_vec();
    if modes.shape()[1] != 3 {
        return Err(PyValueError::new_err("modal_events_f64: modes must be (M, 3) = f_hz, decay_per_s, gain"));
    }
    let e = st.len();
    if am.len() != e || ta.len() != e || le.len() != e || ms.len() != e + 1 {
        return Err(PyValueError::new_err("modal_events_f64: start, amp, tau, length have E entries, mode_start E + 1"));
    }
    let mv = slice2(&modes, "modal_events_f64")?;
    let table: Vec<[f64; 3]> = mv.chunks(3).map(|r| [r[0], r[1], r[2]]).collect();
    let out = py.allow_threads(|| {
        let mut out = vec![0.0f64; n];
        // events are rendered in parallel a chunk at a time (a downpour is hundreds of thousands of them; holding them
        // all would be gigabytes) and added in event order, so the sum does not depend on the thread count
        for c0 in (0..e).step_by(2048) {
            let c1 = (c0 + 2048).min(e);
            let rendered: Vec<Vec<f64>> = (c0..c1)
                .into_par_iter()
                .map(|k| {
                    let (a, b) = (ms[k].max(0) as usize, ms[k + 1].max(0) as usize);
                    let len = le[k].max(1) as usize;
                    if st[k] < 0 || st[k] as usize >= n || b <= a || b > table.len() {
                        return Vec::new();
                    }
                    modal_event(ta[k], len, sr, &table[a..b])
                })
                .collect();
            for (j, y) in rendered.iter().enumerate() {
                if y.is_empty() {
                    continue;
                }
                let k = c0 + j;
                let i0 = st[k] as usize;
                let m = y.len().min(n - i0);
                let g = am[k];
                for t in 0..m {
                    out[i0 + t] += g * y[t];
                }
            }
        }
        out
    });
    Ok(PyArray1::from_vec_bound(py, out))
}

/// Minnaert bubbles (van den Doel 2005): per bubble a start sample, amplitude, f0 (Hz), damping d (1/s), rise
/// (fractional pitch rise per unit d t) and a length in samples. y = amp exp(-d t) sin(2 pi f0 (t + rise d t^2 / 2)),
/// with a 0.5 ms raised-cosine onset so a 12 kHz bubble does not start on a step.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn bubble_events_f64<'py>(
    py: Python<'py>,
    n: usize,
    sr: f64,
    start: PyReadonlyArray1<'py, i64>,
    amp: PyReadonlyArray1<'py, f64>,
    f0: PyReadonlyArray1<'py, f64>,
    damping: PyReadonlyArray1<'py, f64>,
    rise: PyReadonlyArray1<'py, f64>,
    length: PyReadonlyArray1<'py, i64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let st = start.as_slice()?;
    let am = amp.as_slice()?;
    let ff = f0.as_slice()?;
    let dd = damping.as_slice()?;
    let rr = rise.as_slice()?;
    let le = length.as_slice()?;
    let e = st.len();
    if am.len() != e || ff.len() != e || dd.len() != e || rr.len() != e || le.len() != e {
        return Err(PyValueError::new_err("bubble_events_f64: every per-bubble array needs the same length"));
    }
    let (st, am, ff, dd, rr, le) = (st.to_vec(), am.to_vec(), ff.to_vec(), dd.to_vec(), rr.to_vec(), le.to_vec());
    let out = py.allow_threads(|| {
        let mut out = vec![0.0f64; n];
        let ramp = ((0.0005 * sr) as usize).max(1);
        let two_pi = 2.0 * std::f64::consts::PI;
        for k in 0..e {
            if st[k] < 0 || st[k] as usize >= n {
                continue;
            }
            let i0 = st[k] as usize;
            let m = (le[k].max(1) as usize).min(n - i0);
            let f = ff[k].min(0.45 * sr);
            for j in 0..m {
                let t = j as f64 / sr;
                let env = (-dd[k] * t).exp();
                let ph = two_pi * f * (t + 0.5 * rr[k] * dd[k] * t * t);
                let on = if j < ramp { 0.5 - 0.5 * (std::f64::consts::PI * j as f64 / ramp as f64).cos() } else { 1.0 };
                out[i0 + j] += am[k] * env * ph.sin() * on;
            }
        }
        out
    });
    Ok(PyArray1::from_vec_bound(py, out))
}

/// Two-pole resonator with per-sample centre f_hz[i] and bandwidth bw_hz[i], unity peak gain at the centre
/// (b0 = (1 - r) sqrt(1 - 2 r cos 2w + r^2)). Driven by noise this is a Strouhal / cavity tone that follows the flow.
#[pyfunction]
pub fn tv_resonator_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    f_hz: PyReadonlyArray1<'py, f64>,
    bw_hz: PyReadonlyArray1<'py, f64>,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = x.as_slice()?;
    let fs = f_hz.as_slice()?;
    let bs = bw_hz.as_slice()?;
    if fs.len() != xs.len() || bs.len() != xs.len() {
        return Err(PyValueError::new_err("tv_resonator_f64: x, f_hz, bw_hz need the same length"));
    }
    let (xs, fs, bs) = (xs.to_vec(), fs.to_vec(), bs.to_vec());
    let y = py.allow_threads(|| {
        let mut y = vec![0.0f64; xs.len()];
        let (mut y1, mut y2) = (0.0f64, 0.0f64);
        let pi = std::f64::consts::PI;
        for i in 0..xs.len() {
            let f = fs[i].clamp(1.0, 0.49 * sr);
            let r = (-pi * bs[i].max(0.1) / sr).exp();
            let w = 2.0 * pi * f / sr;
            let c = w.cos();
            let b0 = (1.0 - r) * (1.0 - 2.0 * r * (2.0 * w).cos() + r * r).sqrt();
            let yi = b0 * xs[i] + 2.0 * r * c * y1 - r * r * y2;
            y2 = y1;
            y1 = flush(yi);
            y[i] = yi;
        }
        y
    });
    Ok(PyArray1::from_vec_bound(py, y))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn schroeder_matches_definition() {
        let x: Vec<f64> = (0..50).map(|i| ((i * 7) % 5) as f64 - 2.0).collect();
        let y = schroeder_ap(&x, 3, 0.5);
        for i in 3..50 {
            let want = -0.5 * x[i] + x[i - 3] + 0.5 * y[i - 3];
            assert!((y[i] - want).abs() < 1e-12);
        }
    }

    #[test]
    fn modal_event_peaks_at_one() {
        let y = modal_event(0.001, 4410, 44100.0, &[[1000.0, 50.0, 1.0], [2300.0, 80.0, 0.5]]);
        let peak = y.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        assert!((peak - 1.0).abs() < 1e-12);
    }
}

/// Every kernel of this module, registered from one line in lib.rs.
pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(sos_cascade_f64, m)?)?;
    m.add_function(wrap_pyfunction!(schroeder_ap_f64, m)?)?;
    m.add_function(wrap_pyfunction!(fdn8_f64, m)?)?;
    m.add_function(wrap_pyfunction!(modal_events_f64, m)?)?;
    m.add_function(wrap_pyfunction!(bubble_events_f64, m)?)?;
    m.add_function(wrap_pyfunction!(tv_resonator_f64, m)?)?;
    Ok(())
}

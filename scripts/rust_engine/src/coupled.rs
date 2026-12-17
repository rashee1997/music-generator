//! The coupled-physics recursions of `phys_core/coupled.py`: a string against a bridge, a reed driving a bore, modes and a
//! formant whose frequencies move over the note, and a unilateral barrier.
//!
//! Each kernel is the Python definition line for line (f64 throughout, Python's non-negative modulo for the ring
//! indices). The Python versions stay the reference: numba compiles them when it is installed and they run as plain
//! Python when it is not, which is minutes for a long note; these run in microseconds per thousand samples with no
//! compile step. Nothing here chooses a parameter. The GIL is released while a kernel runs.

use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const LN2_1200: f64 = 0.577_622_650_466_621_1e-3;

#[inline(always)]
fn wrap(i: i64, n: usize) -> usize {
    i.rem_euclid(n as i64) as usize
}

/// `contact_string`: the waveguide string with a unilateral bridge contact (see coupled.py for the physics).
#[allow(clippy::too_many_arguments)]
pub fn contact_string(
    x: &[f64],
    f0: f64,
    sr: f64,
    comp: f64,
    stiffness: f64,
    brightness: f64,
    loop_gain: f64,
    droop_cents: f64,
    droop_tau: f64,
    contact: f64,
    offset: f64,
    env_s: f64,
    n_out: usize,
) -> Vec<f64> {
    let mut out = vec![0.0f64; n_out];
    let nbuf = (sr / f0.max(1.0)) as usize + 16;
    let mut buf = vec![0.0f64; nbuf];
    let mut wp: usize = 0;
    let (mut th_x1, mut th_y1, mut ds_x1, mut ds_y1, mut lp_y1) = (0.0f64, 0.0f64, 0.0f64, 0.0f64, 0.0f64);
    let mut env = 1e-9f64;
    let rel = (-1.0 / (env_s.max(1e-4) * sr)).exp();
    let max_dt = nbuf as f64 - 3.0;
    // With no droop the loop length is the same every sample: compute it once.
    let still = droop_cents == 0.0;
    let base_still = sr / f0 - comp;
    for n in 0..n_out {
        let base = if still {
            base_still
        } else {
            let t = n as f64 / sr;
            let cents = droop_cents * (-t / droop_tau).exp();
            sr / (f0 * (cents * LN2_1200).exp()) - comp
        };
        let u_prev = buf[wrap(wp as i64 - (base - 0.5) as i64, nbuf)];
        let a = u_prev.abs();
        env = if a > env { a } else { env * rel };
        let c = (u_prev / (env + 1e-12) - offset).clamp(0.0, 1.0);
        let mut dt = base * (1.0 - contact * c);
        if dt < 1.6 {
            dt = 1.6;
        }
        if dt > max_dt {
            dt = max_dt;
        }
        let ni = (dt - 0.5) as i64;
        let d = dt - ni as f64;
        let cc = (1.0 - d) / (1.0 + d);
        let u = buf[wrap(wp as i64 - ni, nbuf)];
        let v = cc * u + th_x1 - cc * th_y1;
        th_x1 = u;
        th_y1 = v;
        let w = stiffness * v + ds_x1 - stiffness * ds_y1;
        ds_x1 = v;
        ds_y1 = w;
        lp_y1 = brightness * w + (1.0 - brightness) * lp_y1;
        let s = x.get(n).copied().unwrap_or(0.0) + loop_gain * lp_y1;
        buf[wp] = s;
        wp += 1;
        if wp == nbuf {
            wp = 0;
        }
        out[n] = s;
    }
    out
}

#[inline(always)]
fn read_l(buf: &[f64], wp: usize, delay: f64) -> f64 {
    let n = buf.len();
    let i = delay as i64;
    let fr = delay - i as f64;
    let a = buf[wrap(wp as i64 - i, n)];
    let b = buf[wrap(wp as i64 - i - 1, n)];
    a + fr * (b - a)
}

/// `reed_bore`: a reed valve (STK reed table) driving a cylindrical (one line) or conical (two lines) bore.
#[allow(clippy::too_many_arguments)]
pub fn reed_bore(
    p: &[f64],
    f: &[f64],
    sr: f64,
    conical: i64,
    offset: f64,
    slope: f64,
    loss: f64,
    bright: f64,
    position: f64,
    comp: f64,
) -> Vec<f64> {
    let n = p.len();
    let fmin = f.iter().fold(1e9f64, |m, &v| if v < m { v } else { m });
    let nbuf = (sr / fmin.max(5.0)) as usize + 8;
    let lim = nbuf as f64 - 3.0;
    let mut b0 = vec![0.0f64; nbuf];
    let mut b1 = vec![0.0f64; nbuf];
    let (mut w0, mut w1) = (0usize, 0usize);
    let mut lp = 0.0f64;
    let mut out = vec![0.0f64; n];
    if conical == 0 {
        for i in 0..n {
            let mut dl = 0.5 * sr / f[i] - comp;
            if dl < 2.0 {
                dl = 2.0;
            }
            if dl > lim {
                dl = lim;
            }
            let back = read_l(&b0, w0, dl);
            lp = bright * back + (1.0 - bright) * lp;
            let dp = -loss * lp - p[i];
            let r = (offset + slope * dp).clamp(-1.0, 1.0);
            let s = p[i] + dp * r;
            w0 = (w0 + 1) % nbuf;
            b0[w0] = s;
            out[i] = back;
        }
    } else {
        for i in 0..n {
            let mut ln = sr / f[i] - comp;
            if ln < 4.0 {
                ln = 4.0;
            }
            let mut d0 = (1.0 - position) * ln;
            let mut d1 = position * ln;
            if d1 < 1.0 {
                d1 = 1.0;
            }
            if d0 > lim {
                d0 = lim;
            }
            if d1 > lim {
                d1 = lim;
            }
            let o0 = read_l(&b0, w0, d0);
            let o1 = read_l(&b1, w1, d1);
            lp = bright * o0 + (1.0 - bright) * lp;
            let temp = -loss * lp;
            let last = temp - o1;
            let dp = p[i] - last;
            let r = (offset - slope * dp).clamp(-1.0, 1.0);
            w1 = (w1 + 1) % nbuf;
            b1[w1] = temp;
            w0 = (w0 + 1) % nbuf;
            b0[w0] = p[i] - dp * r - temp;
            out[i] = last;
        }
    }
    out
}

/// `sweep_modes`: complex one-pole modes at f1 * ratios[k] * mult[n]. The rotation is recomputed only when `mult`
/// changes from one sample to the next (a held curve costs one sin/cos per mode), which gives the same numbers.
pub fn sweep_modes(x: &[f64], f1: f64, ratios: &[f64], decay: &[f64], gains: &[f64], mult: &[f64], sr: f64) -> Vec<f64> {
    let n = x.len();
    let mut out = vec![0.0f64; n];
    let pi = std::f64::consts::PI;
    for k in 0..ratios.len() {
        let r = (-decay[k] / sr).exp();
        let g = gains[k];
        let fk = f1 * ratios[k];
        let (mut zr, mut zi) = (0.0f64, 0.0f64);
        let mut last_m = f64::NAN;
        let (mut c, mut s) = (1.0f64, 0.0f64);
        for i in 0..n {
            let m = mult[i];
            if m != last_m || m.is_nan() {
                let mut th = 2.0 * pi * fk * m / sr;
                if th > pi * 0.98 {
                    th = pi * 0.98;
                }
                c = th.cos();
                s = th.sin();
                last_m = m;
            }
            let nr = r * (c * zr - s * zi) + x[i];
            let ni = r * (s * zr + c * zi);
            zr = nr;
            zi = ni;
            out[i] += g * zi;
        }
    }
    out
}

/// `sweep_formant`: a two-pole resonance (gain 1 - r) whose centre is fc * mult[n].
pub fn sweep_formant(x: &[f64], fc: f64, bw: f64, gain: f64, mult: &[f64], sr: f64) -> Vec<f64> {
    let n = x.len();
    let mut out = vec![0.0f64; n];
    let pi = std::f64::consts::PI;
    let r = (-pi * bw / sr).exp();
    let (mut y1, mut y2) = (0.0f64, 0.0f64);
    let mut last_m = f64::NAN;
    let mut two_r_cos = 0.0f64;
    let rr = r * r;
    for i in 0..n {
        let m = mult[i];
        if m != last_m || m.is_nan() {
            let mut f = fc * m;
            if f > sr / 2.0 - 200.0 {
                f = sr / 2.0 - 200.0;
            }
            let th = 2.0 * pi * f / sr;
            two_r_cos = 2.0 * r * th.cos();
            last_m = m;
        }
        let y = (1.0 - r) * x[i] + two_r_cos * y1 - rr * y2;
        y2 = y1;
        y1 = y;
        out[i] = gain * y;
    }
    out
}

/// `barrier`: a memoryless unilateral barrier at threshold x running peak, bouncing back with `restitution`.
pub fn barrier(x: &[f64], threshold: f64, restitution: f64, env_s: f64, sr: f64) -> Vec<f64> {
    let mut env = 1e-9f64;
    let rel = (-1.0 / (env_s.max(1e-4) * sr)).exp();
    x.iter()
        .map(|&v| {
            let a = v.abs();
            env = if a > env { a } else { env * rel };
            let b = threshold * env;
            if v > b {
                b - restitution * (v - b)
            } else {
                v
            }
        })
        .collect()
}

fn slice<'a>(name: &str, a: &'a PyReadonlyArray1<'_, f64>) -> PyResult<&'a [f64]> {
    a.as_slice().map_err(|_| PyValueError::new_err(format!("{name}: array is not contiguous")))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn contact_string_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    f0: f64,
    sr: f64,
    comp: f64,
    stiffness: f64,
    brightness: f64,
    loop_gain: f64,
    droop_cents: f64,
    droop_tau: f64,
    contact: f64,
    offset: f64,
    env_s: f64,
    n_out: usize,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = slice("contact_string_f64", &x)?;
    let y = py.allow_threads(|| {
        contact_string(xs, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, contact, offset, env_s, n_out)
    });
    Ok(PyArray1::from_vec_bound(py, y))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn reed_bore_f64<'py>(
    py: Python<'py>,
    p: PyReadonlyArray1<'py, f64>,
    f: PyReadonlyArray1<'py, f64>,
    sr: f64,
    conical: i64,
    offset: f64,
    slope: f64,
    loss: f64,
    bright: f64,
    position: f64,
    comp: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let ps = slice("reed_bore_f64", &p)?;
    let fs = slice("reed_bore_f64", &f)?;
    if fs.len() != ps.len() {
        return Err(PyValueError::new_err("reed_bore_f64: p and f need the same length"));
    }
    let y = py.allow_threads(|| reed_bore(ps, fs, sr, conical, offset, slope, loss, bright, position, comp));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn sweep_modes_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    f1: f64,
    ratios: PyReadonlyArray1<'py, f64>,
    decay: PyReadonlyArray1<'py, f64>,
    gains: PyReadonlyArray1<'py, f64>,
    mult: PyReadonlyArray1<'py, f64>,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = slice("sweep_modes_f64", &x)?;
    let (rs, ds, gs, ms) = (
        slice("sweep_modes_f64", &ratios)?,
        slice("sweep_modes_f64", &decay)?,
        slice("sweep_modes_f64", &gains)?,
        slice("sweep_modes_f64", &mult)?,
    );
    if ds.len() < rs.len() || gs.len() < rs.len() || ms.len() < xs.len() {
        return Err(PyValueError::new_err("sweep_modes_f64: decay/gains shorter than ratios, or mult shorter than x"));
    }
    let y = py.allow_threads(|| sweep_modes(xs, f1, rs, ds, gs, ms, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[pyfunction]
pub fn sweep_formant_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    fc: f64,
    bw: f64,
    gain: f64,
    mult: PyReadonlyArray1<'py, f64>,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = slice("sweep_formant_f64", &x)?;
    let ms = slice("sweep_formant_f64", &mult)?;
    if ms.len() < xs.len() {
        return Err(PyValueError::new_err("sweep_formant_f64: mult shorter than x"));
    }
    let y = py.allow_threads(|| sweep_formant(xs, fc, bw, gain, ms, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[pyfunction]
pub fn barrier_f64<'py>(
    py: Python<'py>,
    x: PyReadonlyArray1<'py, f64>,
    threshold: f64,
    restitution: f64,
    env_s: f64,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let xs = slice("barrier_f64", &x)?;
    let y = py.allow_threads(|| barrier(xs, threshold, restitution, env_s, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(contact_string_f64, m)?)?;
    m.add_function(wrap_pyfunction!(reed_bore_f64, m)?)?;
    m.add_function(wrap_pyfunction!(sweep_modes_f64, m)?)?;
    m.add_function(wrap_pyfunction!(sweep_formant_f64, m)?)?;
    m.add_function(wrap_pyfunction!(barrier_f64, m)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn barrier_passes_what_stays_below() {
        let x = [0.1, -0.5, 0.2, 1.0, -1.0];
        let y = barrier(&x, 2.0, 0.5, 0.01, 44100.0);
        assert_eq!(x.to_vec(), y);
    }

    #[test]
    fn still_formant_matches_fixed_two_pole() {
        let mut x = vec![0.0; 64];
        x[0] = 1.0;
        let m = vec![1.0; 64];
        let y = sweep_formant(&x, 1000.0, 100.0, 1.0, &m, 44100.0);
        let r = (-std::f64::consts::PI * 100.0 / 44100.0).exp();
        let c = 2.0 * r * (2.0 * std::f64::consts::PI * 1000.0 / 44100.0).cos();
        let (mut y1, mut y2) = (0.0, 0.0);
        for i in 0..64 {
            let v = (1.0 - r) * x[i] + c * y1 - r * r * y2;
            y2 = y1;
            y1 = v;
            assert!((y[i] - v).abs() < 1e-15);
        }
    }
}

//! Virtual-ear kernels: the two loops of `ear_model.EarModel._chunk` that walk every sample of every channel.
//!
//! `ear_cascade_f64` is the CAR cascade (one `lfilter` per stage, base to apex), and `ear_hair_cell_f64` is the
//! per-channel chain after the gain: gain upsampling, rectification and saturation, the IHC low-pass, fast and slow
//! adaptation, the anti-alias low-pass and the decimation. Every coefficient is designed in Python
//! (`EarModel._design`) and every state lives in the model between chunks; this module only runs the recursions.
//!
//! The arithmetic is the Python path's, operation by operation, in `f64`:
//!   * `lfilter` (direct form II transposed, `scipy/signal/_lfilter.c`): `y = z0 + b0*x`, `z0 = (z1 + x*b1) - y*a1`,
//!     `z1 = x*b2 - y*a2`.
//!   * `sosfilt` (`scipy/signal/_sosfilt.pyx`): `y = b0*x + z0`, `z0 = b1*x - a1*y + z1`, `z1 = b2*x - a2*y`.
//! Release builds do not contract into FMA (no fast-math), so a chunk matches the Python path to the last bit on
//! the machines the parity test has run on, and to float32 rounding wherever it does not.

use numpy::{PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyReadwriteArray1,
            PyReadwriteArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

/// The CAR cascade over one chunk. `y` is the middle-ear output, `b`/`a` are `(n, 3)` stage coefficients (`a0 = 1`),
/// `z` is the `(n, 2)` lfilter state, updated in place. `tap[k]` is stage k's input minus its output, as float32.
/// The time-major tile of `cascade_into`: samples per tile. Writing `tap[k * T + t]` straight from the sample loop put
/// every one of the n stores of a sample on its own cache line (stride T); a tile keeps the n stores of a sample
/// contiguous and is copied out channel by channel. The arithmetic is unchanged, only where the result is kept.
const CASCADE_TILE: usize = 1024;

pub fn cascade_into(y: &[f64], b: &[f64], a: &[f64], z: &mut [f64], n: usize, tap: &mut [f32]) {
    let t_len = y.len();
    let mut tile = vec![0.0f32; CASCADE_TILE * n];
    let mut t0 = 0usize;
    while t0 < t_len {
        let m = CASCADE_TILE.min(t_len - t0);
        for (i, &x0) in y[t0..t0 + m].iter().enumerate() {
            let mut v = x0;
            let row = &mut tile[i * n..i * n + n];
            for k in 0..n {
                let (b0, b1, b2) = (b[k * 3], b[k * 3 + 1], b[k * 3 + 2]);
                let (a1, a2) = (a[k * 3 + 1], a[k * 3 + 2]);
                let z0 = z[k * 2];
                let z1 = z[k * 2 + 1];
                let out = z0 + b0 * v;
                z[k * 2] = (z1 + v * b1) - out * a1;
                z[k * 2 + 1] = v * b2 - out * a2;
                row[k] = (v - out) as f32;
                v = out;
            }
        }
        for k in 0..n {
            let dst = &mut tap[k * t_len + t0..k * t_len + t0 + m];
            for (i, d) in dst.iter_mut().enumerate() {
                *d = tile[i * n + k];
            }
        }
        t0 += m;
    }
}

/// Parameters of the hair-cell chain that are the same for every channel.
pub struct HairCell<'a> {
    pub block: usize,
    pub decimate: usize,
    pub agc_up: f64,
    pub thr: f64,
    pub sat: f64,
    pub c0: f64,
    pub ad_fast: f64,
    pub ad_slow: f64,
    pub ihc_sos: &'a [f64],
    pub aa_sos: &'a [f64],
}

/// One `sosfilt` step over all sections, state `zi` laid out `(sections, 2)`.
#[inline(always)]
fn sos_step(sos: &[f64], zi: &mut [f64], x: f64) -> f64 {
    let mut cur = x;
    let sections = sos.len() / 6;
    for s in 0..sections {
        let c = &sos[s * 6..s * 6 + 6];
        let nw = c[0] * cur + zi[s * 2];
        zi[s * 2] = c[1] * cur - c[4] * nw + zi[s * 2 + 1];
        zi[s * 2 + 1] = c[2] * cur - c[5] * nw;
        cur = nw;
    }
    cur
}

/// A one-pole `lfilter([1 - a], [1, -a])` step from DF2T state `z` (= `a * previous output`).
#[inline(always)]
fn pole_step(a: f64, z: &mut f64, x: f64) -> f64 {
    let b0 = 1.0 - a;
    let a1 = -a;
    let out = *z + b0 * x;
    *z = x * 0.0 - out * a1;
    out
}

/// One channel's state through the hair-cell chain.
struct Lane<'a> {
    tap: &'a [f32],
    gain: &'a [f64],
    zg: f64,
    zf: f64,
    zs: f64,
    g_last: f64,
    f_last: f64,
    s_last: f64,
    z_ihc: &'a mut [f64],
    z_aa: &'a mut [f64],
    nap: &'a mut [f32],
    depth: &'a mut [f32],
}

/// The hair-cell chain of a group of channels over one chunk. Each channel's arithmetic is exactly the serial
/// Python order; the channels of a group only advance sample by sample together.
#[allow(clippy::too_many_arguments)]
pub fn hair_cell_group(p: &HairCell, taps: &[&[f32]], gains: &[&[f64]], last_gain: &mut [f64], z_ihc: &mut [f64],
                       z_fast: &mut [f64], z_slow: &mut [f64], z_aa: &mut [f64], nap: &mut [f32], depth: &mut [f32]) {
    let lanes_n = taps.len();
    let (s_ihc, s_aa) = (p.ihc_sos.len() / 6 * 2, p.aa_sos.len() / 6 * 2);
    let t_len = taps.first().map_or(0, |t| t.len());
    let out_len = t_len / p.decimate;
    let mut lanes: Vec<Lane> = Vec::with_capacity(lanes_n);
    let mut zi_it = z_ihc.chunks_mut(s_ihc);
    let mut za_it = z_aa.chunks_mut(s_aa);
    let mut nap_it = nap.chunks_mut(out_len);
    let mut dep_it = depth.chunks_mut(out_len);
    for c in 0..lanes_n {
        lanes.push(Lane {
            tap: taps[c],
            gain: gains[c],
            zg: last_gain[c] * p.agc_up,
            zf: p.ad_fast * z_fast[c],
            zs: p.ad_slow * z_slow[c],
            g_last: last_gain[c],
            f_last: z_fast[c],
            s_last: z_slow[c],
            z_ihc: zi_it.next().unwrap(),
            z_aa: za_it.next().unwrap(),
            nap: nap_it.next().unwrap(),
            depth: dep_it.next().unwrap(),
        });
    }
    let (bsz, d) = (p.block, p.decimate);
    let mut t = 0usize;
    let mut phase = 0usize; // t % d
    let mut o = 0usize; // t / d
    for blk in 0..t_len / bsz {
        for _ in 0..bsz {
            phase += 1;
            let emit = phase == d;
            for l in lanes.iter_mut() {
                let g = pole_step(p.agc_up, &mut l.zg, l.gain[blk]);
                l.g_last = g;
                let mut v = (l.tap[t] as f64) * g;
                v -= p.thr;
                if !(v >= 0.0) {
                    v = if v.is_nan() { v } else { 0.0 };
                }
                v = v / (v + p.sat);
                v = sos_step(p.ihc_sos, l.z_ihc, v);
                let m = pole_step(p.ad_fast, &mut l.zf, v);
                l.f_last = m;
                v = v / (p.c0 + m);
                let m = pole_step(p.ad_slow, &mut l.zs, v);
                l.s_last = m;
                let dep = m / (p.c0 + m);
                v = v / (p.c0 + m);
                v = sos_step(p.aa_sos, l.z_aa, v);
                if emit {
                    l.nap[o] = v as f32;
                    l.depth[o] = dep as f32;
                }
            }
            if emit {
                phase = 0;
                o += 1;
            }
            t += 1;
        }
    }
    for (c, l) in lanes.iter().enumerate() {
        last_gain[c] = l.g_last;
        z_fast[c] = l.f_last;
        z_slow[c] = l.s_last;
    }
}

/// Channels advanced together by one thread in `ear_hair_cell_f64`. Groups of 2 to 12 were measured on a 4-core
/// machine (Dec 2026) and were all slower than 1: the chain is bound by its four divisions, not by latency.
const LANES: usize = 1;

fn check_sos(sos: &PyReadonlyArray2<'_, f64>, what: &str) -> PyResult<Vec<f64>> {
    let sh = sos.shape();
    if sh[1] != 6 {
        return Err(PyValueError::new_err(format!("{what} must be (sections, 6)")));
    }
    Ok(sos.as_array().iter().copied().collect())
}

/// `(tap (n, T) float32)` for the middle-ear output `y`; `z` `(n, 2)` is updated in place.
#[pyfunction]
pub fn ear_cascade_f64<'py>(
    py: Python<'py>,
    y: PyReadonlyArray1<'py, f64>,
    b: PyReadonlyArray2<'py, f64>,
    a: PyReadonlyArray2<'py, f64>,
    mut z: PyReadwriteArray2<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let n = b.shape()[0];
    if b.shape()[1] != 3 || a.shape() != [n, 3] || z.shape() != [n, 2] {
        return Err(PyValueError::new_err("ear_cascade_f64: b, a must be (n, 3) and z (n, 2)"));
    }
    let yv: Vec<f64> = y.as_array().iter().copied().collect();
    let bv: Vec<f64> = b.as_array().iter().copied().collect();
    let av: Vec<f64> = a.as_array().iter().copied().collect();
    let mut zv: Vec<f64> = z.as_array().iter().copied().collect();
    let t_len = yv.len();
    let mut tap = vec![0.0f32; n * t_len];
    py.allow_threads(|| cascade_into(&yv, &bv, &av, &mut zv, n, &mut tap));
    for (dst, src) in z.as_array_mut().iter_mut().zip(zv.iter()) {
        *dst = *src;
    }
    let arr = PyArray1::from_vec_bound(py, tap);
    arr.reshape([n, t_len])
}

/// `(nap, depth)` `(n, T / decimate)` float32 from `tap` `(n, T)` and the per-block `gain` `(n, T / block)`.
/// The per-channel states are updated in place: `last_gain (n)`, `z_ihc (n, 2 * S_ihc)`, `z_fast (n)`,
/// `z_slow (n)`, `z_aa (n, 2 * S_aa)`. Channels run in parallel; each channel's arithmetic is serial.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn ear_hair_cell_f64<'py>(
    py: Python<'py>,
    tap: PyReadonlyArray2<'py, f32>,
    gain: PyReadonlyArray2<'py, f64>,
    block: usize,
    decimate: usize,
    agc_up: f64,
    thr: f64,
    sat: f64,
    c0: f64,
    ad_fast: f64,
    ad_slow: f64,
    ihc_sos: PyReadonlyArray2<'py, f64>,
    aa_sos: PyReadonlyArray2<'py, f64>,
    mut last_gain: PyReadwriteArray1<'py, f64>,
    mut z_ihc: PyReadwriteArray2<'py, f64>,
    mut z_fast: PyReadwriteArray1<'py, f64>,
    mut z_slow: PyReadwriteArray1<'py, f64>,
    mut z_aa: PyReadwriteArray2<'py, f64>,
) -> PyResult<(Bound<'py, PyArray2<f32>>, Bound<'py, PyArray2<f32>>)> {
    let (n, t_len) = (tap.shape()[0], tap.shape()[1]);
    if block == 0 || decimate == 0 || t_len % block != 0 || t_len % decimate != 0 {
        return Err(PyValueError::new_err("ear_hair_cell_f64: T must be a whole number of blocks and decimation steps"));
    }
    let nb = t_len / block;
    let ihc = check_sos(&ihc_sos, "ihc_sos")?;
    let aa = check_sos(&aa_sos, "aa_sos")?;
    let (s_ihc, s_aa) = (ihc.len() / 6, aa.len() / 6);
    if gain.shape() != [n, nb] || last_gain.len() != n || z_fast.len() != n || z_slow.len() != n
        || z_ihc.shape() != [n, 2 * s_ihc] || z_aa.shape() != [n, 2 * s_aa] {
        return Err(PyValueError::new_err("ear_hair_cell_f64: state or gain shape does not match the channels"));
    }
    let tapv: Vec<f32> = tap.as_array().iter().copied().collect();
    let gv: Vec<f64> = gain.as_array().iter().copied().collect();
    let mut lg: Vec<f64> = last_gain.as_array().to_vec();
    let mut zi: Vec<f64> = z_ihc.as_array().iter().copied().collect();
    let mut zf: Vec<f64> = z_fast.as_array().to_vec();
    let mut zs: Vec<f64> = z_slow.as_array().to_vec();
    let mut za: Vec<f64> = z_aa.as_array().iter().copied().collect();
    let out_len = t_len / decimate;
    let mut nap = vec![0.0f32; n * out_len];
    let mut dep = vec![0.0f32; n * out_len];
    let p = HairCell { block, decimate, agc_up, thr, sat, c0, ad_fast, ad_slow, ihc_sos: &ihc, aa_sos: &aa };
    let taps: Vec<&[f32]> = tapv.chunks(t_len).collect();
    let gains: Vec<&[f64]> = gv.chunks(nb).collect();
    py.allow_threads(|| {
        nap.par_chunks_mut(out_len * LANES)
            .zip(dep.par_chunks_mut(out_len * LANES))
            .zip(lg.par_chunks_mut(LANES))
            .zip(zi.par_chunks_mut(2 * s_ihc * LANES))
            .zip(zf.par_chunks_mut(LANES))
            .zip(zs.par_chunks_mut(LANES))
            .zip(za.par_chunks_mut(2 * s_aa * LANES))
            .enumerate()
            .for_each(|(g, ((((((nap_g, dep_g), lg_g), zi_g), zf_g), zs_g), za_g))| {
                let c0 = g * LANES;
                let c1 = c0 + lg_g.len();
                hair_cell_group(&p, &taps[c0..c1], &gains[c0..c1], lg_g, zi_g, zf_g, zs_g, za_g, nap_g, dep_g);
            });
    });
    for (dst, src) in last_gain.as_array_mut().iter_mut().zip(lg.iter()) { *dst = *src; }
    for (dst, src) in z_ihc.as_array_mut().iter_mut().zip(zi.iter()) { *dst = *src; }
    for (dst, src) in z_fast.as_array_mut().iter_mut().zip(zf.iter()) { *dst = *src; }
    for (dst, src) in z_slow.as_array_mut().iter_mut().zip(zs.iter()) { *dst = *src; }
    for (dst, src) in z_aa.as_array_mut().iter_mut().zip(za.iter()) { *dst = *src; }
    let nap_a = PyArray1::from_vec_bound(py, nap).reshape([n, out_len])?;
    let dep_a = PyArray1::from_vec_bound(py, dep).reshape([n, out_len])?;
    Ok((nap_a, dep_a))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cascade_tap_is_input_minus_output() {
        // one stage with b = [1, 0, 0], a = [1, 0, 0] passes the input: the tap is zero
        let y = vec![0.5, -0.25, 1.0];
        let (b, a) = (vec![1.0, 0.0, 0.0], vec![1.0, 0.0, 0.0]);
        let mut z = vec![0.0; 2];
        let mut tap = vec![1.0f32; 3];
        cascade_into(&y, &b, &a, &mut z, 1, &mut tap);
        assert!(tap.iter().all(|&v| v == 0.0));
    }

    #[test]
    fn pole_step_settles_to_its_input() {
        let mut z = 0.0;
        let mut y = 0.0;
        for _ in 0..2000 {
            y = pole_step(0.99, &mut z, 1.0);
        }
        assert!((y - 1.0).abs() < 1e-6);
    }
}

//! Stochastic ray tracing with diffuse rain for `room_engine.tracer`: the energy a room returns to a listener, per band
//! and per time bin, for any convex room.
//!
//! Every decision is Python's (`scripts/room_engine/tracer.py`): the planes, each face's absorption and scattering
//! per band, the air's attenuation, the listener sphere, the ray count and the seed. This walks the rays.
//!
//! A ray leaves the source in a uniformly random direction carrying 1/N of the energy in every band. At each wall it
//! loses `alpha` and then:
//!   * the scattered share `s` of what is left is "rained" straight to the listener as a Lambert source on the wall:
//!     the fraction entering a sphere of radius R at distance r is cos(theta) R^2 / r^2 (Schroeder 2011, Heinz 1993);
//!   * the ray goes on, diffusely (cosine-weighted) with probability mean(s), otherwise as a mirror.
//! A segment that passes through the listener sphere counts as a specular arrival, with only the specular share of
//! its energy (`(1 - s_b) / (1 - mean s)` on a specular bounce, nothing after a diffuse one: the rain already
//! delivered that energy), so the two estimates add without counting any energy twice.
//!
//! Rays run in parallel (rayon); each ray has its own xorshift stream derived from (seed, ray index), so the result
//! does not depend on the thread count. Faces with `1 - alpha > 1` (a surreal room that gives energy back) are
//! allowed: the caller caps the gain, the walk stops at `max_time_s` either way.

use numpy::{PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

struct Rng(u64);

impl Rng {
    fn new(seed: u64, idx: u64) -> Rng {
        // splitmix64 of (seed, idx): independent, well-mixed streams per ray
        let mut z = seed.wrapping_add(0x9E37_79B9_7F4A_7C15u64.wrapping_mul(idx.wrapping_add(1)));
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        Rng((z ^ (z >> 31)) | 1)
    }
    fn next_f64(&mut self) -> f64 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.0 = x;
        (x >> 11) as f64 * (1.0 / (1u64 << 53) as f64)
    }
}

#[inline]
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn sphere_dir(r: &mut Rng) -> [f64; 3] {
    let z = 2.0 * r.next_f64() - 1.0;
    let phi = 2.0 * std::f64::consts::PI * r.next_f64();
    let s = (1.0 - z * z).max(0.0).sqrt();
    [s * phi.cos(), s * phi.sin(), z]
}

/// Cosine-weighted direction about the inward normal `n`.
fn lambert_dir(r: &mut Rng, n: [f64; 3]) -> [f64; 3] {
    let u1 = r.next_f64();
    let u2 = r.next_f64();
    let rad = u1.sqrt();
    let phi = 2.0 * std::f64::consts::PI * u2;
    let (lx, ly, lz) = (rad * phi.cos(), rad * phi.sin(), (1.0 - u1).max(0.0).sqrt());
    // orthonormal basis around n
    let a = if n[0].abs() < 0.9 { [1.0, 0.0, 0.0] } else { [0.0, 1.0, 0.0] };
    let mut t = [n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0]];
    let tl = dot(t, t).sqrt();
    t = [t[0] / tl, t[1] / tl, t[2] / tl];
    let b = [n[1] * t[2] - n[2] * t[1], n[2] * t[0] - n[0] * t[2], n[0] * t[1] - n[1] * t[0]];
    [
        lx * t[0] + ly * b[0] + lz * n[0],
        lx * t[1] + ly * b[1] + lz * n[1],
        lx * t[2] + ly * b[2] + lz * n[2],
    ]
}

pub struct Scene<'a> {
    pub planes: &'a [[f64; 4]], // inward normal (unit) and offset: inside means n.p + d >= 0
    pub refl: &'a [f64],        // F x B energy reflectance 1 - alpha
    pub scat: &'a [f64],        // F x B scattering coefficient
    pub air: &'a [f64],         // B power attenuation, nepers per metre
    pub dirs: &'a [[f64; 3]],   // D unit directions for the directional histogram
    pub nb: usize,
    pub src: [f64; 3],
    pub rcv: [f64; 3],
    pub radius: f64,
    pub c: f64,
    pub bin_s: f64,
    pub nbins: usize,
    pub dir_from_s: f64,
}

struct Acc {
    hist: Vec<f64>, // B x T
    dirh: Vec<f64>, // D x B
}

impl Scene<'_> {
    fn add(&self, acc: &mut Acc, dist: f64, e: &[f64], w: &[f64], arrive: [f64; 3]) {
        let t = dist / self.c;
        let bin = (t / self.bin_s) as usize;
        if bin >= self.nbins {
            return;
        }
        let mut best = 0usize;
        let mut bd = f64::NEG_INFINITY;
        if t >= self.dir_from_s {
            for (i, d) in self.dirs.iter().enumerate() {
                let v = dot(*d, arrive);
                if v > bd {
                    bd = v;
                    best = i;
                }
            }
        }
        for b in 0..self.nb {
            let v = e[b] * w[b] * (-self.air[b] * dist).exp();
            acc.hist[b * self.nbins + bin] += v;
            if t >= self.dir_from_s && !self.dirs.is_empty() {
                acc.dirh[best * self.nb + b] += v;
            }
        }
    }

    fn trace(&self, ray: u64, seed: u64, max_dist: f64, acc: &mut Acc) {
        let nb = self.nb;
        let mut rng = Rng::new(seed, ray);
        let mut pos = self.src;
        let mut dir = sphere_dir(&mut rng);
        let mut e = vec![1.0f64; nb];
        let mut w = vec![0.0f64; nb]; // specular weight of the current segment (0 for the direct sound: the ISM owns it)
        let mut rain = vec![0.0f64; nb];
        let mut travelled = 0.0f64;
        let r2 = self.radius * self.radius;
        for _bounce in 0..100_000 {
            // nearest wall ahead
            let mut tmin = f64::INFINITY;
            let mut face = usize::MAX;
            for (i, p) in self.planes.iter().enumerate() {
                let dn = p[0] * dir[0] + p[1] * dir[1] + p[2] * dir[2];
                if dn < -1e-12 {
                    let dist = p[0] * pos[0] + p[1] * pos[1] + p[2] * pos[2] + p[3];
                    let t = dist.max(0.0) / -dn;
                    if t < tmin {
                        tmin = t;
                        face = i;
                    }
                }
            }
            if face == usize::MAX || !tmin.is_finite() {
                return; // escaped through a numerical gap: the energy is lost, as through an open face
            }
            // specular arrival: does this segment pass through the listener sphere?
            if w.iter().any(|&x| x > 0.0) {
                let oc = [self.rcv[0] - pos[0], self.rcv[1] - pos[1], self.rcv[2] - pos[2]];
                let tc = dot(oc, dir);
                if tc > 0.0 && tc < tmin {
                    let d2 = dot(oc, oc) - tc * tc;
                    if d2 < r2 {
                        let arrive = [-dir[0], -dir[1], -dir[2]];
                        self.add(acc, travelled + tc, &e, &w, arrive);
                    }
                }
            }
            travelled += tmin;
            if travelled > max_dist {
                return;
            }
            let hit = [pos[0] + dir[0] * tmin, pos[1] + dir[1] * tmin, pos[2] + dir[2] * tmin];
            let p = self.planes[face];
            let n = [p[0], p[1], p[2]];
            let rf = &self.refl[face * nb..(face + 1) * nb];
            let sc = &self.scat[face * nb..(face + 1) * nb];
            let mut smean = 0.0;
            let mut emax = 0.0f64;
            for b in 0..nb {
                e[b] *= rf[b];
                smean += sc[b];
                emax = emax.max(e[b] * (-self.air[b] * travelled).exp());
            }
            smean /= nb as f64;
            if emax < 1e-12 {
                return;
            }
            // diffuse rain: the scattered share goes straight to the listener as a Lambert radiator
            let to = [self.rcv[0] - hit[0], self.rcv[1] - hit[1], self.rcv[2] - hit[2]];
            let r = dot(to, to).sqrt().max(self.radius);
            let cos_out = dot(n, to) / r;
            if cos_out > 0.0 && smean > 0.0 {
                let frac = (cos_out * r2 / (r * r)).min(1.0);
                for b in 0..nb {
                    rain[b] = sc[b] * frac;
                }
                let arrive = [-to[0] / r, -to[1] / r, -to[2] / r];
                self.add(acc, travelled + r, &e, &rain, arrive);
            }
            // the ray goes on
            if rng.next_f64() < smean {
                dir = lambert_dir(&mut rng, n);
                for b in 0..nb {
                    w[b] = 0.0;
                }
            } else {
                let k = 2.0 * dot(dir, n);
                dir = [dir[0] - k * n[0], dir[1] - k * n[1], dir[2] - k * n[2]];
                let keep = (1.0 - smean).max(1e-9);
                for b in 0..nb {
                    w[b] = (1.0 - sc[b]).max(0.0) / keep;
                }
            }
            // a hair off the wall, so the next search does not find the same plane at t = 0
            pos = [hit[0] + n[0] * 1e-9, hit[1] + n[1] * 1e-9, hit[2] + n[2] * 1e-9];
        }
    }
}

/// Returns (hist [B, T], dirh [D, B]); both are energies relative to the source's total, summed over rays.
pub fn raytrace(scene: &Scene, n_rays: usize, seed: u64, max_time_s: f64) -> (Vec<f64>, Vec<f64>) {
    let nb = scene.nb;
    let nd = scene.dirs.len();
    let max_dist = max_time_s * scene.c;
    let chunk = 256usize;
    let n_chunks = (n_rays + chunk - 1) / chunk;
    let parts: Vec<Acc> = (0..n_chunks)
        .into_par_iter()
        .map(|ci| {
            let mut acc = Acc { hist: vec![0.0; nb * scene.nbins], dirh: vec![0.0; nd * nb] };
            let lo = ci * chunk;
            let hi = (lo + chunk).min(n_rays);
            for ray in lo..hi {
                scene.trace(ray as u64, seed, max_dist, &mut acc);
            }
            acc
        })
        .collect();
    // reduce in chunk order: the sum does not depend on how rayon scheduled the chunks
    let mut hist = vec![0.0; nb * scene.nbins];
    let mut dirh = vec![0.0; nd * nb];
    for p in parts {
        for (a, b) in hist.iter_mut().zip(p.hist.iter()) {
            *a += *b;
        }
        for (a, b) in dirh.iter_mut().zip(p.dirh.iter()) {
            *a += *b;
        }
    }
    let inv = 1.0 / n_rays.max(1) as f64;
    hist.iter_mut().for_each(|v| *v *= inv);
    dirh.iter_mut().for_each(|v| *v *= inv);
    (hist, dirh)
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn room_raytrace_f64<'py>(
    py: Python<'py>,
    planes: PyReadonlyArray2<'py, f64>,
    refl: PyReadonlyArray2<'py, f64>,
    scat: PyReadonlyArray2<'py, f64>,
    air: PyReadonlyArray1<'py, f64>,
    dirs: PyReadonlyArray2<'py, f64>,
    src: PyReadonlyArray1<'py, f64>,
    rcv: PyReadonlyArray1<'py, f64>,
    radius: f64,
    c: f64,
    n_rays: usize,
    max_time_s: f64,
    bin_s: f64,
    dir_from_s: f64,
    seed: u64,
) -> PyResult<(Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<f64>>)> {
    let f = planes.shape()[0];
    if planes.shape()[1] != 4 || f == 0 {
        return Err(PyValueError::new_err("room_raytrace_f64: planes must be [F, 4] = nx, ny, nz, d"));
    }
    let nb = air.shape()[0];
    if refl.shape() != [f, nb] || scat.shape() != [f, nb] {
        return Err(PyValueError::new_err("room_raytrace_f64: refl and scat must be [F, B] with B = len(air)"));
    }
    if dirs.shape()[1] != 3 {
        return Err(PyValueError::new_err("room_raytrace_f64: dirs must be [D, 3]"));
    }
    if !(c > 0.0 && bin_s > 0.0 && max_time_s > 0.0 && radius > 0.0) {
        return Err(PyValueError::new_err("room_raytrace_f64: c, bin_s, max_time_s and radius must be positive"));
    }
    let pl: Vec<[f64; 4]> = planes.as_array().rows().into_iter().map(|r| [r[0], r[1], r[2], r[3]]).collect();
    let rf: Vec<f64> = refl.as_array().iter().copied().collect();
    let sc: Vec<f64> = scat.as_array().iter().copied().collect();
    let ai: Vec<f64> = air.as_array().iter().copied().collect();
    let dv: Vec<[f64; 3]> = dirs.as_array().rows().into_iter().map(|r| [r[0], r[1], r[2]]).collect();
    let s = src.as_array();
    let r = rcv.as_array();
    let nbins = (max_time_s / bin_s).ceil() as usize + 1;
    let (hist, dirh) = py.allow_threads(|| {
        let scene = Scene {
            planes: &pl,
            refl: &rf,
            scat: &sc,
            air: &ai,
            dirs: &dv,
            nb,
            src: [s[0], s[1], s[2]],
            rcv: [r[0], r[1], r[2]],
            radius,
            c,
            bin_s,
            nbins,
            dir_from_s,
        };
        raytrace(&scene, n_rays, seed, max_time_s)
    });
    let h = numpy::ndarray::Array2::from_shape_vec((nb, nbins), hist).map_err(|e| PyValueError::new_err(e.to_string()))?;
    let d = numpy::ndarray::Array2::from_shape_vec((dv.len(), nb), dirh).map_err(|e| PyValueError::new_err(e.to_string()))?;
    Ok((PyArray2::from_owned_array_bound(py, h), PyArray2::from_owned_array_bound(py, d)))
}

/// Borish image sources for a convex room: every valid image up to `max_order` bounces.
///
/// Returns (positions [K, 3], faces [K, max_order] with -1 padding, listener-first bounce order reversed to
/// source-first, cos_incidence [K, max_order]: the cosine at each bounce in the same order as `faces`). The test for
/// validity is the one `room_engine/ism.py` documents: mirror only into faces the parent lies in front of, then trace
/// back from the listener and require every crossing to land inside its face's polygon.
pub fn ism_images(planes: &[[f64; 4]], src: [f64; 3], lis: [f64; 3], max_order: usize, tol: f64)
                  -> (Vec<[f64; 3]>, Vec<Vec<i64>>, Vec<Vec<f64>>) {
    let nf = planes.len();
    let mut out_p = Vec::new();
    let mut out_f = Vec::new();
    let mut out_c = Vec::new();
    let mut level: Vec<([f64; 3], Vec<usize>)> = vec![(src, Vec::new())];
    for _order in 1..=max_order {
        // expand in parallel over parents; each parent yields its children in face order, so output order is fixed
        let next: Vec<Vec<([f64; 3], Vec<usize>, Option<Vec<f64>>)>> = level
            .par_iter()
            .map(|(p, seq)| {
                let mut kids = Vec::new();
                for f in 0..nf {
                    if seq.last() == Some(&f) {
                        continue;
                    }
                    let pl = planes[f];
                    let s = pl[0] * p[0] + pl[1] * p[1] + pl[2] * p[2] + pl[3];
                    if s < 0.0 {
                        continue;
                    }
                    let q = [p[0] - 2.0 * s * pl[0], p[1] - 2.0 * s * pl[1], p[2] - 2.0 * s * pl[2]];
                    let mut sq = seq.clone();
                    sq.push(f);
                    let cos = backtrace(planes, lis, q, &sq, tol);
                    kids.push((q, sq, cos));
                }
                kids
            })
            .collect();
        let mut new_level = Vec::new();
        for kids in next {
            for (q, sq, cos) in kids {
                if let Some(c) = cos {
                    out_p.push(q);
                    out_f.push(sq.iter().map(|&x| x as i64).collect());
                    out_c.push(c);
                }
                new_level.push((q, sq));
            }
        }
        if new_level.is_empty() {
            break;
        }
        level = new_level;
    }
    (out_p, out_f, out_c)
}

/// The cosines of incidence along a valid path (in `seq` order: first bounce from the source first), or None.
fn backtrace(planes: &[[f64; 4]], lis: [f64; 3], img: [f64; 3], seq: &[usize], tol: f64) -> Option<Vec<f64>> {
    let mut a = lis;
    let mut target = img;
    let mut cos_rev = Vec::with_capacity(seq.len());
    for &f in seq.iter().rev() {
        let pl = planes[f];
        let n = [pl[0], pl[1], pl[2]];
        let v = [target[0] - a[0], target[1] - a[1], target[2] - a[2]];
        let dn = dot(v, n);
        if dn >= -1e-12 {
            return None;
        }
        let t = -(dot(a, n) + pl[3]) / dn;
        if !(t > 1e-9 && t < 1.0 + 1e-9) {
            return None;
        }
        let hit = [a[0] + t * v[0], a[1] + t * v[1], a[2] + t * v[2]];
        for (g, q) in planes.iter().enumerate() {
            if g != f && q[0] * hit[0] + q[1] * hit[1] + q[2] * hit[2] + q[3] < -tol {
                return None;
            }
        }
        let l = dot(v, v).sqrt().max(1e-12);
        cos_rev.push((dn / l).abs());
        let s = dot(target, n) + pl[3];
        target = [target[0] - 2.0 * s * n[0], target[1] - 2.0 * s * n[1], target[2] - 2.0 * s * n[2]];
        a = hit;
    }
    cos_rev.reverse();
    Some(cos_rev)
}

#[pyfunction]
pub fn room_ism_f64<'py>(
    py: Python<'py>,
    planes: PyReadonlyArray2<'py, f64>,
    src: PyReadonlyArray1<'py, f64>,
    lis: PyReadonlyArray1<'py, f64>,
    max_order: usize,
    tol: f64,
) -> PyResult<(Bound<'py, PyArray2<f64>>, Bound<'py, PyArray2<i64>>, Bound<'py, PyArray2<f64>>)> {
    if planes.shape()[1] != 4 {
        return Err(PyValueError::new_err("room_ism_f64: planes must be [F, 4]"));
    }
    let pl: Vec<[f64; 4]> = planes.as_array().rows().into_iter().map(|r| [r[0], r[1], r[2], r[3]]).collect();
    let s = src.as_array();
    let l = lis.as_array();
    let (s3, l3) = ([s[0], s[1], s[2]], [l[0], l[1], l[2]]);
    let mo = max_order.max(1);
    let (p, f, c) = py.allow_threads(|| ism_images(&pl, s3, l3, mo, tol));
    let k = p.len();
    let mut pa = numpy::ndarray::Array2::<f64>::zeros((k, 3));
    let mut fa = numpy::ndarray::Array2::<i64>::from_elem((k, mo), -1);
    let mut ca = numpy::ndarray::Array2::<f64>::zeros((k, mo));
    for i in 0..k {
        for j in 0..3 {
            pa[[i, j]] = p[i][j];
        }
        for (j, (&ff, &cc)) in f[i].iter().zip(c[i].iter()).enumerate() {
            fa[[i, j]] = ff;
            ca[[i, j]] = cc;
        }
    }
    Ok((PyArray2::from_owned_array_bound(py, pa), PyArray2::from_owned_array_bound(py, fa),
        PyArray2::from_owned_array_bound(py, ca)))
}

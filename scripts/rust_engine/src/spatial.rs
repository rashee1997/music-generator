//! Python bindings for `spatial_core`, the spatial DSP the browser preview shares.
//!
//! Each binding checks shapes, copies into the crate's own layout, releases the GIL and runs the kernel; the
//! settings all come from Python (presets, `spatial_hrtf`, `spatial_engine`). Arrays follow the engine's
//! conventions: signals are `(samples, channels)` float32, SH channels in ACN order with N3D weights.

use numpy::{
    PyArray1, PyArray2, PyArray3, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyReadonlyArray3,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;
use spatial_core::{ambidyn, analysis, conv, decor, dvf, hrtf, sh};

fn err(msg: impl Into<String>) -> PyErr {
    PyValueError::new_err(msg.into())
}

/// Real-SH rotation matrix `((N+1)^2, (N+1)^2)` for yaw/pitch/roll in radians, the same matrix as
/// `spatial_hrtf.sph.sh_rotation_matrix(order, yaw, pitch, roll, 'real')`.
#[pyfunction]
pub fn sh_rotation<'py>(py: Python<'py>, order: usize, yaw: f64, pitch: f64, roll: f64) -> PyResult<Bound<'py, PyArray2<f64>>> {
    if order > 15 {
        return Err(err("sh_rotation: order above 15"));
    }
    let k = sh::count(order);
    let mut out = vec![0.0f64; k * k];
    sh::rotation(order, &sh::euler(yaw, pitch, roll), &mut out);
    PyArray1::from_vec_bound(py, out).reshape([k, k])
}

/// Max-rE order weights `(order + 1,)`.
#[pyfunction]
pub fn max_re_weights<'py>(py: Python<'py>, order: usize) -> Bound<'py, PyArray1<f64>> {
    PyArray1::from_vec_bound(py, sh::max_re_weights(order))
}

/// Partitioned convolution of `(n, ins)` through `(outs, ins, taps)` filters in blocks of `block`
/// samples, returning `(n, outs)`: the browser preview's binaural decode, run offline for parity checks.
#[pyfunction]
pub fn partitioned_convolve<'py>(
    py: Python<'py>,
    signal: PyReadonlyArray2<'py, f32>,
    filters: PyReadonlyArray3<'py, f32>,
    block: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (n, ins) = (signal.shape()[0], signal.shape()[1]);
    let (outs, fin, taps) = (filters.shape()[0], filters.shape()[1], filters.shape()[2]);
    if fin != ins {
        return Err(err(format!("partitioned_convolve: {ins} signal channels but filters for {fin}")));
    }
    if !block.is_power_of_two() {
        return Err(err(format!("partitioned_convolve: block {block} is not a power of two")));
    }
    let x = signal.as_slice()?;
    let h = filters.as_slice()?;
    let out = py.allow_threads(|| {
        let mut pc = conv::PartitionedConv::new(block, taps.max(1), ins, outs);
        pc.set_filters(h, taps);
        let mut y = vec![0.0f32; n * outs];
        let mut inb = vec![0.0f32; ins * block];
        let mut outb = vec![0.0f32; outs * block];
        let mut t0 = 0;
        while t0 < n {
            let m = block.min(n - t0);
            inb.fill(0.0);
            for t in 0..m {
                for c in 0..ins {
                    inb[c * block + t] = x[(t0 + t) * ins + c];
                }
            }
            pc.process(&inb, &mut outb);
            for t in 0..m {
                for o in 0..outs {
                    y[(t0 + t) * outs + o] = outb[o * block + t];
                }
            }
            t0 += block;
        }
        y
    });
    PyArray1::from_vec_bound(py, out).reshape([n, outs])
}

/// All-pass decorrelation of `(n, channels)` with the transient ducker; see `spatial_core::decor`.
#[pyfunction]
#[pyo3(signature = (signal, sr, seed, sections=8, f_lo=200.0, f_hi=12000.0, amount=1.0, duck_ratio=4.0,
                    fast_attack_s=0.0005, fast_release_s=0.015, slow_s=0.08, duck_release_s=0.05))]
#[allow(clippy::too_many_arguments)]
pub fn decorrelate<'py>(
    py: Python<'py>,
    signal: PyReadonlyArray2<'py, f32>,
    sr: f64,
    seed: u64,
    sections: usize,
    f_lo: f64,
    f_hi: f64,
    amount: f64,
    duck_ratio: f64,
    fast_attack_s: f64,
    fast_release_s: f64,
    slow_s: f64,
    duck_release_s: f64,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (n, ch) = (signal.shape()[0], signal.shape()[1]);
    if !(sr > 0.0) || sections == 0 || !(f_lo > 0.0 && f_hi > f_lo) {
        return Err(err("decorrelate: needs sr > 0, at least one section and 0 < f_lo < f_hi"));
    }
    let x = signal.as_slice()?;
    let p = decor::DecorParams {
        sections, f_lo, f_hi, seed, amount, duck_ratio, fast_attack_s, fast_release_s, slow_s, duck_release_s,
    };
    let out = py.allow_threads(|| {
        // channels are independent: one decorrelator per channel, in parallel, each seeded by its index
        let cols: Vec<Vec<f32>> = (0..ch)
            .into_par_iter()
            .map(|c| {
                let mut d = decor::Decorrelator::new(ch, sr, p);
                let mut col: Vec<f32> = (0..n).map(|t| x[t * ch + c]).collect();
                d.process_channel(c, &mut col);
                col
            })
            .collect();
        let mut y = vec![0.0f32; n * ch];
        for (c, col) in cols.iter().enumerate() {
            for t in 0..n {
                y[t * ch + c] = col[t];
            }
        }
        y
    });
    PyArray1::from_vec_bound(py, out).reshape([n, ch])
}

/// Multiband dynamics on a whole field `(n, K)`: `crossovers` (Hz, ascending) and `bands` `(B, 6)` rows of
/// (threshold dB, ratio, knee dB, attack s, release s, makeup dB). Returns the processed field and the gain
/// reduction trace `(frames, B)` in dB, one row per `trace_hop` samples.
#[pyfunction]
pub fn ambi_dynamics<'py>(
    py: Python<'py>,
    field: PyReadonlyArray2<'py, f32>,
    sr: f64,
    crossovers: PyReadonlyArray1<'py, f64>,
    bands: PyReadonlyArray2<'py, f64>,
    trace_hop: usize,
) -> PyResult<(Bound<'py, PyArray2<f32>>, Bound<'py, PyArray2<f32>>)> {
    let (n, k) = (field.shape()[0], field.shape()[1]);
    let xo = crossovers.as_slice()?.to_vec();
    if bands.shape()[1] != 6 || bands.shape()[0] != xo.len() + 1 {
        return Err(err(format!("ambi_dynamics: bands must be ({}, 6), got {:?}", xo.len() + 1, bands.shape())));
    }
    if xo.windows(2).any(|w| w[0] >= w[1]) || xo.iter().any(|f| !(*f > 0.0 && *f < sr / 2.0)) {
        return Err(err("ambi_dynamics: crossovers must ascend inside (0, sr/2)"));
    }
    let b = bands.as_slice()?;
    let params: Vec<ambidyn::BandParams> = b
        .chunks(6)
        .map(|r| ambidyn::BandParams {
            threshold_db: r[0],
            ratio: r[1],
            knee_db: r[2],
            attack_s: r[3],
            release_s: r[4],
            makeup_db: r[5],
        })
        .collect();
    let mut data = field.as_slice()?.to_vec();
    let nb = params.len();
    let trace = py.allow_threads(|| {
        let mut d = ambidyn::AmbiDynamics::new(k, sr, &xo, &params, trace_hop);
        let mut trace = Vec::new();
        d.process(&mut data, n, &mut trace);
        trace
    });
    let frames = trace.len() / nb;
    Ok((PyArray1::from_vec_bound(py, data).reshape([n, k])?, PyArray1::from_vec_bound(py, trace).reshape([frames, nb])?))
}

/// The DVF shelf `(dc_db, hf_db, fc_hz)` for one ear at `distance_m`, `theta_deg` from the ear axis, relative
/// to `reference_m` (None = infinitely far; the engine's `nfc.max_m` for parity with the offline render).
#[pyfunction]
#[pyo3(signature = (distance_m, theta_deg, head_radius_m=dvf::HEAD_RADIUS_M, reference_m=None))]
pub fn dvf_shelf(distance_m: f64, theta_deg: f64, head_radius_m: f64, reference_m: Option<f64>) -> PyResult<(f64, f64, f64)> {
    if !(distance_m > 0.0 && head_radius_m > 0.0) || reference_m.is_some_and(|r| r <= 0.0) {
        return Err(err("dvf_shelf: distance, head radius and reference must be positive"));
    }
    let s = dvf::shelf(distance_m, theta_deg, head_radius_m, reference_m);
    Ok((s.dc_db, s.hf_db, s.fc_hz))
}

/// The exact DVF magnitude in dB at each of `freqs_hz`, relative to `reference_m` (None = infinitely far).
#[pyfunction]
#[pyo3(signature = (distance_m, theta_deg, freqs_hz, head_radius_m=dvf::HEAD_RADIUS_M, reference_m=None))]
pub fn dvf_magnitude_db<'py>(
    py: Python<'py>,
    distance_m: f64,
    theta_deg: f64,
    freqs_hz: PyReadonlyArray1<'py, f64>,
    head_radius_m: f64,
    reference_m: Option<f64>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    if !(distance_m > 0.0 && head_radius_m > 0.0) || reference_m.is_some_and(|r| r <= 0.0) {
        return Err(err("dvf_magnitude_db: distance, head radius and reference must be positive"));
    }
    let f = freqs_hz.as_slice()?;
    let out: Vec<f64> =
        f.iter().map(|&v| dvf::magnitude_db(distance_m, theta_deg, v, head_radius_m, reference_m)).collect();
    Ok(PyArray1::from_vec_bound(py, out))
}

/// Near-field shelving of a mono signal `(n,)` to two ears `(n, 2)`, from per-hop tracks of distance (m)
/// and the angle (deg) between the source and each ear axis. Shelves are refitted only when the pose changes.
#[pyfunction]
#[pyo3(signature = (signal, sr, distance_m, theta_left_deg, theta_right_deg, hop, head_radius_m=dvf::HEAD_RADIUS_M,
                    reference_m=None))]
#[allow(clippy::too_many_arguments)]
pub fn dvf_filter<'py>(
    py: Python<'py>,
    signal: PyReadonlyArray1<'py, f32>,
    sr: f64,
    distance_m: PyReadonlyArray1<'py, f64>,
    theta_left_deg: PyReadonlyArray1<'py, f64>,
    theta_right_deg: PyReadonlyArray1<'py, f64>,
    hop: usize,
    head_radius_m: f64,
    reference_m: Option<f64>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let x = signal.as_slice()?;
    let (d, tl, tr) = (distance_m.as_slice()?, theta_left_deg.as_slice()?, theta_right_deg.as_slice()?);
    let n = x.len();
    let frames = if hop == 0 { 0 } else { n.div_ceil(hop) };
    if hop == 0 || d.len() < frames || tl.len() < frames || tr.len() < frames {
        return Err(err(format!("dvf_filter: hop must be > 0 and each track needs {frames} values")));
    }
    let out = py.allow_threads(|| {
        let mut y = vec![0.0f32; n * 2];
        let mut filt = [spatial_core::biquad::Biquad::default(); 2];
        let mut last: [Option<(f64, f64)>; 2] = [None, None];
        for f in 0..frames {
            for (ear, theta) in [tl[f], tr[f]].into_iter().enumerate() {
                let key = ((d[f] * 1000.0).round() / 1000.0, theta.round());
                if last[ear] != Some(key) {
                    let s = dvf::shelf(key.0, key.1, head_radius_m, reference_m);
                    filt[ear].c = s.coefs(sr);
                    last[ear] = Some(key);
                }
            }
            for t in f * hop..((f + 1) * hop).min(n) {
                let v = x[t] as f64;
                y[t * 2] = filt[0].tick(v) as f32;
                y[t * 2 + 1] = filt[1].tick(v) as f32;
            }
        }
        y
    });
    PyArray1::from_vec_bound(py, out).reshape([n, 2])
}

/// Direct-path HRTF rendering of a mono signal `(n,)` along a track of unit directions `(frames, 3)`
/// (x front, y left, z up; one per `hop` samples), with time-aligned HRIRs `(Q, 2, L)`, their onset delays
/// `(Q, 2)` in samples, the grid `(Q, 3)`, hull triangles `(T, 3)` and inverse vertex matrices `(T, 3, 3)`.
/// Returns `(n, 2)`, delayed by `spatial_core::hrtf::READ_LATENCY` samples.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn hrtf_render<'py>(
    py: Python<'py>,
    signal: PyReadonlyArray1<'py, f32>,
    hrir: PyReadonlyArray3<'py, f32>,
    delays: PyReadonlyArray2<'py, f32>,
    dirs: PyReadonlyArray2<'py, f32>,
    tri: PyReadonlyArray2<'py, i64>,
    inv: PyReadonlyArray3<'py, f32>,
    track: PyReadonlyArray2<'py, f32>,
    hop: usize,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    let (q, ears, taps) = (hrir.shape()[0], hrir.shape()[1], hrir.shape()[2]);
    if ears != 2 || dirs.shape() != [q, 3] || delays.shape() != [q, 2] {
        return Err(err("hrtf_render: hrir (Q, 2, L), delays (Q, 2) and dirs (Q, 3) must agree"));
    }
    let nt = tri.shape()[0];
    if tri.shape()[1] != 3 || inv.shape() != [nt, 3, 3] {
        return Err(err("hrtf_render: tri (T, 3) and inv (T, 3, 3) must agree"));
    }
    let x = signal.as_slice()?;
    let n = x.len();
    let frames = if hop == 0 { 0 } else { n.div_ceil(hop) };
    if hop == 0 || track.shape()[1] != 3 || track.shape()[0] < frames {
        return Err(err(format!("hrtf_render: hop must be > 0 and the track needs ({frames}, 3)")));
    }
    let mut tri_u = Vec::with_capacity(nt);
    for r in tri.as_slice()?.chunks(3) {
        if r.iter().any(|&v| v < 0) {
            return Err(err("hrtf_render: negative triangle index"));
        }
        tri_u.push([r[0] as u32, r[1] as u32, r[2] as u32]);
    }
    let inv_a: Vec<[f32; 9]> = inv.as_slice()?.chunks(9).map(|r| r.try_into().unwrap()).collect();
    let dirs_a: Vec<[f32; 3]> = dirs.as_slice()?.chunks(3).map(|r| [r[0], r[1], r[2]]).collect();
    let set = hrtf::HrtfSet::new(taps, hrir.as_slice()?.to_vec(), delays.as_slice()?.to_vec(), dirs_a, tri_u, inv_a)
        .map_err(err)?;
    let tr = track.as_slice()?;
    let out = py.allow_threads(|| {
        let mut v = hrtf::HrtfVoice::new(&set, hop);
        let mut l = vec![0.0f32; n];
        let mut r = vec![0.0f32; n];
        for f in 0..frames {
            let (a, b) = (f * hop, ((f + 1) * hop).min(n));
            let d = [tr[f * 3], tr[f * 3 + 1], tr[f * 3 + 2]];
            v.process(&set, d, &x[a..b], &mut l[a..b], &mut r[a..b]);
        }
        let mut y = vec![0.0f32; n * 2];
        for t in 0..n {
            y[t * 2] = l[t];
            y[t * 2 + 1] = r[t];
        }
        y
    });
    PyArray1::from_vec_bound(py, out).reshape([n, 2])
}

/// Power map and intensity direction of arrival of a field `(n, K)`: beam grid `(Q, K)`, band edges in Hz,
/// STFT window `win` and `hop`. Returns `maps (frames, bands, Q)` and `doa (frames, bands, 4)` =
/// (azimuth rad, elevation rad, diffuseness, energy) in the SH convention.
#[pyfunction]
pub fn field_power_map<'py>(
    py: Python<'py>,
    field: PyReadonlyArray2<'py, f32>,
    sr: f64,
    grid: PyReadonlyArray2<'py, f64>,
    edges_hz: PyReadonlyArray1<'py, f64>,
    win: usize,
    hop: usize,
) -> PyResult<(Bound<'py, PyArray3<f32>>, Bound<'py, PyArray3<f32>>)> {
    let (n, k) = (field.shape()[0], field.shape()[1]);
    if grid.shape()[1] != k {
        return Err(err(format!("field_power_map: grid has {} columns for {k} channels", grid.shape()[1])));
    }
    if hop == 0 {
        return Err(err("field_power_map: hop must be > 0"));
    }
    let x = field.as_slice()?;
    let g = grid.as_slice()?.to_vec();
    let edges = edges_hz.as_slice()?.to_vec();
    let probe = analysis::FieldAnalyser::new(k, sr, win, &edges, &g).map_err(err)?;
    let (nb, q) = (probe.bands(), probe.directions());
    let frames = if n <= win { 1 } else { (n - win).div_ceil(hop) + 1 };
    let (maps, doa) = py.allow_threads(|| {
        let mut maps = vec![0.0f32; frames * nb * q];
        let mut doa = vec![0.0f32; frames * nb * 4];
        maps.par_chunks_mut(nb * q)
            .zip(doa.par_chunks_mut(nb * 4))
            .enumerate()
            .with_min_len(8)
            .for_each_init(
                || (analysis::FieldAnalyser::new(k, sr, win, &edges, &g).unwrap(), vec![0.0f32; win * k]),
                |(an, buf), (f, (m, d))| {
                    let a = f * hop;
                    buf.fill(0.0);
                    let take = win.min(n.saturating_sub(a));
                    buf[..take * k].copy_from_slice(&x[a * k..(a + take) * k]);
                    an.frame(buf, m, d);
                },
            );
        (maps, doa)
    });
    Ok((
        PyArray1::from_vec_bound(py, maps).reshape([frames, nb, q])?,
        PyArray1::from_vec_bound(py, doa).reshape([frames, nb, 4])?,
    ))
}

pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(sh_rotation, m)?)?;
    m.add_function(wrap_pyfunction!(max_re_weights, m)?)?;
    m.add_function(wrap_pyfunction!(partitioned_convolve, m)?)?;
    m.add_function(wrap_pyfunction!(decorrelate, m)?)?;
    m.add_function(wrap_pyfunction!(ambi_dynamics, m)?)?;
    m.add_function(wrap_pyfunction!(dvf_shelf, m)?)?;
    m.add_function(wrap_pyfunction!(dvf_magnitude_db, m)?)?;
    m.add_function(wrap_pyfunction!(dvf_filter, m)?)?;
    m.add_function(wrap_pyfunction!(hrtf_render, m)?)?;
    m.add_function(wrap_pyfunction!(field_power_map, m)?)?;
    Ok(())
}

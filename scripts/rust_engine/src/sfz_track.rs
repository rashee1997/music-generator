//! A whole SFZ track in Rust: `sfz_core::render` behind Python (`scripts/sfz_rs.py`).
//!
//! The plan (region selection, round robin, chokes, which samples load) runs with the GIL held, because a sample that
//! is not WAV is decoded by the Python callback. The voices then render on every core with the GIL released, in
//! chunks, and are added into the stem in plan order, so the result does not depend on the thread count.
//! Parsed patches and decoded samples stay cached between tracks (the sample cache is capped, see `CACHE_BYTES`).

use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

use numpy::{PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;
use rayon::prelude::*;

use sfz_core::parse::{parse, DiskText, Patch};
use sfz_core::render::{finish, place_at, plan_track, render_job, Cache, DynCurve};
use sfz_core::spec::read_spec;
use sfz_core::wav::{DiskSamples, Sample};

/// Decoded samples and their filtered copies kept alive between tracks (dropped together when over).
const CACHE_BYTES: usize = 1536 << 20;
const CHUNK: usize = 256;

fn cache() -> &'static Mutex<Cache> {
    static C: OnceLock<Mutex<Cache>> = OnceLock::new();
    C.get_or_init(|| Mutex::new(Cache::new(CACHE_BYTES)))
}

fn patches() -> &'static Mutex<HashMap<(String, u64, u64), std::sync::Arc<Patch>>> {
    static P: OnceLock<Mutex<HashMap<(String, u64, u64), std::sync::Arc<Patch>>>> = OnceLock::new();
    P.get_or_init(|| Mutex::new(HashMap::new()))
}

fn load_patch(path: &str) -> Result<std::sync::Arc<Patch>, String> {
    let meta = std::fs::metadata(path).map_err(|e| format!("{path}: {e}"))?;
    let mtime = meta
        .modified()
        .ok()
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map(|d| d.as_nanos() as u64)
        .unwrap_or(0);
    let key = (path.to_string(), mtime, meta.len());
    if let Some(p) = patches().lock().unwrap().get(&key) {
        return Ok(p.clone());
    }
    let p = std::sync::Arc::new(parse(&mut DiskText, path, None)?);
    let mut m = patches().lock().unwrap();
    if m.len() > 64 {
        m.clear();
    }
    m.insert(key, p.clone());
    Ok(p)
}

/// Drop the cached samples and patches (`sfz_rs.clear_cache`).
#[pyfunction]
pub fn sfz_clear_cache() {
    cache().lock().unwrap().clear();
    patches().lock().unwrap().clear();
}

/// The track as a float32 [n, 2] stem and a dict of counters. `spec` is the JSON of `sfz_core::spec`, `dyn_vals` the
/// track's dynamics curve every `dyn_hop` frames from 0 (empty: none), `rand` the round-robin draws in note order,
/// `loader(path) -> (float32 [n, ch], fs, (loop_start, loop_end) | None)` decodes what is not WAV.
#[pyfunction]
#[pyo3(signature = (sfz_path, spec, dyn_hop, dyn_vals, rand, loader=None))]
pub fn sfz_render_track<'py>(
    py: Python<'py>,
    sfz_path: String,
    spec: &str,
    dyn_hop: usize,
    dyn_vals: PyReadonlyArray1<'py, f64>,
    rand: PyReadonlyArray1<'py, f64>,
    loader: Option<PyObject>,
) -> PyResult<(Bound<'py, PyArray2<f32>>, Bound<'py, PyDict>)> {
    let err = |e: String| PyValueError::new_err(e);
    let patch = load_patch(&sfz_path).map_err(err)?;
    let (mut params, events) = read_spec(spec).map_err(err)?;
    params.rand_stream = rand.as_slice()?.to_vec();
    let dynv = DynCurve { hop: dyn_hop, vals: dyn_vals.as_slice()?.to_vec() };

    let mut decode_other = |path: &str| -> Result<Sample, String> {
        let f = loader.as_ref().ok_or("no decoder for this sample")?;
        let got = f.call1(py, (path,)).map_err(|e| e.to_string())?;
        let (arr, fs, lp): (PyReadonlyArray2<f32>, f64, Option<(usize, usize)>) = got.extract(py).map_err(|e| e.to_string())?;
        let ch = arr.shape()[1];
        let v = arr.as_array();
        let flat: Vec<f32> = v.iter().copied().collect();
        Sample::from_interleaved(&flat, ch, fs, lp)
    };
    let mut src = DiskSamples { other: if loader.is_some() { Some(&mut decode_other) } else { None } };
    let mut guard = cache().lock().unwrap();
    guard.trim();
    let plan = plan_track(&patch, &events, &params, &dynv, &mut src, &mut guard).map_err(err)?;
    drop(guard);

    let n = plan.n;
    let out = py.allow_threads(|| {
        let mut out = vec![0f32; n * 2];
        for chunk in plan.jobs.chunks(CHUNK) {
            let ys: Vec<Vec<f32>> = chunk.par_iter().map(|j| render_job((&events, &params, &dynv, &patch), j)).collect();
            for (j, y) in chunk.iter().zip(ys) {
                place_at(&mut out, n, j.at, params.sr, &y);
            }
        }
        finish(&mut out, &params);
        out
    });
    let arr = numpy::ndarray::Array2::from_shape_vec((n, 2), out).map_err(|e| err(e.to_string()))?;
    let stats = PyDict::new_bound(py);
    for (k, v) in &plan.stats {
        stats.set_item(k, v)?;
    }
    // A0 opcode report: opcodes this patch carries that the engine does not play.
    for (k, v) in &patch.unread {
        stats.set_item(format!("unread:{k}"), v)?;
    }
    Ok((PyArray2::from_owned_array_bound(py, arr), stats))
}

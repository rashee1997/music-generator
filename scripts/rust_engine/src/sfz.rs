//! One SFZ voice, rendered in Rust: the per-note DSP of `scripts/sfz_py.py::_render_voice`.
//!
//! `sfz_py.py` decides *what* plays (the `.sfz` parse, region selection, round robin, keyswitches, crossfades,
//! chokes): that logic is library-agnostic and cheap. What costs is turning one region into audio: the read
//! positions (loop, glide, reverse, release), the amp envelope, the four-point cubic read and the region's
//! filters. Profiling the jaguar_vsco stems put 97% of the SFZ stage inside that function, 63% of it in the
//! per-note filters, which the Python path applies through a padded FFT.
//!
//! Everything up to the filters reproduces the numpy code operation for operation (same f64 positions, same f32
//! cubic arithmetic, `np.interp` and `np.linspace` semantics), so a voice with no filter is bit-identical. The
//! filters run the biquad's difference equation (transposed direct form II, f64) instead of multiplying by its
//! frequency response in a padded FFT: the same filter without the FFT's circular wrap, at O(n) instead of
//! O(n log n). The GIL is released for the whole voice, so stems rendered on several threads really run in parallel.

use numpy::{PyArray2, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub use sfz_core::voice::{render_voice, VoicePlan};

/// Python entry: see `sfz_py._render_voice_rs` for the argument meanings.
#[pyfunction]
#[pyo3(signature = (src, start, stop, step, n_hold, n_rel, looping, ls, le, reverse, n_glide, glide_cents, env, sr, end_fade, gain, biquads, pan, dyn_env=None, pitcheg=None, block_gain=None))]
#[allow(clippy::too_many_arguments)]
pub fn sfz_voice_f32<'py>(
    py: Python<'py>,
    src: PyReadonlyArray2<'py, f32>,
    start: usize,
    stop: usize,
    step: f64,
    n_hold: usize,
    n_rel: usize,
    looping: bool,
    ls: usize,
    le: usize,
    reverse: bool,
    n_glide: usize,
    glide_cents: f64,
    env: [f64; 9],
    sr: f64,
    end_fade: usize,
    gain: f32,
    biquads: Vec<[f64; 5]>,
    pan: [f32; 2],
    dyn_env: Option<Vec<[f64; 9]>>,
    pitcheg: Option<Vec<f64>>,
    block_gain: Option<Vec<f64>>,
) -> PyResult<Bound<'py, PyArray2<f32>>> {
    if src.shape()[1] != 2 {
        return Err(PyValueError::new_err("sfz_voice_f32: the sample must be stereo [n, 2]"));
    }
    if src.shape()[0] == 0 {
        return Err(PyValueError::new_err("sfz_voice_f32: the sample is empty"));
    }
    if n_hold == 0 || stop == 0 || stop <= start || stop > src.shape()[0] {
        return Err(PyValueError::new_err("sfz_voice_f32: empty hold or a sample window outside the sample"));
    }
    if looping && le < ls {
        return Err(PyValueError::new_err("sfz_voice_f32: a looping voice needs loop_end >= loop_start"));
    }
    let view = src.as_array();
    let data = view
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("sfz_voice_f32: sample is not C-contiguous"))?;
    let plan = VoicePlan {
        start, stop, step, n_hold, n_rel, looping, ls, le, reverse, n_glide, glide_cents, env,
        dyn_env: dyn_env.unwrap_or_default(), pitcheg: pitcheg.unwrap_or_default(),
        block_gain: block_gain.unwrap_or_default(), sr, end_fade, gain,
        biquads, dyn_filter: None, pan,
    };
    let y = py.allow_threads(|| render_voice(data, &plan));
    let m = y.len() / 2;
    let arr = numpy::ndarray::Array2::from_shape_vec((m, 2), y)
        .map_err(|e| PyValueError::new_err(format!("sfz_voice_f32: {e}")))?;
    Ok(PyArray2::from_owned_array_bound(py, arr))
}


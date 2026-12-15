//! Singing-voice source kernels (`vocal_engine/source.py`).
//!
//! Unlike `voice.rs` (recorded-voice repair gains), these synthesize the voiced
//! source. Every kernel is a pure, allocation-light `f64` port of a Python
//! reference, with the Python/twin fallback in `vocal_engine/_rust_ops.py`.
//! Python keeps all decisions, tables and RNG; this only runs per-sample math.

use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

const PI: f64 = std::f64::consts::PI;

/// Glottal waveshaper for one phase `phi` in [0, 1) (`source.pulse`).
///
/// `oq` open quotient, `sq` speed quotient, `closure` final closure fraction.
/// Scalar so the array kernel and the unit test share one exact definition.
#[inline]
pub fn pulse_sample(phi: f64, oq: f64, sq: f64, closure: f64) -> f64 {
    let oq = oq.clamp(0.05, 0.98);
    let sq = sq.clamp(0.3, 6.0);
    let closure = closure.clamp(0.0, 1.0);
    let tp = oq * sq / (1.0 + sq);
    let tn = (oq - tp).max(1e-3);
    let ph = phi.clamp(0.0, 1.0);

    if ph < tp {
        // opening rise: 0 -> 1
        let x = (ph / tp).clamp(0.0, 1.0);
        0.5 * (1.0 - (PI * x).cos())
    } else if ph < oq {
        // closing fall toward the closed phase
        let x = ((ph - tp) / tn).clamp(0.0, 1.0);
        let one_minus_closure = 1.0 - closure;
        one_minus_closure * (0.5 * PI * x).cos()
            + closure * 0.5 * (1.0 + (PI * x).cos())
    } else {
        0.0
    }
}

/// Vectorized glottal pulse. `phi` is the phase track (any range; wrapped into
/// [0,1) like the Python `np.where(phi < tp ...)` on a per-cycle phase). The
/// caller passes a wrapped phase; this kernel does not modulo, matching the
/// Python contract where `pulse` receives a single-cycle phase.
pub fn glottal_pulse_into(phi: &[f64], oq: f64, sq: f64, closure: f64, out: &mut [f64]) {
    for (i, &p) in phi.iter().enumerate() {
        out[i] = pulse_sample(p, oq, sq, closure);
    }
}

#[pyfunction]
pub fn glottal_pulse_f64<'py>(
    py: Python<'py>,
    phi: PyReadonlyArray1<'py, f64>,
    oq: f64,
    sq: f64,
    closure: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let pv = phi.as_array();
    let ps = pv
        .as_slice()
        .ok_or_else(|| PyValueError::new_err("glottal_pulse: phi must be contiguous"))?;
    let arr = PyArray1::<f64>::zeros_bound(py, [ps.len()], false);
    if !ps.is_empty() {
        let mut rw = arr.try_readwrite()?;
        let out = rw
            .as_slice_mut()
            .map_err(|_| PyValueError::new_err("glottal_pulse: output not contiguous"))?;
        py.allow_threads(|| glottal_pulse_into(ps, oq, sq, closure, out));
    }
    Ok(arr)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pulse_is_zero_in_closed_phase_and_peaks_near_rise() {
        // oq=0.6, sq=2 -> tp = 0.6*2/3 = 0.4, tn = 0.2
        let oq = 0.6;
        // closed phase phi >= oq -> 0
        assert_eq!(pulse_sample(0.9, oq, 2.0, 0.0), 0.0);
        assert_eq!(pulse_sample(0.61, oq, 2.0, 0.0), 0.0);
        // start at 0
        assert!(pulse_sample(0.0, oq, 2.0, 0.0).abs() < 1e-12);
        // rise end at tp ~ 1
        let at_tp = pulse_sample(0.4, oq, 2.0, 0.0);
        assert!((at_tp - 1.0).abs() < 1e-9, "at tp: {at_tp}");
        // opening is monotonic non-decreasing
        let mut prev = -1.0;
        for k in 0..=20 {
            let v = pulse_sample(0.4 * k as f64 / 20.0, oq, 2.0, 0.0);
            assert!(v + 1e-12 >= prev, "rise not monotonic at {k}");
            prev = v;
        }
    }

    #[test]
    fn closure_blends_the_fall() {
        // With closure=1 the fall stays non-negative and ends near 0.5*(1+cos(pi))=0 at oq.
        let v = pulse_sample(0.59, 0.6, 2.0, 1.0);
        assert!((0.0..=1.0).contains(&v), "closure fall out of range: {v}");
    }

    #[test]
    fn array_kernel_matches_scalar() {
        let phi = [0.0, 0.1, 0.4, 0.5, 0.7];
        let mut out = [0.0; 5];
        glottal_pulse_into(&phi, 0.6, 2.0, 0.1, &mut out);
        for i in 0..phi.len() {
            assert!((out[i] - pulse_sample(phi[i], 0.6, 2.0, 0.1)).abs() < 1e-15);
        }
    }
}

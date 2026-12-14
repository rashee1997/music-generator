//! Modular DSP Grid ("The Grid") flat-instruction VM.
//!
//! Python topologically sorts the node graph into flat opcode arrays; Rust executes the per-sample loop
//! with zero heap allocations inside the sample loop.
//! Opcodes:
//!   0: IN       -> regs[dst] = input[i]
//!   1: CONST    -> regs[dst] = p0
//!   2: OSC_SIN  -> phase += 2*pi*freq/sr; regs[dst] = sin(phase)  (freq = p0 + regs[a] * p1)
//!   3: OSC_SAW  -> phase = (phase + freq/sr) % 1; regs[dst] = 2*phase - 1
//!   4: SVF_LP   -> Cytomic SVF low-pass on regs[a], fc = clamp(p0 + regs[b]*2000, 20, 0.45*sr), k = p1
//!   5: ADD      -> regs[dst] = regs[a] + regs[b]
//!   6: MUL      -> regs[dst] = regs[a] * regs[b]
//!   7: MIX      -> regs[dst] = regs[a] * (1 - p0) + regs[b] * p0
//!   8: TANH     -> regs[dst] = (regs[a] * p0).tanh()
//!   9: Z1_READ  -> regs[dst] = z1_state[a]
//!  10: Z1_WRITE -> z1_state[dst] = regs[a]
//!  11: OUT      -> output[i] = regs[a]

use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

pub fn eval_grid(
    ops: &[u8],
    dsts: &[usize],
    arg_a: &[usize],
    arg_b: &[usize],
    p0: &[f64],
    p1: &[f64],
    n_regs: usize,
    input: &[f64],
    sr: f64,
) -> Vec<f64> {
    let n = input.len();
    let m = ops.len();
    let mut regs = vec![0.0f64; n_regs.max(1)];
    let mut phases = vec![0.0f64; m];
    let mut svf_ic1 = vec![0.0f64; m];
    let mut svf_ic2 = vec![0.0f64; m];
    let mut z1 = vec![0.0f64; n_regs.max(1)];
    let mut out = vec![0.0f64; n];
    let nyq = 0.45 * sr;

    for i in 0..n {
        let mut y_sample = 0.0f64;
        for pc in 0..m {
            let op = ops[pc];
            let d = dsts[pc].min(regs.len() - 1);
            let a = arg_a[pc].min(regs.len() - 1);
            let b = arg_b[pc].min(regs.len() - 1);
            match op {
                0 => regs[d] = input[i],
                1 => regs[d] = p0[pc],
                2 => {
                    let freq = (p0[pc] + regs[a] * p1[pc]).clamp(0.01, nyq);
                    phases[pc] = (phases[pc] + 2.0 * std::f64::consts::PI * freq / sr) % (2.0 * std::f64::consts::PI);
                    regs[d] = phases[pc].sin();
                }
                3 => {
                    let freq = (p0[pc] + regs[a] * p1[pc]).clamp(0.01, nyq);
                    phases[pc] = (phases[pc] + freq / sr) % 1.0;
                    regs[d] = 2.0 * phases[pc] - 1.0;
                }
                4 => {
                    let fc = (p0[pc] + regs[b] * 2000.0).clamp(20.0, nyq);
                    let g = (std::f64::consts::PI * fc / sr).tan();
                    let k = p1[pc].clamp(0.1, 2.0);
                    let a1 = 1.0 / (1.0 + g * (g + k));
                    let a2 = g * a1;
                    let a3 = g * a2;
                    let v0 = regs[a];
                    let v3 = v0 - svf_ic2[pc];
                    let v1 = a1 * svf_ic1[pc] + a2 * v3;
                    let v2 = svf_ic2[pc] + a2 * svf_ic1[pc] + a3 * v3;
                    svf_ic1[pc] = 2.0 * v1 - svf_ic1[pc];
                    svf_ic2[pc] = 2.0 * v2 - svf_ic2[pc];
                    if svf_ic1[pc].abs() < 1e-300 { svf_ic1[pc] = 0.0; }
                    if svf_ic2[pc].abs() < 1e-300 { svf_ic2[pc] = 0.0; }
                    regs[d] = v2;
                }
                5 => regs[d] = regs[a] + regs[b],
                6 => regs[d] = regs[a] * regs[b],
                7 => {
                    let mix = p0[pc].clamp(0.0, 1.0);
                    regs[d] = regs[a] * (1.0 - mix) + regs[b] * mix;
                }
                8 => regs[d] = (regs[a] * p0[pc]).tanh(),
                9 => regs[d] = z1[a],
                10 => z1[d] = regs[a],
                11 => y_sample = regs[a],
                _ => {}
            }
        }
        out[i] = y_sample;
    }
    out
}

#[pyfunction]
#[pyo3(signature = (ops, dsts, arg_a, arg_b, p0, p1, n_regs, input, sr=44100.0))]
#[allow(clippy::too_many_arguments)]
pub fn grid_eval_f64<'py>(
    py: Python<'py>,
    ops: Vec<u8>,
    dsts: Vec<usize>,
    arg_a: Vec<usize>,
    arg_b: Vec<usize>,
    p0: Vec<f64>,
    p1: Vec<f64>,
    n_regs: usize,
    input: PyReadonlyArray1<'py, f64>,
    sr: f64,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let m = ops.len();
    if dsts.len() != m || arg_a.len() != m || arg_b.len() != m || p0.len() != m || p1.len() != m {
        return Err(PyValueError::new_err("grid_eval_f64: instruction array lengths must match"));
    }
    let inp = input.as_slice().map_err(|_| PyValueError::new_err("grid_eval_f64: input not contiguous"))?.to_vec();
    let y = py.allow_threads(|| eval_grid(&ops, &dsts, &arg_a, &arg_b, &p0, &p1, n_regs, &inp, sr));
    Ok(PyArray1::from_vec_bound(py, y))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grid_osc_into_svf_lp_produces_bounded_audio() {
        // 0: osc_saw 220 Hz -> reg 0
        // 1: svf_lp fc=800, k=1.0 on reg 0 -> reg 1
        // 2: out reg 1
        let ops = [3u8, 4, 11];
        let dsts = [0usize, 1, 0];
        let a = [0usize, 0, 1];
        let b = [0usize, 0, 0];
        let p0 = [220.0, 800.0, 0.0];
        let p1 = [0.0, 1.0, 0.0];
        let inp = vec![0.0; 2048];
        let y = eval_grid(&ops, &dsts, &a, &b, &p0, &p1, 2, &inp, 44100.0);
        let peak = y.iter().map(|v| v.abs()).fold(0.0f64, f64::max);
        assert!(peak > 0.2 && peak < 1.5, "unexpected peak {peak}");
    }
}

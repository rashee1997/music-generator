//! One SFZ voice: read positions (loop, glide, reverse, release), amp envelope, four-point cubic read, gain,
//! the region's biquads and pan. Moved here from `musicgen_dsp_rs::sfz` so the native engine, the whole-track
//! renderer (`render`) and the browser preview share it.
//!
//! Everything up to the filters reproduces `sfz_py._render_voice`'s numpy code operation for operation (same f64
//! positions, same f32 cubic arithmetic, `np.interp` and `np.linspace` semantics), so a voice with no filter is
//! bit-identical. The filters run the biquad's difference equation (transposed direct form II, f64).

/// Everything `_render_voice` decides before it touches audio.
#[derive(Clone, Debug)]
pub struct VoicePlan {
    pub start: usize,
    pub stop: usize,
    pub step: f64,
    pub n_hold: usize,
    pub n_rel: usize,
    pub looping: bool,
    pub ls: usize,
    pub le: usize,
    pub reverse: bool,
    pub n_glide: usize,
    pub glide_cents: f64,
    /// A3 amp envelope params: [delay, hold, attack, decay (seconds), sustain (0..100), start (0..100),
    /// attack_shape, decay_shape, release_shape] (0 shape is linear, positive slow start, negative fast start)
    pub env: [f64; 9],
    /// A3 `ampeg_dynamic=1`: one `env` per 32-sample block (the CC terms re-read as the note plays);
    /// empty when the envelope is static (the note-on values in `env`)
    pub dyn_env: Vec<[f64; 9]>,
    /// A3 `pitcheg`: one read-rate multiplier per 32-sample block (2^(cents/1200), and A4's pitch LFO
    /// cents folded into the same multipliers); empty when none
    pub pitcheg: Vec<f64>,
    /// A4: one gain multiplier per 32-sample block from `amplfo_depth` (dB) and `lfoN_volume` (dB) +
    /// `lfoN_amplitude` (percent); empty when the region has no volume/amplitude LFO
    pub block_gain: Vec<f64>,
    pub sr: f64,
    pub end_fade: usize,
    pub gain: f32,
    /// biquads (b0, b1, b2, a1, a2), applied in order
    pub biquads: Vec<[f64; 5]>,
    /// a controller-driven filter (A1): its coefficients change over the note, so `render.rs` applies it after
    /// `render_voice` (which then skips the pan); None when every filter is static
    pub dyn_filter: Option<Box<DynFilter>>,
    pub pan: [f32; 2],
}

/// One filter stage whose cutoff (and resonance) moves with controllers: the static cutoff before the controller
/// terms, and the CC maps from the region (`cutoff_onccN` cents at 127, `resonance_onccN` dB at 127).
#[derive(Clone, Debug, Default)]
pub struct FilterStage {
    pub kind: String,
    pub base_fc: f64,
    pub res_db: f64,
    pub gain_db: f64,
    pub cents_cc: Vec<(u32, f64)>,
    pub res_cc: Vec<(u32, f64)>,
}

/// A4: one EQ band that moves: the note's base params after the velocity terms, the LFO-supplied additive
/// params per 32-sample block, and the band's state (carried in `apply_dyn_filter`'s state array).
#[derive(Clone, Debug, Default)]
pub struct EqDynBand {
    pub kind: String,
    pub base_freq: f64,
    pub base_bw: f64,
    pub base_gain: f64,
    /// the band's controller terms (cents-style: opcode value times CC/127, read per block)
    pub freq_cc: Vec<(u32, f64)>,
    pub gain_cc: Vec<(u32, f64)>,
    pub bw_cc: Vec<(u32, f64)>,
    /// per-block `(freq, bw, gain)` additions from `lfoN_eqNGain/Freq/Bw` targets
    pub lfo: Vec<[f64; 3]>,
}

/// The A1 dynamic filter chain: filter 1 and filter 2 stages, then the static `post` sections (sub_hp).
#[derive(Clone, Debug, Default)]
pub struct DynFilter {
    pub stages: Vec<FilterStage>,
    pub post: Vec<[f64; 5]>,
    /// A3: the filter envelope on the cutoff (None when the region has no `fileg` opcodes)
    pub fileg: Option<Box<FilegEnv>>,
    /// A4: the EQ bands (None when the region has no `eqN` opcodes and no `lfoN_eq...` targets)
    pub eq: Option<Vec<EqDynBand>>,
    /// A4: LFO additive cutoff/resonance mods per 32-sample block (`fillfo` in cents, `lfoN_cutoff`/
    /// `lfoN_cutoff2` in cents, `lfoN_resonance`/`lfoN_resonance2` in dB); empty when none
    pub cut_lfo: Vec<f64>,
    pub cut2_lfo: Vec<f64>,
    pub res_lfo: Vec<f64>,
    pub res2_lfo: Vec<f64>,
}

/// A3: the filter envelope (`render.rs::apply_dyn_filter` evaluates `env_value` per 32-sample block and adds
/// `value * depth` cents to every stage's cutoff; the release follows the note's own release).
#[derive(Clone, Debug, Default)]
pub struct FilegEnv {
    /// envelope params `[delay, hold, attack, decay, sustain, start, attack_shape, decay_shape, release_shape]`
    /// with the velocity terms resolved, before the `_onccN` terms
    pub base: [f64; 9],
    pub delay_cc: Vec<(u32, f64)>,
    pub attack_cc: Vec<(u32, f64)>,
    pub hold_cc: Vec<(u32, f64)>,
    pub decay_cc: Vec<(u32, f64)>,
    pub sustain_cc: Vec<(u32, f64)>,
    pub start_cc: Vec<(u32, f64)>,
    pub depth_cc: Vec<(u32, f64)>,
    /// `fileg_dynamic=1`: the CC terms are re-read per block; otherwise they are frozen at note-on
    pub live: bool,
    /// static depth: `fileg_depth + fileg_vel2depth * vel / 127`
    pub depth: f64,
    /// the filter envelope's own release time (seconds), resolved with its velocity and CC terms
    pub rel_s: f64,
    pub n_hold: usize,
    pub n_rel: usize,
}

#[cfg(test)]
/// `np.interp(x, xp, yp)` for increasing `xp` (duplicates allowed), the numpy formula.
fn interp(x: f64, xp: &[f64], yp: &[f64]) -> f64 {
    let n = xp.len();
    if x.is_nan() {
        return x;
    }
    if x >= xp[n - 1] {
        return yp[n - 1];
    }
    if x < xp[0] {
        return yp[0];
    }
    // last j with xp[j] <= x (binary search, as numpy)
    let mut lo = 0usize;
    let mut hi = n - 1;
    while hi - lo > 1 {
        let mid = (lo + hi) / 2;
        if xp[mid] <= x {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    let j = lo;
    if x == xp[j] {
        return yp[j];
    }
    let slope = (yp[j + 1] - yp[j]) / (xp[j + 1] - xp[j]);
    let r = slope * (x - xp[j]) + yp[j];
    if r.is_nan() {
        let r2 = slope * (x - xp[j + 1]) + yp[j + 1];
        if r2.is_nan() && yp[j] == yp[j + 1] {
            return yp[j];
        }
        return r2;
    }
    r
}

/// `np.linspace(a, b, n)` element i (endpoint included, last element exactly b).
#[inline]
pub fn linspace_at(a: f64, b: f64, n: usize, i: usize) -> f64 {
    if n == 1 {
        return a;
    }
    if i == n - 1 {
        return b;
    }
    let step = (b - a) / ((n - 1) as f64);
    (i as f64) * step + a
}

pub fn read_positions(p: &VoicePlan) -> (Vec<f64>, Option<usize>) {
    let start = p.start as f64;
    let stop1 = (p.stop - 1) as f64;
    let (ls, le) = (p.ls as f64, p.le as f64);
    let span = (p.le.saturating_sub(p.ls) + 1) as f64;
    let mult = |i: usize| -> f64 {
        if p.pitcheg.is_empty() { 1.0 } else { p.pitcheg[(i / 32).min(p.pitcheg.len() - 1)] }
    };
    let mut idx: Vec<f64> = Vec::with_capacity(p.n_hold + p.n_rel);
    if p.n_glide > 0 {
        // a per-sample rate ramped from glide_cents off pitch to on pitch, then the constant rate; idx is its running sum
        let mut acc = 0.0f64;
        for i in 0..p.n_hold {
            idx.push(start + acc);
            let s = if i < p.n_glide {
                let ramp = p.glide_cents * (1.0 - (i as f64) / (p.n_glide as f64));
                p.step * 2f64.powf(ramp / 1200.0)
            } else {
                p.step
            };
            acc += s * mult(i);
        }
    } else if p.pitcheg.is_empty() {
        for i in 0..p.n_hold {
            idx.push(start + p.step * (i as f64));
        }
    } else {
        // A3 pitcheg: the read rate moves per 32-sample block, so the position is a running sum
        let mut acc = 0.0f64;
        for i in 0..p.n_hold {
            idx.push(start + acc);
            acc += p.step * mult(i);
        }
    }
    if p.reverse {
        for v in idx.iter_mut() {
            *v = stop1 - (*v - start);
        }
    }
    let mut ran_out: Option<usize> = None;
    if p.looping {
        for v in idx.iter_mut() {
            if *v > le {
                *v = ls + (*v - ls).rem_euclid(span);
            }
        }
    } else {
        if !p.reverse {
            ran_out = idx.iter().position(|&v| v > stop1);
        }
        for v in idx.iter_mut() {
            if *v > stop1 {
                *v = stop1;
            }
        }
    }
    if p.n_rel > 0 {
        let last = *idx.last().unwrap();
        // A3 pitcheg: the release read advances with the pitcheg multipliers of its blocks (running sum)
        let rel_step: Vec<f64> = if p.pitcheg.is_empty() {
            Vec::new()
        } else {
            (0..p.n_rel).map(|k| {
                let j = p.n_hold + k;
                (k as f64 + 1.0) * p.step * mult(j)
            }).collect()
        };
        if p.looping {
            for k in 1..=p.n_rel {
                // np.mod is non-negative for a positive divisor: a note released before it reached the loop start
                // wraps into the loop, as the Python voice does (Rust's `%` would keep the sign)
                let adv = if rel_step.is_empty() { p.step * (k as f64) } else { rel_step[k - 1] };
                idx.push(ls + ((last - ls) + adv).rem_euclid(span));
            }
        } else if p.reverse {
            for k in 1..=p.n_rel {
                let adv = if rel_step.is_empty() { p.step * (k as f64) } else { rel_step[k - 1] };
                idx.push((last - adv).max(start));
            }
        } else {
            for k in 1..=p.n_rel {
                let adv = if rel_step.is_empty() { p.step * (k as f64) } else { rel_step[k - 1] };
                let v = last + adv;
                if ran_out.is_none() && v > stop1 {
                    ran_out = Some(p.n_hold + k - 1);
                }
                idx.push(v.min(stop1));
            }
        }
    }
    (idx, ran_out)
}

/// A3 segment bend: shape 0 is linear (`u`), positive is a slow start (`u^k`, `k = 2^(shape/4)`), negative a fast
/// start. `sfz_py._env_value` is the same formula.
pub fn env_bend(u: f64, shape: f64) -> f64 {
    if shape == 0.0 { u } else { u.powf(2f64.powf(shape / 4.0)) }
}

/// One envelope's level at `t` seconds from the note-on (0..1). `env` is the VoicePlan layout:
/// [delay, hold, attack, decay (seconds), sustain (%), start (%), attack_shape, decay_shape, release_shape].
/// The delay stage holds `start`; attack rises `start`->1; hold holds 1; decay falls 1->sustain.
pub fn env_value(env: &[f64; 9], t: f64) -> f64 {
    let [delay, hold, attack, decay, sustain, start, ashape, dshape, _] = *env;
    let d = delay.max(0.0);
    let h = hold.max(0.0);
    let a = attack.max(1e-6);
    let dec = decay.max(0.0);
    let sus = sustain.clamp(0.0, 100.0) / 100.0;
    let st = start.clamp(0.0, 100.0) / 100.0;
    if t < d {
        st
    } else if t < d + a {
        st + (1.0 - st) * env_bend((t - d) / a, ashape)
    } else if t < d + a + h {
        1.0
    } else if dec > 0.0 && t < d + a + h + dec {
        1.0 + (sus - 1.0) * env_bend((t - d - a - h) / dec, dshape)
    } else {
        sus
    }
}

pub fn gains(p: &VoicePlan, ran_out: Option<usize>) -> Vec<f64> {
    let mut g: Vec<f64> = Vec::with_capacity(p.n_hold + p.n_rel);
    let env_at = |i: usize| -> &[f64; 9] {
        if p.dyn_env.is_empty() {
            &p.env
        } else {
            &p.dyn_env[(i / 32).min(p.dyn_env.len() - 1)]
        }
    };
    for i in 0..p.n_hold {
        let t = (i as f64) / p.sr;
        g.push(env_value(env_at(i), t));
    }
    if p.n_rel > 0 {
        let g0 = g[p.n_hold - 1];
        let rshape = env_at(p.n_hold - 1)[8];
        for i in 0..p.n_rel {
            g.push(if rshape == 0.0 {
                linspace_at(g0, 0.0, p.n_rel, i)
            } else {
                g0 * (1.0 - env_bend(if p.n_rel > 1 { i as f64 / (p.n_rel - 1) as f64 } else { 1.0 }, rshape))
            });
        }
    }
    if let Some(r) = ran_out {
        let k = p.end_fade.max(2);
        let a0 = r.saturating_sub(k);
        let m = r - a0;
        for i in 0..m {
            g[a0 + i] *= linspace_at(1.0, 0.0, m, i);
        }
        for v in g[r..].iter_mut() {
            *v = 0.0;
        }
    }
    // A4 volume/amplitude LFOs: one multiplier per 32-sample block (the `block_gain` VoicePlan field)
    if !p.block_gain.is_empty() {
        for (i, v) in g.iter_mut().enumerate() {
            *v *= p.block_gain[(i / 32).min(p.block_gain.len() - 1)];
        }
    }
    g
}

/// Four-point cubic Hermite (Catmull-Rom) read, in f32 exactly as `sfz_py._cubic_read` computes it.
#[inline]
fn cubic(src: &[f32], n: usize, ch: usize, pos: f64) -> f32 {
    // positions are never negative (clamped to the sample window), so truncation is the floor; `f64::floor` is a
    // libm call on the x86-64 baseline (no SSE4.1 roundsd) and cost a third of the voice
    let fl = if pos >= 0.0 { (pos as i64) as f64 } else { pos.floor() };
    let i = fl as i64;
    let f = (pos - fl) as f32;
    let at = |k: i64| -> f32 {
        let j = k.clamp(0, n as i64 - 1) as usize;
        src[j * 2 + ch]
    };
    hermite(at(i - 1), at(i), at(i + 1), at(i + 2), f)
}

#[inline(always)]
fn hermite(x0: f32, x1: f32, x2: f32, x3: f32, f: f32) -> f32 {
    let c1 = 0.5f32 * (x2 - x0);
    let c2 = x0 - 2.5f32 * x1 + 2.0f32 * x2 - 0.5f32 * x3;
    let c3 = 0.5f32 * (x3 - x0) + 1.5f32 * (x1 - x2);
    ((c3 * f + c2) * f + c1) * f + x1
}

/// Render one voice from an interleaved stereo f32 sample. Returns interleaved stereo f32.
pub fn render_voice(src: &[f32], p: &VoicePlan) -> Vec<f32> {
    let n_src = src.len() / 2;
    let (pos, ran_out) = read_positions(p);
    let g = gains(p, ran_out);
    let m = pos.len();
    let mut y = vec![0f32; m * 2];
    // `_filter_fft` leaves a voice shorter than eight frames unfiltered; so does this
    let biquads: &[[f64; 5]] = if m < 8 { &[] } else { &p.biquads };
    // with no filter the pan is folded into the read: the same f32 products in the same order, one pass fewer
    let fold_pan = biquads.is_empty() && p.dyn_filter.is_none();
    let pan_here = p.dyn_filter.is_none();
    let last = n_src as i64 - 1;
    for (i, fr) in y.chunks_exact_mut(2).enumerate() {
        let gi = g[i] as f32;
        let ps = pos[i];
        // the cubic's index and fraction, once for both channels (see `cubic`)
        let fl = if ps >= 0.0 { (ps as i64) as f64 } else { ps.floor() };
        let k = fl as i64;
        let f = (ps - fl) as f32;
        let (l, r) = if k >= 1 && k + 2 <= last {
            let b = (k as usize - 1) * 2;
            let w = &src[b..b + 8];
            (hermite(w[0], w[2], w[4], w[6], f), hermite(w[1], w[3], w[5], w[7], f))
        } else {
            (cubic(src, n_src, 0, ps), cubic(src, n_src, 1, ps))
        };
        if fold_pan {
            fr[0] = l * gi * p.gain * p.pan[0];
            fr[1] = r * gi * p.gain * p.pan[1];
        } else {
            fr[0] = l * gi * p.gain;
            fr[1] = r * gi * p.gain;
        }
    }
    for bq in biquads {
        let [b0, b1, b2, a1, a2] = *bq;
        let (mut l1, mut l2, mut r1, mut r2) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
        for fr in y.chunks_exact_mut(2) {
            let (xl, xr) = (fr[0] as f64, fr[1] as f64);
            let ol = b0 * xl + l1;
            let or = b0 * xr + r1;
            l1 = b1 * xl - a1 * ol + l2;
            r1 = b1 * xr - a1 * or + r2;
            l2 = b2 * xl - a2 * ol;
            r2 = b2 * xr - a2 * or;
            // a decaying tail drives the state into f64 subnormals, ~30x slower per operation on x86; below
            // 1e-300 the state is inaudible by 6000 dB, so it is flushed to zero
            if l1.abs() < 1e-300 { l1 = 0.0; }
            if l2.abs() < 1e-300 { l2 = 0.0; }
            if r1.abs() < 1e-300 { r1 = 0.0; }
            if r2.abs() < 1e-300 { r2 = 0.0; }
            // each pass lands in the f32 voice, as the Python path stores it
            fr[0] = ol as f32;
            fr[1] = or as f32;
        }
    }
    if !fold_pan && pan_here {
        for fr in y.chunks_exact_mut(2) {
            fr[0] *= p.pan[0];
            fr[1] *= p.pan[1];
        }
    }
    y
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plan(n_hold: usize, n_rel: usize) -> VoicePlan {
        VoicePlan {
            start: 0, stop: 100, step: 1.0, n_hold, n_rel, looping: false, ls: 0, le: 99, reverse: false, n_glide: 0,
            glide_cents: 0.0, env: [0.0, 0.0, 0.0, 0.0, 100.0, 0.0, 0.0, 0.0, 0.0], dyn_env: vec![], pitcheg: vec![], block_gain: vec![], sr: 100.0, end_fade: 2, gain: 1.0, biquads: vec![],
            dyn_filter: None,
            pan: [1.0, 1.0],
        }
    }

    #[test]
    fn interp_matches_numpy_edges() {
        let xp = [0.0, 0.0, 1.0, 2.0];
        let yp = [0.0, 0.0, 1.0, 1.0];
        assert_eq!(interp(0.0, &xp, &yp), 0.0);
        assert_eq!(interp(0.5, &xp, &yp), 0.5);
        assert_eq!(interp(5.0, &xp, &yp), 1.0);
    }

    #[test]
    fn integer_step_reads_the_sample() {
        let src: Vec<f32> = (0..100).flat_map(|i| [i as f32, -(i as f32)]).collect();
        let y = render_voice(&src, &plan(10, 0));
        // attack 1e-6 s: the first sample is gain 0, then full
        assert_eq!(y[0], 0.0);
        assert_eq!(y[2 * 5], 5.0);
        assert_eq!(y[2 * 5 + 1], -5.0);
    }

    #[test]
    fn running_out_fades_to_zero() {
        let src = vec![1.0f32; 200];
        let y = render_voice(&src, &plan(150, 0));
        assert_eq!(y[2 * 120], 0.0);
        assert!(y[2 * 50] > 0.99);
    }

    #[test]
    fn loop_wraps_inside_the_loop() {
        let mut p = plan(400, 10);
        p.looping = true;
        p.ls = 10;
        p.le = 19;
        let (pos, _) = read_positions(&p);
        assert!(pos.iter().all(|&v| v <= 19.0));
        assert!(pos[300] >= 10.0);
    }
}


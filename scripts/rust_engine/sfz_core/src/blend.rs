//! Phase-aligned layer blending (moved here from `musicgen_dsp_rs::swell`, unchanged, so the browser preview
//! blends velocity / controller layers with the same arithmetic as a render).

/// Normalized dot-product correlation between two mono slices in [-1, 1].
fn norm_corr(a: &[f64], b: &[f64]) -> f64 {
    let n = a.len().min(b.len());
    if n == 0 {
        return 0.0;
    }
    let (mut ab, mut aa, mut bb) = (0.0f64, 0.0f64, 0.0f64);
    for i in 0..n {
        ab += a[i] * b[i];
        aa += a[i] * a[i];
        bb += b[i] * b[i];
    }
    let denom = (aa * bb).sqrt();
    if denom < 1e-18 {
        0.0
    } else {
        (ab / denom).clamp(-1.0, 1.0)
    }
}

/// 4-point Lagrange fractional sample read on a stereo interleaved buffer `src` (`n` frames, channel `ch`).
#[inline]
fn read_lagrange4_stereo(src: &[f32], n: usize, ch: usize, pos: f64) -> f64 {
    if n == 0 {
        return 0.0;
    }
    let p = pos.clamp(0.0, (n - 1) as f64);
    let i = (p.floor() as isize).clamp(0, n as isize - 1);
    let f = p - (i as f64);
    let at = |k: isize| -> f64 {
        let j = k.clamp(0, n as isize - 1) as usize;
        src[j * 2 + ch] as f64
    };
    let (y0, y1, y2, y3) = (at(i - 1), at(i), at(i + 1), at(i + 2));
    let c0 = y1;
    let c1 = -y0 / 3.0 - 0.5 * y1 + y2 - y3 / 6.0;
    let c2 = 0.5 * (y0 + y2) - y1;
    let c3 = (y3 - y0) / 6.0 + 0.5 * (y1 - y2);
    ((c3 * f + c2) * f + c1) * f + c0
}

/// Find integer + parabolic sub-sample lag `d` in `[-max_lag, +max_lag]` maximizing `corr(ref[i], target[i + d])`.
fn best_phase_lag(ref_mono: &[f64], tgt_mono: &[f64], start: usize, len: usize, max_lag: isize) -> (f64, f64) {
    let n = ref_mono.len().min(tgt_mono.len());
    if len < 8 || start >= n || max_lag <= 0 {
        return (0.0, 1.0);
    }
    let end = (start + len).min(n);
    let win = end - start;
    if win < 8 {
        return (0.0, 1.0);
    }
    let mut best_lag = 0isize;
    let mut best_c = -2.0f64;
    let mut scores = Vec::with_capacity((2 * max_lag + 1) as usize);
    for lag in -max_lag..=max_lag {
        let mut ab = 0.0f64;
        let mut aa = 0.0f64;
        let mut bb = 0.0f64;
        for k in 0..win {
            let ir = start + k;
            let it = ir as isize + lag;
            if it >= 0 && (it as usize) < n {
                let r = ref_mono[ir];
                let t = tgt_mono[it as usize];
                ab += r * t;
                aa += r * r;
                bb += t * t;
            }
        }
        let d = (aa * bb).sqrt();
        let c = if d > 1e-18 { ab / d } else { 0.0 };
        scores.push(c);
        if c > best_c {
            best_c = c;
            best_lag = lag;
        }
    }
    // Parabolic refinement around best_lag
    let idx = (best_lag + max_lag) as usize;
    let mut frac = best_lag as f64;
    if idx > 0 && idx + 1 < scores.len() {
        let (y0, y1, y2) = (scores[idx - 1], scores[idx], scores[idx + 1]);
        let denom = y0 - 2.0 * y1 + y2;
        if denom.abs() > 1e-12 {
            let delta = (0.5 * (y0 - y2) / denom).clamp(-0.5, 0.5);
            frac += delta;
        }
    }
    (frac, best_c.clamp(0.0, 1.0))
}

/// Phase-align and blend `K` stereo layers `(n, 2)` using weight matrix `weights` `(K, n)`.
pub fn phase_align_blend(
    layers: &[&[f32]],
    n: usize,
    weights: &[f64], // row-major K x n
    f0_hz: f64,
    sr: f64,
    align_onsets: bool,
    corr_aware: bool,
) -> Vec<f32> {
    let k = layers.len();
    if k == 0 || n == 0 {
        return vec![0.0f32; n * 2];
    }
    if k == 1 {
        let mut out = vec![0.0f32; n * 2];
        for i in 0..n {
            let w = weights[i] as f32;
            out[i * 2] = layers[0][i * 2] * w;
            out[i * 2 + 1] = layers[0][i * 2 + 1] * w;
        }
        return out;
    }

    // Mono sum per layer for correlation/phase tracking
    let monos: Vec<Vec<f64>> = layers
        .iter()
        .map(|buf| {
            (0..n)
                .map(|i| 0.5 * (buf[i * 2] as f64 + buf[i * 2 + 1] as f64))
                .collect()
        })
        .collect();

    // Global onset lag (within +/-15 ms) relative to layer 0
    let mut base_lags = vec![0.0f64; k];
    if align_onsets {
        let max_onset_lag = ((0.015 * sr).round() as isize).max(1);
        let onset_win = ((0.06 * sr).round() as usize).min(n);
        for li in 1..k {
            let (lag, corr) = best_phase_lag(&monos[0], &monos[li], 0, onset_win, max_onset_lag);
            if corr > 0.25 {
                base_lags[li] = lag;
            }
        }
    }

    // Period-locked frame phase tracking
    let period = if f0_hz > 20.0 && f0_hz < sr * 0.4 {
        sr / f0_hz
    } else {
        0.0
    };
    let max_cycle_lag = if period > 0.0 {
        ((period * 0.55).ceil() as isize).max(2)
    } else {
        0
    };
    let hop = if period > 0.0 {
        ((period * 2.0).round() as usize).clamp(128, 1024)
    } else {
        512
    };
    let win_len = hop * 2;
    let n_hops = (n + hop - 1) / hop;

    // Compute per-hop phase lag and correlation for each layer > 0 relative to layer 0
    let mut hop_lags = vec![vec![0.0f64; n_hops]; k];
    let mut hop_corrs = vec![vec![1.0f64; n_hops]; k];
    for li in 1..k {
        for h in 0..n_hops {
            let start = h * hop;
            if max_cycle_lag > 0 {
                let (lag, c) = best_phase_lag(&monos[0], &monos[li], start, win_len, max_cycle_lag);
                // Unwrap continuity against previous hop if correlation is decent
                let chosen = if c > 0.35 { lag } else { base_lags[li] };
                hop_lags[li][h] = chosen;
                hop_corrs[li][h] = c;
            } else {
                hop_lags[li][h] = base_lags[li];
                let end = (start + win_len).min(n);
                hop_corrs[li][h] = norm_corr(&monos[0][start..end], &monos[li][start..end]).max(0.0);
            }
        }
    }

    let mut out = vec![0.0f32; n * 2];
    for i in 0..n {
        let h_f = (i as f64) / (hop as f64);
        let h0 = (h_f.floor() as usize).min(n_hops - 1);
        let h1 = (h0 + 1).min(n_hops - 1);
        let frac_h = h_f - (h0 as f64);

        let mut raw_w = vec![0.0f64; k];
        let mut sum_w = 0.0f64;
        for li in 0..k {
            let w = weights[li * n + i].max(0.0);
            raw_w[li] = w;
            sum_w += w;
        }
        if sum_w <= 1e-12 {
            continue;
        }

        // Average correlation across active layers for correlation-aware fade law
        let mut mean_corr = 1.0f64;
        if corr_aware && k > 1 {
            let mut c_sum = 0.0f64;
            let mut c_wt = 0.0f64;
            for li in 1..k {
                let c = hop_corrs[li][h0] * (1.0 - frac_h) + hop_corrs[li][h1] * frac_h;
                c_sum += c * raw_w[li];
                c_wt += raw_w[li];
            }
            if c_wt > 1e-12 {
                mean_corr = (c_sum / c_wt).clamp(0.0, 1.0);
            }
        }

        // Correlation-aware gain: r=1 -> linear (w), r=0 -> equal-power (sqrt(w))
        let mut acc_l = 0.0f64;
        let mut acc_r = 0.0f64;
        for li in 0..k {
            let w_norm = raw_w[li] / sum_w;
            if w_norm <= 1e-9 {
                continue;
            }
            let g = if corr_aware {
                let lin = w_norm;
                let eqp = w_norm.sqrt();
                sum_w * ((1.0 - mean_corr) * eqp + mean_corr * lin)
            } else {
                raw_w[li]
            };
            let lag = if li == 0 {
                0.0
            } else {
                hop_lags[li][h0] * (1.0 - frac_h) + hop_lags[li][h1] * frac_h
            };
            let pos = (i as f64) + lag;
            acc_l += g * read_lagrange4_stereo(layers[li], n, 0, pos);
            acc_r += g * read_lagrange4_stereo(layers[li], n, 1, pos);
        }
        out[i * 2] = acc_l as f32;
        out[i * 2 + 1] = acc_r as f32;
    }
    out
}


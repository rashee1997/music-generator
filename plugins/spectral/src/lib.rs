// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Spectral gate and freeze (docs/PLUGINS.md, WASM ABI 1). A plugin imports nothing, so the FFT is written here: an
//! iterative radix-2 complex FFT of 1024 points. Frames of N = 1024 every H = 256 samples, periodic Hann in and out
//! (overlap sums to 1.5). Each frame is played N samples after its input, so the part is N samples late
//! (latency_samples in plugin.json). plugin.py is the render's twin and documents the maths.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;
const N: usize = 1024;
const H: usize = 256;
const LOG2N: u32 = 10;
const BINS: usize = N / 2 + 1;
const NP: usize = 5;
const REF: f32 = (N / 4) as f32;

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; NP],
    t: usize,
    frame: u32,
}

/// The frame buffers, kept apart from `State` so they start zeroed in memory and add nothing to the module's size.
struct Big {
    win: [f32; N],
    cos: [f32; N / 2],
    sin: [f32; N / 2],
    rev: [u16; N],
    inp: [[f32; N]; MAX_CH],
    acc: [[f32; N]; MAX_CH],
    re: [[f32; N]; MAX_CH],
    im: [[f32; N]; MAX_CH],
    gain: [f32; BINS],
    held: [[f32; BINS]; MAX_CH],
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0, p: [0.0, -60.0, 30.0, 80.0, 4.0], t: 0, frame: 0,
}));
static BIG: Shared<Big> = Shared(UnsafeCell::new(Big {
    win: [0.0; N], cos: [0.0; N / 2], sin: [0.0; N / 2], rev: [0; N],
    inp: [[0.0; N]; MAX_CH], acc: [[0.0; N]; MAX_CH], re: [[0.0; N]; MAX_CH], im: [[0.0; N]; MAX_CH],
    gain: [0.0; BINS], held: [[0.0; BINS]; MAX_CH],
}));
const LO: [f32; NP] = [0.0, -120.0, 0.0, 5.0, 0.1];
const HI: [f32; NP] = [1.0, 0.0, 80.0, 2000.0, 60.0];

fn state() -> &'static mut State {
    // SAFETY: see `Shared`; no export holds the reference across a call.
    unsafe { &mut *STATE.0.get() }
}
fn big() -> &'static mut Big {
    // SAFETY: as for `state`.
    unsafe { &mut *BIG.0.get() }
}
fn buf() -> &'static mut [f32; MAX_CH * MAX_BLOCK] {
    // SAFETY: as for `state`.
    unsafe { &mut *BUF.0.get() }
}

#[inline]
fn fmix(mut h: u32) -> u32 {
    h ^= h >> 16;
    h = h.wrapping_mul(0x85EB_CA6B);
    h ^= h >> 13;
    h = h.wrapping_mul(0xC2B2_AE35);
    h ^ (h >> 16)
}

/// In-place radix-2 FFT; `inverse` uses the conjugate twiddles and does not scale.
fn fft(re: &mut [f32; N], im: &mut [f32; N], cos: &[f32; N / 2], sin: &[f32; N / 2], rev: &[u16; N], inverse: bool) {
    for i in 0..N {
        let j = rev[i] as usize;
        if j > i {
            re.swap(i, j);
            im.swap(i, j);
        }
    }
    let sgn = if inverse { 1.0 } else { -1.0 };
    let mut len = 2;
    while len <= N {
        let half = len / 2;
        let stride = N / len;
        let mut start = 0;
        while start < N {
            for k in 0..half {
                let (wr, wi) = (cos[k * stride], sgn * sin[k * stride]);
                let (a, b) = (start + k, start + k + half);
                let tr = re[b] * wr - im[b] * wi;
                let ti = re[b] * wi + im[b] * wr;
                re[b] = re[a] - tr;
                im[b] = im[a] - ti;
                re[a] += tr;
                im[a] += ti;
            }
            start += len;
        }
        len *= 2;
    }
}

impl State {
    fn tables(g: &mut Big) {
        let tau = 2.0 * std::f64::consts::PI;
        for i in 0..N {
            g.win[i] = (0.5 - 0.5 * (tau * i as f64 / N as f64).cos()) as f32;
            g.rev[i] = ((i as u32).reverse_bits() >> (32 - LOG2N)) as u16;
        }
        for k in 0..N / 2 {
            g.cos[k] = (tau * k as f64 / N as f64).cos() as f32;
            g.sin[k] = (tau * k as f64 / N as f64).sin() as f32;
        }
    }

    fn clear(&mut self) {
        let g = big();
        self.t = 0;
        self.frame = 0;
        g.inp = [[0.0; N]; MAX_CH];
        g.acc = [[0.0; N]; MAX_CH];
        g.gain = [0.0; BINS];
        g.held = [[0.0; BINS]; MAX_CH];
    }

    /// One frame: input ending at time t (the samples t - N + 1 ..= t), output added at t + 1 ..= t + N.
    fn hop(&mut self) {
        let g = big();
        let ch = self.ch;
        let t = self.t;
        for c in 0..ch {
            for k in 0..N {
                let i = (t + 1 + k) % N;
                g.re[c][k] = g.inp[c][i] * g.win[k];
                g.im[c][k] = 0.0;
            }
            fft(&mut g.re[c], &mut g.im[c], &g.cos, &g.sin, &g.rev, false);
        }
        let thr = self.p[1];
        if self.p[0] < 0.5 {
            let red = self.p[2];
            let step = red * H as f32 / (self.sr * self.p[3] / 1000.0);
            for k in 0..BINS {
                let mut m = 0.0f32;
                for c in 0..ch {
                    m = m.max((g.re[c][k] * g.re[c][k] + g.im[c][k] * g.im[c][k]).sqrt());
                }
                let level = 20.0 * (m.max(1e-30) / REF).log10();
                let target = ((level - thr) / 6.0).clamp(-1.0, 0.0) * red;
                let gk = target.max(g.gain[k] - step);
                g.gain[k] = gk;
                let lin = 10f32.powf(gk / 20.0);
                for c in 0..ch {
                    g.re[c][k] *= lin;
                    g.im[c][k] *= lin;
                }
            }
        } else {
            let mut frame_db = -1e30f32;
            for c in 0..ch {
                let mut p = 0.0f32;
                for k in 0..BINS {
                    p += (g.re[c][k] * g.re[c][k] + g.im[c][k] * g.im[c][k]) / (REF * REF);
                }
                frame_db = frame_db.max(10.0 * (p / BINS as f32).max(1e-30).log10());
            }
            if frame_db >= thr {
                for c in 0..ch {
                    for k in 0..BINS {
                        g.held[c][k] = (g.re[c][k] * g.re[c][k] + g.im[c][k] * g.im[c][k]).sqrt();
                    }
                }
            } else {
                let decay = 10f32.powf(-3.0 * H as f32 / (self.sr * self.p[4]));
                for c in 0..ch {
                    let base = self.frame.wrapping_mul(0x9E37_79B1)
                        .wrapping_add((c as u32).wrapping_mul(0xC2B2_AE3D)).wrapping_add(0x0123_4567);
                    for k in 0..BINS {
                        g.held[c][k] *= decay;
                        let h = fmix((k as u32).wrapping_mul(0x85EB_CA77).wrapping_add(base));
                        let ph = 2.0 * std::f32::consts::PI * (h >> 8) as f32 * (1.0 / 16_777_216.0);
                        g.re[c][k] += g.held[c][k] * ph.cos();
                        g.im[c][k] += g.held[c][k] * ph.sin();
                    }
                }
            }
        }
        for c in 0..ch {
            // a real signal's spectrum: DC and Nyquist are real, the upper half mirrors the lower
            g.im[c][0] = 0.0;
            g.im[c][N / 2] = 0.0;
            for k in 1..N / 2 {
                g.re[c][N - k] = g.re[c][k];
                g.im[c][N - k] = -g.im[c][k];
            }
            fft(&mut g.re[c], &mut g.im[c], &g.cos, &g.sin, &g.rev, true);
            let scale = 1.0 / (N as f32 * 1.5);
            for k in 0..N {
                g.acc[c][(t + 1 + k) % N] += g.re[c][k] * scale * g.win[k];
            }
        }
        self.frame = self.frame.wrapping_add(1);
    }
}

#[no_mangle]
pub extern "C" fn mgp_abi_version() -> u32 {
    ABI
}

#[no_mangle]
pub extern "C" fn mgp_init(sr: f32, max_block: u32, channels: u32) -> i32 {
    let s = state();
    let (block, ch) = (max_block as usize, channels as usize);
    if !(sr > 0.0) || block == 0 || ch == 0 || ch > MAX_CH || ch * block > MAX_CH * MAX_BLOCK {
        return 1;
    }
    s.sr = sr;
    s.block = block;
    s.ch = ch;
    State::tables(big());
    s.clear();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 mode (0 gate, 1 freeze), 1 threshold_db, 2 reduction_db, 3 release_ms, 4 hold_s.
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    let i = index as usize;
    if i >= NP || !value.is_finite() {
        return;
    }
    let v = value.clamp(LO[i], HI[i]);
    s.p[i] = if i == 0 { v.round() } else { v };
}

#[no_mangle]
pub extern "C" fn mgp_process(frames: u32) -> i32 {
    let s = state();
    let n = frames as usize;
    if s.ch == 0 || n > s.block {
        return 1;
    }
    let b = buf();
    for j in 0..n {
        let slot = s.t % N;
        let g = big();
        for c in 0..s.ch {
            let x = b[c * s.block + j];
            b[c * s.block + j] = g.acc[c][slot];
            g.acc[c][slot] = 0.0;
            g.inp[c][slot] = x;
        }
        if (s.t + 1) % H == 0 {
            s.hop();
        }
        s.t += 1;
    }
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    state().clear();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gate_open_is_a_delay_of_n() {
        assert_eq!(mgp_init(48000.0, 512, 1), 0);
        mgp_set_param(1, -120.0);
        let b = buf();
        let x: Vec<f32> = (0..4096).map(|i| (i as f32 * 0.05).sin() * 0.5).collect();
        let mut y = Vec::new();
        for blk in x.chunks(512) {
            b[..blk.len()].copy_from_slice(blk);
            assert_eq!(mgp_process(blk.len() as u32), 0);
            y.extend_from_slice(&b[..blk.len()]);
        }
        for i in 2 * N..4096 {
            assert!((y[i] - x[i - N]).abs() < 1e-4, "{i}: {} vs {}", y[i], x[i - N]);
        }
    }
}

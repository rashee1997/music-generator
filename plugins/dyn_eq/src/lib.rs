// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Dynamic EQ (docs/PLUGINS.md, WASM ABI 1): one band, cut only when it gets loud. plugin.py is the render's twin.
//!
//! The band is an RBJ band-pass with 0 dB at its centre; every SUB samples its mean square over all channels moves a
//! dB envelope, the envelope over the threshold sets a cut, and the output is x + (g - 1) * band. The gain ramps from
//! the cut two sub-blocks back to the one a sub-block back, so the result does not depend on the host's block size.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;
const SUB: usize = 32;

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; 8],
    b0: f32,
    b2: f32,
    a1: f32,
    a2: f32,
    att: f32,
    rel: f32,
    z1: [f32; MAX_CH],
    z2: [f32; MAX_CH],
    acc: f32,
    pos: usize,
    env: f32,
    cur: f32,
    prev: f32,
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0,
    p: [3000.0, 2.0, -30.0, 4.0, 9.0, 5.0, 120.0, 0.0],
    b0: 0.0, b2: 0.0, a1: 0.0, a2: 0.0, att: 0.0, rel: 0.0,
    z1: [0.0; MAX_CH], z2: [0.0; MAX_CH], acc: 0.0, pos: 0, env: -120.0, cur: 1.0, prev: 1.0,
}));
const LO: [f32; 8] = [40.0, 0.3, -70.0, 1.0, 0.0, 0.5, 5.0, 0.0];
const HI: [f32; 8] = [16000.0, 12.0, 0.0, 20.0, 24.0, 100.0, 2000.0, 1.0];

fn state() -> &'static mut State {
    // SAFETY: see `Shared`; no export holds the reference across a call.
    unsafe { &mut *STATE.0.get() }
}

fn buf() -> &'static mut [f32; MAX_CH * MAX_BLOCK] {
    // SAFETY: as for `state`.
    unsafe { &mut *BUF.0.get() }
}

impl State {
    fn update(&mut self) {
        let f = self.p[0].clamp(10.0, 0.45 * self.sr);
        let w0 = 2.0 * std::f32::consts::PI * f / self.sr;
        let alpha = w0.sin() / (2.0 * self.p[1]);
        let a0 = 1.0 + alpha;
        self.b0 = alpha / a0;
        self.b2 = -alpha / a0;
        self.a1 = -2.0 * w0.cos() / a0;
        self.a2 = (1.0 - alpha) / a0;
        self.att = (-(SUB as f32) / (self.p[5] * 1e-3 * self.sr)).exp();
        self.rel = (-(SUB as f32) / (self.p[6] * 1e-3 * self.sr)).exp();
    }

    fn reset(&mut self) {
        self.z1 = [0.0; MAX_CH];
        self.z2 = [0.0; MAX_CH];
        self.acc = 0.0;
        self.pos = 0;
        self.env = -120.0;
        self.cur = 1.0;
        self.prev = 1.0;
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
    s.reset();
    s.update();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 freq_hz, 1 q, 2 threshold_db, 3 ratio, 4 max_cut_db, 5 attack_ms, 6 release_ms, 7 listen.
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    let i = index as usize;
    if i >= 8 || !value.is_finite() {
        return;
    }
    s.p[i] = value.clamp(LO[i], HI[i]);
    s.update();
}

#[no_mangle]
pub extern "C" fn mgp_process(frames: u32) -> i32 {
    let s = state();
    let n = frames as usize;
    if s.ch == 0 || n > s.block {
        return 1;
    }
    let b = buf();
    let (thr, slope, most, listen) = (s.p[2], 1.0 - 1.0 / s.p[3], s.p[4], s.p[7] >= 0.5);
    let norm = 1.0 / (SUB * s.ch) as f32;
    for i in 0..n {
        let g = s.prev + (s.cur - s.prev) * (s.pos + 1) as f32 / SUB as f32;
        for c in 0..s.ch {
            let x = &mut b[c * s.block + i];
            // transposed direct form II, as scipy's lfilter
            let bp = s.b0 * *x + s.z1[c];
            s.z1[c] = -s.a1 * bp + s.z2[c];
            s.z2[c] = s.b2 * *x - s.a2 * bp;
            s.acc += bp * bp;
            *x = if listen { g * bp } else { *x + (g - 1.0) * bp };
        }
        s.pos += 1;
        if s.pos == SUB {
            let level = 10.0 * (s.acc * norm + 1e-20).log10();
            let a = if level > s.env { s.att } else { s.rel };
            s.env = a * s.env + (1.0 - a) * level;
            let cut = ((s.env - thr) * slope).max(0.0).min(most);
            s.prev = s.cur;
            s.cur = 10f32.powf(-cut / 20.0);
            s.acc = 0.0;
            s.pos = 0;
        }
    }
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    state().reset();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quiet_passes_and_loud_is_cut() {
        assert_eq!(mgp_init(48000.0, 512, 1), 0);
        let b = unsafe { std::slice::from_raw_parts_mut(mgp_buffer(), 512) };
        let sine = |amp: f32, b: &mut [f32]| {
            for (i, x) in b.iter_mut().enumerate() {
                *x = amp * (2.0 * std::f32::consts::PI * 3000.0 * i as f32 / 48000.0).sin();
            }
        };
        for _ in 0..40 { sine(0.001, b); mgp_process(512); }
        let quiet: f32 = b.iter().map(|x| x.abs()).fold(0.0, f32::max);
        assert!((quiet - 0.001).abs() < 1e-4);
        for _ in 0..400 { sine(0.9, b); mgp_process(512); }
        let loud: f32 = b.iter().map(|x| x.abs()).fold(0.0, f32::max);
        assert!(loud < 0.9 * 0.5, "{loud}");
    }
}

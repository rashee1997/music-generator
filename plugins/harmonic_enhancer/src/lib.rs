// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Harmonic enhancer (docs/PLUGINS.md, WASM ABI 1): new harmonics of the top band, added under the part. plugin.py is
//! the render's twin.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; 4],
    a: f32,
    t0: f32,
    gain: f32,
    z: [[f32; 4]; MAX_CH],
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0, p: [4000.0, 4.0, 0.2, -18.0], a: 0.0, t0: 0.0, gain: 0.0, z: [[0.0; 4]; MAX_CH],
}));
const LO: [f32; 4] = [1000.0, 1.0, 0.0, -48.0];
const HI: [f32; 4] = [12000.0, 20.0, 1.0, 0.0];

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
        self.a = (-2.0 * std::f32::consts::PI * f / self.sr).exp();
        self.t0 = (0.5 * self.p[2]).tanh(); // k * bias = 0.5 * even, whatever the drive
        self.gain = 10f32.powf(self.p[3] / 20.0);
    }
}

#[inline]
fn hp(x: f32, z: &mut f32, a: f32) -> f32 {
    *z = (1.0 - a) * x + a * *z;
    x - *z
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
    s.z = [[0.0; 4]; MAX_CH];
    s.update();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 freq_hz, 1 drive, 2 even, 3 amount_db.
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    let i = index as usize;
    if i >= 4 || !value.is_finite() {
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
    let (a, k, t0, gain) = (s.a, s.p[1], s.t0, s.gain);
    let bias = 0.5 * s.p[2] / k;
    let lin = k * (1.0 - t0 * t0);
    let b = buf();
    for c in 0..s.ch {
        let z = &mut s.z[c];
        for x in &mut b[c * s.block..c * s.block + n] {
            let h0 = hp(*x, &mut z[0], a);
            let h = hp(h0, &mut z[1], a);
            let new = ((k * (h + bias)).tanh() - t0 - lin * h) / k;
            let e0 = hp(new, &mut z[2], a);
            let e = hp(e0, &mut z[3], a);
            *x += gain * e;
        }
    }
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    state().z = [[0.0; 4]; MAX_CH];
}

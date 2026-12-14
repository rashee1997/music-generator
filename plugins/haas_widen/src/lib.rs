// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Haas widener (docs/PLUGINS.md, WASM ABI 1): one side late by a few milliseconds above a crossover. plugin.py is the
//! render's twin.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;
const RING: usize = 8192; // 30 ms at 192 kHz is 5760 samples

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; 4],
    a: f32,
    d: usize,
    z: f32,
    z2: f32,
    w: usize,
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static LATE: Shared<[f32; RING]> = Shared(UnsafeCell::new([0.0; RING]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0, p: [12.0, 0.0, 1.0, 150.0], a: 0.0, d: 0, z: 0.0, z2: 0.0, w: 0,
}));
const LO: [f32; 4] = [0.0, 0.0, 0.0, 20.0];
const HI: [f32; 4] = [30.0, 1.0, 1.0, 1000.0];

fn state() -> &'static mut State {
    // SAFETY: see `Shared`; no export holds the reference across a call.
    unsafe { &mut *STATE.0.get() }
}
fn buf() -> &'static mut [f32; MAX_CH * MAX_BLOCK] {
    // SAFETY: as for `state`.
    unsafe { &mut *BUF.0.get() }
}
fn ring() -> &'static mut [f32; RING] {
    // SAFETY: as for `state`.
    unsafe { &mut *LATE.0.get() }
}

impl State {
    fn update(&mut self) {
        let f = self.p[3].clamp(10.0, 0.45 * self.sr);
        self.a = (-2.0 * std::f32::consts::PI * f / self.sr).exp();
        self.d = ((self.p[0] * self.sr / 1000.0).round() as usize).min(RING - 1);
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
    s.update();
    mgp_reset();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 delay_ms, 1 side (0 right, 1 left), 2 amount, 3 low_hz.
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
    if s.ch < 2 {
        return 0;
    }
    let c = if s.p[1] >= 0.5 { 0 } else { 1 };
    let (a, amt, d) = (s.a, s.p[2], s.d);
    let b = buf();
    let r = ring();
    for x in &mut b[c * s.block..c * s.block + n] {
        // two one-pole high-passes in a row, so less of the low end leaks into the late part
        s.z = (1.0 - a) * *x + a * s.z;
        let h1 = *x - s.z;
        s.z2 = (1.0 - a) * h1 + a * s.z2;
        let high = h1 - s.z2;
        r[s.w] = high;
        let late = r[(s.w + RING - d) % RING];
        s.w = (s.w + 1) % RING;
        *x += amt * (late - high);
    }
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    let s = state();
    s.z = 0.0;
    s.z2 = 0.0;
    s.w = 0;
    ring().iter_mut().for_each(|v| *v = 0.0);
}

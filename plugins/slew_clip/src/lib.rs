// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Slew limiter and soft clipper (docs/PLUGINS.md, WASM ABI 1), the second WebAssembly example after tilt. plugin.py
//! is the render's twin.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;
const NP: usize = 4;

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; NP],
    s: f32,
    c: f32,
    g: f32,
    last: [f32; MAX_CH],
    fresh: bool,
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0, p: [0.0, 0.0, -1.0, 0.5], s: 0.0, c: 1.0, g: 1.0, last: [0.0; MAX_CH], fresh: true,
}));
const LO: [f32; NP] = [0.0, 0.0, -24.0, 0.005];
const HI: [f32; NP] = [2.0, 24.0, 0.0, 4.0];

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
        self.s = self.p[3] * 1000.0 / self.sr;
        self.c = 10f32.powf(self.p[2] / 20.0);
        self.g = 10f32.powf(self.p[1] / 20.0);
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
    s.fresh = true;
    s.update();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 mode (0 clip, 1 slew, 2 both), 1 drive_db, 2 ceiling_db, 3 slew_per_ms.
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    let i = index as usize;
    if i >= NP || !value.is_finite() {
        return;
    }
    s.p[i] = if i == 0 { value.round().clamp(LO[i], HI[i]) } else { value.clamp(LO[i], HI[i]) };
    s.update();
}

#[no_mangle]
pub extern "C" fn mgp_process(frames: u32) -> i32 {
    let s = state();
    let n = frames as usize;
    if s.ch == 0 || n > s.block {
        return 1;
    }
    let mode = s.p[0] as u32;
    let (slew, clip) = (mode >= 1, mode != 1);
    let b = buf();
    for c in 0..s.ch {
        let mut prev = s.last[c];
        let fresh = s.fresh;
        for (j, x) in b[c * s.block..c * s.block + n].iter_mut().enumerate() {
            let mut y = *x;
            if slew {
                // The first sample of a run has nothing before it, so it passes as it is (as numpy's diff starts at 1).
                if !(fresh && j == 0) {
                    let d = y - prev;
                    if d.abs() > s.s {
                        y = prev + if d > 0.0 { s.s } else { -s.s };
                    }
                }
                prev = y;
            }
            if clip {
                y = s.c * (s.g * y / s.c).tanh() / s.g;
            }
            *x = y;
        }
        s.last[c] = prev;
    }
    s.fresh = false;
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    let s = state();
    s.last = [0.0; MAX_CH];
    s.fresh = true;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_step_becomes_a_ramp() {
        assert_eq!(mgp_init(1000.0, 64, 1), 0);
        mgp_set_param(0, 1.0);
        mgp_set_param(3, 0.25);
        let b = buf();
        for j in 0..64 {
            b[j] = if j < 4 { 0.0 } else { 1.0 };
        }
        assert_eq!(mgp_process(64), 0);
        assert!((b[4] - 0.25).abs() < 1e-6 && (b[6] - 0.75).abs() < 1e-6 && (b[7] - 1.0).abs() < 1e-6);
    }
}

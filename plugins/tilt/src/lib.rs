// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Tilt: the example MGP processor (docs/PLUGINS.md, WASM ABI 1).
//!
//! The signal is split by a one-pole low-pass at the pivot; the low part is scaled by 10^(-tilt/40) and the rest by
//! 10^(+tilt/40), so the two ends move by the same number of dB in opposite directions. No imports, no allocation:
//! every buffer is static, sized for MAX_CH channels of MAX_BLOCK frames.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    tilt_db: f32,
    pivot_hz: f32,
    a: f32,
    g_low: f32,
    g_high: f32,
    z: [f32; MAX_CH],
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

// The audio buffer is a static of its own: all zeros, so it costs no bytes in the module (the state beside it is not).
static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0,
    ch: 0,
    block: 0,
    tilt_db: 0.0,
    pivot_hz: 800.0,
    a: 0.0,
    g_low: 1.0,
    g_high: 1.0,
    z: [0.0; MAX_CH],
}));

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
        let f = self.pivot_hz.clamp(10.0, 0.45 * self.sr);
        self.a = (-2.0 * std::f32::consts::PI * f / self.sr).exp();
        self.g_low = 10f32.powf(-self.tilt_db / 40.0);
        self.g_high = 10f32.powf(self.tilt_db / 40.0);
    }
}

#[no_mangle]
pub extern "C" fn mgp_abi_version() -> u32 {
    ABI
}

/// 0 on success; 1 when the channels or the block do not fit the static buffer.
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
    s.z = [0.0; MAX_CH];
    s.update();
    0
}

/// The planar buffer, `[channels][max_block]` f32, that `mgp_process` works on in place.
#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// Parameter `index` in manifest order: 0 tilt_db, 1 pivot_hz. Out-of-range values are clamped.
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    if !value.is_finite() {
        return;
    }
    match index {
        0 => s.tilt_db = value.clamp(-12.0, 12.0),
        1 => s.pivot_hz = value.clamp(100.0, 5000.0),
        _ => return,
    }
    s.update();
}

#[no_mangle]
pub extern "C" fn mgp_process(frames: u32) -> i32 {
    let s = state();
    let n = frames as usize;
    if s.ch == 0 || n > s.block {
        return 1;
    }
    let (a, gl, gh) = (s.a, s.g_low, s.g_high);
    let b = buf();
    for c in 0..s.ch {
        let mut z = s.z[c];
        for x in &mut b[c * s.block..c * s.block + n] {
            z = (1.0 - a) * *x + a * z;
            *x = gl * z + gh * (*x - z);
        }
        s.z[c] = z;
    }
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    state().z = [0.0; MAX_CH];
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn flat_tilt_is_transparent_and_dc_follows_the_low_gain() {
        assert_eq!(mgp_init(48000.0, 256, 2), 0);
        mgp_set_param(0, 0.0);
        let buf = unsafe { std::slice::from_raw_parts_mut(mgp_buffer(), 512) };
        buf.iter_mut().enumerate().for_each(|(i, x)| *x = ((i * 7919) % 97) as f32 / 97.0 - 0.5);
        let before = buf.to_vec();
        assert_eq!(mgp_process(256), 0);
        for (x, y) in before.iter().zip(buf.iter()) {
            assert!((x - y).abs() < 1e-6);
        }
        mgp_reset();
        mgp_set_param(0, 6.0);
        for _ in 0..200 {
            buf.iter_mut().for_each(|x| *x = 1.0);
            mgp_process(256);
        }
        assert!((buf[255] - 10f32.powf(-6.0 / 40.0)).abs() < 1e-3);
        assert_eq!(mgp_init(48000.0, 4096, 9), 1);
    }
}

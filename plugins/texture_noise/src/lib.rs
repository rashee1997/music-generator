// Copyright (C) 2026 rasheedh
// SPDX-License-Identifier: AGPL-3.0-or-later
//! Tape hiss and vinyl crackle (docs/PLUGINS.md, WASM ABI 1). Every random number is a hash of the sample's index,
//! the channel and the seed, so plugin.py (the render's twin) makes the same noise.

use std::cell::UnsafeCell;

const ABI: u32 = 1;
const MAX_CH: usize = 8;
const MAX_BLOCK: usize = 4096;
const NP: usize = 6;

#[derive(Clone, Copy)]
struct Ch {
    hiss: f32,
    crk: f32,
    env: f32,
}
const CH0: Ch = Ch { hiss: 0.0, crk: 0.0, env: 0.0 };

struct State {
    sr: f32,
    ch: usize,
    block: usize,
    p: [f32; NP],
    a_hiss: f32,
    a_crk: f32,
    a_env: f32,
    level: f32,
    idx: u32,
    c: [Ch; MAX_CH],
}

struct Shared<T>(UnsafeCell<T>);
// SAFETY: a WebAssembly instance runs on one thread; the host calls one export at a time.
unsafe impl<T> Sync for Shared<T> {}

static BUF: Shared<[f32; MAX_CH * MAX_BLOCK]> = Shared(UnsafeCell::new([0.0; MAX_CH * MAX_BLOCK]));
static STATE: Shared<State> = Shared(UnsafeCell::new(State {
    sr: 48000.0, ch: 0, block: 0, p: [0.0, -36.0, 6000.0, 8.0, 1.0, 1.0], a_hiss: 0.0, a_crk: 0.0, a_env: 0.0,
    level: 0.0, idx: 0, c: [CH0; MAX_CH],
}));
const LO: [f32; NP] = [0.0, -80.0, 500.0, 0.0, 0.0, 0.0];
const HI: [f32; NP] = [2.0, -6.0, 16000.0, 200.0, 1.0, 65535.0];

fn state() -> &'static mut State {
    // SAFETY: see `Shared`; no export holds the reference across a call.
    unsafe { &mut *STATE.0.get() }
}
fn buf() -> &'static mut [f32; MAX_CH * MAX_BLOCK] {
    // SAFETY: as for `state`.
    unsafe { &mut *BUF.0.get() }
}

fn pole(hz: f32, sr: f32) -> f32 {
    (-2.0 * std::f32::consts::PI * hz.min(0.45 * sr) / sr).exp()
}

#[inline]
fn fmix(mut h: u32) -> u32 {
    h ^= h >> 16;
    h = h.wrapping_mul(0x85EB_CA6B);
    h ^= h >> 13;
    h = h.wrapping_mul(0xC2B2_AE35);
    h ^ (h >> 16)
}

#[inline]
fn unit(h: u32) -> f32 {
    (h >> 8) as f32 * (1.0 / 16_777_216.0)
}

impl State {
    fn update(&mut self) {
        self.a_hiss = pole(self.p[2], self.sr);
        self.a_crk = pole(500.0, self.sr);
        self.a_env = (-1.0 / (0.05 * self.sr)).exp();
        self.level = 10f32.powf(self.p[1] / 20.0);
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
    s.idx = 0;
    s.c = [CH0; MAX_CH];
    s.update();
    0
}

#[no_mangle]
pub extern "C" fn mgp_buffer() -> *mut f32 {
    buf().as_mut_ptr()
}

/// 0 kind (0 hiss, 1 crackle, 2 both), 1 level_db, 2 tone_hz, 3 crackle_per_s, 4 follow, 5 variation (the seed).
#[no_mangle]
pub extern "C" fn mgp_set_param(index: u32, value: f32) {
    let s = state();
    let i = index as usize;
    if i >= NP || !value.is_finite() {
        return;
    }
    let v = value.clamp(LO[i], HI[i]);
    s.p[i] = if i == 0 || i == 5 { v.round() } else { v };
    s.update();
}

#[no_mangle]
pub extern "C" fn mgp_process(frames: u32) -> i32 {
    let s = state();
    let n = frames as usize;
    if s.ch == 0 || n > s.block {
        return 1;
    }
    let kind = s.p[0] as u32;
    let (hiss, crackle) = (kind != 1, kind >= 1);
    let p = s.p[3] / s.sr;
    let follow = s.p[4];
    let seed = s.p[5] as u32;
    let b = buf();
    for c in 0..s.ch {
        let base = seed.wrapping_mul(0x85EB_CA77).wrapping_add((c as u32).wrapping_mul(0xC2B2_AE3D));
        let st = &mut s.c[c];
        for (j, x) in b[c * s.block..c * s.block + n].iter_mut().enumerate() {
            let i = s.idx.wrapping_add(j as u32);
            let h1 = fmix(i.wrapping_mul(0x9E37_79B1).wrapping_add(base));
            let h2 = fmix(h1 ^ 0x68E3_1DA4);
            let h3 = fmix(h2 ^ 0xB529_7A4D);
            let mut nz = 0.0f32;
            if hiss {
                let white = (2.0 * unit(h1) - 1.0) * 3f32.sqrt();
                st.hiss = (1.0 - s.a_hiss) * white + s.a_hiss * st.hiss;
                nz += st.hiss;
            }
            if crackle {
                let u3 = unit(h3);
                let m = 2.0 * u3 - 1.0;
                let imp = if unit(h2) < p { m * m * if u3 < 0.5 { -4.0 } else { 4.0 } } else { 0.0 };
                st.crk = (1.0 - s.a_crk) * imp + s.a_crk * st.crk;
                nz += imp - st.crk;
            }
            st.env = (1.0 - s.a_env) * x.abs() + s.a_env * st.env;
            *x += s.level * ((1.0 - follow) + follow * st.env) * nz;
        }
    }
    s.idx = s.idx.wrapping_add(n as u32);
    0
}

#[no_mangle]
pub extern "C" fn mgp_reset() {
    let s = state();
    s.idx = 0;
    s.c = [CH0; MAX_CH];
}

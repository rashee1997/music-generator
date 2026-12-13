//! The film cue's program bus (ABI 5): the mix as the dialogue program will hear it, live.
//!
//! It is its own instance (one per worklet node), sitting after the page's master chain:
//! - the bed (the mixer's whole output, fed in by the host) through its carve and high-pass (`pre` biquads), split
//!   into the speech band (`split`, the render's Butterworth) and the rest;
//! - each part ducked by its own control-rate gain curve (`rest`, `band`, made by the render's own functions and
//!   linearly interpolated here), both times `shape` (the swell into each hit and the bed's fades), times the bed level;
//! - the guide (the voice exactly as the render hears it, loaded once like a stem) added at its level;
//! - an ITU-R BS.1770 meter on the result: K-weighting, momentary (400 ms), short-term (3 s), gated integrated
//!   (-70 LUFS absolute, -10 LU relative, 0.1 LU bins) and the sample peak. A sample peak, not a true peak: no
//!   oversampling here, and the page labels it so.
//!
//! Loading and curves allocate; `render_128` never does.

use crate::{flush, BLOCK, CHUNK_FRAMES};

const MAX_SOS: usize = 8;
const HIST_LO: f64 = -70.0;
const HIST_BINS: usize = 800; // -70 .. +10 LUFS in 0.1 LU steps
const RING: usize = 30; // 30 blocks of 100 ms: the short-term window
const GLIDE_TAU_S: f32 = 0.02;
pub const N_METERS: usize = 8;

#[derive(Clone, Copy)]
struct Sos {
    b0: f64,
    b1: f64,
    b2: f64,
    a1: f64,
    a2: f64,
}

/// A cascade of biquads, one state per channel (transposed direct form II, f64 state).
struct Cascade {
    s: [Sos; MAX_SOS],
    z: [[[f64; 2]; 2]; MAX_SOS],
    n: usize,
}

impl Cascade {
    fn new() -> Self {
        Cascade { s: [Sos { b0: 1.0, b1: 0.0, b2: 0.0, a1: 0.0, a2: 0.0 }; MAX_SOS], z: [[[0.0; 2]; 2]; MAX_SOS], n: 0 }
    }
    fn push(&mut self, s: Sos) -> i32 {
        if self.n >= MAX_SOS {
            return -1;
        }
        self.s[self.n] = s;
        self.z[self.n] = [[0.0; 2]; 2];
        self.n += 1;
        self.n as i32
    }
    fn reset(&mut self) {
        self.z = [[[0.0; 2]; 2]; MAX_SOS];
    }
    #[inline(always)]
    fn run(&mut self, ch: usize, mut x: f64) -> f64 {
        for k in 0..self.n {
            let c = self.s[k];
            let z = &mut self.z[k][ch];
            let y = c.b0 * x + z[0];
            z[0] = c.b1 * x - c.a1 * y + z[1];
            z[1] = c.b2 * x - c.a2 * y;
            x = y;
        }
        x
    }
}

/// BS.1770-4 K-weighting at any rate (the stage-1 shelf and the RLB high-pass, as libebur128 derives them).
fn k_weighting(sr: f64) -> Cascade {
    let mut c = Cascade::new();
    let (f0, g, q) = (1681.974450955533_f64, 3.999843853973347_f64, 0.7071752369554196_f64);
    let k = (core::f64::consts::PI * f0 / sr).tan();
    let vh = 10f64.powf(g / 20.0);
    let vb = vh.powf(0.4996667741545416);
    let a0 = 1.0 + k / q + k * k;
    c.push(Sos {
        b0: (vh + vb * k / q + k * k) / a0,
        b1: 2.0 * (k * k - vh) / a0,
        b2: (vh - vb * k / q + k * k) / a0,
        a1: 2.0 * (k * k - 1.0) / a0,
        a2: (1.0 - k / q + k * k) / a0,
    });
    let (f0, q) = (38.13547087602444_f64, 0.5003270373238773_f64);
    let k = (core::f64::consts::PI * f0 / sr).tan();
    let a0 = 1.0 + k / q + k * k;
    c.push(Sos { b0: 1.0, b1: -2.0, b2: 1.0, a1: 2.0 * (k * k - 1.0) / a0, a2: (1.0 - k / q + k * k) / a0 });
    c
}

fn lufs(ms: f64) -> f32 {
    if ms <= 1e-20 {
        -120.0
    } else {
        (-0.691 + 10.0 * ms.log10()) as f32
    }
}

struct Meter {
    kw: Cascade,
    block_len: usize,
    acc: f64,
    acc_n: usize,
    ring: [f64; RING],
    ring_n: usize,
    ring_i: usize,
    hist_e: [f64; HIST_BINS],
    hist_n: [u32; HIST_BINS],
    peak: f32,
    momentary: f32,
    short: f32,
    integrated: f32,
}

impl Meter {
    fn new(sr: f64) -> Self {
        Meter {
            kw: k_weighting(sr),
            block_len: ((sr / 10.0).round() as usize).max(1),
            acc: 0.0,
            acc_n: 0,
            ring: [0.0; RING],
            ring_n: 0,
            ring_i: 0,
            hist_e: [0.0; HIST_BINS],
            hist_n: [0; HIST_BINS],
            peak: 0.0,
            momentary: -120.0,
            short: -120.0,
            integrated: -120.0,
        }
    }

    fn reset(&mut self) {
        self.kw.reset();
        self.acc = 0.0;
        self.acc_n = 0;
        self.ring = [0.0; RING];
        self.ring_n = 0;
        self.ring_i = 0;
        self.hist_e = [0.0; HIST_BINS];
        self.hist_n = [0; HIST_BINS];
        self.peak = 0.0;
        self.momentary = -120.0;
        self.short = -120.0;
        self.integrated = -120.0;
    }

    #[inline(always)]
    fn push(&mut self, l: f32, r: f32) {
        let a = l.abs().max(r.abs());
        if a > self.peak {
            self.peak = a;
        }
        let kl = self.kw.run(0, l as f64);
        let kr = self.kw.run(1, r as f64);
        self.acc += kl * kl + kr * kr;
        self.acc_n += 1;
        if self.acc_n >= self.block_len {
            self.close_block();
        }
    }

    fn close_block(&mut self) {
        self.ring[self.ring_i] = self.acc / self.acc_n as f64;
        self.ring_i = (self.ring_i + 1) % RING;
        self.ring_n = (self.ring_n + 1).min(RING);
        self.acc = 0.0;
        self.acc_n = 0;
        let mean = |n: usize, ring: &[f64; RING], at: usize| {
            let mut s = 0.0;
            for j in 0..n {
                s += ring[(at + RING - 1 - j) % RING];
            }
            s / n as f64
        };
        if self.ring_n >= 4 {
            let m = mean(4, &self.ring, self.ring_i);
            self.momentary = lufs(m);
            // a 400 ms gating block every 100 ms (75 % overlap) into the histogram
            let l = self.momentary as f64;
            if l >= HIST_LO {
                let b = (((l - HIST_LO) * 10.0) as usize).min(HIST_BINS - 1);
                self.hist_e[b] += m;
                self.hist_n[b] += 1;
                self.integrated = self.gated();
            }
        }
        self.short = lufs(mean(self.ring_n, &self.ring, self.ring_i));
    }

    fn gated(&self) -> f32 {
        let (mut e, mut n) = (0.0, 0u64);
        for b in 0..HIST_BINS {
            e += self.hist_e[b];
            n += self.hist_n[b] as u64;
        }
        if n == 0 {
            return -120.0;
        }
        let rel = lufs(e / n as f64) as f64 - 10.0;
        let first = if rel <= HIST_LO { 0 } else { (((rel - HIST_LO) * 10.0).ceil() as usize).min(HIST_BINS) };
        let (mut e2, mut n2) = (0.0, 0u64);
        for b in first..HIST_BINS {
            e2 += self.hist_e[b];
            n2 += self.hist_n[b] as u64;
        }
        if n2 == 0 {
            -120.0
        } else {
            lufs(e2 / n2 as f64)
        }
    }
}

pub struct ProgramBus {
    sr: f32,
    playhead: usize,
    pre: Cascade,
    split: Cascade,
    // control-rate curves: rest (full-band duck), band (speech band duck), shape (swell x fades)
    curves: [Vec<f32>; 3],
    hz: f32,
    guide: Vec<i16>,
    guide_ch: usize,
    guide_scale: f32,
    guide_ready: bool,
    staging: Vec<i16>,
    duck_on: bool,
    bed_tgt: f32,
    bed_cur: f32,
    guide_tgt: f32,
    guide_cur: f32,
    glide: f32,
    meter: Meter,
    meters: [f32; N_METERS],
    pub in_l: [f32; BLOCK],
    pub in_r: [f32; BLOCK],
    pub out_l: [f32; BLOCK],
    pub out_r: [f32; BLOCK],
}

impl ProgramBus {
    pub fn new(sr: u32) -> Option<Self> {
        if sr < 8000 {
            return None;
        }
        let srf = sr as f32;
        Some(ProgramBus {
            sr: srf,
            playhead: 0,
            pre: Cascade::new(),
            split: Cascade::new(),
            curves: [Vec::new(), Vec::new(), Vec::new()],
            hz: 200.0,
            guide: Vec::new(),
            guide_ch: 1,
            guide_scale: 0.0,
            guide_ready: false,
            staging: vec![0; CHUNK_FRAMES * 2],
            duck_on: true,
            bed_tgt: 1.0,
            bed_cur: 1.0,
            guide_tgt: 1.0,
            guide_cur: 1.0,
            glide: 1.0 - (-1.0 / (GLIDE_TAU_S * srf)).exp(),
            meter: Meter::new(sr as f64),
            meters: [-120.0; N_METERS],
            in_l: [0.0; BLOCK],
            in_r: [0.0; BLOCK],
            out_l: [0.0; BLOCK],
            out_r: [0.0; BLOCK],
        })
    }

    /// which: 0 = pre (carve, high-pass), 1 = split (the speech band).
    pub fn sos_clear(&mut self, which: u32) {
        if which == 0 { self.pre = Cascade::new() } else { self.split = Cascade::new() }
    }

    pub fn sos_push(&mut self, which: u32, b0: f64, b1: f64, b2: f64, a1: f64, a2: f64) -> i32 {
        if ![b0, b1, b2, a1, a2].iter().all(|v| v.is_finite()) {
            return -1;
        }
        let s = Sos { b0, b1, b2, a1, a2 };
        if which == 0 { self.pre.push(s) } else { self.split.push(s) }
    }

    /// Room for `n` points of each curve at `hz` points a second; the host then writes them through `curve_ptr`.
    pub fn curves_alloc(&mut self, n: u32, hz: f32) -> i32 {
        if n == 0 || !(hz > 0.0) {
            for c in &mut self.curves {
                c.clear();
            }
            return 0;
        }
        self.hz = hz;
        for c in &mut self.curves {
            c.clear();
            c.resize(n as usize, 1.0);
        }
        n as i32
    }

    pub fn curve_ptr(&mut self, which: u32) -> *mut f32 {
        match self.curves.get_mut(which as usize) {
            Some(c) if !c.is_empty() => c.as_mut_ptr(),
            _ => core::ptr::null_mut(),
        }
    }

    pub fn guide_begin(&mut self, frames: u32, channels: u32, scale: f32) -> i32 {
        self.guide_ready = false;
        self.guide.clear();
        self.guide_ch = if channels >= 2 { 2 } else { 1 };
        self.guide_scale = if scale.is_finite() { scale } else { 0.0 };
        self.guide.reserve_exact(frames as usize * self.guide_ch);
        0
    }

    pub fn chunk_ptr(&mut self) -> *mut i16 {
        self.staging.as_mut_ptr()
    }

    pub fn guide_append(&mut self, n_frames: u32) -> i32 {
        let n = (n_frames as usize).min(CHUNK_FRAMES) * self.guide_ch;
        self.guide.extend_from_slice(&self.staging[..n]);
        (self.guide.len() / self.guide_ch) as i32
    }

    pub fn guide_end(&mut self) {
        self.guide_ready = true;
    }

    pub fn set(&mut self, duck_on: u32, bed_gain: f32, guide_gain: f32) {
        self.duck_on = duck_on != 0;
        self.bed_tgt = if bed_gain.is_finite() { bed_gain.clamp(0.0, 16.0) } else { 1.0 };
        self.guide_tgt = if guide_gain.is_finite() { guide_gain.clamp(0.0, 16.0) } else { 1.0 };
    }

    pub fn seek(&mut self, pos: u32) {
        self.playhead = pos as usize;
        self.pre.reset();
        self.split.reset();
        self.meter.reset();
        self.meters = [-120.0; N_METERS];
    }

    #[inline(always)]
    fn curve_at(&self, which: usize, x: f32) -> f32 {
        let c = &self.curves[which];
        let n = c.len();
        if n == 0 {
            return 1.0;
        }
        if x <= 0.0 {
            return c[0];
        }
        let i = x as usize;
        if i + 1 >= n {
            return c[n - 1];
        }
        let f = x - i as f32;
        c[i] + (c[i + 1] - c[i]) * f
    }

    pub fn render_128(&mut self, playing: u32) -> u32 {
        let run = playing != 0;
        let pos0 = self.playhead;
        let step = self.hz / self.sr;
        let mut acc = 0.0f32;
        let (mut last_rest, mut last_band) = (1.0f32, 1.0f32);
        for i in 0..BLOCK {
            let p = if run { pos0 + i } else { pos0 };
            let x = p as f32 * step;
            let shape = self.curve_at(2, x);
            let (gr, gb) = if self.duck_on { (self.curve_at(0, x), self.curve_at(1, x)) } else { (1.0, 1.0) };
            last_rest = gr * shape;
            last_band = gb * shape;
            self.bed_cur += self.glide * (self.bed_tgt - self.bed_cur);
            self.guide_cur += self.glide * (self.guide_tgt - self.guide_cur);
            let mut o = [0.0f32; 2];
            let ins = [self.in_l[i], self.in_r[i]];
            for ch in 0..2 {
                let m = self.pre.run(ch, ins[ch] as f64);
                let b = self.split.run(ch, m);
                let y = (m - b) * last_rest as f64 + b * last_band as f64;
                o[ch] = flush(y as f32 * self.bed_cur);
            }
            if run && self.guide_ready {
                let frames = self.guide.len() / self.guide_ch;
                if p < frames {
                    let k = p * self.guide_ch;
                    let gl = self.guide[k] as f32 * self.guide_scale;
                    let gr2 = if self.guide_ch == 2 { self.guide[k + 1] as f32 * self.guide_scale } else { gl };
                    o[0] += gl * self.guide_cur;
                    o[1] += gr2 * self.guide_cur;
                }
            }
            self.out_l[i] = o[0];
            self.out_r[i] = o[1];
            acc += o[0] + o[1];
            if run {
                self.meter.push(o[0], o[1]);
            }
        }
        if !acc.is_finite() {
            self.out_l = [0.0; BLOCK];
            self.out_r = [0.0; BLOCK];
            self.pre.reset();
            self.split.reset();
        }
        if run {
            self.playhead = self.playhead.saturating_add(BLOCK).min(u32::MAX as usize);
        }
        let db = |g: f32| if g > 1e-6 { 20.0 * g.log10() } else { -120.0 };
        let pk = self.meter.peak;
        self.meters = [
            self.meter.momentary,
            self.meter.short,
            self.meter.integrated,
            if pk > 1e-6 { 20.0 * pk.log10() } else { -120.0 },
            db(last_rest),
            db(last_band),
            db(self.bed_cur),
            self.playhead as f32 / self.sr,
        ];
        self.playhead as u32
    }

    pub fn meters_ptr(&self) -> *const f32 {
        self.meters.as_ptr()
    }

    pub fn playhead(&self) -> u32 {
        self.playhead as u32
    }
}

// ------------------------------------------------------------------------------------------------ the C ABI
static mut PROGRAM: Option<ProgramBus> = None;

#[inline]
#[allow(static_mut_refs)]
fn bus() -> Option<&'static mut ProgramBus> {
    unsafe { PROGRAM.as_mut() }
}

#[no_mangle]
pub extern "C" fn program_init(sr: u32) -> i32 {
    match ProgramBus::new(sr) {
        Some(b) => {
            unsafe { PROGRAM = Some(b) };
            0
        }
        None => -1,
    }
}

#[no_mangle]
pub extern "C" fn program_sos_clear(which: u32) {
    if let Some(b) = bus() { b.sos_clear(which) }
}

#[no_mangle]
pub extern "C" fn program_sos_push(which: u32, b0: f64, b1: f64, b2: f64, a1: f64, a2: f64) -> i32 {
    bus().map_or(-1, |b| b.sos_push(which, b0, b1, b2, a1, a2))
}

#[no_mangle]
pub extern "C" fn program_curves_alloc(n: u32, hz: f32) -> i32 {
    bus().map_or(-1, |b| b.curves_alloc(n, hz))
}

#[no_mangle]
pub extern "C" fn program_curve_ptr(which: u32) -> *mut f32 {
    bus().map_or(core::ptr::null_mut(), |b| b.curve_ptr(which))
}

#[no_mangle]
pub extern "C" fn program_guide_begin(frames: u32, channels: u32, scale: f32) -> i32 {
    bus().map_or(-1, |b| b.guide_begin(frames, channels, scale))
}

#[no_mangle]
pub extern "C" fn program_chunk_ptr() -> *mut i16 {
    bus().map_or(core::ptr::null_mut(), |b| b.chunk_ptr())
}

#[no_mangle]
pub extern "C" fn program_guide_append(n_frames: u32) -> i32 {
    bus().map_or(-1, |b| b.guide_append(n_frames))
}

#[no_mangle]
pub extern "C" fn program_guide_end() {
    if let Some(b) = bus() { b.guide_end() }
}

#[no_mangle]
pub extern "C" fn program_set(duck_on: u32, bed_gain: f32, guide_gain: f32) {
    if let Some(b) = bus() { b.set(duck_on, bed_gain, guide_gain) }
}

#[no_mangle]
pub extern "C" fn program_seek(pos: u32) {
    if let Some(b) = bus() { b.seek(pos) }
}

#[no_mangle]
pub extern "C" fn program_in_left_ptr() -> *mut f32 {
    bus().map_or(core::ptr::null_mut(), |b| b.in_l.as_mut_ptr())
}

#[no_mangle]
pub extern "C" fn program_in_right_ptr() -> *mut f32 {
    bus().map_or(core::ptr::null_mut(), |b| b.in_r.as_mut_ptr())
}

#[no_mangle]
pub extern "C" fn program_out_left_ptr() -> *const f32 {
    bus().map_or(core::ptr::null(), |b| b.out_l.as_ptr())
}

#[no_mangle]
pub extern "C" fn program_out_right_ptr() -> *const f32 {
    bus().map_or(core::ptr::null(), |b| b.out_r.as_ptr())
}

#[no_mangle]
pub extern "C" fn program_render_128(playing: u32) -> u32 {
    bus().map_or(0, |b| b.render_128(playing))
}

#[no_mangle]
pub extern "C" fn program_meters_ptr() -> *const f32 {
    bus().map_or(core::ptr::null(), |b| b.meters_ptr())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(bus: &mut ProgramBus, l: &[f32], r: &[f32]) -> (Vec<f32>, Vec<f32>) {
        let (mut ol, mut or) = (Vec::new(), Vec::new());
        for k in 0..l.len() / BLOCK {
            bus.in_l.copy_from_slice(&l[k * BLOCK..(k + 1) * BLOCK]);
            bus.in_r.copy_from_slice(&r[k * BLOCK..(k + 1) * BLOCK]);
            bus.render_128(1);
            ol.extend_from_slice(&bus.out_l);
            or.extend_from_slice(&bus.out_r);
        }
        (ol, or)
    }

    #[test]
    fn no_curves_no_filters_is_a_wire() {
        let mut b = ProgramBus::new(48000).unwrap();
        let x: Vec<f32> = (0..BLOCK * 8).map(|i| ((i as f32) * 0.01).sin() * 0.5).collect();
        let (l, _r) = run(&mut b, &x, &x);
        for (a, y) in x.iter().zip(&l) {
            assert!((a - y).abs() < 1e-6);
        }
    }

    #[test]
    fn the_curves_are_interpolated_at_the_playhead() {
        let mut b = ProgramBus::new(48000).unwrap();
        b.curves_alloc(3, 10.0); // points at 0, 0.1, 0.2 s
        b.curves[0].copy_from_slice(&[1.0, 0.5, 0.5]);
        b.curves[1].copy_from_slice(&[1.0, 0.5, 0.5]);
        b.curves[2].copy_from_slice(&[1.0, 1.0, 1.0]);
        let x = vec![1.0f32; 48000 / 10 * 2];
        let n = x.len() / BLOCK * BLOCK;
        let (l, _r) = run(&mut b, &x[..n], &x[..n]);
        assert!((l[2400] - 0.75).abs() < 1e-3, "half way between 1.0 and 0.5: {}", l[2400]);
        assert!((l[n - 1] - 0.5).abs() < 1e-3);
    }

    #[test]
    fn a_1k_sine_at_minus_20_dbfs_rms_in_both_channels_reads_minus_17_lufs() {
        // BS.1770: a 997 Hz sine at -20 dBFS RMS reads about -20 LUFS in one channel; the second channel adds 3.01 dB
        let mut b = ProgramBus::new(48000).unwrap();
        let a = 0.1f32 * 2f32.sqrt();
        let x: Vec<f32> = (0..48000 * 5).map(|i| a * (2.0 * core::f32::consts::PI * 997.0 * i as f32 / 48000.0).sin()).collect();
        let n = x.len() / BLOCK * BLOCK;
        run(&mut b, &x[..n], &x[..n]);
        let integ = b.meters[2];
        assert!((integ - (-16.99)).abs() < 0.1, "integrated {}", integ);
        assert!((b.meters[1] - integ).abs() < 0.1);
    }
}

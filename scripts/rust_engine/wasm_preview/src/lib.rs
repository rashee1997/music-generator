//! Lightweight `wasm32` (`extern "C"`) preview DSP engine for the browser `AudioWorklet`.
//!
//! What it does per 128-sample block, with no heap allocation and no JS calls inside `render_128()`:
//! - plays every stem from its own buffer (16-bit interleaved, mono or stereo, scaled by the stem's peak),
//!   starting at the stem's `start` frame, so a stem's leading silence costs no memory;
//! - places it with the speaker preview's balance pan (L x cos(th) sqrt2, R x sin(th) sqrt2, th = (pan + 1) pi / 4,
//!   pan = cos(el) sin(az)), the engine's direct-gain distance law and a one-pole air low-pass, all of them smoothed
//!   per sample (a pose update is a glide, never a 128-sample ramp, so a moving part has no zipper or pitch wobble);
//! - sends each stem to one shared room by its own send level (8-line Hadamard FDN tuned from `rt60_s`, damped, with
//!   a 150 Hz high-pass on the return), and exports a per-stem RMS meter.
//!
//! Loading never blocks the audio thread for long: the worklet copies a stem in chunks through a fixed staging buffer
//! (`stem_begin` / `stem_chunk_ptr` / `stem_append` / `stem_end`), a few chunks per render quantum. A stem plays only
//! once it is complete, and fades in over the smoothing time.

use core::f32::consts::{FRAC_PI_4, PI, SQRT_2};

const BLOCK: usize = 128;
const CHUNK_FRAMES: usize = 16384;
const DENORM_FLUSH: f32 = 1e-18;
const SMOOTH_TAU_S: f32 = 0.015; // pose / gain glide time constant
const MAX_STEMS: usize = 256;

const FDN_N: usize = 8;
// Base FDN delay lengths at 44.1 kHz (23 to 66 ms, mutually prime): dense enough not to ring metallic.
const FDN_BASE_DELAYS: [usize; FDN_N] = [1031, 1327, 1523, 1801, 2053, 2311, 2633, 2903];
const FDN_INJECT: f32 = 0.5;
const FDN_OUT: f32 = 0.5;
const ROOM_HP_HZ: f32 = 150.0;

#[inline(always)]
fn flush(x: f32) -> f32 {
    // wasm keeps subnormals; adding and removing a tiny constant rounds them to zero on quiet tails
    (x + DENORM_FLUSH) - DENORM_FLUSH
}

struct Stem {
    data: Vec<i16>,
    channels: usize,
    start: usize,
    frames: usize,
    scale: f32,
    ready: bool,
    air_zl: f32,
    air_zr: f32,
    cur_gl: f32,
    cur_gr: f32,
    cur_gs: f32,
    cur_air: f32,
    tgt_gl: f32,
    tgt_gr: f32,
    tgt_gs: f32,
    tgt_air: f32,
}

impl Stem {
    fn new() -> Self {
        Self {
            data: Vec::new(),
            channels: 1,
            start: 0,
            frames: 0,
            scale: 0.0,
            ready: false,
            air_zl: 0.0,
            air_zr: 0.0,
            cur_gl: 0.0,
            cur_gr: 0.0,
            cur_gs: 0.0,
            cur_air: 1.0,
            tgt_gl: 0.0,
            tgt_gr: 0.0,
            tgt_gs: 0.0,
            tgt_air: 1.0,
        }
    }

    #[inline]
    fn filled_frames(&self) -> usize {
        self.data.len() / self.channels
    }

    fn snap(&mut self) {
        self.cur_gl = self.tgt_gl;
        self.cur_gr = self.tgt_gr;
        self.cur_gs = self.tgt_gs;
        self.cur_air = self.tgt_air;
    }

    fn settled(&self) -> bool {
        const EPS: f32 = 1e-4; // a -80 dB step: inaudible, and the glide ends
        (self.cur_gl - self.tgt_gl).abs() < EPS
            && (self.cur_gr - self.tgt_gr).abs() < EPS
            && (self.cur_gs - self.tgt_gs).abs() < EPS
            && (self.cur_air - self.tgt_air).abs() < EPS
    }
}

struct FdnRoom {
    lines: [Vec<f32>; FDN_N],
    pos: [usize; FDN_N],
    lp: [f32; FDN_N],
    fb: [f32; FDN_N],
    damp_a: f32,
    hp_a: f32,
    hp_xl: f32,
    hp_yl: f32,
    hp_xr: f32,
    hp_yr: f32,
    wet_cur: f32,
    wet_tgt: f32,
    active: bool,
}

impl FdnRoom {
    fn new(sr: f32) -> Self {
        let scale = (sr / 44100.0).max(0.25);
        let lines: [Vec<f32>; FDN_N] = core::array::from_fn(|i| {
            let d = ((FDN_BASE_DELAYS[i] as f32) * scale).round().max(64.0) as usize;
            vec![0.0; d]
        });
        let sr_safe = sr.max(8000.0);
        let mut r = Self {
            lines,
            pos: [0; FDN_N],
            lp: [0.0; FDN_N],
            fb: [0.0; FDN_N],
            damp_a: (1.0 - (-2.0 * PI * 6500.0 / sr_safe).exp()).clamp(0.05, 0.99),
            hp_a: (-2.0 * PI * ROOM_HP_HZ / sr_safe).exp(),
            hp_xl: 0.0,
            hp_yl: 0.0,
            hp_xr: 0.0,
            hp_yr: 0.0,
            wet_cur: 0.0,
            wet_tgt: 0.0,
            active: false,
        };
        r.set_params(sr, 1.2, 0.0);
        r
    }

    fn set_params(&mut self, sr: f32, rt60_s: f32, wet_gain: f32) {
        let rt = if rt60_s.is_finite() { rt60_s.clamp(0.05, 20.0) } else { 1.2 };
        let sr_safe = sr.max(8000.0);
        for i in 0..FDN_N {
            let d = self.lines[i].len() as f32;
            // g = 10^(-3 d / (sr rt60)): -60 dB after rt60 seconds of round trips
            self.fb[i] = 10.0_f32.powf(-3.0 * d / (sr_safe * rt)).clamp(0.0, 0.995);
        }
        self.wet_tgt = if wet_gain.is_finite() { wet_gain.clamp(0.0, 2.0) } else { 0.0 };
    }

    fn clear(&mut self) {
        for line in &mut self.lines {
            line.fill(0.0);
        }
        self.pos = [0; FDN_N];
        self.lp = [0.0; FDN_N];
        self.hp_xl = 0.0;
        self.hp_yl = 0.0;
        self.hp_xr = 0.0;
        self.hp_yr = 0.0;
    }

    #[inline]
    fn process_sample(&mut self, in_l: f32, in_r: f32) -> (f32, f32) {
        let mut y = [0.0_f32; FDN_N];
        for i in 0..FDN_N {
            let raw = self.lines[i][self.pos[i]];
            let lp = flush(self.lp[i] + self.damp_a * (raw - self.lp[i]));
            self.lp[i] = lp;
            y[i] = lp * self.fb[i];
        }
        // 8x8 Hadamard (fast Walsh-Hadamard butterflies), scaled to stay orthogonal
        let mut h = y;
        let mut span = 1;
        while span < FDN_N {
            let mut i = 0;
            while i < FDN_N {
                for j in i..i + span {
                    let a = h[j];
                    let b = h[j + span];
                    h[j] = a + b;
                    h[j + span] = a - b;
                }
                i += span * 2;
            }
            span *= 2;
        }
        const NORM: f32 = 0.353_553_38; // 1 / sqrt(8)
        for i in 0..FDN_N {
            let inj = if i & 1 == 0 { in_l } else { in_r };
            let p = self.pos[i];
            self.lines[i][p] = flush(h[i] * NORM + inj * FDN_INJECT);
            let next = p + 1;
            self.pos[i] = if next >= self.lines[i].len() { 0 } else { next };
        }
        let wl = FDN_OUT * (y[0] - y[2] + y[4] - y[6]);
        let wr = FDN_OUT * (y[1] - y[3] + y[5] - y[7]);
        // one-pole high-pass on the return: the room does not pile up the stems' low end
        let a = self.hp_a;
        let yl = flush(a * (self.hp_yl + wl - self.hp_xl));
        let yr = flush(a * (self.hp_yr + wr - self.hp_xr));
        self.hp_xl = wl;
        self.hp_yl = yl;
        self.hp_xr = wr;
        self.hp_yr = yr;
        (yl, yr)
    }
}

/// The mix's distance law (`mix.distance_law`): direct gain 1 / (1 + falloff (d - 1)), and beyond `air_ref` m a one-pole
/// air low-pass at max(air_min_hz, min(0.45 sr, 22000 / (1 + air_damp (d - air_ref)))). Defaults are the engine's.
#[derive(Clone, Copy)]
struct DistanceLaw {
    falloff: f32,
    air_ref: f32,
    air_damp: f32,
    air_min_hz: f32,
}

impl Default for DistanceLaw {
    fn default() -> Self {
        Self { falloff: 0.18, air_ref: 1.5, air_damp: 0.4, air_min_hz: 3200.0 }
    }
}

pub struct PreviewEngine {
    sr: f32,
    law: DistanceLaw,
    smooth_a: f32,
    playhead: usize,
    stems: Vec<Stem>,
    stem_rms: Vec<f32>,
    room: FdnRoom,
    staging: Vec<i16>,
    send_l: [f32; BLOCK],
    send_r: [f32; BLOCK],
    out_l: [f32; BLOCK],
    out_r: [f32; BLOCK],
}

impl PreviewEngine {
    pub fn new(sr: u32, num_stems: u32, _max_samples: u32) -> Option<Self> {
        if sr < 8000 || num_stems == 0 {
            return None;
        }
        let n = (num_stems as usize).min(MAX_STEMS);
        let srf = sr as f32;
        Some(Self {
            sr: srf,
            law: DistanceLaw::default(),
            smooth_a: 1.0 - (-1.0 / (SMOOTH_TAU_S * srf)).exp(),
            playhead: 0,
            stems: (0..n).map(|_| Stem::new()).collect(),
            stem_rms: vec![0.0; n],
            room: FdnRoom::new(srf),
            staging: vec![0; CHUNK_FRAMES * 2],
            send_l: [0.0; BLOCK],
            send_r: [0.0; BLOCK],
            out_l: [0.0; BLOCK],
            out_r: [0.0; BLOCK],
        })
    }

    /// Start loading a stem: `frames` frames of `channels` (1 or 2) interleaved i16, playing from frame `start`,
    /// each sample worth `scale` (the stem's peak / 32767). Reserves the memory; nothing plays until `stem_end`.
    pub fn stem_begin(&mut self, idx: u32, start: u32, frames: u32, channels: u32, scale: f32) -> i32 {
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        let ch = if channels >= 2 { 2 } else { 1 };
        s.ready = false;
        s.data.clear();
        s.channels = ch;
        s.start = start as usize;
        s.frames = frames as usize;
        s.scale = if scale.is_finite() && scale > 0.0 { scale } else { 0.0 };
        s.air_zl = 0.0;
        s.air_zr = 0.0;
        let want = (frames as usize).saturating_mul(ch);
        if want > s.data.capacity() {
            s.data.shrink_to_fit();
            if s.data.try_reserve_exact(want).is_err() {
                s.frames = 0;
                return -2;
            }
        }
        0
    }

    pub fn stem_chunk_ptr(&mut self) -> *mut i16 {
        self.staging.as_mut_ptr()
    }

    /// Append `n_frames` frames from the staging buffer. Returns the frames loaded so far, or a negative error.
    pub fn stem_append(&mut self, idx: u32, n_frames: u32) -> i32 {
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        let n = (n_frames as usize).min(CHUNK_FRAMES);
        let have = s.filled_frames();
        if have + n > s.frames {
            return -3;
        }
        s.data.extend_from_slice(&self.staging[..n * s.channels]);
        s.filled_frames() as i32
    }

    /// Mark a stem complete; it fades in from silence over the glide time.
    pub fn stem_end(&mut self, idx: u32) -> i32 {
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        s.frames = s.filled_frames();
        s.ready = true;
        s.cur_gl = 0.0;
        s.cur_gr = 0.0;
        s.cur_gs = 0.0;
        s.frames as i32
    }

    pub fn stem_clear(&mut self, idx: u32) {
        if let Some(s) = self.stems.get_mut(idx as usize) {
            s.ready = false;
            s.data = Vec::new();
            s.frames = 0;
        }
    }

    pub fn set_stem_pose(
        &mut self,
        stem_idx: u32,
        az_rad: f32,
        el_rad: f32,
        dist_m: f32,
        gain: f32,
        muted: u32,
        send: f32,
    ) {
        let sr = self.sr;
        let law = self.law;
        let Some(s) = self.stems.get_mut(stem_idx as usize) else { return };
        if muted != 0 || !gain.is_finite() || gain <= 0.0 {
            s.tgt_gl = 0.0;
            s.tgt_gr = 0.0;
            s.tgt_gs = 0.0;
            return;
        }
        let az = if az_rad.is_finite() { az_rad } else { 0.0 };
        let el = if el_rad.is_finite() { el_rad } else { 0.0 };
        let d = if dist_m.is_finite() { dist_m.max(0.5) } else { 1.5 };
        let g = gain.clamp(0.0, 8.0);

        // direct gain 1 / (1 + falloff (d - 1)) (dsp_utils._direct_gain); balance pan as the speaker preview
        let dist_gain = if d > 1.0 { 1.0 / (1.0 + law.falloff * (d - 1.0)) } else { 1.0 };
        let pan = (el.cos() * az.sin()).clamp(-1.0, 1.0);
        let th = (pan + 1.0) * FRAC_PI_4;
        s.tgt_gl = g * dist_gain * th.cos() * SQRT_2;
        s.tgt_gr = g * dist_gain * th.sin() * SQRT_2;
        s.tgt_gs = g * if send.is_finite() { send.clamp(0.0, 4.0) } else { 0.0 };

        // air: max(min_hz, min(0.45 sr, 22000 / (1 + damp (d - ref)))) beyond the reference (dsp_utils._air_absorb)
        s.tgt_air = if d <= law.air_ref {
            1.0
        } else {
            let fc = (22000.0 / (1.0 + law.air_damp * (d - law.air_ref))).max(law.air_min_hz).min(sr * 0.45);
            (1.0 - (-2.0 * PI * fc / sr).exp()).clamp(0.01, 1.0)
        };
    }

    pub fn set_distance_law(&mut self, falloff: f32, air_ref: f32, air_damp: f32, air_min_hz: f32) {
        let d = DistanceLaw::default();
        let ok = |v: f32, lo: f32, hi: f32, def: f32| if v.is_finite() { v.clamp(lo, hi) } else { def };
        self.law = DistanceLaw {
            falloff: ok(falloff, 0.0, 10.0, d.falloff),
            air_ref: ok(air_ref, 0.1, 100.0, d.air_ref),
            air_damp: ok(air_damp, 0.0, 10.0, d.air_damp),
            air_min_hz: ok(air_min_hz, 20.0, 22000.0, d.air_min_hz),
        };
    }

    pub fn set_room(&mut self, rt60_s: f32, wet_gain: f32) {
        self.room.set_params(self.sr, rt60_s, wet_gain);
    }

    pub fn seek(&mut self, sample_pos: u32) {
        self.playhead = sample_pos as usize;
        for s in &mut self.stems {
            s.air_zl = 0.0;
            s.air_zr = 0.0;
        }
        self.stem_rms.fill(0.0);
        self.room.clear();
        self.room.active = false;
    }

    pub fn render_128(&mut self, playing: u32) -> u32 {
        self.out_l = [0.0; BLOCK];
        self.out_r = [0.0; BLOCK];
        if playing == 0 {
            self.stem_rms.fill(0.0);
            return self.playhead as u32;
        }
        self.send_l = [0.0; BLOCK];
        self.send_r = [0.0; BLOCK];
        let inv_n = 1.0 / (BLOCK as f32);
        let pos0 = self.playhead;
        let sa = self.smooth_a;
        let mut any_send = false;

        for (si, s) in self.stems.iter_mut().enumerate() {
            let end = s.start + s.filled_frames();
            let silent_gain = s.cur_gl == 0.0 && s.cur_gr == 0.0 && s.cur_gs == 0.0
                && s.tgt_gl == 0.0 && s.tgt_gr == 0.0 && s.tgt_gs == 0.0;
            if !s.ready || s.scale == 0.0 || pos0 + BLOCK <= s.start || pos0 >= end || silent_gain {
                // nothing to hear: take the target at once (no audio, so no click)
                s.snap();
                self.stem_rms[si] = 0.0;
                continue;
            }
            let i0 = s.start.saturating_sub(pos0);
            let i1 = (end - pos0).min(BLOCK);
            let ch = s.channels;
            let scale = s.scale;
            let data = &s.data[..];
            let mut sq = 0.0_f32;

            if s.settled() && s.cur_air >= 0.9999 {
                // steady and unfiltered: a plain gain per channel
                let (gl, gr, gs) = (s.cur_gl, s.cur_gr, s.cur_gs);
                any_send |= gs > 0.0;
                for i in i0..i1 {
                    let k = (pos0 + i - s.start) * ch;
                    let xl = data[k] as f32 * scale;
                    let xr = if ch == 2 { data[k + 1] as f32 * scale } else { xl };
                    let ol = xl * gl;
                    let or = xr * gr;
                    self.out_l[i] += ol;
                    self.out_r[i] += or;
                    self.send_l[i] += xl * gs;
                    self.send_r[i] += xr * gs;
                    sq += ol * ol + or * or;
                }
                s.air_zl = 0.0;
                s.air_zr = 0.0;
            } else {
                let (mut gl, mut gr, mut gs, mut aa) = (s.cur_gl, s.cur_gr, s.cur_gs, s.cur_air);
                let (tgl, tgr, tgs, taa) = (s.tgt_gl, s.tgt_gr, s.tgt_gs, s.tgt_air);
                let (mut zl, mut zr) = (s.air_zl, s.air_zr);
                for i in i0..i1 {
                    gl += sa * (tgl - gl);
                    gr += sa * (tgr - gr);
                    gs += sa * (tgs - gs);
                    aa += sa * (taa - aa);
                    let k = (pos0 + i - s.start) * ch;
                    let xl = data[k] as f32 * scale;
                    let xr = if ch == 2 { data[k + 1] as f32 * scale } else { xl };
                    zl = flush(zl + aa * (xl - zl));
                    zr = flush(zr + aa * (xr - zr));
                    let ol = zl * gl;
                    let or = zr * gr;
                    self.out_l[i] += ol;
                    self.out_r[i] += or;
                    self.send_l[i] += xl * gs;
                    self.send_r[i] += xr * gs;
                    sq += ol * ol + or * or;
                }
                any_send |= gs > 0.0 || tgs > 0.0;
                s.cur_gl = gl;
                s.cur_gr = gr;
                s.cur_gs = gs;
                s.cur_air = aa;
                s.air_zl = zl;
                s.air_zr = zr;
                if s.settled() {
                    s.snap();
                }
            }
            self.stem_rms[si] = (0.5 * sq * inv_n).sqrt();
        }

        // Room: fed by the per-stem sends; it keeps ringing after the sends stop until its tail is gone
        let room = &mut self.room;
        if any_send || room.active || room.wet_tgt != room.wet_cur {
            let d_wet = (room.wet_tgt - room.wet_cur) * inv_n;
            let mut wet = room.wet_cur;
            let mut energy = 0.0_f32;
            for i in 0..BLOCK {
                let (rl, rr) = room.process_sample(self.send_l[i], self.send_r[i]);
                self.out_l[i] += rl * wet;
                self.out_r[i] += rr * wet;
                energy += rl * rl + rr * rr;
                wet += d_wet;
            }
            room.wet_cur = room.wet_tgt;
            room.active = any_send || energy > 1e-12;
        }

        // never hand the browser a NaN/inf: one bad block is silence, and the room starts clean
        let mut acc = 0.0_f32;
        for i in 0..BLOCK {
            acc += self.out_l[i] + self.out_r[i];
        }
        if !acc.is_finite() {
            self.out_l = [0.0; BLOCK];
            self.out_r = [0.0; BLOCK];
            self.room.clear();
        }

        self.playhead = self.playhead.saturating_add(BLOCK).min(u32::MAX as usize);
        self.playhead as u32
    }

    pub fn out_left_ptr(&self) -> *const f32 {
        self.out_l.as_ptr()
    }

    pub fn out_right_ptr(&self) -> *const f32 {
        self.out_r.as_ptr()
    }

    pub fn stem_meters_ptr(&self) -> *const f32 {
        self.stem_rms.as_ptr()
    }

    pub fn playhead_samples(&self) -> u32 {
        self.playhead as u32
    }
}

// Single-threaded WASM instance holder
static mut ENGINE: Option<PreviewEngine> = None;

#[inline]
#[allow(static_mut_refs)]
unsafe fn engine_mut() -> Option<&'static mut PreviewEngine> {
    ENGINE.as_mut()
}

macro_rules! with_engine {
    ($default:expr, |$e:ident| $body:expr) => {
        unsafe {
            match engine_mut() {
                Some($e) => $body,
                None => $default,
            }
        }
    };
}

#[no_mangle]
pub extern "C" fn init(sr: u32, num_stems: u32, max_samples: u32) -> i32 {
    match PreviewEngine::new(sr, num_stems, max_samples) {
        Some(eng) => {
            unsafe { ENGINE = Some(eng); }
            0
        }
        None => -1,
    }
}

#[no_mangle]
pub extern "C" fn dispose() {
    unsafe { ENGINE = None; }
}

/// ABI version of this engine; the worklet refuses a build it does not speak.
#[no_mangle]
pub extern "C" fn abi_version() -> u32 {
    2
}

#[no_mangle]
pub extern "C" fn chunk_frames() -> u32 {
    CHUNK_FRAMES as u32
}

#[no_mangle]
pub extern "C" fn stem_begin(idx: u32, start: u32, frames: u32, channels: u32, scale: f32) -> i32 {
    with_engine!(-1, |e| e.stem_begin(idx, start, frames, channels, scale))
}

#[no_mangle]
pub extern "C" fn stem_chunk_ptr() -> *mut i16 {
    with_engine!(core::ptr::null_mut(), |e| e.stem_chunk_ptr())
}

#[no_mangle]
pub extern "C" fn stem_append(idx: u32, n_frames: u32) -> i32 {
    with_engine!(-1, |e| e.stem_append(idx, n_frames))
}

#[no_mangle]
pub extern "C" fn stem_end(idx: u32) -> i32 {
    with_engine!(-1, |e| e.stem_end(idx))
}

#[no_mangle]
pub extern "C" fn stem_clear(idx: u32) {
    with_engine!((), |e| e.stem_clear(idx))
}

#[no_mangle]
pub extern "C" fn set_stem_pose(
    stem_idx: u32,
    az_rad: f32,
    el_rad: f32,
    dist_m: f32,
    gain: f32,
    muted: u32,
    send: f32,
) {
    with_engine!((), |e| e.set_stem_pose(stem_idx, az_rad, el_rad, dist_m, gain, muted, send))
}

#[no_mangle]
pub extern "C" fn set_distance_law(falloff: f32, air_ref: f32, air_damp: f32, air_min_hz: f32) {
    with_engine!((), |e| e.set_distance_law(falloff, air_ref, air_damp, air_min_hz))
}

/// The most stems one engine holds; the host maps no more parts than this.
#[no_mangle]
pub extern "C" fn max_stems() -> u32 {
    MAX_STEMS as u32
}

#[no_mangle]
pub extern "C" fn set_room(rt60_s: f32, wet_gain: f32) {
    with_engine!((), |e| e.set_room(rt60_s, wet_gain))
}

#[no_mangle]
pub extern "C" fn seek(sample_pos: u32) {
    with_engine!((), |e| e.seek(sample_pos))
}

#[no_mangle]
pub extern "C" fn render_128(playing: u32) -> u32 {
    with_engine!(0, |e| e.render_128(playing))
}

#[no_mangle]
pub extern "C" fn out_left_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.out_left_ptr())
}

#[no_mangle]
pub extern "C" fn out_right_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.out_right_ptr())
}

#[no_mangle]
pub extern "C" fn stem_meters_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.stem_meters_ptr())
}

#[no_mangle]
pub extern "C" fn playhead_samples() -> u32 {
    with_engine!(0, |e| e.playhead_samples())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    /// Load `x` (mono f32) or interleaved stereo into a stem the way the worklet does: i16 at the peak's scale, in chunks.
    fn load(eng: &mut PreviewEngine, idx: u32, start: u32, x: &[f32], channels: usize) {
        let peak = x.iter().fold(0.0_f32, |m, v| m.max(v.abs()));
        let scale = if peak > 0.0 { peak / 32767.0 } else { 0.0 };
        let frames = x.len() / channels;
        assert_eq!(eng.stem_begin(idx, start, frames as u32, channels as u32, scale), 0);
        let mut f = 0;
        while f < frames {
            let n = (frames - f).min(CHUNK_FRAMES);
            let p = eng.stem_chunk_ptr();
            let dst = unsafe { core::slice::from_raw_parts_mut(p, n * channels) };
            for (k, d) in dst.iter_mut().enumerate() {
                let v = x[f * channels + k];
                *d = if scale > 0.0 { (v / scale).round().clamp(-32767.0, 32767.0) as i16 } else { 0 };
            }
            assert!(eng.stem_append(idx, n as u32) > 0);
            f += n;
        }
        assert_eq!(eng.stem_end(idx), frames as i32);
    }

    fn sine(n: usize, hz: f32, sr: f32, amp: f32) -> Vec<f32> {
        (0..n).map(|i| (2.0 * PI * hz * i as f32 / sr).sin() * amp).collect()
    }

    fn energy(v: &[f32]) -> f32 {
        v.iter().map(|x| x * x).sum()
    }

    #[test]
    fn empty_stems_produce_exact_silence_no_nans() {
        let mut eng = PreviewEngine::new(44100, 4, 44100).unwrap();
        eng.set_room(1.5, 0.65);
        for i in 0..4 {
            eng.set_stem_pose(i, 0.0, 0.0, 1.5, 1.0, 0, 0.3);
        }
        for _ in 0..10 {
            eng.render_128(1);
            for &v in eng.out_l.iter().chain(eng.out_r.iter()) {
                assert_eq!(v, 0.0);
            }
            assert!(eng.stem_rms.iter().all(|&m| m == 0.0));
        }
    }

    #[test]
    fn append_past_declared_length_is_refused_not_overflowed() {
        let mut eng = PreviewEngine::new(48000, 2, 48000).unwrap();
        assert_eq!(eng.stem_begin(0, 0, 1000, 1, 1.0 / 32767.0), 0);
        assert_eq!(eng.stem_append(0, 1000), 1000);
        assert_eq!(eng.stem_append(0, 1), -3);
        assert_eq!(eng.stems[0].data.len(), 1000);
        assert_eq!(eng.stems[1].data.capacity(), 0);
    }

    #[test]
    fn stem_plays_from_its_start_frame_and_only_when_complete() {
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
        let x = vec![0.5_f32; 48000];
        // half loaded: silent
        let scale = 0.5 / 32767.0;
        assert_eq!(eng.stem_begin(0, 256, 48000, 1, scale), 0);
        let p = eng.stem_chunk_ptr();
        unsafe { core::slice::from_raw_parts_mut(p, 512) }.fill(32767);
        eng.stem_append(0, 512);
        eng.render_128(1);
        assert_eq!(energy(&eng.out_l), 0.0);
        eng.seek(0);
        load(&mut eng, 0, 256, &x, 1);
        eng.render_128(1); // frames 0..128: before start
        eng.render_128(1); // 128..256: before start
        assert_eq!(energy(&eng.out_l), 0.0);
        for _ in 0..40 {
            eng.render_128(1);
        }
        // settled at the centre: balance pan is unity per channel
        assert!((eng.out_l[64] - 0.5).abs() < 1e-3, "got {}", eng.out_l[64]);
        assert!((eng.out_r[64] - 0.5).abs() < 1e-3);
    }

    #[test]
    fn stereo_stem_keeps_its_channels() {
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
        // L = +0.4, R = -0.4: a mono downmix would cancel to silence
        let x: Vec<f32> = (0..8192).flat_map(|_| [0.4_f32, -0.4]).collect();
        load(&mut eng, 0, 0, &x, 2);
        for _ in 0..40 {
            eng.render_128(1);
        }
        assert!((eng.out_l[10] - 0.4).abs() < 1e-3);
        assert!((eng.out_r[10] + 0.4).abs() < 1e-3);
    }

    #[test]
    fn pose_azimuth_distance_mute_and_glides_without_steps() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        load(&mut eng, 0, 0, &sine(96000, 440.0, sr, 0.5), 1);

        eng.set_stem_pose(0, PI * 0.5, 0.0, 1.0, 1.0, 0, 0.0);
        for _ in 0..40 {
            eng.render_128(1);
        }
        let (e_l, e_r) = (energy(&eng.out_l), energy(&eng.out_r));
        assert!(e_r > e_l * 1000.0, "expected R >> L, got L={e_l} R={e_r}");

        // far: quieter, and the move is a glide (no sample-to-sample jump beyond the signal's own slope)
        eng.set_stem_pose(0, 0.0, 0.0, 6.0, 1.0, 0, 0.0);
        let max_slope = 2.0 * PI * 440.0 / sr * 0.5 * SQRT_2;
        let mut prev = eng.out_r[BLOCK - 1];
        for _ in 0..60 {
            eng.render_128(1);
            for &v in &eng.out_r {
                assert!((v - prev).abs() < max_slope * 1.5 + 2e-3, "step {} -> {}", prev, v);
                prev = v;
            }
        }
        assert!(energy(&eng.out_r) < e_r * 0.5, "expected distance attenuation");

        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 1, 0.0);
        for _ in 0..80 {
            eng.render_128(1);
        }
        let e_muted = energy(&eng.out_l) + energy(&eng.out_r);
        assert!(e_muted < 1e-9, "muted energy {e_muted}");
        eng.render_128(1);
        assert_eq!(energy(&eng.out_l), 0.0);
    }

    #[test]
    fn distance_law_comes_from_the_mix() {
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_stem_pose(0, 0.0, 0.0, 5.0, 1.0, 0, 0.0);
        let default_gl = eng.stems[0].tgt_gl;
        eng.set_distance_law(0.5, 1.5, 0.4, 3200.0);
        eng.set_stem_pose(0, 0.0, 0.0, 5.0, 1.0, 0, 0.0);
        assert!(eng.stems[0].tgt_gl < default_gl * 0.6, "steeper falloff should be quieter");
        eng.set_distance_law(0.18, 10.0, 0.4, 3200.0);
        eng.set_stem_pose(0, 0.0, 0.0, 5.0, 1.0, 0, 0.0);
        assert_eq!(eng.stems[0].tgt_air, 1.0, "inside the air reference: no filter");
        eng.set_distance_law(f32::NAN, f32::NAN, f32::NAN, f32::NAN);
        assert_eq!(eng.law.falloff, 0.18);
    }

    #[test]
    fn room_rings_from_sends_and_decays() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_room(1.0, 0.65);
        let mut x = sine(4800, 700.0, sr, 0.5);
        x.extend(std::iter::repeat(0.0).take(4800));
        load(&mut eng, 0, 0, &x, 1);
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.5);
        let mut tail = Vec::new();
        for b in 0..(48000 * 3 / BLOCK) {
            eng.render_128(1);
            if b * BLOCK > 9600 {
                tail.push(energy(&eng.out_l) + energy(&eng.out_r));
            }
        }
        assert!(tail[0] > 0.0, "room should ring after the stem ends");
        let late = tail[tail.len() - 10..].iter().sum::<f32>();
        assert!(late < tail[..10].iter().sum::<f32>() * 1e-4, "room tail should decay");
        assert!(tail.iter().all(|e| e.is_finite()));
    }

    #[test]
    fn bench_24_stereo_stems_with_motion_and_room() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 24, 0).unwrap();
        eng.set_room(1.8, 0.65);
        let x: Vec<f32> = sine(48000, 220.0, sr, 0.3).into_iter().flat_map(|v| [v, -v]).collect();
        for i in 0..24 {
            load(&mut eng, i, 0, &x, 2);
        }
        let iters = 300;
        let t0 = Instant::now();
        for k in 0..iters {
            for i in 0..24 {
                // every stem moving: the worst case for the smoothed path
                eng.set_stem_pose(i, (k as f32 * 0.01 + i as f32).sin(), 0.0, 2.0 + (i as f32) * 0.2, 0.5, 0, 0.3);
            }
            eng.render_128(1);
        }
        let avg_us = t0.elapsed().as_secs_f64() * 1e6 / (iters as f64);
        assert!(avg_us < 1000.0, "render_128 took {avg_us:.1} us (> 1 ms)");
    }
}

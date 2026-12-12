//! Lightweight `wasm32` (`extern "C"`) preview DSP engine for browser `AudioWorklet`.
//!
//! Zero heap allocations and zero JS/JSON parsing inside `render_128()`.
//! Implements per-stem exact buffer allocation (no upfront `num_stems * max_samples` bloat),
//! per-stem ITD/ILD spatialization, 1-pole distance air absorption, denormal-flushed
//! 4-channel Hadamard FDN room tuned from `rt60_s`, and per-stem RMS meter export.

use core::f32::consts::{FRAC_PI_4, PI};

const BLOCK: usize = 128;
const ITD_RING: usize = 64;
const ITD_MASK: usize = ITD_RING - 1;
const HEAD_ITD_MAX_S: f32 = 0.00066; // ~0.66 ms max interaural delay
const DENORM_FLUSH: f32 = 1e-18;

// Base FDN delay lengths at 44.1 kHz (pairwise coprime)
const FDN_BASE_DELAYS: [usize; 4] = [293, 379, 467, 563];

struct StemState {
    buf: Vec<f32>,
    len: usize,
    ring: [f32; ITD_RING],
    ring_pos: usize,
    air_z1: f32,
    cur_gl: f32,
    cur_gr: f32,
    cur_itd_l: f32,
    cur_itd_r: f32,
    cur_air_a: f32,
    tgt_gl: f32,
    tgt_gr: f32,
    tgt_itd_l: f32,
    tgt_itd_r: f32,
    tgt_air_a: f32,
}

impl StemState {
    fn new() -> Self {
        Self {
            buf: Vec::new(),
            len: 0,
            ring: [0.0; ITD_RING],
            ring_pos: 0,
            air_z1: 0.0,
            cur_gl: 0.0,
            cur_gr: 0.0,
            cur_itd_l: 0.0,
            cur_itd_r: 0.0,
            cur_air_a: 1.0,
            tgt_gl: 0.0,
            tgt_gr: 0.0,
            tgt_itd_l: 0.0,
            tgt_itd_r: 0.0,
            tgt_air_a: 1.0,
        }
    }

    fn alloc_exact(&mut self, len: usize) -> Option<*mut f32> {
        self.buf.clear();
        if len == 0 {
            self.len = 0;
            return Some(self.buf.as_mut_ptr());
        }
        if self.buf.capacity() < len {
            self.buf.try_reserve_exact(len - self.buf.capacity()).ok()?;
        }
        self.buf.resize(len, 0.0);
        self.len = len;
        Some(self.buf.as_mut_ptr())
    }
}

struct FdnRoom {
    lines: [Vec<f32>; 4],
    pos: [usize; 4],
    lp: [f32; 4],
    fb: [f32; 4],
    wet_cur: f32,
    wet_tgt: f32,
    damp_a: f32,
}

impl FdnRoom {
    fn new(sr: f32) -> Self {
        let scale = (sr / 44100.0).max(0.25);
        let d0 = ((FDN_BASE_DELAYS[0] as f32) * scale).round().max(16.0) as usize;
        let d1 = ((FDN_BASE_DELAYS[1] as f32) * scale).round().max(16.0) as usize;
        let d2 = ((FDN_BASE_DELAYS[2] as f32) * scale).round().max(16.0) as usize;
        let d3 = ((FDN_BASE_DELAYS[3] as f32) * scale).round().max(16.0) as usize;
        let mut r = Self {
            lines: [vec![0.0; d0], vec![0.0; d1], vec![0.0; d2], vec![0.0; d3]],
            pos: [0; 4],
            lp: [0.0; 4],
            fb: [0.0; 4],
            wet_cur: 0.0,
            wet_tgt: 0.0,
            damp_a: (1.0 - (-2.0 * PI * 6500.0 / sr.max(8000.0)).exp()).clamp(0.05, 0.99),
        };
        r.set_params(sr, 1.2, 0.0);
        r
    }

    fn set_params(&mut self, sr: f32, rt60_s: f32, wet_gain: f32) {
        let rt = rt60_s.clamp(0.05, 20.0);
        let sr_safe = sr.max(8000.0);
        for i in 0..4 {
            let d = self.lines[i].len() as f32;
            // g = 10^(-3 * d / (sr * rt60))
            let exp = -3.0 * d / (sr_safe * rt);
            self.fb[i] = 10.0_f32.powf(exp).clamp(0.0, 0.995);
        }
        self.wet_tgt = if wet_gain.is_finite() { wet_gain.clamp(0.0, 2.0) } else { 0.0 };
    }

    fn clear(&mut self) {
        for line in &mut self.lines {
            line.fill(0.0);
        }
        self.pos = [0; 4];
        self.lp = [0.0; 4];
    }

    #[inline]
    fn process_sample(&mut self, in_l: f32, in_r: f32, wet: f32) -> (f32, f32) {
        let mut y = [0.0_f32; 4];
        for i in 0..4 {
            let p = self.pos[i];
            let raw = self.lines[i][p];
            // +DENORM_FLUSH - DENORM_FLUSH flushes FPU subnormals on quiet tails
            let lp = (self.lp[i] + self.damp_a * (raw - self.lp[i])) + DENORM_FLUSH - DENORM_FLUSH;
            self.lp[i] = lp;
            y[i] = lp * self.fb[i];
        }
        // 4x4 Hadamard matrix * 0.5 (orthogonal)
        let s01 = y[0] + y[1];
        let d01 = y[0] - y[1];
        let s23 = y[2] + y[3];
        let d23 = y[2] - y[3];
        let h = [
            0.5 * (s01 + s23),
            0.5 * (d01 + d23),
            0.5 * (s01 - s23),
            0.5 * (d01 - d23),
        ];
        let inj = [in_l, in_r, 0.70710677 * (in_l + in_r), 0.70710677 * (in_l - in_r)];
        for i in 0..4 {
            let p = self.pos[i];
            self.lines[i][p] = (h[i] + inj[i] * 0.35) + DENORM_FLUSH - DENORM_FLUSH;
            let next = p + 1;
            self.pos[i] = if next >= self.lines[i].len() { 0 } else { next };
        }
        let rev_l = 0.5 * (y[0] + y[2]);
        let rev_r = 0.5 * (y[1] + y[3]);
        (rev_l * wet, rev_r * wet)
    }
}

pub struct PreviewEngine {
    sr: f32,
    max_samples: usize,
    playhead: usize,
    stems: Vec<StemState>,
    stem_rms: Vec<f32>,
    room: FdnRoom,
    out_l: [f32; BLOCK],
    out_r: [f32; BLOCK],
}

impl PreviewEngine {
    pub fn new(sr: u32, num_stems: u32, max_samples: u32) -> Option<Self> {
        if sr < 8000 || num_stems == 0 || max_samples == 0 {
            return None;
        }
        let n = (num_stems as usize).min(128);
        let max_s = max_samples as usize;
        let mut stems = Vec::with_capacity(n);
        for _ in 0..n {
            stems.push(StemState::new());
        }
        Some(Self {
            sr: sr as f32,
            max_samples: max_s,
            playhead: 0,
            stems,
            stem_rms: vec![0.0; n],
            room: FdnRoom::new(sr as f32),
            out_l: [0.0; BLOCK],
            out_r: [0.0; BLOCK],
        })
    }

    pub fn stem_buf_ptr(&mut self, stem_idx: u32, len: u32) -> *mut f32 {
        let idx = stem_idx as usize;
        if idx >= self.stems.len() {
            return core::ptr::null_mut();
        }
        let clamped = (len as usize).min(self.max_samples);
        self.stems[idx].alloc_exact(clamped).unwrap_or(core::ptr::null_mut())
    }

    pub fn set_stem_pose(
        &mut self,
        stem_idx: u32,
        az_rad: f32,
        el_rad: f32,
        dist_m: f32,
        gain: f32,
        muted: u32,
    ) {
        let idx = stem_idx as usize;
        if idx >= self.stems.len() {
            return;
        }
        let s = &mut self.stems[idx];
        if muted != 0 || !gain.is_finite() || gain <= 0.0 {
            s.tgt_gl = 0.0;
            s.tgt_gr = 0.0;
            return;
        }
        let az = if az_rad.is_finite() { az_rad } else { 0.0 };
        let el = if el_rad.is_finite() { el_rad } else { 0.0 };
        let d = if dist_m.is_finite() { dist_m.max(0.5) } else { 1.5 };
        let g = gain.clamp(0.0, 4.0);

        let dist_gain = if d > 1.0 { 1.0 / (1.0 + 0.18 * (d - 1.0)) } else { 1.0 };
        let pan = (el.cos() * az.sin()).clamp(-1.0, 1.0);
        let th = (pan + 1.0) * FRAC_PI_4;
        s.tgt_gl = g * dist_gain * th.cos();
        s.tgt_gr = g * dist_gain * th.sin();

        let itd_s = HEAD_ITD_MAX_S * pan.abs();
        let itd_samp = (itd_s * self.sr).min((ITD_RING - 2) as f32);
        if pan >= 0.0 {
            s.tgt_itd_l = itd_samp;
            s.tgt_itd_r = 0.0;
        } else {
            s.tgt_itd_l = 0.0;
            s.tgt_itd_r = itd_samp;
        }

        if d <= 1.5 {
            s.tgt_air_a = 1.0;
        } else {
            let fc = (22000.0 / (1.0 + 0.4 * (d - 1.5))).clamp(3200.0, self.sr * 0.45);
            s.tgt_air_a = (1.0 - (-2.0 * PI * fc / self.sr).exp()).clamp(0.01, 1.0);
        }
    }

    pub fn set_room(&mut self, rt60_s: f32, wet_gain: f32) {
        self.room.set_params(self.sr, rt60_s, wet_gain);
    }

    pub fn seek(&mut self, sample_pos: u32) {
        self.playhead = (sample_pos as usize).min(self.max_samples);
        for s in &mut self.stems {
            s.ring = [0.0; ITD_RING];
            s.ring_pos = 0;
            s.air_z1 = 0.0;
        }
        self.stem_rms.fill(0.0);
        self.room.clear();
    }

    pub fn render_128(&mut self, playing: u32) -> u32 {
        self.out_l = [0.0; BLOCK];
        self.out_r = [0.0; BLOCK];
        if playing == 0 {
            self.stem_rms.fill(0.0);
            return self.playhead as u32;
        }

        let inv_n = 1.0 / (BLOCK as f32);
        let pos0 = self.playhead;

        for (si, s) in self.stems.iter_mut().enumerate() {
            if s.len == 0
                || pos0 >= s.len
                || (s.cur_gl == 0.0 && s.tgt_gl == 0.0 && s.cur_gr == 0.0 && s.tgt_gr == 0.0)
            {
                s.cur_gl = s.tgt_gl;
                s.cur_gr = s.tgt_gr;
                s.cur_itd_l = s.tgt_itd_l;
                s.cur_itd_r = s.tgt_itd_r;
                s.cur_air_a = s.tgt_air_a;
                self.stem_rms[si] = 0.0;
                continue;
            }
            let d_gl = (s.tgt_gl - s.cur_gl) * inv_n;
            let d_gr = (s.tgt_gr - s.cur_gr) * inv_n;
            let d_il = (s.tgt_itd_l - s.cur_itd_l) * inv_n;
            let d_ir = (s.tgt_itd_r - s.cur_itd_r) * inv_n;
            let d_aa = (s.tgt_air_a - s.cur_air_a) * inv_n;

            let steady = d_gl == 0.0 && d_gr == 0.0 && d_il == 0.0 && d_ir == 0.0 && d_aa == 0.0;
            let avail = (s.len - pos0).min(BLOCK);
            let mut sq_sum = 0.0_f32;

            if steady && s.cur_air_a >= 0.9999 && s.cur_itd_l == 0.0 && s.cur_itd_r == 0.0 {
                // Fast path: steady center/unfiltered stem (no ITD, no air filter, no ramp)
                let gl = s.cur_gl;
                let gr = s.cur_gr;
                let src = &s.buf[pos0..pos0 + avail];
                for i in 0..avail {
                    let x = src[i];
                    let ol = x * gl;
                    let or = x * gr;
                    self.out_l[i] += ol;
                    self.out_r[i] += or;
                    sq_sum += ol * ol + or * or;
                }
                sq_sum *= 0.5;
            } else if steady {
                // Fast path: steady pose (constant ITD offsets and gains across the 128-sample block)
                let gl = s.cur_gl;
                let gr = s.cur_gr;
                let aa = s.cur_air_a;
                let no_air = aa >= 0.9999;
                let l_i0 = s.cur_itd_l as usize;
                let l_frac = s.cur_itd_l - (l_i0 as f32);
                let r_i0 = s.cur_itd_r as usize;
                let r_frac = s.cur_itd_r - (r_i0 as f32);
                let mut wp = s.ring_pos;
                let mut az1 = s.air_z1;
                for i in 0..BLOCK {
                    let x = if i < avail { s.buf[pos0 + i] } else { 0.0 };
                    let xf = if no_air {
                        x
                    } else {
                        az1 = (az1 + aa * (x - az1)) + DENORM_FLUSH - DENORM_FLUSH;
                        az1
                    };
                    s.ring[wp] = xf;
                    let l0 = s.ring[(wp.wrapping_sub(l_i0)) & ITD_MASK];
                    let l1 = s.ring[(wp.wrapping_sub(l_i0 + 1)) & ITD_MASK];
                    let xl = l0 + l_frac * (l1 - l0);
                    let r0 = s.ring[(wp.wrapping_sub(r_i0)) & ITD_MASK];
                    let r1 = s.ring[(wp.wrapping_sub(r_i0 + 1)) & ITD_MASK];
                    let xr = r0 + r_frac * (r1 - r0);
                    let ol = xl * gl;
                    let or = xr * gr;
                    self.out_l[i] += ol;
                    self.out_r[i] += or;
                    sq_sum += ol * ol + or * or;
                    wp = (wp + 1) & ITD_MASK;
                }
                s.ring_pos = wp;
                s.air_z1 = if no_air { 0.0 } else { az1 };
                sq_sum *= 0.5;
            } else {
                let mut gl = s.cur_gl;
                let mut gr = s.cur_gr;
                let mut il = s.cur_itd_l;
                let mut ir = s.cur_itd_r;
                let mut aa = s.cur_air_a;

                for i in 0..BLOCK {
                    let idx = pos0 + i;
                    let raw = if idx < s.len { s.buf[idx] } else { 0.0 };
                    let x = if raw.is_finite() { raw } else { 0.0 };

                    // 1-pole air absorption with denormal flush
                    s.air_z1 = (s.air_z1 + aa * (x - s.air_z1)) + DENORM_FLUSH - DENORM_FLUSH;
                    let xf = s.air_z1;

                    // Write to ITD ring
                    let wp = s.ring_pos;
                    s.ring[wp] = xf;

                    // Fractional read L
                    let l_i0 = il as usize;
                    let l_frac = il - (l_i0 as f32);
                    let l0 = s.ring[(wp.wrapping_sub(l_i0)) & ITD_MASK];
                    let l1 = s.ring[(wp.wrapping_sub(l_i0 + 1)) & ITD_MASK];
                    let xl = l0 + l_frac * (l1 - l0);

                    // Fractional read R
                    let r_i0 = ir as usize;
                    let r_frac = ir - (r_i0 as f32);
                    let r0 = s.ring[(wp.wrapping_sub(r_i0)) & ITD_MASK];
                    let r1 = s.ring[(wp.wrapping_sub(r_i0 + 1)) & ITD_MASK];
                    let xr = r0 + r_frac * (r1 - r0);

                    let ol = xl * gl;
                    let or = xr * gr;
                    self.out_l[i] += ol;
                    self.out_r[i] += or;
                    sq_sum += 0.5 * (ol * ol + or * or);

                    s.ring_pos = (wp + 1) & ITD_MASK;
                    gl += d_gl;
                    gr += d_gr;
                    il += d_il;
                    ir += d_ir;
                    aa += d_aa;
                }
            }

            s.cur_gl = s.tgt_gl;
            s.cur_gr = s.tgt_gr;
            s.cur_itd_l = s.tgt_itd_l;
            s.cur_itd_r = s.tgt_itd_r;
            s.cur_air_a = s.tgt_air_a;
            self.stem_rms[si] = (sq_sum * inv_n).sqrt();
        }

        // Room FDN
        let d_wet = (self.room.wet_tgt - self.room.wet_cur) * inv_n;
        let mut wet = self.room.wet_cur;
        if self.room.wet_cur > 0.0 || self.room.wet_tgt > 0.0 {
            for i in 0..BLOCK {
                let (rl, rr) = self.room.process_sample(self.out_l[i], self.out_r[i], wet);
                self.out_l[i] += rl;
                self.out_r[i] += rr;
                wet += d_wet;
            }
        }
        self.room.wet_cur = self.room.wet_tgt;

        self.playhead = (self.playhead + BLOCK).min(self.max_samples);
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

#[no_mangle]
pub extern "C" fn stem_buf_ptr(stem_idx: u32, len: u32) -> *mut f32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.stem_buf_ptr(stem_idx, len),
            None => core::ptr::null_mut(),
        }
    }
}

#[no_mangle]
pub extern "C" fn set_stem_pose(
    stem_idx: u32,
    az_rad: f32,
    el_rad: f32,
    dist_m: f32,
    gain: f32,
    muted: u32,
) {
    unsafe {
        if let Some(eng) = engine_mut() {
            eng.set_stem_pose(stem_idx, az_rad, el_rad, dist_m, gain, muted);
        }
    }
}

#[no_mangle]
pub extern "C" fn set_room(rt60_s: f32, wet_gain: f32) {
    unsafe {
        if let Some(eng) = engine_mut() {
            eng.set_room(rt60_s, wet_gain);
        }
    }
}

#[no_mangle]
pub extern "C" fn seek(sample_pos: u32) {
    unsafe {
        if let Some(eng) = engine_mut() {
            eng.seek(sample_pos);
        }
    }
}

#[no_mangle]
pub extern "C" fn render_128(playing: u32) -> u32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.render_128(playing),
            None => 0,
        }
    }
}

#[no_mangle]
pub extern "C" fn out_left_ptr() -> *const f32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.out_left_ptr(),
            None => core::ptr::null(),
        }
    }
}

#[no_mangle]
pub extern "C" fn out_right_ptr() -> *const f32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.out_right_ptr(),
            None => core::ptr::null(),
        }
    }
}

#[no_mangle]
pub extern "C" fn stem_meters_ptr() -> *const f32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.stem_meters_ptr(),
            None => core::ptr::null(),
        }
    }
}

#[no_mangle]
pub extern "C" fn playhead_samples() -> u32 {
    unsafe {
        match engine_mut() {
            Some(eng) => eng.playhead_samples(),
            None => 0,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn empty_stems_produce_exact_silence_no_nans() {
        let mut eng = PreviewEngine::new(44100, 4, 44100).unwrap();
        eng.set_room(1.5, 0.3);
        for i in 0..4 {
            eng.set_stem_pose(i, 0.0, 0.0, 1.5, 1.0, 0);
        }
        for _ in 0..10 {
            eng.render_128(1);
            for &v in eng.out_l.iter().chain(eng.out_r.iter()) {
                assert!(v.is_finite());
                assert_eq!(v, 0.0);
            }
            for &m in &eng.stem_rms {
                assert_eq!(m, 0.0);
            }
        }
    }

    #[test]
    fn exact_per_stem_allocation_and_playhead_meters() {
        let mut eng = PreviewEngine::new(44100, 2, 441000).unwrap();
        // Unloaded stem has 0 capacity
        assert_eq!(eng.stems[0].buf.capacity(), 0);
        // Allocate only 512 samples for stem 0 (not 441000)
        let ptr = eng.stem_buf_ptr(0, 512);
        assert!(!ptr.is_null());
        assert_eq!(eng.stems[0].len, 512);
        assert_eq!(eng.stems[1].buf.capacity(), 0);
        let slice = unsafe { core::slice::from_raw_parts_mut(ptr, 512) };
        for s in slice.iter_mut() {
            *s = 0.5;
        }
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0);
        eng.render_128(1);
        assert_eq!(eng.playhead_samples(), 128);
        assert!(eng.stem_rms[0] > 0.1, "expected active meter, got {}", eng.stem_rms[0]);
        assert_eq!(eng.stem_rms[1], 0.0);
        // Paused holds playhead and zeros meters
        eng.render_128(0);
        assert_eq!(eng.playhead_samples(), 128);
        assert_eq!(eng.stem_rms[0], 0.0);
    }

    #[test]
    fn pose_azimuth_distance_mute_affect_lr_and_smooth_no_clicks() {
        let mut eng = PreviewEngine::new(44100, 1, 44100).unwrap();
        let ptr = eng.stem_buf_ptr(0, 44100);
        let slice = unsafe { core::slice::from_raw_parts_mut(ptr, 44100) };
        for (i, s) in slice.iter_mut().enumerate() {
            *s = (2.0 * PI * 440.0 * (i as f32) / 44100.0).sin() * 0.5;
        }

        // Hard right: az = +pi/2 -> R > L
        eng.set_stem_pose(0, PI * 0.5, 0.0, 1.0, 1.0, 0);
        eng.render_128(1); // ramp block
        eng.render_128(1); // settled block
        let e_l: f32 = eng.out_l.iter().map(|x| x * x).sum();
        let e_r: f32 = eng.out_r.iter().map(|x| x * x).sum();
        assert!(e_r > e_l * 10.0, "expected R >> L, got L={e_l} R={e_r}");

        // Distance attenuation: d=6.0m < d=1.0m
        eng.set_stem_pose(0, 0.0, 0.0, 6.0, 1.0, 0);
        eng.render_128(1);
        let prev_last = eng.out_l[BLOCK - 1];
        eng.render_128(1);
        let e_far: f32 = eng.out_l.iter().map(|x| x * x).sum();
        assert!((eng.out_l[0] - prev_last).abs() < 0.1, "boundary jump too large");
        assert!(e_far < e_r, "expected distance attenuation");

        // Mute -> ramps smoothly to 0 then stays silent
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 1);
        eng.render_128(1);
        eng.render_128(1);
        let e_muted: f32 = eng.out_l.iter().chain(eng.out_r.iter()).map(|x| x * x).sum();
        assert_eq!(e_muted, 0.0);
    }

    #[test]
    fn bench_20_stems_128_samples_under_1ms() {
        let mut eng = PreviewEngine::new(48000, 20, 48000).unwrap();
        eng.set_room(1.8, 0.25);
        for i in 0..20 {
            let ptr = eng.stem_buf_ptr(i, 48000);
            let slice = unsafe { core::slice::from_raw_parts_mut(ptr, 48000) };
            for (k, s) in slice.iter_mut().enumerate() {
                *s = ((k + i as usize) % 64) as f32 * 0.005;
            }
            eng.set_stem_pose(i, (i as f32 - 10.0) * 0.1, 0.0, 2.0, 0.8, 0);
        }
        eng.render_128(1); // warmup
        let iters = 200;
        let t0 = Instant::now();
        for _ in 0..iters {
            eng.render_128(1);
        }
        let avg_us = t0.elapsed().as_secs_f64() * 1e6 / (iters as f64);
        // Release is ~10-50 us; even unoptimized debug test should be well under 1000 us
        assert!(avg_us < 1000.0, "render_128 took {avg_us:.1} us (> 1 ms)");
    }
}

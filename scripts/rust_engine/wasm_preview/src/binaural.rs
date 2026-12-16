//! The headphone monitor (ABI 7): every stem encoded into an order-5 sound field (ABI 12; order 3 before), the field turned by the
//! listener's rotation, and decoded to two ears by the render's own MagLS filters.
//!
//! This is the render's binaural route at the preview's order: `spatial_engine/hoa.py` encodes a source with the
//! real SH row of its direction (`binaural.gains`) and convolves the field with `binaural.magls(order)`; here the
//! row comes from `spatial_core::sh::real_row`, the turn from `spatial_core::sh::rotation` (the matrix
//! `immersive.rotation` uses) and the decode from `spatial_core::conv::PartitionedConv`. The page fetches the
//! filters from the server (`POST /api/project/<p>/spatial/headphone-filters`), so the preview hears the head set
//! and decoder settings the piece is rendered with.
//!
//! Gains move per block: the encoder glides each harmonic gain linearly across a block toward an exponentially
//! smoothed target (the speaker path's glide time), so a moving part has no zipper and costs `K` multiply-adds per
//! sample. Nothing here allocates while audio runs; `commit` builds the convolver once per filter set.

use spatial_core::conv::PartitionedConv;
use spatial_core::sh;

use crate::BLOCK;

/// The render's order (MagLS order 5, 36 harmonics: the AmbiX field the immersive render delivers). ABI 12.
pub const ORDER: usize = 5;
pub const K: usize = (ORDER + 1) * (ORDER + 1);
/// Longest decoder filter accepted (the engine's MagLS set is 256 taps at 44.1 kHz).
pub const MAX_TAPS: usize = 1024;

/// One stem's harmonic gains: the value at the start of the next block and the target.
#[derive(Clone, Copy)]
pub struct Encoder {
    cur: [f32; K],
    tgt: [f32; K],
}

impl Encoder {
    pub const SILENT: Encoder = Encoder {
        cur: [0.0; K],
        tgt: [0.0; K],
    };

    /// Aim at direction (`az`, `el`) in the engine's convention (radians, azimuth clockwise, +pi/2 = right) at
    /// linear `gain`. `real_row` takes the SH convention (azimuth counter-clockwise, zenith from the top).
    pub fn aim(&mut self, az: f32, el: f32, gain: f32) {
        let mut row = [0.0f64; K];
        sh::real_row(
            ORDER,
            -(az as f64),
            core::f64::consts::FRAC_PI_2 - el as f64,
            &mut row,
        );
        for (t, r) in self.tgt.iter_mut().zip(row) {
            *t = (r as f32) * gain;
        }
    }

    pub fn silence(&mut self) {
        self.tgt = [0.0; K];
    }

    /// Start from silence and glide to the target (a stem that has just finished loading).
    pub fn fade_in(&mut self) {
        self.cur = [0.0; K];
    }

    /// Start from the target at once (a stem nobody hears yet).
    pub fn snap(&mut self) {
        self.cur = self.tgt;
    }

    /// Add `mono[i0..i1]` to `field` (`[K][BLOCK]`), the gains ramping from the current value to `cur + a (tgt - cur)`
    /// over the block, `a` being the block's share of the glide.
    pub fn add(&mut self, mono: &[f32; BLOCK], i0: usize, i1: usize, a: f32, field: &mut [f32]) {
        let inv = 1.0 / BLOCK as f32;
        for k in 0..K {
            let g0 = self.cur[k];
            let g1 = g0 + a * (self.tgt[k] - g0);
            self.cur[k] = g1;
            if g0 == 0.0 && g1 == 0.0 {
                continue;
            }
            let step = (g1 - g0) * inv;
            let ch = &mut field[k * BLOCK..(k + 1) * BLOCK];
            for i in i0..i1 {
                ch[i] += mono[i] * (g0 + step * i as f32);
            }
        }
    }
}

/// The shared part: filters, rotation and the field of the block being rendered.
pub struct Monitor {
    pub on: bool,
    conv: Option<PartitionedConv>,
    staging: Vec<f32>,
    taps: usize,
    rot: [f32; K * K],
    /// the matrix the last block ended on: a new rotation glides from it across one block (no zipper steps when a
    /// head tracker sends small turns many times a second)
    rot_from: [f32; K * K],
    rot_on: bool,
    rot_fade: bool,
    pub field: Vec<f32>,
    turned: Vec<f32>,
    ears: Vec<f32>,
    /// share of the pose glide one block covers: `1 - (1 - smooth_a)^BLOCK`
    pub glide: f32,
    /// ABI 12, a speaker layout (`set_monitor(2)`): the field is the layout's own bus. `dec` is the render's AllRAD
    /// decoder (`hoa.allrad_matrix`, `[spk][K]`, each row already scaled by the speaker's trim and polarity) and
    /// `fold` the layout's stereo fold-down (`[spk][2]`). `sub`: 0 the room (the field through the MagLS head
    /// filters, as the virtual speakers heard from the seat), 1 the fold, 2 the fold summed to mono, 3 one speaker.
    pub layout: bool,
    sub: u32,
    solo: usize,
    spk: usize,
    dec: Vec<f32>,
    fold: Vec<f32>,
    lstage: Vec<f32>,
    feed: Vec<f32>,
    /// per-speaker RMS of the last metered block
    pub spk_rms: Vec<f32>,
    meter_tick: u32,
}

impl Monitor {
    pub fn new(smooth_a: f32) -> Self {
        Monitor {
            on: false,
            conv: None,
            staging: Vec::new(),
            taps: 0,
            rot: identity(),
            rot_from: identity(),
            rot_on: false,
            rot_fade: false,
            field: vec![0.0; K * BLOCK],
            turned: vec![0.0; K * BLOCK],
            ears: vec![0.0; 2 * BLOCK],
            glide: 1.0 - (1.0 - smooth_a).powi(BLOCK as i32),
            layout: false,
            sub: 0,
            solo: 0,
            spk: 0,
            dec: Vec::new(),
            fold: Vec::new(),
            lstage: Vec::new(),
            feed: vec![0.0; BLOCK],
            spk_rms: Vec::new(),
            meter_tick: 0,
        }
    }

    /// True when the output comes from the field: the headphone monitor with its filters loaded, or a speaker
    /// layout with its decoder loaded (and, for the room, the head filters too).
    pub fn active(&self) -> bool {
        if !self.on {
            return false;
        }
        if self.layout {
            self.spk > 0 && (self.sub != 0 || self.conv.is_some())
        } else {
            self.conv.is_some()
        }
    }

    /// ABI 12: reserve a layout of `spk` speakers; the host writes `[spk][K]` decoder rows then `[spk][2]` fold
    /// coefficients at `layout_ptr`.
    pub fn layout_begin(&mut self, spk: u32) -> i32 {
        let spk = spk as usize;
        if spk == 0 || spk > 128 {
            return -1;
        }
        self.lstage.clear();
        self.lstage.resize(spk * (K + 2), 0.0);
        0
    }

    pub fn layout_ptr(&mut self) -> *mut f32 {
        if self.lstage.is_empty() {
            core::ptr::null_mut()
        } else {
            self.lstage.as_mut_ptr()
        }
    }

    pub fn layout_commit(&mut self) -> i32 {
        let n = self.lstage.len();
        if n == 0 || n % (K + 2) != 0 {
            return -1;
        }
        if self.lstage.iter().any(|v| !v.is_finite()) {
            return -2;
        }
        let spk = n / (K + 2);
        self.dec = self.lstage[..spk * K].to_vec();
        self.fold = self.lstage[spk * K..].to_vec();
        self.spk = spk;
        self.spk_rms = vec![0.0; spk];
        self.lstage = Vec::new();
        if self.solo >= spk {
            self.solo = 0;
        }
        0
    }

    pub fn set_layout_monitor(&mut self, sub: u32, solo: u32) {
        self.sub = sub.min(3);
        self.solo = solo as usize;
    }

    pub fn speakers(&self) -> u32 {
        self.spk as u32
    }

    /// The layout's speaker feeds from the (unturned) field: metered, and mixed into the output for the fold,
    /// mono and solo monitors. Rows are sparse for most layouts' far speakers, so zero entries are skipped.
    fn speaker_pass(&mut self, out_l: &mut [f32; BLOCK], out_r: &mut [f32; BLOCK], mix: bool) {
        let inv = 1.0 / BLOCK as f32;
        for s in 0..self.spk {
            let feed = &mut self.feed[..];
            feed.fill(0.0);
            let row = &self.dec[s * K..(s + 1) * K];
            for (k, &w) in row.iter().enumerate() {
                if w == 0.0 {
                    continue;
                }
                let x = &self.field[k * BLOCK..(k + 1) * BLOCK];
                for (d, &x) in feed.iter_mut().zip(x) {
                    *d += w * x;
                }
            }
            let mut sq = 0.0f32;
            for &v in feed.iter() {
                sq += v * v;
            }
            self.spk_rms[s] = (sq * inv).sqrt();
            if !mix {
                continue;
            }
            let (gl, gr) = match self.sub {
                1 => (self.fold[2 * s], self.fold[2 * s + 1]),
                2 => {
                    let m = 0.5 * (self.fold[2 * s] + self.fold[2 * s + 1]);
                    (m, m)
                }
                _ => {
                    if s == self.solo {
                        (1.0, 1.0)
                    } else {
                        (0.0, 0.0)
                    }
                }
            };
            if gl != 0.0 || gr != 0.0 {
                for i in 0..BLOCK {
                    out_l[i] += gl * feed[i];
                    out_r[i] += gr * feed[i];
                }
            }
        }
    }

    /// Reserve a filter set of `taps` per (ear, harmonic); the host writes `[2][K][taps]` f32 at `filter_ptr`.
    pub fn begin(&mut self, taps: u32) -> i32 {
        let taps = taps as usize;
        if taps == 0 || taps > MAX_TAPS {
            return -1;
        }
        self.taps = taps;
        self.staging.clear();
        self.staging.resize(2 * K * taps, 0.0);
        0
    }

    pub fn filter_ptr(&mut self) -> *mut f32 {
        if self.staging.is_empty() {
            core::ptr::null_mut()
        } else {
            self.staging.as_mut_ptr()
        }
    }

    /// Build the decoder from the staged filters; a set with a non-finite tap is refused and the old one kept.
    pub fn commit(&mut self) -> i32 {
        if self.taps == 0 || self.staging.len() != 2 * K * self.taps {
            return -1;
        }
        if self.staging.iter().any(|v| !v.is_finite()) {
            return -2;
        }
        let mut conv = PartitionedConv::new(BLOCK, self.taps, K, 2);
        conv.set_filters(&self.staging, self.taps);
        self.conv = Some(conv);
        self.staging = Vec::new();
        0
    }

    /// Turn the field like `immersive.rotation` (`spatial_engine/rotate.py`): radians, yaw +30 deg moves a source at
    /// 30 deg to 60 deg. All zero turns the rotation off.
    pub fn set_rotation(&mut self, yaw: f32, pitch: f32, roll: f32) {
        let ok = yaw.is_finite() && pitch.is_finite() && roll.is_finite();
        let mut next = identity();
        if ok && (yaw != 0.0 || pitch != 0.0 || roll != 0.0) {
            let mut m = [0.0f64; K * K];
            sh::rotation(
                ORDER,
                &sh::euler(yaw as f64, pitch as f64, roll as f64),
                &mut m,
            );
            for (d, s) in next.iter_mut().zip(m) {
                *d = s as f32;
            }
        }
        if next == self.rot {
            return;
        }
        if !self.rot_fade {
            self.rot_from = self.rot;
        }
        self.rot = next;
        self.rot_fade = true;
        self.rot_on = true;
    }

    pub fn clear_field(&mut self) {
        self.field.fill(0.0);
    }

    pub fn reset(&mut self) {
        self.field.fill(0.0);
        self.spk_rms.fill(0.0);
        self.rot_from = self.rot;
        self.rot_fade = false;
        self.rot_on = self.rot != identity();
        if let Some(c) = self.conv.as_mut() {
            c.reset();
        }
    }

    /// Decode the block's field into `out_l` / `out_r` (added). The rotation is a `K x K` product per sample;
    /// the matrix is block-diagonal, so only the entries inside each band are visited.
    pub fn decode(&mut self, out_l: &mut [f32; BLOCK], out_r: &mut [f32; BLOCK]) {
        if self.layout && self.spk > 0 {
            if self.sub != 0 {
                self.speaker_pass(out_l, out_r, true);
                return;
            }
            // the room: the ears come from the head filters below; the speaker meters every 4th block are enough
            self.meter_tick = self.meter_tick.wrapping_add(1);
            if self.meter_tick % 4 == 0 {
                self.speaker_pass(out_l, out_r, false);
            }
        }
        let Some(conv) = self.conv.as_mut() else {
            return;
        };
        let src: &[f32] = if self.rot_on {
            self.turned.fill(0.0);
            for n in 0..=ORDER {
                let (lo, hi) = (n * n, (n + 1) * (n + 1));
                for r in lo..hi {
                    let dst = &mut self.turned[r * BLOCK..(r + 1) * BLOCK];
                    for c in lo..hi {
                        let (w0, w) = (self.rot_from[r * K + c], self.rot[r * K + c]);
                        let x = &self.field[c * BLOCK..(c + 1) * BLOCK];
                        if self.rot_fade && w0 != w {
                            // a linear glide of the matrix across the block, ending exactly on the new rotation
                            let step = (w - w0) / BLOCK as f32;
                            for (i, (d, &x)) in dst.iter_mut().zip(x).enumerate() {
                                *d += (w0 + step * (i + 1) as f32) * x;
                            }
                        } else if w != 0.0 {
                            for (d, &x) in dst.iter_mut().zip(x) {
                                *d += w * x;
                            }
                        }
                    }
                }
            }
            if self.rot_fade {
                self.rot_fade = false;
                self.rot_from = self.rot;
                self.rot_on = self.rot != identity();
            }
            &self.turned
        } else {
            &self.field
        };
        conv.process(src, &mut self.ears);
        for i in 0..BLOCK {
            out_l[i] += self.ears[i];
            out_r[i] += self.ears[BLOCK + i];
        }
    }
}

fn identity() -> [f32; K * K] {
    let mut m = [0.0; K * K];
    for k in 0..K {
        m[k * K + k] = 1.0;
    }
    m
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The direction whose SH row best matches `field`'s gains (engine convention, degrees), on a 1-degree ring.
    fn heard_azimuth(g: &[f32; K]) -> f32 {
        let mut best = (f32::MIN, 0.0);
        for a in -180..180 {
            let mut e = Encoder::SILENT;
            e.aim((a as f32).to_radians(), 0.0, 1.0);
            let dot: f32 = e.tgt.iter().zip(g).map(|(x, y)| x * y).sum();
            if dot > best.0 {
                best = (dot, a as f32);
            }
        }
        best.1
    }

    #[test]
    fn the_encoder_uses_the_engines_azimuth() {
        let mut e = Encoder::SILENT;
        e.aim(90f32.to_radians(), 0.0, 1.0);
        // ACN 1 is Y_1^-1 ~ sin(azi) in the SH convention: a source on the right has it negative
        assert!(e.tgt[1] < -0.3 && e.tgt[3].abs() < 1e-6);
        assert!((heard_azimuth(&e.tgt) - 90.0).abs() < 0.5);
    }

    #[test]
    fn rotation_matches_immersive_rotation() {
        // yaw +30 moves a source at 30 deg to 60 deg (rotate.py self-test)
        let mut m = Monitor::new(0.01);
        m.set_rotation(30f32.to_radians(), 0.0, 0.0);
        let mut e = Encoder::SILENT;
        e.aim(30f32.to_radians(), 0.0, 1.0);
        let mut turned = [0.0f32; K];
        for r in 0..K {
            turned[r] = (0..K).map(|c| m.rot[r * K + c] * e.tgt[c]).sum();
        }
        assert!(
            (heard_azimuth(&turned) - 60.0).abs() < 0.5,
            "heard {}",
            heard_azimuth(&turned)
        );
    }

    #[test]
    fn decode_is_the_convolution_of_the_field() {
        // a filter set that passes ACN 0 to the left ear and ACN 1 to the right, one unit tap each
        let mut m = Monitor::new(0.01);
        m.on = true;
        assert_eq!(m.begin(4), 0);
        let taps = 4;
        let p = m.filter_ptr();
        let f = unsafe { core::slice::from_raw_parts_mut(p, 2 * K * taps) };
        f[0] = 1.0; // [left][0][0]
        f[(K + 1) * taps] = 1.0; // [right][1][0]
        assert_eq!(m.commit(), 0);
        assert!(m.active());
        let (mut l, mut r) = ([0.0f32; BLOCK], [0.0f32; BLOCK]);
        for i in 0..BLOCK {
            m.field[i] = i as f32;
            m.field[BLOCK + i] = -(i as f32);
        }
        m.decode(&mut l, &mut r);
        for i in 0..BLOCK {
            assert!((l[i] - i as f32).abs() < 1e-2, "left {i}: {}", l[i]);
            assert!((r[i] + i as f32).abs() < 1e-2, "right {i}: {}", r[i]);
        }
    }

    #[test]
    fn a_new_rotation_glides_across_one_block() {
        // the left ear hears ACN 1 (the left-right harmonic); a field of a constant source on the left (ACN 1 = 1)
        // turned by 180 degrees of yaw must fall from +1 to -1 smoothly in one block, then stay there
        let mut m = Monitor::new(0.01);
        m.on = true;
        assert_eq!(m.begin(1), 0);
        let f = unsafe { core::slice::from_raw_parts_mut(m.filter_ptr(), 2 * K) };
        f[1] = 1.0; // [left][1][0]
        assert_eq!(m.commit(), 0);
        let fill = |m: &mut Monitor| {
            m.field.fill(0.0);
            m.field[BLOCK..2 * BLOCK].fill(1.0);
        };
        let (mut l, mut r) = ([0.0f32; BLOCK], [0.0f32; BLOCK]);
        fill(&mut m);
        m.decode(&mut l, &mut r);
        assert!((l[BLOCK - 1] - 1.0).abs() < 1e-5);
        m.set_rotation(core::f32::consts::PI, 0.0, 0.0);
        l.fill(0.0);
        fill(&mut m);
        m.decode(&mut l, &mut r);
        let max_step = l
            .windows(2)
            .map(|p| (p[1] - p[0]).abs())
            .fold(0.0, f32::max);
        assert!(max_step < 3.0 / BLOCK as f32, "step {max_step}");
        assert!(
            (l[BLOCK - 1] + 1.0).abs() < 1e-4,
            "ends on the new turn: {}",
            l[BLOCK - 1]
        );
        l.fill(0.0);
        fill(&mut m);
        m.decode(&mut l, &mut r);
        assert!(l.iter().all(|v| (v + 1.0).abs() < 1e-4));
        // back to no rotation: the glide still runs, then the plain path takes over
        m.set_rotation(0.0, 0.0, 0.0);
        l.fill(0.0);
        fill(&mut m);
        m.decode(&mut l, &mut r);
        assert!((l[BLOCK - 1] - 1.0).abs() < 1e-4);
        assert!(!m.rot_on);
    }

    #[test]
    fn a_bad_filter_set_is_refused() {
        let mut m = Monitor::new(0.01);
        assert_eq!(m.begin(0), -1);
        assert_eq!(m.begin(MAX_TAPS as u32 + 1), -1);
        assert_eq!(m.begin(8), 0);
        unsafe { *m.filter_ptr() = f32::NAN };
        assert_eq!(m.commit(), -2);
        assert!(!m.active());
    }

    #[test]
    fn the_glide_reaches_the_target_without_a_step() {
        let mut e = Encoder::SILENT;
        e.aim(0.0, 0.0, 1.0);
        let mono = [1.0f32; BLOCK];
        let mut field = vec![0.0f32; K * BLOCK];
        e.add(&mono, 0, BLOCK, 0.5, &mut field);
        let w = &field[..BLOCK];
        assert_eq!(w[0], 0.0);
        let max_step = w
            .windows(2)
            .map(|p| (p[1] - p[0]).abs())
            .fold(0.0, f32::max);
        assert!(max_step < 0.01);
        assert!((e.cur[0] - 0.5 * e.tgt[0]).abs() < 1e-6);
    }
}

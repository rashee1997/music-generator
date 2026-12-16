//! Lightweight `wasm32` (`extern "C"`) preview DSP engine for the browser `AudioWorklet`.
//!
//! What it does per 128-sample block, with no heap allocation and no JS calls inside `render_128()`:
//! - plays every stem from its own buffer (16-bit interleaved, mono or stereo, scaled by the stem's peak),
//!   starting at the stem's `start` frame, so a stem's leading silence costs no memory;
//! - places it with the speaker preview's balance pan (L x cos(th) sqrt2, R x sin(th) sqrt2, th = (pan + 1) pi / 4,
//!   pan = cos(el) sin(az)), the engine's direct-gain distance law and a one-pole air low-pass, all of them smoothed
//!   per sample (a pose update is a glide, never a 128-sample ramp, so a moving part has no zipper or pitch wobble);
//! - runs each stem's own chain first, as the final mix does before placement (mix_engine/chains.process_chain):
//!   its EQ bands as RBJ cookbook biquads (f64 state, the coefficients of the engine's Rust stem chain
//!   `mix_fx::stem_chain_f32`) and its feed-forward stereo-linked compressor (the same detector and gain law);
//! - sends each stem to one shared room by its own send level (8-line Hadamard FDN tuned from `rt60_s`, damped, with
//!   a 150 Hz high-pass on the return), and exports a per-stem RMS meter;
//! - or (ABI 4, `set_room_external(1)`) hands the summed send bus to the host instead (`send_left_ptr` /
//!   `send_right_ptr`), so the page convolves it with the room's own impulse response (the engine's `make_ir`), the
//!   same room the Web Audio parts and the render use. The FDN is then idle.
//! - ABI 5 adds the film cue's program bus (`program.rs`, its own `program_*` calls): the mixer's output ducked under
//!   the dialogue by the render's own curves, the guide voice added, and a BS.1770 loudness meter on the result.
//! - ABI 6 adds the stereo height cue (`set_height_cue`, mix preset `stereo_cues`): a part above ear level gets the
//!   RBJ peak of mix_engine/stereo_cues.height_cue, height_db * sin(elevation) at height_hz, on its direct path only
//!   (the room hears the part before placement, as placement.py's room does). height_db 0 turns it off.
//! - ABI 7 adds the headphone monitor (`binaural.rs`, `set_monitor(1)`): each stem's direct path is encoded into an
//!   order-3 field, turned by `set_rotation`, and decoded to the ears by the render's own MagLS filters
//!   (`binaural_begin` / `binaural_filter_ptr` / `binaural_commit`). The send and the room are unchanged; the stereo
//!   height cue is skipped, because the head filters carry elevation. Until a filter set is loaded the speaker pan
//!   plays, so turning the monitor on never goes silent.
//! - ABI 8 adds the music ducked under a recorded voice (`duck_alloc` / `duck_ptr`, `set_stem_ducked`): one gain curve
//!   at a control rate, the render's own (voice_engine/duck.py, written by the mixer from the same measurement), read
//!   by every stem marked ducked and interpolated per sample. The render's extra dip in the voice's band is not
//!   previewed; the curve is the broadband part of it.
//! - ABI 10 adds the routing graph (spatial_core::graph, render_plan.py phase 2): buses that sum the parts routed or
//!   sent to them, run their effects (EQ, compressor, gate, delay, reverb, width, tilt), any of them keyed by a part
//!   or by another bus, then go to the master or into other buses, with sends before or after their level
//!   (`graph_*` calls). A part with an out goes to its bus instead of the master; under the headphone monitor such a
//!   part reaches its bus as the speaker pan, while parts that go straight to the master stay in the field.
//! - ABI 12 raises the headphone field to the render's order 5 (36 harmonics) and adds speaker layouts (`set_monitor(2)`,
//!   `layout_*`): the field is decoded by the render's AllRAD matrix to the layout's speakers for the fold, mono and
//!   solo monitors and the speaker meters, or heard through the MagLS head filters for the room monitor. A
//!   36-speaker layout costs one matrix, not hundreds of browser nodes.
//! - ABI 13 streams long stems (`stem_stream_begin` / `stem_window`: the engine holds a window of a few seconds around
//!   the playhead, fed by the page, so its memory no longer grows with the song) and splits the parts over engines
//!   (`set_helper`: a Web Worker's engine renders its share ahead and exports the field, the direct pair and the
//!   send; `set_import`: the worklet's engine adds them before its own decode, graph and room).
//! - ABI 11 adds an SFZ part rendered in the browser (`sfz_preview.rs`, its own `sfz_*` calls, run in a Web Worker's
//!   instance of this module, never the worklet's): the native engine's sampler (`sfz_core`) plays the part's notes
//!   from the library's samples, and the stem it makes is loaded like any other.
//!
//! Loading never blocks the audio thread for long: the worklet copies a stem in chunks through a fixed staging buffer
//! (`stem_begin` / `stem_chunk_ptr` / `stem_append` / `stem_end`), a few chunks per render quantum. A stem plays only
//! once it is complete, and fades in over the smoothing time.

use core::f32::consts::{FRAC_PI_4, PI, SQRT_2};

pub mod binaural;
use spatial_core::graph::{Graph, BLOCK as GRAPH_BLOCK};
const _: () = assert!(BLOCK == GRAPH_BLOCK);
pub mod program;
pub mod sfz_preview;
pub mod synth_live;
pub mod mjson;
pub mod model_voice;

pub(crate) const BLOCK: usize = 128;
pub(crate) const CHUNK_FRAMES: usize = 16384;
const DENORM_FLUSH: f32 = 1e-18;
const SMOOTH_TAU_S: f32 = 0.015; // pose / gain glide time constant
const MAX_STEMS: usize = 256;

const FDN_N: usize = 8;
// Base FDN delay lengths at 44.1 kHz (23 to 66 ms, mutually prime): dense enough not to ring metallic.
const FDN_BASE_DELAYS: [usize; FDN_N] = [1031, 1327, 1523, 1801, 2053, 2311, 2633, 2903];
const FDN_INJECT: f32 = 0.5;
const FDN_OUT: f32 = 0.5;
const ROOM_HP_HZ: f32 = 150.0;
const MAX_BANDS: usize = 16;

/// One RBJ cookbook biquad, Direct Form II transposed, f64 state per channel (a 20 Hz high-pass in f32 state hisses).
#[derive(Clone, Copy)]
struct Band {
    b0: f64,
    b1: f64,
    b2: f64,
    a1: f64,
    a2: f64,
    z: [[f64; 2]; 2],
}

impl Band {
    const IDENT: Band = Band { b0: 1.0, b1: 0.0, b2: 0.0, a1: 0.0, a2: 0.0, z: [[0.0; 2]; 2] };

    /// `kind`: 0 = peak, 1 = high-pass, 2 = low-pass, 3 = low shelf, 4 = high shelf (mix_fx::Biquad::rbj).
    fn rbj(kind: u32, f0: f64, gain_db: f64, q: f64, sr: f64) -> Self {
        let fc = f0.clamp(5.0, sr * 0.495);
        let q = q.max(0.05);
        let w0 = 2.0 * core::f64::consts::PI * fc / sr;
        let (cw, sw) = (w0.cos(), w0.sin());
        let al = sw / (2.0 * q);
        let a = 10f64.powf(gain_db / 40.0);
        let (b0, b1, b2, a0, a1, a2) = match kind {
            0 => (1.0 + al * a, -2.0 * cw, 1.0 - al * a, 1.0 + al / a, -2.0 * cw, 1.0 - al / a),
            1 => ((1.0 + cw) * 0.5, -(1.0 + cw), (1.0 + cw) * 0.5, 1.0 + al, -2.0 * cw, 1.0 - al),
            2 => ((1.0 - cw) * 0.5, 1.0 - cw, (1.0 - cw) * 0.5, 1.0 + al, -2.0 * cw, 1.0 - al),
            3 => {
                let sq = 2.0 * a.sqrt() * al;
                (a * ((a + 1.0) - (a - 1.0) * cw + sq), 2.0 * a * ((a - 1.0) - (a + 1.0) * cw),
                 a * ((a + 1.0) - (a - 1.0) * cw - sq), (a + 1.0) + (a - 1.0) * cw + sq,
                 -2.0 * ((a - 1.0) + (a + 1.0) * cw), (a + 1.0) + (a - 1.0) * cw - sq)
            }
            _ => {
                let sq = 2.0 * a.sqrt() * al;
                (a * ((a + 1.0) + (a - 1.0) * cw + sq), -2.0 * a * ((a - 1.0) + (a + 1.0) * cw),
                 a * ((a + 1.0) + (a - 1.0) * cw - sq), (a + 1.0) - (a - 1.0) * cw + sq,
                 2.0 * ((a - 1.0) - (a + 1.0) * cw), (a + 1.0) - (a - 1.0) * cw - sq)
            }
        };
        let k = 1.0 / a0;
        Band { b0: b0 * k, b1: b1 * k, b2: b2 * k, a1: a1 * k, a2: a2 * k, z: [[0.0; 2]; 2] }
    }

    #[inline(always)]
    fn tick(&mut self, ch: usize, x: f64) -> f64 {
        let z = &mut self.z[ch];
        let y = self.b0 * x + z[0];
        z[0] = self.b1 * x - self.a1 * y + z[1];
        z[1] = self.b2 * x - self.a2 * y;
        y
    }
}

/// A stem's own processing before placement: EQ bands, then the compressor. The compressor hears the stem after its
/// gain staging (`pre`, the stage gain), as the final mix's does; the stage and the fader are applied later as the
/// pose gain, which commutes with the (linear) EQ and with a gain reduction.
struct StemChain {
    bands: [Band; MAX_BANDS],
    n_bands: usize,
    comp_on: bool,
    thr_db: f64,
    slope: f64,
    atk_a: f64,
    rel_a: f64,
    pre: f64,
    env: f64,
}

impl StemChain {
    fn new() -> Self {
        Self { bands: [Band::IDENT; MAX_BANDS], n_bands: 0, comp_on: false, thr_db: 0.0, slope: 0.0, atk_a: 0.0,
               rel_a: 0.0, pre: 1.0, env: 0.0 }
    }

    fn active(&self) -> bool {
        self.n_bands > 0 || self.comp_on
    }

    fn reset(&mut self) {
        for b in &mut self.bands[..self.n_bands] {
            b.z = [[0.0; 2]; 2];
        }
        self.env = 0.0;
    }

    /// mix_fx::apply_compressor_inplace for one frame: a peak follower over both channels, attack when rising.
    #[inline(always)]
    fn run(&mut self, xl: f32, xr: f32) -> (f32, f32) {
        let (mut l, mut r) = (xl as f64, xr as f64);
        for b in &mut self.bands[..self.n_bands] {
            l = b.tick(0, l);
            r = b.tick(1, r);
        }
        if self.comp_on {
            let pk = l.abs().max(r.abs()) * self.pre;
            let c = if pk > self.env { self.atk_a } else { self.rel_a };
            self.env = c * self.env + (1.0 - c) * pk;
            if self.env < 1e-30 {
                self.env = 0.0;
            }
            if self.env > 1e-12 {
                let env_db = 20.0 * self.env.log10();
                if env_db > self.thr_db {
                    let g = 10f64.powf(-self.slope * (env_db - self.thr_db) / 20.0);
                    l *= g;
                    r *= g;
                }
            }
        }
        (flush(l as f32), flush(r as f32))
    }
}

#[inline(always)]
pub(crate) fn flush(x: f32) -> f32 {
    // wasm keeps subnormals; adding and removing a tiny constant rounds them to zero on quiet tails
    (x + DENORM_FLUSH) - DENORM_FLUSH
}

struct Stem {
    data: Vec<i16>,
    channels: usize,
    start: usize,
    /// ABI 13: a streamed stem holds a window of its frames, `win0` frames after its start, at most `win_cap` frames
    /// (the page feeds it ahead of the playhead); a whole stem has `win0` 0 and holds every frame
    win0: usize,
    win_cap: usize,
    stream: bool,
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
    chain: StemChain,
    el_rad: f32,
    height: Band,
    height_on: bool,
    sh: binaural::Encoder,
    ducked: bool,
    swell_band: Band,
    swell_on: bool,
    mod_phase: f32,
    mod_hz: f32,
    mod_depth: f32,
    /// ABI 10: the bus this part goes to (-1 the master), its sends (bus, level, before its fader), and whether an
    /// effect keys from it
    route: i32,
    sends: Vec<(usize, f32, bool)>,
    key: bool,
}

impl Stem {
    fn new() -> Self {
        Self {
            data: Vec::new(),
            channels: 1,
            start: 0,
            win0: 0,
            win_cap: 0,
            stream: false,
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
            chain: StemChain::new(),
            el_rad: 0.0,
            height: Band::IDENT,
            ducked: false,
            height_on: false,
            sh: binaural::Encoder::SILENT,
            swell_band: Band::IDENT,
            swell_on: false,
            mod_phase: 0.0,
            mod_hz: 0.0,
            mod_depth: 0.0,
            route: -1,
            sends: Vec::new(),
            key: false,
        }
    }

    #[inline]
    fn filled_frames(&self) -> usize {
        self.data.len() / self.channels
    }

    fn snap(&mut self) {
        self.sh.snap();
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

/// The mix's stereo height cue (`mix.stereo_cues`): off while `db` is 0.
#[derive(Clone, Copy)]
struct HeightCue {
    db: f32,
    hz: f32,
    q: f32,
}

impl HeightCue {
    const OFF: HeightCue = HeightCue { db: 0.0, hz: 7500.0, q: 1.0 };

    /// A stem's height filter at `el_rad`: stereo_cues.height_cue's gain law, or None at or below the ear.
    fn band(&self, el_rad: f32, sr: f32) -> Option<Band> {
        let el = el_rad.clamp(0.0, core::f32::consts::FRAC_PI_2) as f64;
        let gain_db = self.db as f64 * el.sin();
        if gain_db <= 1e-3 {
            return None;
        }
        let f0 = (self.hz as f64).min(0.45 * sr as f64);
        Some(Band::rbj(0, f0, gain_db, self.q as f64, sr as f64))
    }
}

impl Stem {
    /// Set (or drop) the height filter for the stem's current elevation; the filter state carries over a change, so a
    /// moving part glides through the coefficients, and starts clean when the cue turns on.
    fn update_height(&mut self, cue: &HeightCue, sr: f32) {
        match cue.band(self.el_rad, sr) {
            Some(b) => {
                let z = if self.height_on { self.height.z } else { [[0.0; 2]; 2] };
                self.height = Band { z, ..b };
                self.height_on = true;
            }
            None => self.height_on = false,
        }
    }
}

pub struct PreviewEngine {
    sr: f32,
    law: DistanceLaw,
    cue: HeightCue,
    smooth_a: f32,
    playhead: usize,
    stems: Vec<Stem>,
    stem_rms: Vec<f32>,
    room: FdnRoom,
    room_external: bool,
    staging: Vec<i16>,
    send_l: [f32; BLOCK],
    send_r: [f32; BLOCK],
    out_l: [f32; BLOCK],
    out_r: [f32; BLOCK],
    monitor: binaural::Monitor,
    duck: Vec<f32>,
    duck_hz: f32,
    mono: [f32; BLOCK],
    live: synth_live::LiveSynth,
    graph: Graph,
    keys: Vec<[f32; BLOCK]>,
    blk_l: [f32; BLOCK],
    blk_r: [f32; BLOCK],
    pre_l: [f32; BLOCK],
    pre_r: [f32; BLOCK],
    bus_rms: Vec<f32>,
    /// ABI 13: a helper engine (a Web Worker with a share of the parts) exports its block instead of decoding it;
    /// the worklet's engine adds the helpers' blocks (`import`) before its own decode, graph and room
    helper: bool,
    import_on: bool,
    xport: Vec<f32>,
    import: Vec<f32>,
}

/// The block a helper exports and the worklet's engine imports: the field `[K][BLOCK]`, then the direct pair and the
/// room send pair, `BLOCK` each.
pub const XPORT_LEN: usize = (binaural::K + 4) * BLOCK;

impl PreviewEngine {
    pub fn new(sr: u32, num_stems: u32, _max_samples: u32) -> Option<Self> {
        if sr < 8000 || num_stems == 0 {
            return None;
        }
        let n = (num_stems as usize).min(MAX_STEMS);
        let srf = sr as f32;
        let smooth_a = 1.0 - (-1.0 / (SMOOTH_TAU_S * srf)).exp();
        Some(Self {
            sr: srf,
            law: DistanceLaw::default(),
            cue: HeightCue::OFF,
            smooth_a,
            playhead: 0,
            stems: (0..n).map(|_| Stem::new()).collect(),
            stem_rms: vec![0.0; n],
            room: FdnRoom::new(srf),
            room_external: false,
            staging: vec![0; CHUNK_FRAMES * 2],
            send_l: [0.0; BLOCK],
            send_r: [0.0; BLOCK],
            out_l: [0.0; BLOCK],
            out_r: [0.0; BLOCK],
            monitor: binaural::Monitor::new(smooth_a),
            duck: Vec::new(),
            duck_hz: 0.0,
            mono: [0.0; BLOCK],
            live: synth_live::LiveSynth::new(),
            graph: Graph::new(srf),
            keys: vec![[0.0; BLOCK]; n],
            blk_l: [0.0; BLOCK],
            blk_r: [0.0; BLOCK],
            pre_l: [0.0; BLOCK],
            pre_r: [0.0; BLOCK],
            bus_rms: Vec::new(),
            helper: false,
            import_on: false,
            xport: vec![0.0; XPORT_LEN],
            import: vec![0.0; XPORT_LEN],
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
        s.win0 = 0;
        s.win_cap = frames as usize;
        s.stream = false;
        s.scale = if scale.is_finite() && scale > 0.0 { scale } else { 0.0 };
        s.air_zl = 0.0;
        s.air_zr = 0.0;
        s.height.z = [[0.0; 2]; 2];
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
        let cap = if s.stream { s.win_cap.min(s.frames - s.win0.min(s.frames)) } else { s.frames };
        if have + n > cap {
            return -3;
        }
        s.data.extend_from_slice(&self.staging[..n * s.channels]);
        s.filled_frames() as i32
    }

    /// Mark a stem complete; it fades in from silence over the glide time.
    pub fn stem_end(&mut self, idx: u32) -> i32 {
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        if !s.stream {
            s.frames = s.filled_frames();
        }
        s.ready = true;
        s.cur_gl = 0.0;
        s.cur_gr = 0.0;
        s.cur_gs = 0.0;
        s.sh.fade_in();
        s.frames as i32
    }

    pub fn stem_clear(&mut self, idx: u32) {
        if let Some(s) = self.stems.get_mut(idx as usize) {
            s.ready = false;
            s.data = Vec::new();
            s.frames = 0;
            s.win0 = 0;
            s.stream = false;
        }
    }

    /// ABI 13: start a streamed stem: `total` frames in all, of which the engine holds at most `window` at a time
    /// (reserved now, so feeding it later never allocates on the audio thread). Nothing plays until `stem_end`.
    pub fn stem_stream_begin(&mut self, idx: u32, start: u32, total: u32, channels: u32, scale: f32, window: u32) -> i32 {
        let win = (window as usize).min(total as usize).max(1);
        let rc = self.stem_begin(idx, start, win as u32, channels, scale);
        if rc != 0 {
            return rc;
        }
        let s = &mut self.stems[idx as usize];
        s.frames = total as usize;
        s.win_cap = win;
        s.stream = true;
        0
    }

    /// ABI 13: move a streamed stem's window to start `win0` frames after the stem's start. The frames it already
    /// holds past that point are kept (moved to the front); a jump outside them (a seek) empties it. Returns the
    /// frames it now holds, which the page then tops up with `stem_append`.
    pub fn stem_window(&mut self, idx: u32, win0: u32) -> i32 {
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        if !s.stream {
            return -1;
        }
        let w = (win0 as usize).min(s.frames);
        let have = s.filled_frames();
        if w >= s.win0 && w <= s.win0 + have {
            let drop = (w - s.win0) * s.channels;
            if drop > 0 {
                let len = s.data.len();
                s.data.copy_within(drop..len, 0);
                s.data.truncate(len - drop);
            }
        } else {
            s.data.clear();
        }
        s.win0 = w;
        s.filled_frames() as i32
    }

    /// ABI 13: a helper engine exports its block (`export_ptr`, `XPORT_LEN` floats) and never decodes, mixes the
    /// graph or runs the room.
    pub fn set_helper(&mut self, on: u32) {
        self.helper = on != 0;
    }

    /// ABI 13: add the block at `import_ptr` (the helpers' blocks, summed by the page) to this engine's own, before
    /// its decode, graph and room. The page writes it fresh before every block.
    pub fn set_import(&mut self, on: u32) {
        self.import_on = on != 0;
        if !self.import_on {
            self.import.fill(0.0);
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
        let cue = self.cue;
        let Some(s) = self.stems.get_mut(stem_idx as usize) else { return };
        s.el_rad = if el_rad.is_finite() { el_rad } else { 0.0 };
        s.update_height(&cue, sr);
        if muted != 0 || !gain.is_finite() || gain <= 0.0 {
            s.tgt_gl = 0.0;
            s.tgt_gr = 0.0;
            s.tgt_gs = 0.0;
            s.sh.silence();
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
        // the headphone monitor's encoder: the same direction and level, unpanned (the head filters place it)
        s.sh.aim(az, el, g * dist_gain);

        // air: max(min_hz, min(0.45 sr, 22000 / (1 + damp (d - ref)))) beyond the reference (dsp_utils._air_absorb)
        s.tgt_air = if d <= law.air_ref {
            1.0
        } else {
            let fc = (22000.0 / (1.0 + law.air_damp * (d - law.air_ref))).max(law.air_min_hz).min(sr * 0.45);
            (1.0 - (-2.0 * PI * fc / sr).exp()).clamp(0.01, 1.0)
        };
    }

    /// Replace a stem's EQ with no bands (then add them with `stem_eq_band`); its filter state starts clean.
    pub fn stem_eq_clear(&mut self, idx: u32) {
        if let Some(s) = self.stems.get_mut(idx as usize) {
            s.chain.n_bands = 0;
        }
    }

    /// Append one EQ band (`Band::rbj` kinds); returns the band count, or -1 once the stem holds MAX_BANDS.
    pub fn stem_eq_band(&mut self, idx: u32, kind: u32, f0: f32, gain_db: f32, q: f32) -> i32 {
        let sr = self.sr as f64;
        let Some(s) = self.stems.get_mut(idx as usize) else { return -1 };
        let c = &mut s.chain;
        if c.n_bands >= MAX_BANDS || !f0.is_finite() || !gain_db.is_finite() || !q.is_finite() {
            return -1;
        }
        c.bands[c.n_bands] = Band::rbj(kind, f0 as f64, gain_db as f64, q as f64, sr);
        c.n_bands += 1;
        c.n_bands as i32
    }

    /// A stem's compressor (ratio <= 1 turns it off) and its gain staging `pre` (linear) that the detector hears.
    pub fn set_stem_comp(&mut self, idx: u32, thr_db: f32, ratio: f32, attack_ms: f32, release_ms: f32, pre: f32) {
        let sr = self.sr as f64;
        let Some(s) = self.stems.get_mut(idx as usize) else { return };
        let c = &mut s.chain;
        let ok = thr_db.is_finite() && ratio.is_finite() && attack_ms.is_finite() && release_ms.is_finite();
        c.comp_on = ok && ratio > 1.0;
        if !c.comp_on {
            c.env = 0.0;
            return;
        }
        c.thr_db = thr_db as f64;
        c.slope = 1.0 - 1.0 / (ratio as f64).min(100.0);
        c.atk_a = (-1.0 / (((attack_ms as f64).max(0.05) * 1e-3) * sr)).exp();
        c.rel_a = (-1.0 / (((release_ms as f64).max(1.0) * 1e-3) * sr)).exp();
        c.pre = if pre.is_finite() && pre > 0.0 { pre as f64 } else { 1.0 };
    }

    /// Per-stem LFO modulator preview (`depth` 0..1 modulates gain).
    pub fn set_stem_mod(&mut self, idx: u32, rate_hz: f32, depth: f32) {
        let Some(s) = self.stems.get_mut(idx as usize) else { return };
        s.mod_hz = if rate_hz.is_finite() && rate_hz > 0.0 { rate_hz.clamp(0.05, 40.0) } else { 0.0 };
        s.mod_depth = if depth.is_finite() { depth.clamp(0.0, 1.0) } else { 0.0 };
    }

    /// Smooth dynamic swell preview: expression-driven high-shelf bloom above 2.5 * f0_hz.
    pub fn set_stem_swell(&mut self, idx: u32, tilt_db: f32, f0_hz: f32, expr_norm: f32) {
        let sr = self.sr as f64;
        let Some(s) = self.stems.get_mut(idx as usize) else { return };
        if !tilt_db.is_finite() || !f0_hz.is_finite() || !expr_norm.is_finite() || tilt_db.abs() < 1e-3 {
            s.swell_on = false;
            return;
        }
        let u = (expr_norm as f64).clamp(0.0, 1.0);
        let gain_db = (u - 0.5) * (tilt_db as f64);
        let fc = ((f0_hz as f64).max(80.0) * 2.5).clamp(250.0, sr * 0.42);
        let b = Band::rbj(4, fc, gain_db, 0.707, sr);
        let z = if s.swell_on { s.swell_band.z } else { [[0.0; 2]; 2] };
        s.swell_band = Band { z, ..b };
        s.swell_on = true;
    }

    /// The stereo height cue (ABI 6): `db` at full height (0 = off), the band's centre and Q; every stem's filter
    /// follows at once from the elevation it was last placed at.
    pub fn set_height_cue(&mut self, db: f32, hz: f32, q: f32) {
        let ok = db.is_finite() && hz.is_finite() && q.is_finite() && hz > 0.0 && q > 0.0;
        self.cue = if ok { HeightCue { db: db.clamp(0.0, 24.0), hz, q } } else { HeightCue::OFF };
        let (cue, sr) = (self.cue, self.sr);
        for s in &mut self.stems {
            s.update_height(&cue, sr);
        }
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

    /// true: the send bus leaves the engine (the host convolves it); false: the internal FDN plays the room.
    pub fn set_room_external(&mut self, on: bool) {
        self.room_external = on;
        self.room.clear();
        self.room.active = false;
    }

    pub fn send_left_ptr(&self) -> *const f32 {
        self.send_l.as_ptr()
    }

    pub fn send_right_ptr(&self) -> *const f32 {
        self.send_r.as_ptr()
    }

    /// ABI 8: room for `n` duck gains (linear) at `hz` per second; the host fills them through `duck_ptr`. `n` 0 or
    /// a bad rate removes the curve (nothing is ducked). Returns the count held, or -1.
    pub fn duck_alloc(&mut self, n: u32, hz: f32) -> i32 {
        if n == 0 || !hz.is_finite() || hz <= 0.0 || n > 1 << 22 {
            self.duck = Vec::new();
            self.duck_hz = 0.0;
            return if n == 0 { 0 } else { -1 };
        }
        self.duck = vec![1.0; n as usize];
        self.duck_hz = hz;
        n as i32
    }

    pub fn duck_ptr(&mut self) -> *mut f32 {
        self.duck.as_mut_ptr()
    }

    pub fn set_stem_ducked(&mut self, idx: u32, on: u32) {
        if let Some(s) = self.stems.get_mut(idx as usize) {
            s.ducked = on != 0;
        }
    }

    /// The duck gain at sample `pos`: the curve read linearly, 1 outside it.
    fn duck_at(duck: &[f32], hz: f32, sr: f32, pos: usize) -> f32 {
        if duck.is_empty() {
            return 1.0;
        }
        let x = pos as f32 * hz / sr;
        let i = x as usize;
        if i + 1 >= duck.len() {
            return if i < duck.len() { duck[i] } else { 1.0 };
        }
        let f = x - i as f32;
        let g = duck[i] + (duck[i + 1] - duck[i]) * f;
        if g.is_finite() { g.clamp(0.0, 1.0) } else { 1.0 }
    }

    pub fn seek(&mut self, sample_pos: u32) {
        self.playhead = sample_pos as usize;
        for s in &mut self.stems {
            s.air_zl = 0.0;
            s.air_zr = 0.0;
            s.chain.reset();
            s.height.z = [[0.0; 2]; 2];
        }
        self.stem_rms.fill(0.0);
        self.room.clear();
        self.room.active = false;
        self.monitor.reset();
    }

    /// ABI 7: 0 = the speaker pan, 1 = the headphone monitor (heard once a filter set is committed);
    /// ABI 12: 2 = a speaker layout's field (heard once its decoder is committed).
    pub fn set_monitor(&mut self, mode: u32) {
        let on = mode == 1 || mode == 2;
        let layout = mode == 2;
        if on != self.monitor.on || layout != self.monitor.layout {
            self.monitor.layout = layout;
            self.monitor.reset();
            for s in &mut self.stems {
                s.sh.snap();
            }
        }
        self.monitor.on = on;
    }

    pub fn render_128(&mut self, playing: u32) -> u32 {
        self.out_l = [0.0; BLOCK];
        self.out_r = [0.0; BLOCK];
        self.send_l = [0.0; BLOCK];
        self.send_r = [0.0; BLOCK];
        if playing == 0 {
            self.stem_rms.fill(0.0);
            return self.playhead as u32;
        }
        let inv_n = 1.0 / (BLOCK as f32);
        let pos0 = self.playhead;
        let sa = self.smooth_a;
        let mut any_send = false;
        let bin = if self.helper { self.monitor.on } else { self.monitor.active() };
        let glide = self.monitor.glide;
        if bin {
            self.monitor.clear_field();
        }

        let graph_on = self.graph.ok;
        for (si, s) in self.stems.iter_mut().enumerate() {
            if s.key {
                self.keys[si] = [0.0; BLOCK];
            }
            let base = s.start + s.win0;
            let end = base + s.filled_frames();
            let silent_gain = s.cur_gl == 0.0 && s.cur_gr == 0.0 && s.cur_gs == 0.0
                && s.tgt_gl == 0.0 && s.tgt_gr == 0.0 && s.tgt_gs == 0.0;
            if !s.ready || s.scale == 0.0 || pos0 + BLOCK <= base || pos0 >= end || silent_gain {
                // nothing to hear: take the target at once (no audio, so no click)
                s.snap();
                self.stem_rms[si] = 0.0;
                continue;
            }
            let i0 = base.saturating_sub(pos0);
            let i1 = (end - pos0).min(BLOCK);
            let ch = s.channels;
            let scale = s.scale;
            let data = &s.data[..];
            // ABI 8: a ducked stem's gain at the block's two ends, interpolated per sample (1, 1 when not ducked)
            let (d0, d1) = if s.ducked {
                (Self::duck_at(&self.duck, self.duck_hz, self.sr, pos0),
                 Self::duck_at(&self.duck, self.duck_hz, self.sr, pos0 + BLOCK))
            } else {
                (1.0, 1.0)
            };
            let dd = (d1 - d0) * inv_n;
            let mut sq = 0.0_f32;
            // ABI 10: a part in the graph (routed to a bus, sending, or keying an effect) is placed into a scratch
            // block first; only a part going straight to the master can join the headphone field
            let routed = graph_on && (s.route >= 0 || !s.sends.is_empty() || s.key);
            let to_field = bin && !(graph_on && s.route >= 0);
            if routed {
                self.blk_l = [0.0; BLOCK];
                self.blk_r = [0.0; BLOCK];
                self.pre_l = [0.0; BLOCK];
                self.pre_r = [0.0; BLOCK];
            }

            let chained = s.chain.active();
            let high = s.height_on && !bin;
            let swell_on = s.swell_on;
            if s.settled() && s.cur_air >= 0.9999 && !chained && !high && !swell_on {
                // steady and unfiltered: a plain gain per channel
                let (gl, gr, gs) = (s.cur_gl, s.cur_gr, s.cur_gs);
                any_send |= gs > 0.0;
                for i in i0..i1 {
                    let k = (pos0 + i - base) * ch;
                    let sc = scale * (d0 + dd * i as f32);
                    let xl = data[k] as f32 * sc;
                    let xr = if ch == 2 { data[k + 1] as f32 * sc } else { xl };
                    let ol = xl * gl;
                    let or = xr * gr;
                    if to_field {
                        self.mono[i] = 0.5 * (xl + xr);
                    }
                    if routed {
                        self.blk_l[i] = ol;
                        self.blk_r[i] = or;
                        self.pre_l[i] = xl;
                        self.pre_r[i] = xr;
                    } else if !to_field {
                        self.out_l[i] += ol;
                        self.out_r[i] += or;
                    }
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
                let chain = &mut s.chain;
                let hb = &mut s.height;
                let sb = &mut s.swell_band;
                for i in i0..i1 {
                    gl += sa * (tgl - gl);
                    gr += sa * (tgr - gr);
                    gs += sa * (tgs - gs);
                    aa += sa * (taa - aa);
                    let k = (pos0 + i - base) * ch;
                    let sc = scale * (d0 + dd * i as f32);
                    let xl = data[k] as f32 * sc;
                    let xr = if ch == 2 { data[k + 1] as f32 * sc } else { xl };
                    let (xl, xr) = if chained { chain.run(xl, xr) } else { (xl, xr) };
                    let (xl, xr) = if swell_on { (sb.tick(0, xl as f64) as f32, sb.tick(1, xr as f64) as f32) } else { (xl, xr) };
                    // the height band on the direct path only: the send below takes the part before placement
                    let (dl, dr) = if high { (hb.tick(0, xl as f64) as f32, hb.tick(1, xr as f64) as f32) } else { (xl, xr) };
                    zl = flush(zl + aa * (dl - zl));
                    zr = flush(zr + aa * (dr - zr));
                    let ol = zl * gl;
                    let or = zr * gr;
                    if to_field {
                        self.mono[i] = 0.5 * (zl + zr);
                    }
                    if routed {
                        self.blk_l[i] = ol;
                        self.blk_r[i] = or;
                        self.pre_l[i] = xl;
                        self.pre_r[i] = xr;
                    } else if !to_field {
                        self.out_l[i] += ol;
                        self.out_r[i] += or;
                    }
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
            if to_field {
                s.sh.add(&self.mono, i0, i1, glide, &mut self.monitor.field);
            }
            if routed {
                if s.route >= 0 {
                    self.graph.feed(s.route as usize, &self.blk_l, &self.blk_r, 1.0);
                } else if !to_field {
                    for i in 0..BLOCK {
                        self.out_l[i] += self.blk_l[i];
                        self.out_r[i] += self.blk_r[i];
                    }
                }
                for &(b, lvl, pre) in &s.sends {
                    if pre {
                        self.graph.feed(b, &self.pre_l, &self.pre_r, lvl);
                    } else {
                        self.graph.feed(b, &self.blk_l, &self.blk_r, lvl);
                    }
                }
                if s.key {
                    let k = &mut self.keys[si];
                    for i in 0..BLOCK {
                        k[i] = self.blk_l[i].abs().max(self.blk_r[i].abs());
                    }
                }
            }
            self.stem_rms[si] = (0.5 * sq * inv_n).sqrt();
        }
        if self.helper {
            // a helper hands its block on: the worklet's engine decodes, mixes and rooms it with its own parts
            let kb = binaural::K * BLOCK;
            if bin {
                self.xport[..kb].copy_from_slice(&self.monitor.field[..kb]);
            } else {
                self.xport[..kb].fill(0.0);
            }
            self.xport[kb..kb + BLOCK].copy_from_slice(&self.out_l);
            self.xport[kb + BLOCK..kb + 2 * BLOCK].copy_from_slice(&self.out_r);
            self.xport[kb + 2 * BLOCK..kb + 3 * BLOCK].copy_from_slice(&self.send_l);
            self.xport[kb + 3 * BLOCK..kb + 4 * BLOCK].copy_from_slice(&self.send_r);
            if !self.xport.iter().all(|v| v.is_finite()) {
                self.xport.fill(0.0);
            }
            self.playhead = self.playhead.saturating_add(BLOCK).min(u32::MAX as usize);
            return self.playhead as u32;
        }
        if self.import_on {
            let kb = binaural::K * BLOCK;
            if bin {
                for (f, v) in self.monitor.field[..kb].iter_mut().zip(&self.import[..kb]) {
                    *f += *v;
                }
            }
            let mut sends = 0.0_f32;
            for i in 0..BLOCK {
                self.out_l[i] += self.import[kb + i];
                self.out_r[i] += self.import[kb + BLOCK + i];
                let (a, b) = (self.import[kb + 2 * BLOCK + i], self.import[kb + 3 * BLOCK + i]);
                self.send_l[i] += a;
                self.send_r[i] += b;
                sends += a.abs() + b.abs();
            }
            any_send |= sends > 0.0;
        }
        if bin {
            self.monitor.decode(&mut self.out_l, &mut self.out_r);
        }
        if graph_on {
            self.graph.run(&self.keys, &mut self.out_l, &mut self.out_r);
            for (m, b) in self.bus_rms.iter_mut().zip(self.graph.buses.iter()) {
                *m = b.rms;
            }
        }

        // Room: fed by the per-stem sends; it keeps ringing after the sends stop until its tail is gone
        let room = &mut self.room;
        if self.room_external {
            // the host convolves send_l / send_r; nothing to add here
        } else if any_send || room.active || room.wet_tgt != room.wet_cur {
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
        for i in 0..BLOCK {
            acc += self.send_l[i] + self.send_r[i];
        }
        if !acc.is_finite() {
            self.out_l = [0.0; BLOCK];
            self.out_r = [0.0; BLOCK];
            self.send_l = [0.0; BLOCK];
            self.send_r = [0.0; BLOCK];
            self.room.clear();
            self.monitor.reset();
            self.graph.reset();
        }

        self.live.render_add(&mut self.out_l, &mut self.out_r, self.sr);
        self.live.push_scope(&self.out_l, &self.out_r);
        self.playhead = self.playhead.saturating_add(BLOCK).min(u32::MAX as usize);
        self.playhead as u32
    }

    pub fn out_left_ptr(&self) -> *const f32 {
        self.out_l.as_ptr()
    }

    pub fn out_right_ptr(&self) -> *const f32 {
        self.out_r.as_ptr()
    }

    pub fn export_ptr(&self) -> *const f32 {
        self.xport.as_ptr()
    }

    pub fn import_ptr(&mut self) -> *mut f32 {
        self.import.as_mut_ptr()
    }

    pub fn stem_meters_ptr(&self) -> *const f32 {
        self.stem_rms.as_ptr()
    }

    pub fn playhead_samples(&self) -> u32 {
        self.playhead as u32
    }

    /// ABI 10: drop the routing graph; every part goes straight to the master again.
    pub fn graph_clear(&mut self) {
        self.graph.clear();
        self.bus_rms.clear();
        for s in &mut self.stems {
            s.route = -1;
            s.sends.clear();
            s.key = false;
        }
    }

    pub fn graph_bus(&mut self, gain: f32, mute: u32, out: i32) -> i32 {
        if self.graph.buses.len() >= 4 * MAX_STEMS {
            return -1;
        }
        self.bus_rms.push(0.0);
        self.graph.add_bus(gain, mute != 0, out) as i32
    }

    pub fn graph_bus_send(&mut self, from: u32, to: u32, level: f32, pre: u32) -> i32 {
        self.graph.add_send(from as usize, to as usize, level, pre != 0) as i32 - 1
    }

    #[allow(clippy::too_many_arguments)]
    pub fn graph_fx(&mut self, bus: u32, kind: u32, p: [f32; 6], mix: f32, key: i32, duck_db: f32) -> i32 {
        if key >= 0 {
            match self.stems.get_mut(key as usize) {
                Some(s) => s.key = true,
                None => return -1,
            }
        }
        self.graph.add_fx(bus as usize, kind, p, mix, key, duck_db) as i32 - 1
    }

    /// A part's out: a bus index, or -1 for the master.
    pub fn graph_stem_out(&mut self, idx: u32, bus: i32) -> i32 {
        let nb = self.graph.buses.len() as i32;
        match self.stems.get_mut(idx as usize) {
            Some(s) if bus < nb => {
                s.route = bus.max(-1);
                0
            }
            _ => -1,
        }
    }

    pub fn graph_stem_send(&mut self, idx: u32, bus: u32, level: f32, pre: u32) -> i32 {
        let nb = self.graph.buses.len();
        match self.stems.get_mut(idx as usize) {
            Some(s) if (bus as usize) < nb && level.is_finite() => {
                s.sends.push((bus as usize, level.clamp(0.0, 8.0), pre != 0));
                0
            }
            _ => -1,
        }
    }

    /// Sort the graph; -1 (and the graph silent, every part on the master) on a loop or a bad target.
    pub fn graph_commit(&mut self) -> i32 {
        if self.graph.commit() {
            self.graph.reset();
            self.graph.buses.len() as i32
        } else {
            -1
        }
    }

    pub fn bus_meters_ptr(&self) -> *const f32 {
        self.bus_rms.as_ptr()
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
    13
}

/// ABI 12: a speaker layout's decoder, `spk` speakers: `[spk][K]` AllRAD rows then `[spk][2]` fold coefficients.
#[no_mangle]
pub extern "C" fn layout_begin(spk: u32) -> i32 {
    with_engine!(-1, |e| e.monitor.layout_begin(spk))
}

#[no_mangle]
pub extern "C" fn layout_ptr() -> *mut f32 {
    with_engine!(core::ptr::null_mut(), |e| e.monitor.layout_ptr())
}

#[no_mangle]
pub extern "C" fn layout_commit() -> i32 {
    with_engine!(-1, |e| e.monitor.layout_commit())
}

/// 0 the room (MagLS head filters), 1 the stereo fold, 2 mono, 3 one speaker (`solo`).
#[no_mangle]
pub extern "C" fn set_layout_monitor(sub: u32, solo: u32) {
    with_engine!((), |e| e.monitor.set_layout_monitor(sub, solo))
}

#[no_mangle]
pub extern "C" fn speaker_count() -> u32 {
    with_engine!(0, |e| e.monitor.speakers())
}

#[no_mangle]
pub extern "C" fn speaker_meters_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.monitor.spk_rms.as_ptr())
}

#[no_mangle]
pub extern "C" fn graph_clear() {
    with_engine!((), |e| e.graph_clear())
}

#[no_mangle]
pub extern "C" fn graph_bus(gain: f32, mute: u32, out: i32) -> i32 {
    with_engine!(-1, |e| e.graph_bus(gain, mute, out))
}

#[no_mangle]
pub extern "C" fn graph_bus_send(from: u32, to: u32, level: f32, pre: u32) -> i32 {
    with_engine!(-1, |e| e.graph_bus_send(from, to, level, pre))
}

#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub extern "C" fn graph_fx(bus: u32, kind: u32, a: f32, b: f32, c: f32, d: f32, e_: f32, f: f32, mix: f32, key: i32,
                           duck_db: f32) -> i32 {
    with_engine!(-1, |e| e.graph_fx(bus, kind, [a, b, c, d, e_, f], mix, key, duck_db))
}

#[no_mangle]
pub extern "C" fn graph_stem_out(idx: u32, bus: i32) -> i32 {
    with_engine!(-1, |e| e.graph_stem_out(idx, bus))
}

#[no_mangle]
pub extern "C" fn graph_stem_send(idx: u32, bus: u32, level: f32, pre: u32) -> i32 {
    with_engine!(-1, |e| e.graph_stem_send(idx, bus, level, pre))
}

#[no_mangle]
pub extern "C" fn graph_commit() -> i32 {
    with_engine!(-1, |e| e.graph_commit())
}

#[no_mangle]
pub extern "C" fn bus_meters_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.bus_meters_ptr())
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
pub extern "C" fn set_height_cue(db: f32, hz: f32, q: f32) {
    with_engine!((), |e| e.set_height_cue(db, hz, q))
}

#[no_mangle]
pub extern "C" fn set_distance_law(falloff: f32, air_ref: f32, air_damp: f32, air_min_hz: f32) {
    with_engine!((), |e| e.set_distance_law(falloff, air_ref, air_damp, air_min_hz))
}

#[no_mangle]
pub extern "C" fn stem_eq_clear(idx: u32) {
    with_engine!((), |e| e.stem_eq_clear(idx))
}

#[no_mangle]
pub extern "C" fn stem_eq_band(idx: u32, kind: u32, f0: f32, gain_db: f32, q: f32) -> i32 {
    with_engine!(-1, |e| e.stem_eq_band(idx, kind, f0, gain_db, q))
}

#[no_mangle]
pub extern "C" fn set_stem_comp(idx: u32, thr_db: f32, ratio: f32, attack_ms: f32, release_ms: f32, pre: f32) {
    with_engine!((), |e| e.set_stem_comp(idx, thr_db, ratio, attack_ms, release_ms, pre))
}

#[no_mangle]
pub extern "C" fn set_stem_swell(idx: u32, tilt_db: f32, f0_hz: f32, expr_norm: f32) {
    with_engine!((), |e| e.set_stem_swell(idx, tilt_db, f0_hz, expr_norm))
}

#[no_mangle]
pub extern "C" fn set_stem_mod(idx: u32, rate_hz: f32, depth: f32) {
    with_engine!((), |e| e.set_stem_mod(idx, rate_hz, depth))
}

#[no_mangle]
pub extern "C" fn live_note_on(midi: u32, vel: f32, harmonics: u32, cutoff_hz: f32) {
    with_engine!((), |e| e.live.note_on(midi, vel, harmonics, cutoff_hz))
}

#[no_mangle]
pub extern "C" fn live_note_off(midi: u32) {
    with_engine!((), |e| e.live.note_off(midi))
}

#[no_mangle]
pub extern "C" fn scope_l_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.live.scope_l.as_ptr())
}

#[no_mangle]
pub extern "C" fn scope_r_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.live.scope_r.as_ptr())
}

#[no_mangle]
pub extern "C" fn scope_len() -> u32 {
    synth_live::SCOPE_LEN as u32
}

#[no_mangle]
pub extern "C" fn scope_corr() -> f32 {
    with_engine!(1.0, |e| e.live.last_corr)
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
pub extern "C" fn set_room_external(on: u32) {
    with_engine!((), |e| e.set_room_external(on != 0))
}

#[no_mangle]
pub extern "C" fn send_left_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.send_left_ptr())
}

#[no_mangle]
pub extern "C" fn send_right_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.send_right_ptr())
}

#[no_mangle]
pub extern "C" fn set_monitor(mode: u32) {
    with_engine!((), |e| e.set_monitor(mode))
}

/// Reserve the headphone decoder: `taps` per (ear, harmonic), written as `[2][36][taps]` f32 (order 5) at `binaural_filter_ptr`.
#[no_mangle]
pub extern "C" fn binaural_begin(taps: u32) -> i32 {
    with_engine!(-1, |e| e.monitor.begin(taps))
}

#[no_mangle]
pub extern "C" fn binaural_filter_ptr() -> *mut f32 {
    with_engine!(core::ptr::null_mut(), |e| e.monitor.filter_ptr())
}

/// Build the decoder from the written filters: 0, or negative when the set is refused (the old one stays).
#[no_mangle]
pub extern "C" fn binaural_commit() -> i32 {
    with_engine!(-1, |e| e.monitor.commit())
}

/// The field's rotation in radians (`immersive.rotation`'s convention); all zero turns it off.
#[no_mangle]
pub extern "C" fn set_rotation(yaw: f32, pitch: f32, roll: f32) {
    with_engine!((), |e| e.monitor.set_rotation(yaw, pitch, roll))
}

/// The harmonic order of the headphone monitor (the filter set has `(order + 1)^2` channels per ear).
#[no_mangle]
pub extern "C" fn binaural_order() -> u32 {
    binaural::ORDER as u32
}

#[no_mangle]
pub extern "C" fn duck_alloc(n: u32, hz: f32) -> i32 {
    with_engine!(-1, |e| e.duck_alloc(n, hz))
}

#[no_mangle]
pub extern "C" fn duck_ptr() -> *mut f32 {
    with_engine!(core::ptr::null_mut(), |e| e.duck_ptr())
}

#[no_mangle]
pub extern "C" fn set_stem_ducked(idx: u32, on: u32) {
    with_engine!((), |e| e.set_stem_ducked(idx, on))
}

#[no_mangle]
pub extern "C" fn seek(sample_pos: u32) {
    with_engine!((), |e| e.seek(sample_pos))
}

/// ABI 13: a streamed stem (`window` frames held at a time) and its window (`stem_window`).
#[no_mangle]
pub extern "C" fn stem_stream_begin(idx: u32, start: u32, total: u32, channels: u32, scale: f32, window: u32) -> i32 {
    with_engine!(-1, |e| e.stem_stream_begin(idx, start, total, channels, scale, window))
}

#[no_mangle]
pub extern "C" fn stem_window(idx: u32, win0: u32) -> i32 {
    with_engine!(-1, |e| e.stem_window(idx, win0))
}

/// ABI 13: a helper engine (export) and the worklet's engine taking the helpers' blocks (import).
#[no_mangle]
pub extern "C" fn set_helper(on: u32) {
    with_engine!((), |e| e.set_helper(on))
}

#[no_mangle]
pub extern "C" fn set_import(on: u32) {
    with_engine!((), |e| e.set_import(on))
}

#[no_mangle]
pub extern "C" fn export_ptr() -> *const f32 {
    with_engine!(core::ptr::null(), |e| e.export_ptr())
}

#[no_mangle]
pub extern "C" fn import_ptr() -> *mut f32 {
    with_engine!(core::ptr::null_mut(), |e| e.import_ptr())
}

#[no_mangle]
pub extern "C" fn xport_len() -> u32 {
    XPORT_LEN as u32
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
    fn a_ducked_stem_follows_the_duck_curve() {
        let sr = 44100;
        let x = vec![0.5_f32; sr as usize];
        let rms = |duck: Option<f32>| {
            let mut eng = PreviewEngine::new(sr, 1, sr).unwrap();
            eng.set_room(1.0, 0.0);
            eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
            load(&mut eng, 0, 0, &x, 1);
            if let Some(g) = duck {
                assert_eq!(eng.duck_alloc(20, 10.0), 20);
                let p = eng.duck_ptr();
                unsafe { core::slice::from_raw_parts_mut(p, 20) }.fill(g);
                eng.set_stem_ducked(0, 1);
            }
            let mut last = 0.0;
            for _ in 0..200 {
                eng.render_128(1);
                last = eng.stem_rms[0];
            }
            last
        };
        let open = rms(None);
        let half = rms(Some(0.5));
        assert!(open > 0.0);
        assert!((half / open - 0.5).abs() < 1e-3, "{half} vs {open}");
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
    fn a_streamed_stem_plays_its_window_and_moves_it() {
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
        let scale = 0.5 / 32767.0;
        // 4096 frames in all, a window of 1024: frames 0..1024 first
        assert_eq!(eng.stem_stream_begin(0, 0, 4096, 1, scale, 1024), 0);
        unsafe { core::slice::from_raw_parts_mut(eng.stem_chunk_ptr(), 1024) }.fill(32767);
        assert_eq!(eng.stem_append(0, 1024), 1024);
        assert_eq!(eng.stem_append(0, 1), -3, "never past the window");
        assert_eq!(eng.stem_end(0), 4096);
        for _ in 0..7 {
            eng.render_128(1);
        }
        assert!(energy(&eng.out_l) > 0.0);
        // slide the window to 512: the 512 frames it held past that are kept, 512 more fit
        assert_eq!(eng.stem_window(0, 512), 512);
        assert_eq!(eng.stem_append(0, 512), 1024);
        eng.render_128(1); // 896..1024, inside the window
        assert!(energy(&eng.out_l) > 0.0);
        // a seek past the window: empty until fed, silent meanwhile
        eng.seek(3000);
        assert_eq!(eng.stem_window(0, 3000), 0);
        eng.render_128(1);
        assert_eq!(energy(&eng.out_l), 0.0);
    }

    #[test]
    fn a_helpers_block_imported_sounds_like_the_part_played_here() {
        let x: Vec<f32> = (0..8192).map(|i| (i as f32 * 0.05).sin() * 0.3).collect();
        let mut alone = PreviewEngine::new(48000, 1, 0).unwrap();
        alone.set_stem_pose(0, 0.7, 0.0, 1.0, 1.0, 0, 0.2);
        load(&mut alone, 0, 0, &x, 1);
        let mut helper = PreviewEngine::new(48000, 1, 0).unwrap();
        helper.set_helper(1);
        helper.set_stem_pose(0, 0.7, 0.0, 1.0, 1.0, 0, 0.2);
        load(&mut helper, 0, 0, &x, 1);
        let mut main = PreviewEngine::new(48000, 1, 0).unwrap();
        main.set_import(1);
        for _ in 0..30 {
            alone.render_128(1);
            helper.render_128(1);
            let src = unsafe { core::slice::from_raw_parts(helper.export_ptr(), XPORT_LEN) }.to_vec();
            unsafe { core::slice::from_raw_parts_mut(main.import_ptr(), XPORT_LEN) }.copy_from_slice(&src);
            main.render_128(1);
        }
        for i in 0..BLOCK {
            assert!((alone.out_l[i] - main.out_l[i]).abs() < 1e-5, "{i}: {} vs {}", alone.out_l[i], main.out_l[i]);
            assert!((alone.out_r[i] - main.out_r[i]).abs() < 1e-5);
        }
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
    fn external_room_hands_the_send_bus_out_and_adds_no_tail() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        eng.set_room(1.0, 0.65);
        eng.set_room_external(true);
        let mut x = sine(4800, 700.0, sr, 0.5);
        x.extend(std::iter::repeat(0.0).take(4800));
        load(&mut eng, 0, 0, &x, 1);
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.5);
        let (mut sends, mut tail) = (0.0_f32, 0.0_f32);
        for b in 0..(48000 / BLOCK) {
            eng.render_128(1);
            if b * BLOCK < 4000 {
                sends += energy(&eng.send_l) + energy(&eng.send_r);
            } else if b * BLOCK > 9600 {
                tail += energy(&eng.out_l) + energy(&eng.out_r) + energy(&eng.send_l) + energy(&eng.send_r);
            }
        }
        assert!(sends > 0.0, "the send bus carries the stem while it plays");
        assert!(tail < 1e-12, "no internal room: silence once the stem has ended");
        eng.render_128(0);
        assert!(energy(&eng.send_l) == 0.0, "stopped: the bus is silent");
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

    /// A toy decoder, one tap per filter: each ear hears W plus or minus the left/right harmonic (ACN 1 is positive
    /// on the left in the SH convention), so a source's side shows as an ear level difference.
    fn toy_decoder(eng: &mut PreviewEngine) {
        let k = binaural::K;
        assert_eq!(eng.monitor.begin(1), 0);
        let f = unsafe { core::slice::from_raw_parts_mut(eng.monitor.filter_ptr(), 2 * k) };
        f[0] = 0.5;
        f[1] = 0.5;
        f[k] = 0.5;
        f[k + 1] = -0.5;
        assert_eq!(eng.monitor.commit(), 0);
    }

    fn ear_energy(eng: &mut PreviewEngine, blocks: usize) -> (f32, f32) {
        let (mut l, mut r) = (0.0, 0.0);
        for b in 0..blocks {
            eng.render_128(1);
            if b >= blocks / 2 {
                l += energy(&eng.out_l);
                r += energy(&eng.out_r);
            }
        }
        (l, r)
    }

    #[test]
    fn the_monitor_plays_the_pan_until_its_filters_arrive() {
        let x = sine(48000, 440.0, 48000.0, 0.3);
        let run = |monitor: u32| {
            let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
            load(&mut eng, 0, 0, &x, 1);
            eng.set_monitor(monitor);
            eng.set_stem_pose(0, 0.7, 0.2, 2.0, 1.0, 0, 0.0);
            let mut out = Vec::new();
            for _ in 0..50 {
                eng.render_128(1);
                out.extend_from_slice(&eng.out_l);
            }
            out
        };
        assert_eq!(run(0), run(1));
    }

    #[test]
    fn the_monitor_places_a_part_by_its_direction_and_the_rotation_turns_it() {
        let x = sine(48000, 440.0, 48000.0, 0.3);
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        load(&mut eng, 0, 0, &x, 1);
        toy_decoder(&mut eng);
        eng.set_monitor(1);
        eng.set_stem_pose(0, 1.2, 0.0, 1.0, 1.0, 0, 0.0); // to the right
        let (l, r) = ear_energy(&mut eng, 60);
        assert!(r > 4.0 * l, "right {r} left {l}");
        // turned by -140 degrees of yaw, the same part is on the left
        eng.monitor.set_rotation(-140f32.to_radians(), 0.0, 0.0);
        let (l, r) = ear_energy(&mut eng, 60);
        assert!(l > 4.0 * r, "left {l} right {r}");
        // muted: silence, no NaN
        eng.set_stem_pose(0, 1.2, 0.0, 1.0, 1.0, 1, 0.0);
        let (l, r) = ear_energy(&mut eng, 200);
        assert!(l < 1e-6 && r < 1e-6);
    }

    #[test]
    fn bench_24_stems_on_the_headphone_monitor() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 24, 0).unwrap();
        eng.set_room(1.8, 0.65);
        let x: Vec<f32> = sine(48000, 220.0, sr, 0.3).into_iter().flat_map(|v| [v, -v]).collect();
        for i in 0..24 {
            load(&mut eng, i, 0, &x, 2);
        }
        let taps = 279; // the engine's 256-tap MagLS set at 48 kHz
        assert_eq!(eng.monitor.begin(taps), 0);
        let f = unsafe { core::slice::from_raw_parts_mut(eng.monitor.filter_ptr(), 2 * binaural::K * taps as usize) };
        for (i, v) in f.iter_mut().enumerate() {
            *v = ((i * 7919 % 1000) as f32 / 1000.0 - 0.5) * 0.01;
        }
        assert_eq!(eng.monitor.commit(), 0);
        eng.set_monitor(1);
        eng.monitor.set_rotation(0.3, 0.1, 0.0);
        let iters = 300;
        let t0 = Instant::now();
        for k in 0..iters {
            for i in 0..24 {
                eng.set_stem_pose(i, (k as f32 * 0.01 + i as f32).sin(), 0.2, 2.0 + (i as f32) * 0.2, 0.5, 0, 0.3);
            }
            eng.render_128(1);
        }
        let avg_us = t0.elapsed().as_secs_f64() * 1e6 / (iters as f64);
        assert!(eng.out_l.iter().all(|v| v.is_finite()));
        assert!(avg_us < 1500.0, "render_128 took {avg_us:.1} us (> 1.5 ms)");
    }

    /// Steady-state RMS of the left output for one mono sine through stem 0 with the given chain.
    fn chain_rms(hz: f32, amp: f32, setup: impl Fn(&mut PreviewEngine)) -> f32 {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        load(&mut eng, 0, 0, &sine(48000, hz, sr, amp), 1);
        setup(&mut eng);
        eng.set_stem_pose(0, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
        let mut tail = Vec::new();
        for b in 0..300 {
            eng.render_128(1);
            if b >= 150 {
                tail.extend_from_slice(&eng.out_l);
            }
        }
        (energy(&tail) / tail.len() as f32).sqrt()
    }

    #[test]
    fn eq_bands_shape_the_stem_as_rbj_biquads() {
        let flat = chain_rms(1000.0, 0.3, |_| {});
        // +6 dB peak at 1 kHz: +6 dB at its centre
        let peak = chain_rms(1000.0, 0.3, |e| {
            e.stem_eq_clear(0);
            assert_eq!(e.stem_eq_band(0, 0, 1000.0, 6.0, 1.0), 1);
        });
        let db = 20.0 * (peak / flat).log10();
        assert!((db - 6.0).abs() < 0.2, "peak band gave {db:.2} dB");
        // 4-pole high-pass at 200 Hz: a 50 Hz sine falls by ~48 dB
        let lo = chain_rms(50.0, 0.3, |_| {});
        let hp = chain_rms(50.0, 0.3, |e| {
            e.stem_eq_band(0, 1, 200.0, 0.0, 0.707);
            e.stem_eq_band(0, 1, 200.0, 0.0, 0.707);
        });
        assert!(20.0 * (hp / lo).log10() < -40.0);
        // cleared: back to flat
        let back = chain_rms(1000.0, 0.3, |e| {
            e.stem_eq_band(0, 0, 1000.0, 6.0, 1.0);
            e.stem_eq_clear(0);
        });
        assert!((back - flat).abs() < 1e-4);
    }

    #[test]
    fn compressor_follows_the_engine_gain_law() {
        // a 0 dBFS-peak sine, threshold -20 dB, 4:1: the peak settles 15 dB lower (slope 0.75 x 20 dB)
        let dry = chain_rms(440.0, 1.0, |_| {});
        let comp = chain_rms(440.0, 1.0, |e| e.set_stem_comp(0, -20.0, 4.0, 5.0, 200.0, 1.0));
        let db = 20.0 * (comp / dry).log10();
        assert!(db < -12.0 && db > -16.0, "compressor gave {db:.2} dB");
        // the detector hears the stage gain: at -30 dB staging the same stem is under the threshold
        let quiet = chain_rms(440.0, 1.0, |e| e.set_stem_comp(0, -20.0, 4.0, 5.0, 200.0, 0.0316));
        assert!((20.0 * (quiet / dry).log10()).abs() < 0.1);
        // ratio 1 is off
        let off = chain_rms(440.0, 1.0, |e| e.set_stem_comp(0, -20.0, 1.0, 5.0, 200.0, 1.0));
        assert!((off - dry).abs() < 1e-4);
    }

    /// The settled RMS (dB) of one stem's left output for a sine at `hz`, placed at `el_rad`, after `setup`.
    fn height_rms_db(hz: f32, el_rad: f32, setup: impl Fn(&mut PreviewEngine)) -> (f32, f32) {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 1, 0).unwrap();
        load(&mut eng, 0, 0, &sine(48000, hz, sr, 0.5), 1);
        setup(&mut eng);
        eng.set_stem_pose(0, 0.0, el_rad, 1.0, 1.0, 0, 0.5);
        eng.set_room_external(true);
        for _ in 0..100 {
            eng.render_128(1);
        }
        let (mut out, mut send) = (0.0_f32, 0.0_f32);
        for _ in 0..50 {
            eng.render_128(1);
            out += energy(&eng.out_l);
            send += energy(&eng.send_l);
        }
        (10.0 * out.log10(), 10.0 * send.log10())
    }

    #[test]
    fn height_cue_raises_the_band_above_the_ear_only() {
        let half = PI * 0.5;
        let on = |e: &mut PreviewEngine| e.set_height_cue(3.0, 7500.0, 1.0);
        // off by default: a part overhead is not filtered
        let (base, base_send) = height_rms_db(7500.0, half, |_| {});
        // on: +3 dB at the centre for a part straight overhead, + 3 sin(30 deg) = 1.5 dB at 30 deg
        let (top, top_send) = height_rms_db(7500.0, half, on);
        assert!((top - base - 3.0).abs() < 0.05, "overhead: {}", top - base);
        let (mid, _) = height_rms_db(7500.0, PI / 6.0, on);
        assert!((mid - base - 1.5).abs() < 0.05, "30 deg: {}", mid - base);
        // at or below the ear, nothing; far from the band, nothing; the send is never filtered
        let (ear, _) = height_rms_db(7500.0, 0.0, on);
        let (below, _) = height_rms_db(7500.0, -0.3, on);
        assert!((ear - base).abs() < 1e-3 && (below - base).abs() < 1e-3);
        let (low_off, _) = height_rms_db(200.0, half, |_| {});
        let (low_on, _) = height_rms_db(200.0, half, on);
        assert!((low_on - low_off).abs() < 0.05);
        assert!((top_send - base_send).abs() < 1e-3);
        // a bad setting is off, not NaN
        let (bad, _) = height_rms_db(7500.0, half, |e| e.set_height_cue(f32::NAN, 7500.0, 1.0));
        assert!((bad - base).abs() < 1e-3);
    }

    #[test]
    fn bench_24_stems_with_eq_and_compressor() {
        let sr = 48000.0;
        let mut eng = PreviewEngine::new(48000, 24, 0).unwrap();
        eng.set_room(1.8, 0.65);
        let x: Vec<f32> = sine(48000, 220.0, sr, 0.3).into_iter().flat_map(|v| [v, -v]).collect();
        for i in 0..24 {
            load(&mut eng, i, 0, &x, 2);
            for k in 0..6 {
                eng.stem_eq_band(i, k % 5, 100.0 + 900.0 * k as f32, 3.0, 0.9);
            }
            eng.set_stem_comp(i, -24.0, 3.0, 10.0, 150.0, 1.0);
            eng.set_stem_pose(i, i as f32 * 0.2, 0.0, 2.0, 0.5, 0, 0.3);
        }
        let iters = 300;
        let t0 = Instant::now();
        for _ in 0..iters {
            eng.render_128(1);
        }
        let avg_us = t0.elapsed().as_secs_f64() * 1e6 / (iters as f64);
        eprintln!("24 stems, 6 bands + comp: {avg_us:.1} us per 128-sample block");
        assert!(avg_us < 1000.0, "render_128 took {avg_us:.1} us (> 1 ms)");
    }

    fn steady(eng: &mut PreviewEngine, blocks: usize) -> (f32, f32) {
        let (mut el, mut er) = (0.0, 0.0);
        for _ in 0..blocks {
            eng.render_128(1);
        }
        for _ in 0..40 {
            eng.render_128(1);
            el += energy(&eng.out_l);
            er += energy(&eng.out_r);
        }
        (el, er)
    }

    fn one_part(sr: u32, n: u32) -> PreviewEngine {
        let mut eng = PreviewEngine::new(sr, n, sr).unwrap();
        eng.set_room(1.0, 0.0);
        for i in 0..n {
            eng.set_stem_pose(i, 0.0, 0.0, 1.0, 1.0, 0, 0.0);
            load(&mut eng, i, 0, &vec![0.25_f32; sr as usize], 1);
        }
        eng
    }

    #[test]
    fn a_part_routed_through_a_bus_takes_the_bus_level() {
        let sr = 44100;
        let mut direct = one_part(sr, 1);
        let (d, _) = steady(&mut direct, 60);
        let mut eng = one_part(sr, 1);
        let b = eng.graph_bus(0.5, 0, -1);
        assert_eq!(eng.graph_stem_out(0, b), 0);
        assert_eq!(eng.graph_commit(), 1);
        let (r, _) = steady(&mut eng, 60);
        assert!((r / d - 0.25).abs() < 1e-3, "-6 dB bus: {r} vs {d}");
        assert!(eng.bus_rms[0] > 0.0);
        // a muted bus is silent, and a graph with a loop plays nothing through its buses
        let mut eng = one_part(sr, 1);
        let b = eng.graph_bus(1.0, 1, -1);
        eng.graph_stem_out(0, b);
        eng.graph_commit();
        assert_eq!(steady(&mut eng, 10).0, 0.0);
        let mut eng = one_part(sr, 1);
        let a = eng.graph_bus(1.0, 0, 1);
        let b = eng.graph_bus(1.0, 0, -1);
        assert_eq!(eng.graph_bus_send(b as u32, a as u32, 1.0, 0), 0);
        assert_eq!(eng.graph_commit(), -1);
        eng.graph_stem_out(0, a);
        assert!(steady(&mut eng, 10).0 > 0.0, "a refused graph leaves the part on the master");
        // clearing puts every part back on the master
        let mut eng = one_part(sr, 1);
        let b = eng.graph_bus(0.0, 0, -1);
        eng.graph_stem_out(0, b);
        eng.graph_commit();
        eng.graph_clear();
        assert!((steady(&mut eng, 60).0 / d - 1.0).abs() < 1e-3);
    }

    #[test]
    fn a_send_reaches_an_aux_reverb_and_a_key_pulls_a_bus_down() {
        let sr = 44100;
        let mut eng = one_part(sr, 2);
        let aux = eng.graph_bus(1.0, 0, -1) as u32;
        // a wet-only room on the aux; part 0 sends to it, part 1 is muted at its pose
        assert_eq!(eng.graph_fx(aux, 4, [2.0, 10.0, 6000.0, 0.0, 0.0, 0.0], 1.0, -1, 0.0), 0);
        eng.set_stem_pose(1, 0.0, 0.0, 1.0, 0.0, 0, 0.0);
        assert_eq!(eng.graph_stem_send(0, aux, 1.0, 0), 0);
        assert_eq!(eng.graph_commit(), 1);
        let mut dry = one_part(sr, 2);
        dry.set_stem_pose(1, 0.0, 0.0, 1.0, 0.0, 0, 0.0);
        assert!(steady(&mut eng, 60).0 > steady(&mut dry, 60).0 * 1.05, "the aux adds its room");

        // part 1 keys a compressor on the bus part 0 plays through
        let mut eng = one_part(sr, 2);
        let grp = eng.graph_bus(1.0, 0, -1);
        eng.graph_stem_out(0, grp);
        assert_eq!(eng.graph_fx(grp as u32, 1, [-30.0, 20.0, 1.0, 50.0, 0.0, 0.0], 1.0, 1, 0.0), 0);
        eng.graph_commit();
        let mut open = one_part(sr, 1);
        let (o, _) = steady(&mut open, 60);
        let (k, _) = steady(&mut eng, 60);
        // the key itself plays on the master too, in phase with the part: the part's share is sqrt(k / o) - 1
        let g = (k / o).sqrt() - 1.0;
        assert!(g < 0.2, "keyed: the bus at {g} of its level");
    }

    /// Speed: 64 parts into 16 buses, each with an EQ, a compressor and a reverb, and every part sending to an aux
    /// with a delay. Prints how many times faster than real time one core runs it.
    #[test]
    fn graph_speed() {
        let sr = 48000;
        let secs = 2usize;
        let n = 64u32;
        let mut eng = PreviewEngine::new(sr, n, sr).unwrap();
        eng.set_room(1.5, 0.0);
        let x = sine(sr as usize * secs, 220.0, sr as f32, 0.2);
        for i in 0..n {
            eng.set_stem_pose(i, (i as f32 * 0.1).sin(), 0.0, 1.5, 1.0, 0, 0.2);
            load(&mut eng, i, 0, &x, 1);
        }
        let aux = eng.graph_bus(0.8, 0, -1) as u32;
        eng.graph_fx(aux, 3, [0.3, 0.4, 5000.0, -6.0, 0.5, 0.0], 1.0, -1, 0.0);
        for b in 0..16u32 {
            let bus = eng.graph_bus(0.7, 0, -1) as u32;
            eng.graph_fx(bus, 0, [0.0, 2000.0, 3.0, 1.0, 0.0, 0.0], 1.0, -1, 0.0);
            eng.graph_fx(bus, 1, [-20.0, 3.0, 10.0, 120.0, 2.0, 0.0], 1.0, if b == 0 { -1 } else { 0 }, 0.0);
            eng.graph_fx(bus, 4, [1.8, 12.0, 7000.0, -12.0, 1.0, 0.0], 0.5, -1, 0.0);
        }
        for i in 0..n {
            eng.graph_stem_out(i, 1 + (i % 16) as i32);
            eng.graph_stem_send(i, aux, 0.3, 0);
        }
        assert_eq!(eng.graph_commit(), 17);
        let blocks = sr as usize * secs / BLOCK;
        let t = Instant::now();
        for _ in 0..blocks {
            eng.render_128(1);
        }
        let el = t.elapsed().as_secs_f64();
        let rt = secs as f64 / el;
        println!("graph_speed: 64 parts, 17 buses, {secs} s of audio in {:.1} ms = {rt:.0}x real time", el * 1e3);
        assert!(eng.out_l.iter().all(|v| v.is_finite()));
    }
}

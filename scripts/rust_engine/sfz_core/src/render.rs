//! A whole SFZ track: `scripts/sfz_py.py::render_track` in Rust.
//!
//! Two passes, so the costly part runs in parallel and the result does not depend on the thread count:
//!
//! 1. [`plan_track`] walks the notes in time order, exactly as `sfz_py` does: sustain pedal, slurred legato,
//!    keyswitches, velocity remap, region selection (key, velocity, keyswitch, random round robin from the caller's
//!    stream of draws, locc/hicc), sequence round robin, same-key release, choke groups, voice stealing and release
//!    samples. It decides every voice and every cut made to it (a cut needs only a voice's length, which the plan
//!    knows before any audio exists), and loads the samples it needs.
//! 2. [`render_job`] turns one planned voice into audio (read, envelope, filters, dynamics ride, crossfade gain,
//!    phase-aligned layer blend, phrase-end taper, cuts). Jobs are independent; the native engine runs them on all
//!    cores, the browser one after another. [`TrackPlan::place`] adds a voice into the stem, in plan order.
//!
//! Controllers: a crossfade (`xfin_*` / `xfout_*`) or a `locc`/`hicc` range reads controller N from, in order, the
//! note's own curve for N, the track's curve for N (`cc_curves`), the track's dynamics curve when N is the track's
//! `cc` controller and the patch reads it, the track's constant `controls`, and MIDI's power-on value.

use std::collections::{BTreeMap, HashMap};
use std::sync::Arc;

use crate::blend::phase_align_blend;
use crate::dsp::{biquad, biquads_stereo, butter8_lowpass, eq_biquad, filter_sections, interp_points, is_filter_type, lfo_wave, pan_gains, sosfilt_stereo, xf_gain, xfade_loop, BUTTER4_Q};
use crate::parse::{py_round, LfoSpec, Patch, Region};
use crate::voice::{env_bend, env_value, linspace_at, render_voice, DynFilter, EqDynBand, FilegEnv, FilterStage, VoicePlan};
use crate::wav::Sample;

/// Where sample frames come from (the disk natively, memory the page filled in the browser).
pub trait SampleSource {
    fn load(&mut self, path: &str) -> Result<Arc<Sample>, String>;
}

/// One note of the track, after humanisation.
#[derive(Clone, Debug, Default)]
pub struct Event {
    pub t: f64,
    pub p: i32,
    pub v: f64,
    pub off: f64,
    /// per-note pitch bend, cents
    pub c: f64,
    /// the keyswitch this note's articulation selects (the track's `keyswitches` map), if any
    pub art_ks: Option<i32>,
    /// articulation "legato" (for the slur join)
    pub legato: bool,
    /// the dynamics curve's value at the note-on, NaN when the caller has none
    pub dyn_on: f64,
    /// this note's own controller curves: (controller, [(seconds from the note-on, value 0-127)])
    pub cc: Vec<(u32, Vec<(f64, f64)>)>,
}

#[derive(Clone, Debug)]
pub enum VelCurve {
    Off,
    Gamma(f64),
    Points(Vec<(f64, f64)>),
}

#[derive(Clone, Copy, Debug)]
pub struct AutoLoop {
    pub start_frac: f64,
    pub end_frac: f64,
    pub xfade_s: f64,
    pub min_loop_s: f64,
}

/// The track's `sfz` block and play options, resolved by the caller (`sfz_rs.py` / the mixer page).
#[derive(Clone, Debug)]
pub struct Params {
    pub sr: f64,
    pub tail_s: f64,
    /// phrase-end taper (release_db, release_s), None when disabled
    pub arch: Option<(f64, f64)>,
    pub min_release_s: f64,
    pub sample_end_fade_s: f64,
    pub same_key_release: bool,
    pub same_key_release_s: f64,
    pub auto_loop: Option<AutoLoop>,
    pub sub_hp: Option<f64>,
    pub pedal: bool,
    pub pedal_gap_s: f64,
    pub vel_curve: VelCurve,
    pub bend_range_cents: f64,
    pub polyphony: usize,
    /// the controller the track's dynamics curve drives (expression 11, volume 7, modwheel 1)
    pub ccn: Option<u32>,
    pub controls: BTreeMap<u32, f64>,
    /// A6: patch `set_ccN` defaults (applied when a controller is not in `controls`)
    pub set_cc: BTreeMap<u32, f64>,
    /// the track's own controller curves: controller -> [(seconds, value 0-127)]
    pub cc_curves: BTreeMap<u32, Vec<(f64, f64)>>,
    /// the block's `patch` name, lower case (a staccato or pizzicato patch never slurs)
    pub patch_name: String,
    /// A5: overlap (s) for the notes of a patch with its own legato triggers whose name names Legato
    pub legato_overlap_s: f64,
    pub slur_overlap_s: f64,
    pub slur_glide_cents: f64,
    pub slur_glide_s: f64,
    pub slur_vel_scale: f64,
    pub phase_align: bool,
    pub dc_hp_hz: f64,
    pub trim_gain: f32,
    /// A7 player stage: delayed vibrato (depth 0 = off)
    pub player_vib_delay_ms: f64,
    pub player_vib_depth_cents: f64,
    pub player_vib_rate_hz: f64,
    pub player_vib_seed_base: u64,
    pub player_bow_attack_ms: f64,
    pub player_release_dip_db: f64,
    pub spectral_on: bool,
    pub spectral_tilt_db: f64,
    pub spectral_brass_drive: f64,
    pub vel_xfade: f64,
    pub formant_fix: bool,
    pub release_ring: bool,
    pub player_noise_db: Option<f64>,
    /// the round-robin random stream: one draw per sounding note-on, used in order (numpy's default_rng, from the caller)
    pub rand_stream: Vec<f64>,
}

impl Default for Params {
    fn default() -> Self {
        Params {
            sr: 44100.0,
            tail_s: 3.0,
            arch: Some((2.5, 0.12)),
            min_release_s: 0.03,
            sample_end_fade_s: 0.04,
            same_key_release: true,
            same_key_release_s: 0.12,
            auto_loop: None,
            sub_hp: None,
            pedal: false,
            pedal_gap_s: 0.25,
            vel_curve: VelCurve::Off,
            bend_range_cents: 200.0,
            polyphony: 256,
            ccn: Some(11),
            controls: BTreeMap::new(),
            set_cc: BTreeMap::new(),
            cc_curves: BTreeMap::new(),
            patch_name: String::new(),
            legato_overlap_s: 0.04,
            slur_overlap_s: 0.025,
            slur_glide_cents: -20.0,
            slur_glide_s: 0.04,
            slur_vel_scale: 0.88,
            phase_align: true,
            dc_hp_hz: 0.0,
            trim_gain: 1.0,
            player_vib_delay_ms: 200.0,
            player_vib_depth_cents: 0.0,
            player_vib_rate_hz: 5.0,
            player_vib_seed_base: 0,
            player_bow_attack_ms: 0.0,
            player_release_dip_db: 0.0,
            spectral_on: false,
            spectral_tilt_db: 6.0,
            spectral_brass_drive: 0.0,
            vel_xfade: 0.0,
            formant_fix: false,
            release_ring: false,
            player_noise_db: None,
            rand_stream: Vec::new(),
        }
    }
}

/// The track's dynamics curve (`dyn_level`), sampled every `hop` frames from frame 0; empty when it is unknown.
#[derive(Clone, Debug, Default)]
pub struct DynCurve {
    pub hop: usize,
    pub vals: Vec<f64>,
}

impl DynCurve {
    pub fn known(&self) -> bool {
        !self.vals.is_empty() && self.hop > 0
    }
    pub fn at(&self, t: f64, sr: f64) -> f64 {
        if !self.known() {
            return 1.0;
        }
        let x = (t * sr / self.hop as f64).max(0.0);
        // x is never negative, so truncation is the floor (`f64::floor` is a libm call on baseline x86-64)
        let i = x as usize;
        if i + 1 >= self.vals.len() {
            return *self.vals.last().unwrap();
        }
        let f = x - i as f64;
        self.vals[i] + (self.vals[i + 1] - self.vals[i]) * f
    }

    /// The one value `at` returns for every t in [t0, t1] when the curve does not move there, else None.
    pub fn flat_over(&self, t0: f64, t1: f64, sr: f64) -> Option<f64> {
        if !self.known() {
            return Some(1.0);
        }
        let ix = |t: f64| ((t * sr / self.hop as f64).max(0.0)) as usize;
        let last = self.vals.len() - 1;
        let (a, b) = (ix(t0).min(last), (ix(t1) + 1).min(last));
        let v = self.vals[a];
        if !v.is_finite() || self.vals[a..=b].iter().any(|&x| x != v) {
            return None;
        }
        Some(v)
    }
}

pub const CC_INITIAL: [(u32, f64); 3] = [(7, 100.0), (10, 64.0), (11, 127.0)];

/// A5: the note index of a CC-triggered voice: it has no note, so it reads the track's controller curves only.
const NO_NOTE: usize = usize::MAX;

/// The crossfade set of one region, resolved for one note.
#[derive(Clone, Debug)]
struct Xf {
    vel_gain: f64,
    /// (controller, lo_in, hi_in, lo_out, hi_out)
    ccs: Vec<(u32, f64, f64, f64, f64)>,
    cc_power: bool,
}

/// One region playing one note, ready to render.
#[derive(Clone)]
pub struct Layer {
    src: Arc<Vec<f32>>,
    plan: VoicePlan,
    on: f64,
    /// the dynamics ride: the curve's level at the note-on (None: no ride)
    lv0: Option<f64>,
    xf: Option<Xf>,
    post_gain: f32,
    /// A2: stereo width and the controller-driven gain/amplitude/pan/width stage
    amp_pan: AmpPanStage,
}

/// A2: the post-voice gain/pan/width stage. `active` when the region's width is not 100 or it carries a
/// controller gain/amplitude/pan/width map; the stage runs every 32 samples with a 5 ms one-pole smoother.
#[derive(Clone, Debug, Default)]
struct AmpPanStage {
    active: bool,
    has_cc: bool,
    w0: f64,
    base_pan: f64,
    gain_cc: Vec<(u32, f64)>,
    amplitude_cc: Vec<(u32, f64)>,
    pan_cc: Vec<(u32, f64)>,
    width_cc: Vec<(u32, f64)>,
    /// A4 `lfoN_pan`/`lfoN_width`: per-block additive pan/width (the same block the other mods use)
    pan_lfo: Vec<f64>,
    width_lfo: Vec<f64>,
}

impl Layer {
    fn len(&self) -> usize {
        self.plan.n_hold + self.plan.n_rel
    }
}

#[derive(Clone)]
pub enum JobKind {
    Single(Layer),
    /// several layers phase-aligned and blended at this fundamental
    Blend(Vec<Layer>, f64),
}

/// One voice of the stem and every cut made to it.
#[derive(Clone)]
pub struct Job {
    pub kind: JobKind,
    pub at: f64,
    pub note: usize,
    pub vel: i32,
    pub arch: bool,
    /// (cut frame, fade frames, fade shape), applied in order after rendering (A5 adds the shape)
    pub edits: Vec<(usize, usize, f64)>,
    /// B5: per-layer constant gain for velocity-layer seam smoothing (empty = unity)
    pub vel_xfade_w: Vec<f64>,
}

/// Everything the second pass needs.
pub struct TrackPlan {
    pub jobs: Vec<Job>,
    pub n: usize,
    pub stats: BTreeMap<String, u64>,
}

/// Decoded samples and their filtered copies, kept between tracks.
#[derive(Default)]
pub struct Cache {
    samples: HashMap<String, Arc<Sample>>,
    prepared: HashMap<(String, Option<(usize, usize, usize)>, i64), Arc<Vec<f32>>>,
    raw: HashMap<(String, Option<(usize, usize, usize)>), Arc<Vec<f32>>>,
    pub max_bytes: usize,
}

impl Cache {
    pub fn new(max_bytes: usize) -> Cache {
        Cache { max_bytes, ..Default::default() }
    }
    fn bytes(&self) -> usize {
        self.samples.values().map(|s| s.data.len() * 4).sum::<usize>()
            + self.prepared.values().map(|v| v.len() * 4).sum::<usize>()
            + self.raw.values().map(|v| v.len() * 4).sum::<usize>()
    }
    /// Drop everything when the cache is over its budget (it refills with what the next track needs).
    pub fn trim(&mut self) {
        if self.max_bytes > 0 && self.bytes() > self.max_bytes {
            self.clear();
        }
    }
    pub fn clear(&mut self) {
        self.samples.clear();
        self.prepared.clear();
        self.raw.clear();
    }
    fn sample(&mut self, path: &str, src: &mut dyn SampleSource) -> Result<Arc<Sample>, String> {
        if let Some(s) = self.samples.get(path) {
            return Ok(s.clone());
        }
        let s = src.load(path)?;
        if s.frames == 0 {
            return Err(format!("sample {} is empty", crate::parse::basename(path)));
        }
        self.samples.insert(path.to_string(), s.clone());
        Ok(s)
    }
}

/// Seconds a release region rings for, from its own envelope (`sfz_py._release_ring`).
fn release_ring(r: &Region) -> f64 {
    (match r.release {
        crate::parse::Time::Pct(f) => f * 0.5,
        crate::parse::Time::Sec(s) => s.max(0.25),
    }) + 0.05
}

/// Written velocity -> layer velocity (`sfz_py.remap_velocity`).
pub fn remap_velocity(v: i32, curve: &VelCurve) -> i32 {
    let vf = (v as f64).clamp(0.0, 127.0);
    match curve {
        VelCurve::Off => v,
        VelCurve::Gamma(g) => {
            let g = if *g == 0.0 { 1.0 } else { *g };
            (py_round(127.0 * (vf / 127.0).powf(g)) as i64).clamp(1, 127) as i32
        }
        VelCurve::Points(pts) => (py_round(interp_points(vf, pts)) as i64).clamp(1, 127) as i32,
    }
}

struct Ctx<'a> {
    events: &'a [Event],
    p: &'a Params,
    dynv: &'a DynCurve,
    cc_driven: bool,
}

impl Ctx<'_> {
    /// Controller `num` at time `t` during note `note` (`NO_NOTE`: a CC-triggered voice, no note curve).
    fn cc_at(&self, num: u32, t: f64, note: usize) -> f64 {
        if note != NO_NOTE {
            let e = &self.events[note];
            if let Some((_, pts)) = e.cc.iter().find(|(n, _)| *n == num) {
                return interp_points(t - e.t, pts).clamp(0.0, 127.0);
            }
        }
        if let Some(pts) = self.p.cc_curves.get(&num) {
            return interp_points(t, pts).clamp(0.0, 127.0);
        }
        if self.cc_driven && Some(num) == self.p.ccn {
            if !self.dynv.known() {
                return 127.0;
            }
            return (self.dynv.at(t, self.p.sr) * 127.0).clamp(0.0, 127.0);
        }
        self.constant(num)
    }
    fn cc_on(&self, num: u32, note: usize) -> f64 {
        if note == NO_NOTE {
            return self.cc_at(num, 0.0, note);
        }
        let e = &self.events[note];
        if self.cc_driven && Some(num) == self.p.ccn && e.cc.iter().all(|(n, _)| *n != num) && !self.p.cc_curves.contains_key(&num) {
            if e.dyn_on.is_finite() {
                return (e.dyn_on * 127.0).clamp(0.0, 127.0);
            }
            if !self.dynv.known() {
                return 127.0;
            }
        }
        self.cc_at(num, e.t, note)
    }
    fn constant(&self, num: u32) -> f64 {
        if let Some(v) = self.p.controls.get(&num) {
            return *v;
        }
        if let Some(v) = self.p.set_cc.get(&num) {
            return *v;
        }
        CC_INITIAL.iter().find(|(n, _)| *n == num).map(|x| x.1).unwrap_or(0.0)
    }
}

fn xf_of(r: &Region, vel: i32) -> Option<Xf> {
    if !r.vel_xf() && !r.cc_xf() {
        return None;
    }
    let vel_gain = if r.vel_xf() {
        xf_gain(vel as f64, r.xfin_lovel, r.xfin_hivel, r.xfout_lovel, r.xfout_hivel, r.xf_velcurve_power)
    } else {
        1.0
    };
    let mut nums: Vec<u32> = r
        .xfin_locc
        .keys()
        .chain(r.xfout_locc.keys())
        .chain(r.xfin_hicc.keys())
        .chain(r.xfout_hicc.keys())
        .copied()
        .collect();
    nums.sort_unstable();
    nums.dedup();
    let ccs = nums
        .into_iter()
        .map(|n| {
            (
                n,
                *r.xfin_locc.get(&n).unwrap_or(&0.0),
                *r.xfin_hicc.get(&n).unwrap_or(&0.0),
                *r.xfout_locc.get(&n).unwrap_or(&127.0),
                *r.xfout_hicc.get(&n).unwrap_or(&127.0),
            )
        })
        .collect();
    Some(Xf { vel_gain, ccs, cc_power: r.xf_cccurve_power })
}

/// The crossfade gain of a layer at each frame (None: unity).
fn xf_curve(ctx: &Ctx, layer: &Layer, note: usize, len: usize) -> Option<Vec<f64>> {
    let xf = layer.xf.as_ref()?;
    if xf.ccs.is_empty() {
        return Some(vec![xf.vel_gain; len]);
    }
    let sr = ctx.p.sr;
    Some(
        (0..len)
            .map(|i| {
                let t = layer.on + i as f64 / sr;
                let mut g = xf.vel_gain;
                for &(n, li, hi, lo, ho) in &xf.ccs {
                    g *= xf_gain(ctx.cc_at(n, t, note), li, hi, lo, ho, xf.cc_power);
                }
                g
            })
            .collect(),
    )
}

/// Any frame of the layer's crossfade gain above zero (a layer faded out for the whole note is not played).
fn xf_audible(ctx: &Ctx, layer: &Layer, note: usize) -> bool {
    match &layer.xf {
        None => true,
        Some(xf) if xf.ccs.is_empty() => xf.vel_gain > 0.0,
        Some(xf) => {
            if xf.vel_gain <= 0.0 {
                return false;
            }
            let sr = ctx.p.sr;
            (0..layer.len()).any(|i| {
                let t = layer.on + i as f64 / sr;
                xf.ccs.iter().all(|&(n, li, hi, lo, ho)| xf_gain(ctx.cc_at(n, t, note), li, hi, lo, ho, xf.cc_power) > 0.0)
            })
        }
    }
}

#[derive(Clone, Copy)]
struct VoiceArgs {
    pitch: i32,
    vel: i32,
    on: f64,
    off: f64,
    level: bool,
    glide_cents: f64,
    glide_s: f64,
    bend: f64,
    /// A5: `offset_random` / `offset_onccN` samples added to the region's own `offset`
    offset_add: i64,
}

/// A deterministic per-pitch jitter in [-1, 1] for `fil_random` (A1): a hash of the pitch and the random cents,
/// identical in `sfz_py._filter_jitter` (a repeated pitch gets the same offset, said in the docs).
fn filter_jitter(pitch: i32, random_c: f64) -> f64 {
    if random_c == 0.0 {
        return 0.0;
    }
    let h = (pitch as i64).wrapping_mul(1103515245).wrapping_add((random_c * 1000.0) as i64) & 0xffff;
    (h as f64 / 65535.0) * 2.0 - 1.0
}

/// A2: the static velocity gain of a region. `amp_velcurve_N` points (linear between them, implicit (0,0) and
/// (127,1) unless overridden) replace the `amp_veltrack` curve when present.
fn vel_gain(r: &Region, vel: f64) -> f64 {
    if !r.amp_velcurve.is_empty() {
        let mut pts: Vec<(f64, f64)> = r.amp_velcurve.iter().map(|(&n, &v)| (n as f64, v)).collect();
        if !r.amp_velcurve.contains_key(&0) {
            pts.insert(0, (0.0, 0.0));
        }
        if !r.amp_velcurve.contains_key(&127) {
            pts.push((127.0, 1.0));
        }
        pts.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
        return interp_points(vel, &pts).clamp(0.0, 4.0);
    }
    (vel.max(0.0) / 127.0).powf(2.0 * r.amp_veltrack.max(0.0) / 100.0)
}

/// A2: the static amplitude multiplier of a note: velocity gain, the volume and amplitude hierarchy (dB added,
/// percent multiplied), key tracking (`amp_keytrack` dB per key) and `amp_random` (deterministic per pitch).
fn static_gain(r: &Region, pitch: i32, vel: f64) -> f64 {
    let amp = (r.amplitude / 100.0)
        * (r.global_amplitude / 100.0)
        * (r.master_amplitude / 100.0)
        * (r.group_amplitude / 100.0);
    let mut db = r.volume + r.global_volume + r.master_volume + r.group_volume
        + (pitch as f64 - r.amp_keycenter) * r.amp_keytrack;
    if r.amp_random != 0.0 {
        db += r.amp_random * filter_jitter(pitch, r.amp_random);
    }
    vel_gain(r, vel) * amp * 10f64.powf(db / 20.0)
}

/// A2: the static pan of a note (pan + position + pan_veltrack + pan_keytrack + pan_random), clamped -100..100.
fn static_pan(r: &Region, pitch: i32, vel: f64) -> f64 {
    let mut p = r.pan + r.position + r.pan_veltrack * (vel / 127.0)
        + (pitch as f64 - r.pan_keycenter) * r.pan_keytrack;
    if r.pan_random != 0.0 {
        p += r.pan_random * filter_jitter(pitch, r.pan_random);
    }
    p.clamp(-100.0, 100.0)
}

/// The number of biquad sections one A1 filter type is (`lpf_4p` = 2, `lpf_6p` = 3, the rest 1).
fn dyn_section_count(kind: &str) -> usize {
    match kind {
        "lpf_4p" | "hpf_4p" => 2,
        "lpf_6p" | "hpf_6p" => 3,
        _ => 1,
    }
}

/// A3: the `_onccN` terms of one stage at time `t`: the opcode value (seconds or percent at CC 127) times CC/127,
/// added to the stage. `sfz_py._cc_stage` is the same sum.
fn cc_sum(map: &BTreeMap<u32, f64>, ctx: &Ctx, note: usize, t: f64) -> f64 {
    map.iter().map(|(&n, &v)| v * ctx.cc_at(n, t, note) / 127.0).sum()
}

/// A3: one traditional envelope resolved for a note at one controller moment, in the `VoicePlan.env` layout:
/// [delay, hold, attack, decay (seconds), sustain (%), start (%), attack_shape, decay_shape, release_shape].
/// Stage times start from their resolved seconds, add the `vel2` term (`vel2 * vel/127`, the sfzformat formula:
/// also what sfizz does) and the `_onccN` terms at `t`. Times clamp at 0, levels at 0..100.
#[allow(clippy::too_many_arguments)]
fn eg9(delay: f64, hold: f64, attack: f64, decay: f64, sustain: f64, start: f64,
      vdelay: f64, vattack: f64, vhold: f64, vdecay: f64, vsustain: f64,
      d_cc: &BTreeMap<u32, f64>, a_cc: &BTreeMap<u32, f64>, h_cc: &BTreeMap<u32, f64>,
      dec_cc: &BTreeMap<u32, f64>, sus_cc: &BTreeMap<u32, f64>, start_cc: &BTreeMap<u32, f64>,
      ashape: f64, dshape: f64, ctx: &Ctx, note: usize, t: f64, vel: f64) -> [f64; 9] {
    let vt = vel / 127.0;
    [
        (delay + vdelay * vt + cc_sum(d_cc, ctx, note, t)).max(0.0),
        (hold + vhold * vt + cc_sum(h_cc, ctx, note, t)).max(0.0),
        (attack + vattack * vt + cc_sum(a_cc, ctx, note, t)).max(0.0),
        (decay + vdecay * vt + cc_sum(dec_cc, ctx, note, t)).max(0.0),
        (sustain + vsustain * vt + cc_sum(sus_cc, ctx, note, t)).clamp(0.0, 100.0),
        (start + cc_sum(start_cc, ctx, note, t)).clamp(0.0, 100.0),
        ashape, dshape, 0.0,
    ]
}

/// A4: modulation blocks for one note: every LFO the region carries, evaluated once per 32-sample block (the same
/// block the dyn filter and the amp/pan stage use). `pitch`/`gain_db`/`amplitude_pct` carry the v1 pitchlfo/
/// amplfo and the `lfoN_pitch`/`volume`/`amplitude` targets; `cut`/`cut2`/`res`/`res2` carry fillfo and the
/// `lfoN_cutoff`/`cutoff2`/`resonance`/`resonance2` targets; `eq` carries the `lfoN_eqNGain/Freq/Bw` targets as
/// per-block `(freq, bw, gain)` additions. Depth ranges follow `Defaults.cpp`: pitch and filter modulations are
/// in cents, volume in dB, amplitude in percent.
struct ModSeries {
    pitch: Vec<f64>,
    gain_db: Vec<f64>,
    amplitude_pct: Vec<f64>,
    pan: Vec<f64>,
    width: Vec<f64>,
    cut: Vec<f64>,
    cut2: Vec<f64>,
    res: Vec<f64>,
    res2: Vec<f64>,
    eq: Vec<[f64; 9]>,
    any: bool,
}

/// One LFO's contribution: the sfizz/ARIA wave value over the note, per 32-sample block, times the (possibly
/// modulated) depth. Delay/fade extras are sampled once at the note-on (as in sfizz `LFO::start`), while freq,
/// phase offset and depth follow the controllers per block. `count > 0` stops the phase after that many cycles.
/// For SFZ v1 LFOs (`v1`) `wave` uses the v1 numbers (0 sine, 1 triangle, 2 square, 3 saw); for v2 the ARIA
/// numbers directly (see `dsp::lfo_wave`), and the optional second wave (`wave2` with its `ratio2`, `scale2`,
/// `offset2`) folds in as sfizz's normalised sub-wave sum.
#[allow(clippy::too_many_arguments)]
fn lfo_series(spec: &LfoSpec, depth: f64, depth_cc: &BTreeMap<u32, f64>, v1: bool,
              n_blocks: usize, ctx: &Ctx, note: usize, on: f64, sr: f64) -> Vec<f64> {
    let zeros = vec![0.0f64; n_blocks];
    if depth == 0.0 && depth_cc.is_empty() {
        return zeros;
    }
    let delay = (spec.delay + cc_sum(&spec.delay_cc, ctx, note, on)).max(0.0);
    let fade = (spec.fade + cc_sum(&spec.fade_cc, ctx, note, on)).max(0.0);
    let wave = if v1 {
        // v1 numbers -> ARIA numbers: 0 sine(1), 1 triangle(0), 2 square(3), 3 saw(7)
        match spec.wave { 0 => 1, 1 => 0, 2 => 3, 3 => 7, w => w }
    } else {
        spec.wave
    };
    let wave2 = if v1 { -1 } else { spec.wave2 };
    let sub = wave2 >= 0;
    let uscale = spec.scale;
    let s2s = spec.scale2;
    let dt = 32.0 / sr;
    let mut out = vec![0.0f64; n_blocks];
    let mut cycles = 0.0f64;
    for b in 0..n_blocks {
        let i0 = b * 32;
        let t = on + i0 as f64 / sr;
        let t_mid = t + 16.0 / sr;
        let t_since = t_mid - on;
        if t_since < delay {
            continue;
        }
        let freq = (spec.freq + cc_sum(&spec.freq_cc, ctx, note, t)).max(0.0);
        cycles += freq * dt;
        if spec.count > 0.0 && cycles > spec.count {
            cycles = spec.count;
        }
        let phase = (spec.phase + cc_sum(&spec.phase_cc, ctx, note, t)).rem_euclid(1.0);
        let u = (cycles + phase).rem_euclid(1.0);
        let w = lfo_wave(wave, u);
        let mut acc = spec.offset + uscale * w;
        if sub {
            let u2 = cycles.mul_add(spec.ratio2, 0.0).rem_euclid(1.0);
            acc += spec.offset2 + s2s * lfo_wave(wave2, u2);
        }
        let den = uscale + if sub { s2s } else { 0.0 };
        let shape = if den.abs() > 1e-9 { acc / den } else { 0.0 };
        let dep = depth + cc_sum(depth_cc, ctx, note, t);
        let ff = if fade <= 0.0 { 1.0 } else { ((t_since - delay) / fade).clamp(0.0, 1.0) };
        out[b] = shape * dep * ff;
    }
    out
}

/// All of a region's LFOs as per-block series, clamped to each target's sfizz depth range. The pitch target is
/// shared by `pitchlfo` and `lfoN_pitch` (whose depth is already in cents at CC 127).
fn eval_mods(r: &Region, n_blocks: usize, ctx: &Ctx, note: usize, on: f64, sr: f64) -> ModSeries {
    let mut m = ModSeries {
        pitch: vec![0.0; n_blocks], gain_db: vec![0.0; n_blocks], amplitude_pct: vec![0.0; n_blocks],
        pan: vec![0.0; n_blocks], width: vec![0.0; n_blocks], cut: vec![0.0; n_blocks], cut2: vec![0.0; n_blocks],
        res: vec![0.0; n_blocks], res2: vec![0.0; n_blocks], eq: vec![[0.0; 9]; n_blocks], any: false,
    };
    let pitchlfo = lfo_series(&r.pitchlfo, r.pitchlfo_depth, &r.pitchlfo_depth_cc, true, n_blocks, ctx, note, on, sr);
    let amplfo = lfo_series(&r.amplfo, r.amplfo_depth, &r.amplfo_depth_cc, true, n_blocks, ctx, note, on, sr);
    let fillfo = lfo_series(&r.fillfo, r.fillfo_depth, &r.fillfo_depth_cc, true, n_blocks, ctx, note, on, sr);
    let has_v1 = r.pitchlfo_depth != 0.0 || !r.pitchlfo_depth_cc.is_empty()
        || r.amplfo_depth != 0.0 || !r.amplfo_depth_cc.is_empty()
        || r.fillfo_depth != 0.0 || !r.fillfo_depth_cc.is_empty();
    for i in 0..n_blocks {
        m.pitch[i] += pitchlfo[i];
        m.gain_db[i] += amplfo[i];
        m.cut[i] += fillfo[i];
    }
    if has_v1 {
        m.any = true;
    }
    for (ln, spec) in &r.lfos {
        let Some(targets) = r.lfo_targets.get(ln) else { continue };
        for (name, tgt) in targets {
            // depth maps use target units at CC 127 (sfizz `depth_onccN`): the `lfoN_<t>_onccN` opcode value
            let series = lfo_series(spec, tgt.depth, &tgt.oncc, false, n_blocks, ctx, note, on, sr);
            let push = |acc: &mut Vec<f64>, i: usize, v: f64| { acc[i] += v; };
            for i in 0..n_blocks {
                match name.as_str() {
                    "pitch" => push(&mut m.pitch, i, series[i]),
                    "volume" => push(&mut m.gain_db, i, series[i]),
                    "amplitude" => push(&mut m.amplitude_pct, i, series[i]),
                    "pan" => push(&mut m.pan, i, series[i]),
                    "width" => push(&mut m.width, i, series[i]),
                    "cutoff" => push(&mut m.cut, i, series[i]),
                    "cutoff2" => push(&mut m.cut2, i, series[i]),
                    "resonance" => push(&mut m.res, i, series[i]),
                    "resonance2" => push(&mut m.res2, i, series[i]),
                    "eq1gain" | "eq2gain" | "eq3gain" => m.eq[i][band_of(name) * 3 + 2] += series[i],
                    "eq1freq" | "eq2freq" | "eq3freq" => m.eq[i][band_of(name) * 3] += series[i],
                    "eq1bw" | "eq2bw" | "eq3bw" => m.eq[i][band_of(name) * 3 + 1] += series[i],
                    _ => {}
                }
            }
            m.any = true;
        }
    }
    // sfizz depth ranges: pitch/fil in cents around the static value, volume in dB, amplitude in percent,
    // pan/width in points, resonance in dB, EQ freq Hz / bw octaves / gain dB
    for i in 0..n_blocks {
        m.pitch[i] = m.pitch[i].clamp(-1200.0, 1200.0);
        m.gain_db[i] = m.gain_db[i].clamp(-10.0, 10.0);
        m.amplitude_pct[i] = m.amplitude_pct[i].clamp(-125.0, 125.0);
        m.pan[i] = m.pan[i].clamp(-100.0, 100.0);
        m.width[i] = m.width[i].clamp(-100.0, 100.0);
        m.cut[i] = m.cut[i].clamp(-1200.0, 1200.0);
        m.cut2[i] = m.cut2[i].clamp(-1200.0, 1200.0);
        m.res[i] = m.res[i].clamp(-96.0, 96.0);
        m.res2[i] = m.res2[i].clamp(-96.0, 96.0);
    }
    m
}

/// Band index 0..2 from an `eqN<field>` target name
fn band_of(name: &str) -> usize {
    match name.as_bytes().get(2) {
        Some(b'2') => 1,
        Some(b'3') => 2,
        _ => 0,
    }
}

/// `sfz_py._render_voice` up to the audio: the read plan, the source (anti-aliased, auto-looped) and the gains.
fn make_layer(
    r: &Region,
    a: &VoiceArgs,
    note_lv0: f64,
    p: &Params,
    ctx: &Ctx,
    note: usize,
    cache: &mut Cache,
    src: &mut dyn SampleSource,
    stats: &mut BTreeMap<String, u64>,
) -> Result<Layer, String> {
    let path = r.sample.as_ref().ok_or("region without a sample")?;
    let smp = cache.sample(path, src)?;
    let sr = p.sr;
    let fs = smp.fs;
    let n_src = smp.frames as i64;
    let start = (r.offset + a.offset_add).clamp(0, n_src - 1);
    let stop = r.end.unwrap_or(n_src).clamp(start + 1, n_src);
    let (start, stop) = (start as usize, stop as usize);
    let sample_s = (stop - start) as f64 / fs;
    let mut cents = (a.pitch - r.pitch_keycenter) as f64 * r.pitch_keytrack + r.tune + 100.0 * r.transpose + a.bend
        + r.pitch_veltrack * (a.vel as f64 / 127.0);
    // pitch_onccN / tune_onccN
    for (n, v) in &r.pitch_oncc {
        cents += v * ctx.cc_at(*n, a.on, note) / 127.0;
    }
    for (n, v) in &r.tune_oncc {
        cents += v * ctx.cc_at(*n, a.on, note) / 127.0;
    }
    // pitch_random
    if r.pitch_random != 0.0 {
        let salt = (a.on * 100000.0) as i64 & 0x7fffffff;
        let pitch_i = a.pitch as i64 + salt;
        let h = (pitch_i * 1103515245 + (r.pitch_random * 1000.0) as i64) & 0xffff;
        let jitter = (h as f64 / 65535.0) * 2.0 - 1.0;
        cents += r.pitch_random * jitter;
    }

    let step = (fs / sr) * 2f64.powf(cents / 1200.0);
    let file_loop = smp.smpl_loop;
    let mode = r.loop_mode.clone().unwrap_or_else(|| if file_loop.is_some() { "loop_continuous".into() } else { "no_loop".into() });
    let one_shot = mode == "one_shot" || r.trigger.starts_with("release");
    let vel = a.vel as f64;
    let (n_hold, n_rel) = if one_shot {
        ((py_round((stop - start) as f64 / step) as i64).max(1) as usize, 0usize)
    } else {
        let dur = (a.off - a.on).max(0.02);
        let n_hold = (py_round(dur * sr) as i64).max(1) as usize;
        // A3: the sfzformat velocity term (`vel2 * vel / 127`, verified against sfizz) plus the CC term; this
        // replaces the old `(127 - vel) / 127` sign, so a patch with `vel2release` rings longer/shorter the other
        // way than before (the same fix applies to `vel2attack` below)
        let mut rel_s = r.release.seconds(sample_s) + r.vel2release * (vel / 127.0)
            + cc_sum(&r.ampeg_release_oncc, ctx, note, a.on);
        rel_s = rel_s.max(0.0).max(p.min_release_s);
        let n_rel = if rel_s * sr > 8.0 { py_round(rel_s * sr) as usize } else { 0 };
        (n_hold, n_rel)
    };
    let mut looping = mode == "loop_continuous" || mode == "loop_sustain";
    let (mut ls, mut le): (i64, i64) = if r.loop_end > 0 {
        (r.loop_start.max(0), r.loop_end)
    } else if let Some((s, e)) = file_loop {
        (s as i64, e as i64)
    } else {
        (r.loop_start.max(0), stop as i64 - 1)
    };
    le = le.max(ls).min(n_src - 1);
    looping = looping && le > ls;
    let needed = (start as f64 + step * n_hold as f64) > (stop as f64 - 1.0);
    let mut auto: Option<(usize, usize, usize)> = None;
    if let (false, false, false, Some(al), true) = (looping, one_shot, r.reverse, p.auto_loop, needed) {
        let a0 = start as i64 + (al.start_frac * (stop - start) as f64) as i64;
        let a1 = start as i64 + (al.end_frac * (stop - start) as f64) as i64;
        if (a1 - a0) as f64 / fs >= al.min_loop_s {
            ls = a0;
            le = a1;
            looping = true;
            auto = Some((a0 as usize, a1 as usize, (al.xfade_s * fs) as usize));
            *stats.entry("auto_looped".into()).or_default() += 1;
        }
    } else if needed && !looping && !one_shot {
        *stats.entry("sample_ran_out".into()).or_default() += 1;
    }
    let mut n_glide = if a.glide_cents != 0.0 && a.glide_s > 0.0 && !r.reverse && !one_shot {
        py_round(a.glide_s * sr) as usize
    } else {
        0
    };
    n_glide = n_glide.min(n_hold.saturating_sub(1));

    // A5 `loop_crossfade` (seconds): the loop seam equal-power crossfaded once, the same xfade the auto-loop uses
    let cf: Option<(usize, usize, usize)> = if looping && r.loop_crossfade > 0.0 && le > ls {
        Some((ls as usize, le as usize, (r.loop_crossfade * fs) as usize))
    } else {
        None
    };
    let xf_loop = auto.or(cf);
    // the source: the raw frames, crossfade-looped when auto-looped or `loop_crossfade`, low-passed when pitched up
    let raw_key = (path.clone(), xf_loop);
    let data = match cache.raw.get(&raw_key) {
        Some(d) => d.clone(),
        None => {
            let d = match xf_loop {
                Some((l0, l1, xf)) => Arc::new(xfade_loop(&smp.data, l0, l1, xf)),
                None => Arc::new(smp.data.clone()),
            };
            cache.raw.insert(raw_key, d.clone());
            d
        }
    };
    let src_buf = if step <= 1.02 {
        data
    } else {
        let bucket = py_round(step * 4.0) / 4.0;
        let key = (path.clone(), xf_loop, (bucket * 4.0) as i64);
        match cache.prepared.get(&key) {
            Some(d) => d.clone(),
            None => {
                let fc = 0.45 * fs / bucket.max(1.0);
                let d = Arc::new(sosfilt_stereo(&data, &butter8_lowpass(fc, fs)));
                cache.prepared.insert(key, d.clone());
                d
            }
        }
    };

    // A3 ampeg: start, velocity and CC on every stage, segment shapes, and `ampeg_dynamic=1` re-reading the
    // CC terms per 32-sample block (otherwise frozen at the note-on)
    let amp_env9 = |t: f64| -> [f64; 9] {
        let mut e = eg9(r.delay.seconds(sample_s), r.hold.seconds(sample_s), r.attack.seconds(sample_s),
                        r.decay.seconds(sample_s), r.sustain, r.ampeg_start,
                        r.ampeg_vel2delay, r.vel2attack, r.ampeg_vel2hold, r.ampeg_vel2decay, r.ampeg_vel2sustain,
                        &r.ampeg_delay_oncc, &r.ampeg_attack_oncc, &r.ampeg_hold_oncc, &r.ampeg_decay_oncc,
                        &r.ampeg_sustain_oncc, &r.ampeg_start_oncc,
                        r.ampeg_attack_shape, r.ampeg_decay_shape, ctx, note, t, vel);
        e[8] = r.ampeg_release_shape;
        e
    };
    let env = amp_env9(a.on);
    let amp_live = r.ampeg_dynamic
        && !(r.ampeg_delay_oncc.is_empty() && r.ampeg_attack_oncc.is_empty() && r.ampeg_hold_oncc.is_empty()
            && r.ampeg_decay_oncc.is_empty() && r.ampeg_sustain_oncc.is_empty() && r.ampeg_start_oncc.is_empty()
            && r.ampeg_release_oncc.is_empty());
    let n_blocks = (n_hold + n_rel + 31) / 32;
    let dyn_env: Vec<[f64; 9]> = if amp_live {
        (0..n_blocks).map(|b| amp_env9(a.on + (b * 32) as f64 / sr)).collect()
    } else {
        Vec::new()
    };
    // A3 pitcheg: one read-rate multiplier per 32-sample block, from the pitch envelope's level at the block
    // (release follows the note's release, from the level at the note-off)
    let pit_live = r.pitcheg_dynamic || !(r.pitcheg_delay_oncc.is_empty() && r.pitcheg_attack_oncc.is_empty()
        && r.pitcheg_hold_oncc.is_empty() && r.pitcheg_decay_oncc.is_empty() && r.pitcheg_sustain_oncc.is_empty()
        && r.pitcheg_start_oncc.is_empty() && r.pitcheg_depth_oncc.is_empty());
    let pit_active = (r.pitcheg_depth + r.pitcheg_vel2depth * (vel / 127.0)).abs() > 1e-12
        || !r.pitcheg_depth_oncc.is_empty();
    let pitcheg: Vec<f64> = if pit_active {
        let pit9 = |t: f64| -> [f64; 9] {
            let mut e = eg9(r.pitcheg_delay.seconds(sample_s), r.pitcheg_hold.seconds(sample_s),
                            r.pitcheg_attack.seconds(sample_s), r.pitcheg_decay.seconds(sample_s),
                            r.pitcheg_sustain, r.pitcheg_start,
                            r.pitcheg_vel2delay, r.pitcheg_vel2attack, r.pitcheg_vel2hold, r.pitcheg_vel2decay,
                            r.pitcheg_vel2sustain,
                            &r.pitcheg_delay_oncc, &r.pitcheg_attack_oncc, &r.pitcheg_hold_oncc,
                            &r.pitcheg_decay_oncc, &r.pitcheg_sustain_oncc, &r.pitcheg_start_oncc,
                            r.pitcheg_attack_shape, r.pitcheg_decay_shape, ctx, note, t, vel);
            e[8] = r.pitcheg_release_shape;
            e
        };
        let rel_s_pit = (r.pitcheg_release.seconds(sample_s) + r.pitcheg_vel2release * (vel / 127.0)
            + cc_sum(&r.pitcheg_release_oncc, ctx, note, a.on)).max(0.0);
        let t_off = n_hold as f64 / sr;
        (0..n_blocks).map(|b| {
            let i0 = b * 32;
            let t_since = i0 as f64 / sr;
            let e = pit9(if pit_live { a.on + t_since } else { a.on });
            let val = if i0 < n_hold {
                env_value(&e, t_since)
            } else {
                let g0 = env_value(&pit9(if pit_live { a.on + t_off } else { a.on }), t_off);
                let u = if rel_s_pit > 0.0 { ((t_since - t_off) / rel_s_pit).clamp(0.0, 1.0) } else { 1.0 };
                g0 * (1.0 - env_bend(u, e[8]))
            };
            let depth = r.pitcheg_depth + r.pitcheg_vel2depth * (vel / 127.0)
                + if pit_live { cc_sum(&r.pitcheg_depth_oncc, ctx, note, a.on + t_since) }
                  else { cc_sum(&r.pitcheg_depth_oncc, ctx, note, a.on) };
            2f64.powf(val * depth / 1200.0)
        }).collect()
    } else {
        Vec::new()
    };
    // A4: every LFO the region carries, per 32-sample block (the pitch cents fold into the same per-block
    // read-rate multipliers as the pitcheg; volume dB + amplitude percent into the note's gain multipliers)
    let mods = eval_mods(r, n_blocks, ctx, note, a.on, sr);
    let mut pitcheg = pitcheg;
    if mods.any && mods.pitch.iter().any(|&c| c != 0.0) {
        if pitcheg.is_empty() {
            pitcheg = vec![1.0; n_blocks];
        }
        for (i, &c) in mods.pitch.iter().enumerate() {
            pitcheg[i] *= 2f64.powf(c / 1200.0);
        }
    }
    // A7 player stage: delayed vibrato (per-block pitch cents), off when depth is 0
    if p.player_vib_depth_cents.abs() > 1e-9 {
        let seed = p.player_vib_seed_base
            .wrapping_add((a.pitch as i64).wrapping_mul(1103515245) as u64)
            .wrapping_add((a.on * 1e6) as u64);
        let cents = crate::player::delayed_vibrato_cents(
            n_blocks, sr, p.player_vib_delay_ms, p.player_vib_depth_cents, p.player_vib_rate_hz, seed);
        if pitcheg.is_empty() {
            pitcheg = vec![1.0; n_blocks];
        }
        for (i, &c) in cents.iter().enumerate() {
            pitcheg[i] *= 2f64.powf(c / 1200.0);
        }
    }
    let mut block_gain: Vec<f64> = if mods.any && (mods.gain_db.iter().any(|&d| d != 0.0) || mods.amplitude_pct.iter().any(|&v| v != 0.0)) {
        mods.gain_db.iter().zip(&mods.amplitude_pct)
            .map(|(&d, &v)| 10f64.powf(d / 20.0) * (1.0 + v / 100.0).max(0.0)).collect()
    } else {
        Vec::new()
    };
    // A7 player stage: bow attack (fade-in) and release dip (level dip at release)
    let n_blocks_bg = n_blocks;
    let mut bg = if block_gain.is_empty() { vec![1.0f64; n_blocks_bg] } else { block_gain.clone() };
    let mut changed = false;
    if p.player_bow_attack_ms > 0.0 {
        let k = ((p.player_bow_attack_ms / 1000.0 * sr) / 32.0).ceil().max(1.0) as usize;
        let k = k.min(n_blocks_bg);
        for b in 0..k {
            let f = (b + 1) as f64 / k as f64;
            bg[b] *= f;
        }
        changed = true;
    }
    if p.player_release_dip_db.abs() > 1e-9 {
        let dip = 10f64.powf(p.player_release_dip_db / 20.0);
        // apply dip to last 2 blocks
        for b in n_blocks_bg.saturating_sub(2)..n_blocks_bg {
            bg[b] *= dip;
        }
        changed = true;
    }
    if changed {
        block_gain = bg;
    }
    let gain = static_gain(r, a.pitch, vel) as f32;
    let base_pan = static_pan(r, a.pitch, vel);
    let w0 = r.width.clamp(-100.0, 100.0);
    let has_cc = !r.gain_cc.is_empty() || !r.amplitude_cc.is_empty() || !r.pan_cc.is_empty() || !r.width_cc.is_empty();
    let lfo_pan = mods.any && mods.pan.iter().any(|&c| c != 0.0);
    let lfo_width = mods.any && mods.width.iter().any(|&c| c != 0.0);
    let amp_pan = AmpPanStage {
        active: has_cc || lfo_pan || lfo_width || (w0 - 100.0).abs() > 1e-9,
        has_cc: has_cc || lfo_pan || lfo_width,
        w0,
        base_pan,
        gain_cc: r.gain_cc.iter().map(|(&n, &v)| (n, v)).collect(),
        amplitude_cc: r.amplitude_cc.iter().map(|(&n, &v)| (n, v)).collect(),
        pan_cc: r.pan_cc.iter().map(|(&n, &v)| (n, v)).collect(),
        width_cc: r.width_cc.iter().map(|(&n, &v)| (n, v)).collect(),
        pan_lfo: if lfo_pan { mods.pan.clone() } else { Vec::new() },
        width_lfo: if lfo_width { mods.width.clone() } else { Vec::new() },
    };
    // A1: the cutoff of each filter stage (1 and its optional second filter in series) is
    //   cutoff * 2^(((key - fil_keycenter)*fil_keytrack + fil_veltrack*vel/127 + fil_random*jitter) / 1200)
    // plus the controller terms (cutoff_onccN cents * CC/127). A stage with a controller term changes over the
    // note: the coefficients are rebuilt every 32 samples from the smoothed cutoff (see `apply_dyn_filter`).
    let vel_f = a.vel as f64;
    let mk_stage = |kind: &str, cutoff: f64, res: f64, kt: f64, kc: f64, vt: f64, rnd: f64, gain: f64,
                    cc: &BTreeMap<u32, f64>, rcc: &BTreeMap<u32, f64>| -> Option<FilterStage> {
        if cutoff <= 0.0 || !is_filter_type(kind) {
            return None;
        }
        let jit = if rnd == 0.0 { 0.0 } else { filter_jitter(a.pitch, rnd) };
        let base_fc = cutoff * 2f64.powf(((a.pitch as f64 - kc) * kt + vt * vel_f / 127.0 + rnd * jit) / 1200.0);
        Some(FilterStage {
            kind: kind.to_string(),
            base_fc,
            res_db: res,
            gain_db: gain,
            cents_cc: cc.iter().map(|(&n, &v)| (n, v)).collect(),
            res_cc: rcc.iter().map(|(&n, &v)| (n, v)).collect(),
        })
    };
    let s1 = mk_stage(&r.fil_type, r.cutoff, r.resonance, r.fil_keytrack, r.fil_keycenter, r.fil_veltrack,
                      r.fil_random, r.fil_gain, &r.cutoff_cc, &r.resonance_cc);
    let s2 = if r.fil2_type.is_empty() {
        None
    } else {
        mk_stage(&r.fil2_type, r.cutoff2, r.resonance2, r.fil2_keytrack, r.fil2_keycenter, r.fil2_veltrack,
                 r.fil2_random, r.fil2_gain, &r.cutoff2_cc, &r.resonance2_cc)
    };
    let has_cc = !r.cutoff_cc.is_empty() || !r.resonance_cc.is_empty() || !r.cutoff2_cc.is_empty() || !r.resonance2_cc.is_empty();
    // A3 fileg: the filter envelope, when the patch carries any of it (the depth alone is enough to move the cutoff)
    let fileg_active = (r.fileg_depth + r.fileg_vel2depth * (vel / 127.0)).abs() > 1e-12
        || !r.fileg_depth_oncc.is_empty() || r.fileg_start != 0.0 || r.fileg_sustain != 0.0
        || r.fileg_attack.seconds(sample_s) > 0.0 || r.fileg_decay.seconds(sample_s) > 0.0
        || r.fileg_hold.seconds(sample_s) > 0.0 || r.fileg_delay.seconds(sample_s) > 0.0
        || !r.fileg_attack_oncc.is_empty() || !r.fileg_decay_oncc.is_empty() || !r.fileg_delay_oncc.is_empty();
    // A4: the LFOs that move the filter cutoff/resonance also drive the dynamic path; the EQ bands (static or
    // `lfoN_eq...`-driven) do too, even with no filter stage at all (SSO's vibrato band is exactly that).
    let cut_active = mods.any && (mods.cut.iter().any(|&c| c != 0.0) || mods.cut2.iter().any(|&c| c != 0.0)
        || mods.res.iter().any(|&c| c != 0.0) || mods.res2.iter().any(|&c| c != 0.0));
    let mut eq_bands: Vec<EqDynBand> = Vec::new();
    for (i, b) in r.eq.iter().enumerate() {
        let has = b.gain != 0.0 || b.vel2gain != 0.0 || b.vel2freq != 0.0
            || !b.freq_cc.is_empty() || !b.gain_cc.is_empty() || !b.bw_cc.is_empty()
            || mods.eq.iter().any(|a| a[i * 3] != 0.0 || a[i * 3 + 1] != 0.0 || a[i * 3 + 2] != 0.0);
        if !has {
            continue;
        }
        eq_bands.push(EqDynBand {
            kind: b.typ.clone(),
            base_freq: (b.freq + b.vel2freq * (vel / 127.0)).max(0.0),
            base_bw: b.bw,
            base_gain: b.gain + b.vel2gain * (vel / 127.0),
            freq_cc: b.freq_cc.iter().map(|(&n, &x)| (n, x)).collect(),
            gain_cc: b.gain_cc.iter().map(|(&n, &x)| (n, x)).collect(),
            bw_cc: b.bw_cc.iter().map(|(&n, &x)| (n, x)).collect(),
            lfo: mods.eq.iter().map(|a| [a[i * 3], a[i * 3 + 1], a[i * 3 + 2]]).collect(),
        });
    }
    let dynamic = (has_cc || fileg_active || cut_active) && (s1.is_some() || s2.is_some());
    let dyn_eq = !eq_bands.is_empty() || dynamic;
    let mut bqs = Vec::new();
    let mut stages: Vec<FilterStage> = Vec::new();
    for s in [s1, s2].into_iter().flatten() {
        if dynamic {
            stages.push(s);
        } else {
            let q = 0.7071 * 10f64.powf(s.res_db / 20.0);
            bqs.extend(filter_sections(&s.kind, s.base_fc, q, s.gain_db, sr));
        }
    }
    let mut post = Vec::new();
    if let Some(ratio) = p.sub_hp {
        let fc = ratio * 440.0 * 2f64.powf((a.pitch as f64 - 69.0) / 12.0);
        if ratio > 0.0 && fc >= 20.0 {
            for q in BUTTER4_Q {
                if let Some(b) = biquad("hpf_2p", fc, q, sr) {
                    if dynamic {
                        post.push(b);
                    } else {
                        bqs.push(b);
                    }
                }
            }
            *stats.entry("sub_hp".into()).or_default() += 1;
        }
    }
    // B9: formant-keeping pitch correction on transposed samples
    if p.formant_fix {
        let transpose_st = (a.pitch - r.pitch_keycenter).abs();
        if transpose_st >= 2 {
            // estimate formant peak from the original sample via a simple DFT
            let mut mono: Vec<f64> = Vec::new();
            let frames = (smp.frames as usize).min(4096);
            for i in 0..frames {
                let l = smp.data[i * 2] as f64;
                let rr = smp.data[i * 2 + 1] as f64;
                mono.push((l + rr) * 0.5);
            }
            // DFT magnitude, find peak in 200..4000 Hz
            let mut best_fc = 1000.0f64;
            let mut best_mag = 0.0f64;
            let n = mono.len();
            if n >= 64 {
                // coarse bins
                let mut f = 200.0;
                while f <= 4000.0 {
                    // compute magnitude at f
                    let mut re = 0.0f64;
                    let mut im = 0.0f64;
                    for (i, &x) in mono.iter().enumerate() {
                        let ang = -2.0 * std::f64::consts::PI * f * (i as f64) / (smp.fs);
                        re += x * ang.cos();
                        im += x * ang.sin();
                    }
                    let mag = (re * re + im * im).sqrt();
                    if mag > best_mag {
                        best_mag = mag;
                        best_fc = f;
                    }
                    f += 25.0;
                }
            }
            if let Some(bq) = crate::dsp::biquad_gain("pkf_2p", best_fc, 4.0, 6.0, sr) {
                bqs.push(bq);
            }
        }
    }
    // B10: release ring (modal) gated by partial matching against open strings
    if p.release_ring {
        let f0 = 440.0 * 2f64.powf((a.pitch as f64 - 69.0) / 12.0);
        let open_strings: [f64; 16] = [
            65.41, 98.0, 146.83, 220.0,   // cello
            196.0, 293.66, 440.0, 659.25,  // violin
            82.41, 110.0, 246.94, 329.63, // guitar
            41.2, 55.0, 73.42, 98.0,       // bass (dup ok)
        ];
        let mut matches = false;
        'outer: for &os in &open_strings {
            for k in 1..=8i32 {
                for l in 1..=8i32 {
                    let partial_note = f0 * (k as f64);
                    let partial_open = os * (l as f64);
                    let cents = 1200.0 * (partial_note / partial_open).log2();
                    if cents.abs() < 15.0 {
                        matches = true;
                        break 'outer;
                    }
                }
            }
        }
        if matches {
            if let Some(bq) = crate::dsp::biquad_gain("pkf_2p", f0, 8.0, 3.0, sr) {
                bqs.push(bq);
            }
        }
    }
    let fileg = if dynamic && fileg_active {
        let mut base = eg9(r.fileg_delay.seconds(sample_s), r.fileg_hold.seconds(sample_s),
                           r.fileg_attack.seconds(sample_s), r.fileg_decay.seconds(sample_s),
                           r.fileg_sustain, r.fileg_start,
                           r.fileg_vel2delay, r.fileg_vel2attack, r.fileg_vel2hold, r.fileg_vel2decay,
                           r.fileg_vel2sustain,
                           &BTreeMap::new(), &BTreeMap::new(), &BTreeMap::new(), &BTreeMap::new(), &BTreeMap::new(),
                           &BTreeMap::new(),
                           r.fileg_attack_shape, r.fileg_decay_shape, ctx, note, a.on, vel);
        base[8] = r.fileg_release_shape;
        let v = |m: &BTreeMap<u32, f64>| m.iter().map(|(&n, &x)| (n, x)).collect::<Vec<_>>();
        Some(Box::new(FilegEnv {
            base,
            delay_cc: v(&r.fileg_delay_oncc), attack_cc: v(&r.fileg_attack_oncc), hold_cc: v(&r.fileg_hold_oncc),
            decay_cc: v(&r.fileg_decay_oncc), sustain_cc: v(&r.fileg_sustain_oncc),
            start_cc: v(&r.fileg_start_oncc), depth_cc: v(&r.fileg_depth_oncc),
            live: r.fileg_dynamic, depth: r.fileg_depth + r.fileg_vel2depth * (vel / 127.0),
            rel_s: (r.fileg_release.seconds(sample_s) + r.fileg_vel2release * (vel / 127.0)
                + cc_sum(&r.fileg_release_oncc, ctx, note, a.on)).max(0.0),
            n_hold, n_rel,
        }))
    } else {
        None
    };
    let dyn_filter = if dyn_eq {
        Some(Box::new(DynFilter {
            stages,
            post,
            fileg,
            eq: if eq_bands.is_empty() { None } else { Some(eq_bands) },
            cut_lfo: if mods.any && mods.cut.iter().any(|&c| c != 0.0) { mods.cut.clone() } else { Vec::new() },
            cut2_lfo: if mods.any && mods.cut2.iter().any(|&c| c != 0.0) { mods.cut2.clone() } else { Vec::new() },
            res_lfo: if mods.any && mods.res.iter().any(|&c| c != 0.0) { mods.res.clone() } else { Vec::new() },
            res2_lfo: if mods.any && mods.res2.iter().any(|&c| c != 0.0) { mods.res2.clone() } else { Vec::new() },
        }))
    } else {
        None
    };
    let plan = VoicePlan {
        start,
        stop,
        step,
        n_hold,
        n_rel,
        looping,
        ls: ls as usize,
        le: le as usize,
        reverse: r.reverse,
        n_glide,
        glide_cents: a.glide_cents,
        env,
        dyn_env,
        pitcheg,
        block_gain,
        sr,
        end_fade: (p.sample_end_fade_s * sr) as usize,
        gain,
        biquads: bqs,
        dyn_filter,
        pan: pan_gains(base_pan),
    };
    let lv0 = if a.level { Some(if note_lv0.is_finite() { note_lv0.clamp(1e-3, 8.0) } else { 1.0 }) } else { None };
    Ok(Layer { src: src_buf, plan, on: a.on, lv0, xf: xf_of(r, a.vel), post_gain: 1.0, amp_pan })
}

/// The voices `plan_track` keeps sounding.
struct Active {
    job: usize,
    at: f64,
    len: usize,
    end: f64,
    p: Option<i32>,
    attack: bool,
    /// A5: the polyphony group whose new voices choke this voice (`off_by`, `off_group` alias)
    off_by: Option<i64>,
    /// A5: how this voice fades when choked (seconds, from `off_mode`/`off_time`/its release) and the fade shape
    off_fade: f64,
    off_shape: f64,
    vel: i32,
    group: Option<i64>,
    /// A5: already stolen by `polyphony`/`note_polyphony` (never stolen twice)
    stolen: bool,
}

fn choke(jobs: &mut [Job], v: &mut Active, at: f64, fade_s: f64, sr: f64, shape: f64) -> bool {
    let cut = ((at - v.at) * sr).max(0.0) as usize;
    if cut >= v.len {
        return false;
    }
    let k = (v.len - cut).min(((fade_s * sr) as usize).max(2));
    jobs[v.job].edits.push((cut, k, shape));
    v.len = cut + k;
    v.end = v.end.min(at + fade_s);
    true
}

/// A5: every sounding voice whose region has `off_by` equal to `group` (the group of the new voice) ends from
/// `on`: `off_mode` fast = 6 ms, time = `off_time`, normal = the region's own release, shaped by `off_shape`.
/// The voice stays in `active` for its fade (a 1 s `off_mode=time` legato hand-over still overlaps the new note).
fn choke_by(jobs: &mut [Job], active: &mut [Active], group: i64, on: f64, sr: f64, stats: &mut BTreeMap<String, u64>) {
    for v in active.iter_mut() {
        if v.off_by == Some(group) && v.end > on {
            if choke(jobs, v, on, v.off_fade, sr, v.off_shape) {
                *stats.entry("choked".into()).or_default() += 1;
            }
        }
    }
}

/// A5: the fade a voice takes when another voice chokes it (`off_fade_of`).
fn off_fade_of(r: &Region, vel: i32, ctx: &Ctx, note: usize, on: f64, min_rel: f64, sample_s: f64) -> f64 {
    match r.off_mode.as_str() {
        "normal" => {
            let rel = r.release.seconds(sample_s) + r.vel2release * (vel as f64 / 127.0)
                + cc_sum(&r.ampeg_release_oncc, ctx, note, on);
            rel.max(0.0).max(min_rel)
        }
        "time" => r.off_time.max(0.0),
        _ => 0.006,
    }
}

/// A5: the sample's length in seconds under a region (for a `%` release time in `off_mode=normal`).
fn sample_s_of(r: &Region, offset_add: i64, cache: &mut Cache, src: &mut dyn SampleSource) -> Result<f64, String> {
    let path = r.sample.as_deref().ok_or("region without a sample")?;
    let smp = cache.sample(path, src)?;
    let n_src = smp.frames as i64;
    let start = (r.offset + offset_add).clamp(0, n_src - 1);
    let stop = r.end.unwrap_or(n_src).clamp(start + 1, n_src);
    Ok((stop - start) as f64 / smp.fs)
}

const NO_SLUR: [&str; 8] = ["staccato", "marcato", "pizz", "tremolo", "spiccato", "col_legno", "col legno", "harmonics"];

/// A5: is the pedal down for a region at this note-on? A controller value in the track's `controls` or `cc_curves`
/// for the region's `sustain_cc` decides against `sustain_lo`; without one the track's `play.pedal` holds it down.
fn pedal_down(r: &Region, ctx: &Ctx, note: usize, on: f64) -> bool {
    let n = r.sustain_cc.clamp(0, 127) as u32;
    if ctx.p.cc_curves.contains_key(&n) || ctx.p.controls.contains_key(&n) {
        return ctx.cc_at(n, on, note) >= r.sustain_lo;
    }
    true
}

/// A5: the bookkeeping entry of one sounding voice.
#[allow(clippy::too_many_arguments)]
fn active_of(job: usize, at: f64, len: usize, end: f64, p: Option<i32>, attack: bool, r: &Region, vel: i32,
             off_fade: f64) -> Active {
    Active {
        job, at, len, end, p, attack, off_by: r.off_by, off_fade, off_shape: r.off_shape,
        vel, group: r.group, stolen: false,
    }
}

/// Pass 1: every voice of the track and every cut to it. See the module text.
pub fn plan_track(
    patch: &Patch,
    events: &[Event],
    p: &Params,
    dynv: &DynCurve,
    src: &mut dyn SampleSource,
    cache: &mut Cache,
) -> Result<TrackPlan, String> {
    if patch.playable() == 0 {
        return Err(format!(
            "{} has no playable region: every region lacks a sample=, or names a file this engine could not resolve",
            patch.name()
        ));
    }
    let sr = p.sr;
    let mut stats: BTreeMap<String, u64> = BTreeMap::new();
    if events.is_empty() {
        return Ok(TrackPlan { jobs: vec![], n: 0, stats });
    }
    let t_end = events.iter().map(|e| e.off).fold(f64::NEG_INFINITY, f64::max) + p.tail_s;
    let n = ((t_end.max(0.0) * sr).ceil() as usize + 1).max(1);
    let cc_driven = p.ccn.map(|c| patch.cc_used.contains(&c)).unwrap_or(false);
    let ctx = Ctx { events, p, dynv, cc_driven };
    let uses_rand = patch.regions.iter().any(|r| r.lorand > 0.0 || r.hirand < 1.0);
    // A5: one extra draw per note for `delay_random` and one for `offset_random` (sfz_py draws in this order)
    let uses_delay_rand = patch.regions.iter().any(|r| r.sample.is_some() && r.delay_random > 0.0);
    let uses_offset_rand = patch.regions.iter().any(|r| r.sample.is_some() && r.offset_random > 0);
    // A5: the legacy `off_group` alias plays as `off_by` and is reported once in the render stats
    let alias_n = patch.regions.iter().filter(|r| r.off_group_alias).count();
    if alias_n > 0 {
        stats.insert("off_group_alias".into(), alias_n as u64);
    }
    // A5: this engine plays channel 1, program 0 and a nominal 120 bpm; a region whose MIDI range excludes them
    // never plays and is reported once here
    for (key, n) in [
        ("voice_range_channel", patch.regions.iter().filter(|r| r.sample.is_some() && (r.lochan > 1 || r.hichan < 1)).count()),
        ("voice_range_program", patch.regions.iter().filter(|r| r.sample.is_some() && (r.loprog > 0 || r.hiprog < 0)).count()),
        ("voice_range_bpm", patch.regions.iter().filter(|r| r.sample.is_some() && !(r.lobpm <= 120.0 && 120.0 <= r.hibpm)).count()),
    ] {
        if n > 0 {
            stats.insert(key.into(), n as u64);
        }
    }

    let mut order: Vec<usize> = (0..events.len()).collect();
    order.sort_by(|&a, &b| events[a].t.partial_cmp(&events[b].t).unwrap_or(std::cmp::Ordering::Equal));
    let mut offs: Vec<f64> = events.iter().map(|e| e.off).collect();
    let mut last_sw = patch.sw_default;
    let mut counters: HashMap<i64, i64> = HashMap::new();
    let sw = {
        // A5: `sw_lolast`/`sw_hilast` widen the keyswitch range of the patch (default `sw_lokey`/`sw_hikey`)
        let mut los: Vec<i32> = Vec::new();
        let mut his: Vec<i32> = Vec::new();
        for r in patch.regions.iter().filter(|r| r.sw_last.is_some()) {
            if let Some(v) = r.sw_lolast.or(r.sw_lokey) {
                los.push(v);
            }
            if let Some(v) = r.sw_hilast.or(r.sw_hikey) {
                his.push(v);
            }
        }
        if his.is_empty() {
            None
        } else {
            Some((los.iter().copied().min().unwrap_or(0), *his.iter().max().unwrap()))
        }
    };
    // A5: a patch with its own first/legato trigger regions decides its joins; the engine slur join stays out.
    // When such a patch is named *Legato* its notes overlap by `legato_overlap_s` (the rule `sfz_render.midi_for`
    // applies), so the patch's legato region follows each note; a repeated same key is trimmed to just before it.
    let own_legato = patch.regions.iter().any(|r| r.sample.is_some() && (r.trigger == "first" || r.trigger == "legato"));
    let slur_ok = !own_legato && !NO_SLUR.iter().any(|w| p.patch_name.contains(w));
    let patch_legato = own_legato && p.patch_name.contains("legato") && p.legato_overlap_s > 0.0;

    // A5: the pedal-up time of each event (next phrase gap or track end), chosen per region by `sustain_sw`/
    // `sustain_cc`/`sustain_lo`; `offs` keeps the written note-offs (plus the slur join)
    let mut pedal_up: Vec<f64> = events.iter().map(|e| e.off).collect();
    if p.pedal {
        let starts: Vec<f64> = order.iter().map(|&k| events[k].t).collect();
        for (idx, &k) in order.iter().enumerate() {
            let lim = events[k].t + p.pedal_gap_s;
            let j = starts.partition_point(|&m| m <= lim).max(idx + 1);
            if j < starts.len() {
                pedal_up[k] = pedal_up[k].max(starts[j] - 0.02);
            }
        }
    }
    let mut slurred_in = vec![false; events.len()];
    if slur_ok {
        for w in order.windows(2) {
            let (a, b) = (w[0], w[1]);
            if events[a].legato && events[b].legato && events[b].t > events[a].t + 0.01 && events[b].t - offs[a] < 0.15 {
                slurred_in[b] = true;
                offs[a] = events[b].t + p.slur_overlap_s;
            }
        }
    }
    if patch_legato {
        let starts: Vec<f64> = order.iter().map(|&k| events[k].t).collect();
        for &k in &order {
            let t = events[k].t;
            let idx = starts.partition_point(|&m| m <= t + 0.01);
            if idx < starts.len() && starts[idx] - offs[k] < 0.15 {
                offs[k] = starts[idx] + p.legato_overlap_s;
            }
        }
        for &k in &order {
            let t = events[k].t;
            let pi = events[k].p;
            let nxt = order.iter().map(|&j| (events[j].p, events[j].t))
                .filter(|&(pj, tj)| pj == pi && tj > t + 0.01).map(|(_, tj)| tj)
                .fold(f64::INFINITY, f64::min);
            if nxt.is_finite() && offs[k] > nxt - 0.01 {
                offs[k] = nxt - 0.01;
            }
        }
    }

    let mut jobs: Vec<Job> = Vec::new();
    let mut active: Vec<Active> = Vec::new();
    let mut rand_i = 0usize;
    let arch = p.arch.is_some();
    let patch_has_vel_xf = patch.regions.iter().any(|r| r.vel_xf());
    let vel_xfade_band = if patch_has_vel_xf { 0 } else { p.vel_xfade.round().max(0.0) as i32 };
    let mut pressed: Vec<(i32, f64)> = Vec::new();       // A5: notes still held (written offs, pedal ignored)
    let mut last_key: Option<i32> = None;                 // A5: the previous note-on's pitch (`sw_previous`)
    let mut prev_vel: Option<i32> = None;                 // A5: the previous note-on's velocity (`sw_vel=previous`)
    let mut played: HashMap<usize, i64> = HashMap::new(); // A5: `count` per region
    for &i in &order {
        let e = &events[i];
        let (pi, on) = (e.p, e.t);
        let slurred = slurred_in[i];
        let raw_v = e.v * if slurred { p.slur_vel_scale } else { 1.0 };
        let mut vel = (py_round(raw_v) as i64).clamp(1, 127) as i32;
        vel = remap_velocity(vel, &p.vel_curve);
        let bend = e.c.clamp(-p.bend_range_cents, p.bend_range_cents);
        let bend_units = if p.bend_range_cents > 0.0 { bend / p.bend_range_cents * 8192.0 } else { 0.0 };
        active.retain(|v| v.end > on); // flush: a voice that ended is final
        // A5: what is held at this note-on (written offs, pedal ignored), then this note becomes held
        pressed.retain(|&(_, o)| o > on + 1e-9);
        let any_held = !pressed.is_empty();
        let prev_key = last_key;
        let pvel = prev_vel;
        last_key = Some(pi);
        prev_vel = Some(vel);
        pressed.push((pi, e.off));
        let key_held = |k: i32| pressed.iter().any(|&(pp, o)| pp == k && o > on + 1e-9);
        if let Some((lo, hi)) = sw {
            if lo <= pi && pi <= hi {
                last_sw = Some(pi);
                continue; // a keyswitch note selects; it does not sound
            }
        }
        if let Some(k) = e.art_ks {
            last_sw = Some(k);
        }
        let rand = if uses_rand {
            let r = *p.rand_stream.get(rand_i).ok_or("the round-robin random stream is shorter than the notes")?;
            rand_i += 1;
            Some(r)
        } else {
            None
        };
        let delay_u = if uses_delay_rand {
            let r = *p.rand_stream.get(rand_i).ok_or("the round-robin random stream is shorter than the notes")?;
            rand_i += 1;
            Some(r)
        } else {
            None
        };
        let offset_u = if uses_offset_rand {
            let r = *p.rand_stream.get(rand_i).ok_or("the round-robin random stream is shorter than the notes")?;
            rand_i += 1;
            Some(r)
        } else {
            None
        };
        let mut cands: Vec<usize> = Vec::new();
        for (ri, r) in patch.regions.iter().enumerate() {
            if r.sample.is_none() {
                continue;
            }
            // A5 triggers: attack always; first only with no other note held; legato only with another note held;
            // release/release_key play from the note-off below; a CC-triggered region plays from its CC crossing
            let trig_ok = match r.trigger.as_str() {
                "attack" => true,
                "first" => !any_held,
                "legato" => any_held,
                _ => false,
            };
            if !trig_ok || !r.on_locc.is_empty() || !r.on_hicc.is_empty() {
                continue;
            }
            if r.count > 0 && played.get(&ri).copied().unwrap_or(0) >= r.count {
                continue;
            }
            if r.lochan > 1 || r.hichan < 1 || r.loprog > 0 || r.hiprog < 0
                || !(r.lobpm <= 120.0 && 120.0 <= r.hibpm)
            {
                continue; // A5: channel 1, program 0, nominal 120 bpm (reported at the top of the plan)
            }
            if bend_units < r.lobend || bend_units > r.hibend
                || r.lohdcc.iter().any(|(&n, &lo)| ctx.cc_at(n, on, i) / 127.0 < lo)
                || r.hihdcc.iter().any(|(&n, &hi)| ctx.cc_at(n, on, i) / 127.0 > hi)
            {
                continue;
            }
            // A5 `sw_vel=previous`: the voice's velocity is the previous note's
            let vv = if r.sw_vel == "previous" { pvel.unwrap_or(vel) } else { vel };
            if !(r.lokey <= pi && pi <= r.hikey && r.lovel <= vv && vv <= r.hivel) {
                continue;
            }
            if r.sw_last.is_some() && last_sw != r.sw_last {
                continue;
            }
            if r.sw_previous.is_some() && prev_key != r.sw_previous {
                continue;
            }
            if let Some(k) = r.sw_down {
                if !key_held(k) {
                    continue;
                }
            }
            if let Some(k) = r.sw_up {
                if key_held(k) {
                    continue;
                }
            }
            if let Some(x) = rand {
                if !((r.lorand <= x && x < r.hirand) || (x >= 1.0 && r.hirand >= 1.0)) {
                    continue;
                }
            }
            if r.locc.iter().any(|(&n, &lo)| ctx.cc_on(n, i) < lo) || r.hicc.iter().any(|(&n, &hi)| ctx.cc_on(n, i) > hi) {
                continue;
            }
            cands.push(ri);
        }
        if uses_rand && !cands.is_empty() {
            *stats.entry("rand_selected".into()).or_default() += 1;
        }
        let mut groups: Vec<(Option<i64>, Vec<usize>)> = Vec::new();
        for &ri in &cands {
            let sl = patch.regions[ri].seq_length;
            match groups.iter_mut().find(|g| g.0 == sl) {
                Some(g) => g.1.push(ri),
                None => groups.push((sl, vec![ri])),
            }
        }
        let mut chosen: Vec<usize> = Vec::new();
        for (sl, rs) in groups {
            match sl {
                Some(len) => {
                    let c = *counters.get(&len).unwrap_or(&0);
                    let want = c.rem_euclid(len) + 1;
                    let hit: Vec<usize> = rs.iter().copied().filter(|&ri| patch.regions[ri].seq_position == Some(want)).collect();
                    counters.insert(len, c + 1);
                    if hit.is_empty() {
                        chosen.push(rs[0]);
                    } else {
                        chosen.extend(hit);
                    }
                }
                None => chosen.extend(rs),
            }
        }
        // B5: smooth velocity-layer seams. When vel_xfade > 0 and the patch did not already crossfade on
        // velocity, pull in the neighbour across any seam whose boundary is within `vel_xfade` steps of v.
        if vel_xfade_band > 0 {
            let mut to_add: Vec<usize> = Vec::new();
            for ia in 0..patch.regions.len() {
                for ja in 0..patch.regions.len() {
                    if ia == ja { continue; }
                    let a = &patch.regions[ia];
                    let b = &patch.regions[ja];
                    if a.sample.is_none() || b.sample.is_none() { continue; }
                    if a.lokey > pi || a.hikey < pi { continue; }
                    // seam: a.hivel + 1 == b.lovel
                    if a.hivel as i32 + 1 != b.lovel as i32 { continue; }
                    if b.lokey > pi || b.hikey < pi { continue; }
                    let seam_h = a.hivel as i32;
                    let low = seam_h - vel_xfade_band + 1;
                    let high = seam_h + vel_xfade_band;
                    if vel < low || vel > high { continue; }
                    if !chosen.contains(&ia) { to_add.push(ia); }
                    if !chosen.contains(&ja) { to_add.push(ja); }
                }
            }
            for ri in to_add {
                if !chosen.contains(&ri) { chosen.push(ri); }
            }
        }
        if !chosen.is_empty() && p.same_key_release {
            for v in active.iter_mut() {
                if v.p == Some(pi) && v.attack && v.at < on && choke(&mut jobs, v, on, p.same_key_release_s, sr, 0.0) {
                    *stats.entry("same_key_released".into()).or_default() += 1;
                }
            }
        }
        for &ri in &chosen {
            *played.entry(ri).or_default() += 1;
        }
        // A5: the voice arguments of one region for this note: its own velocity (`sw_vel=previous`), its start
        // delay (`delay`, `delay_random`, `delay_onccN`), its sample offset (`offset_random`, `offset_onccN`) and
        // its note-off (the written off, the pedal hold, or the slur join)
        let region_args = |ri: usize| -> VoiceArgs {
            let r = &patch.regions[ri];
            let d = (r.region_delay + r.delay_random * delay_u.unwrap_or(0.0)
                + cc_sum(&r.delay_cc, &ctx, i, on)).max(0.0);
            let off_add = py_round(r.offset_random as f64 * offset_u.unwrap_or(0.0)
                + cc_sum(&r.offset_cc, &ctx, i, on)) as i64;
            let vv = if r.sw_vel == "previous" { pvel.unwrap_or(vel) } else { vel };
            let ped = p.pedal && r.sustain_sw && pedal_down(r, &ctx, i, on);
            let off_r = if slurred { offs[i] } else if ped { pedal_up[i] } else { e.off };
            VoiceArgs {
                pitch: pi,
                vel: vv,
                on: on + d,
                off: off_r.max(on + d + 0.02),
                level: !cc_driven,
                glide_cents: if slurred { p.slur_glide_cents } else { 0.0 },
                glide_s: if slurred { p.slur_glide_s } else { 0.0 },
                bend: {
                    let up = if r.bend_up != 0.0 { r.bend_up } else { p.bend_range_cents };
                    let down = if r.bend_down != 0.0 { r.bend_down } else { p.bend_range_cents };
                    if r.bend_up != 0.0 || r.bend_down != 0.0 {
                        e.c.clamp(-down, up)
                    } else {
                        bend
                    }
                },
                offset_add: off_add,
            }
        };
        let any_xf = |rs: &[usize]| rs.iter().any(|&ri| patch.regions[ri].vel_xf() || patch.regions[ri].cc_xf());
        let phase_align_on = p.phase_align && chosen.len() > 1 && (cc_driven || any_xf(&chosen)
            || (vel_xfade_band > 0 && !patch_has_vel_xf));
        let lv0 = e.dyn_on;
        let mut started: Vec<(usize, i32)> = Vec::new();
        if phase_align_on {
            let mut rendered: Vec<(usize, Layer, VoiceArgs)> = Vec::new();
            for &ri in &chosen {
                let r = &patch.regions[ri];
                let a_r = region_args(ri);
                let l = make_layer(r, &a_r, lv0, p, &ctx, i, cache, src, &mut stats)?;
                if xf_audible(&ctx, &l, i) {
                    rendered.push((ri, l, a_r));
                }
            }
            if rendered.len() > 1 {
                let len = rendered.iter().map(|(_, l, _)| l.len()).max().unwrap();
                let (ri0, a0) = (rendered[0].0, rendered[0].2);
                let r0 = &patch.regions[ri0];
                let f0 = 440.0 * 2f64.powf((pi as f64 + bend / 100.0 - 69.0) / 12.0);
                if let Some(g) = r0.group {
                    choke_by(&mut jobs, &mut active, g, a0.on, sr, &mut stats);
                }
                let ssecs = if r0.off_mode == "normal" { sample_s_of(r0, a0.offset_add, cache, src)? } else { 0.0 };
                let ofade = off_fade_of(r0, a0.vel, &ctx, i, a0.on, p.min_release_s, ssecs);
                // B5: seam crossfade weights per rendered layer
                let mut vxw: Vec<f64> = Vec::with_capacity(rendered.len());
                for (ri, _, _) in &rendered {
                    let r = &patch.regions[*ri];
                    let mut w = 1.0;
                    if vel_xfade_band > 0 && !patch_has_vel_xf {
                        for j in 0..patch.regions.len() {
                            if j == *ri { continue; }
                            let r2 = &patch.regions[j];
                            if r2.sample.is_none() { continue; }
                            // r as lower side
                            if r.hivel as i32 + 1 == r2.lovel as i32 {
                                let seam_h = r.hivel as i32;
                                let low = seam_h - vel_xfade_band + 1;
                                let high = seam_h + vel_xfade_band;
                                if vel >= low && vel <= high {
                                    let t = (vel - low) as f64 / ((high - low) as f64).max(1.0);
                                    w = (t * std::f64::consts::FRAC_PI_2).cos();
                                    break;
                                }
                            }
                            // r as upper side
                            if r2.hivel as i32 + 1 == r.lovel as i32 {
                                let seam_h = r2.hivel as i32;
                                let low = seam_h - vel_xfade_band + 1;
                                let high = seam_h + vel_xfade_band;
                                if vel >= low && vel <= high {
                                    let t = (vel - low) as f64 / ((high - low) as f64).max(1.0);
                                    w = (t * std::f64::consts::FRAC_PI_2).sin();
                                    break;
                                }
                            }
                        }
                    }
                    vxw.push(w);
                }
                let rendered_layers: Vec<Layer> = rendered.into_iter().map(|x| x.1).collect();
                jobs.push(Job { kind: JobKind::Blend(rendered_layers, f0), at: a0.on, note: i, vel: a0.vel, arch, edits: vec![], vel_xfade_w: vxw });
                active.push(active_of(jobs.len() - 1, a0.on, len, a0.off + p.tail_s, Some(pi), r0.trigger == "attack", r0, a0.vel, ofade));
                started.push((ri0, a0.vel));
            } else if let Some((ri, l, a_r)) = rendered.pop() {
                let r = &patch.regions[ri];
                let len = l.len();
                let ssecs = if r.off_mode == "normal" { sample_s_of(r, a_r.offset_add, cache, src)? } else { 0.0 };
                let ofade = off_fade_of(r, a_r.vel, &ctx, i, a_r.on, p.min_release_s, ssecs);
                jobs.push(Job { kind: JobKind::Single(l), at: a_r.on, note: i, vel: a_r.vel, arch, edits: vec![], vel_xfade_w: vec![] });
                active.push(active_of(jobs.len() - 1, a_r.on, len, a_r.off + p.tail_s, Some(pi), r.trigger == "attack", r, a_r.vel, ofade));
                started.push((ri, a_r.vel));
            }
            chosen.clear();
        }
        for &ri in &chosen {
            let r = &patch.regions[ri];
            let a_r = region_args(ri);
            let mut l = make_layer(r, &a_r, lv0, p, &ctx, i, cache, src, &mut stats)?;
            if !(cc_driven || r.vel_xf() || r.cc_xf()) {
                l.xf = None;
            }
            if !xf_audible(&ctx, &l, i) {
                continue;
            }
            if let Some(g) = r.group {
                choke_by(&mut jobs, &mut active, g, a_r.on, sr, &mut stats);
            }
            let ssecs = if r.off_mode == "normal" { sample_s_of(r, a_r.offset_add, cache, src)? } else { 0.0 };
            let ofade = off_fade_of(r, a_r.vel, &ctx, i, a_r.on, p.min_release_s, ssecs);
            let len = l.len();
            jobs.push(Job { kind: JobKind::Single(l), at: a_r.on, note: i, vel: a_r.vel, arch, edits: vec![], vel_xfade_w: vec![] });
            active.push(active_of(jobs.len() - 1, a_r.on, len, a_r.off + p.tail_s, Some(pi), r.trigger == "attack", r, a_r.vel, ofade));
            started.push((ri, a_r.vel));
        }
        // A5 `polyphony` (voices of a polyphony group, `group` None = 0) and `note_polyphony` (same key in the
        // group, `note_selfmask` on: only voices of velocity <= the new one are stolen): oldest stolen, 6 ms fade
        for &(ri, vnew) in &started {
            let r = &patch.regions[ri];
            let grp = r.group.unwrap_or(0);
            if r.region_polyphony > 0 {
                let limit = r.region_polyphony.max(1) as usize;
                loop {
                    let mut same: Vec<usize> = (0..active.len())
                        .filter(|&k| active[k].group.unwrap_or(0) == grp
                            && active[k].at + active[k].len as f64 / sr > on && !active[k].stolen)
                        .collect();
                    if same.len() <= limit {
                        break;
                    }
                    // a voice started by this note is never stolen (the oldest older voice goes)
                    same.retain(|&k| active[k].at < on - 1e-9);
                    if same.is_empty() {
                        break;
                    }
                    same.sort_by(|&a, &b| active[a].at.partial_cmp(&active[b].at).unwrap_or(std::cmp::Ordering::Equal));
                    let k = same[0];
                    active[k].stolen = true;
                    if !choke(&mut jobs, &mut active[k], on, 0.006, sr, 0.0) {
                        active[k].len = 0;
                        break;
                    }
                    *stats.entry("voices_stolen".into()).or_default() += 1;
                }
            }
            if r.note_polyphony > 0 {
                let limit = r.note_polyphony.max(1) as usize;
                loop {
                    let mut same: Vec<usize> = (0..active.len())
                        .filter(|&k| active[k].group.unwrap_or(0) == grp && active[k].p == Some(pi)
                            && active[k].at + active[k].len as f64 / sr > on && !active[k].stolen)
                        .collect();
                    if same.len() <= limit {
                        break;
                    }
                    same.retain(|&k| active[k].at < on - 1e-9 && (!r.note_selfmask || active[k].vel <= vnew));
                    if same.is_empty() {
                        break;
                    }
                    same.sort_by(|&a, &b| active[a].at.partial_cmp(&active[b].at).unwrap_or(std::cmp::Ordering::Equal));
                    let k = same[0];
                    active[k].stolen = true;
                    if !choke(&mut jobs, &mut active[k], on, 0.006, sr, 0.0) {
                        active[k].len = 0;
                        break;
                    }
                    *stats.entry("voices_stolen".into()).or_default() += 1;
                }
            }
        }
        // polyphony: past the track limit the oldest sounding voice is stolen with a short fade
        let mut sounding: Vec<usize> = (0..active.len())
            .filter(|&k| active[k].at + active[k].len as f64 / sr > on && active[k].at <= on + 1e-9)
            .collect();
        if sounding.len() > p.polyphony.max(1) {
            sounding.sort_by(|&a, &b| active[a].at.partial_cmp(&active[b].at).unwrap_or(std::cmp::Ordering::Equal));
            let extra = sounding.len() - p.polyphony.max(1);
            for &k in &sounding[..extra] {
                if choke(&mut jobs, &mut active[k], on, 0.01, sr, 0.0) {
                    *stats.entry("voices_stolen".into()).or_default() += 1;
                }
            }
        }
        // release-trigger regions play from the note-off (the pedal-up when the pedal holds the key), with the
        // note-on's velocity
        for r in patch.regions.iter() {
            if !((r.trigger == "release" || r.trigger == "release_key") && r.sample.is_some()) {
                continue;
            }
            let vv = if r.sw_vel == "previous" { pvel.unwrap_or(vel) } else { vel };
            if !(r.lokey <= pi && pi <= r.hikey && r.lovel <= vv && vv <= r.hivel) {
                continue;
            }
            if r.sw_last.is_some() && last_sw != r.sw_last {
                continue;
            }
            if let Some(x) = rand {
                if !(r.lorand <= x && x < r.hirand) {
                    continue;
                }
            }
            let ped = p.pedal && r.sustain_sw && pedal_down(r, &ctx, i, on);
            let off_r = if slurred { offs[i] } else if ped { pedal_up[i] } else { e.off };
            let off_r = off_r.max(on + 0.02);
            let ring = release_ring(r);
            let ra = VoiceArgs { pitch: pi, vel: vv, on: off_r, off: off_r + ring, level: false, glide_cents: 0.0,
                                 glide_s: 0.0, bend: 0.0, offset_add: 0 };
            let mut l = make_layer(r, &ra, f64::NAN, p, &ctx, i, cache, src, &mut stats)?;
            l.xf = None;
            if r.rt_decay != 0.0 {
                l.post_gain = 10f64.powf(-r.rt_decay * (off_r - on) / 20.0) as f32;
            }
            let len = l.len();
            let ofade = off_fade_of(r, vv, &ctx, i, off_r, p.min_release_s, 0.0);
            jobs.push(Job { kind: JobKind::Single(l), at: off_r, note: i, vel: vv, arch: false, edits: vec![], vel_xfade_w: vec![] });
            active.push(active_of(jobs.len() - 1, off_r, len, off_r + ring + 1.0, None, false, r, vv, ofade));
        }
    }
    // A5: CC-triggered regions (`on_loccN`/`on_hiccN`): the region plays when its controller curve enters the
    // range (a curve point inside the range that follows one outside) and ends when the curve leaves it again
    // (or at the last note-off). No key is involved: the pitch is `pitch_keycenter` (C4 when `key=-1`), velocity
    // 127, and the voice reads the track's controller curves only.
    let cc_regions: Vec<usize> = patch.regions.iter().enumerate()
        .filter(|(_, r)| r.sample.is_some() && (!r.on_locc.is_empty() || !r.on_hicc.is_empty())
            && r.lochan <= 1 && r.hichan >= 1 && r.loprog <= 0 && r.hiprog >= 0
            && r.lobpm <= 120.0 && 120.0 <= r.hibpm)
        .map(|(ri, _)| ri).collect();
    if !cc_regions.is_empty() {
        let mut ccs: Vec<u32> = Vec::new();
        for &ri in &cc_regions {
            ccs.extend(patch.regions[ri].on_locc.keys().copied());
            ccs.extend(patch.regions[ri].on_hicc.keys().copied());
        }
        ccs.sort_unstable();
        ccs.dedup();
        let mut times: Vec<f64> = Vec::new();
        for &n in &ccs {
            if let Some(pts) = p.cc_curves.get(&n) {
                times.extend(pts.iter().map(|&(t, _)| t));
            }
        }
        times.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let cc_val = |n: u32, t: f64| -> f64 {
            match p.cc_curves.get(&n) {
                Some(pts) => interp_points(t, pts).clamp(0.0, 127.0),
                None => ctx.constant(n),
            }
        };
        let inside = |r: &Region, t: f64| -> bool {
            r.on_locc.iter().all(|(&n, &lo)| cc_val(n, t) >= lo)
                && r.on_hicc.iter().all(|(&n, &hi)| cc_val(n, t) <= hi)
        };
        let hold_end = events.iter().map(|e| e.off).fold(0.0f64, f64::max);
        for &ri in &cc_regions {
            let r = &patch.regions[ri];
            let (mut starts, mut ends) = (Vec::new(), Vec::new());
            let mut prev_in = false;
            for &t in &times {
                let now = inside(r, t);
                if now && !prev_in {
                    starts.push(t);
                } else if !now && prev_in {
                    ends.push(t);
                }
                prev_in = now;
            }
            for &st in &starts {
                let en = ends.iter().copied().find(|&e| e > st).unwrap_or(hold_end.max(st + 0.05));
                let pitch = if r.lokey == -1 && r.hikey == -1 { 60 } else { r.pitch_keycenter };
                let va = VoiceArgs { pitch, vel: 127, on: st, off: en, level: false, glide_cents: 0.0,
                                     glide_s: 0.0, bend: 0.0, offset_add: 0 };
                let mut l = make_layer(r, &va, f64::NAN, p, &ctx, NO_NOTE, cache, src, &mut stats)?;
                l.xf = None;
                let len = l.len();
                let ofade = off_fade_of(r, 127, &ctx, NO_NOTE, st, p.min_release_s, 0.0);
                jobs.push(Job { kind: JobKind::Single(l), at: st, note: NO_NOTE, vel: 127, arch: false, edits: vec![], vel_xfade_w: vec![] });
                active.push(active_of(jobs.len() - 1, st, len, en, None, false, r, 127, ofade));
                *stats.entry("cc_triggered".into()).or_default() += 1;
            }
        }
    }
    Ok(TrackPlan { jobs, n, stats })
}

/// A1: a controller-driven filter. The coefficients are rebuilt every 32 samples from the cutoff smoothed with a
/// 5 ms one-pole (`sfz_py._apply_filter_dyn` is the same arithmetic) and run with a stateful biquad, so a CC1 swell
/// does not zipper. `y` is pre-pan stereo interleaved.
fn apply_dyn_filter(y: &mut [f32], df: &DynFilter, ctx: &Ctx, note: usize, on: f64) {
    let stages = &df.stages;
    let post = &df.post;
    let eq_bands: &[EqDynBand] = df.eq.as_deref().unwrap_or(&[]);
    let sr = ctx.p.sr;
    let m = y.len() / 2;
    if m < 8 || df.stages.is_empty() && eq_bands.is_empty() {
        return;
    }
    const HOP: usize = 32;
    let ks = 1.0 - (-(HOP as f64) / (sr * 0.005)).exp();
    let total: usize = stages.iter().map(|s| dyn_section_count(&s.kind)).sum::<usize>() + post.len() + eq_bands.len();
    let mut st = vec![[0.0f64; 4]; total];
    let mut sm = vec![0.0f64; stages.len()];
    let mut sm_eq = vec![[0.0f64; 3]; eq_bands.len()];
    let nblocks = (m + HOP - 1) / HOP;
    for b in 0..nblocks {
        let i0 = b * HOP;
        let i1 = ((b + 1) * HOP).min(m);
        let t = on + (i0 as f64) / sr;
        // A3 fileg: the filter envelope's cents at this block, added to every stage's cutoff
        let fileg_cents = match &df.fileg {
            None => 0.0,
            Some(fg) => {
                let t_use = if fg.live { t } else { on };
                let ccv = |m: &Vec<(u32, f64)>| -> f64 { m.iter().map(|&(n, v)| v * ctx.cc_at(n, t_use, note) / 127.0).sum() };
                let e: [f64; 9] = [
                    (fg.base[0] + ccv(&fg.delay_cc)).max(0.0),
                    (fg.base[1] + ccv(&fg.hold_cc)).max(0.0),
                    (fg.base[2] + ccv(&fg.attack_cc)).max(0.0),
                    (fg.base[3] + ccv(&fg.decay_cc)).max(0.0),
                    (fg.base[4] + ccv(&fg.sustain_cc)).clamp(0.0, 100.0),
                    (fg.base[5] + ccv(&fg.start_cc)).clamp(0.0, 100.0),
                    fg.base[6], fg.base[7], fg.base[8],
                ];
                let t_since = i0 as f64 / sr;
                let t_off = fg.n_hold as f64 / sr;
                let val = if i0 < fg.n_hold {
                    env_value(&e, t_since)
                } else {
                    let g0 = env_value(&e, t_off);
                    let u = if fg.rel_s > 0.0 { ((t_since - t_off) / fg.rel_s).clamp(0.0, 1.0) } else { 1.0 };
                    g0 * (1.0 - env_bend(u, e[8]))
                };
                val * (fg.depth + ccv(&fg.depth_cc))
            }
        };
        let mut secs: Vec<[f64; 5]> = Vec::with_capacity(total);
        for (si, s) in stages.iter().enumerate() {
            let mut cents = fileg_cents;
            for &(n, c) in &s.cents_cc {
                cents += c * ctx.cc_at(n, t, note) / 127.0;
            }
            // A4 cutoff/resonance LFOs (fillfo, lfoN_cutoff/cutoff2/resonance/resonance2)
            if let Some(&v) = df.cut_lfo.get(b) {
                if si == 0 {
                    cents += v;
                }
            }
            if let Some(&v) = df.cut2_lfo.get(b) {
                if si == 1 || (si == 0 && stages.len() == 1) {
                    cents += v;
                }
            }
            let target = (s.base_fc * 2f64.powf(cents / 1200.0)).clamp(20.0, sr * 0.45);
            let fc = if b == 0 {
                sm[si] = target;
                target
            } else {
                sm[si] += (target - sm[si]) * ks;
                sm[si]
            };
            let mut res = s.res_db;
            for &(n, c) in &s.res_cc {
                res += c * ctx.cc_at(n, t, note) / 127.0;
            }
            if let Some(&v) = df.res_lfo.get(b) {
                if si == 0 {
                    res += v;
                }
            }
            if let Some(&v) = df.res2_lfo.get(b) {
                if si == 1 || (si == 0 && stages.len() == 1) {
                    res += v;
                }
            }
            let q = 0.7071 * 10f64.powf(res / 20.0);
            secs.extend(filter_sections(&s.kind, fc, q, s.gain_db, sr));
        }
        secs.extend_from_slice(post);
        // A4 EQ: per-band coefficients rebuilt every block (static bands too, as state), pushed through the same
        // state array, so a waved band does not zipper (the params are 5 ms smoothed like the cutoff).
        for (ei, e) in eq_bands.iter().enumerate() {
            let lfo_v = e.lfo.get(b).copied().unwrap_or([0.0; 3]);
            let qc = |m: &Vec<(u32, f64)>| -> f64 { m.iter().map(|&(n, v)| v * ctx.cc_at(n, t, note) / 127.0).sum() };
            let target = [
                (e.base_freq + qc(&e.freq_cc) + lfo_v[0]).clamp(0.5, 0.495 * sr),
                e.base_bw + qc(&e.bw_cc) + lfo_v[1],
                e.base_gain + qc(&e.gain_cc) + lfo_v[2],
            ];
            let p = if b == 0 {
                sm_eq[ei] = target;
                target
            } else {
                for k in 0..3 {
                    sm_eq[ei][k] += (target[k] - sm_eq[ei][k]) * ks;
                }
                sm_eq[ei]
            };
            secs.push(eq_biquad(&e.kind, p[0], p[1], p[2], sr));
        }
        for (k, bq) in secs.iter().enumerate() {
            let [b0, b1, b2, a1, a2] = *bq;
            let s = &mut st[k];
            for i in i0..i1 {
                let xl = y[i * 2] as f64;
                let xr = y[i * 2 + 1] as f64;
                let ol = b0 * xl + s[0];
                let or = b0 * xr + s[2];
                s[0] = b1 * xl - a1 * ol + s[1];
                s[2] = b1 * xr - a1 * or + s[3];
                s[1] = b2 * xl - a2 * ol;
                s[3] = b2 * xr - a2 * or;
                if s[0].abs() < 1e-300 { s[0] = 0.0; }
                if s[1].abs() < 1e-300 { s[1] = 0.0; }
                if s[2].abs() < 1e-300 { s[2] = 0.0; }
                if s[3].abs() < 1e-300 { s[3] = 0.0; }
                y[i * 2] = ol as f32;
                y[i * 2 + 1] = or as f32;
            }
        }
    }
}

/// A2: the stereo width M/S matrix (`width` -100..100 %, 100 unchanged, 0 mono).
fn width_matrix(y: &mut [f32], w: f64) {
    for fr in y.chunks_exact_mut(2) {
        let l = fr[0] as f64;
        let r = fr[1] as f64;
        let mid = 0.5 * (l + r);
        let side = 0.5 * (l - r);
        fr[0] = (mid + w * side) as f32;
        fr[1] = (mid - w * side) as f32;
    }
}

/// A2: the post-voice gain/amplitude/pan/width stage (`sfz_py._apply_amp_pan` is the same arithmetic). A static
/// width is one M/S pass; controller-driven terms rebuild every 32 samples from smoothed values (5 ms one-pole):
/// `gain_onccN` dB at CC 127, `amplitude_onccN` percent added as a multiplier, `pan_onccN`/`position_onccN` pan
/// units, `width_onccN` percent. Pan moves as a balance around the note's static pan.
fn apply_amp_pan(y: &mut [f32], s: &AmpPanStage, ctx: &Ctx, note: usize, on: f64) {
    let m = y.len() / 2;
    if m == 0 {
        return;
    }
    if !s.has_cc {
        if (s.w0 - 100.0).abs() > 1e-9 {
            width_matrix(y, s.w0 / 100.0);
        }
        return;
    }
    let sr = ctx.p.sr;
    const HOP: usize = 32;
    let ks = 1.0 - (-(HOP as f64) / (sr * 0.005)).exp();
    let base = pan_gains(s.base_pan);
    let (gl0, gr0) = (base[0] as f64, base[1] as f64);
    let (mut g_sm, mut p_sm, mut w_sm) = (1.0f64, 0.0f64, s.w0);
    let nblocks = (m + HOP - 1) / HOP;
    for b in 0..nblocks {
        let i0 = b * HOP;
        let i1 = ((b + 1) * HOP).min(m);
        let t = on + (i0 as f64) / sr;
        let (mut db, mut ampx, mut pdelta, mut wx) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
        for &(n, v) in &s.gain_cc {
            db += v * ctx.cc_at(n, t, note) / 127.0;
        }
        for &(n, v) in &s.amplitude_cc {
            ampx += v * ctx.cc_at(n, t, note) / 127.0;
        }
        for &(n, v) in &s.pan_cc {
            pdelta += v * ctx.cc_at(n, t, note) / 127.0;
        }
        for &(n, v) in &s.width_cc {
            wx += v * ctx.cc_at(n, t, note) / 127.0;
        }
        // A4 `lfoN_pan`/`lfoN_width`: the per-block LFO addition, folded in before the same smoothing
        if let Some(&v) = s.pan_lfo.get(b) {
            pdelta += v;
        }
        if let Some(&v) = s.width_lfo.get(b) {
            wx += v;
        }
        let g_target = 10f64.powf(db / 20.0) * (1.0 + ampx / 100.0).max(0.0);
        let w_target = (s.w0 + wx).clamp(-100.0, 100.0);
        if b == 0 {
            g_sm = g_target;
            p_sm = pdelta;
            w_sm = w_target;
        } else {
            g_sm += (g_target - g_sm) * ks;
            p_sm += (pdelta - p_sm) * ks;
            w_sm += (w_target - w_sm) * ks;
        }
        let p_new = (s.base_pan + p_sm).clamp(-100.0, 100.0);
        let pg = pan_gains(p_new);
        let fl = pg[0] as f64 / gl0.max(1e-4);
        let fr = pg[1] as f64 / gr0.max(1e-4);
        let wf = w_sm / 100.0;
        for i in i0..i1 {
            let l = y[i * 2] as f64;
            let r = y[i * 2 + 1] as f64;
            let mid = 0.5 * (l + r);
            let side = 0.5 * (l - r);
            y[i * 2] = ((mid + wf * side) * fl * g_sm) as f32;
            y[i * 2 + 1] = ((mid - wf * side) * fr * g_sm) as f32;
        }
    }
}

fn render_layer(ctx: &Ctx, l: &Layer, note: usize) -> Vec<f32> {
    // render_voice folds the plan's per-block gain multipliers in with the envelope (A4 volume/amplitude LFOs)
    let mut y = render_voice(&l.src, &l.plan);
    if let Some(df) = &l.plan.dyn_filter {
        apply_dyn_filter(&mut y, df, ctx, note, l.on);
        let (pl, pr) = (l.plan.pan[0], l.plan.pan[1]);
        for fr in y.chunks_exact_mut(2) {
            fr[0] *= pl;
            fr[1] *= pr;
        }
    }
    if l.amp_pan.active {
        apply_amp_pan(&mut y, &l.amp_pan, ctx, note, l.on);
    }
    if let Some(lv0) = l.lv0 {
        if ctx.dynv.known() {
            let m = y.len() / 2;
            let sr = ctx.p.sr;
            if m > 0 {
                if let Some(v) = ctx.dynv.flat_over(l.on, l.on + (m - 1) as f64 / sr, sr) {
                    // a flat stretch of the curve: `at` returns `v` exactly at every frame (v + 0 * f), so the
                    // gain is one number and is not evaluated per frame
                    let g = (v / lv0).clamp(0.05, 4.0);
                    if (g - 1.0).abs() > 1e-6 {
                        let g = g as f32;
                        y.iter_mut().for_each(|s| *s *= g);
                    }
                } else {
                    // the curve's position advances by 1/hop a frame: walked incrementally (no division per frame);
                    // it differs from `at` by rounding only, far inside the Python parity bound (`_voice_tail`
                    // calls the track's own dynamics function, which this curve already samples)
                    let vals = &ctx.dynv.vals;
                    let last = vals.len() - 1;
                    let inv_hop = 1.0 / ctx.dynv.hop as f64;
                    let inv_lv0 = 1.0 / lv0;
                    let x0 = l.on * sr;
                    let mut rel = vec![0f32; m];
                    let (mut mn, mut mx) = (f64::INFINITY, f64::NEG_INFINITY);
                    for (i, r) in rel.iter_mut().enumerate() {
                        let x = ((x0 + i as f64) * inv_hop).max(0.0);
                        let j = x as usize;
                        let v = if j >= last { vals[last] } else { vals[j] + (vals[j + 1] - vals[j]) * (x - j as f64) };
                        let g = (v * inv_lv0).clamp(0.05, 4.0);
                        mn = mn.min(g);
                        mx = mx.max(g);
                        *r = g as f32;
                    }
                    if mx - mn > 1e-6 || (rel[0] as f64 - 1.0).abs() > 1e-6 {
                        for (fr, &g) in y.chunks_exact_mut(2).zip(&rel) {
                            fr[0] *= g;
                            fr[1] *= g;
                        }
                    }
                }
            }
        }
    }
    if l.post_gain != 1.0 {
        for s in y.iter_mut() {
            *s *= l.post_gain;
        }
    }
    y
}

/// Pass 2: one planned voice as interleaved stereo f32, with its crossfade, taper and cuts.
pub fn render_job(plan_ctx: (&[Event], &Params, &DynCurve, &Patch), job: &Job) -> Vec<f32> {
    let (events, p, dynv, patch) = plan_ctx;
    let cc_driven = p.ccn.map(|c| patch.cc_used.contains(&c)).unwrap_or(false);
    let ctx = Ctx { events, p, dynv, cc_driven };
    let mut y = match &job.kind {
        JobKind::Single(l) => {
            let mut y = render_layer(&ctx, l, job.note);
            let m = y.len() / 2;
            if let Some(g) = xf_curve(&ctx, l, job.note, m) {
                let xf = l.xf.as_ref().unwrap();
                if xf.ccs.is_empty() {
                    if xf.vel_gain != 1.0 {
                        let g = xf.vel_gain as f32;
                        y.iter_mut().for_each(|s| *s *= g);
                    }
                } else {
                    for i in 0..m {
                        let gi = g[i] as f32;
                        y[i * 2] *= gi;
                        y[i * 2 + 1] *= gi;
                    }
                }
            }
            y
        }
        JobKind::Blend(layers, f0) => {
            let n = layers.iter().map(|l| l.len()).max().unwrap_or(0);
            let mut bufs: Vec<Vec<f32>> = Vec::with_capacity(layers.len());
            let mut w: Vec<f64> = Vec::with_capacity(layers.len() * n);
            for (li, l) in layers.iter().enumerate() {
                let mut y = render_layer(&ctx, l, job.note);
                let m = y.len() / 2;
                let mut g = xf_curve(&ctx, l, job.note, m).unwrap_or_else(|| vec![1.0; m]);
                let c = job.vel_xfade_w.get(li).copied().unwrap_or(1.0);
                if c != 1.0 {
                    for x in g.iter_mut() { *x *= c; }
                }
                y.resize(n * 2, 0.0);
                w.extend_from_slice(&g);
                w.extend(std::iter::repeat(0.0).take(n - m));
                bufs.push(y);
            }
            let refs: Vec<&[f32]> = bufs.iter().map(|b| b.as_slice()).collect();
            phase_align_blend(&refs, n, &w, *f0, p.sr, true, true)
        }
    };
    if job.arch {
        if let Some((db, s)) = p.arch {
            let m = y.len() / 2;
            let k = m.min((s * p.sr) as usize);
            if db > 0.0 && k > 1 {
                let dbf = db as f32;
                for i in 0..k {
                    let ramp = linspace_at(0.0, 1.0, k, i) as f32;
                    let g = 10f32.powf(-dbf * ramp / 20.0);
                    let f = m - k + i;
                    y[f * 2] *= g;
                    y[f * 2 + 1] *= g;
                }
            }
        }
    }
    for &(cut, k, shape) in &job.edits {
        let m = y.len() / 2;
        let end = (cut + k).min(m);
        y.truncate(end * 2);
        let kk = end.saturating_sub(cut);
        for i in 0..kk {
            let g = if shape == 0.0 {
                linspace_at(1.0, 0.0, kk, i) as f32
            } else {
                (1.0 - env_bend(linspace_at(0.0, 1.0, kk, i), shape)) as f32
            };
            y[(cut + i) * 2] *= g;
            y[(cut + i) * 2 + 1] *= g;
        }
    }
    // B4 spectral dynamics: high-shelf tilt + brass drive (per voice, by note velocity)
    if p.spectral_on {
        let vel = job.vel as f64;
        let dynv = (vel / 127.0).clamp(0.0, 1.0);
        let tilt_db = p.spectral_tilt_db * (dynv - 0.5);
        let m = y.len() / 2;
        if m > 16 {
            // FFT high-shelf: boost/cut above ~1 kHz
            let mut buf_l = vec![0.0f32; m];
            let mut buf_r = vec![0.0f32; m];
            for i in 0..m {
                buf_l[i] = y[i * 2];
                buf_r[i] = y[i * 2 + 1];
            }
            let nfft = if m <= 1 { 16usize } else { 1usize << ((m - 1).ilog2() + 1).max(4) };
            // pad
            let mut zl = vec![0.0f32; nfft];
            let mut zr = vec![0.0f32; nfft];
            zl[..m].copy_from_slice(&buf_l);
            zr[..m].copy_from_slice(&buf_r);
            // use f64 FFT via manual? Use real FFT not available in std. Approximate with a one-pole shelf instead.
            // One-pole high shelf: y[n] = x[n] + (10^(tilt/20)-1) * (x[n]-x[n-1])? Use a simple boost on a HP-filtered copy.
            let alpha = (tilt_db / 20.0).exp() - 1.0;
            let mut prev_l = 0.0f32;
            let mut prev_r = 0.0f32;
            let mut hp_l = 0.0f32;
            let mut hp_r = 0.0f32;
            let coef = 0.5f32; // highpass-ish
            for i in 0..m {
                let x_l = zl[i];
                let x_r = zr[i];
                hp_l = coef * (hp_l + x_l - prev_l);
                hp_r = coef * (hp_r + x_r - prev_r);
                prev_l = x_l;
                prev_r = x_r;
                zl[i] = x_l + (alpha as f32) * hp_l;
                zr[i] = x_r + (alpha as f32) * hp_r;
            }
            for i in 0..m {
                y[i * 2] = zl[i];
                y[i * 2 + 1] = zr[i];
            }
        }
        // brass drive
        if p.spectral_brass_drive > 0.0 && dynv > 0.63 {
            let a = (p.spectral_brass_drive * (dynv - 0.63)).clamp(0.0, 0.3) as f32;
            let mut rms_before = 0.0f32;
            let m = y.len() / 2;
            for i in 0..m {
                rms_before += y[i * 2] * y[i * 2] + y[i * 2 + 1] * y[i * 2 + 1];
            }
            rms_before = (rms_before / (m as f32 * 2.0 + 1e-9)).sqrt();
            for i in 0..m {
                let l = y[i * 2];
                let r = y[i * 2 + 1];
                y[i * 2] = l + a * l * l * l;
                y[i * 2 + 1] = r + a * r * r * r;
            }
            let mut rms_after = 0.0f32;
            for i in 0..m {
                rms_after += y[i * 2] * y[i * 2] + y[i * 2 + 1] * y[i * 2 + 1];
            }
            rms_after = (rms_after / (m as f32 * 2.0 + 1e-9)).sqrt();
            if rms_after > 1e-9 {
                let g = rms_before / rms_after;
                for s in y.iter_mut() {
                    *s *= g;
                }
            }
        }
    }
    y
}

/// Add a rendered voice (interleaved) into the stem (`out`, interleaved, `n` frames) at `at` seconds.
pub fn place_at(out: &mut [f32], n: usize, at: f64, sr: f64, y: &[f32]) {
    let mut i0 = py_round(at * sr) as i64;
    let mut y = y;
    if i0 < 0 {
        let skip = ((-i0) as usize * 2).min(y.len());
        y = &y[skip..];
        i0 = 0;
    }
    let i0 = i0 as usize;
    if i0 >= n {
        return;
    }
    let frames = (y.len() / 2).min(n - i0);
    for f in 0..frames {
        out[(i0 + f) * 2] += y[f * 2];
        out[(i0 + f) * 2 + 1] += y[f * 2 + 1];
    }
}

/// The stem's whole-track steps after every voice is in: the optional DC high-pass and the library trim.
pub fn finish(out: &mut [f32], p: &Params) {
    if p.dc_hp_hz > 0.0 {
        let bqs: Vec<[f64; 5]> = (0..2).filter_map(|_| biquad("hpf_2p", p.dc_hp_hz, 0.7071, p.sr)).collect();
        biquads_stereo(out, &bqs);
    }
    if p.trim_gain != 1.0 {
        out.iter_mut().for_each(|s| *s *= p.trim_gain);
    }
}

/// Both passes, one voice after another (the browser; the native engine renders the jobs on all cores).
pub fn render_track(
    patch: &Patch,
    events: &[Event],
    p: &Params,
    dynv: &DynCurve,
    src: &mut dyn SampleSource,
    cache: &mut Cache,
) -> Result<(Vec<f32>, BTreeMap<String, u64>), String> {
    let plan = plan_track(patch, events, p, dynv, src, cache)?;
    let mut out = vec![0f32; plan.n * 2];
    for job in &plan.jobs {
        let y = render_job((events, p, dynv, patch), job);
        place_at(&mut out, plan.n, job.at, p.sr, &y);
    }
    finish(&mut out, p);
    Ok((out, plan.stats))
}

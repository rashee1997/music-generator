//! The `.sfz` parser: `scripts/sfz_py.py::parse_patch` in Rust, rule for rule.
//!
//! Headers and inheritance (`<control>` with `default_path`, `<global>`, `<master>`, `<group>`, `<region>`),
//! `#include` and `#define $name value` with `$name` substitution, `//` comments (not the `//` of a URL), values
//! that run to the next `name=` token (a sample path may hold spaces), note names for keys (c4 = 60), envelope times
//! in seconds or `%` of the sample, and the per-controller opcodes (`loccN`, `hiccN`, `xfin_loccN`, `xfin_hiccN`,
//! `xfout_loccN`, `xfout_hiccN`).
//!
//! File access goes through [`TextSource`], so the native engine reads the disk and the browser preview hands in the
//! text the page fetched (the mixer server resolves `#include` before it sends a patch).

use std::collections::{BTreeMap, HashMap, HashSet};

/// Where `#include`d text comes from.
pub trait TextSource {
    /// The file's text, or None when it cannot be read.
    fn read_text(&mut self, path: &str) -> Option<String>;
    /// A key that is the same for two spellings of one file (for include cycles); the path itself by default.
    fn canonical(&mut self, path: &str) -> String {
        path.to_string()
    }
}

/// The disk, through `std::fs` (not used in the browser, where there is no file system).
pub struct DiskText;

impl TextSource for DiskText {
    fn read_text(&mut self, path: &str) -> Option<String> {
        let bytes = std::fs::read(path).ok()?;
        Some(String::from_utf8_lossy(&bytes).into_owned())
    }
    fn canonical(&mut self, path: &str) -> String {
        std::fs::canonicalize(path).map(|p| p.to_string_lossy().into_owned()).unwrap_or_else(|_| path.to_string())
    }
}

/// An envelope time: seconds, or a fraction of the sample's length (`40%` in the file).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Time {
    Sec(f64),
    Pct(f64),
}

impl Time {
    pub fn seconds(self, sample_s: f64) -> f64 {
        match self {
            Time::Sec(v) => v.max(0.0),
            Time::Pct(f) => (f * sample_s).max(0.0),
        }
    }
}

/// One region with every inherited opcode resolved and typed (the dict `sfz_py._region` builds).
#[derive(Clone, Debug)]
pub struct Region {
    pub lorand: f64,
    pub hirand: f64,
    pub locc: BTreeMap<u32, f64>,
    pub hicc: BTreeMap<u32, f64>,
    pub xfin_locc: BTreeMap<u32, f64>,
    pub xfin_hicc: BTreeMap<u32, f64>,
    pub xfout_locc: BTreeMap<u32, f64>,
    pub xfout_hicc: BTreeMap<u32, f64>,
    pub xfin_lovel: f64,
    pub xfin_hivel: f64,
    pub xfout_lovel: f64,
    pub xfout_hivel: f64,
    pub xf_velcurve_power: bool,
    pub xf_cccurve_power: bool,
    pub sw_default: Option<i32>,
    pub sample: Option<String>,
    pub lokey: i32,
    pub hikey: i32,
    pub lovel: i32,
    pub hivel: i32,
    pub pitch_keycenter: i32,
    pub pitch_keytrack: f64,
    pub tune: f64,
    pub transpose: f64,
    pub offset: i64,
    pub end: Option<i64>,
    /// None: the sample's own `smpl` loop decides (SFZ v1)
    pub loop_mode: Option<String>,
    pub loop_start: i64,
    pub loop_end: i64,
    pub volume: f64,
    pub amplitude: f64,
    pub amp_veltrack: f64,
    pub pan: f64,
    pub delay: Time,
    pub hold: Time,
    pub attack: Time,
    pub decay: Time,
    pub sustain: f64,
    pub release: Time,
    pub vel2attack: f64,
    pub vel2release: f64,
    /// A3 amp envelope: start in percent (the level at note-on through the delay), the three segment shapes
    /// (0 is linear, positive is a slow start, negative a fast start), velocity on delay/hold/decay/sustain
    /// (seconds or percent added at velocity 127), `dynamic` re-reads the CC terms while the note plays, and
    /// the per-controller stage maps (seconds or percent at CC 127, added)
    pub ampeg_start: f64,
    pub ampeg_dynamic: bool,
    pub ampeg_attack_shape: f64,
    pub ampeg_decay_shape: f64,
    pub ampeg_release_shape: f64,
    pub ampeg_vel2delay: f64,
    pub ampeg_vel2hold: f64,
    pub ampeg_vel2decay: f64,
    pub ampeg_vel2sustain: f64,
    pub ampeg_delay_oncc: BTreeMap<u32, f64>,
    pub ampeg_attack_oncc: BTreeMap<u32, f64>,
    pub ampeg_hold_oncc: BTreeMap<u32, f64>,
    pub ampeg_decay_oncc: BTreeMap<u32, f64>,
    pub ampeg_sustain_oncc: BTreeMap<u32, f64>,
    pub ampeg_release_oncc: BTreeMap<u32, f64>,
    pub ampeg_start_oncc: BTreeMap<u32, f64>,
    /// A3 filter envelope: the same stages acting on the A1 cutoff, depth in cents (plus `vel2depth` cents at
    /// velocity 127 and `depth_oncc` cents at CC 127). Sustain is in percent.
    pub fileg_delay: Time,
    pub fileg_start: f64,
    pub fileg_attack: Time,
    pub fileg_hold: Time,
    pub fileg_decay: Time,
    pub fileg_sustain: f64,
    pub fileg_release: Time,
    pub fileg_depth: f64,
    pub fileg_dynamic: bool,
    pub fileg_attack_shape: f64,
    pub fileg_decay_shape: f64,
    pub fileg_release_shape: f64,
    pub fileg_vel2delay: f64,
    pub fileg_vel2attack: f64,
    pub fileg_vel2hold: f64,
    pub fileg_vel2decay: f64,
    pub fileg_vel2sustain: f64,
    pub fileg_vel2release: f64,
    pub fileg_vel2depth: f64,
    pub fileg_delay_oncc: BTreeMap<u32, f64>,
    pub fileg_attack_oncc: BTreeMap<u32, f64>,
    pub fileg_hold_oncc: BTreeMap<u32, f64>,
    pub fileg_decay_oncc: BTreeMap<u32, f64>,
    pub fileg_sustain_oncc: BTreeMap<u32, f64>,
    pub fileg_release_oncc: BTreeMap<u32, f64>,
    pub fileg_start_oncc: BTreeMap<u32, f64>,
    pub fileg_depth_oncc: BTreeMap<u32, f64>,
    /// A3 pitch envelope: the same stages acting on the read rate, depth in cents.
    pub pitcheg_delay: Time,
    pub pitcheg_start: f64,
    pub pitcheg_attack: Time,
    pub pitcheg_hold: Time,
    pub pitcheg_decay: Time,
    pub pitcheg_sustain: f64,
    pub pitcheg_release: Time,
    pub pitcheg_depth: f64,
    pub pitcheg_dynamic: bool,
    pub pitcheg_attack_shape: f64,
    pub pitcheg_decay_shape: f64,
    pub pitcheg_release_shape: f64,
    pub pitcheg_vel2delay: f64,
    pub pitcheg_vel2attack: f64,
    pub pitcheg_vel2hold: f64,
    pub pitcheg_vel2decay: f64,
    pub pitcheg_vel2sustain: f64,
    pub pitcheg_vel2release: f64,
    pub pitcheg_vel2depth: f64,
    pub pitcheg_delay_oncc: BTreeMap<u32, f64>,
    pub pitcheg_attack_oncc: BTreeMap<u32, f64>,
    pub pitcheg_hold_oncc: BTreeMap<u32, f64>,
    pub pitcheg_decay_oncc: BTreeMap<u32, f64>,
    pub pitcheg_sustain_oncc: BTreeMap<u32, f64>,
    pub pitcheg_release_oncc: BTreeMap<u32, f64>,
    pub pitcheg_start_oncc: BTreeMap<u32, f64>,
    pub pitcheg_depth_oncc: BTreeMap<u32, f64>,
    /// A4 LFOs: the three SFZ v1 LFOs, their modulation depths (dB for `amplfo`, cents for `fillfo`/`pitchlfo`)
    /// with their `_ccN`/`_onccN` depth terms, the SFZ v2 `lfoN` LFOs by number, and their targets by name:
    /// `pitch`/`volume`/`amplitude`/`pan`/`width`/`cutoff`/`cutoff2`/`resonance`/`resonance2`/`eq1gain`/`eq1freq`/
    /// `eq1bw`/`eq2...`/`eq3...` (each LFO number carries its own map)
    pub amplfo: LfoSpec,
    pub amplfo_depth: f64,
    pub amplfo_depth_cc: BTreeMap<u32, f64>,
    pub fillfo: LfoSpec,
    pub fillfo_depth: f64,
    pub fillfo_depth_cc: BTreeMap<u32, f64>,
    pub pitchlfo: LfoSpec,
    pub pitchlfo_depth: f64,
    pub pitchlfo_depth_cc: BTreeMap<u32, f64>,
    pub lfos: BTreeMap<u32, LfoSpec>,
    pub lfo_targets: BTreeMap<u32, BTreeMap<String, LfoTarget>>,
    /// A4 EQ: three bands per region (`eq1`..`eq3`); a band with only gain still uses sfizz's default freq
    pub eq: [EqBand; 3],
    pub fil_type: String,
    pub cutoff: f64,
    pub resonance: f64,
    pub fil_keytrack: f64,
    /// A1 filter opcodes: velocity tracking (cents), key centre, random cents, shelf/peak gain (dB), and the
    /// per-controller cutoff (cents at CC 127) and resonance (dB at CC 127) maps
    pub fil_veltrack: f64,
    pub fil_keycenter: f64,
    pub fil_random: f64,
    pub fil_gain: f64,
    pub cutoff_cc: BTreeMap<u32, f64>,
    pub resonance_cc: BTreeMap<u32, f64>,
    /// the second filter in series (`fil2_type` empty: none)
    pub fil2_type: String,
    pub cutoff2: f64,
    pub resonance2: f64,
    pub fil2_keytrack: f64,
    pub fil2_keycenter: f64,
    pub fil2_veltrack: f64,
    pub fil2_random: f64,
    pub fil2_gain: f64,
    pub cutoff2_cc: BTreeMap<u32, f64>,
    pub resonance2_cc: BTreeMap<u32, f64>,
    pub group: Option<i64>,
    pub off_group: Option<i64>,
    pub off_time: f64,
    pub seq_length: Option<i64>,
    pub seq_position: Option<i64>,
    pub sw_last: Option<i32>,
    pub sw_lokey: Option<i32>,
    pub sw_hikey: Option<i32>,
    pub trigger: String,
    pub rt_decay: f64,
    // A5: standard choke (`off_by`), its legacy alias report, and how a choked voice fades
    pub off_by: Option<i64>,
    pub off_group_alias: bool,
    pub off_mode: String,
    pub off_shape: f64,
    // A5: keyswitch variants and trigger count
    pub sw_up: Option<i32>,
    pub sw_down: Option<i32>,
    pub sw_previous: Option<i32>,
    pub sw_vel: String,
    pub sw_lolast: Option<i32>,
    pub sw_hilast: Option<i32>,
    pub count: i64,
    // A5: region start delay and offsets (seconds / samples), their CC terms and random amounts
    pub region_delay: f64,
    pub delay_random: f64,
    pub delay_cc: BTreeMap<u32, f64>,
    pub offset_random: i64,
    pub offset_cc: BTreeMap<u32, f64>,
    pub loop_crossfade: f64,
    // A6: pitch and tuning
    pub pitch_veltrack: f64,
    pub pitch_random: f64,
    pub pitch_oncc: BTreeMap<u32, f64>,
    pub tune_oncc: BTreeMap<u32, f64>,
    pub bend_up: f64,
    pub bend_down: f64,
    pub bend_step: f64,
    pub group_tune: f64,
    pub master_tune: f64,
    pub global_tune: f64,
    pub note_offset: i64,
    pub octave_offset: i64,
    pub rt_dead: f64,
    // A6: controller smoothing/quantising and curves
    pub smoothcc: BTreeMap<u32, f64>,
    pub stepcc: BTreeMap<u32, f64>,
    pub curvecc: BTreeMap<u32, f64>,
    pub set_cc: BTreeMap<u32, f64>,
    // A6: labels
    pub sw_label: String,
    pub group_label: String,
    pub master_label: String,
    pub label_cc: BTreeMap<u32, String>,
    pub label_key: BTreeMap<i32, String>,
    // A6: curve index for amp_velcurve
    pub amp_velcurve_curve: Option<i32>,
    // A5: polyphony limits (region/group and same-key)
    pub region_polyphony: i64,
    pub note_polyphony: i64,
    pub note_selfmask: bool,
    // A5: pedal rules
    pub sustain_cc: i64,
    pub sustain_sw: bool,
    pub sustain_lo: f64,
    // A5: controller-crossing triggers and the MIDI range gates
    pub on_locc: BTreeMap<u32, f64>,
    pub on_hicc: BTreeMap<u32, f64>,
    pub lohdcc: BTreeMap<u32, f64>,
    pub hihdcc: BTreeMap<u32, f64>,
    pub lobend: f64,
    pub hibend: f64,
    pub lochan: i64,
    pub hichan: i64,
    pub lobpm: f64,
    pub hibpm: f64,
    pub loprog: i64,
    pub hiprog: i64,
    pub reverse: bool,
    /// A2: volume and amplitude hierarchy (named per header level), key tracking, velocity curve, random and
    /// tracked gain/pan, and the controller-driven gain/amplitude/pan/width maps
    pub global_volume: f64,
    pub master_volume: f64,
    pub group_volume: f64,
    pub global_amplitude: f64,
    pub master_amplitude: f64,
    pub group_amplitude: f64,
    pub amp_keytrack: f64,
    pub amp_keycenter: f64,
    pub amp_velcurve: BTreeMap<i32, f64>,
    pub amp_random: f64,
    pub pan_random: f64,
    pub pan_veltrack: f64,
    pub pan_keytrack: f64,
    pub pan_keycenter: f64,
    pub position: f64,
    pub width: f64,
    pub gain_cc: BTreeMap<u32, f64>,
    pub amplitude_cc: BTreeMap<u32, f64>,
    pub pan_cc: BTreeMap<u32, f64>,
    pub width_cc: BTreeMap<u32, f64>,
}

/// A4: one LFO (shared by the SFZ v1 `amplfo`/`fillfo`/`pitchlfo` and the SFZ v2 `lfoN` families).
/// Waves use the sfizz/ARIA numbers: 0 triangle, 1 sine, 2 pulse 75, 3 square, 4 pulse 25,
/// 5 pulse 12.5, 6 ramp, 7 saw (pulses are unipolar 0..1, the rest bipolar -1..1; 12 is sample & hold).
/// `wave` is the main wave, `wave2` the optional second wave (`wave2 < 0`: none; `ratio2` its frequency
/// ratio, `scale2`/`offset2` the same shape price as `scale`/`offset`). SFZ v1 LFOs use sine as default
/// and never get sub-waves. CC terms are per-block additions (`freq` in Hz, `depth` in target units,
/// `phase` in cycles, `delay`/`fade` in seconds sampled once at note-on).
#[derive(Clone, Debug)]
pub struct LfoSpec {
    pub freq: f64,
    pub delay: f64,
    pub fade: f64,
    pub phase: f64,
    /// cycle count (`lfoN_count`, 0 = infinite; sfizz parses but ignores it, the plan keeps it)
    pub count: f64,
    pub wave: i32,
    pub wave2: i32,
    pub ratio2: f64,
    pub scale2: f64,
    pub offset2: f64,
    pub scale: f64,
    pub offset: f64,
    pub freq_cc: BTreeMap<u32, f64>,
    pub phase_cc: BTreeMap<u32, f64>,
    pub delay_cc: BTreeMap<u32, f64>,
    pub fade_cc: BTreeMap<u32, f64>,
}

impl Default for LfoSpec {
    fn default() -> Self {
        LfoSpec {
            freq: 0.0, delay: 0.0, fade: 0.0, phase: 0.0, count: 0.0, wave: 0, wave2: -1,
            ratio2: 1.0, scale2: 1.0, offset2: 0.0, scale: 1.0, offset: 0.0,
            freq_cc: BTreeMap::new(), phase_cc: BTreeMap::new(), delay_cc: BTreeMap::new(), fade_cc: BTreeMap::new(),
        }
    }
}

/// A4: one LFO target: its static depth and the per-CC depth terms (target units at CC 127, added).
#[derive(Clone, Debug, Default)]
pub struct LfoTarget {
    pub depth: f64,
    pub oncc: BTreeMap<u32, f64>,
}

/// A4: one EQ band (`eqN`): frequency Hz, bandwidth octaves, gain dB, type (`peak` default, `lshelf`, `hshelf`),
/// velocity terms, and per-CC terms for freq/gain/bandwidth.
#[derive(Clone, Debug, Default)]
pub struct EqBand {
    pub freq: f64,
    pub bw: f64,
    pub gain: f64,
    pub typ: String,
    pub vel2freq: f64,
    pub vel2gain: f64,
    pub freq_cc: BTreeMap<u32, f64>,
    pub gain_cc: BTreeMap<u32, f64>,
    pub bw_cc: BTreeMap<u32, f64>,
}

impl Region {
    /// The region crossfades on velocity.
    pub fn vel_xf(&self) -> bool {
        self.xfin_hivel > 0.0 || self.xfout_lovel < 127.0
    }
    /// The region crossfades on a controller.
    pub fn cc_xf(&self) -> bool {
        !(self.xfin_locc.is_empty() && self.xfin_hicc.is_empty() && self.xfout_locc.is_empty() && self.xfout_hicc.is_empty())
    }
}

/// Opcodes the parser reads (mirrors `scripts/sfz_py.py::READ_OPCODES`): a raw key outside this set is
/// counted in `Patch::unread` (opcode -> number of regions carrying it), the A0 opcode report.
pub const READ_OPCODES: &[&str] = &[
    "lorand", "hirand", "sample", "key", "lokey", "hikey", "lovel", "hivel",
    "pitch_keycenter", "pitch_keytrack", "tune", "transpose", "offset", "end",
    "loop_mode", "loop_start", "loop_end", "volume", "amplitude", "amp_veltrack", "pan",
    "ampeg_delay", "ampeg_hold", "ampeg_attack", "ampeg_decay", "ampeg_sustain", "ampeg_release",
    "ampeg_vel2attack", "ampeg_vel2release", "fil_type", "cutoff", "resonance", "fil_keytrack",
    "group", "off_group", "off_time", "seq_length", "seq_position",
    "sw_last", "sw_lokey", "sw_hikey", "sw_default", "trigger", "rt_decay", "direction",
    "xfin_lovel", "xfin_hivel", "xfout_lovel", "xfout_hivel", "xf_velcurve", "xf_cccurve",
    "note_polyphony", "default_path", "label_cc", "label_key", "sw_label",
    "locc", "hicc", "xfin_locc", "xfin_hicc", "xfout_locc", "xfout_hicc",
    // A1 filter opcodes
    "fil_veltrack", "fil_keycenter", "fil_random", "fil_gain",
    "fil2_type", "cutoff2", "resonance2", "fil2_keytrack", "fil2_keycenter", "fil2_veltrack", "fil2_random",
    "fil2_gain", "cutoff_oncc", "cutoff_cc", "resonance_oncc", "cutoff2_oncc", "cutoff2_cc", "resonance2_oncc",
    // A2 amplitude, gain, pan and volume hierarchy
    "global_volume", "master_volume", "group_volume", "global_amplitude", "master_amplitude", "group_amplitude",
    "amp_keytrack", "amp_keycenter", "amp_velcurve", "amp_random", "pan_random", "pan_veltrack", "pan_keytrack",
    "pan_keycenter", "position", "width", "gain_oncc", "gain_cc", "volume_oncc", "amplitude_oncc", "amplitude_cc",
    "pan_oncc", "position_oncc", "width_oncc",
    // A3 envelopes: amp (start, dynamic, shapes, vel2 on delay/hold/decay/sustain, per-CC stages), filter and pitch
    "ampeg_start", "ampeg_dynamic", "ampeg_attack_shape", "ampeg_decay_shape", "ampeg_release_shape",
    "ampeg_vel2delay", "ampeg_vel2hold", "ampeg_vel2decay", "ampeg_vel2sustain",
    "ampeg_delay_oncc", "ampeg_attack_oncc", "ampeg_hold_oncc", "ampeg_decay_oncc", "ampeg_sustain_oncc",
    "ampeg_release_oncc", "ampeg_start_oncc",
    "fileg_delay", "fileg_start", "fileg_attack", "fileg_hold", "fileg_decay", "fileg_sustain", "fileg_release",
    "fileg_depth", "fileg_dynamic", "fileg_attack_shape", "fileg_decay_shape", "fileg_release_shape",
    "fileg_vel2delay", "fileg_vel2attack", "fileg_vel2hold", "fileg_vel2decay", "fileg_vel2sustain",
    "fileg_vel2release", "fileg_vel2depth",
    "fileg_delay_oncc", "fileg_attack_oncc", "fileg_hold_oncc", "fileg_decay_oncc", "fileg_sustain_oncc",
    "fileg_release_oncc", "fileg_start_oncc", "fileg_depth_oncc",
    "pitcheg_delay", "pitcheg_start", "pitcheg_attack", "pitcheg_hold", "pitcheg_decay", "pitcheg_sustain",
    "pitcheg_release", "pitcheg_depth", "pitcheg_dynamic", "pitcheg_attack_shape", "pitcheg_decay_shape",
    "pitcheg_release_shape", "pitcheg_vel2delay", "pitcheg_vel2attack", "pitcheg_vel2hold", "pitcheg_vel2decay",
    "pitcheg_vel2sustain", "pitcheg_vel2release", "pitcheg_vel2depth",
    "pitcheg_delay_oncc", "pitcheg_attack_oncc", "pitcheg_hold_oncc", "pitcheg_decay_oncc", "pitcheg_sustain_oncc",
    "pitcheg_release_oncc", "pitcheg_start_oncc", "pitcheg_depth_oncc",
    // A4 LFOs and EQ (v1 by the *_wave default-sine rule; depths dB for amplfo, cents for the other two)
    "amplfo_delay", "amplfo_fade", "amplfo_freq", "amplfo_depth", "amplfo_wave",
    "amplfo_freqcc", "amplfo_depthcc", "amplfo_freq_oncc", "amplfo_depth_oncc",
    "fillfo_delay", "fillfo_fade", "fillfo_freq", "fillfo_depth", "fillfo_wave",
    "fillfo_freqcc", "fillfo_depthcc", "fillfo_freq_oncc", "fillfo_depth_oncc",
    "pitchlfo_delay", "pitchlfo_fade", "pitchlfo_freq", "pitchlfo_depth", "pitchlfo_wave",
    "pitchlfo_freqcc", "pitchlfo_depthcc", "pitchlfo_freq_oncc", "pitchlfo_depth_oncc",
    "eq1_freq", "eq1_gain", "eq1_bw", "eq1_type", "eq1_vel2freq", "eq1_vel2gain",
    "eq1_freqcc", "eq1_freq_oncc", "eq1_gaincc", "eq1_gain_oncc", "eq1_bwcc", "eq1_bw_oncc",
    "eq2_freq", "eq2_gain", "eq2_bw", "eq2_type", "eq2_vel2freq", "eq2_vel2gain",
    "eq2_freqcc", "eq2_freq_oncc", "eq2_gaincc", "eq2_gain_oncc", "eq2_bwcc", "eq2_bw_oncc",
    "eq3_freq", "eq3_gain", "eq3_bw", "eq3_type", "eq3_vel2freq", "eq3_vel2gain",
    "eq3_freqcc", "eq3_freq_oncc", "eq3_gaincc", "eq3_gain_oncc", "eq3_bwcc", "eq3_bw_oncc",
    // A4 SFZ v2 LFO families (report names normalised to lfoN_*, see unread_opcode)
    "lfoN_freq",     // A5 voice management and triggers
    "off_by", "off_mode", "off_shape", "delay", "delay_random", "offset_random", "loop_crossfade",
    "polyphony", "note_selfmask", "sustain_cc", "sustain_sw", "sustain_lo", "count",
    "sw_up", "sw_down", "sw_previous", "sw_vel", "sw_lolast", "sw_hilast",
    "lobend", "hibend", "lochan", "hichan", "lobpm", "hibpm", "loprog", "hiprog",
    "on_locc", "on_hicc", "lohdcc", "hihdcc",
    "lfoN_delay", "lfoN_fade", "lfoN_phase", "lfoN_count", "lfoN_wave", "lfoN_offset",
    "lfoN_ratio", "lfoN_scale", "lfoN_wave2", "lfoN_ratio2", "lfoN_scale2", "lfoN_offset2",
    "lfoN_pitch", "lfoN_volume", "lfoN_amplitude", "lfoN_pan", "lfoN_width", "lfoN_cutoff", "lfoN_cutoff2",
    "lfoN_resonance", "lfoN_resonance2", "lfoN_eq1gain", "lfoN_eq1freq", "lfoN_eq1bw",
    "lfoN_eq2gain", "lfoN_eq2freq", "lfoN_eq2bw", "lfoN_eq3gain", "lfoN_eq3freq", "lfoN_eq3bw",
    "lfoN_freq_oncc", "lfoN_delay_oncc", "lfoN_fade_oncc", "lfoN_phase_oncc", "lfoN_pitch_oncc",
    "lfoN_volume_oncc", "lfoN_amplitude_oncc", "lfoN_pan_oncc", "lfoN_width_oncc", "lfoN_cutoff_oncc",
    "lfoN_cutoff2_oncc", "lfoN_resonance_oncc", "lfoN_resonance2_oncc", "lfoN_eq1gain_oncc", "lfoN_eq1freq_oncc",
    "lfoN_eq1bw_oncc", "lfoN_eq2gain_oncc", "lfoN_eq2freq_oncc", "lfoN_eq2bw_oncc", "lfoN_eq3gain_oncc",
    "lfoN_eq3freq_oncc", "lfoN_eq3bw_oncc",
    // A6: curves, controller defaults, pitch/tune, labels, rt_dead
    "pitch_veltrack", "pitch_random", "pitch_oncc", "tune_oncc", "bend_up", "bend_down", "bend_step",
    "group_tune", "master_tune", "global_tune", "note_offset", "octave_offset", "rt_dead",
    "smoothcc", "stepcc", "curvecc", "set_cc", "set_hdcc", "curve", "curve_index", "sw_label",
    "group_label", "master_label",
];

/// The opcode name a raw key carries (per-controller names keep their number): mirrors `_unread_opcode`.
pub fn unread_opcode(raw: &str) -> String {
    if let Some(n) = raw.strip_prefix("amp_velcurve_") {
        if !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()) {
            return "amp_velcurve".to_string();
        }
    }
    for kind in [
        "xfin_locc", "xfin_hicc", "xfout_locc", "xfout_hicc", "locc", "hicc", "cutoff2_oncc", "cutoff2_cc",
        "resonance2_oncc", "cutoff_oncc", "cutoff_cc", "resonance_oncc", "gain_oncc", "gain_cc", "volume_oncc",
        "amplitude_oncc", "amplitude_cc", "pan_oncc", "position_oncc", "width_oncc",
        "ampeg_delay_oncc", "ampeg_attack_oncc", "ampeg_hold_oncc", "ampeg_decay_oncc", "ampeg_sustain_oncc",
        "ampeg_release_oncc", "ampeg_start_oncc", "fileg_delay_oncc", "fileg_attack_oncc", "fileg_hold_oncc",
        "fileg_decay_oncc", "fileg_sustain_oncc", "fileg_release_oncc", "fileg_start_oncc", "fileg_depth_oncc",
        "pitcheg_delay_oncc", "pitcheg_attack_oncc", "pitcheg_hold_oncc", "pitcheg_decay_oncc", "pitcheg_sustain_oncc",
        "pitcheg_release_oncc", "pitcheg_start_oncc", "pitcheg_depth_oncc",
        "delay_oncc", "offset_oncc", "on_locc", "on_hicc", "lohdcc", "hihdcc",
        "curvecc", "set_cc", "set_hdcc", "smoothcc", "stepcc", "pitch_oncc", "tune_oncc", "label_cc", "label_key",
    ]
    {
        if raw.starts_with(kind) && raw[kind.len()..].chars().all(|c| c.is_ascii_digit()) {
            return kind.to_string();
        }
    }
    // A4 numbered LFOs: `lfo01_pitch_oncc21` reports as its family `lfoN_pitch_oncc`
    if raw.strip_prefix("lfo").is_some() {
        if let Some(name) = lfo_name(raw) {
            return name;
        }
    }
    raw.to_string()
}

/// Split `lfo<digits>_<body>`: the LFO number and the rest of the opcode. A played `_onccN` form reports as its
/// family (`lfoN_pitch_oncc`); unplayed smooth/step/curve forms keep their number so they still report.
fn lfo_name(raw: &str) -> Option<String> {
    let rest = raw.strip_prefix("lfo")?;
    let n = rest.bytes().take_while(|c| c.is_ascii_digit()).count();
    if n == 0 || rest.as_bytes().get(n) != Some(&b'_') {
        return None;
    }
    let body = &rest[n + 1..];
    if body.is_empty() {
        return None;
    }
    if let Some(i) = body.rfind("_oncc") {
        let cc = &body[i + 5..];
        if !cc.is_empty() && cc.bytes().all(|c| c.is_ascii_digit()) {
            return Some(format!("lfoN_{}_oncc", &body[..i]));
        }
    }
    Some(format!("lfoN_{body}"))
}

/// One parsed `.sfz`.
#[derive(Clone, Debug, Default)]
pub struct Patch {
    pub path: String,
    pub regions: Vec<Region>,
    pub control: Vec<(String, String)>,
    pub sw_default: Option<i32>,
    /// every controller number a region reads (locc/hicc and the crossfade set)
    pub cc_used: HashSet<u32>,
    /// opcode -> number of regions carrying it, for opcodes the parser does not read (A0)
    pub unread: BTreeMap<String, usize>,
    /// A6: curves by curve_index -> {vNNN index: value}
    pub curves: BTreeMap<i32, BTreeMap<i32, f64>>,
}

impl Patch {
    pub fn playable(&self) -> usize {
        self.regions.iter().filter(|r| r.sample.is_some()).count()
    }
    /// The file name, for the slur rule (a staccato or pizzicato patch never slurs).
    pub fn name(&self) -> String {
        basename(&self.path).to_string()
    }
}

// ------------------------------------------------------------------ text helpers

fn is_ident_start(c: u8) -> bool {
    c.is_ascii_alphabetic() || c == b'_' || c == b'$'
}
fn is_ident(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_' || c == b'$'
}
fn is_name(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_'
}

/// `//` comments removed, but not the `//` of a URL (`(?<!:)//[^\n]*`).
pub fn strip_comments(text: &str) -> String {
    let b = text.as_bytes();
    let mut out = String::with_capacity(text.len());
    let mut i = 0usize;
    let mut last = 0usize;
    while i + 1 < b.len() {
        if b[i] == b'/' && b[i + 1] == b'/' && (i == 0 || b[i - 1] != b':') {
            out.push_str(&text[last..i]);
            let mut j = i;
            while j < b.len() && b[j] != b'\n' {
                j += 1;
            }
            i = j;
            last = j;
            continue;
        }
        i += 1;
    }
    out.push_str(&text[last..]);
    out
}

/// `$name` replaced by its `#define`, left as written when undefined.
pub fn subst(text: &str, macros: &HashMap<String, String>) -> String {
    if macros.is_empty() || !text.contains('$') {
        return text.to_string();
    }
    let b = text.as_bytes();
    let mut out = String::with_capacity(text.len());
    let mut i = 0usize;
    let mut last = 0usize;
    while i < b.len() {
        if b[i] == b'$' && i + 1 < b.len() && is_name(b[i + 1]) {
            let mut j = i + 1;
            while j < b.len() && is_name(b[j]) {
                j += 1;
            }
            let name = &text[i + 1..j];
            if let Some(v) = macros.get(name) {
                out.push_str(&text[last..i]);
                out.push_str(v);
                last = j;
            }
            i = j;
            continue;
        }
        i += 1;
    }
    out.push_str(&text[last..]);
    out
}

fn split_lines(text: &str) -> Vec<&str> {
    // str::lines splits on \n and \r\n; Python's splitlines also splits on a lone \r
    let mut out = Vec::new();
    for l in text.split('\n') {
        let l = l.strip_suffix('\r').unwrap_or(l);
        for part in l.split('\r') {
            out.push(part);
        }
    }
    if text.ends_with('\n') {
        out.pop();
    }
    out
}

/// `#include "file"`: the quoted path.
fn match_include(line: &str) -> Option<&str> {
    let t = line.trim_start();
    let rest = t.strip_prefix("#include")?;
    if !rest.starts_with(|c: char| c.is_whitespace()) {
        return None;
    }
    let rest = rest.trim();
    let inner = rest.strip_prefix('"')?.strip_suffix('"')?;
    if inner.is_empty() || inner.contains('"') {
        return None;
    }
    Some(inner)
}

/// `#define $name value`: (name, value).
fn match_define(line: &str) -> Option<(&str, &str)> {
    let t = line.trim_start();
    let rest = t.strip_prefix("#define")?;
    if !rest.starts_with(|c: char| c.is_whitespace()) {
        return None;
    }
    let rest = rest.trim_start().strip_prefix('$')?;
    let b = rest.as_bytes();
    let mut j = 0;
    while j < b.len() && is_name(b[j]) {
        j += 1;
    }
    if j == 0 || j >= b.len() || !(b[j] as char).is_whitespace() {
        return None;
    }
    let value = rest[j..].trim();
    if value.is_empty() {
        return None;
    }
    Some((&rest[..j], value))
}

pub fn dirname(path: &str) -> &str {
    match path.rfind(['/', '\\']) {
        Some(0) => "/",
        Some(i) => &path[..i],
        None => "",
    }
}

pub fn basename(path: &str) -> &str {
    match path.rfind(['/', '\\']) {
        Some(i) => &path[i + 1..],
        None => path,
    }
}

fn is_absolute(p: &str) -> bool {
    p.starts_with('/') || p.starts_with('\\') || (p.len() > 2 && p.as_bytes()[1] == b':' && p.as_bytes()[0].is_ascii_alphabetic())
}

/// `base / rel`, or `rel` when it is absolute.
pub fn join(base: &str, rel: &str) -> String {
    if is_absolute(rel) || base.is_empty() {
        return rel.to_string();
    }
    if base.ends_with('/') {
        format!("{base}{rel}")
    } else {
        format!("{base}/{rel}")
    }
}

/// Every line of the patch with `#include` and `#define` resolved, in file order.
pub fn read_lines(src: &mut dyn TextSource, path: &str, text: Option<String>) -> Vec<String> {
    let mut macros = HashMap::new();
    let mut seen = HashSet::new();
    let mut out = Vec::new();
    read_lines_into(src, path, text, &mut macros, &mut seen, 0, &mut out);
    out
}

fn read_lines_into(
    src: &mut dyn TextSource,
    path: &str,
    text: Option<String>,
    macros: &mut HashMap<String, String>,
    seen: &mut HashSet<String>,
    depth: usize,
    out: &mut Vec<String>,
) {
    if depth > 8 {
        return;
    }
    let text = match text.or_else(|| src.read_text(path)) {
        Some(t) => t,
        None => return,
    };
    let key = src.canonical(path);
    if !seen.insert(key) {
        return;
    }
    let stripped = strip_comments(&text);
    for line in split_lines(&stripped) {
        if let Some(inc) = match_include(line) {
            let inc_path = join(dirname(path), &subst(inc, macros).replace('\\', "/"));
            read_lines_into(src, &inc_path, None, macros, seen, depth + 1, out);
            continue;
        }
        if let Some((name, value)) = match_define(line) {
            let v = subst(value, macros);
            macros.insert(name.to_string(), v);
            continue;
        }
        out.push(subst(line, macros));
    }
}

/// [(header, opcode text)] in file order.
pub fn segments(lines: &[String]) -> Vec<(String, String)> {
    let mut segs = Vec::new();
    let mut header: Option<String> = None;
    let mut buf: Vec<String> = Vec::new();
    for line in lines {
        let b = line.as_bytes();
        let mut pos = 0usize;
        let mut i = 0usize;
        while i < b.len() {
            if b[i] == b'<' {
                // <\s*([A-Za-z0-9_]+)\s*>
                let mut j = i + 1;
                while j < b.len() && (b[j] as char).is_whitespace() {
                    j += 1;
                }
                let ns = j;
                while j < b.len() && is_name(b[j]) {
                    j += 1;
                }
                let ne = j;
                while j < b.len() && (b[j] as char).is_whitespace() {
                    j += 1;
                }
                if ne > ns && j < b.len() && b[j] == b'>' {
                    buf.push(line[pos..i].to_string());
                    if let Some(h) = header.take() {
                        segs.push((h, buf.join(" ")));
                    }
                    header = Some(line[ns..ne].to_ascii_lowercase());
                    buf.clear();
                    pos = j + 1;
                    i = j + 1;
                    continue;
                }
            }
            i += 1;
        }
        buf.push(line[pos..].to_string());
    }
    if let Some(h) = header {
        segs.push((h, buf.join(" ")));
    }
    segs
}

/// [(opcode, value)] from one section's text. A value runs to the next `name=` token; surrounding quotes removed.
pub fn ops(text: &str) -> Vec<(String, String)> {
    let b = text.as_bytes();
    // (start of the name, end of the name, end of the `=`)
    let mut ms: Vec<(usize, usize, usize)> = Vec::new();
    let mut i = 0usize;
    while i < b.len() {
        if is_ident_start(b[i]) {
            let mut j = i + 1;
            while j < b.len() && is_ident(b[j]) {
                j += 1;
            }
            let ne = j;
            while j < b.len() && (b[j] as char).is_whitespace() {
                j += 1;
            }
            if j < b.len() && b[j] == b'=' {
                ms.push((i, ne, j + 1));
                i = j + 1;
                continue;
            }
        }
        i += 1;
    }
    let mut out = Vec::with_capacity(ms.len());
    for (k, &(s, ne, e)) in ms.iter().enumerate() {
        let end = if k + 1 < ms.len() { ms[k + 1].0 } else { text.len() };
        let mut raw = text[e..end].trim();
        if raw.len() >= 2 && raw.starts_with('"') && raw.ends_with('"') {
            raw = &raw[1..raw.len() - 1];
        }
        out.push((text[s..ne].to_ascii_lowercase(), raw.to_string()));
    }
    out
}

/// Python's `float(str)`: surrounding whitespace allowed, `inf` / `nan` accepted.
pub fn py_float(s: &str) -> Option<f64> {
    let t = s.trim();
    if t.is_empty() {
        return None;
    }
    let t2 = t.replace('_', "");
    t2.parse::<f64>().ok()
}

/// Python's `round` (half to even).
pub fn py_round(x: f64) -> f64 {
    x.round_ties_even()
}

/// A MIDI key from a number or a note name (c4 = 60, c#4 = 61, bb3 = 58); `default` when absent or unreadable.
pub fn pitch(value: Option<&str>, default: Option<i32>) -> Option<i32> {
    let v = match value {
        Some(v) => v.trim(),
        None => return default,
    };
    let b = v.as_bytes();
    if !b.is_empty() && matches!(b[0].to_ascii_lowercase(), b'a'..=b'g') {
        let base = match b[0].to_ascii_lowercase() {
            b'c' => 0,
            b'd' => 2,
            b'e' => 4,
            b'f' => 5,
            b'g' => 7,
            b'a' => 9,
            _ => 11,
        };
        let mut k = 1;
        let mut acc = 0;
        if k < b.len() && (b[k] == b'#' || b[k] == b'b') {
            acc = if b[k] == b'#' { 1 } else { -1 };
            k += 1;
        }
        let oct = &v[k..];
        let ob = oct.as_bytes();
        let digits_ok = !ob.is_empty()
            && (ob[0] == b'-' && ob.len() > 1 && ob[1..].iter().all(|c| c.is_ascii_digit())
                || ob.iter().all(|c| c.is_ascii_digit()));
        if digits_ok {
            if let Ok(o) = oct.parse::<i32>() {
                return Some(base + acc + (o + 1) * 12);
            }
        }
    }
    match py_float(v) {
        Some(f) if f.is_finite() => Some(py_round(f) as i32),
        _ => default,
    }
}

fn num(raw: &HashMap<String, String>, key: &str, default: f64) -> f64 {
    raw.get(key).and_then(|v| py_float(v)).unwrap_or(default)
}

fn int_num(raw: &HashMap<String, String>, key: &str, default: f64) -> i64 {
    let v = num(raw, key, default);
    if v.is_finite() {
        v.trunc() as i64
    } else {
        default as i64
    }
}

fn nonzero(v: i64) -> Option<i64> {
    if v == 0 {
        None
    } else {
        Some(v)
    }
}

fn time(raw: &HashMap<String, String>, key: &str, default: f64) -> Time {
    let v = raw.get(key).map(|s| s.trim()).unwrap_or("");
    if v.is_empty() {
        return Time::Sec(default);
    }
    if let Some(p) = v.strip_suffix('%') {
        return match py_float(p) {
            Some(f) => Time::Pct(f / 100.0),
            None => Time::Sec(default),
        };
    }
    match py_float(v) {
        Some(f) => Time::Sec(f),
        None => Time::Sec(default),
    }
}

fn sample_path(value: Option<&String>, base: &str) -> Option<String> {
    let v = value?;
    let p = v.trim().replace('\\', "/");
    if p.is_empty() || p.contains('$') {
        return None; // an unexpanded macro: the region cannot be played
    }
    Some(join(base, &p))
}

fn cc_ops(raw: &HashMap<String, String>) -> HashMap<String, BTreeMap<u32, f64>> {
    const KINDS: [&str; 86] = [
        "xfin_locc", "xfin_hicc", "xfout_locc", "xfout_hicc", "locc", "hicc", "cutoff2_oncc", "cutoff2_cc",
        "resonance2_oncc", "cutoff_oncc", "cutoff_cc", "resonance_oncc", "gain_oncc", "gain_cc", "volume_oncc",
        "amplitude_oncc", "amplitude_cc", "pan_oncc", "position_oncc", "width_oncc",
        "ampeg_delay_oncc", "ampeg_attack_oncc", "ampeg_hold_oncc", "ampeg_decay_oncc", "ampeg_sustain_oncc",
        "ampeg_release_oncc", "ampeg_start_oncc", "fileg_delay_oncc", "fileg_attack_oncc", "fileg_hold_oncc",
        "fileg_decay_oncc", "fileg_sustain_oncc", "fileg_release_oncc", "fileg_start_oncc", "fileg_depth_oncc",
        "pitcheg_delay_oncc", "pitcheg_attack_oncc", "pitcheg_hold_oncc", "pitcheg_decay_oncc", "pitcheg_sustain_oncc",
        "pitcheg_release_oncc", "pitcheg_start_oncc", "pitcheg_depth_oncc",
        // A4: v1 LFOs (freqcc/depthcc and the oncc aliases) and the EQ bands' controller terms
        "amplfo_freqcc", "amplfo_depthcc", "amplfo_freq_oncc", "amplfo_depth_oncc",
        "fillfo_freqcc", "fillfo_depthcc", "fillfo_freq_oncc", "fillfo_depth_oncc",
        "pitchlfo_freqcc", "pitchlfo_depthcc", "pitchlfo_freq_oncc", "pitchlfo_depth_oncc",
        "eq1_freqcc", "eq1_freq_oncc", "eq1_gaincc", "eq1_gain_oncc", "eq1_bwcc", "eq1_bw_oncc",
        "eq2_freqcc", "eq2_freq_oncc", "eq2_gaincc", "eq2_gain_oncc", "eq2_bwcc", "eq2_bw_oncc",
        "eq3_freqcc", "eq3_freq_oncc", "eq3_gaincc", "eq3_gain_oncc", "eq3_bwcc", "eq3_bw_oncc",
        // A5: region delay/offset CC terms and CC-trigger / high-definition ranges
        "delay_oncc", "offset_oncc", "on_locc", "on_hicc", "lohdcc", "hihdcc",
        "curvecc", "set_cc", "set_hdcc", "smoothcc", "stepcc", "pitch_oncc", "tune_oncc",
    ];
    let mut out: HashMap<String, BTreeMap<u32, f64>> = HashMap::new();
    for (k, v) in raw {
        for kind in KINDS {
            if let Some(n) = k.strip_prefix(kind) {
                if !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()) {
                    if let (Ok(num), Some(val)) = (n.parse::<u32>(), py_float(v)) {
                        out.entry(kind.to_string()).or_default().insert(num, val);
                    }
                }
                break;
            }
        }
    }
    out
}

/// A4 v1 LFO (`amplfo_*`, `fillfo_*`, `pitchlfo_*`): freq/delay/fade/wave + depth with its `_ccN`/`_onccN`
/// terms (the two aliases summed). Wave defaults to sine in SFZ v1 (0 sine, 1 triangle, 2 square, 3 saw).
/// `_depthchanaft` and the poly/channel-aftertouch forms are not read (no aftertouch in our events), they report
/// as unread by leaving them out of `READ_OPCODES`.
fn v1_lfo(pp: &str, cc: &mut HashMap<String, BTreeMap<u32, f64>>, raw: &HashMap<String, String>) -> (LfoSpec, f64, BTreeMap<u32, f64>) {
    let mut spec = LfoSpec::default();
    spec.wave = num(raw, &format!("{pp}_wave"), 0.0) as i32;
    spec.freq = num(raw, &format!("{pp}_freq"), 0.0);
    spec.delay = num(raw, &format!("{pp}_delay"), 0.0);
    spec.fade = num(raw, &format!("{pp}_fade"), 0.0);
    let mut fcc = cc.remove(&format!("{pp}_freqcc")).unwrap_or_default();
    fcc.extend(cc.remove(&format!("{pp}_freq_oncc")).unwrap_or_default());
    spec.freq_cc = fcc;
    let mut dcc = cc.remove(&format!("{pp}_depthcc")).unwrap_or_default();
    dcc.extend(cc.remove(&format!("{pp}_depth_oncc")).unwrap_or_default());
    (spec, num(raw, &format!("{pp}_depth"), 0.0), dcc)
}

/// One region's opcodes as typed values, with the format defaults applied.
pub fn region(raw: &HashMap<String, String>, base: &str) -> Region {
    let g = |k: &str| raw.get(k).map(|s| s.as_str());
    let key = pitch(g("key"), None);
    let lokey = pitch(g("lokey"), Some(key.unwrap_or(0))).unwrap_or(0);
    let hikey = pitch(g("hikey"), Some(key.unwrap_or(127))).unwrap_or(127);
    let center = pitch(g("pitch_keycenter"), Some(key.unwrap_or(60))).unwrap_or(60);
    let loop_mode = g("loop_mode").map(|s| s.trim().to_ascii_lowercase());
    let mut cc = cc_ops(raw);
    // A4 SFZ v1 LFOs (taken before the `take` closure below so it can own `cc`)
    let (amplfo, amplfo_depth, amplfo_depth_cc) = v1_lfo("amplfo", &mut cc, raw);
    let (fillfo, fillfo_depth, fillfo_depth_cc) = v1_lfo("fillfo", &mut cc, raw);
    let (pitchlfo, pitchlfo_depth, pitchlfo_depth_cc) = v1_lfo("pitchlfo", &mut cc, raw);
    let mut take = |k: &str| cc.remove(k).unwrap_or_default();
    // A4 SFZ v2 LFOs: lfo<digits>_<body>, where body is a shape opcode (`freq`, `wave2`, ...) or a
    // target (`pitch`, `cutoff`, `eq1gain`, ...), plain (depth) or `<target>_oncc<cc>`
    const T: &[&str] = &["pitch", "volume", "amplitude", "pan", "width", "cutoff", "cutoff2", "resonance",
        "resonance2", "eq1gain", "eq1freq", "eq1bw", "eq2gain", "eq2freq", "eq2bw", "eq3gain", "eq3freq",
        "eq3bw"];
    let mut lfos: BTreeMap<u32, LfoSpec> = BTreeMap::new();
    let mut lfo_targets: BTreeMap<u32, BTreeMap<String, LfoTarget>> = BTreeMap::new();
    for (k, v) in raw.iter() {
        let Some(rest) = k.strip_prefix("lfo") else { continue };
        let n = rest.bytes().take_while(|c| c.is_ascii_digit()).count();
        if n == 0 || rest.as_bytes().get(n) != Some(&b'_') {
            continue;
        }
        let Ok(ln) = rest[..n].parse::<u32>() else { continue };
        let Some(val) = py_float(v) else { continue };
        let body = &rest[n + 1..];
        // shape opcodes
        match body {
            "freq" => { lfos.entry(ln).or_default().freq = val; continue; }
            "delay" => { lfos.entry(ln).or_default().delay = val; continue; }
            "fade" => { lfos.entry(ln).or_default().fade = val; continue; }
            "phase" => { lfos.entry(ln).or_default().phase = val; continue; }
            "count" => { lfos.entry(ln).or_default().count = val; continue; }
            "wave" => { lfos.entry(ln).or_default().wave = val as i32; continue; }
            "offset" => { lfos.entry(ln).or_default().offset = val; continue; }
            "scale" => { lfos.entry(ln).or_default().scale = val; continue; }
            "wave2" => { lfos.entry(ln).or_default().wave2 = val as i32; continue; }
            "ratio2" => { lfos.entry(ln).or_default().ratio2 = val; continue; }
            "scale2" => { lfos.entry(ln).or_default().scale2 = val; continue; }
            "offset2" => { lfos.entry(ln).or_default().offset2 = val; continue; }
            "ratio" => continue, // main-wave ratio is 1 in this engine (it only weights sub-waves)
            _ => {}
        }
        // `<target>` or `<target>_oncc<cc>`, and the LFO's own `<param>_oncc<cc>` (freq/delay/fade/phase)
        let (base, oncc) = match body.rfind("_oncc") {
            Some(i) if !body[i + 5..].is_empty() && body[i + 5..].bytes().all(|c| c.is_ascii_digit()) => {
                (&body[..i], Some(body[i + 5..].parse::<u32>().unwrap_or(0)))
            }
            _ => (body, None),
        };
        if let Some(ccn) = oncc {
            match base {
                "freq" => { lfos.entry(ln).or_default().freq_cc.insert(ccn, val); continue; }
                "delay" => { lfos.entry(ln).or_default().delay_cc.insert(ccn, val); continue; }
                "fade" => { lfos.entry(ln).or_default().fade_cc.insert(ccn, val); continue; }
                "phase" => { lfos.entry(ln).or_default().phase_cc.insert(ccn, val); continue; }
                _ => {}
            }
        }
        if T.contains(&base) {
            let tgt = lfo_targets.entry(ln).or_default().entry(base.to_string()).or_default();
            match oncc {
                Some(ccn) => { tgt.oncc.insert(ccn, val); }
                None => { tgt.depth = val; }
            }
        }
        // anything else (smoothcc/stepcc/curvecc/steps/flex-style `<body>`) stays unread by the report
    }
    // A4 EQ bands (sfizz defaults: 50/500/5000 Hz, one octave, peak)
    let mut eq = [EqBand::default(), EqBand::default(), EqBand::default()];
    for (i, &bb) in ["eq1", "eq2", "eq3"].iter().enumerate() {
        let mut fcc = take(&format!("{bb}_freqcc"));
        fcc.extend(take(&format!("{bb}_freq_oncc")));
        let mut gcc = take(&format!("{bb}_gaincc"));
        gcc.extend(take(&format!("{bb}_gain_oncc")));
        let mut bcc = take(&format!("{bb}_bwcc"));
        bcc.extend(take(&format!("{bb}_bw_oncc")));
        eq[i] = EqBand {
            freq: num(raw, &format!("{bb}_freq"), [50.0, 500.0, 5000.0][i]),
            bw: num(raw, &format!("{bb}_bw"), 1.0),
            gain: num(raw, &format!("{bb}_gain"), 0.0),
            typ: g(&format!("{bb}_type")).unwrap_or("peak").trim().to_ascii_lowercase(),
            vel2freq: num(raw, &format!("{bb}_vel2freq"), 0.0),
            vel2gain: num(raw, &format!("{bb}_vel2gain"), 0.0),
            freq_cc: fcc,
            gain_cc: gcc,
            bw_cc: bcc,
        };
    }
    // A5: per-controller delay/offset terms, CC-trigger ranges and high-definition ranges
    let delay_cc = take("delay_oncc");
    let offset_cc = take("offset_oncc");
    let on_locc = take("on_locc");
    let on_hicc = take("on_hicc");
    let lohdcc = take("lohdcc");
    let hihdcc = take("hihdcc");
    let lower = |k: &str, d: &str| g(k).unwrap_or(d).trim().to_ascii_lowercase();
    Region {
        lorand: num(raw, "lorand", 0.0),
        hirand: num(raw, "hirand", 1.0),
        locc: take("locc"),
        hicc: take("hicc"),
        xfin_locc: take("xfin_locc"),
        xfin_hicc: take("xfin_hicc"),
        xfout_locc: take("xfout_locc"),
        xfout_hicc: take("xfout_hicc"),
        xfin_lovel: num(raw, "xfin_lovel", 0.0),
        xfin_hivel: num(raw, "xfin_hivel", 0.0),
        xfout_lovel: num(raw, "xfout_lovel", 127.0),
        xfout_hivel: num(raw, "xfout_hivel", 127.0),
        xf_velcurve_power: lower("xf_velcurve", "power") == "power",
        xf_cccurve_power: lower("xf_cccurve", "power") == "power",
        sw_default: pitch(g("sw_default"), None),
        sample: sample_path(raw.get("sample"), base),
        lokey: lokey.min(hikey),
        hikey: lokey.max(hikey),
        lovel: int_num(raw, "lovel", 0.0) as i32,
        hivel: int_num(raw, "hivel", 127.0) as i32,
        pitch_keycenter: center,
        pitch_keytrack: num(raw, "pitch_keytrack", 100.0),
        tune: num(raw, "tune", 0.0),
        transpose: num(raw, "transpose", 0.0),
        offset: int_num(raw, "offset", 0.0),
        end: nonzero(int_num(raw, "end", 0.0)),
        loop_mode,
        loop_start: int_num(raw, "loop_start", 0.0),
        loop_end: int_num(raw, "loop_end", 0.0),
        volume: num(raw, "volume", 0.0),
        global_volume: num(raw, "global_volume", 0.0),
        master_volume: num(raw, "master_volume", 0.0),
        group_volume: num(raw, "group_volume", 0.0),
        global_amplitude: num(raw, "global_amplitude", 100.0),
        master_amplitude: num(raw, "master_amplitude", 100.0),
        group_amplitude: num(raw, "group_amplitude", 100.0),
        amp_keytrack: num(raw, "amp_keytrack", 0.0),
        amp_keycenter: num(raw, "amp_keycenter", 60.0),
        amp_velcurve: raw
            .iter()
            .filter_map(|(k, v)| {
                let n = k.strip_prefix("amp_velcurve_")?;
                if n.is_empty() || !n.bytes().all(|c| c.is_ascii_digit()) {
                    return None;
                }
                Some((n.parse::<i32>().ok()?, py_float(v)?))
            })
            .collect(),
        amp_random: num(raw, "amp_random", 0.0),
        pan_random: num(raw, "pan_random", 0.0),
        pan_veltrack: num(raw, "pan_veltrack", 0.0),
        pan_keytrack: num(raw, "pan_keytrack", 0.0),
        pan_keycenter: num(raw, "pan_keycenter", 60.0),
        position: num(raw, "position", 0.0),
        width: num(raw, "width", 100.0),
        gain_cc: {
            let mut m = take("gain_oncc");
            m.extend(take("gain_cc"));
            m.extend(take("volume_oncc"));
            m
        },
        amplitude_cc: {
            let mut m = take("amplitude_oncc");
            m.extend(take("amplitude_cc"));
            m
        },
        pan_cc: {
            let mut m = take("pan_oncc");
            m.extend(take("position_oncc"));
            m
        },
        width_cc: take("width_oncc"),
        amplitude: num(raw, "amplitude", 100.0),
        amp_veltrack: num(raw, "amp_veltrack", 100.0),
        pan: num(raw, "pan", 0.0),
        delay: time(raw, "ampeg_delay", 0.0),
        hold: time(raw, "ampeg_hold", 0.0),
        attack: time(raw, "ampeg_attack", 0.0),
        decay: time(raw, "ampeg_decay", 0.0),
        sustain: num(raw, "ampeg_sustain", 100.0),
        release: time(raw, "ampeg_release", 0.0),
        vel2attack: num(raw, "ampeg_vel2attack", 0.0),
        vel2release: num(raw, "ampeg_vel2release", 0.0),
        ampeg_start: num(raw, "ampeg_start", 0.0),
        ampeg_dynamic: num(raw, "ampeg_dynamic", 0.0) != 0.0,
        ampeg_attack_shape: num(raw, "ampeg_attack_shape", 0.0),
        ampeg_decay_shape: num(raw, "ampeg_decay_shape", 0.0),
        ampeg_release_shape: num(raw, "ampeg_release_shape", 0.0),
        ampeg_vel2delay: num(raw, "ampeg_vel2delay", 0.0),
        ampeg_vel2hold: num(raw, "ampeg_vel2hold", 0.0),
        ampeg_vel2decay: num(raw, "ampeg_vel2decay", 0.0),
        ampeg_vel2sustain: num(raw, "ampeg_vel2sustain", 0.0),
        ampeg_delay_oncc: take("ampeg_delay_oncc"),
        ampeg_attack_oncc: take("ampeg_attack_oncc"),
        ampeg_hold_oncc: take("ampeg_hold_oncc"),
        ampeg_decay_oncc: take("ampeg_decay_oncc"),
        ampeg_sustain_oncc: take("ampeg_sustain_oncc"),
        ampeg_release_oncc: take("ampeg_release_oncc"),
        ampeg_start_oncc: take("ampeg_start_oncc"),
        fileg_delay: time(raw, "fileg_delay", 0.0),
        fileg_start: num(raw, "fileg_start", 0.0),
        fileg_attack: time(raw, "fileg_attack", 0.0),
        fileg_hold: time(raw, "fileg_hold", 0.0),
        fileg_decay: time(raw, "fileg_decay", 0.0),
        fileg_sustain: num(raw, "fileg_sustain", 0.0),
        fileg_release: time(raw, "fileg_release", 0.0),
        fileg_depth: num(raw, "fileg_depth", 0.0),
        fileg_dynamic: num(raw, "fileg_dynamic", 0.0) != 0.0,
        fileg_attack_shape: num(raw, "fileg_attack_shape", 0.0),
        fileg_decay_shape: num(raw, "fileg_decay_shape", 0.0),
        fileg_release_shape: num(raw, "fileg_release_shape", 0.0),
        fileg_vel2delay: num(raw, "fileg_vel2delay", 0.0),
        fileg_vel2attack: num(raw, "fileg_vel2attack", 0.0),
        fileg_vel2hold: num(raw, "fileg_vel2hold", 0.0),
        fileg_vel2decay: num(raw, "fileg_vel2decay", 0.0),
        fileg_vel2sustain: num(raw, "fileg_vel2sustain", 0.0),
        fileg_vel2release: num(raw, "fileg_vel2release", 0.0),
        fileg_vel2depth: num(raw, "fileg_vel2depth", 0.0),
        fileg_delay_oncc: take("fileg_delay_oncc"),
        fileg_attack_oncc: take("fileg_attack_oncc"),
        fileg_hold_oncc: take("fileg_hold_oncc"),
        fileg_decay_oncc: take("fileg_decay_oncc"),
        fileg_sustain_oncc: take("fileg_sustain_oncc"),
        fileg_release_oncc: take("fileg_release_oncc"),
        fileg_start_oncc: take("fileg_start_oncc"),
        fileg_depth_oncc: take("fileg_depth_oncc"),
        pitcheg_delay: time(raw, "pitcheg_delay", 0.0),
        pitcheg_start: num(raw, "pitcheg_start", 0.0),
        pitcheg_attack: time(raw, "pitcheg_attack", 0.0),
        pitcheg_hold: time(raw, "pitcheg_hold", 0.0),
        pitcheg_decay: time(raw, "pitcheg_decay", 0.0),
        pitcheg_sustain: num(raw, "pitcheg_sustain", 0.0),
        pitcheg_release: time(raw, "pitcheg_release", 0.0),
        pitcheg_depth: num(raw, "pitcheg_depth", 0.0),
        pitcheg_dynamic: num(raw, "pitcheg_dynamic", 0.0) != 0.0,
        pitcheg_attack_shape: num(raw, "pitcheg_attack_shape", 0.0),
        pitcheg_decay_shape: num(raw, "pitcheg_decay_shape", 0.0),
        pitcheg_release_shape: num(raw, "pitcheg_release_shape", 0.0),
        pitcheg_vel2delay: num(raw, "pitcheg_vel2delay", 0.0),
        pitcheg_vel2attack: num(raw, "pitcheg_vel2attack", 0.0),
        pitcheg_vel2hold: num(raw, "pitcheg_vel2hold", 0.0),
        pitcheg_vel2decay: num(raw, "pitcheg_vel2decay", 0.0),
        pitcheg_vel2sustain: num(raw, "pitcheg_vel2sustain", 0.0),
        pitcheg_vel2release: num(raw, "pitcheg_vel2release", 0.0),
        pitcheg_vel2depth: num(raw, "pitcheg_vel2depth", 0.0),
        pitcheg_delay_oncc: take("pitcheg_delay_oncc"),
        pitcheg_attack_oncc: take("pitcheg_attack_oncc"),
        pitcheg_hold_oncc: take("pitcheg_hold_oncc"),
        pitcheg_decay_oncc: take("pitcheg_decay_oncc"),
        pitcheg_sustain_oncc: take("pitcheg_sustain_oncc"),
        pitcheg_release_oncc: take("pitcheg_release_oncc"),
        pitcheg_start_oncc: take("pitcheg_start_oncc"),
        pitcheg_depth_oncc: take("pitcheg_depth_oncc"),
        amplfo,
        amplfo_depth,
        amplfo_depth_cc,
        fillfo,
        fillfo_depth,
        fillfo_depth_cc,
        pitchlfo,
        pitchlfo_depth,
        pitchlfo_depth_cc,
        lfos,
        lfo_targets,
        eq,
        fil_type: lower("fil_type", "lpf_2p"),
        cutoff: num(raw, "cutoff", 0.0),
        resonance: num(raw, "resonance", 0.0),
        fil_keytrack: num(raw, "fil_keytrack", 0.0),
        fil_veltrack: num(raw, "fil_veltrack", 0.0),
        fil_keycenter: num(raw, "fil_keycenter", 60.0),
        fil_random: num(raw, "fil_random", 0.0),
        fil_gain: num(raw, "fil_gain", 0.0),
        cutoff_cc: {
            let mut m = take("cutoff_oncc");
            m.extend(take("cutoff_cc"));
            m
        },
        resonance_cc: take("resonance_oncc"),
        fil2_type: lower("fil2_type", ""),
        cutoff2: num(raw, "cutoff2", 0.0),
        resonance2: num(raw, "resonance2", 0.0),
        fil2_keytrack: num(raw, "fil2_keytrack", 0.0),
        fil2_keycenter: num(raw, "fil2_keycenter", 60.0),
        fil2_veltrack: num(raw, "fil2_veltrack", 0.0),
        fil2_random: num(raw, "fil2_random", 0.0),
        fil2_gain: num(raw, "fil2_gain", 0.0),
        cutoff2_cc: {
            let mut m = take("cutoff2_oncc");
            m.extend(take("cutoff2_cc"));
            m
        },
        resonance2_cc: take("resonance2_oncc"),
        group: nonzero(int_num(raw, "group", 0.0)),
        off_group: nonzero(int_num(raw, "off_group", 0.0)),
        off_time: num(raw, "off_time", 0.006),
        seq_length: nonzero(int_num(raw, "seq_length", 0.0)),
        seq_position: nonzero(int_num(raw, "seq_position", 0.0)),
        sw_last: pitch(g("sw_last"), None),
        sw_lokey: pitch(g("sw_lokey"), None),
        sw_hikey: pitch(g("sw_hikey"), None),
        trigger: lower("trigger", "attack"),
        rt_decay: num(raw, "rt_decay", 0.0),
        reverse: lower("direction", "") == "reverse",
        off_by: nonzero(int_num(raw, "off_by", 0.0)).or_else(|| nonzero(int_num(raw, "off_group", 0.0))),
        off_group_alias: raw.contains_key("off_group") && !raw.contains_key("off_by"),
        off_mode: lower("off_mode", "fast"),
        off_shape: num(raw, "off_shape", 0.0),
        sw_up: pitch(g("sw_up"), None).filter(|&k| k >= 0),
        sw_down: pitch(g("sw_down"), None).filter(|&k| k >= 0),
        sw_previous: pitch(g("sw_previous"), None),
        sw_vel: lower("sw_vel", "current"),
        sw_lolast: pitch(g("sw_lolast"), None),
        sw_hilast: pitch(g("sw_hilast"), None),
        count: int_num(raw, "count", 0.0),
        region_delay: num(raw, "delay", 0.0),
        delay_random: num(raw, "delay_random", 0.0),
        delay_cc,
        offset_random: int_num(raw, "offset_random", 0.0),
        offset_cc,
        loop_crossfade: num(raw, "loop_crossfade", 0.0),
        region_polyphony: int_num(raw, "polyphony", 0.0),
        note_polyphony: int_num(raw, "note_polyphony", 0.0),
        note_selfmask: lower("note_selfmask", "on") != "off",
        sustain_cc: int_num(raw, "sustain_cc", 64.0),
        sustain_sw: lower("sustain_sw", "on") != "off",
        sustain_lo: num(raw, "sustain_lo", 0.5),
        on_locc,
        on_hicc,
        lohdcc,
        hihdcc,
        lobend: num(raw, "lobend", -8192.0),
        hibend: num(raw, "hibend", 8192.0),
        lochan: int_num(raw, "lochan", 1.0),
        hichan: int_num(raw, "hichan", 16.0),
        lobpm: num(raw, "lobpm", 0.0),
        hibpm: num(raw, "hibpm", 500.0),
        loprog: int_num(raw, "loprog", 0.0),
        hiprog: int_num(raw, "hiprog", 127.0),
        pitch_veltrack: num(raw, "pitch_veltrack", 0.0),
        pitch_random: num(raw, "pitch_random", 0.0),
        pitch_oncc: take("pitch_oncc"),
        tune_oncc: take("tune_oncc"),
        bend_up: num(raw, "bend_up", 0.0),
        bend_down: num(raw, "bend_down", 0.0),
        bend_step: num(raw, "bend_step", 0.0),
        group_tune: num(raw, "group_tune", 0.0),
        master_tune: num(raw, "master_tune", 0.0),
        global_tune: num(raw, "global_tune", 0.0),
        note_offset: int_num(raw, "note_offset", 0.0),
        octave_offset: int_num(raw, "octave_offset", 0.0),
        rt_dead: num(raw, "rt_dead", 0.0),
        smoothcc: take("smoothcc"),
        stepcc: take("stepcc"),
        curvecc: take("curvecc"),
        set_cc: {
            let mut m = take("set_cc");
            m.extend(take("set_hdcc"));
            m
        },
        sw_label: g("sw_label").unwrap_or("").to_string(),
        group_label: g("group_label").unwrap_or("").to_string(),
        master_label: g("master_label").unwrap_or("").to_string(),
        label_cc: raw.iter().filter_map(|(k,v)| {
            let n = k.strip_prefix("label_cc")?;
            if n.is_empty() || !n.bytes().all(|c| c.is_ascii_digit()) { return None; }
            Some((n.parse::<u32>().ok()?, v.clone()))
        }).collect(),
        label_key: raw.iter().filter_map(|(k,v)| {
            let n = k.strip_prefix("label_key")?;
            if n.is_empty() || !n.bytes().all(|c| c.is_ascii_digit()) { return None; }
            Some((n.parse::<i32>().ok()?, v.clone()))
        }).collect(),
        amp_velcurve_curve: raw.get("amp_velcurve").and_then(|v| py_float(v)).map(|f| f as i32),
    }
}

/// Parse a patch. `text` is the file's text when the caller already has it (the browser); otherwise it is read
/// through `src`. Errors say what to fix.
pub fn parse(src: &mut dyn TextSource, path: &str, text: Option<String>) -> Result<Patch, String> {
    let lines = read_lines(src, path, text);
    if lines.is_empty() {
        return Err(format!("{} is empty or unreadable", basename(path)));
    }
    let dir = dirname(path).to_string();
    let mut base = dir.clone();
    let mut control: Vec<(String, String)> = Vec::new();
    let (mut glob, mut master, mut group): (HashMap<String, String>, HashMap<String, String>, HashMap<String, String>) =
        (HashMap::new(), HashMap::new(), HashMap::new());
    let mut regions = Vec::new();
    let mut unread: BTreeMap<String, usize> = BTreeMap::new();
    // A6: collect <curve> headers first
    let mut curves: BTreeMap<i32, BTreeMap<i32, f64>> = BTreeMap::new();
    for (header, text) in segments(&lines) {
        if header != "curve" { continue; }
        let o = ops(&text);
        if o.is_empty() { continue; }
        let ci: Option<i32> = o.iter().find(|(k,_)| k == "curve_index" || k == "index")
            .and_then(|(_,v)| py_float(v)).map(|f| f as i32);
        if ci.is_none() { continue; }
        let ci = ci.unwrap();
        let mut pts: BTreeMap<i32, f64> = BTreeMap::new();
        for (k, v) in &o {
            if k.starts_with('v') && k[1..].bytes().all(|c| c.is_ascii_digit()) && !k[1..].is_empty() {
                if let Some(fv) = py_float(v) {
                    if let Ok(n) = k[1..].parse::<i32>() {
                        pts.insert(n, fv);
                    }
                }
            }
        }
        curves.insert(ci, pts);
    }
    for (header, text) in segments(&lines) {
        let o = ops(&text);
        if o.is_empty() {
            continue;
        }
        match header.as_str() {
            "control" => {
                for (k, v) in o {
                    if let Some(slot) = control.iter_mut().find(|(ck, _)| *ck == k) {
                        slot.1 = v;
                    } else {
                        control.push((k, v));
                    }
                }
                if let Some((_, dp)) = control.iter().find(|(k, _)| k == "default_path") {
                    if !dp.is_empty() {
                        base = join(&dir, &dp.trim().replace('\\', "/"));
                    }
                }
            }
            "global" => {
                glob.extend(o);
                master.clear();
                group.clear();
            }
            "master" => {
                master.extend(o);
                group.clear();
            }
            "group" => {
                group.clear();
                group.extend(o);
            }
            "region" => {
                let mut raw = glob.clone();
                raw.extend(master.iter().map(|(k, v)| (k.clone(), v.clone())));
                raw.extend(group.iter().map(|(k, v)| (k.clone(), v.clone())));
                raw.extend(o);
                for k in raw.keys() {
                    let name = unread_opcode(k);
                    if READ_OPCODES.contains(&name.as_str()) {
                        continue;
                    }
                    *unread.entry(name).or_default() += 1;
                }
                let mut reg = region(&raw, &base);
                // A6: resolve amp_velcurve curve index
                if let Some(ci) = reg.amp_velcurve_curve {
                    if let Some(pts) = curves.get(&ci) {
                        if reg.amp_velcurve.is_empty() {
                            for (k, v) in pts {
                                reg.amp_velcurve.insert(*k as i32, *v);
                            }
                        }
                    }
                }
                // an unknown filter type is reported like an unplayed opcode, and the region plays unfiltered
                for t in [&reg.fil_type, &reg.fil2_type] {
                    if !t.is_empty() && !crate::dsp::is_filter_type(t) {
                        *unread.entry(format!("fil_type={t}")).or_default() += 1;
                    }
                }
                regions.push(reg);
            }
            _ => {} // <curve>, <effect>, <midi> and ARIA headers carry no playable region
        }
    }
    let sw_default = regions.iter().find_map(|r| r.sw_default);
    let mut cc_used = HashSet::new();
    for r in &regions {
        for m in [&r.locc, &r.hicc, &r.xfin_locc, &r.xfin_hicc, &r.xfout_locc, &r.xfout_hicc,
                  &r.ampeg_delay_oncc, &r.ampeg_attack_oncc, &r.ampeg_hold_oncc, &r.ampeg_decay_oncc,
                  &r.ampeg_sustain_oncc, &r.ampeg_release_oncc, &r.ampeg_start_oncc,
                  &r.fileg_delay_oncc, &r.fileg_attack_oncc, &r.fileg_hold_oncc, &r.fileg_decay_oncc,
                  &r.fileg_sustain_oncc, &r.fileg_release_oncc, &r.fileg_start_oncc, &r.fileg_depth_oncc,
                  &r.pitcheg_delay_oncc, &r.pitcheg_attack_oncc, &r.pitcheg_hold_oncc, &r.pitcheg_decay_oncc,
                  &r.pitcheg_sustain_oncc, &r.pitcheg_release_oncc, &r.pitcheg_start_oncc, &r.pitcheg_depth_oncc,
                  &r.delay_cc, &r.offset_cc, &r.on_locc, &r.on_hicc, &r.lohdcc, &r.hihdcc] {
            cc_used.extend(m.keys().copied());
        }
        // A4: v1 LFO depth/freq controllers, lfoN target and shape controllers, EQ controllers
        for m in [&r.amplfo.freq_cc, &r.amplfo_depth_cc, &r.fillfo.freq_cc, &r.fillfo_depth_cc,
                  &r.pitchlfo.freq_cc, &r.pitchlfo_depth_cc] {
            cc_used.extend(m.keys().copied());
        }
        for s in r.lfos.values() {
            for m in [&s.freq_cc, &s.phase_cc, &s.delay_cc, &s.fade_cc] {
                cc_used.extend(m.keys().copied());
            }
        }
        for t in r.lfo_targets.values() {
            for tg in t.values() {
                cc_used.extend(tg.oncc.keys().copied());
            }
        }
        for b in &r.eq {
            for m in [&b.freq_cc, &b.gain_cc, &b.bw_cc] {
                cc_used.extend(m.keys().copied());
            }
        }
    }
    Ok(Patch { path: path.to_string(), regions, control, sw_default, cc_used, unread, curves })
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Mem(HashMap<String, String>);
    impl TextSource for Mem {
        fn read_text(&mut self, path: &str) -> Option<String> {
            self.0.get(path).cloned()
        }
    }

    #[test]
    fn notes_and_numbers() {
        assert_eq!(pitch(Some("c4"), None), Some(60));
        assert_eq!(pitch(Some("C#4"), None), Some(61));
        assert_eq!(pitch(Some("bb3"), None), Some(58));
        assert_eq!(pitch(Some("c-1"), None), Some(0));
        assert_eq!(pitch(Some("64.5"), None), Some(64));
        assert_eq!(pitch(Some("65.5"), None), Some(66));
        assert_eq!(pitch(Some("x"), Some(3)), Some(3));
    }

    #[test]
    fn comments_keep_urls() {
        assert_eq!(strip_comments("a=1 // c\nb=http://x"), "a=1 \nb=http://x");
    }

    #[test]
    fn inheritance_include_define() {
        let mut m = HashMap::new();
        m.insert(
            "/lib/p.sfz".to_string(),
            "#define $V 3\n<control> default_path=s/\n<global> volume=$V <group> lokey=c4 hikey=72\n\
             <region> sample=a b.wav pitch_keycenter=60 // x\n#include \"inc.sfz\"\n"
                .to_string(),
        );
        m.insert("/lib/inc.sfz".to_string(), "<region> sample=\"c.wav\" key=40 xfin_locc1=0 xfin_hicc1=64".to_string());
        let p = parse(&mut Mem(m), "/lib/p.sfz", None).unwrap();
        assert_eq!(p.regions.len(), 2);
        assert_eq!(p.regions[0].sample.as_deref(), Some("/lib/s/a b.wav"));
        assert_eq!(p.regions[0].volume, 3.0);
        assert_eq!((p.regions[0].lokey, p.regions[0].hikey), (60, 72));
        assert_eq!(p.regions[1].sample.as_deref(), Some("/lib/s/c.wav"));
        assert_eq!((p.regions[1].lokey, p.regions[1].hikey, p.regions[1].pitch_keycenter), (60, 72, 40));
        assert_eq!(p.regions[1].xfin_hicc.get(&1), Some(&64.0));
        assert!(p.cc_used.contains(&1));
    }

    #[test]
    fn unread_opcodes() {
        let mut m = HashMap::new();
        m.insert(
            "/lib/p.sfz".to_string(),
            "<group> fil_veltrack=4800 eg01_time1=1\n<region> sample=a.wav key=60\n<region> sample=b.wav key=61 fil_veltrack=6000 xfin_locc1=0"
                .to_string(),
        );
        let p = parse(&mut Mem(m), "/lib/p.sfz", None).unwrap();
        // A1: fil_veltrack is now read, so it is no longer reported
        assert!(!p.unread.contains_key("fil_veltrack"));
        assert_eq!(p.regions[0].fil_veltrack, 4800.0);
        assert_eq!(p.regions[1].fil_veltrack, 6000.0);
        assert_eq!(p.unread.get("eg01_time1"), Some(&2)); // flex EG still unplayed; group value inherited by both regions (matches sfz_py)
        assert!(!p.unread.contains_key("xfin_locc"));
    }
}

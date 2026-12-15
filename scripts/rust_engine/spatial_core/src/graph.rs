//! The routing graph (render_plan.py, phase 2) as a block runtime: buses that sum what is sent to them, run an effect
//! chain, apply their level and mute, and feed the master, another bus or several (sends before or after the level),
//! with any dynamics effect keyed by a part or by another bus.
//!
//! One `Graph` runs one 128-sample block at a time with no allocation on that path: every buffer is sized when the
//! graph is built (`add_bus`, `add_fx`, `commit`), so the browser preview (wasm_preview ABI 10) can run it inside an
//! AudioWorklet, and the native engine can run the same arithmetic. The laws follow the render's effects
//! (scripts/fx_engine):
//!
//! - compressor: a peak follower on the detector (attack/release one-poles), gain `(max(env, thr) / thr)^(1/ratio - 1)`
//!   times the makeup (genericfx.compressor);
//! - gate: a fast detector (0.5 ms up, 8 ms down) with a peak hold, `-(thr - level)(ratio - 1)` dB down to `-range`,
//!   the gain closing with the release and opening with the attack (mixfx.gate, without its detector high-pass);
//! - keyed wet duck (any other effect with a key): a 5 ms / 150 ms follower on the key, -40..-10 dBFS mapped onto
//!   0..1 of `duck_db` (fx_engine.key_duck_gain);
//! - delay, reverb (an 8-line Hadamard FDN at the effect's decay), RBJ EQ bands, tilt, width: the same parameters as the
//!   library effects; the render's delay and reverb match their wet RMS to the input over the whole stem, which a
//!   stream cannot, so their level here is the nominal `wet_db`.
//!
//! Order: `commit` sorts the buses so that every bus runs after each bus it needs (what feeds it through an out or a
//! send, and the buses its effects key from), and refuses a loop.

use crate::biquad::Coefs;

pub const BLOCK: usize = 128;
/// No target: the bus (or part) goes to the master.
pub const MASTER: i32 = -1;
const DENORM: f32 = 1e-18;

#[inline(always)]
fn flush(x: f32) -> f32 {
    (x + DENORM) - DENORM
}

#[inline(always)]
fn db(x: f32) -> f32 {
    10f32.powf(x / 20.0)
}

#[inline(always)]
fn coef(ms: f32, sr: f32) -> f32 {
    (-1.0 / ((ms.max(0.01) * 1e-3) * sr)).exp()
}

/// Where a key comes from: a part's key slot (the host fills it) or a bus's output.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Key {
    None,
    Stem(usize),
    Bus(usize),
}

impl Key {
    /// The ABI form: -1 none, 0.. a stem's key slot, <= -2 the bus `-(k + 2)`.
    pub fn from_i32(k: i32) -> Key {
        if k >= 0 {
            Key::Stem(k as usize)
        } else if k <= -2 {
            Key::Bus((-(k + 2)) as usize)
        } else {
            Key::None
        }
    }
}

/// A key-driven gain: compressor, gate or wet duck. One `gain(level)` call per sample, `level` the key's peak.
#[derive(Clone, Copy, Debug)]
pub enum DynMode {
    Comp { thr: f32, expo: f32, makeup: f32 },
    Gate { thr_db: f32, ratio: f32, range_db: f32, hold: u32 },
    Duck { depth_db: f32 },
}

#[derive(Clone, Copy, Debug)]
pub struct KeyedDyn {
    pub mode: DynMode,
    atk: f32,
    rel: f32,
    det_up: f32,
    det_down: f32,
    env: f32,
    g_db: f32,
    held: u32,
}

impl KeyedDyn {
    /// The render's compressor: threshold and makeup in dB, attack/release in ms.
    pub fn comp(sr: f32, thr_db: f32, ratio: f32, attack_ms: f32, release_ms: f32, makeup_db: f32) -> Self {
        let r = ratio.max(1.0);
        Self::new(DynMode::Comp { thr: db(thr_db), expo: 1.0 / r - 1.0, makeup: db(makeup_db) }, sr, attack_ms, release_ms)
    }

    /// The render's gate / downward expander.
    pub fn gate(sr: f32, thr_db: f32, ratio: f32, range_db: f32, attack_ms: f32, release_ms: f32, hold_ms: f32) -> Self {
        let hold = (hold_ms.max(0.0) * 1e-3 * sr) as u32;
        let mut k = Self::new(DynMode::Gate { thr_db, ratio: ratio.max(1.0), range_db: range_db.abs(), hold }, sr,
                              attack_ms, release_ms);
        k.det_up = coef(0.5, sr);
        k.det_down = coef(8.0, sr);
        k
    }

    /// The keyed wet duck of any other effect.
    pub fn duck(sr: f32, depth_db: f32) -> Self {
        Self::new(DynMode::Duck { depth_db: depth_db.clamp(-40.0, 0.0) }, sr, 5.0, 150.0)
    }

    fn new(mode: DynMode, sr: f32, attack_ms: f32, release_ms: f32) -> Self {
        let (a, r) = (coef(attack_ms, sr), coef(release_ms, sr));
        Self { mode, atk: a, rel: r, det_up: a, det_down: r, env: 0.0, g_db: 0.0, held: 0 }
    }

    pub fn reset(&mut self) {
        self.env = 0.0;
        self.g_db = 0.0;
        self.held = 0;
    }

    /// The linear gain for one sample whose key peak is `level` (>= 0).
    #[inline]
    pub fn gain(&mut self, level: f32) -> f32 {
        let c = if level > self.env { self.det_up } else { self.det_down };
        self.env = flush(level + c * (self.env - level));
        match self.mode {
            DynMode::Comp { thr, expo, makeup } => {
                if self.env <= thr {
                    makeup
                } else {
                    (self.env / thr).powf(expo) * makeup
                }
            }
            DynMode::Duck { depth_db } => {
                let lvl = 20.0 * self.env.max(1e-9).log10();
                let d = ((lvl + 40.0) / 30.0).clamp(0.0, 1.0);
                db(depth_db * d)
            }
            DynMode::Gate { thr_db, ratio, range_db, hold } => {
                // peak hold: the level the gate hears stays up for `hold` samples after it falls
                let mut det = self.env;
                if level >= self.env {
                    self.held = hold;
                } else if self.held > 0 {
                    self.held -= 1;
                    det = det.max(level);
                }
                let lvl = 20.0 * det.max(1e-9).log10();
                let target = (-(thr_db - lvl).max(0.0) * (ratio - 1.0)).max(-range_db);
                // it closes (the gain falls) with the release and opens with the attack
                let k = if target < self.g_db { self.rel } else { self.atk };
                self.g_db = target + k * (self.g_db - target);
                db(self.g_db)
            }
        }
    }
}

/// An 8-line Hadamard feedback delay network, damped, with a pre-delay: the bus reverb (and an aux bus's room).
pub struct Fdn {
    lines: [Vec<f32>; 8],
    pos: [usize; 8],
    lp: [f32; 8],
    fb: [f32; 8],
    damp: f32,
    pre: Vec<f32>,
    pre_pos: usize,
}

const FDN_BASE: [usize; 8] = [1031, 1327, 1523, 1801, 2053, 2311, 2633, 2903];

impl Fdn {
    pub fn new(sr: f32, rt60_s: f32, predelay_ms: f32, damp_hz: f32) -> Self {
        let scale = (sr / 44100.0).max(0.25);
        let lines: [Vec<f32>; 8] = core::array::from_fn(|i| vec![0.0; ((FDN_BASE[i] as f32) * scale).round().max(64.0) as usize]);
        let rt = if rt60_s.is_finite() { rt60_s.clamp(0.05, 20.0) } else { 1.2 };
        let fb = core::array::from_fn(|i| 10f32.powf(-3.0 * lines[i].len() as f32 / (sr * rt)).clamp(0.0, 0.995));
        let damp = (1.0 - (-2.0 * core::f32::consts::PI * damp_hz.clamp(200.0, sr * 0.45) / sr).exp()).clamp(0.05, 1.0);
        let pre = vec![0.0; ((predelay_ms.clamp(0.0, 500.0) * 1e-3 * sr) as usize).max(1) * 2];
        Self { lines, pos: [0; 8], lp: [0.0; 8], fb, damp, pre, pre_pos: 0 }
    }

    pub fn reset(&mut self) {
        for l in &mut self.lines {
            l.fill(0.0);
        }
        self.lp = [0.0; 8];
        self.pre.fill(0.0);
    }

    #[inline]
    pub fn tick(&mut self, l: f32, r: f32) -> (f32, f32) {
        // pre-delay: one interleaved ring
        let n = self.pre.len();
        let (il, ir) = if n > 2 {
            let p = self.pre_pos;
            let out = (self.pre[p], self.pre[p + 1]);
            self.pre[p] = l;
            self.pre[p + 1] = r;
            self.pre_pos = if p + 2 >= n { 0 } else { p + 2 };
            out
        } else {
            (l, r)
        };
        let mut y = [0.0f32; 8];
        for i in 0..8 {
            let raw = self.lines[i][self.pos[i]];
            self.lp[i] = flush(self.lp[i] + self.damp * (raw - self.lp[i]));
            y[i] = self.lp[i] * self.fb[i];
        }
        let mut h = y;
        let mut span = 1;
        while span < 8 {
            let mut i = 0;
            while i < 8 {
                for j in i..i + span {
                    let (a, b) = (h[j], h[j + span]);
                    h[j] = a + b;
                    h[j + span] = a - b;
                }
                i += span * 2;
            }
            span *= 2;
        }
        for i in 0..8 {
            let inj = if i & 1 == 0 { il } else { ir };
            let p = self.pos[i];
            self.lines[i][p] = flush(h[i] * 0.353_553_38 + inj * 0.5);
            self.pos[i] = if p + 1 >= self.lines[i].len() { 0 } else { p + 1 };
        }
        (0.5 * (y[0] - y[2] + y[4] - y[6]), 0.5 * (y[1] - y[3] + y[5] - y[7]))
    }
}

/// A stereo feedback delay, damped by a one-pole low-pass in the loop; `cross` 1 feeds each side into the other.
pub struct Delay {
    buf: Vec<f32>,
    pos: usize,
    len: usize,
    fb: f32,
    damp: f32,
    zl: f32,
    zr: f32,
    cross: f32,
}

impl Delay {
    pub fn new(sr: f32, time_s: f32, feedback: f32, damp_hz: f32, cross: f32) -> Self {
        let len = ((time_s.clamp(0.001, 4.0) * sr) as usize).max(1);
        let damp = (1.0 - (-2.0 * core::f32::consts::PI * damp_hz.clamp(200.0, sr * 0.45) / sr).exp()).clamp(0.01, 1.0);
        Self { buf: vec![0.0; len * 2], pos: 0, len, fb: feedback.clamp(0.0, 0.95), damp, zl: 0.0, zr: 0.0, cross: cross.clamp(0.0, 1.0) }
    }

    pub fn reset(&mut self) {
        self.buf.fill(0.0);
        self.zl = 0.0;
        self.zr = 0.0;
    }

    #[inline]
    pub fn tick(&mut self, l: f32, r: f32) -> (f32, f32) {
        let k = self.pos * 2;
        let (dl, dr) = (self.buf[k], self.buf[k + 1]);
        self.zl = flush(self.zl + self.damp * (dl - self.zl));
        self.zr = flush(self.zr + self.damp * (dr - self.zr));
        let (fl, fr) = (self.zl * self.fb, self.zr * self.fb);
        let c = self.cross;
        self.buf[k] = l + fl * (1.0 - c) + fr * c;
        self.buf[k + 1] = r + fr * (1.0 - c) + fl * c;
        self.pos = if self.pos + 1 >= self.len { 0 } else { self.pos + 1 };
        (dl, dr)
    }
}

/// One RBJ band (`kind` 0 peak, 1 high-pass, 2 low-pass, 3 low shelf, 4 high shelf) in f64 state, both channels.
#[derive(Clone, Copy)]
pub struct Band {
    c: Coefs,
    z: [[f64; 2]; 2],
}

impl Band {
    pub fn rbj(kind: u32, f0: f64, gain_db: f64, q: f64, sr: f64) -> Self {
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
        Band { c: Coefs { b0: b0 * k, b1: b1 * k, b2: b2 * k, a1: a1 * k, a2: a2 * k }, z: [[0.0; 2]; 2] }
    }

    #[inline(always)]
    pub fn tick(&mut self, ch: usize, x: f32) -> f32 {
        let c = &self.c;
        let z = &mut self.z[ch];
        let x = x as f64;
        let y = c.b0 * x + z[0];
        z[0] = c.b1 * x - c.a1 * y + z[1];
        z[1] = c.b2 * x - c.a2 * y;
        y as f32
    }

    pub fn reset(&mut self) {
        self.z = [[0.0; 2]; 2];
    }
}

/// One effect on a bus.
pub enum Fx {
    Eq(Band),
    /// A compressor or gate whose detector hears `key` (Key::None: the bus itself).
    Dyn(KeyedDyn),
    Delay { d: Delay, wet: f32 },
    Reverb { r: Fdn, wet: f32, dry: f32 },
    Width { width: f32, gain: f32 },
    Tilt { lo: Band, hi: Band },
}

pub struct FxSlot {
    pub fx: Fx,
    pub mix: f32,
    pub key: Key,
    /// a wet duck for a keyed effect that is not a compressor or a gate
    pub duck: Option<KeyedDyn>,
}

impl FxSlot {
    fn reset(&mut self) {
        match &mut self.fx {
            Fx::Eq(b) => b.reset(),
            Fx::Dyn(k) => k.reset(),
            Fx::Delay { d, .. } => d.reset(),
            Fx::Reverb { r, .. } => r.reset(),
            Fx::Tilt { lo, hi } => {
                lo.reset();
                hi.reset();
            }
            Fx::Width { .. } => {}
        }
        if let Some(d) = &mut self.duck {
            d.reset();
        }
    }

    /// Effects that keep sounding after their input stops.
    fn rings(&self) -> bool {
        matches!(self.fx, Fx::Delay { .. } | Fx::Reverb { .. })
    }
}

#[derive(Clone, Copy)]
pub struct Send {
    pub to: usize,
    pub level: f32,
    pub pre: bool,
}

pub struct Bus {
    pub fx: Vec<FxSlot>,
    pub gain: f32,
    pub mute: bool,
    pub out: i32,
    pub sends: Vec<Send>,
    pub in_l: [f32; BLOCK],
    pub in_r: [f32; BLOCK],
    pub out_l: [f32; BLOCK],
    pub out_r: [f32; BLOCK],
    /// the output's peak per sample (max of both sides), what a bus key reads
    pub peak: [f32; BLOCK],
    pub rms: f32,
    /// samples left to run after the input went quiet (the tail of a reverb or delay)
    tail: u32,
    fed: bool,
}

impl Bus {
    pub fn new(gain: f32, mute: bool, out: i32) -> Self {
        Self { fx: Vec::new(), gain, mute, out, sends: Vec::new(), in_l: [0.0; BLOCK], in_r: [0.0; BLOCK],
               out_l: [0.0; BLOCK], out_r: [0.0; BLOCK], peak: [0.0; BLOCK], rms: 0.0, tail: 0, fed: false }
    }
}

/// The whole graph of buses. Parts are outside it: the host adds each part's block into a bus (`feed`) or the master.
pub struct Graph {
    pub sr: f32,
    pub buses: Vec<Bus>,
    pub order: Vec<usize>,
    pub ok: bool,
    tail_max: u32,
}

impl Graph {
    pub fn new(sr: f32) -> Self {
        Self { sr, buses: Vec::new(), order: Vec::new(), ok: false, tail_max: (sr * 12.0) as u32 }
    }

    pub fn clear(&mut self) {
        self.buses.clear();
        self.order.clear();
        self.ok = false;
    }

    /// A bus; returns its index. Not heard until `commit`.
    pub fn add_bus(&mut self, gain: f32, mute: bool, out: i32) -> usize {
        self.ok = false;
        self.buses.push(Bus::new(if gain.is_finite() { gain.clamp(0.0, 8.0) } else { 1.0 }, mute, out));
        self.buses.len() - 1
    }

    pub fn add_send(&mut self, from: usize, to: usize, level: f32, pre: bool) -> bool {
        if from >= self.buses.len() || to >= self.buses.len() || from == to || !level.is_finite() {
            return false;
        }
        self.ok = false;
        self.buses[from].sends.push(Send { to, level: level.clamp(0.0, 8.0), pre });
        true
    }

    /// One effect from its ABI form; false for an unknown kind or bad numbers.
    /// kinds: 0 EQ band (a kind, b f0, c gain_db, d q); 1 compressor (a thr_db, b ratio, c attack_ms, d release_ms,
    /// e makeup_db); 2 gate (a thr_db, b ratio, c range_db, d attack_ms, e release_ms, f hold_ms); 3 delay (a time_s,
    /// b feedback, c damp_hz, d wet_db, e cross); 4 reverb (a rt60_s, b predelay_ms, c damp_hz, d wet_db, e dry 0|1);
    /// 5 width (a width, b gain_db); 6 tilt (a tilt_db, b pivot_hz). `key` in the Key ABI form; `duck_db` the wet
    /// duck of a keyed effect that is not a compressor or a gate.
    #[allow(clippy::too_many_arguments)]
    pub fn add_fx(&mut self, bus: usize, kind: u32, p: [f32; 6], mix: f32, key: i32, duck_db: f32) -> bool {
        if bus >= self.buses.len() || p.iter().any(|v| !v.is_finite()) || !mix.is_finite() {
            return false;
        }
        let sr = self.sr;
        let fx = match kind {
            0 => Fx::Eq(Band::rbj(p[0] as u32, p[1] as f64, p[2] as f64, p[3] as f64, sr as f64)),
            1 => Fx::Dyn(KeyedDyn::comp(sr, p[0], p[1], p[2], p[3], p[4])),
            2 => Fx::Dyn(KeyedDyn::gate(sr, p[0], p[1], p[2], p[3], p[4], p[5])),
            3 => Fx::Delay { d: Delay::new(sr, p[0], p[1], p[2], p[4]), wet: db(p[3]) },
            4 => Fx::Reverb { r: Fdn::new(sr, p[0], p[1], p[2]), wet: db(p[3]), dry: if p[4] > 0.5 { 1.0 } else { 0.0 } },
            5 => Fx::Width { width: p[0].clamp(0.0, 4.0), gain: db(p[1]) },
            6 => {
                let t = p[0] / 2.0;
                let f = p[1].clamp(50.0, sr * 0.4) as f64;
                Fx::Tilt { lo: Band::rbj(3, f, -t as f64, 0.707, sr as f64), hi: Band::rbj(4, f, t as f64, 0.707, sr as f64) }
            }
            _ => return false,
        };
        let key = Key::from_i32(key);
        let duck = if key != Key::None && !matches!(fx, Fx::Dyn(_)) { Some(KeyedDyn::duck(sr, duck_db)) } else { None };
        self.ok = false;
        self.buses[bus].fx.push(FxSlot { fx, mix: mix.clamp(0.0, 1.0), key, duck });
        true
    }

    /// Sort the buses so each runs after what it needs; false (and nothing heard from the graph) on a loop or a bad
    /// target. Allocates nothing per block afterwards.
    pub fn commit(&mut self) -> bool {
        let n = self.buses.len();
        let mut need: Vec<Vec<usize>> = vec![Vec::new(); n];
        for (i, b) in self.buses.iter().enumerate() {
            if b.out >= 0 {
                let o = b.out as usize;
                if o >= n || o == i {
                    self.ok = false;
                    return false;
                }
                need[o].push(i);
            }
            for s in &b.sends {
                need[s.to].push(i);
            }
            for f in &b.fx {
                if let Key::Bus(k) = f.key {
                    if k >= n || k == i {
                        self.ok = false;
                        return false;
                    }
                    need[i].push(k);
                }
            }
        }
        match topo_order(&need) {
            Some(o) => {
                self.order = o;
                self.ok = true;
            }
            None => self.ok = false,
        }
        self.ok
    }

    pub fn reset(&mut self) {
        for b in &mut self.buses {
            for f in &mut b.fx {
                f.reset();
            }
            b.in_l = [0.0; BLOCK];
            b.in_r = [0.0; BLOCK];
            b.tail = 0;
            b.rms = 0.0;
        }
    }

    /// Add a block into a bus's input (the host's parts: their out or a send).
    #[inline]
    pub fn feed(&mut self, bus: usize, l: &[f32; BLOCK], r: &[f32; BLOCK], gain: f32) {
        if let Some(b) = self.buses.get_mut(bus) {
            if gain == 0.0 {
                return;
            }
            for i in 0..BLOCK {
                b.in_l[i] += l[i] * gain;
                b.in_r[i] += r[i] * gain;
            }
            b.fed = true;
        }
    }

    /// Run every bus once, in order, into the master; `stem_keys[slot]` are the parts' key peaks for this block.
    /// Inputs are cleared for the next block.
    pub fn run(&mut self, stem_keys: &[[f32; BLOCK]], master_l: &mut [f32; BLOCK], master_r: &mut [f32; BLOCK]) {
        if !self.ok {
            for b in &mut self.buses {
                b.in_l = [0.0; BLOCK];
                b.in_r = [0.0; BLOCK];
                b.fed = false;
            }
            return;
        }
        let tail_max = self.tail_max;
        let quiet_after = (self.sr * 4.6) as u32;
        for oi in 0..self.order.len() {
            let bi = self.order[oi];
            // run this bus: take it out of the list so its effects can read other buses' outputs (keys)
            let mut b = core::mem::replace(&mut self.buses[bi], Bus::new(1.0, false, MASTER));
            let fed = b.fed && (b.in_l.iter().any(|v| *v != 0.0) || b.in_r.iter().any(|v| *v != 0.0));
            if fed {
                b.tail = tail_max;
            }
            let ringing = b.fx.iter().any(|f| f.rings());
            let live = fed || (ringing && b.tail > 0);
            if !live || b.mute {
                b.out_l = [0.0; BLOCK];
                b.out_r = [0.0; BLOCK];
                b.peak = [0.0; BLOCK];
                b.rms = 0.0;
                if b.mute {
                    b.tail = 0;
                }
            } else {
                let (mut xl, mut xr) = (b.in_l, b.in_r);
                for f in &mut b.fx {
                    let key: Option<&[f32; BLOCK]> = match f.key {
                        Key::None => None,
                        Key::Stem(s) => stem_keys.get(s),
                        Key::Bus(k) => self.buses.get(k).map(|o| &o.peak),
                    };
                    run_fx(f, &mut xl, &mut xr, key);
                }
                // pre sends take the bus after its effects, before its level
                let mut sq = 0.0f32;
                let mut energy = 0.0f32;
                for i in 0..BLOCK {
                    let (l, r) = (xl[i] * b.gain, xr[i] * b.gain);
                    b.out_l[i] = l;
                    b.out_r[i] = r;
                    b.peak[i] = l.abs().max(r.abs());
                    sq += l * l + r * r;
                    energy += xl[i] * xl[i] + xr[i] * xr[i];
                }
                b.rms = (0.5 * sq / BLOCK as f32).sqrt();
                if !fed {
                    // stop early once it has been quiet for longer than any delay line (4 s delay + 0.5 s pre-delay)
                    b.tail = b.tail.saturating_sub(BLOCK as u32);
                    if energy < 1e-14 && tail_max - b.tail > quiet_after {
                        b.tail = 0;
                    }
                }
                for s in b.sends.clone().iter() {
                    let src = if s.pre { (&xl, &xr) } else { (&b.out_l, &b.out_r) };
                    let (sl, sr_) = (*src.0, *src.1);
                    let t = &mut self.buses[s.to];
                    for i in 0..BLOCK {
                        t.in_l[i] += sl[i] * s.level;
                        t.in_r[i] += sr_[i] * s.level;
                    }
                    t.fed = true;
                }
                if b.out < 0 {
                    for i in 0..BLOCK {
                        master_l[i] += b.out_l[i];
                        master_r[i] += b.out_r[i];
                    }
                } else {
                    let t = &mut self.buses[b.out as usize];
                    for i in 0..BLOCK {
                        t.in_l[i] += b.out_l[i];
                        t.in_r[i] += b.out_r[i];
                    }
                    t.fed = true;
                }
            }
            b.in_l = [0.0; BLOCK];
            b.in_r = [0.0; BLOCK];
            b.fed = false;
            self.buses[bi] = b;
        }
    }
}

#[inline]
fn run_fx(f: &mut FxSlot, xl: &mut [f32; BLOCK], xr: &mut [f32; BLOCK], key: Option<&[f32; BLOCK]>) {
    let mix = f.mix;
    for i in 0..BLOCK {
        let (dl, dr) = (xl[i], xr[i]);
        let (wl, wr) = match &mut f.fx {
            Fx::Eq(b) => (b.tick(0, dl), b.tick(1, dr)),
            Fx::Dyn(k) => {
                let lvl = match key {
                    Some(kb) => kb[i],
                    None => dl.abs().max(dr.abs()),
                };
                let g = k.gain(lvl);
                (dl * g, dr * g)
            }
            Fx::Delay { d, wet } => {
                let (a, b) = d.tick(dl, dr);
                (dl + a * *wet, dr + b * *wet)
            }
            Fx::Reverb { r, wet, dry } => {
                let (a, b) = r.tick(dl, dr);
                (dl * *dry + a * *wet, dr * *dry + b * *wet)
            }
            Fx::Width { width, gain } => {
                let m = 0.5 * (dl + dr);
                let s = 0.5 * (dl - dr) * *width;
                ((m + s) * *gain, (m - s) * *gain)
            }
            Fx::Tilt { lo, hi } => (hi.tick(0, lo.tick(0, dl)), hi.tick(1, lo.tick(1, dr))),
        };
        let w = match (&mut f.duck, key) {
            (Some(dk), Some(kb)) => mix * dk.gain(kb[i]),
            _ => mix,
        };
        xl[i] = dl + w * (wl - dl);
        xr[i] = dr + w * (wr - dr);
    }
}

/// A depth-first order of nodes where `need[n]` lists the nodes `n` must run after; None on a loop.
/// The walk takes the nodes in index order, as render_plan._order does, so both sort a graph the same way.
pub fn topo_order(need: &[Vec<usize>]) -> Option<Vec<usize>> {
    let n = need.len();
    let mut state = vec![0u8; n]; // 0 new, 1 on the path, 2 done
    let mut order = Vec::with_capacity(n);
    // an explicit stack: (node, next predecessor to visit)
    let mut stack: Vec<(usize, usize)> = Vec::new();
    for s in 0..n {
        if state[s] != 0 {
            continue;
        }
        stack.push((s, 0));
        state[s] = 1;
        while let Some(&mut (v, ref mut k)) = stack.last_mut() {
            if *k < need[v].len() {
                let u = need[v][*k];
                *k += 1;
                if u >= n {
                    return None;
                }
                match state[u] {
                    0 => {
                        state[u] = 1;
                        stack.push((u, 0));
                    }
                    1 => return None,
                    _ => {}
                }
            } else {
                state[v] = 2;
                order.push(v);
                stack.pop();
            }
        }
    }
    Some(order)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn order_and_loops() {
        // 0 <- 1 <- 2: 2 first
        assert_eq!(topo_order(&[vec![1], vec![2], vec![]]), Some(vec![2, 1, 0]));
        assert_eq!(topo_order(&[vec![1], vec![0]]), None);
        assert_eq!(topo_order(&[vec![0]]), None);
    }

    #[test]
    fn bus_into_bus_with_levels_and_sends() {
        let mut g = Graph::new(48000.0);
        let a = g.add_bus(0.5, false, 1); // A -> B at -6 dB
        let b = g.add_bus(1.0, false, MASTER);
        let c = g.add_bus(1.0, false, MASTER);
        assert!(g.add_send(a, c, 1.0, true)); // pre: before A's level
        assert!(g.commit());
        assert_eq!(g.order, vec![a, b, c]);
        let one = [1.0f32; BLOCK];
        g.feed(a, &one, &one, 1.0);
        let (mut ml, mut mr) = ([0.0; BLOCK], [0.0; BLOCK]);
        g.run(&[], &mut ml, &mut mr);
        // master = B (A at 0.5) + C (A before its level, 1.0)
        assert!((ml[5] - 1.5).abs() < 1e-6, "{}", ml[5]);
        assert!((mr[5] - 1.5).abs() < 1e-6);
    }

    #[test]
    fn loop_is_refused() {
        let mut g = Graph::new(48000.0);
        let a = g.add_bus(1.0, false, 1);
        let b = g.add_bus(1.0, false, MASTER);
        g.add_send(b, a, 1.0, false);
        assert!(!g.commit());
        let one = [1.0f32; BLOCK];
        g.feed(a, &one, &one, 1.0);
        let (mut ml, mut mr) = ([0.0; BLOCK], [0.0; BLOCK]);
        g.run(&[], &mut ml, &mut mr);
        assert_eq!(ml[0], 0.0);
    }

    #[test]
    fn keyed_compressor_ducks_under_a_part() {
        let sr = 48000.0;
        let mut g = Graph::new(sr);
        let a = g.add_bus(1.0, false, MASTER);
        assert!(g.add_fx(a, 1, [-30.0, 20.0, 1.0, 100.0, 0.0, 0.0], 1.0, 0, -12.0));
        assert!(g.commit());
        let pad = [0.1f32; BLOCK];
        let loud = [[1.0f32; BLOCK]];
        let quiet = [[0.0f32; BLOCK]];
        let (mut ml, mut mr) = ([0.0; BLOCK], [0.0; BLOCK]);
        g.feed(a, &pad, &pad, 1.0);
        g.run(&quiet, &mut ml, &mut mr);
        assert!((ml[100] - 0.1).abs() < 1e-5, "key silent: untouched {}", ml[100]);
        for _ in 0..20 {
            ml = [0.0; BLOCK];
            g.feed(a, &pad, &pad, 1.0);
            g.run(&loud, &mut ml, &mut mr);
        }
        // env ~1.0, thr 0.0316: gain (31.6)^(1/20 - 1) ~ 0.038
        assert!(ml[100] < 0.01, "key loud: pulled down {}", ml[100]);
    }

    #[test]
    fn bus_key_runs_after_its_source() {
        let mut g = Graph::new(48000.0);
        let follower = g.add_bus(1.0, false, MASTER); // index 0, keyed by bus 1
        let src = g.add_bus(1.0, false, MASTER);
        assert!(g.add_fx(follower, 2, [-40.0, 100.0, 80.0, 0.1, 50.0, 0.0], 1.0, -2 - src as i32, 0.0));
        assert!(g.commit());
        assert_eq!(g.order, vec![src, follower]);
    }

    #[test]
    fn reverb_tail_rings_after_the_input_stops() {
        let mut g = Graph::new(48000.0);
        let a = g.add_bus(1.0, false, MASTER);
        assert!(g.add_fx(a, 4, [2.0, 0.0, 8000.0, 0.0, 0.0, 0.0], 1.0, -1, 0.0));
        assert!(g.commit());
        let mut imp_l = [0.0f32; BLOCK];
        imp_l[0] = 1.0;
        let (mut ml, mut mr) = ([0.0; BLOCK], [0.0; BLOCK]);
        g.feed(a, &imp_l, &imp_l, 1.0);
        g.run(&[], &mut ml, &mut mr);
        let mut e = 0.0;
        for _ in 0..200 {
            ml = [0.0; BLOCK];
            mr = [0.0; BLOCK];
            g.run(&[], &mut ml, &mut mr);
            e += ml.iter().map(|v| v * v).sum::<f32>();
        }
        assert!(e > 1e-4, "the room keeps sounding: {}", e);
    }

    #[test]
    fn keyed_wet_duck() {
        let sr = 48000.0;
        let mut d = KeyedDyn::duck(sr, -40.0);
        let mut g = 1.0;
        for _ in 0..48000 {
            g = d.gain(1.0);
        }
        assert!((g - 0.01).abs() < 1e-3, "{}", g);
        let mut d = KeyedDyn::duck(sr, -40.0);
        assert!((d.gain(0.0) - 1.0).abs() < 1e-6);
    }
}
